"""Singapore Macroeconomic Dashboard — Streamlit app with Material Design 3 Light Theme."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.data_pipeline import (
    DEFAULT_REFRESH_INTERVAL_HOURS,
    get_dashboard_data,
    refresh_all_indicators,
)

M3_LIGHT_PALETTE = {
    "primary": "#6750A4",
    "on_primary": "#FFFFFF",
    "primary_container": "#EADDFF",
    "on_primary_container": "#21005D",
    "secondary": "#625B71",
    "on_secondary": "#FFFFFF",
    "secondary_container": "#E8DEF8",
    "on_secondary_container": "#1D192B",
    "tertiary": "#7D5260",
    "on_tertiary": "#FFFFFF",
    "tertiary_container": "#FFD8E4",
    "on_tertiary_container": "#31111D",
    "positive": "#146C2E",
    "positive_container": "#C4EED0",
    "error": "#B3261E",
    "error_container": "#F9DEDC",
    "surface": "#FEF7FF",
    "on_surface": "#1D1B20",
    "surface_variant": "#E7E0EC",
    "on_surface_variant": "#49454F",
    "surface_container_lowest": "#FFFFFF",
    "surface_container_low": "#F7F2FA",
    "surface_container": "#F3EDF7",
    "surface_container_high": "#ECE6F0",
    "outline": "#79747E",
    "outline_variant": "#CAC4D0",
}

SAMPLE_YEARS_MAP = {
    "3 Years": 3,
    "5 Years": 5,
    "10 Years (Recommended)": 10,
    "Max History": None,
}


def apply_m3_theme() -> None:
    """Inject Material Design 3 Light Theme CSS variables and card styles."""
    p = M3_LIGHT_PALETTE
    st.markdown(
        f"""
        <style>
            :root {{
                --md-sys-color-primary: {p["primary"]};
                --md-sys-color-on-primary: {p["on_primary"]};
                --md-sys-color-primary-container: {p["primary_container"]};
                --md-sys-color-on-primary-container: {p["on_primary_container"]};
                --md-sys-color-secondary: {p["secondary"]};
                --md-sys-color-secondary-container: {p["secondary_container"]};
                --md-sys-color-on-secondary-container: {p["on_secondary_container"]};
                --md-sys-color-tertiary: {p["tertiary"]};
                --md-sys-color-surface: {p["surface"]};
                --md-sys-color-on-surface: {p["on_surface"]};
                --md-sys-color-on-surface-variant: {p["on_surface_variant"]};
                --md-sys-color-surface-container-lowest: {p["surface_container_lowest"]};
                --md-sys-color-surface-container-low: {p["surface_container_low"]};
                --md-sys-color-surface-container: {p["surface_container"]};
                --md-sys-color-outline-variant: {p["outline_variant"]};
            }}

            .stApp {{
                background-color: var(--md-sys-color-surface);
                color: var(--md-sys-color-on-surface);
            }}

            .m3-status-banner {{
                background-color: var(--md-sys-color-surface-container);
                border: 1px solid var(--md-sys-color-outline-variant);
                border-radius: 16px;
                padding: 0.9rem 1.2rem;
                margin-bottom: 1.1rem;
                display: flex;
                flex-wrap: wrap;
                gap: 1.5rem;
                align-items: center;
                justify-content: space-between;
            }}

            .m3-kpi-card {{
                background-color: var(--md-sys-color-surface-container-lowest);
                border: 1px solid var(--md-sys-color-outline-variant);
                border-radius: 16px;
                padding: 1rem 1.15rem;
                height: 100%;
            }}

            .m3-kpi-label {{
                color: var(--md-sys-color-on-surface-variant);
                font-size: 0.82rem;
                font-weight: 600;
                letter-spacing: 0.02em;
                text-transform: uppercase;
                margin-bottom: 0.35rem;
            }}

            .m3-kpi-value {{
                color: var(--md-sys-color-on-surface);
                font-size: clamp(1.2rem, 1.8vw, 1.65rem);
                font-weight: 700;
                line-height: 1.2;
                white-space: nowrap;
            }}

            .m3-kpi-sub {{
                color: var(--md-sys-color-on-surface-variant);
                font-size: 0.8rem;
                margin-top: 0.35rem;
            }}

            .m3-chip {{
                display: inline-block;
                background-color: var(--md-sys-color-secondary-container);
                color: var(--md-sys-color-on-secondary-container);
                border-radius: 8px;
                padding: 0.18rem 0.6rem;
                font-size: 0.76rem;
                font-weight: 600;
                margin-right: 0.35rem;
                margin-bottom: 0.25rem;
            }}

            .m3-chip-primary {{
                background-color: var(--md-sys-color-primary-container);
                color: var(--md-sys-color-on-primary-container);
            }}

            .m3-meta-note {{
                background-color: var(--md-sys-color-surface-container-low);
                border-left: 3px solid var(--md-sys-color-primary);
                border-radius: 0 10px 10px 0;
                padding: 0.65rem 0.85rem;
                font-size: 0.83rem;
                color: var(--md-sys-color-on-surface-variant);
                margin-top: 0.5rem;
            }}

            .m3-subtitle {{
                color: var(--md-sys-color-on-surface-variant);
                font-size: 0.98rem;
                margin-top: -0.45rem;
                margin-bottom: 1rem;
            }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def _filter_sample_window(df: pd.DataFrame, years: int | None) -> pd.DataFrame:
    if df.empty or "date" not in df.columns:
        return df
    out = df.copy()
    out["date_dt"] = pd.to_datetime(out["date"])
    out = out.sort_values("date_dt")
    if years is None:
        return out
    cutoff = out["date_dt"].max() - pd.DateOffset(years=years)
    return out[out["date_dt"] >= cutoff].copy()


def _base_plotly_layout(yaxis_title: str) -> dict[str, Any]:
    p = M3_LIGHT_PALETTE
    return {
        "paper_bgcolor": p["surface_container_lowest"],
        "plot_bgcolor": p["surface_container_lowest"],
        "font": {"color": p["on_surface"], "family": "sans-serif", "size": 12},
        "margin": {"l": 12, "r": 12, "t": 20, "b": 12},
        "height": 340,
        "hovermode": "x unified",
        "legend": {
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "left",
            "x": 0.0,
        },
        "xaxis": {
            "showgrid": False,
            "linecolor": p["outline_variant"],
            "tickfont": {"color": p["on_surface_variant"]},
        },
        "yaxis": {
            "title": yaxis_title,
            "gridcolor": p["surface_container_high"],
            "zerolinecolor": p["outline_variant"],
            "tickfont": {"color": p["on_surface_variant"]},
        },
    }


def _render_indicator_header(ind: dict[str, Any], badge_extra: str | None = None) -> None:
    st.subheader(ind["title"])
    chips = (
        f'<span class="m3-chip m3-chip-primary">Latest Obs: {ind["latest_observation_date"]}</span>'
        f'<span class="m3-chip">Freq: {ind["frequency"]}</span>'
        f'<span class="m3-chip">Units: {ind["units"]}</span>'
        f'<span class="m3-chip">Source Updated: {ind.get("source_last_updated") or "N/A"}</span>'
    )
    if badge_extra:
        chips += f'<span class="m3-chip">{badge_extra}</span>'
    st.markdown(chips, unsafe_allow_html=True)


def _render_indicator_footer(ind: dict[str, Any]) -> None:
    links_html = " &middot; ".join(
        f'<a href="{item["url"]}" target="_blank" rel="noopener noreferrer" '
        f'style="color:#6750A4; font-weight:600; text-decoration:underline;">{item["label"]}</a>'
        for item in ind.get("source_urls", [])
    )
    st.markdown(
        f"""
        <div class="m3-meta-note">
            <strong>Primary Source:</strong> {ind["source_name"]}<br/>
            <strong>Quotation &amp; Units:</strong> {ind["quotation_convention"]}<br/>
            <strong>Transformations:</strong> {ind["transformation_notes"]}<br/>
            <strong>Verify at Original Source:</strong> {links_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_kpi_card(label: str, value: str, delta_line: str, obs_date: str) -> None:
    st.markdown(
        f"""
        <div class="m3-kpi-card">
            <div class="m3-kpi-label">{label}</div>
            <div class="m3-kpi-value">{value}</div>
            <div class="m3-kpi-sub">{delta_line}</div>
            <div class="m3-kpi-sub"><strong>Latest Obs:</strong> {obs_date}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_usd_sgd_card(ind: dict[str, Any], sample_years: int | None) -> None:
    p = M3_LIGHT_PALETTE
    with st.container(border=True):
        _render_indicator_header(ind)
        c1, c2 = st.columns(2)
        freq_mode = c1.radio(
            "Series Frequency",
            ["Daily (ECB Spot)", "Monthly (MAS Official)"],
            horizontal=True,
            key="fx_freq",
        )
        quote_mode = c2.radio(
            "Quotation / Transformation",
            ["Direct: SGD per 1 USD", "Indirect: USD per 1 SGD", "YoY SGD Appreciation (%)"],
            horizontal=True,
            key="fx_quote",
        )

        fig = go.Figure()
        if freq_mode == "Daily (ECB Spot)":
            df = _filter_sample_window(pd.DataFrame(ind["daily_records"]), sample_years)
            if quote_mode == "Direct: SGD per 1 USD":
                fig.add_trace(
                    go.Scatter(
                        x=df["date_dt"],
                        y=df["sgd_per_usd"],
                        name="Spot (SGD/USD)",
                        line={"color": p["primary"], "width": 2},
                        hovertemplate="%{x|%Y-%m-%d}<br>%{y:.4f} SGD/USD<extra></extra>",
                    )
                )
                fig.add_trace(
                    go.Scatter(
                        x=df["date_dt"],
                        y=df["ma_30d"],
                        name="21D Moving Avg",
                        line={"color": p["tertiary"], "width": 1.6, "dash": "dot"},
                        hovertemplate="%{x|%Y-%m-%d}<br>21D MA: %{y:.4f}<extra></extra>",
                    )
                )
                y_title = "SGD per 1 USD (↑ = SGD depreciation)"
            elif quote_mode == "Indirect: USD per 1 SGD":
                fig.add_trace(
                    go.Scatter(
                        x=df["date_dt"],
                        y=df["usd_per_sgd"],
                        name="Spot (USD/SGD)",
                        line={"color": p["primary"], "width": 2},
                        hovertemplate="%{x|%Y-%m-%d}<br>%{y:.4f} USD/SGD<extra></extra>",
                    )
                )
                y_title = "USD per 1 SGD (↑ = SGD appreciation)"
            else:
                df_yoy = df.dropna(subset=["yoy_appreciation_pct"])
                fig.add_trace(
                    go.Scatter(
                        x=df_yoy["date_dt"],
                        y=df_yoy["yoy_appreciation_pct"],
                        name="YoY Appreciation (%)",
                        line={"color": p["primary"], "width": 2},
                        fill="tozeroy",
                        fillcolor="rgba(103, 80, 164, 0.12)",
                        hovertemplate="%{x|%Y-%m-%d}<br>YoY: %{y:+.2f}%<extra></extra>",
                    )
                )
                fig.add_hline(y=0, line_dash="dash", line_color=p["outline"])
                y_title = "YoY SGD Appreciation vs USD (%)"
        else:
            df = _filter_sample_window(pd.DataFrame(ind["monthly_records"]), sample_years)
            if quote_mode == "Direct: SGD per 1 USD":
                fig.add_trace(
                    go.Scatter(
                        x=df["date_dt"],
                        y=df["sgd_per_usd_eop"],
                        name="MAS End of Period",
                        line={"color": p["primary"], "width": 2.2},
                        customdata=df["period"],
                        hovertemplate="%{customdata}<br>EOP: %{y:.4f} SGD/USD<extra></extra>",
                    )
                )
                fig.add_trace(
                    go.Scatter(
                        x=df["date_dt"],
                        y=df["sgd_per_usd_avg"],
                        name="MAS Period Average",
                        line={"color": p["tertiary"], "width": 1.6, "dash": "dash"},
                        customdata=df["period"],
                        hovertemplate="%{customdata}<br>Avg: %{y:.4f} SGD/USD<extra></extra>",
                    )
                )
                y_title = "SGD per 1 USD (↑ = SGD depreciation)"
            elif quote_mode == "Indirect: USD per 1 SGD":
                fig.add_trace(
                    go.Scatter(
                        x=df["date_dt"],
                        y=df["usd_per_sgd_eop"],
                        name="MAS EOP (USD/SGD)",
                        line={"color": p["primary"], "width": 2.2},
                        customdata=df["period"],
                        hovertemplate="%{customdata}<br>%{y:.4f} USD/SGD<extra></extra>",
                    )
                )
                y_title = "USD per 1 SGD (↑ = SGD appreciation)"
            else:
                df_yoy = df.dropna(subset=["yoy_appreciation_pct"])
                fig.add_trace(
                    go.Bar(
                        x=df_yoy["date_dt"],
                        y=df_yoy["yoy_appreciation_pct"],
                        name="YoY Appreciation (%)",
                        marker_color=[
                            p["positive"] if v >= 0 else p["error"]
                            for v in df_yoy["yoy_appreciation_pct"]
                        ],
                        customdata=df_yoy["period"],
                        hovertemplate="%{customdata}<br>YoY: %{y:+.2f}%<extra></extra>",
                    )
                )
                fig.add_hline(y=0, line_dash="dash", line_color=p["outline"])
                y_title = "YoY SGD Appreciation vs USD (%)"

        fig.update_layout(**_base_plotly_layout(y_title))
        st.plotly_chart(fig, width="stretch")
        _render_indicator_footer(ind)


def render_effective_fx_card(ind: dict[str, Any], sample_years: int | None) -> None:
    p = M3_LIGHT_PALETTE
    with st.container(border=True):
        _render_indicator_header(ind)
        mode = st.radio(
            "Display Mode",
            ["Official Index (2020 = 100)", "Rebased to Sample Start = 100", "YoY Change (%)"],
            horizontal=True,
            key="eer_mode",
        )

        df = _filter_sample_window(pd.DataFrame(ind["records"]), sample_years)
        fig = go.Figure()

        if mode == "Official Index (2020 = 100)":
            neer_y, reer_y = df["neer_index"], df["reer_index"]
            y_title = "Index (2020 = 100, ↑ = SGD appreciation)"
            fmt = "%{y:.2f}"
        elif mode == "Rebased to Sample Start = 100":
            base_neer = df["neer_index"].dropna().iloc[0]
            base_reer = df["reer_index"].dropna().iloc[0]
            neer_y = (df["neer_index"] / base_neer) * 100.0
            reer_y = (df["reer_index"] / base_reer) * 100.0
            y_title = f"Rebased Index ({df['period'].iloc[0]} = 100)"
            fmt = "%{y:.2f}"
        else:
            df = df.dropna(subset=["neer_yoy_pct", "reer_yoy_pct"])
            neer_y, reer_y = df["neer_yoy_pct"], df["reer_yoy_pct"]
            y_title = "YoY Appreciation / Depreciation (%)"
            fmt = "%{y:+.2f}%"
            fig.add_hline(y=0, line_dash="dash", line_color=p["outline"])

        fig.add_trace(
            go.Scatter(
                x=df["date_dt"],
                y=neer_y,
                name="BIS Broad NEER",
                line={"color": p["primary"], "width": 2.3},
                customdata=df["period"],
                hovertemplate=f"%{{customdata}}<br>NEER: {fmt}<extra></extra>",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=df["date_dt"],
                y=reer_y,
                name="BIS Broad REER (CPI-adj.)",
                line={"color": p["tertiary"], "width": 2.0, "dash": "dash"},
                customdata=df["period"],
                hovertemplate=f"%{{customdata}}<br>REER: {fmt}<extra></extra>",
            )
        )

        fig.update_layout(**_base_plotly_layout(y_title))
        st.plotly_chart(fig, width="stretch")
        _render_indicator_footer(ind)


def render_real_gdp_card(ind: dict[str, Any], sample_years: int | None) -> None:
    p = M3_LIGHT_PALETTE
    with st.container(border=True):
        _render_indicator_header(ind)
        mode = st.radio(
            "Display Mode",
            [
                "Real vs. Nominal GDP (YoY %)",
                "Sectoral Real Growth (YoY %)",
                "Real GDP Level (Chained 2015 S$B)",
            ],
            horizontal=True,
            key="gdp_mode",
        )

        df = _filter_sample_window(pd.DataFrame(ind["records"]), sample_years)
        fig = go.Figure()

        if mode == "Real vs. Nominal GDP (YoY %)":
            df_r = df.dropna(subset=["real_gdp_yoy_pct"])
            fig.add_trace(
                go.Bar(
                    x=df_r["date_dt"],
                    y=df_r["real_gdp_yoy_pct"],
                    name="Real GDP YoY (%)",
                    marker_color=[
                        p["primary"] if v >= 0 else p["error"] for v in df_r["real_gdp_yoy_pct"]
                    ],
                    customdata=df_r["period"],
                    hovertemplate="%{customdata}<br>Real GDP: %{y:+.1f}%<extra></extra>",
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=df_r["date_dt"],
                    y=df_r["nominal_gdp_yoy_pct"],
                    name="Nominal GDP YoY (%)",
                    line={"color": p["tertiary"], "width": 2},
                    customdata=df_r["period"],
                    hovertemplate="%{customdata}<br>Nominal GDP: %{y:+.1f}%<extra></extra>",
                )
            )
            fig.add_hline(y=0, line_dash="dash", line_color=p["outline"])
            y_title = "Year-on-Year Growth (%)"
        elif mode == "Sectoral Real Growth (YoY %)":
            df_s = df.dropna(subset=["real_gdp_yoy_pct"])
            series_specs = [
                ("real_gdp_yoy_pct", "Headline Real GDP", p["primary"], None),
                ("mfg_yoy_pct", "Manufacturing", p["tertiary"], "dot"),
                ("services_yoy_pct", "Services Producing", p["positive"], "dash"),
                ("finance_yoy_pct", "Finance & Insurance", p["secondary"], "dashdot"),
            ]
            for col, label, color, dash in series_specs:
                sub = df_s.dropna(subset=[col])
                fig.add_trace(
                    go.Scatter(
                        x=sub["date_dt"],
                        y=sub[col],
                        name=label,
                        line={"color": color, "width": 2, **({"dash": dash} if dash else {})},
                        customdata=sub["period"],
                        hovertemplate=f"%{{customdata}}<br>{label}: %{{y:+.1f}}%<extra></extra>",
                    )
                )
            fig.add_hline(y=0, line_dash="dash", line_color=p["outline"])
            y_title = "Year-on-Year Real Growth (%)"
        else:
            df_l = df.dropna(subset=["real_gdp_chained_2015_sgd_m"])
            fig.add_trace(
                go.Scatter(
                    x=df_l["date_dt"],
                    y=df_l["real_gdp_chained_2015_sgd_m"] / 1000.0,
                    name="Real GDP (Chained 2015 S$B)",
                    line={"color": p["primary"], "width": 2.3},
                    fill="tozeroy",
                    fillcolor="rgba(103, 80, 164, 0.12)",
                    customdata=df_l["period"],
                    hovertemplate="%{customdata}<br>S$%{y:.2f}B<extra></extra>",
                )
            )
            y_title = "Quarterly Real GDP (Chained 2015 S$B)"

        fig.update_layout(**_base_plotly_layout(y_title))
        st.plotly_chart(fig, width="stretch")
        _render_indicator_footer(ind)


def render_nodx_card(ind: dict[str, Any], sample_years: int | None) -> None:
    p = M3_LIGHT_PALETTE
    with st.container(border=True):
        _render_indicator_header(ind)
        mode = st.radio(
            "Display Mode",
            [
                "YoY Growth (%) & 3M MA Trend",
                "Monthly Export Value & 3M Avg (S$B)",
                "Top Partner Markets (S$B)",
            ],
            horizontal=True,
            key="nodx_mode",
        )

        df = _filter_sample_window(pd.DataFrame(ind["records"]), sample_years)
        fig = go.Figure()

        if mode == "YoY Growth (%) & 3M MA Trend":
            df_y = df.dropna(subset=["nodx_yoy_pct"])
            fig.add_trace(
                go.Bar(
                    x=df_y["date_dt"],
                    y=df_y["nodx_yoy_pct"],
                    name="Monthly NODX YoY (%)",
                    marker_color=[
                        p["primary"] if v >= 0 else p["error"] for v in df_y["nodx_yoy_pct"]
                    ],
                    opacity=0.65,
                    customdata=df_y["period"],
                    hovertemplate="%{customdata}<br>Monthly YoY: %{y:+.1f}%<extra></extra>",
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=df_y["date_dt"],
                    y=df_y["nodx_3m_ma_yoy_pct"],
                    name="3-Month Avg YoY (%)",
                    line={"color": p["tertiary"], "width": 2.3},
                    customdata=df_y["period"],
                    hovertemplate="%{customdata}<br>3M Avg YoY: %{y:+.1f}%<extra></extra>",
                )
            )
            fig.add_hline(y=0, line_dash="dash", line_color=p["outline"])
            y_title = "Year-on-Year Growth (%)"
        elif mode == "Monthly Export Value & 3M Avg (S$B)":
            fig.add_trace(
                go.Bar(
                    x=df["date_dt"],
                    y=df["nodx_total_sgd_b"],
                    name="Monthly NODX (S$B)",
                    marker_color=p["primary_container"],
                    marker_line_color=p["primary"],
                    marker_line_width=0.6,
                    customdata=df["period"],
                    hovertemplate="%{customdata}<br>S$%{y:.2f}B<extra></extra>",
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=df["date_dt"],
                    y=df["nodx_3m_ma_sgd_b"],
                    name="3-Month Moving Avg (S$B)",
                    line={"color": p["primary"], "width": 2.3},
                    customdata=df["period"],
                    hovertemplate="%{customdata}<br>3M Avg: S$%{y:.2f}B<extra></extra>",
                )
            )
            y_title = "NODX Value (S$ Billions)"
        else:
            partners = [
                ("nodx_us_sgd_b", "United States", p["primary"]),
                ("nodx_china_sgd_b", "Mainland China", p["error"]),
                ("nodx_eu_sgd_b", "European Union", p["tertiary"]),
                ("nodx_taiwan_sgd_b", "Taiwan", p["positive"]),
                ("nodx_malaysia_sgd_b", "Malaysia", p["secondary"]),
            ]
            for col, label, color in partners:
                sub = df.dropna(subset=[col])
                fig.add_trace(
                    go.Scatter(
                        x=sub["date_dt"],
                        y=sub[col],
                        name=label,
                        line={"color": color, "width": 1.9},
                        customdata=sub["period"],
                        hovertemplate=f"%{{customdata}}<br>{label}: S$%{{y:.2f}}B<extra></extra>",
                    )
                )
            y_title = "Monthly NODX by Market (S$ Billions)"

        fig.update_layout(**_base_plotly_layout(y_title))
        st.plotly_chart(fig, width="stretch")
        _render_indicator_footer(ind)


def render_source_verification_section(indicators: dict[str, Any]) -> None:
    st.subheader("Source Verification & Comparison Reference")
    rows = []
    for key in ["usd_sgd", "effective_fx", "real_gdp", "nodx"]:
        ind = indicators[key]
        rows.append(
            {
                "Indicator": ind["title"],
                "Primary Source": ind["source_name"],
                "Frequency": ind["frequency"],
                "Units": ind["units"],
                "Latest Observation Date": ind["latest_observation_date"],
                "Source Last Updated": ind.get("source_last_updated") or "N/A",
                "Primary Verification Link": ind["source_urls"][0]["url"],
            }
        )
    st.dataframe(
        pd.DataFrame(rows),
        width="stretch",
        hide_index=True,
        column_config={
            "Primary Verification Link": st.column_config.LinkColumn(
                "Primary Verification Link", display_text="Open Source"
            )
        },
    )


def render_sidebar(ttl_hours: int) -> tuple[int | None, int, bool]:
    with st.sidebar:
        st.title("Singapore Macro")
        st.caption("International Finance Country Dashboard")
        st.divider()

        sample_label = st.selectbox(
            "Sample Period",
            options=list(SAMPLE_YEARS_MAP.keys()),
            index=2,
            help="10 Years (2016–present) provides pre-COVID, COVID, 2022–2024 tightening, and 2025–2026 context.",
        )

        ttl_choice = st.selectbox(
            "Auto-Refresh Interval (Live TTL)",
            options=[1, 6, 12, 24],
            index=[1, 6, 12, 24].index(ttl_hours) if ttl_hours in [1, 6, 12, 24] else 1,
            format_func=lambda h: f"Every {h} hour{'s' if h > 1 else ''}",
        )

        refresh_now = st.button("Refresh Data Now", type="primary", width="stretch")

        st.divider()
        st.markdown(
            "**Refresh Architecture**\n"
            "- **Scheduled Cron:** Daily at `09:00 SGT` (`01:00 UTC`) via GitHub Actions.\n"
            "- **Live App TTL:** Automatically re-fetches from primary APIs if cached data exceeds the selected TTL.\n"
            "- **Fallback Safety:** Preserves the last valid snapshot if an upstream API is temporarily unreachable."
        )

    return SAMPLE_YEARS_MAP[sample_label], ttl_choice, refresh_now


def main() -> None:
    st.set_page_config(
        page_title="Singapore Macroeconomic Dashboard",
        page_icon="🇸🇬",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    apply_m3_theme()

    if "ttl_hours" not in st.session_state:
        st.session_state["ttl_hours"] = DEFAULT_REFRESH_INTERVAL_HOURS

    sample_years, ttl_choice, refresh_now = render_sidebar(st.session_state["ttl_hours"])
    st.session_state["ttl_hours"] = ttl_choice

    @st.fragment(run_every="1h")
    def render_dashboard_body() -> None:
        if refresh_now:
            with st.spinner("Fetching latest official data from SingStat, MAS, BIS, and ECB..."):
                data = refresh_all_indicators()
            st.toast("Dashboard refreshed from primary sources.", icon="✅")
        else:
            data = get_dashboard_data(ttl_hours=ttl_choice)

        indicators = data["indicators"]
        last_refresh_sgt = data.get("last_successful_refresh_sgt", "Unknown")
        last_refresh_utc = data.get("last_successful_refresh_utc", "")
        schedule_txt = data.get("refresh_schedule", "")

        utc_short = ""
        if last_refresh_utc:
            try:
                utc_short = datetime.fromisoformat(last_refresh_utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            except ValueError:
                utc_short = last_refresh_utc

        st.markdown('<span class="m3-chip m3-chip-primary">Material Design 3 · Light</span>', unsafe_allow_html=True)
        st.title("Singapore Macroeconomic & External Monitor")
        st.markdown(
            '<p class="m3-subtitle">Primary-source tracking of bilateral FX, trade-weighted S$NEER/REER, '
            "real GDP growth, and Non-Oil Domestic Exports (NODX).</p>",
            unsafe_allow_html=True,
        )

        # Prominent Recency Banner separating Last Successful Refresh from Observation Dates
        st.markdown(
            f"""
            <div class="m3-status-banner">
                <div>
                    <div class="m3-kpi-label">Last Successful Data Refresh (Pipeline Timestamp)</div>
                    <strong>{last_refresh_sgt}</strong>
                    <span style="color:#49454F; font-size:0.85rem;"> ({utc_short})</span>
                </div>
                <div>
                    <div class="m3-kpi-label">Automated Refresh Schedule</div>
                    <span style="font-size:0.9rem;">{schedule_txt} · Live check every {ttl_choice}h</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if data.get("partial_errors"):
            st.warning(
                f"Some sources fell back to cached data during the latest attempt: {data['partial_errors']}"
            )

        # Top KPI Summary Row
        fx_daily = pd.DataFrame(indicators["usd_sgd"]["daily_records"])
        fx_monthly = pd.DataFrame(indicators["usd_sgd"]["monthly_records"]).dropna(subset=["sgd_per_usd_eop"])
        latest_fx_d = fx_daily.iloc[-1]
        latest_fx_m = fx_monthly.iloc[-1]

        eer_df = pd.DataFrame(indicators["effective_fx"]["records"]).dropna(subset=["neer_index"])
        latest_eer = eer_df.iloc[-1]

        gdp_df = pd.DataFrame(indicators["real_gdp"]["records"]).dropna(subset=["real_gdp_yoy_pct"])
        latest_gdp = gdp_df.iloc[-1]

        nodx_df = pd.DataFrame(indicators["nodx"]["records"]).dropna(subset=["nodx_total_sgd_b"])
        latest_nodx = nodx_df.iloc[-1]

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            _render_kpi_card(
                "USD/SGD Spot (Direct)",
                f"{latest_fx_d['sgd_per_usd']:.4f}",
                f"MAS EOP: {latest_fx_m['sgd_per_usd_eop']:.4f} ({latest_fx_m['period']}) · "
                f"YoY: {latest_fx_m['yoy_appreciation_pct']:+.2f}%",
                f"{latest_fx_d['date']} (ECB) / {latest_fx_m['period']} (MAS)",
            )
        with k2:
            _render_kpi_card(
                "BIS Broad NEER (2020=100)",
                f"{latest_eer['neer_index']:.2f}",
                f"REER: {latest_eer['reer_index']:.2f} · NEER YoY: {latest_eer['neer_yoy_pct']:+.2f}%",
                str(latest_eer["period"]),
            )
        with k3:
            _render_kpi_card(
                "Real GDP Growth (YoY)",
                f"{latest_gdp['real_gdp_yoy_pct']:+.1f}%",
                f"Nominal YoY: {latest_gdp['nominal_gdp_yoy_pct']:+.1f}% · "
                f"Mfg YoY: {latest_gdp['mfg_yoy_pct']:+.1f}%",
                str(latest_gdp["period"]),
            )
        with k4:
            _render_kpi_card(
                "Non-Oil Domestic Exports",
                f"S${latest_nodx['nodx_total_sgd_b']:.2f}B",
                f"YoY: {latest_nodx['nodx_yoy_pct']:+.1f}% · "
                f"3M Avg: S${latest_nodx['nodx_3m_ma_sgd_b']:.2f}B",
                str(latest_nodx["period"]),
            )

        st.markdown("<div style='height:0.75rem'></div>", unsafe_allow_html=True)

        render_usd_sgd_card(indicators["usd_sgd"], sample_years)
        render_effective_fx_card(indicators["effective_fx"], sample_years)
        render_real_gdp_card(indicators["real_gdp"], sample_years)
        render_nodx_card(indicators["nodx"], sample_years)

        st.divider()
        render_source_verification_section(indicators)

    render_dashboard_body()


if __name__ == "__main__":
    main()
