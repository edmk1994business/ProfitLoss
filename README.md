# P&L CFO Վահանակ · ChinaTown & Nani

Executive restaurant P&L dashboard in Streamlit for **Չայնաթաուն (ChinaTown)** and **Նանի (Nani)**, plus a consolidated **Միասնական** view. Armenian UI, AMD (֏) figures, mobile friendly.

## Structure

```
app.py                      entry point: sidebar, navigation, the four views
dashboard/config.py         Dropbox links, brand palettes, Armenian P&L schema, CFO benchmarks
dashboard/data.py           download + offline fallback, multi-sheet / multi-brand parser
dashboard/periods.py        year, single month vs month range, MoM / YoY windows
dashboard/metrics.py        aggregation engine, Prime Cost, Controllable Profit, ratios, break-even, CFO alerts
dashboard/ui.py             CSS, sidebar cards, clickable KPI & section cards, charts, tables, Excel export
assets/chinatown.png        logos (loaded at runtime)
assets/nani.png
data/P-L-China.xlsx         offline fallback copy (refreshed automatically after each successful download)
tests/test_parser.py        reconciles every line and month against the workbook
.streamlit/config.toml      theme and server settings
.streamlit/secrets.toml.example
```

## Deploy to Streamlit Community Cloud

1. Push this folder to a **private** GitHub repository (the `data/` folder holds real financials; delete it if you prefer not to keep a copy in Git, the app then relies on Dropbox only).
2. On share.streamlit.io: **New app** → pick the repo → main file `app.py`.
3. Optional: **Settings → Secrets**, paste the contents of `.streamlit/secrets.toml.example` and adjust `PL_URL` / `NANI_PL_URL`.

Local run:

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Data rules

- Sheets are detected by name: any tab containing `P&L` + a year. Tabs containing `Nani` belong to Nani, the rest to ChinaTown. A separate Nani workbook (`NANI_PL_URL`) is also supported.
- Month columns are found from the row-4 headers (`Հունվար 2024`, also `Փետերվար`), hidden columns included. The annual total column is ignored; totals are computed in Python.
- **Year source:** `config.YEAR_SOURCE = "sheet"` uses the year in the tab name. The Nani tab is named `P&l 2024 Nani` but its headers still say 2023; set it to `"header"` to trust the headers instead.
- `#DIV/0!`, `#VALUE!`, `#REF!`, `#N/A`, blanks and text are read as 0. A month counts as populated only if Total Revenue > 0 or Total Expenses > 0.
- Section 3 is read from its own total row (ChinaTown `3 = 3.1 − 3.2`, Nani `3 = 3.1 + other-income COGS`). The italic `նյութածախսի %` helper row is never summed.
- Across months and brands, AMD amounts are summed first and every %, margin and markup is recomputed from the sums.

## CFO metrics

| Metric | Formula |
|---|---|
| Prime Cost | Section 3 + Section 5, benchmark < 58% |
| Controllable Profit | Gross Profit − (Labor + OpEx excl. rent 4.1 + Marketing + Representation + Bank fees) |
| Rent ratio | 4.1 / Revenue, benchmark < 9% |
| Delivery ratio | 4.20 / Revenue |
| Break-even revenue | Fixed overhead & debt service ÷ contribution margin %. Variable costs = COGS + `VARIABLE_COST_CODES` (packaging 4.12, delivery 4.20, POS 8.2, turnover tax 11.1); everything else in 4–11 is fixed. Edit the list in `config.py`. |

Alerts flag net-loss months with their cause, any 4.x–11.x line more than 25% above its trailing 3-month average, Prime Cost > 58%, rent and delivery overruns. Thresholds live in `config.py`.

## Refresh

Data is cached for 10 minutes. Use **↻ Թարմացնել տվյալները** in the sidebar or open the app with `?refresh=1`.

## Tests

```bash
pip install pytest
pytest -q tests/
python tests/test_parser.py path/to/P-L.xlsx   # reconcile any workbook version
```
