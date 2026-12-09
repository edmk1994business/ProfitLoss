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
            _ensure("month", months, months[-1])
            ym = st.selectbox("Ամիս", months, key="month", format_func=M.ym_label)
            yms = [ym]
        else:
            if len(months) == 1:
                st.caption(f"Միայն մեկ լրացված ամիս՝ {M.ym_label(months[0])}")
                yms = months
            else:
                cur = st.session_state.get("range")
                if not (isinstance(cur, tuple) and cur[0] in months and cur[1] in months):
                    st.session_state["range"] = (months[0], months[-1])
                a, b = st.select_slider("Միջակայք", options=months, key="range",
                                        format_func=lambda y: M.ym_label(y, short=True))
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
