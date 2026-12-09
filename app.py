"""Executive Restaurant P&L Dashboard — ChinaTown & Nani.

Run locally:  streamlit run app.py
"""
from __future__ import annotations

import streamlit as st

from dashboard import config as C
from dashboard import data as D
from dashboard import metrics as M
from dashboard import periods as P
from dashboard import ui as U

st.set_page_config(page_title="P&L · ChinaTown & Nani", page_icon="📊", layout="wide",
                   initial_sidebar_state="auto")


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
def _secret(name: str, default: str = "") -> str:
    try:
        return str(st.secrets.get(name, default) or default)
    except Exception:  # no secrets.toml
        return default


@st.cache_data(ttl=C.CACHE_TTL_SECONDS, show_spinner="Տվյալները բեռնվում են…")
def get_data(primary_url: str, nani_url: str) -> D.PLData:
    return D.load_all(primary_url, nani_url)


if st.query_params.get("refresh") == "1":
    st.cache_data.clear()
    del st.query_params["refresh"]

data = get_data(D.normalize_url(_secret("PL_URL", C.PL_URL)), D.normalize_url(_secret("NANI_PL_URL", C.NANI_PL_URL)))

if data.months.empty or not M.populated_yms(data, C.BRAND_ALL):
    U.inject_css(C.BRAND_CHINA)
    st.error("Տվյալներ չեն գտնվել։ Ստուգեք Dropbox հղումը կամ տեղադրեք ֆայլը `data/` թղթապանակում։")
    for msg in data.issues:
        st.caption(msg)
    st.stop()

# ---------------------------------------------------------------------------
# Sidebar · 1. Brand
# ---------------------------------------------------------------------------
brand_options = [b for b in (C.BRAND_CHINA, C.BRAND_NANI) if M.populated_yms(data, b)]
if len(brand_options) > 1:
    brand_options.append(C.BRAND_ALL)
if st.session_state.get("brand") not in brand_options:
    st.session_state["brand"] = brand_options[0]

with U.sidebar_card(1, "Բրենդ", "Brand"):
    logos = "".join(f'<img src="{U.logo_data_uri(C.BRANDS[b]["logo"])}" title="{C.BRANDS[b]["label_en"]}"/>'
                    for b in (C.BRAND_CHINA, C.BRAND_NANI) if b in brand_options)
    st.markdown(f'<div class="sb-logo-row">{logos}</div>', unsafe_allow_html=True)
    brand = st.segmented_control("Բրենդ", brand_options, key="brand", label_visibility="collapsed",
                                 format_func=lambda b: C.BRANDS[b]["label"]) or brand_options[0]

U.inject_css(brand)

# 2–4. Year / Period / Comparison
sel = P.render_controls(data, brand, U.sidebar_card)

def refresh_data() -> None:
    st.cache_data.clear()


with st.sidebar:
    st.button("↻ Թարմացնել տվյալները", width="stretch", on_click=refresh_data, key="sb_refresh")
    with st.expander("ℹ️ Տվյալների աղբյուր և նշումներ"):
        for s in data.sources:
            st.caption("📁 " + s)
        st.caption(f"Թարմացվել է՝ {data.loaded_at} · քեշ՝ {C.CACHE_TTL_SECONDS // 60} րոպե")
        for msg in data.issues:
            st.caption("⚠️ " + msg)

if not sel.yms:
    st.warning("Ընտրված բրենդի համար լրացված ամիսներ չկան։")
    st.stop()

cur = M.pnl(data, brand, sel.yms)
prev = M.pnl(data, brand, sel.cmp_yms) if sel.cmp_yms else None

# ---------------------------------------------------------------------------
# Header & navigation
# ---------------------------------------------------------------------------
st.markdown('<div id="page-top"></div>', unsafe_allow_html=True)
U.masthead(brand, sel.label, sel.cmp_label, P.CMP_SHORT.get(sel.cmp_mode, ""), data.loaded_at)
P.render_topbar(data, brand_options, sel, refresh_data)

if st.session_state.get("nav") not in U.NAV_LABELS:
    st.session_state["nav"] = U.NAV_OVERVIEW
nav = st.segmented_control("Բաժին", list(U.NAV_LABELS), key="nav", format_func=U.NAV_LABELS.get,
                           label_visibility="collapsed") or U.NAV_OVERVIEW

# ---------------------------------------------------------------------------
# 1. Overview
# ---------------------------------------------------------------------------
if nav == U.NAV_OVERVIEW:
    U.scroll_to_top("page-top")
    sub = f"{cur['_n']} ամիս" + (" · ընդամենը" if cur["_n"] > 1 else "")
    U.heading("Գլխավոր ցուցանիշներ", sub)
    U.kpi_grid(cur, prev)
    U.spotlight_pill(cur, prev)

    d_col, s_col = st.columns([1, 1], gap="medium")
    with d_col:
        with st.container(key="donutcard"):
            st.markdown('<div class="donut-title">Եկամտի 100%-ի բաշխումը</div>', unsafe_allow_html=True)
            U.show(U.revenue_donut(cur))
            U.donut_legend(cur)
    with s_col:
        U.profit_simulator(cur)

    U.heading("Գործառնական և արդյունավետության ցուցանիշներ", "ինչպես է հաշվարկվում՝ յուրաքանչյուր քարտի ներքևում")
    U.ops_metrics(cur, prev)

    left, right = st.columns([1.35, 1], gap="medium")
    with left:
        U.show(U.waterfall(cur, brand))
    with right:
        U.heading("Վերլուծություն և ազդանշաններ")
        U.alerts_panel(M.alerts(data, brand, sel.yms, sel.cmp_yms))

    U.heading("P&L Բաժիններ", "սեղմեք քարտին՝ մանրամասն վերլուծության համար")
    U.section_cards(cur, prev)

# ---------------------------------------------------------------------------
# 2. Section drill-down
# ---------------------------------------------------------------------------
elif nav == U.NAV_DRILL:
    st.markdown('<div id="drill-top"></div>', unsafe_allow_html=True)
    U.scroll_to_top("drill-top")
    st.button("← Վերադառնալ ընդհանուր ակնարկին", key="back_overview", type="tertiary",
              on_click=U.go_nav, args=(U.NAV_OVERVIEW,))
    sections = [s for s in C.SECTIONS if abs(cur.get(s, 0)) > 0 or s in C.CARD_SECTIONS]
    options = list(M.METRIC_DRILLS) + sections

    def _fmt_option(k: str) -> str:
        if k in M.METRIC_DRILLS:
            title, icon, *_ = M.METRIC_DRILLS[k]
            return f"{icon} {title}"
        return f"{C.SECTIONS[k]['icon']} {k}. {C.SECTIONS[k]['label']}"

    if st.session_state.get("section") not in options:
        st.session_state["section"] = "4"
    section = st.selectbox("Բաժին / ցուցանիշ", options, key="section", format_func=_fmt_option)
    period_txt = sel.label + (f" · համեմատ. {sel.cmp_label}" if sel.cmp_label else "")
    n_months = max(cur.get("_n", 1), 1)
    trend_yms = sel.yms if sel.is_range else P.year_months(data, brand, sel.year)

    if section in M.METRIC_DRILLS:
        _, _, accent, _, base = M.METRIC_DRILLS[section]
        U.metric_header(section, cur, prev, period_txt)
        df = M.metric_breakdown(data, brand, section, sel.yms, sel.cmp_yms)
        c1, c2 = st.columns([1, 1], gap="medium")
        with c1:
            if section == "NET":
                U.show(U.waterfall(cur, brand))
            else:
                U.cost_drivers(df, accent, "Բաղադրիչներ")
        with c2:
            U.show(U.drill_trend(data, brand, section, trend_yms, accent))
        U.heading("Բաղադրիչներ", "սեղմեք բաժնի քարտին՝ նրա մանրամասների համար")
        U.metric_component_cards(df, n_months, accent, base)
    else:
        U.drill_header(section, cur, prev, period_txt)
        df = M.section_breakdown(data, brand, section, sel.yms, sel.cmp_yms)
        accent = U.SECTION_ACCENTS[section]
        c1, c2 = st.columns([1, 1], gap="medium")
        with c1:
            U.cost_drivers(df, accent, "Եկամտի աղբյուրներ" if C.SECTIONS[section]["kind"] == "rev"
                           else "Ծախսերի շարժիչ ուժերը")
        with c2:
            U.show(U.drill_trend(data, brand, section, trend_yms, accent))
        U.heading("Ենթահոդվածներ", "բաժնի կառուցվածքը և փոփոխությունը")
        U.subitem_cards(df, section, n_months, accent)
        if section == "3":
            st.caption("Բաժին 3-ը ընթերցվում է անմիջապես աղյուսակից։ Չայնաթաուն՝ 3 = 3.1 − 3.2 (ճշգրտում), "
                       "Նանի՝ 3 = 3.1 + այլ եկամուտների ինքնարժեք։")
        related = [a for a in M.alerts(data, brand, sel.yms, sel.cmp_yms)
                   if a.get("code", "").split(".")[0] == section]
        if related:
            U.heading("Ազդանշաններ այս բաժնում")
            U.alerts_panel(related)

# ---------------------------------------------------------------------------
# 3. Monthly trends & brand comparison
# ---------------------------------------------------------------------------
elif nav == U.NAV_TRENDS:
    U.scroll_to_top("page-top")
    trend_yms = sel.yms if sel.is_range else P.year_months(data, brand, sel.year)
    mdf = M.monthly(data, brand, trend_yms)
    if not sel.is_range:
        st.caption(f"Մեկ ամսվա ռեժիմ․ ցուցադրվում են {sel.year} թ. բոլոր լրացված ամիսները։")
    U.show(U.trend_chart(mdf, brand))
    a, b = st.columns(2, gap="medium")
    with a:
        U.show(U.cost_structure_chart(mdf))
    with b:
        U.show(U.margins_chart(mdf, brand))

    U.heading("Չայնաթաուն vs Նանի", "բրենդների համեմատություն")
    scope = st.segmented_control("Շրջանակ", ["sel", "all"], default="sel", key="cmp_scope",
                                 format_func={"sel": "Ընտրված ժամանակաշրջան", "all": "Ամբողջ հասանելի պատմությունը"}.get,
                                 label_visibility="collapsed") or "sel"
    if scope == "sel":
        cmp_yms = trend_yms
    else:
        cmp_yms = M.populated_yms(data, C.BRAND_ALL)
    bc = M.brand_comparison(data, cmp_yms)
    if bc.empty:
        st.info("Համեմատության համար տվյալներ չկան։")
    else:
        if len(bc) < 2:
            st.caption("Ընտրված ժամանակաշրջանում տվյալներ ունի միայն մեկ բրենդ։")
        cols = st.columns(len(bc), gap="small")
        for col, (_, r) in zip(cols, bc.iterrows()):
            with col:
                st.markdown(
                    f'<div class="kpi" style="--accent:{C.BRANDS[r["brand"]]["primary"]}">'
                    f'<div class="lbl"><span>{r["label"]} · {int(r["n"])} ամիս</span>'
                    f'<span class="pill pct">Զուտ {U.fmt_pct(r["NET_PCT"])}</span></div>'
                    f'<div class="val">{U.fmt_amd(r["REV"])}</div>'
                    f'<div class="foot"><span class="prev">Զուտ շահույթ՝ {U.fmt_amd(r["NET"])}</span>'
                    f'<span class="prev">Prime {U.fmt_pct(r["PRIME_PCT"])}</span></div></div>',
                    unsafe_allow_html=True)
        U.show(U.brand_compare_chart(bc))
        a, b = st.columns(2, gap="medium")
        with a:
            U.show(U.brand_monthly_chart(data, cmp_yms, "REV", "Եկամուտ ըստ ամիսների"))
        with b:
            U.show(U.brand_monthly_chart(data, cmp_yms, "NET_PCT", "Զուտ մարժա % ըստ ամիսների"))

# ---------------------------------------------------------------------------
# 4. Full statement & export
# ---------------------------------------------------------------------------
else:
    U.scroll_to_top("page-top")
    frame, periods = M.statement(data, brand, sel.yms)
    top_l, top_r = st.columns([3, 1])
    with top_l:
        U.heading("Ամբողջական P&L հաշվետվություն", f"{C.BRANDS[brand]['label']} · {sel.label} · ՀՀ Դրամ")
    with top_r:
        xlsx = U.statement_xlsx(frame, periods, brand, sel.label)
        fname = f"PL_{C.BRANDS[brand]['label_en'].replace(' ', '').replace('+', '_')}_{sel.label.replace(' ', '_')}.xlsx"
        st.download_button("⬇️ Ներբեռնել Excel", xlsx, file_name=fname, width="stretch",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    st.markdown(U.statement_html(frame, periods), unsafe_allow_html=True)
    st.caption("Բոլոր %-ները և մարժաները վերահաշվարկվում են գումարված ՀՀ դրամային արժեքներից (միջինացված տոկոսներ չեն օգտագործվում)։")
