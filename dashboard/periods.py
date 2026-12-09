"""Year selector, Single-Month vs Month-Range mode, and MoM / YoY comparison windows."""
from __future__ import annotations

from dataclasses import dataclass

import streamlit as st

from . import config as C
from . import metrics as M
from .data import PLData

MODE_SINGLE = "single"
MODE_RANGE = "range"
CMP_PRIOR = "prior"
CMP_YOY = "yoy"
CMP_NONE = "none"

MODE_LABELS = {MODE_SINGLE: "Մեկ ամիս", MODE_RANGE: "Ամիսների միջակայք"}
CMP_LABELS = {CMP_PRIOR: "Նախորդ ժամանակաշրջան", CMP_YOY: "Անցյալ տարվա նույն ժամանակաշրջան", CMP_NONE: "Առանց համեմատության"}
CMP_SHORT = {CMP_PRIOR: "MoM", CMP_YOY: "YoY", CMP_NONE: "—"}


@dataclass
class Selection:
    brand: str
    year: int | None
    mode: str
    yms: list[int]                 # selected populated months
    cmp_mode: str
    cmp_yms: list[int] | None      # populated comparison months, None if unavailable
    years: list[int]

    @property
    def label(self) -> str:
        return M.period_label(self.yms)

    @property
    def cmp_label(self) -> str:
        if not self.cmp_yms:
            return ""
        return M.period_label(self.cmp_yms)

    @property
    def is_range(self) -> bool:
        return len(self.yms) > 1


# ---------------------------------------------------------------------------
# Pure logic (unit-testable)
# ---------------------------------------------------------------------------
def available_years(data: PLData, brand: str) -> list[int]:
    return sorted({ym // 12 for ym in M.populated_yms(data, brand)})


def year_months(data: PLData, brand: str, year: int) -> list[int]:
    return [ym for ym in M.populated_yms(data, brand) if ym // 12 == year]


def comparison_window(data: PLData, brand: str, yms: list[int], mode: str) -> list[int] | None:
    """Prior N consecutive calendar months (MoM) or same months a year earlier (YoY).

    Only populated months are kept; returns None when nothing is populated, so
    the UI hides the comparison badge gracefully.
    """
    if not yms or mode == CMP_NONE:
        return None
    present = set(M.populated_yms(data, brand))
    if mode == CMP_PRIOR:
        start, end = min(yms), max(yms)
        n = end - start + 1
        window = list(range(start - n, start))
    else:
        window = [ym - 12 for ym in yms]
    window = [ym for ym in window if ym in present]
    return window or None


# ---------------------------------------------------------------------------
# Sidebar widgets (cards 2–4). Card 1 (brand) is rendered by app.py.
# ---------------------------------------------------------------------------
def _ensure(key, options, default):
    if st.session_state.get(key) not in options:
        st.session_state[key] = default


def render_controls(data: PLData, brand: str, card) -> Selection:
    """Render Year / Period / Comparison cards. `card` is ui.sidebar_card."""
    years = available_years(data, brand)
    if not years:
        return Selection(brand, None, MODE_SINGLE, [], CMP_NONE, None, [])

    # 2. Year ---------------------------------------------------------------
    with card(2, "Տարի", "Year"):
        _ensure("year", years, years[-1])
        year = st.segmented_control("Տարի", years, key="year", label_visibility="collapsed",
                                    format_func=str) or years[-1]

    months = year_months(data, brand, year)

    # 3. Period -------------------------------------------------------------
    with card(3, "Ժամանակաշրջան", "Period"):
        _ensure("mode", list(MODE_LABELS), MODE_RANGE)
        mode = st.segmented_control("Ռեժիմ", list(MODE_LABELS), key="mode",
                                    format_func=MODE_LABELS.get, label_visibility="collapsed") or MODE_RANGE
        if mode == MODE_SINGLE:
            # canonical value lives in a plain key ("month") that survives reruns where
            # the widget is not drawn; the widget itself uses "sb_month"
            _ensure("month", months, months[-1])
            st.session_state["sb_month"] = st.session_state["month"]
            ym = st.selectbox("Ամիս", months, key="sb_month", format_func=M.ym_label,
                              on_change=_sync("sb_month", "month"))
            yms = [ym]
        else:
            if len(months) == 1:
                st.caption(f"Միայն մեկ լրացված ամիս՝ {M.ym_label(months[0])}")
                yms = months
            else:
                cur = st.session_state.get("range")
                if not (isinstance(cur, (tuple, list)) and len(cur) == 2 and cur[0] in months and cur[1] in months):
                    st.session_state["range"] = (months[0], months[-1])
                ra, rb = st.session_state["range"]
                # keyed by its own value: Streamlit keeps range sliders reliable only when
                # the value comes from `value=`; a new key per value lets the top bar drive it
                sk = f"sb_range_{ra}_{rb}"
                a, b = st.select_slider("Միջակայք", options=months, value=(ra, rb), key=sk,
                                        format_func=lambda y: M.ym_label(y, short=True),
                                        on_change=_sync(sk, "range"))
                yms = [y for y in months if a <= y <= b]
            st.caption(f"Լրացված ամիսներ՝ {len(months)} · ընտրված՝ {len(yms)}")

    # 4. Comparison ---------------------------------------------------------
    with card(4, "Համեմատություն", "Comparison"):
        _ensure("cmp", list(CMP_LABELS), CMP_PRIOR)
        cmp_mode = st.radio("Համեմատություն", list(CMP_LABELS), key="cmp",
                            format_func=CMP_LABELS.get, label_visibility="collapsed")
        cmp_yms = comparison_window(data, brand, yms, cmp_mode)
        if cmp_mode != CMP_NONE:
            if cmp_yms:
                st.caption(f"Համեմատվում է՝ **{M.period_label(cmp_yms)}**")
            else:
                st.caption("Համեմատության ժամանակաշրջանի տվյալները բացակայում են։")

    return Selection(brand, year, mode, yms, cmp_mode, cmp_yms, years)


# ---------------------------------------------------------------------------
# Top control bar (main page). Mirrors the sidebar 1-to-1.
#
# Streamlit forbids two widgets with the same key, so every top-bar widget has
# its own "tb_*" key. Before rendering, each one is seeded from the canonical
# sidebar key; its on_change callback writes back to the canonical key, so the
# next rerun updates the sidebar and the whole app.
# ---------------------------------------------------------------------------
def _sync(src: str, dst: str):
    def cb():
        val = st.session_state.get(src)
        if val is not None:
            st.session_state[dst] = tuple(val) if isinstance(val, list) else val
    return cb


def _sync_range():
    a, b = st.session_state.get("tb_start"), st.session_state.get("tb_end")
    if a is None or b is None:
        return
    if a > b:
        a, b = b, a
    st.session_state["range"] = (a, b)


def _toggle_panel():
    st.session_state["show_period_panel"] = not st.session_state.get("show_period_panel", False)


def _seed(tb_key: str, canonical: str, options=None):
    val = st.session_state.get(canonical)
    if options is not None and val not in options:
        return
    st.session_state[tb_key] = val


def render_topbar(data: PLData, brand_options: list[str], sel: Selection, on_refresh) -> None:
    """Brand pills · clickable period button · refresh, plus the inline period panel."""
    _seed("tb_brand", "brand", brand_options)
    with st.container(horizontal=True, key="topbar", vertical_alignment="center"):
        st.segmented_control("Բրենդ", brand_options, key="tb_brand", label_visibility="collapsed",
                             format_func=lambda b: C.BRANDS[b]["label"], on_change=_sync("tb_brand", "brand"))
        arrow = "▴" if st.session_state.get("show_period_panel") else "▾"
        cmp_txt = f" · ⇄ {CMP_SHORT[sel.cmp_mode]}" if sel.cmp_yms else ""
        st.button(f"📅 {sel.label}{cmp_txt} {arrow}", key="tb_period", on_click=_toggle_panel)
        st.button("↻", key="tb_refresh", help="Թարմացնել տվյալները", on_click=on_refresh)

    if not st.session_state.get("show_period_panel") or not sel.years:
        return

    with st.container(key="period_panel"):
        c1, c2 = st.columns([1, 1.4], gap="medium")
        with c1:
            _seed("tb_year", "year", sel.years)
            st.segmented_control("Տարի", sel.years, key="tb_year", format_func=str,
                                 on_change=_sync("tb_year", "year"))
            _seed("tb_mode", "mode", list(MODE_LABELS))
            st.segmented_control("Ռեժիմ", list(MODE_LABELS), key="tb_mode", format_func=MODE_LABELS.get,
                                 on_change=_sync("tb_mode", "mode"))
        with c2:
            months = year_months(data, sel.brand, sel.year)
            if sel.mode == MODE_SINGLE:
                _seed("tb_month", "month", months)
                st.selectbox("Ամիս", months, key="tb_month", format_func=M.ym_label,
                             on_change=_sync("tb_month", "month"))
            else:
                start, end = min(sel.yms), max(sel.yms)
                st.session_state["tb_start"], st.session_state["tb_end"] = start, end
                a, b = st.columns(2, gap="small")
                with a:
                    st.selectbox("Սկիզբ", months, key="tb_start", format_func=M.ym_label, on_change=_sync_range)
                with b:
                    st.selectbox("Ավարտ", months, key="tb_end", format_func=M.ym_label, on_change=_sync_range)
            _seed("tb_cmp", "cmp", list(CMP_LABELS))
            st.radio("Համեմատություն", list(CMP_LABELS), key="tb_cmp", format_func=CMP_LABELS.get,
                     horizontal=True, on_change=_sync("tb_cmp", "cmp"))
        st.button("✓ Փակել", key="tb_close", on_click=_toggle_panel, type="tertiary")
