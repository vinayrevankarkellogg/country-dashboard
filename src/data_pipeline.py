"""Primary-source data pipeline for the Singapore Macroeconomic Dashboard.

Fetches, normalizes, transforms, and caches 4 core indicators:
1. USD/SGD Bilateral Spot Exchange Rate (MAS via SingStat M700041/M700051 + ECB daily via Frankfurter)
2. Broad Effective Exchange Rate — NEER & REER (BIS WS_EER: M.N.B.SG & M.R.B.SG)
3. Real GDP Growth & Sectoral Breakdown (SingStat M015631 & M015661)
4. Non-Oil Domestic Exports — NODX (Enterprise Singapore via SingStat M451301)
"""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import certifi
import pandas as pd
import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
CACHE_PATH = DATA_DIR / "singapore_macro_cache.json"

SGT_TZ = ZoneInfo("Asia/Singapore")
DEFAULT_REFRESH_INTERVAL_HOURS = 6
REQUEST_TIMEOUT_SEC = 20
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; CountryDashboard/1.0)"}

SINGSTAT_API_BASE = "https://tablebuilder.singstat.gov.sg/api/table/tabledata"
BIS_EER_CSV_BASE = "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_EER/1.0"
FRANKFURTER_FX_URL = "https://api.frankfurter.dev/v1/2016-01-01..?base=USD&symbols=SGD"


def _session() -> requests.Session:
    sess = requests.Session()
    sess.headers.update(HEADERS)
    return sess


def _fetch_singstat_table(sess: requests.Session, table_id: str) -> dict[str, Any]:
    url = f"{SINGSTAT_API_BASE}/{table_id}"
    resp = sess.get(url, timeout=REQUEST_TIMEOUT_SEC, verify=certifi.where())
    resp.raise_for_status()
    payload = resp.json()
    data = payload.get("Data")
    if not isinstance(data, dict) or "row" not in data:
        raise ValueError(f"Unexpected SingStat response structure for table {table_id}")
    return data


def _find_row(
    rows: list[dict[str, Any]],
    *,
    series_no: str | None = None,
    row_text: str | None = None,
) -> dict[str, Any]:
    for row in rows:
        if series_no is not None and str(row.get("seriesNo", "")).strip() == series_no:
            return row
        if row_text is not None and str(row.get("rowText", "")).strip() == row_text:
            return row
    raise KeyError(f"Row not found (series_no={series_no!r}, row_text={row_text!r})")


def _parse_float(raw: Any) -> float | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if text in {"", "-", "na", "NA", "n.a.", "None"}:
        return None
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return None


def _columns_to_series(row: dict[str, Any]) -> dict[str, float]:
    out: dict[str, float] = {}
    for col in row.get("columns", []):
        key = str(col.get("key", "")).strip()
        val = _parse_float(col.get("value"))
        if key and val is not None:
            out[key] = val
    return out


def _month_key_to_iso(key: str) -> str:
    # e.g. "2026 Oct" -> "2026-10-01"
    dt = datetime.strptime(key, "%Y %b")
    return dt.strftime("%Y-%m-01")


def _quarter_key_to_iso(key: str) -> str:
    # e.g. "2026 3Q" -> "2026-09-30"
    year_str, q_str = key.split()
    year = int(year_str)
    q = int(q_str[0])
    month_end = {1: "03-31", 2: "06-30", 3: "09-30", 4: "12-31"}[q]
    return f"{year}-{month_end}"


def fetch_usd_sgd(sess: requests.Session) -> dict[str, Any]:
    """Fetch MAS monthly USD/SGD (M700041 EOP, M700051 Avg) and ECB daily spot."""
    eop_table = _fetch_singstat_table(sess, "M700041")
    avg_table = _fetch_singstat_table(sess, "M700051")

    eop_map = _columns_to_series(_find_row(eop_table["row"], row_text="US Dollar"))
    avg_map = _columns_to_series(_find_row(avg_table["row"], row_text="US Dollar"))

    all_periods = sorted(
        set(eop_map.keys()) | set(avg_map.keys()),
        key=lambda k: _month_key_to_iso(k),
    )

    df_m = pd.DataFrame(
        [
            {
                "period": p,
                "date": _month_key_to_iso(p),
                "sgd_per_usd_eop": eop_map.get(p),
                "sgd_per_usd_avg": avg_map.get(p),
            }
            for p in all_periods
        ]
    )
    df_m["usd_per_sgd_eop"] = 1.0 / df_m["sgd_per_usd_eop"]
    df_m["usd_per_sgd_avg"] = 1.0 / df_m["sgd_per_usd_avg"]
    # Positive YoY % means SGD appreciated against USD (fewer SGD per 1 USD)
    df_m["yoy_appreciation_pct"] = (
        (df_m["sgd_per_usd_eop"].shift(12) / df_m["sgd_per_usd_eop"]) - 1.0
    ) * 100.0

    # Daily ECB reference rate via Frankfurter (from 2016-01-01 onward)
    resp = sess.get(FRANKFURTER_FX_URL, timeout=REQUEST_TIMEOUT_SEC, verify=certifi.where())
    resp.raise_for_status()
    fx_json = resp.json()
    rates = fx_json.get("rates", {})
    daily_rows = [
        {"date": d, "sgd_per_usd": float(v["SGD"])}
        for d, v in sorted(rates.items())
        if isinstance(v, dict) and v.get("SGD") is not None
    ]
    df_d = pd.DataFrame(daily_rows)
    df_d["usd_per_sgd"] = 1.0 / df_d["sgd_per_usd"]
    df_d["ma_30d"] = df_d["sgd_per_usd"].rolling(21, min_periods=1).mean()
    # Approximate 1-year (252 trading days) YoY appreciation
    df_d["yoy_appreciation_pct"] = (
        (df_d["sgd_per_usd"].shift(252) / df_d["sgd_per_usd"]) - 1.0
    ) * 100.0

    latest_monthly_period = df_m.dropna(subset=["sgd_per_usd_eop"]).iloc[-1]["period"]
    latest_daily_date = df_d.iloc[-1]["date"]

    return {
        "id": "usd_sgd",
        "title": "USD/SGD Bilateral Spot Exchange Rate",
        "source_name": "Monetary Authority of Singapore (via SingStat M700041 & M700051) + ECB Daily (Frankfurter)",
        "source_urls": [
            {"label": "SingStat M700041 (EOP Monthly)", "url": "https://tablebuilder.singstat.gov.sg/table/TS/M700041"},
            {"label": "SingStat M700051 (Avg Monthly)", "url": "https://tablebuilder.singstat.gov.sg/table/TS/M700051"},
            {"label": "MAS Exchange Rates Portal", "url": "https://www.mas.gov.sg/statistics/exchange-rates"},
            {"label": "ECB / Frankfurter Daily Feed", "url": "https://api.frankfurter.dev/v1/latest?base=USD&symbols=SGD"},
        ],
        "frequency": "Monthly (MAS Official) & Daily Business Days (ECB)",
        "units": "SGD per 1 USD (Direct quote in Singapore)",
        "quotation_convention": (
            "Direct quote in Singapore: Singapore Dollars (SGD) per 1 US Dollar (USD). "
            "An upward move indicates SGD depreciation; a downward move indicates SGD appreciation. "
            "An indirect reciprocal view (USD per 1 SGD) is also available."
        ),
        "transformation_notes": (
            "YoY Appreciation (%) is computed as (S_{t-12} / S_t - 1) * 100 on SGD/USD so positive values "
            "indicate SGD appreciation. Daily chart overlays a 21-business-day (~1-month) moving average."
        ),
        "source_last_updated": eop_table.get("dataLastUpdated", ""),
        "latest_observation_date": f"{latest_monthly_period} (MAS Monthly) | {latest_daily_date} (ECB Daily)",
        "latest_observation_primary": str(latest_monthly_period),
        "latest_observation_daily": str(latest_daily_date),
        "monthly_records": df_m.where(pd.notnull(df_m), None).to_dict(orient="records"),
        "daily_records": df_d.where(pd.notnull(df_d), None).to_dict(orient="records"),
    }


def _fetch_bis_eer_series(sess: requests.Session, series_key: str) -> dict[str, float]:
    url = f"{BIS_EER_CSV_BASE}/{series_key}?format=csv"
    resp = sess.get(url, timeout=REQUEST_TIMEOUT_SEC, verify=certifi.where())
    resp.raise_for_status()
    reader = csv.DictReader(io.StringIO(resp.text))
    out: dict[str, float] = {}
    for row in reader:
        tp = str(row.get("TIME_PERIOD", "")).strip()
        val = _parse_float(row.get("OBS_VALUE"))
        if tp and val is not None:
            out[tp] = val
    if not out:
        raise ValueError(f"No observations returned for BIS series {series_key}")
    return out


def fetch_effective_fx(sess: requests.Session) -> dict[str, Any]:
    """Fetch BIS Broad Nominal & Real Effective Exchange Rate indices for Singapore."""
    neer_map = _fetch_bis_eer_series(sess, "M.N.B.SG")
    reer_map = _fetch_bis_eer_series(sess, "M.R.B.SG")

    periods = sorted(set(neer_map.keys()) | set(reer_map.keys()))
    df = pd.DataFrame(
        [
            {
                "period": p,
                "date": f"{p}-01",
                "neer_index": neer_map.get(p),
                "reer_index": reer_map.get(p),
            }
            for p in periods
        ]
    )
    df["neer_yoy_pct"] = ((df["neer_index"] / df["neer_index"].shift(12)) - 1.0) * 100.0
    df["reer_yoy_pct"] = ((df["reer_index"] / df["reer_index"].shift(12)) - 1.0) * 100.0

    latest_period = df.dropna(subset=["neer_index"]).iloc[-1]["period"]

    return {
        "id": "effective_fx",
        "title": "Effective Exchange Rate (BIS Broad NEER & REER)",
        "source_name": "Bank for International Settlements (BIS WS_EER, Broad 64 Economies)",
        "source_urls": [
            {"label": "BIS EER Portal (Singapore)", "url": "https://data.bis.org/topics/EER/data?filter=REF_AREA%3DSG"},
            {"label": "BIS Broad NEER CSV API", "url": "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_EER/1.0/M.N.B.SG?format=csv"},
            {"label": "BIS Broad REER CSV API", "url": "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_EER/1.0/M.R.B.SG?format=csv"},
        ],
        "frequency": "Monthly",
        "units": "Index (2020 = 100)",
        "quotation_convention": (
            "Indirect trade-weighted effective index (64-economy Broad basket). "
            "A rising index indicates broad SGD appreciation against trading partners; "
            "REER deflates NEER by relative consumer prices (measuring real price competitiveness)."
        ),
        "transformation_notes": (
            "Official BIS index (base 2020 = 100). Optional transformations in the chart include "
            "rebasing both indices to 100 at the start of the selected sample window and YoY (%) change "
            "to visualize the implied S$NEER appreciation pace."
        ),
        "source_last_updated": latest_period,
        "latest_observation_date": str(latest_period),
        "records": df.where(pd.notnull(df), None).to_dict(orient="records"),
    }


def fetch_real_gdp(sess: requests.Session) -> dict[str, Any]:
    """Fetch SingStat quarterly Real GDP YoY growth (M015631) and levels/sectors (M015661)."""
    yoy_table = _fetch_singstat_table(sess, "M015631")
    lvl_table = _fetch_singstat_table(sess, "M015661")

    real_yoy_map = _columns_to_series(_find_row(yoy_table["row"], series_no="2"))
    nom_yoy_map = _columns_to_series(_find_row(yoy_table["row"], series_no="1"))

    real_lvl_map = _columns_to_series(_find_row(lvl_table["row"], series_no="1"))
    mfg_lvl_map = _columns_to_series(_find_row(lvl_table["row"], series_no="1.1.1"))
    svc_lvl_map = _columns_to_series(_find_row(lvl_table["row"], series_no="1.2"))
    fin_lvl_map = _columns_to_series(_find_row(lvl_table["row"], series_no="1.2.5"))

    periods = sorted(
        set(real_yoy_map.keys()) | set(real_lvl_map.keys()),
        key=_quarter_key_to_iso,
    )

    df = pd.DataFrame(
        [
            {
                "period": p,
                "date": _quarter_key_to_iso(p),
                "real_gdp_yoy_pct": real_yoy_map.get(p),
                "nominal_gdp_yoy_pct": nom_yoy_map.get(p),
                "real_gdp_chained_2015_sgd_m": real_lvl_map.get(p),
                "mfg_chained_2015_sgd_m": mfg_lvl_map.get(p),
                "services_chained_2015_sgd_m": svc_lvl_map.get(p),
                "finance_chained_2015_sgd_m": fin_lvl_map.get(p),
            }
            for p in periods
        ]
    )
    df["mfg_yoy_pct"] = ((df["mfg_chained_2015_sgd_m"] / df["mfg_chained_2015_sgd_m"].shift(4)) - 1.0) * 100.0
    df["services_yoy_pct"] = ((df["services_chained_2015_sgd_m"] / df["services_chained_2015_sgd_m"].shift(4)) - 1.0) * 100.0
    df["finance_yoy_pct"] = ((df["finance_chained_2015_sgd_m"] / df["finance_chained_2015_sgd_m"].shift(4)) - 1.0) * 100.0

    latest_period = df.dropna(subset=["real_gdp_yoy_pct"]).iloc[-1]["period"]

    return {
        "id": "real_gdp",
        "title": "Real Gross Domestic Product (GDP) Growth Rate",
        "source_name": "Singapore Department of Statistics (SingStat M015631 & M015661)",
        "source_urls": [
            {"label": "SingStat M015631 (GDP YoY Growth)", "url": "https://tablebuilder.singstat.gov.sg/table/TS/M015631"},
            {"label": "SingStat M015661 (Chained 2015 GDP Levels)", "url": "https://tablebuilder.singstat.gov.sg/table/TS/M015661"},
        ],
        "frequency": "Quarterly",
        "units": "Per Cent (%) YoY & Chained (2015) S$ Millions",
        "quotation_convention": "Not applicable (macro output volume & growth rate).",
        "transformation_notes": (
            "Headline Real GDP YoY (%) uses SingStat's official chain-linked volume series (2015 reference year), "
            "which eliminates price inflation and avoids fixed-base drift. Sectoral YoY growth rates for "
            "Manufacturing, Services Producing Industries, and Finance & Insurance are computed from M015661 "
            "chained 2015 SGD levels as (Y_t / Y_{t-4} - 1) * 100."
        ),
        "source_last_updated": yoy_table.get("dataLastUpdated", ""),
        "latest_observation_date": str(latest_period),
        "records": df.where(pd.notnull(df), None).to_dict(orient="records"),
    }


def fetch_nodx(sess: requests.Session) -> dict[str, Any]:
    """Fetch Enterprise Singapore monthly Non-Oil Domestic Exports (SingStat M451301)."""
    nodx_table = _fetch_singstat_table(sess, "M451301")

    total_map = _columns_to_series(_find_row(nodx_table["row"], series_no="1"))
    us_map = _columns_to_series(_find_row(nodx_table["row"], row_text="United States Of America"))
    cn_map = _columns_to_series(_find_row(nodx_table["row"], row_text="Mainland China"))
    eu_map = _columns_to_series(_find_row(nodx_table["row"], row_text="EU"))
    my_map = _columns_to_series(_find_row(nodx_table["row"], row_text="Malaysia"))
    tw_map = _columns_to_series(_find_row(nodx_table["row"], row_text="Taiwan"))

    periods = sorted(total_map.keys(), key=_month_key_to_iso)
    df = pd.DataFrame(
        [
            {
                "period": p,
                "date": _month_key_to_iso(p),
                "nodx_total_sgd_b": total_map[p] / 1_000_000.0,
                "nodx_us_sgd_b": us_map.get(p, float("nan")) / 1_000_000.0 if p in us_map else None,
                "nodx_china_sgd_b": cn_map.get(p, float("nan")) / 1_000_000.0 if p in cn_map else None,
                "nodx_eu_sgd_b": eu_map.get(p, float("nan")) / 1_000_000.0 if p in eu_map else None,
                "nodx_malaysia_sgd_b": my_map.get(p, float("nan")) / 1_000_000.0 if p in my_map else None,
                "nodx_taiwan_sgd_b": tw_map.get(p, float("nan")) / 1_000_000.0 if p in tw_map else None,
            }
            for p in periods
        ]
    )
    df["nodx_yoy_pct"] = ((df["nodx_total_sgd_b"] / df["nodx_total_sgd_b"].shift(12)) - 1.0) * 100.0
    df["nodx_3m_ma_sgd_b"] = df["nodx_total_sgd_b"].rolling(3, min_periods=1).mean()
    df["nodx_12m_sum_sgd_b"] = df["nodx_total_sgd_b"].rolling(12, min_periods=12).sum()
    df["nodx_3m_ma_yoy_pct"] = ((df["nodx_3m_ma_sgd_b"] / df["nodx_3m_ma_sgd_b"].shift(12)) - 1.0) * 100.0

    latest_period = df.dropna(subset=["nodx_total_sgd_b"]).iloc[-1]["period"]

    return {
        "id": "nodx",
        "title": "Non-Oil Domestic Exports (NODX)",
        "source_name": "Enterprise Singapore (via SingStat M451301 & Data.gov.sg)",
        "source_urls": [
            {"label": "SingStat M451301", "url": "https://tablebuilder.singstat.gov.sg/table/TS/M451301"},
            {"label": "Data.gov.sg NODX Dataset", "url": "https://data.gov.sg/datasets/d_834e3f2d1179548cb378bec4bd61c988/view"},
        ],
        "frequency": "Monthly",
        "units": "S$ Billions (rescaled from raw S$ Thousands) & % YoY",
        "quotation_convention": "Not applicable (domestic merchandise export value & YoY growth).",
        "transformation_notes": (
            "Raw figures in S$ Thousands are rescaled to S$ Billions (÷ 1,000,000). "
            "Includes computed YoY (%) growth, a 3-month moving average (and 3M MA YoY %) to filter "
            "lumpy pharmaceutical/electronics shipments, and a 12-month rolling sum."
        ),
        "source_last_updated": nodx_table.get("dataLastUpdated", ""),
        "latest_observation_date": str(latest_period),
        "records": df.where(pd.notnull(df), None).to_dict(orient="records"),
    }


def load_cache() -> dict[str, Any] | None:
    """Load cached macro snapshot from disk if available."""
    if not CACHE_PATH.exists():
        return None
    try:
        return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def is_cache_stale(cache: dict[str, Any] | None, ttl_hours: int = DEFAULT_REFRESH_INTERVAL_HOURS) -> bool:
    """Check whether cached snapshot is missing or older than ttl_hours."""
    if not cache:
        return True
    ts_str = cache.get("last_successful_refresh_utc")
    if not ts_str:
        return True
    try:
        last_dt = datetime.fromisoformat(ts_str)
        if last_dt.tzinfo is None:
            last_dt = last_dt.replace(tzinfo=timezone.utc)
        age_hours = (datetime.now(timezone.utc) - last_dt).total_seconds() / 3600.0
        return age_hours >= ttl_hours
    except ValueError:
        return True


def refresh_all_indicators() -> dict[str, Any]:
    """Fetch all 4 primary-source indicators, falling back per-indicator if needed."""
    existing = load_cache() or {}
    existing_indicators = existing.get("indicators", {})

    fetchers = {
        "usd_sgd": fetch_usd_sgd,
        "effective_fx": fetch_effective_fx,
        "real_gdp": fetch_real_gdp,
        "nodx": fetch_nodx,
    }

    now_utc = datetime.now(timezone.utc)
    now_sgt = now_utc.astimezone(SGT_TZ)
    indicators_out: dict[str, Any] = {}
    errors: dict[str, str] = {}

    with _session() as sess:
        for key, fn in fetchers.items():
            try:
                ind = fn(sess)
                ind["fetch_status"] = "ok"
                ind["last_refreshed_utc"] = now_utc.isoformat()
                ind["last_refreshed_sgt"] = now_sgt.strftime("%Y-%m-%d %H:%M:%S SGT")
                indicators_out[key] = ind
            except Exception as exc:
                errors[key] = str(exc)
                if key in existing_indicators:
                    fallback = dict(existing_indicators[key])
                    fallback["fetch_status"] = f"cached_fallback ({exc})"
                    indicators_out[key] = fallback

    if not indicators_out:
        raise RuntimeError(f"All indicator refreshes failed: {errors}")

    all_ok = len(errors) == 0
    last_ok_utc = now_utc.isoformat() if all_ok else existing.get("last_successful_refresh_utc", now_utc.isoformat())
    last_ok_sgt = (
        now_sgt.strftime("%Y-%m-%d %H:%M:%S SGT")
        if all_ok
        else existing.get("last_successful_refresh_sgt", now_sgt.strftime("%Y-%m-%d %H:%M:%S SGT"))
    )

    payload = {
        "country": "Singapore",
        "refresh_schedule": "Scheduled daily at 09:00 SGT (01:00 UTC) + automatic 6-hour live TTL check",
        "last_attempt_utc": now_utc.isoformat(),
        "last_attempt_sgt": now_sgt.strftime("%Y-%m-%d %H:%M:%S SGT"),
        "last_successful_refresh_utc": last_ok_utc,
        "last_successful_refresh_sgt": last_ok_sgt,
        "partial_errors": errors,
        "indicators": indicators_out,
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = CACHE_PATH.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp_path.replace(CACHE_PATH)
    return payload


def get_dashboard_data(force_refresh: bool = False, ttl_hours: int = DEFAULT_REFRESH_INTERVAL_HOURS) -> dict[str, Any]:
    """Return cached data if fresh, otherwise run a live refresh automatically."""
    cache = load_cache()
    if not force_refresh and not is_cache_stale(cache, ttl_hours=ttl_hours):
        return cache  # type: ignore[return-value]
    try:
        return refresh_all_indicators()
    except Exception:
        if cache is not None:
            return cache
        raise
