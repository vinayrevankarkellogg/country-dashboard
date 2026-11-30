# Singapore Macroeconomic Dashboard

Streamlit dashboard monitoring 4 primary-source macroeconomic indicators for **Singapore**, styled with the **Material Design 3 Light Theme** palette.

## Implemented Indicators

1. **USD/SGD Bilateral Spot Exchange Rate** — MAS via SingStat (`M700041` / `M700051`, Monthly) + ECB daily spot (`Frankfurter`)
2. **Broad Effective Exchange Rate (NEER & REER)** — BIS Effective Exchange Rate Statistics (`WS_EER`, `M.N.B.SG` & `M.R.B.SG`, Monthly)
3. **Real Gross Domestic Product (GDP) Growth Rate** — SingStat (`M015631` YoY % & `M015661` Chained 2015 Levels, Quarterly)
4. **Non-Oil Domestic Exports (NODX)** — Enterprise Singapore via SingStat (`M451301` / Data.gov.sg, Monthly)

## Automated Refresh & Recency

- **Scheduled Refresh:** `.github/workflows/refresh_data.yml` runs `python scripts/refresh_data.py` daily at `09:00 SGT` (`01:00 UTC`) and commits updated snapshots to `data/singapore_macro_cache.json`.
- **Live App Auto-Refresh:** `app.py` checks cache age against the configured TTL (default 6 hours) and refreshes automatically via `@st.fragment(run_every="1h")`, plus offers an on-demand **Refresh Data Now** button.
- **Separated Timestamps:** The top banner displays **Last Successful Data Refresh**, while each KPI card and chart displays its own **Latest Observation Date**, **Source Last Updated**, and direct links to the original source.

## Local Setup

```bash
pip install -r requirements.txt
python3 scripts/refresh_data.py
python3 -m streamlit run app.py
```
