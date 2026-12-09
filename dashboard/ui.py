"""Presentation layer: CSS, sidebar cards, clickable KPI/section cards, charts, tables, Excel export."""
from __future__ import annotations

import base64
import html
import io
import time
from contextlib import contextmanager
from functools import lru_cache

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from . import config as C
from . import metrics as M

PLOTLY_CONFIG = {"displayModeBar": False, "responsive": True}

NAV_OVERVIEW = "overview"
NAV_DRILL = "drill"
NAV_TRENDS = "trends"
NAV_STATEMENT = "statement"
NAV_LABELS = {
    NAV_OVERVIEW: "📊 Ընդհանուր ակնարկ",
    NAV_DRILL: "🔍 Բաժնի վերլուծություն",
    NAV_TRENDS: "📈 Ամսական դինամիկա",
    NAV_STATEMENT: "📑 Ամբողջական P&L",
}


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------
def fmt_amd(x, sign: bool = False) -> str:
    if x is None:
        return "—"
    s = f"{x:+,.0f}" if sign else f"{x:,.0f}"
    return f"{s} ֏"


def fmt_short(x) -> str:
    if x is None:
        return "—"
    a = abs(x)
    if a >= 1e9:
        return f"{x / 1e9:.2f} մլրդ ֏"
    if a >= 1e6:
        return f"{x / 1e6:.1f} մլն ֏"
    if a >= 1e3:
        return f"{x / 1e3:.0f} հզր ֏"
    return f"{x:,.0f} ֏"


def fmt_pct(x, digits: int = 1, sign: bool = False) -> str:
    if x is None:
        return "—"
    return f"{x * 100:+.{digits}f}%" if sign else f"{x * 100:.{digits}f}%"


def esc(s) -> str:
    return html.escape(str(s))


# ---------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------
HIDE_CSS = """
html, body, [data-testid="stAppViewContainer"], .main {
    overflow-x: hidden !important;
    max-width: 100vw !important;
}
#MainMenu {visibility: hidden;}
footer {visibility: hidden;}
header {visibility: hidden;}
[data-testid="stHeader"] {display: none !important;}
[data-testid="stToolbar"] {display: none !important;}
.viewerBadge_container__1s52n, .stAppViewerFooter {display: none !important;}
#MainMenu, footer, [data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stStatusWidget"], .stAppDeployButton, [data-testid="stAppDeployButton"],
[data-testid="manage-app-button"], .viewerBadge_container__1s52n, .viewerBadge_link__qRIco,
.stAppViewerFooter, div[class*="viewerBadge"], a[class*="viewerBadge"], div[class*="StatusWidget"],
div[class*="_profileContainer"], div[class*="_profilePreview"], a[href*="streamlit.io/cloud"],
iframe[title="streamlit_app_badge"] {
    display: none !important;
    visibility: hidden !important;
    pointer-events: none !important;
}
div[class*="stAppToolbar"],
div[data-testid="stDecoration"],
[data-testid="stStatusWidget"] {
    display: none !important;
}
.block-container {
    padding-left: 1rem !important;
    padding-right: 1rem !important;
    padding-top: 1.25rem !important;
    padding-bottom: 5rem !important;
}
@media (max-width: 768px) {
    .block-container {
        padding-left: 0.65rem !important;
        padding-right: 0.65rem !important;
    }
}
"""


def inject_css(brand: str) -> None:
    b = C.BRANDS[brand]
    css = f"""
:root {{
  --brand: {b['primary']}; --brand-dark: {b['primary_dark']}; --soft: {b['soft']};
  --bg: {b['bg']}; --accent2: {b['accent2']};
  --good: {C.POSITIVE}; --bad: {C.NEGATIVE}; --muted: {C.MUTED}; --ink: {C.TEXT};
  --card: #FFFFFF; --line: #E8EAF0; --radius: 16px;
}}
{HIDE_CSS}
[data-testid="stAppViewContainer"] {{ background: var(--bg); }}
[data-testid="stSidebar"] {{ background: #FFFFFF; border-right: 1px solid var(--line); }}
[data-testid="stSidebar"] .block-container {{ padding-top: 1rem !important; }}
.block-container {{ max-width: 1400px; }}
h1, h2, h3, h4 {{ color: var(--ink); letter-spacing: -0.01em; }}

/* ---------- masthead ---------- */
.mast {{ display:flex; align-items:center; gap:16px; background: linear-gradient(120deg, var(--brand) 0%, var(--brand-dark) 100%);
  color:#fff; border-radius: 20px; padding: 18px 22px; margin-bottom: 14px; box-shadow: 0 10px 30px -12px var(--brand); flex-wrap: wrap; }}
.mast img {{ width:56px; height:56px; border-radius: 14px; background:#fff; object-fit: cover; box-shadow: 0 2px 8px rgba(0,0,0,.15); }}
.mast .logos {{ display:flex; gap:8px; }}
.mast .t1 {{ font-size: 1.45rem; font-weight: 800; line-height:1.15; }}
.mast .t2 {{ opacity:.9; font-size:.92rem; margin-top:2px; }}
.mast .chips {{ margin-left:auto; display:flex; gap:8px; flex-wrap:wrap; }}
.mast .chip {{ background: rgba(255,255,255,.18); border:1px solid rgba(255,255,255,.35); border-radius: 999px; padding: 5px 12px; font-size:.82rem; white-space:nowrap; }}
@media (max-width: 768px) {{ .mast {{ padding:14px; }} .mast .t1 {{ font-size:1.15rem; }} .mast .chips {{ margin-left:0; }} .mast img {{ width:44px; height:44px; }} }}

/* ---------- sidebar cards ---------- */
.sb-head {{ display:flex; align-items:center; gap:10px; margin: 0 0 6px 0; font-weight:700; color: var(--ink); }}
.sb-num {{ display:inline-flex; align-items:center; justify-content:center; width:26px; height:26px; border-radius:999px;
  background: var(--brand); color:#fff; font-size:.85rem; font-weight:800; flex: 0 0 26px; }}
.sb-en {{ color: var(--muted); font-weight:500; font-size:.8rem; }}
div[class*="st-key-sbcard_"] {{ background: #FFFFFF; border: 1px solid var(--line) !important; border-radius: 14px; padding: 12px 12px 8px 12px;
  box-shadow: 0 1px 2px rgba(15,23,42,.04); margin-bottom: 4px; }}
.sb-logo-row {{ display:flex; gap:8px; margin-bottom:8px; }}
.sb-logo-row img {{ width:40px; height:40px; border-radius:10px; object-fit:cover; border:1px solid var(--line); }}

/* pills: segmented control + pills, active state in brand colour */
div[data-testid="stButtonGroup"] button {{
  border-radius: 999px !important; border:1px solid var(--line) !important; background:#fff !important; color: var(--ink) !important;
  margin: 0 4px 4px 0 !important; }}
div[data-testid="stButtonGroup"] button[aria-checked="true"], div[data-testid="stButtonGroup"] button[data-selected="true"] {{
  background: var(--brand) !important; color:#fff !important; border:1px solid var(--brand) !important;
  box-shadow: 0 4px 12px -6px var(--brand); }}
div[data-testid="stButtonGroup"] button[aria-checked="true"] p, div[data-testid="stButtonGroup"] button[data-selected="true"] p {{ color:#fff !important; }}
div[data-testid="stButtonGroup"] button:hover {{ border-color: var(--brand) !important; }}
[data-testid="stSidebar"] div[data-testid="stButtonGroup"] > div {{ gap: 6px; flex-wrap: wrap; }}
div[data-baseweb="slider"] div[role="slider"] {{ background: var(--brand) !important; border-color: var(--brand) !important; }}
label[data-baseweb="radio"] div:first-child {{ border-color: var(--brand) !important; }}

/* top navigation */
div.st-key-nav {{ margin-bottom: 6px; }}
div.st-key-nav div[data-testid="stButtonGroup"] > div {{ gap:6px; flex-wrap: wrap; }}
div.st-key-nav button {{ padding: 6px 14px !important; font-weight:600; }}

/* ---------- KPI & section cards ---------- */
.kpi, .sec {{ background: var(--card); border:1px solid var(--line); border-radius: var(--radius); padding: 14px 16px;
  box-shadow: 0 1px 3px rgba(15,23,42,.05); position: relative; overflow:hidden; transition: transform .12s ease, box-shadow .12s ease; height:100%; }}
.kpi::before, .sec::before {{ content:""; position:absolute; left:0; top:0; bottom:0; width:4px; background: var(--accent, var(--brand)); }}
.kpi .lbl, .sec .lbl {{ font-size:.82rem; color: var(--muted); font-weight:600; display:flex; justify-content:space-between; gap:8px; align-items:center; }}
.kpi .val {{ font-size: 1.45rem; font-weight: 800; color: var(--ink); margin: 6px 0 6px; white-space: nowrap; overflow:hidden; text-overflow: ellipsis; }}
.sec .val {{ font-size: 1.15rem; font-weight: 800; color: var(--ink); margin: 4px 0; white-space: nowrap; }}
.kpi .val.neg, .sec .val.neg {{ color: var(--bad); }}
.foot {{ display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:wrap; }}
.prev {{ font-size:.76rem; color:#94A3B8; }}
.pills {{ display:inline-flex; gap:4px; flex-wrap:wrap; justify-content:flex-end; }}
.pill {{ display:inline-flex; align-items:center; border-radius:999px; padding: 2px 7px; font-size:.72rem; font-weight:500;
  white-space:nowrap; line-height:1.35; border:1px solid transparent; }}
.pill.pct {{ background:#F1F5F9; color:#475569; border:1px solid #E2E8F0; font-weight:600; font-size:.75rem; }}
.pill.good {{ background:#ECFDF5; color:#15803D; border-color:#BBF7D0; }}
.pill.bad {{ background:#FEF2F2; color:#B91C1C; border-color:#FECACA; }}
.pill.flat {{ background:#F8FAFC; color: var(--muted); border-color:#E2E8F0; }}
.pill.okb {{ background:#ECFDF5; color:#15803D; border-color:#BBF7D0; }}
.pill.badb {{ background:#FEF2F2; color:#B91C1C; border-color:#FECACA; }}
.pill.base {{ background: var(--brand); color:#fff; font-weight:600; }}
.pill.goal {{ background:#fff; color: var(--net-ink); border-color: var(--net-line); font-weight:600; }}
.foot .prev {{ flex: 1 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
.foot .pill {{ flex: 0 0 auto; }}

/* hero revenue card */
.kpi.hero {{ background: linear-gradient(135deg, var(--soft) 0%, #FFFFFF 75%); border: 1.5px solid var(--brand); }}
.kpi.hero::before {{ width:5px; }}
.kpi.hero .lbl {{ color: var(--brand-dark); }}
.kpi.hero .val {{ font-size: 1.6rem; color: #0F172A; }}
.cap {{ font-size:.7rem; color:#94A3B8; margin-top:-2px; }}
div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"]:has(.kpi.net) {{ flex-basis: 100% !important; }}
.kpi.net .val {{ font-size: 1.9rem; }}

/* ---------- top control bar ---------- */
div.st-key-topbar {{ background:#FFFFFF; border:1px solid var(--line); border-radius:14px; padding:8px 10px;
  margin: -4px 0 8px; align-items:center !important; gap: 8px !important; box-shadow: 0 1px 2px rgba(15,23,42,.04); }}
div.st-key-topbar div[data-testid="stButtonGroup"] > div {{ gap:4px; flex-wrap: wrap; }}
div.st-key-tb_period button {{ border-radius:999px !important; border:1px solid var(--brand) !important; color: var(--brand-dark) !important;
  background: var(--soft) !important; font-weight:600; }}
div.st-key-tb_period button p {{ color: var(--brand-dark) !important; }}
div.st-key-tb_refresh button {{ border-radius:999px !important; min-width: 40px; }}
div.st-key-period_panel {{ background:#FFFFFF; border:1px solid var(--brand); border-radius:14px; padding: 12px 14px 4px;
  margin-bottom: 10px; box-shadow: 0 10px 26px -18px var(--brand); }}

/* net result spotlight (KPI + ending section card) */
.kpi.net, .sec.net {{ --net-ink:#047857; --net-line:#34D399; border: 2px solid var(--net-line);
  background: linear-gradient(135deg, #ECFDF5 0%, #FFFFFF 80%); box-shadow: 0 10px 26px -16px #059669; }}
.kpi.net.loss, .sec.net.loss {{ --net-ink:#BE123C; --net-line:#FDA4AF;
  background: linear-gradient(135deg, #FFF1F2 0%, #FFFFFF 80%); box-shadow: 0 10px 26px -16px #E11D48; }}
.kpi.net::before, .sec.net::before {{ background: var(--net-ink); width:5px; }}
.kpi.net .lbl, .sec.net .lbl {{ color: var(--net-ink); }}
.kpi.net .val, .sec.net .val {{ font-size:1.6rem; color: var(--net-ink); }}
.goal-tag {{ position:absolute; top:0; right:0; background: var(--net-ink); color:#fff; font-size:.66rem; font-weight:600;
  padding: 3px 10px; border-bottom-left-radius: 10px; letter-spacing:.02em; }}
.kpi.net .lbl, .sec.net .lbl {{ margin-top: 10px; }}
.barrow {{ display:flex; align-items:center; gap:8px; margin: 6px 0 8px; }}
.barrow .bar {{ flex:1 1 auto; margin:0; }}
.kpi .val .pill {{ vertical-align: middle; margin-left: 4px; }}
div[class*="st-key-grid_"] div[class*="st-key-click_"],
div[class*="st-key-grid_"] [data-testid="stElementContainer"],
div[class*="st-key-grid_"] .stMarkdown,
div[class*="st-key-grid_"] [data-testid="stMarkdownContainer"],
div[class*="st-key-grid_"] [data-testid="stMarkdownContainer"] > div,
div[class*="st-key-grid_"] .stMarkdown > div {{ height: 100%; }}
div[class*="st-key-grid_"] [data-testid="stVerticalBlock"] {{ height: 100%; }}
div[class*="st-key-grid_"] .stMarkdown > div, div[class*="st-key-grid_"] [data-testid="stMarkdownContainer"] {{
  margin: 0 !important; padding: 0 !important; }}
.netpct {{ font-size:.8rem; color: var(--net-ink); margin: 2px 0 8px; }}

/* operational cards */
.kpi.ops .val {{ font-size:1.25rem; }}
.formula {{ margin-top:10px; padding-top:8px; border-top:1px dashed #E2E8F0; font-size:.72rem; line-height:1.4; color:#94A3B8; }}

/* responsive wrapping grids */
div[class*="st-key-grid_"] {{ gap: 12px !important; align-items: stretch !important; }}
div[class*="st-key-grid_"] > div[data-testid="stLayoutWrapper"] {{ display:flex; min-width:0; align-self: stretch !important; height:auto !important; }}
div[class*="st-key-grid_"] > div[data-testid="stLayoutWrapper"] > div {{ flex:1 1 auto; }}
div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"] {{ flex: 1 1 calc(25% - 12px); min-width: 240px; }}
div.st-key-grid_ops > div[data-testid="stLayoutWrapper"] {{ flex: 1 1 calc(33.33% - 12px); min-width: 260px; }}
div.st-key-grid_sec > div[data-testid="stLayoutWrapper"] {{ flex: 1 1 calc(20% - 12px); min-width: 190px; }}
@media (max-width: 1100px) {{ div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"],
  div.st-key-grid_ops > div[data-testid="stLayoutWrapper"] {{ flex-basis: calc(50% - 12px); }}
  div.st-key-grid_sec > div[data-testid="stLayoutWrapper"] {{ flex-basis: calc(33.33% - 12px); }} }}
@media (max-width: 560px) {{ div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"],
  div.st-key-grid_ops > div[data-testid="stLayoutWrapper"], div.st-key-grid_sec > div[data-testid="stLayoutWrapper"] {{ flex-basis: 100%; min-width: 0; }} }}
div[class*="st-key-grid_"] .kpi, div[class*="st-key-grid_"] .sec {{ height:100%; }}

/* back button */
div.st-key-back_overview button {{ color: var(--brand-dark) !important; font-weight:600; padding-left:0 !important; }}
div.st-key-back_overview button:hover {{ color: var(--brand) !important; }}
.bar {{ height:6px; background:#F1F5F9; border-radius:999px; overflow:hidden; margin: 6px 0 8px; }}
.bar > span {{ display:block; height:100%; background: var(--accent, var(--brand)); border-radius:999px; }}
.hint {{ margin-top:auto; padding-top:4px; align-self:flex-end; font-size:.7rem; color: var(--muted); font-weight:500; opacity:.35;
  transition: opacity .15s ease, color .15s ease, transform .15s ease; }}
.kpi, .sec {{ display:flex; flex-direction:column; box-sizing: border-box; padding-bottom: 8px; }}
.kpi > *, .sec > * {{ flex-shrink: 0; }}
.kpi.ops {{ padding-bottom: 12px; }}
.kpi.ops .formula {{ margin-top:auto; }}
.kpi.ops .foot {{ margin-bottom: 10px; }}
.bench {{ margin: -2px 0 6px; }}


/* whole-card click target: invisible Streamlit button stretched over the card */
div[class*="st-key-click_"] {{ position: relative; gap: 0 !important; height: 100%; }}
div[class*="st-key-click_"] > div:has(> div[data-testid="stButton"]),
div[class*="st-key-click_"] [data-testid="stElementContainer"]:has(div[data-testid="stButton"]) {{
  position: absolute !important; inset: 0; z-index: 4; margin: 0 !important; width: 100% !important; height: 100% !important; }}
div[class*="st-key-click_"] div[data-testid="stButton"],
div[class*="st-key-click_"] div[data-testid="stButton"] button {{ width: 100% !important; height: 100% !important; min-height: 100%; }}
div[class*="st-key-click_"] div[data-testid="stButton"] button {{ opacity: 0; cursor: pointer; border: none; }}
div[class*="st-key-click_"] .kpi, div[class*="st-key-click_"] .sec {{ cursor: pointer;
  transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease; }}
div[class*="st-key-click_"]:hover .kpi, div[class*="st-key-click_"]:hover .sec {{ transform: translateY(-2px);
  box-shadow: 0 12px 26px -14px rgba(15,23,42,.35); border-color: var(--accent, var(--brand)); }}
div[class*="st-key-click_"]:hover .kpi.net, div[class*="st-key-click_"]:hover .sec.net {{ border-color: var(--net-ink); }}
div[class*="st-key-click_"]:hover .hint {{ opacity: 1; color: var(--brand-dark); transform: translateX(2px); }}
div[class*="st-key-click_"]:active .kpi, div[class*="st-key-click_"]:active .sec {{ transform: translateY(0); }}

/* ---------- alerts ---------- */
.alerts {{ max-height: 560px; overflow-y: auto; background: var(--card); border:1px solid var(--line); border-radius: var(--radius); padding: 14px 16px; }}
.alert {{ display:flex; gap:10px; padding: 8px 10px; border-radius: 10px; margin: 6px 0; font-size:.9rem; line-height:1.45; }}
.alert .ic {{ flex: 0 0 auto; }}
.alert.bad {{ background:#FEF3F2; border-left: 3px solid var(--bad); }}
.alert.warn {{ background:#FFFAEB; border-left: 3px solid #F79009; }}
.alert.good {{ background:#ECFDF3; border-left: 3px solid var(--good); }}
.alert.info {{ background:#F1F5F9; border-left: 3px solid var(--muted); }}

/* ---------- section headings ---------- */
.h {{ display:flex; align-items:baseline; gap:4px 10px; margin: 18px 0 8px; flex-wrap: wrap; }}
.h .t {{ font-size: 1.1rem; font-weight: 800; color: var(--ink); }}
.h .s {{ font-size: .82rem; color: var(--muted); }}

/* ---------- tables ---------- */
.tbl-wrap {{ width:100%; overflow-x:auto; -webkit-overflow-scrolling: touch; border:1px solid var(--line); border-radius: 14px; background:#fff; }}
table.pl {{ border-collapse: separate; border-spacing:0; width:100%; font-size:.84rem; }}
table.pl th, table.pl td {{ padding: 7px 10px; border-bottom: 1px solid #F1F5F9; white-space: nowrap; text-align:right; }}
table.pl th {{ position: sticky; top:0; background: var(--soft); color: var(--brand-dark); font-weight:700; z-index:2; }}
table.pl td:first-child, table.pl th:first-child {{ text-align:left; position: sticky; left:0; background:#fff; z-index:1; max-width: 340px; overflow:hidden; text-overflow: ellipsis; }}
table.pl th:first-child {{ background: var(--soft); z-index:3; }}
table.pl tr.header td {{ background: #F8FAFC; font-weight:800; color: var(--muted); letter-spacing:.04em; font-size:.75rem; }}
table.pl tr.section td {{ font-weight:700; background:#FCFCFD; }}
table.pl tr.section td:first-child {{ background:#FCFCFD; }}
table.pl tr.item td:first-child {{ padding-left: 26px; color:#334155; }}
table.pl tr.total td {{ font-weight:800; background: var(--soft); }}
table.pl tr.total td:first-child {{ background: var(--soft); }}
table.pl tr.ratio td {{ font-style: italic; color: var(--muted); }}
table.pl td.neg {{ color: var(--bad); }}
table.pl td.pc {{ color: var(--muted); font-size:.78rem; }}
.mini-bar {{ display:inline-block; height:8px; border-radius:999px; background: var(--brand); vertical-align: middle; margin-right:6px; }}

/* drill header */
.drill-head {{ background: linear-gradient(120deg, var(--soft), #fff); border:1px solid var(--line); border-radius: 18px; padding: 16px 18px; margin: 6px 0 12px; }}
.drill-head .t {{ font-size:1.25rem; font-weight:800; color:var(--ink); }}
.drill-head .grid {{ display:flex; gap:22px; flex-wrap:wrap; margin-top:8px; }}
.drill-head .k {{ font-size:.78rem; color: var(--muted); }}
.drill-head .v {{ font-size:1.15rem; font-weight:800; color: var(--ink); }}

.stDownloadButton button {{ background: var(--brand) !important; color:#fff !important; border:none !important; border-radius: 10px !important; }}
.stDownloadButton button p {{ color:#fff !important; }}
div[data-testid="stElementContainer"]:has(iframe[height="0"]) {{ display:none; }}
/* ---------- donut, simulator, spotlight ---------- */
div.st-key-donutcard, div.st-key-simcard {{ background:#FFFFFF; border:1px solid var(--line); border-radius: var(--radius);
  padding: 12px 14px; box-shadow: 0 1px 3px rgba(15,23,42,.05); height:100%; }}
.donut-title, .sim-title {{ font-weight:800; color: var(--ink); font-size:1rem; }}
.sim-title span {{ font-weight:500; color: var(--muted); font-size:.85rem; }}
.legend-strip {{ display:flex; flex-wrap:wrap; gap:6px 12px; font-size:.75rem; color:#334155; margin-top:-6px; }}
.legend-strip .lg {{ display:inline-flex; align-items:center; gap:5px; }}
.legend-strip i {{ width:10px; height:10px; border-radius:3px; display:inline-block; }}
.sim-result {{ display:grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap:8px; background: var(--soft);
  border-radius: 12px; padding: 10px 12px; margin-top: 4px; }}
.sim-result .k {{ font-size:.7rem; color: var(--muted); line-height:1.25; }}
.sim-result .v {{ font-size:1.05rem; font-weight:800; color: var(--ink); margin-top:2px; white-space:nowrap; }}
.sim-result .v.neg {{ color: var(--bad); }}
.sim-result .v.diff.good {{ color:#15803D; }}
.sim-result .v.diff.bad {{ color:#B91C1C; }}
.sim-note {{ font-size:.7rem; color:#94A3B8; margin-top:6px; }}
@media (max-width: 560px) {{ .sim-result {{ grid-template-columns: 1fr 1fr; }} .sim-result > div:last-child {{ grid-column: 1 / -1; }} }}
div.st-key-spotlight button {{ border-radius:999px !important; background: #FFF7ED !important; border:1px solid #FDBA74 !important;
  color:#9A3412 !important; padding: 4px 14px !important; min-height: 0 !important; box-shadow: 0 4px 14px -10px #EA580C;
  transition: transform .22s cubic-bezier(0.34,1.56,0.64,1), box-shadow .22s ease; text-align:left; }}
div.st-key-spotlight button p {{ color:#9A3412 !important; font-size:.85rem; font-weight:600; white-space: normal; }}
div.st-key-spotlight button:hover {{ transform: translateY(-2px); box-shadow: 0 10px 20px -12px #EA580C; }}


/* ---------- mobile-native drill-down ---------- */
.drv-card {{ background:#FFFFFF; border:1px solid var(--line); border-radius: var(--radius); padding: 14px 16px; overflow:hidden; }}
.drv-title {{ font-weight:800; color: var(--ink); margin-bottom: 8px; font-size: .98rem; }}
.drv {{ padding: 8px 0; border-bottom: 1px solid #F1F5F9; }}
.drv:last-child {{ border-bottom: none; }}
.drv-top {{ display:flex; justify-content:space-between; align-items:baseline; gap:10px; }}
.drv-name {{ text-align:left; font-size:.84rem; color:#1E293B; line-height:1.35; min-width:0; overflow-wrap:anywhere; }}
.code {{ display:inline-block; font-size:.7rem; font-weight:700; color:#475569; background:#F1F5F9; border:1px solid #E2E8F0;
  border-radius:6px; padding: 0 5px; margin-right:6px; vertical-align: 1px; }}
.drv-val {{ white-space:nowrap; font-size:.8rem; font-weight:700; color: var(--ink); flex:0 0 auto; }}
.drv-val.neg {{ color: var(--bad); }}
.drv-bar {{ height:8px; border-radius:999px; background:#F1F5F9; margin-top:6px; overflow:hidden; }}
.drv-bar > span {{ display:block; height:100%; border-radius:999px; }}

.subc-list {{ display:flex; flex-direction:column; gap:8px; width:100%; overflow-x:hidden; }}
.subc {{ width:100%; box-sizing:border-box; background:#FFFFFF; border:1px solid var(--line); border-left:4px solid var(--accent);
  border-radius: 12px; padding: 10px 12px; overflow:hidden; }}
div[class*="st-key-click_comp_"] .subc {{ margin-bottom: 0; cursor:pointer;
  transition: transform .22s cubic-bezier(0.34,1.56,0.64,1), box-shadow .22s ease; }}
div[class*="st-key-click_comp_"]:hover .subc {{ transform: translateY(-2px); box-shadow: 0 10px 24px rgba(15,23,42,.08); }}
.subc-top {{ display:flex; justify-content:space-between; align-items:flex-start; gap:10px; flex-wrap:wrap; }}
.subc-name {{ text-align:left; font-size:.86rem; font-weight:600; color:#1E293B; line-height:1.35; flex: 1 1 220px; min-width:0; overflow-wrap:anywhere; }}
.subc-pills {{ display:flex; gap:4px; flex-wrap:wrap; justify-content:flex-end; flex: 0 1 auto; }}
.subc-bot {{ display:flex; justify-content:space-between; align-items:center; gap:8px 12px; flex-wrap:wrap; margin-top:6px; }}
.subc-amt {{ font-size:1.02rem; font-weight:800; color: var(--ink); display:flex; flex-direction:column; }}
.subc-amt.neg {{ color: var(--bad); }}
.subc-amt .avg {{ font-size:.7rem; font-weight:500; color:#94A3B8; margin-top:1px; }}
.subc-cmp {{ display:flex; align-items:center; gap:6px; flex-wrap:wrap; justify-content:flex-end; margin-left:auto; }}
@media (max-width: 560px) {{
  .subc-pills {{ justify-content:flex-start; }}
  .drill-head .grid {{ gap: 10px 18px; }}
  .drill-head .v {{ font-size: 1rem; }}
  div.st-key-nav button {{ padding: 4px 10px !important; font-size: .82rem; }}
}}

/* ---------- compact phone chrome so drill-down content starts high on the screen ---------- */
@media (max-width: 560px) {{
  .block-container {{ padding-top: .5rem !important; }}
  .mast {{ padding: 10px 12px; gap: 10px; border-radius: 14px; margin-bottom: 8px; flex-wrap: nowrap; }}
  .mast img {{ width: 36px; height: 36px; border-radius: 10px; }}
  .mast .t1 {{ font-size: 1.02rem; }}
  .mast .t2, .mast .chips {{ display: none; }}
  div.st-key-topbar {{ padding: 6px 8px; gap: 6px !important; margin-bottom: 6px; }}
  div.st-key-topbar button {{ padding: 3px 10px !important; min-height: 30px !important; font-size: .8rem; }}
  div.st-key-topbar button p {{ font-size: .8rem; }}
  div.st-key-nav div[data-testid="stButtonGroup"] > div {{ display: grid !important; grid-template-columns: 1fr 1fr; gap: 6px; }}
  div.st-key-nav button {{ width: 100%; justify-content: flex-start; padding: 5px 8px !important; min-height: 32px !important; }}
  div.st-key-nav button p {{ font-size: .76rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  div.st-key-back_overview button {{ min-height: 28px !important; padding-top: 0 !important; padding-bottom: 0 !important; }}
}}
/* ---------- tactile spring micro-interactions ---------- */
div[class*="st-key-click_"] .kpi, div[class*="st-key-click_"] .sec {{
  transition: transform 0.22s cubic-bezier(0.34, 1.56, 0.64, 1), box-shadow 0.22s ease, border-color 0.22s ease !important; }}
div[class*="st-key-click_"]:hover .kpi, div[class*="st-key-click_"]:hover .sec {{
  transform: translateY(-3px) scale(1.012); box-shadow: 0 10px 24px rgba(15, 23, 42, 0.08); }}
div[class*="st-key-click_"]:active .kpi, div[class*="st-key-click_"]:active .sec {{ transform: scale(0.985); }}

/* ---------- compact 2-column phone grid ---------- */
@media (max-width: 560px) {{
  div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"],
  div.st-key-grid_sec > div[data-testid="stLayoutWrapper"] {{ flex: 1 1 calc(50% - 8px) !important; min-width: 0 !important; }}
  div.st-key-grid_kpi, div.st-key-grid_sec {{ gap: 8px !important; }}
  div.st-key-grid_kpi > div[data-testid="stLayoutWrapper"]:has(.kpi.net),
  div.st-key-grid_sec > div[data-testid="stLayoutWrapper"]:has(.sec.net) {{ flex-basis: 100% !important; }}
  div[class*="st-key-grid_"] .kpi, div[class*="st-key-grid_"] .sec {{ padding: 10px 10px 6px; border-radius: 12px; }}
  div[class*="st-key-grid_"] .kpi .val, div[class*="st-key-grid_"] .sec .val {{ font-size: .98rem !important; white-space: normal; word-break: break-word; }}
  div[class*="st-key-grid_"] .kpi.net .val, div[class*="st-key-grid_"] .sec.net .val {{ font-size: 1.35rem !important; }}
  div[class*="st-key-grid_"] .lbl {{ font-size: .72rem; flex-direction: column; align-items: flex-start; gap: 3px; }}
  div[class*="st-key-grid_"] .pills {{ justify-content: flex-start; }}
  div[class*="st-key-grid_"] .foot {{ flex-direction: column; align-items: flex-start; gap: 3px; }}
  div[class*="st-key-grid_"] .prev, div[class*="st-key-grid_"] .cap {{ font-size: .66rem; white-space: normal; }}
  div[class*="st-key-grid_"] .hint {{ display:none; }}
  .goal-tag {{ font-size:.6rem; padding: 2px 8px; }}
}}

"""
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Assets
# ---------------------------------------------------------------------------
@lru_cache(maxsize=8)
def logo_data_uri(name: str | None) -> str | None:
    if not name:
        return None
    path = C.ASSETS_DIR / name
    if not path.exists():
        return None
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def brand_logos(brand: str) -> list[str]:
    keys = M.brand_list(brand)
    return [u for u in (logo_data_uri(C.BRANDS[k]["logo"]) for k in keys) if u]


# ---------------------------------------------------------------------------
# Layout pieces
# ---------------------------------------------------------------------------
@contextmanager
def sidebar_card(n: int, title: str, title_en: str = ""):
    with st.sidebar.container(key=f"sbcard_{n}"):
        en = f' <span class="sb-en">({esc(title_en)})</span>' if title_en else ""
        st.markdown(f'<div class="sb-head"><span class="sb-num">{n}</span>{esc(title)}{en}</div>',
                    unsafe_allow_html=True)
        yield


def masthead(brand: str, period: str, cmp_label: str, cmp_short: str, loaded_at: str) -> None:
    b = C.BRANDS[brand]
    logos = "".join(f'<img src="{u}" alt="logo"/>' for u in brand_logos(brand))
    chips = []
    if cmp_label:
        chips.append(f"⇄ {esc(cmp_short)}: {esc(cmp_label)}")
    if loaded_at:
        chips.append(f"⟳ {esc(loaded_at)}")
    st.markdown(
        f'<div class="mast"><div class="logos">{logos}</div>'
        f'<div><div class="t1">{esc(b["label"])} · P&amp;L</div>'
        f'<div class="t2">{esc(b["label_en"])} · Եկամուտների և ծախսերի հաշվետվություն</div></div>'
        f'<div class="chips">{"".join(f"<span class=chip>{c}</span>" for c in chips)}</div></div>',
        unsafe_allow_html=True)


def heading(title: str, sub: str = "") -> None:
    st.markdown(f'<div class="h"><span class="t">{esc(title)}</span><span class="s">{esc(sub)}</span></div>',
                unsafe_allow_html=True)


def delta_pill(key: str, cur, prev, as_points: bool = False) -> str:
    if prev is None or cur is None:
        return ""
    d, rel = M.delta(cur, prev)
    good = M.is_good(key, d)
    cls = "flat" if good is None else ("good" if good else "bad")
    arrow = "■" if good is None else ("▲" if d > 0 else "▼")
    if as_points:
        txt = f"{d * 100:+.1f} պ.կ."
    elif rel is None:
        txt = fmt_short(d)
    else:
        txt = f"{abs(rel) * 100:.1f}%"
    return f'<span class="pill {cls}">{arrow} {esc(txt)}</span>'


# ---------------------------------------------------------------------------
# Navigation state
# ---------------------------------------------------------------------------
def go_section(section: str) -> None:
    st.session_state["section"] = section
    st.session_state["nav"] = NAV_DRILL
    st.session_state["_scroll_top"] = time.time()


def go_nav(nav: str) -> None:
    st.session_state["nav"] = nav
    st.session_state["_scroll_top"] = time.time()


def scroll_to_top(anchor: str = "page-top") -> None:
    """Hard reset of every scroll container to the top (runs once per navigation).

    Streamlit renders progressively, so the reset is repeated a few times while
    the new view is laid out; this keeps the back button and header in view.
    """
    token = st.session_state.pop("_scroll_top", None)
    if not token:
        return
    components.html(
        f"""<script>
        /* {token} */
        (function() {{
          const w = window.parent, d = w.document;
          function reset() {{
            try {{ w.scrollTo({{top: 0, left: 0, behavior: 'instant'}}); }} catch (e) {{ w.scrollTo(0, 0); }}
            const nodes = [d.documentElement, d.body,
              d.querySelector('section.main'), d.querySelector('[data-testid="stMain"]'),
              d.querySelector('[data-testid="stAppViewContainer"]'), d.querySelector('[data-testid="stAppScrollToBottomContainer"]'),
              d.querySelector('.main')];
            nodes.forEach(n => {{ if (n) {{ n.scrollTop = 0; }} }});
          }}
          [0, 60, 150, 300, 600, 1000].forEach(t => setTimeout(reset, t));
        }})();
        </script>""",
        height=0,
    )


def clickable(key: str, card_html: str, on_click, args=()) -> None:
    with st.container(key=f"click_{key}"):
        st.markdown(card_html, unsafe_allow_html=True)
        st.button("Բացել", key=f"btn_{key}", on_click=on_click, args=args, width="stretch")


# ---------------------------------------------------------------------------
# Responsive card grid (wraps 4 → 2 → 1 columns by available width)
# ---------------------------------------------------------------------------
@contextmanager
def card_grid(key: str):
    """Horizontal wrapping container; column count is driven by CSS min-widths."""
    with st.container(horizontal=True, key=f"grid_{key}", gap="small"):
        yield


# ---------------------------------------------------------------------------
# KPI grid
# ---------------------------------------------------------------------------
# key, label, pct-key, click target ("sec:<n>" or "nav:<view>"), accent, variant
KPIS = [
    ("REV", "Ընդամենը Եկամուտ", None, "sec:1", "var(--brand)", "hero", ""),
    ("3", "Նյութածախս (COGS)", "COGS_PCT", "sec:3", "#F59E0B", "", ""),
    ("5", "Անձնակազմի ծախսեր", "LABOR_PCT", "sec:5", "#7C3AED", "", ""),
    ("PRIME", "Առաջնային ինքնարժեք / Prime Cost", "PRIME_PCT", "sec:PRIME", "#EA580C", "prime", ""),
    ("GP", "Համախառն Շահույթ", "GP_PCT", "sec:GP", "#0E9F6E", "", ""),
    ("EBITDA", "EBITDA", "EBITDA_PCT", "sec:EBITDA", "#2563EB", "", ""),
    ("TOTEXP", "Գործառնական և այլ ծախսեր", "TOTEXP_PCT", "sec:TOTEXP", "#DC2626", "",
     "Բաժին 4–11 · առանց նյութածախսի (COGS)"),
    ("ALLCOST", "Ընդամենը բոլոր ծախսերը", "ALLCOST_PCT", "sec:ALLCOST", "#7F1D1D", "",
     "COGS + Բաժին 4–11 · Եկամուտ − Զուտ շահույթ"),
    ("NET", "Զուտ Շահույթ / Վնաս", "NET_PCT", "sec:NET", "", "net", ""),
]


def _foot(key, value, prev_value, note="") -> str:
    if prev_value is not None:
        left = f'<span class="prev">Նախորդը՝ {fmt_amd(prev_value)}</span>'
    else:
        left = f'<span class="prev">{esc(note)}</span>'
    return f'<div class="foot">{left}{delta_pill(key, value, prev_value)}</div>'


def kpi_card_html(key, label, value, pct_value, prev_value, accent, variant="", note="", caption="") -> str:
    neg = " neg" if value is not None and value < 0 else ""
    cls = "kpi"
    tag = ""
    bench = ""
    if variant == "hero":
        cls += " hero"
        pill = '<span class="pill base">100% · հիմք</span>'
    elif variant == "net":
        cls += " net " + ("loss" if (value or 0) < 0 else "profit")
        pill = f'<span class="pill pct">{fmt_pct(pct_value)}</span>'
        tag = '<div class="goal-tag">🎯 Վերջնական արդյունք</div>'
    elif variant == "prime":
        ok = pct_value is not None and pct_value < C.BENCHMARKS["prime_pct"]
        pill = f'<span class="pill pct">{fmt_pct(pct_value)}</span>'
        tag = ""
        bench = (f'<span class="pill {"okb" if ok else "badb"}">{"✓" if ok else "!"} '
                 f'նպատակ &lt; {fmt_pct(C.BENCHMARKS["prime_pct"], 0)}</span>')
    else:
        pill = f'<span class="pill pct">{fmt_pct(pct_value)}</span>' if pct_value is not None else ""
    style = f' style="--accent:{accent}"' if accent else ""
    return (f'<div class="{cls}"{style}>{tag}'
            f'<div class="lbl"><span>{esc(label)}</span><span class="pills">{pill}</span></div>'
            f'{"<div class=cap>" + esc(caption) + "</div>" if caption else ""}'
            f'<div class="val{neg}">{fmt_amd(value)}</div>'
            f'{"<div class=bench>" + bench + "</div>" if bench else ""}'
            f'{_foot(key, value, prev_value, note)}'
            f'<div class="hint">Մանրամասն ↗</div></div>')


def _click_target(target: str):
    kind, val = target.split(":", 1)
    return (go_section, (val,)) if kind == "sec" else (go_nav, (val,))


def kpi_grid(cur: dict, prev: dict | None) -> None:
    n = max(cur.get("_n", 1), 1)
    with card_grid("kpi"):
        for key, label, pkey, target, accent, variant, caption in KPIS:
            value = cur.get(key, 0.0)
            pv = prev.get(key) if prev else None
            note = f"Միջինը՝ {fmt_short(value / n)} / ամիս" if n > 1 else ""
            html_ = kpi_card_html(key, label, value, cur.get(pkey) if pkey else None, pv, accent, variant, note, caption)
            fn, args = _click_target(target)
            clickable(f"kpi_{key}", html_, fn, args)


# ---------------------------------------------------------------------------
# Operational & efficiency metrics (with formula notes)
# ---------------------------------------------------------------------------
def ops_metrics(cur: dict, prev: dict | None) -> None:
    B = C.BENCHMARKS
    n = max(cur.get("_n", 1), 1)

    def bench_pill(v, limit):
        if v is None:
            return ""
        ok = v <= limit
        return f'<span class="pill {"okb" if ok else "badb"}">{"✓" if ok else "!"} &lt; {fmt_pct(limit, 0)}</span>'

    def pts(key):
        return delta_pill(key, cur.get(key), prev.get(key) if prev else None, as_points=True)

    def prev_pct(key):
        return f'<span class="prev">Նախորդը՝ {fmt_pct(prev.get(key))}</span>' if prev else '<span class="prev"></span>'

    be = cur.get("BREAKEVEN")
    sp = cur.get("SAFETY_PCT")
    markup_prev = prev.get("MARKUP") if prev else None
    cards = [
        ("Վերահսկելի շահույթ", fmt_amd(cur["CTRL"]), f'<span class="pill pct">{fmt_pct(cur["CTRL_PCT"])}</span>',
         (f'<span class="prev">Նախորդը՝ {fmt_amd(prev["CTRL"])}</span>' if prev else '<span class="prev"></span>')
         + delta_pill("CTRL", cur["CTRL"], prev["CTRL"] if prev else None),
         "Համախառն շահույթ − վերահսկելի ծախսեր (առանց վարձակալության, տոկոսների և հարկերի)", "#0E9F6E"),
        ("Վարձակալության բեռ", fmt_pct(cur["RENT_PCT"]), bench_pill(cur["RENT_PCT"], B["rent_pct"]),
         prev_pct("RENT_PCT") + pts("RENT_PCT"),
         "Վարձակալության ծախս (4.1) ÷ Ընդամենը եկամուտ", "#DC2626"),
        ("Առաքման միջնորդավճարներ", fmt_pct(cur["DELIVERY_PCT"]), bench_pill(cur["DELIVERY_PCT"], B["delivery_pct"]),
         prev_pct("DELIVERY_PCT") + pts("DELIVERY_PCT"),
         "Առաքման միջնորդավճարներ (4.20) ÷ Ընդամենը եկամուտ", "#EA580C"),
        ("Անվնասաբերության շեմ / ամիս", fmt_amd(be / n) if be else "—",
         (f'<span class="pill {"okb" if sp and sp > 0 else "badb"}">Պաշար {fmt_pct(sp)}</span>' if sp is not None else ""),
         f'<span class="prev">Մարժա՝ {fmt_pct(cur.get("CM_PCT"))}</span>',
         "Հաստատուն ծախսեր ÷ մարժա (%)՝ եկամուտ − նյութածախս − փոփոխուն ծախսեր (4.12, 4.20, 8.2, 11.1)", "#7C3AED"),
        ("Առևտրային մարժա", f'{cur["MARKUP"]:.2f}x' if cur.get("MARKUP") else "—", "",
         (f'<span class="prev">Նախորդը՝ {markup_prev:.2f}x</span>' if markup_prev else '<span class="prev"></span>')
         + delta_pill("MARKUP", cur.get("MARKUP"), markup_prev),
         "Ընդամենը եկամուտ ÷ Նյութածախս (3)", "#2563EB"),
        ("Հարկային բեռ", fmt_pct(cur.get("TAX_PCT")), f'<span class="pill pct">{fmt_amd(cur.get("11", 0))}</span>',
         prev_pct("TAX_PCT") + pts("TAX_PCT"),
         "Հարկեր և տուրքեր (11) ÷ Ընդամենը եկամուտ", "#B45309"),
    ]
    with card_grid("ops"):
        for label, val, pill, foot, formula, accent in cards:
            with st.container():
                st.markdown(
                    f'<div class="kpi ops" style="--accent:{accent}"><div class="lbl"><span>{esc(label)}</span>'
                    f'<span class="pills">{pill}</span></div><div class="val">{val}</div>'
                    f'<div class="foot">{foot}</div><div class="formula">ƒ {esc(formula)}</div></div>',
                    unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Alerts
# ---------------------------------------------------------------------------
ALERT_ICONS = {"bad": "🔴", "warn": "🟠", "good": "🟢", "info": "🔵"}


def _md_bold(s: str) -> str:
    parts = esc(s).split("**")
    return "".join(f"<b>{p}</b>" if i % 2 else p for i, p in enumerate(parts))


def alerts_panel(items: list[dict]) -> None:
    if not items:
        st.markdown('<div class="alerts"><div class="alert info">Ազդանշաններ չկան։</div></div>', unsafe_allow_html=True)
        return
    body = "".join(f'<div class="alert {a["level"]}"><span class="ic">{ALERT_ICONS[a["level"]]}</span>'
                   f'<span>{_md_bold(a["text"])}</span></div>' for a in items)
    st.markdown(f'<div class="alerts">{body}</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Section cards
# ---------------------------------------------------------------------------
SECTION_ACCENTS = {
    "1": "#2563EB", "2": "#0891B2", "3": "#F59E0B", "4": "#DC2626", "5": "#7C3AED",
    "6": "#DB2777", "7": "#0D9488", "8": "#475569", "9": "#64748B", "10": "#9333EA", "11": "#B45309",
}


def section_cards(cur: dict, prev: dict | None, sections=None) -> None:
    sections = sections or C.CARD_SECTIONS
    rev = cur.get("REV") or 0
    with card_grid("sec"):
        for s in sections:
            meta = C.SECTIONS[s]
            amt = cur.get(s, 0.0)
            share = M.pct(amt, rev)
            pv = prev.get(s) if prev else None
            width = min(max((share or 0) * 100, 0), 100)
            html_ = (f'<div class="sec" style="--accent:{SECTION_ACCENTS[s]}">'
                     f'<div class="lbl"><span>{meta["icon"]} {s}. {esc(meta["short"])}</span></div>'
                     f'<div class="val">{fmt_amd(amt)}</div>'
                     f'<div class="barrow"><div class="bar"><span style="width:{width:.1f}%"></span></div>'
                     f'<span class="pill pct">{fmt_pct(share)}</span></div>'
                     f'{_foot(s, amt, pv)}'
                     f'<div class="hint">Մանրամասն ↗</div></div>')
            clickable(f"sec_{s}", html_, go_section, (s,))
        # bottom-line ending card
        net = cur.get("NET", 0.0)
        pv = prev.get("NET") if prev else None
        state = "loss" if net < 0 else "profit"
        html_ = (f'<div class="sec net {state}"><div class="goal-tag">🎯 Վերջնական արդյունք</div>'
                 f'<div class="lbl"><span>Զուտ Շահույթ / Վնաս</span></div>'
                 f'<div class="val{" neg" if net < 0 else ""}">{fmt_amd(net)}</div>'
                 f'<div class="netpct">Շահութաբերություն՝ <b>{fmt_pct(cur.get("NET_PCT"))}</b></div>'
                 f'{_foot("NET", net, pv)}'
                 f'<div class="hint">Մանրամասն ↗</div></div>')
        clickable("sec_NET", html_, go_section, ("NET",))


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------
def _layout(fig: go.Figure, height: int = 380, **kw) -> go.Figure:
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=44, b=8), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, 'Noto Sans Armenian', sans-serif", size=12, color=C.TEXT),
        legend=dict(orientation="h", yanchor="top", y=-0.14, x=0, bgcolor="rgba(0,0,0,0)"),
        hoverlabel=dict(bgcolor="white"), separators=".,", **kw)
    fig.update_xaxes(showgrid=False, linecolor="#E2E8F0")
    fig.update_yaxes(gridcolor="#EEF2F7", zeroline=True, zerolinecolor="#CBD5E1")
    return fig


def show(fig) -> None:
    st.plotly_chart(fig, config=PLOTLY_CONFIG, width="stretch")


def waterfall(cur: dict, brand: str) -> go.Figure:
    steps = [("Եկամուտ", cur["REV"], "absolute"), ("Նյութածախս", -cur.get("3", 0), "relative"),
             ("Համախառն շահույթ", cur["GP"], "total")]
    for s in C.OPEX_SECTIONS:
        steps.append((C.SECTIONS[s]["short"], -cur.get(s, 0), "relative"))
    steps.append(("EBITDA", cur["EBITDA"], "total"))
    for s in C.BELOW_EBITDA:
        if abs(cur.get(s, 0)) > 0:
            steps.append((C.SECTIONS[s]["short"], -cur.get(s, 0), "relative"))
    steps.append(("Զուտ շահույթ", cur["NET"], "total"))
    rev = cur["REV"] or 1
    fig = go.Figure(go.Waterfall(
        x=[s[0] for s in steps], y=[s[1] for s in steps], measure=[s[2] for s in steps],
        text=[f"{s[1] / rev * 100:.1f}%" for s in steps], textposition="outside",
        connector=dict(line=dict(color="#CBD5E1", width=1)),
        increasing=dict(marker=dict(color=C.BRANDS[brand]["primary"])),
        decreasing=dict(marker=dict(color="#94A3B8")),
        totals=dict(marker=dict(color=C.BRANDS[brand]["primary_dark"])),
        hovertemplate="%{x}<br>%{y:,.0f} ֏<extra></extra>",
    ))
    fig = _layout(fig, 420, title=dict(text="Շահույթի ջրվեժ (Profit Waterfall)", font=dict(size=14)))
    fig.update_yaxes(tickformat="~s")
    fig.update_xaxes(tickangle=-30)
    return fig


def trend_chart(mdf: pd.DataFrame, brand: str) -> go.Figure:
    fig = go.Figure()
    fig.add_bar(x=mdf["label"], y=mdf["REV"], name="Եկամուտ", marker_color=C.BRANDS[brand]["primary"],
                hovertemplate="%{x}<br>%{y:,.0f} ֏<extra>Եկամուտ</extra>")
    fig.add_bar(x=mdf["label"], y=mdf["TOTEXP"] + mdf["3"], name="Ծախսեր (ներառյալ նյութածախս)",
                marker_color="#CBD5E1", hovertemplate="%{x}<br>%{y:,.0f} ֏<extra>Ծախսեր</extra>")
    fig.add_scatter(x=mdf["label"], y=mdf["NET_PCT"] * 100, name="Զուտ մարժա %", yaxis="y2", mode="lines+markers",
                    line=dict(color=C.TEXT, width=2.5), hovertemplate="%{x}<br>%{y:.1f}%<extra>Զուտ մարժա</extra>")
    fig = _layout(fig, 380, barmode="group",
                  yaxis2=dict(overlaying="y", side="right", ticksuffix="%", tickformat=".1f", showgrid=False, zeroline=False),
                  title=dict(text="Եկամուտ, ծախսեր և զուտ մարժա", font=dict(size=14)))
    fig.update_yaxes(tickformat=",.0f", selector=dict(overlaying=None))
    return fig


def cost_structure_chart(mdf: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    for s in ["3"] + C.EXPENSE_SECTIONS:
        if s not in mdf or mdf[s].abs().sum() == 0:
            continue
        fig.add_bar(x=mdf["label"], y=mdf[s] / mdf["REV"] * 100, name=f"{s}. {C.SECTIONS[s]['short']}",
                    marker_color=SECTION_ACCENTS[s], customdata=mdf[s],
                    hovertemplate="%{x}<br>%{y:.1f}% · %{customdata:,.0f} ֏<extra>" + C.SECTIONS[s]["short"] + "</extra>")
    fig.add_scatter(x=mdf["label"], y=mdf["NET_PCT"] * 100, name="Զուտ մարժա %", mode="lines+markers",
                    line=dict(color=C.TEXT, width=3), hovertemplate="%{x}<br>%{y:.1f}%<extra>Զուտ մարժա</extra>")
    fig.add_hline(y=100, line_dash="dot", line_color="#94A3B8")
    fig = _layout(fig, 460, barmode="stack", title=dict(text="Ծախսերի կառուցվածքը (% եկամտից)", font=dict(size=14)))
    fig.update_yaxes(ticksuffix="%")
    return fig


def margins_chart(mdf: pd.DataFrame, brand: str) -> go.Figure:
    fig = go.Figure()
    series = [("GP_PCT", "Համախառն մարժա", "#0E9F6E"), ("PRIME_PCT", "Prime Cost %", "#F59E0B"),
              ("EBITDA_PCT", "EBITDA %", "#7C3AED"), ("NET_PCT", "Զուտ մարժա", C.BRANDS[brand]["primary"])]
    for key, name, color in series:
        fig.add_scatter(x=mdf["label"], y=mdf[key] * 100, name=name, mode="lines+markers", line=dict(color=color, width=2.5),
                        hovertemplate="%{x}<br>%{y:.1f}%<extra>" + name + "</extra>")
    fig.add_hline(y=C.BENCHMARKS["prime_pct"] * 100, line_dash="dash", line_color="#F59E0B",
                  annotation_text="Prime Cost 58%", annotation_position="top left")
    fig.add_hline(y=0, line_color="#94A3B8")
    fig = _layout(fig, 380, title=dict(text="Մարժաների դինամիկա", font=dict(size=14)))
    fig.update_yaxes(ticksuffix="%")
    return fig


def brand_compare_chart(cmp: pd.DataFrame) -> go.Figure:
    metrics = [("COGS_PCT", "Նյութածախս %"), ("LABOR_PCT", "Անձնակազմ %"), ("PRIME_PCT", "Prime Cost %"),
               ("RENT_PCT", "Վարձակալություն %"), ("DELIVERY_PCT", "Առաքում %"), ("GP_PCT", "Համախառն մարժա"),
               ("EBITDA_PCT", "EBITDA %"), ("NET_PCT", "Զուտ մարժա")]
    fig = go.Figure()
    for _, r in cmp.iterrows():
        fig.add_bar(x=[m[1] for m in metrics], y=[(r[m[0]] or 0) * 100 for m in metrics], name=r["label"],
                    marker_color=C.BRANDS[r["brand"]]["primary"],
                    text=[f"{(r[m[0]] or 0) * 100:.1f}%" for m in metrics], textposition="outside",
                    hovertemplate="%{x}<br>%{y:.1f}%<extra>" + r["label"] + "</extra>")
    fig = _layout(fig, 420, barmode="group", title=dict(text="Չայնաթաուն vs Նանի · հիմնական հարաբերակցություններ", font=dict(size=14)))
    fig.update_yaxes(ticksuffix="%")
    fig.update_xaxes(tickangle=-20)
    return fig


def brand_monthly_chart(data, yms, key: str, title: str) -> go.Figure:
    fig = go.Figure()
    for b in (C.BRAND_CHINA, C.BRAND_NANI):
        mdf = M.monthly(data, b, yms)
        if mdf.empty:
            continue
        y = mdf[key] * 100 if key.endswith("_PCT") else mdf[key]
        fig.add_scatter(x=mdf["label"], y=y, name=C.BRANDS[b]["label"], mode="lines+markers",
                        line=dict(color=C.BRANDS[b]["primary"], width=3))
    order = [M.ym_label(y, short=True) for y in sorted(set(yms))]
    fig = _layout(fig, 340, title=dict(text=title, font=dict(size=14)))
    fig.update_xaxes(categoryorder="array", categoryarray=order)
    if key.endswith("_PCT"):
        fig.update_yaxes(ticksuffix="%")
    else:
        fig.update_yaxes(tickformat=",.0f")
    return fig


def drill_trend(data, brand, section, yms, accent) -> go.Figure:
    mdf = M.monthly(data, brand, yms)
    fig = go.Figure()
    if mdf.empty:
        return fig
    name = C.SECTIONS[section]["short"] if section in C.SECTIONS else M.METRIC_DRILLS[section][0]
    colors = [C.NEGATIVE if v < 0 else accent for v in mdf[section]]
    fig.add_bar(x=mdf["label"], y=mdf[section], name=name, marker_color=colors,
                hovertemplate="%{x}<br>%{y:,.0f} ֏<extra></extra>")
    fig.add_scatter(x=mdf["label"], y=mdf[section] / mdf["REV"].where(mdf["REV"] != 0) * 100, name="% եկամտից",
                    yaxis="y2", mode="lines+markers", line=dict(color=C.TEXT, width=2.5),
                    hovertemplate="%{x}<br>%{y:.1f}%<extra>% եկամտից</extra>")
    fig = _layout(fig, 340, yaxis2=dict(overlaying="y", side="right", ticksuffix="%", tickformat=".1f", showgrid=False, zeroline=False),
                  title=dict(text="Ամսական դինամիկա", font=dict(size=14)))
    return fig


# ---------------------------------------------------------------------------
# Drill-down view
# ---------------------------------------------------------------------------
def drill_header(section: str, cur: dict, prev: dict | None, period: str) -> None:
    meta = C.SECTIONS[section]
    amt = cur.get(section, 0.0)
    pv = prev.get(section) if prev else None
    n = max(cur.get("_n", 1), 1)
    items = [("Ընդամենը", fmt_amd(amt)), ("% եկամտից", fmt_pct(M.pct(amt, cur["REV"]))),
             ("Միջինը / ամիս", fmt_amd(amt / n))]
    if pv is not None:
        items.append(("Նախորդը", fmt_amd(pv) + " " + delta_pill(section, amt, pv)))
    grid = "".join(f'<div><div class="k">{k}</div><div class="v">{v}</div></div>' for k, v in items)
    st.markdown(f'<div class="drill-head" style="border-left:5px solid {SECTION_ACCENTS[section]}">'
                f'<div class="t">{meta["icon"]} {section}. {esc(meta["label"])}</div>'
                f'<div class="k">{esc(period)}</div><div class="grid">{grid}</div></div>',
                unsafe_allow_html=True)


def cost_drivers(df: pd.DataFrame, accent: str, title: str = "Ծախսերի շարժիչ ուժերը") -> None:
    """Symmetric HTML bar list: full names on the left, compact amount + share on the right."""
    d = df[df["amount"].abs() >= 0.5].copy()
    if d.empty:
        return
    d["abs"] = d["amount"].abs()
    d = d.sort_values("abs", ascending=False)
    top = d["abs"].max() or 1
    rows = []
    for _, r in d.iterrows():
        width = max(r["abs"] / top * 100, 1.5)
        neg = " neg" if r["amount"] < 0 else ""
        rows.append(
            f'<div class="drv"><div class="drv-top"><div class="drv-name"><span class="code">{esc(r["code"])}</span>'
            f'{esc(r["label"])}</div><div class="drv-val{neg}">{fmt_short(r["amount"])} · {fmt_pct(r["share"])}</div></div>'
            f'<div class="drv-bar"><span style="width:{width:.1f}%;background:{accent}"></span></div></div>')
    st.markdown(f'<div class="drv-card"><div class="drv-title">{esc(title)}</div>{"".join(rows)}</div>',
                unsafe_allow_html=True)


def _subitem_html(r, key_for_delta: str, n: int, share_label: str, accent: str, signed: bool = False) -> str:
    sign = ""
    if signed:
        sign = "+ " if r.get("sign", 1) > 0 else "− "
    neg = " neg" if r["amount"] < 0 else ""
    avg = f'<span class="avg">Միջինը՝ {fmt_short(r["amount"] / n)}/ամիս</span>' if n > 1 else ""
    prev_html = f'<span class="prev">Նախորդը՝ {fmt_amd(r["prev"])}</span>' if r["prev"] is not None else ""
    delta = delta_pill(key_for_delta, r["amount"], r["prev"]) if r["prev"] is not None else ""
    return (f'<div class="subc" style="--accent:{accent}"><div class="subc-top">'
            f'<div class="subc-name"><span class="code">{esc(r["code"])}</span>{esc(r["label"])}</div>'
            f'<div class="subc-pills"><span class="pill pct">{fmt_pct(r["share"])} {share_label}</span>'
            f'<span class="pill pct">{fmt_pct(r["rev_pct"], 2)} եկամտից</span></div></div>'
            f'<div class="subc-bot"><div class="subc-amt{neg}">{sign}{fmt_amd(r["amount"])}{avg}</div>'
            f'<div class="subc-cmp">{prev_html}{delta}</div></div></div>')


def subitem_cards(df: pd.DataFrame, section: str, n: int, accent: str) -> None:
    """Full-width sub-item cards: never wider than the viewport."""
    if df.empty:
        st.info("Այս բաժնում ընտրված ժամանակաշրջանի համար տվյալներ չկան։")
        return
    d = df.reindex(df["amount"].abs().sort_values(ascending=False).index)
    cards = "".join(_subitem_html(r, section, n, "բաժնից", accent) for _, r in d.iterrows())
    st.markdown(f'<div class="subc-list">{cards}</div>', unsafe_allow_html=True)


def metric_component_cards(df: pd.DataFrame, n: int, accent: str, base: str) -> None:
    """Components of a KPI drill; section components open their own drill-down."""
    label = "մետրիկից" if base == "metric" else "եկամտից"
    for _, r in df.iterrows():
        key = r["code"]
        html_ = _subitem_html(r, key, n, label, accent, signed=(base == "rev"))
        if key in C.SECTIONS:
            clickable(f"comp_{key}", html_, go_section, (key,))
        else:
            st.markdown(html_, unsafe_allow_html=True)


def metric_header(metric: str, cur: dict, prev: dict | None, period: str) -> None:
    title, icon, accent, _, _ = M.METRIC_DRILLS[metric]
    val = cur.get(metric, 0.0)
    pv = prev.get(metric) if prev else None
    n = max(cur.get("_n", 1), 1)
    items = [("Ընդամենը", fmt_amd(val)), ("% եկամտից", fmt_pct(M.pct(val, cur["REV"]))),
             ("Միջինը / ամիս", fmt_amd(val / n))]
    if pv is not None:
        items.append(("Նախորդը", fmt_amd(pv) + " " + delta_pill(metric, val, pv)))
    if metric == "PRIME":
        ok = (cur.get("PRIME_PCT") or 0) < C.BENCHMARKS["prime_pct"]
        items.append(("Նպատակ", f'<span class="pill {"okb" if ok else "badb"}">{"✓" if ok else "!"} &lt; 58%</span>'))
    grid = "".join(f'<div><div class="k">{k}</div><div class="v">{v}</div></div>' for k, v in items)
    neg = val < 0
    st.markdown(f'<div class="drill-head" style="border-left:5px solid {C.NEGATIVE if neg else accent}">'
                f'<div class="t">{icon} {esc(title)}</div>'
                f'<div class="k">{esc(period)}</div><div class="grid">{grid}</div></div>',
                unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Full statement
# ---------------------------------------------------------------------------
def statement_html(frame: pd.DataFrame, periods: list[str]) -> str:
    head = "<tr><th>Հոդված</th>" + "".join(f"<th>{esc(p)}</th><th>%</th>" for p in periods) + "</tr>"
    rows = []
    for _, r in frame.iterrows():
        style = r["style"]
        cells = [f"<td>{esc(r['label'])}</td>"]
        for p in periods:
            a, pc = r[f"{p}|amt"], r[f"{p}|pct"]
            if style == "header":
                cells.append("<td></td><td></td>")
            elif style == "ratio":
                txt = "—" if a is None or pd.isna(a) else (f"{a:.2f}x" if r["key"] == "MARKUP" else fmt_pct(a))
                cells.append(f"<td>{txt}</td><td></td>")
            else:
                neg = "neg" if a is not None and a < 0 else ""
                val = "" if a is None or (abs(a) < 0.5 and style == "item") else f"{a:,.0f}"
                cells.append(f'<td class="{neg}">{val}</td><td class="pc">{fmt_pct(pc) if val else ""}</td>')
        rows.append(f'<tr class="{style}">{"".join(cells)}</tr>')
    return f'<div class="tbl-wrap" style="max-height:72vh"><table class="pl">{head}{"".join(rows)}</table></div>'


def statement_xlsx(frame: pd.DataFrame, periods: list[str], brand: str, period_label: str) -> bytes:
    """Formatted Armenian P&L workbook."""
    buf = io.BytesIO()
    color = C.BRANDS[brand]["primary"]
    soft = C.BRANDS[brand]["soft"]
    with pd.ExcelWriter(buf, engine="xlsxwriter") as xw:
        wb = xw.book
        ws = wb.add_worksheet("P&L")
        xw.sheets["P&L"] = ws
        f_title = wb.add_format({"bold": True, "font_size": 15, "font_color": color})
        f_sub = wb.add_format({"italic": True, "font_color": "#64748B"})
        f_hdr = wb.add_format({"bold": True, "bg_color": color, "font_color": "#FFFFFF", "align": "center",
                               "valign": "vcenter", "border": 1, "text_wrap": True})
        f_lbl = {"header": wb.add_format({"bold": True, "bg_color": "#F1F5F9", "font_color": "#475569"}),
                 "section": wb.add_format({"bold": True, "bg_color": "#FAFAFA", "top": 1, "top_color": "#E2E8F0"}),
                 "item": wb.add_format({"indent": 2}),
                 "total": wb.add_format({"bold": True, "bg_color": soft, "top": 1, "bottom": 1}),
                 "ratio": wb.add_format({"italic": True, "font_color": "#64748B"})}
        f_amt = {"section": wb.add_format({"num_format": "#,##0;[Red]-#,##0", "bold": True, "bg_color": "#FAFAFA",
                                           "top": 1, "top_color": "#E2E8F0"}),
                 "item": wb.add_format({"num_format": "#,##0;[Red]-#,##0"}),
                 "total": wb.add_format({"num_format": "#,##0;[Red]-#,##0", "bold": True, "bg_color": soft,
                                         "top": 1, "bottom": 1}),
                 "header": wb.add_format({"bg_color": "#F1F5F9"})}
        f_pct = {"section": wb.add_format({"num_format": "0.0%", "font_color": "#64748B", "bg_color": "#FAFAFA",
                                           "top": 1, "top_color": "#E2E8F0"}),
                 "item": wb.add_format({"num_format": "0.0%", "font_color": "#64748B"}),
                 "total": wb.add_format({"num_format": "0.0%", "bold": True, "bg_color": soft, "top": 1, "bottom": 1}),
                 "header": wb.add_format({"bg_color": "#F1F5F9"})}
        f_ratio = wb.add_format({"num_format": "0.0%", "italic": True, "font_color": "#64748B"})
        f_markup = wb.add_format({"num_format": '0.00"x"', "italic": True, "font_color": "#64748B"})

        ws.write(0, 0, f"Հաշվետվություն եկամուտների եվ ծախսերի մասին — {C.BRANDS[brand]['label']}", f_title)
        ws.write(1, 0, f"Ժամանակաշրջան՝ {period_label} · ՀՀ Դրամ", f_sub)
        hr = 3
        ws.merge_range(hr, 0, hr + 1, 0, "Հոդված", f_hdr)
        for i, p in enumerate(periods):
            c = 1 + i * 2
            ws.merge_range(hr, c, hr, c + 1, p, f_hdr)
            ws.write(hr + 1, c, "ՀՀ Դրամ", f_hdr)
            ws.write(hr + 1, c + 1, "%", f_hdr)
        r0 = hr + 2
        for j, (_, r) in enumerate(frame.iterrows()):
            row = r0 + j
            style = r["style"]
            ws.write(row, 0, r["label"], f_lbl[style])
            for i, p in enumerate(periods):
                c = 1 + i * 2
                a, pc = r[f"{p}|amt"], r[f"{p}|pct"]
                if style == "ratio":
                    if a is not None and not pd.isna(a):
                        ws.write_number(row, c, float(a), f_markup if r["key"] == "MARKUP" else f_ratio)
                    continue
                if style == "header":
                    ws.write_blank(row, c, None, f_amt["header"])
                    ws.write_blank(row, c + 1, None, f_pct["header"])
                    continue
                ws.write_number(row, c, float(a or 0), f_amt[style])
                if pc is not None and not pd.isna(pc):
                    ws.write_number(row, c + 1, float(pc), f_pct[style])
                else:
                    ws.write_blank(row, c + 1, None, f_pct[style])
        ws.set_column(0, 0, 52)
        for i in range(len(periods)):
            ws.set_column(1 + i * 2, 1 + i * 2, 15)
            ws.set_column(2 + i * 2, 2 + i * 2, 7.5)
        ws.freeze_panes(r0, 1)
        ws.set_row(hr, 22)
        ws.hide_gridlines(2)
        ws.set_landscape()
        ws.fit_to_pages(1, 0)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Overview: revenue donut, profit simulator, spotlight pill
# ---------------------------------------------------------------------------
def _compact(x: float) -> str:
    a = abs(x)
    if a >= 1e9:
        return f"{x / 1e9:.2f}B ֏"
    if a >= 1e6:
        return f"{x / 1e6:.2f}M ֏"
    if a >= 1e3:
        return f"{x / 1e3:.0f}K ֏"
    return f"{x:,.0f} ֏"


def revenue_donut(cur: dict) -> go.Figure:
    slices = M.revenue_distribution(cur)
    fig = go.Figure(go.Pie(
        labels=[s["label"] for s in slices], values=[s["amount"] for s in slices],
        marker=dict(colors=[s["color"] for s in slices], line=dict(color="#FFFFFF", width=2)),
        hole=0.62, sort=False, direction="clockwise",
        # % of total revenue (not % of the pie, which differs when there is a loss)
        texttemplate=[fmt_pct(s["pct"]) for s in slices], textinfo="text", textposition="outside",
        textfont=dict(size=11), insidetextorientation="horizontal",
        customdata=[[fmt_amd(s["amount"]), fmt_pct(s["pct"])] for s in slices],
        hovertemplate="<b>%{label}</b><br>%{customdata[0]}<br>%{customdata[1]} ընդամենը եկամտից<extra></extra>",
    ))
    sub = "ԸՆԴԱՄԵՆԸ ԵԿԱՄՈՒՏ"
    if cur.get("NET", 0) < 0:
        sub += f"<br><span style='color:{C.NEGATIVE}'>Վնաս {_compact(cur['NET'])}</span>"
    fig.add_annotation(text=f"<b style='font-size:20px'>{_compact(cur['REV'])}</b><br>"
                            f"<span style='font-size:10px;color:#64748B'>{sub}</span>",
                       x=0.5, y=0.5, showarrow=False, font=dict(color=C.TEXT))
    fig.update_layout(height=360, margin=dict(l=40, r=40, t=30, b=30), showlegend=False,
                      paper_bgcolor="rgba(0,0,0,0)", separators=".,",
                      font=dict(family="Inter, 'Noto Sans Armenian', sans-serif", color=C.TEXT),
                      uniformtext=dict(minsize=9, mode="hide"))
    return fig


def donut_legend(cur: dict) -> None:
    items = "".join(
        f'<span class="lg"><i style="background:{s["color"]}"></i>{esc(s["label"])} <b>{fmt_pct(s["pct"])}</b></span>'
        for s in M.revenue_distribution(cur))
    st.markdown(f'<div class="legend-strip">{items}</div>', unsafe_allow_html=True)


SIM_KEYS = ("sim_rev", "sim_cogs", "sim_labor")


def _sim_reset() -> None:
    for k in SIM_KEYS:
        st.session_state[k] = 0.0


def profit_simulator(cur: dict) -> None:
    with st.container(key="simcard"):
        st.markdown('<div class="sim-title">🎯 Շահույթի արագ սիմուլյատոր <span>(Ի՞նչ կլինի, եթե...)</span></div>',
                    unsafe_allow_html=True)
        for k in SIM_KEYS:
            st.session_state.setdefault(k, 0.0)
        r = st.slider("Եկամտի փոփոխություն (%)", -20.0, 30.0, step=1.0, key="sim_rev", format="%+.0f%%")
        c = st.slider("Նյութածախսի (COGS) փոփոխություն (%)", -10.0, 10.0, step=0.5, key="sim_cogs", format="%+.1f%%")
        l = st.slider("Անձնակազմի ծախսերի փոփոխություն (%)", -10.0, 10.0, step=0.5, key="sim_labor", format="%+.1f%%")
        sim = M.simulate(cur, r / 100, c / 100, l / 100)
        d = sim["diff"]
        cls = "good" if d > 0.5 else ("bad" if d < -0.5 else "flat")
        neg = " neg" if sim["net"] < 0 else ""
        st.markdown(
            f'<div class="sim-result"><div><div class="k">Նոր կանխատեսվող զուտ շահույթ</div>'
            f'<div class="v{neg}">{fmt_amd(sim["net"])}</div></div>'
            f'<div><div class="k">Նոր շահութաբերություն</div><div class="v">{fmt_pct(sim["net_pct"])}</div></div>'
            f'<div><div class="k">Տարբերությունը փաստացիի համեմատ</div>'
            f'<div class="v diff {cls}">{fmt_amd(d, sign=True)}</div></div></div>'
            f'<div class="sim-note">Նյութածախսը և վաճառքից կախված ծախսերը (առաքում, POS, փաթեթավորում, '
            f'շրջանառության հարկ) փոխվում են եկամտի հետ, մյուս ծախսերը մնում են հաստատուն։</div>',
            unsafe_allow_html=True)
        st.button("↺ Վերականգնել (0%)", key="sim_reset", on_click=_sim_reset, type="tertiary")


def spotlight_pill(cur: dict, prev: dict | None) -> None:
    hit = M.spotlight(cur, prev)
    if not hit:
        return
    s = hit["section"]
    label = (f"⚡ Ուշադրություն․ {s}. {C.SECTIONS[s]['short']} աճել է +{hit['rel'] * 100:.1f}%-ով "
             f"({fmt_short(hit['prev'])} → {fmt_short(hit['cur'])}) ↗")
    st.button(label, key="spotlight", on_click=go_section, args=(s,))
