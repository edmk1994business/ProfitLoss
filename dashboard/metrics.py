"""P&L aggregation engine, CFO ratios and automated Armenian CFO alerts.

Rule: always sum AMD amounts first (across months and brands), then recompute
every ratio, margin and markup from the summed totals. Percentages are never
averaged.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C
from .data import PLData


# ---------------------------------------------------------------------------
# Selection helpers
# ---------------------------------------------------------------------------
def brand_list(brand: str) -> list[str]:
    return [C.BRAND_CHINA, C.BRAND_NANI] if brand == C.BRAND_ALL else [brand]


def populated_yms(data: PLData, brand: str) -> list[int]:
    m = data.months
    if m.empty:
        return []
    m = m[m["brand"].isin(brand_list(brand)) & m["has_data"]]
    return sorted(m["ym"].unique().tolist())


def ym_label(ym: int, short: bool = False) -> str:
    y, m = divmod(int(ym), 12)
    names = C.MONTHS_HY_SHORT if short else C.MONTHS_HY
    return f"{names[m]} {y}" if not short else f"{names[m]} {str(y)[2:]}"


def period_label(yms: list[int]) -> str:
    if not yms:
        return "—"
    a, b = min(yms), max(yms)
    if a == b:
        return ym_label(a)
    (ya, ma), (yb, mb) = divmod(a, 12), divmod(b, 12)
    if ya == yb:
        return f"{C.MONTHS_HY[ma]} – {C.MONTHS_HY[mb]} {ya}"
    return f"{ym_label(a)} – {ym_label(b)}"


def _filtered(data: PLData, brand: str, yms) -> pd.DataFrame:
    v = data.values
    if v.empty:
        return v
    return v[v["brand"].isin(brand_list(brand)) & v["ym"].isin(list(yms))]


# ---------------------------------------------------------------------------
# Core P&L math
# ---------------------------------------------------------------------------
def _safe_div(a, b):
    return a / b if b else None


def derive(raw: dict) -> dict:
    """Take summed AMD amounts per code and produce the full P&L incl. ratios."""
    g = lambda k: float(raw.get(k, 0.0) or 0.0)  # noqa: E731
    p = {k: float(v or 0.0) for k, v in raw.items()}
    rev = g("REV") if g("REV") else g("1") + g("2")
    s = {k: g(k) for k in C.SECTIONS}
    p["REV"] = rev
    p["GP"] = rev - s["3"]
    p["EBITDA"] = p["GP"] - sum(s[k] for k in C.OPEX_SECTIONS)
    p["EBIT"] = p["EBITDA"] - s["9"]
    p["EBT"] = p["EBIT"] - s["10"]
    p["TOTEXP"] = sum(s[k] for k in C.EXPENSE_SECTIONS)
    p["NET"] = p["GP"] - p["TOTEXP"]
    p["ALLCOST"] = s["3"] + p["TOTEXP"]          # = Revenue − Net profit
    # CFO metrics
    p["PRIME"] = s["3"] + s["5"]
    rent = g("4.1")
    p["CTRL"] = p["GP"] - (s["5"] + (s["4"] - rent) + s["6"] + s["7"] + s["8"])
    variable = sum(g(c) for c in C.VARIABLE_COST_CODES)
    fixed = p["TOTEXP"] - variable
    p["FIXED"] = fixed
    p["VARIABLE"] = variable
    cm = _safe_div(rev - s["3"] - variable, rev)
    p["CM_PCT"] = cm
    p["BREAKEVEN"] = (fixed / cm) if cm and cm > 0 else None
    p["SAFETY_PCT"] = _safe_div(rev - p["BREAKEVEN"], rev) if p["BREAKEVEN"] else None
    # Ratios (recomputed from totals)
    p["GP_PCT"] = _safe_div(p["GP"], rev)
    p["MARKUP"] = _safe_div(rev, s["3"])
    p["EBITDA_PCT"] = _safe_div(p["EBITDA"], rev)
    p["EBIT_PCT"] = _safe_div(p["EBIT"], rev)
    p["EBT_PCT"] = _safe_div(p["EBT"], rev)
    p["NET_PCT"] = _safe_div(p["NET"], rev)
    p["PRIME_PCT"] = _safe_div(p["PRIME"], rev)
    p["CTRL_PCT"] = _safe_div(p["CTRL"], rev)
    p["RENT_PCT"] = _safe_div(rent, rev)
    p["DELIVERY_PCT"] = _safe_div(g("4.20"), rev)
    p["COGS_PCT"] = _safe_div(s["3"], rev)
    p["LABOR_PCT"] = _safe_div(s["5"], rev)
    p["TOTEXP_PCT"] = _safe_div(p["TOTEXP"], rev)
    p["ALLCOST_PCT"] = _safe_div(p["ALLCOST"], rev)
    p["TAX_PCT"] = _safe_div(s["11"], rev)
    return p


def pnl(data: PLData, brand: str, yms) -> dict | None:
    """Aggregated P&L for a brand selection over a set of months. None if no data."""
    yms = list(yms or [])
    if not yms:
        return None
    v = _filtered(data, brand, yms)
    if v.empty:
        return None
    raw = v.groupby("code")["amount"].sum().to_dict()
    out = derive(raw)
    present = populated_yms(data, brand)
    out["_months"] = [y for y in yms if y in present]
    out["_n"] = len(out["_months"])
    if out["_n"] == 0:
        return None
    return out


def monthly(data: PLData, brand: str, yms) -> pd.DataFrame:
    """One row per populated month with every derived metric."""
    present = set(populated_yms(data, brand))
    rows = []
    for ym in sorted(yms):
        if ym not in present:
            continue
        p = pnl(data, brand, [ym])
        if p:
            p = {k: v for k, v in p.items() if not k.startswith("_")}
            p["ym"] = ym
            p["label"] = ym_label(ym, short=True)
            rows.append(p)
    return pd.DataFrame(rows)


def pct(value, base):
    return value / base if base else None


def delta(cur, prev):
    """(absolute Δ, relative Δ or None)."""
    if cur is None or prev is None:
        return None, None
    d = cur - prev
    rel = d / abs(prev) if prev else None
    return d, rel


def is_good(key: str, d: float | None) -> bool | None:
    if d is None or abs(d) < 1e-9:
        return None
    up_good = key in C.GOOD_UP
    return (d > 0) == up_good


# ---------------------------------------------------------------------------
# Section drill-down
# ---------------------------------------------------------------------------
def sub_codes(data: PLData, brand: str, section: str) -> list[str]:
    codes = set()
    for b in brand_list(brand):
        codes |= {c for c in data.labels.get(b, {}) if c.startswith(section + ".")}
    codes |= {c for c in C.SUB_ITEMS if c.startswith(section + ".")}
    return sorted(codes, key=lambda c: int(c.split(".")[1]))


def item_label(data: PLData, brand: str, code: str) -> str:
    if code in C.SUB_ITEMS and brand == C.BRAND_ALL:
        return C.SUB_ITEMS[code]
    for b in brand_list(brand):
        lab = data.labels.get(b, {}).get(code)
        if lab and lab != code:
            return lab.strip()
    return C.SUB_ITEMS.get(code) or C.SECTIONS.get(code, {}).get("label") or C.DERIVED_LABELS.get(code, code)


def section_breakdown(data: PLData, brand: str, section: str, yms, cmp_yms=None) -> pd.DataFrame:
    """Sub-items of a section with signed contribution, share and prior-period delta."""
    codes = sub_codes(data, brand, section)

    def signed(yms_):
        if not yms_:
            return {}
        v = _filtered(data, brand, yms_)
        out = {}
        for c in codes + [section]:
            amt = 0.0
            for b in brand_list(brand):
                sign = data.signs.get(b, {}).get(c, 1) if section == "3" and c != "3.1" and c != "3" else 1
                amt += sign * v[(v["brand"] == b) & (v["code"] == c)]["amount"].sum()
            out[c] = float(amt)
        return out

    cur = signed(yms)
    prev = signed(cmp_yms) if cmp_yms else {}
    total = cur.get(section, 0.0)
    rev = (pnl(data, brand, yms) or {}).get("REV", 0.0)
    rows = []
    for c in codes:
        a = cur.get(c, 0.0)
        pa = prev.get(c) if prev else None
        if abs(a) < 0.5 and (pa is None or abs(pa) < 0.5):
            continue
        d, rel = delta(a, pa)
        rows.append(dict(code=c, label=item_label(data, brand, c), amount=a,
                         share=pct(a, total), rev_pct=pct(a, rev), prev=pa, d=d, rel=rel))
    unalloc = total - sum(cur.get(c, 0.0) for c in codes)
    if abs(unalloc) > 1 and total:
        rows.append(dict(code="—", label="Չբաշխված / ճշգրտում", amount=unalloc, share=pct(unalloc, total),
                         rev_pct=pct(unalloc, rev), prev=None, d=None, rel=None))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Automated CFO alerts
# ---------------------------------------------------------------------------
def _fmt(x: float) -> str:
    return f"{x:,.0f} ֏"


def _pctf(x) -> str:
    return "—" if x is None else f"{x * 100:.1f}%"


def _spikes(data: PLData, b: str, months: list[int]) -> list[tuple]:
    """Line items (sections 4–11) that jumped above their trailing average for one brand."""
    present = populated_yms(data, b)
    item_codes = [c for c in data.values["code"].unique() if "." in c and c.split(".")[0] in C.EXPENSE_SECTIONS]
    out = []
    for ym in months:
        if ym not in present:
            continue
        trailing = [y for y in present if y < ym][-C.SPIKE_TRAILING_MONTHS:]
        if not trailing:
            continue
        cur = _filtered(data, b, [ym]).groupby("code")["amount"].sum()
        hist = _filtered(data, b, trailing).groupby("code")["amount"].sum() / len(trailing)
        for c in item_codes:
            a, h = float(cur.get(c, 0.0)), float(hist.get(c, 0.0))
            if a - h < C.SPIKE_MIN_AMOUNT:
                continue
            if (h >= C.SPIKE_MIN_BASE and a > h * (1 + C.SPIKE_THRESHOLD)) or \
                    (h < C.SPIKE_MIN_BASE and a >= C.SPIKE_NEW_ITEM_AMOUNT):
                out.append((a - h, ym, c, a, h, b))
    return out


def alerts(data: PLData, brand: str, yms, cmp_yms=None) -> list[dict]:
    """Return a list of {level: 'bad'|'warn'|'good'|'info', text: str} in Armenian."""
    out: list[dict] = []
    p = pnl(data, brand, yms)
    if not p:
        return out
    present = populated_yms(data, brand)
    months = p["_months"]
    B = C.BENCHMARKS

    # --- Net loss months & causes -------------------------------------
    for ym in months:
        m = pnl(data, brand, [ym])
        if not m or m["NET"] >= 0:
            continue
        trailing = [y for y in present if y < ym][-C.SPIKE_TRAILING_MONTHS:]
        cause = ""
        if brand == C.BRAND_ALL:
            parts = []
            for b in (C.BRAND_CHINA, C.BRAND_NANI):
                mb = pnl(data, b, [ym])
                if mb:
                    parts.append(f"{C.BRANDS[b]['label']}՝ {_fmt(mb['NET'])}")
            cause = " Ըստ բրենդների՝ " + "; ".join(parts) + "։" if parts else ""
        elif trailing:
            t = pnl(data, brand, trailing)
            n = len(trailing)
            avg_rev = t["REV"] / n
            rev_chg = pct(m["REV"] - avg_rev, avg_rev)
            cost_chg = {k: m[k] - t[k] / n for k in ["3"] + C.EXPENSE_SECTIONS}
            worst = max(cost_chg.items(), key=lambda kv: kv[1])
            parts = []
            if rev_chg is not None and rev_chg < -0.05:
                parts.append(f"եկամտի անկում {_pctf(abs(rev_chg))}-ով նախորդ {n} ամսվա միջինի համեմատ")
            if worst[1] > 0:
                parts.append(f"«{C.SECTIONS[worst[0]]['short']}» բաժնի աճ +{_fmt(worst[1])}")
            if parts:
                cause = " Հիմնական պատճառը՝ " + "; ".join(parts) + "։"
        else:
            cause = " Նախորդ ամիսների տվյալներ չկան համեմատության համար։"
        out.append(dict(level="bad", text=(
            f"**{ym_label(ym)}** — զուտ վնաս **{_fmt(m['NET'])}** "
            f"(շահութաբերություն {_pctf(m['NET_PCT'])}).{cause}")))

    # --- Prime cost ------------------------------------------------------
    if p["PRIME_PCT"] is not None:
        if p["PRIME_PCT"] > B["prime_pct"]:
            out.append(dict(level="bad", text=(
                f"Առաջնային ինքնարժեքը (Prime Cost) կազմում է **{_pctf(p['PRIME_PCT'])}**՝ գերազանցելով "
                f"{_pctf(B['prime_pct'])} չափանիշը (նյութածախս {_pctf(p['COGS_PCT'])} + անձնակազմ {_pctf(p['LABOR_PCT'])})։")))
        else:
            out.append(dict(level="good", text=(
                f"Prime Cost-ը **{_pctf(p['PRIME_PCT'])}** է՝ {_pctf(B['prime_pct'])} չափանիշի սահմաններում։")))
        bad_months = [ym for ym in months if ((pnl(data, brand, [ym]) or {}).get("PRIME_PCT") or 0) > B["prime_pct"]]
        if len(months) > 1 and bad_months:
            out.append(dict(level="warn", text=(
                "Prime Cost > 58% ամիսներ՝ " + ", ".join(ym_label(y) for y in bad_months) + "։")))

    # --- Rent & delivery -------------------------------------------------
    if p["RENT_PCT"] is not None and p["RENT_PCT"] > B["rent_pct"]:
        out.append(dict(level="warn", text=(
            f"Վարձակալության բեռը **{_pctf(p['RENT_PCT'])}** է (չափանիշ < {_pctf(B['rent_pct'])})։")))
    if p["DELIVERY_PCT"] is not None and p["DELIVERY_PCT"] > B["delivery_pct"]:
        out.append(dict(level="warn", text=(
            f"Առաքման միջնորդավճարները կազմում են եկամտի **{_pctf(p['DELIVERY_PCT'])}**-ը "
            f"({_fmt(p.get('4.20', 0))})։ Դիտարկեք ուղիղ պատվերների խթանում կամ գնային ճշգրտում առաքման մենյուում։")))

    # --- Sub-item spikes vs trailing average (always per brand) --------
    spikes = []
    for b in brand_list(brand):
        spikes += _spikes(data, b, months)
    spikes.sort(key=lambda x: x[0], reverse=True)
    seen = set()
    for inc, ym, c, a, h, b in spikes:
        if (b, c) in seen:
            continue  # one alert per brand + line item: its largest spike
        seen.add((b, c))
        if len(seen) > C.MAX_SPIKE_ALERTS:
            break
        if h >= C.SPIKE_MIN_BASE:
            tail = (f"ինչը {_pctf((a - h) / h)}-ով բարձր է նախորդ {C.SPIKE_TRAILING_MONTHS} "
                    f"ամսվա միջինից ({_fmt(h)})։")
        else:
            tail = f"նախկինում գրեթե զրոյական ծախս (միջինը՝ {_fmt(h)})՝ նոր/միանվագ ծախս։"
        who = f"[{C.BRANDS[b]['label']}] " if brand == C.BRAND_ALL else ""
        out.append(dict(level="warn", text=(
            f"{who}**{c} {item_label(data, b, c)}** — {ym_label(ym)}՝ {_fmt(a)}, {tail}"), code=c))

    # --- Positive / comparison highlights -----------------------------
    if cmp_yms:
        q = pnl(data, brand, cmp_yms)
        if q:
            d, rel = delta(p["REV"], q["REV"])
            if rel is not None and abs(rel) >= 0.03:
                lvl = "good" if rel > 0 else "warn"
                word = "աճել" if rel > 0 else "նվազել"
                out.append(dict(level=lvl, text=(
                    f"Եկամուտը {word} է **{_pctf(abs(rel))}**-ով համեմատվող ժամանակաշրջանի նկատմամբ ({_fmt(d)})։")))
            dn = (p["NET_PCT"] or 0) - (q["NET_PCT"] or 0)
            if abs(dn) >= 0.01:
                lvl = "good" if dn > 0 else "warn"
                out.append(dict(level=lvl, text=(
                    f"Զուտ շահութաբերությունը փոխվել է **{dn * 100:+.1f} պ.կ.**՝ {_pctf(q['NET_PCT'])} → {_pctf(p['NET_PCT'])}։")))
    if p["NET"] > 0 and p["NET_PCT"] is not None and p["NET_PCT"] >= B["net_pct"]:
        out.append(dict(level="good", text=f"Զուտ շահութաբերությունը **{_pctf(p['NET_PCT'])}** է՝ առողջ մակարդակում։"))
    if p.get("BREAKEVEN"):
        lvl = "good" if p["REV"] >= p["BREAKEVEN"] else "bad"
        per_month = p["BREAKEVEN"] / max(p["_n"], 1)
        out.append(dict(level=lvl, text=(
            f"Անվնասաբերության շեմը՝ **{_fmt(per_month)} / ամիս** "
            f"(անվտանգության պաշար {_pctf(p['SAFETY_PCT'])})։")))
    order = {"bad": 0, "warn": 1, "info": 2, "good": 3}
    out.sort(key=lambda a: order[a["level"]])
    return out


# ---------------------------------------------------------------------------
# Full statement table
# ---------------------------------------------------------------------------
def statement_rows(data: PLData, brand: str) -> list[tuple[str, str, str]]:
    """(key, style, label) rows in display order, incl. extra codes found in sheets."""
    rows = []
    known = {k for k, _ in C.STATEMENT_ORDER}
    for key, style in C.STATEMENT_ORDER:
        if key.startswith("H:"):
            rows.append((key, style, key[2:]))
            continue
        if style == "section":
            rows.append((key, style, f"{key}. {C.SECTIONS[key]['label']}"))
            for c in sub_codes(data, brand, key):
                if c not in known:
                    rows.append((c, "item", f"{c}. {item_label(data, brand, c)}"))
            continue
        if style == "item":
            rows.append((key, style, f"{key}. {item_label(data, brand, key)}"))
            continue
        rows.append((key, style, C.DERIVED_LABELS.get(key, key)))
    return _reorder(rows)


def _reorder(rows):
    """Sort item rows numerically inside each block between non-item rows."""
    final, buf = [], []
    for r in rows:
        if r[1] == "item":
            buf.append(r)
            continue
        if buf:
            final += sorted(buf, key=lambda x: int(x[0].split(".")[1]))
            buf = []
        final.append(r)
    final += sorted(buf, key=lambda x: int(x[0].split(".")[1]))
    return final


def statement(data: PLData, brand: str, yms) -> tuple[pd.DataFrame, list[str]]:
    """Wide statement: rows = P&L lines, columns = month amounts/% + total.

    Returns (frame, column month labels). Frame columns:
      key, style, label, then for each month '<label>|amt', '<label>|pct', then 'Total|amt', 'Total|pct'
    """
    present = set(populated_yms(data, brand))
    months = [y for y in sorted(yms) if y in present]
    periods = [(ym_label(y), [y]) for y in months]
    if len(months) > 1:
        periods.append(("Ընդամենը", months))
    rows = statement_rows(data, brand)
    frame = {"key": [r[0] for r in rows], "style": [r[1] for r in rows], "label": [r[2] for r in rows]}
    for name, ys in periods:
        p = pnl(data, brand, ys) or {}
        rev = p.get("REV", 0.0)
        amts, pcts = [], []
        for key, style, _ in rows:
            if style == "header":
                amts.append(None); pcts.append(None)  # noqa: E702
            elif style == "ratio":
                amts.append(p.get(key)); pcts.append(None)  # noqa: E702
            else:
                a = p.get(key, 0.0)
                amts.append(a)
                pcts.append(pct(a, rev))
        frame[f"{name}|amt"] = amts
        frame[f"{name}|pct"] = pcts
    df = pd.DataFrame(frame)
    # hide unknown, empty helper lines (e.g. an unlabeled "1.3" row in a workbook)
    amt_cols = [c for c in df.columns if c.endswith("|amt")]
    empty = df[amt_cols].fillna(0).abs().sum(axis=1) < 0.5
    unknown = (df["style"] == "item") & ~df["key"].isin(list(C.SUB_ITEMS))
    df = df[~(empty & unknown)].reset_index(drop=True)
    return df, [n for n, _ in periods]


def brand_comparison(data: PLData, yms) -> pd.DataFrame:
    rows = []
    for b in (C.BRAND_CHINA, C.BRAND_NANI):
        present = set(populated_yms(data, b))
        ys = [y for y in yms if y in present]
        p = pnl(data, b, ys)
        if p:
            rows.append(dict(brand=b, label=C.BRANDS[b]["label"], **{k: v for k, v in p.items() if not k.startswith("_")},
                             n=len(ys)))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Overview helpers: revenue distribution, spotlight, simulator
# ---------------------------------------------------------------------------
DONUT_GROUPS = [
    # label, codes, colour
    ("3. Նյութածախս (COGS)", ["3"], "#F59E0B"),
    ("4. Արտադրական ծախսեր", ["4"], "#EF4444"),
    ("5. Անձնակազմի ծախսեր", ["5"], "#8B5CF6"),
    ("6. Մարքեթինգ", ["6"], "#EC4899"),
    ("8 + 10. Բանկային ծախսեր և տոկոսներ", ["8", "10"], "#3B82F6"),
    ("11. Հարկեր", ["11"], "#D97706"),
    ("7 + 9. Ներկայացուցչական և այլ", ["7", "9"], "#14B8A6"),
]


def revenue_distribution(p: dict) -> list[dict]:
    """Slices of total revenue: cost groups + net profit (when positive)."""
    rev = p.get("REV") or 0.0
    out = []
    for label, codes, color in DONUT_GROUPS:
        amt = sum(p.get(c, 0.0) for c in codes)
        if amt > 0:
            out.append(dict(label=label, amount=amt, pct=pct(amt, rev), color=color, codes=codes))
    if p.get("NET", 0) > 0:
        out.append(dict(label="Զուտ Շահույթ", amount=p["NET"], pct=pct(p["NET"], rev), color="#10B981", codes=[]))
    return out


SPOTLIGHT_MIN_REL = 0.15
SPOTLIGHT_MIN_AMOUNT = 50_000


def spotlight(cur: dict, prev: dict | None) -> dict | None:
    """Expense section (3–11) with the largest % increase vs the comparison period (> +15%)."""
    if not prev:
        return None
    best = None
    for s in ["3"] + C.EXPENSE_SECTIONS:
        a, b = cur.get(s, 0.0), prev.get(s, 0.0)
        if b <= 0 or a - b < SPOTLIGHT_MIN_AMOUNT:
            continue
        rel = (a - b) / b
        if rel > SPOTLIGHT_MIN_REL and (best is None or rel > best["rel"]):
            best = dict(section=s, rel=rel, cur=a, prev=b)
    return best


def simulate(p: dict, rev_chg: float, cogs_chg: float, labor_chg: float) -> dict:
    """What-if on the selected period.

    Revenue moves by rev_chg; COGS follows volume (× (1+rev_chg)) and then its own
    price change; sales-linked costs (VARIABLE_COST_CODES) follow revenue; labour
    moves by labor_chg; every other cost stays fixed.
    """
    rev = p["REV"]
    cogs = p.get("3", 0.0)
    labor = p.get("5", 0.0)
    variable = p.get("VARIABLE", 0.0)
    other = p["TOTEXP"] - labor - variable           # fixed part of sections 4–11 excl. labour
    new_rev = rev * (1 + rev_chg)
    new_cogs = cogs * (1 + rev_chg) * (1 + cogs_chg)
    new_labor = labor * (1 + labor_chg)
    new_var = variable * (1 + rev_chg)
    new_net = new_rev - new_cogs - new_labor - new_var - other
    return dict(rev=new_rev, net=new_net, net_pct=pct(new_net, new_rev), diff=new_net - p["NET"],
                cogs=new_cogs, labor=new_labor)


# ---------------------------------------------------------------------------
# KPI metric drill-downs (Prime Cost, Gross Profit, EBITDA, expenses, net ...)
# ---------------------------------------------------------------------------
# key -> (title, icon, accent, components, base)
#   components: list of (code, sign) where +1 adds to the metric and −1 subtracts
#   base: "metric" -> share shown as % of the metric; "rev" -> % of revenue
_COST_4_11 = [(s, 1) for s in C.EXPENSE_SECTIONS]
METRIC_DRILLS = {
    "PRIME": ("Առաջնային ինքնարժեք (Prime Cost)", "⚖️", "#EA580C", [("3", 1), ("5", 1)], "metric"),
    "GP": ("Համախառն շահույթ", "📗", "#0E9F6E", [("1", 1), ("2", 1), ("3", -1)], "rev"),
    "EBITDA": ("EBITDA", "📘", "#2563EB", [("GP", 1)] + [(s, -1) for s in C.OPEX_SECTIONS], "rev"),
    "TOTEXP": ("Գործառնական և այլ ծախսեր (Բաժին 4–11)", "🧮", "#DC2626", _COST_4_11, "metric"),
    "ALLCOST": ("Ընդամենը բոլոր ծախսերը (COGS + Բաժին 4–11)", "🧾", "#7F1D1D", [("3", 1)] + _COST_4_11, "metric"),
    "NET": ("Զուտ շահույթ / վնաս", "🎯", "#10B981", [("REV", 1), ("3", -1)] + [(s, -1) for s in C.EXPENSE_SECTIONS], "rev"),
}


def component_label(code: str) -> str:
    if code in C.SECTIONS:
        return C.SECTIONS[code]["label"]
    return C.DERIVED_LABELS.get(code, code)


def metric_breakdown(data: PLData, brand: str, metric: str, yms, cmp_yms=None) -> pd.DataFrame:
    """Components of a KPI with signed contribution, shares and prior-period delta."""
    _, _, _, comps, base = METRIC_DRILLS[metric]
    cur = pnl(data, brand, yms) or {}
    prev = pnl(data, brand, cmp_yms) if cmp_yms else None
    total = cur.get(metric, 0.0)
    rev = cur.get("REV", 0.0)
    rows = []
    for code, sign in comps:
        a = cur.get(code, 0.0)
        pa = prev.get(code) if prev else None
        if abs(a) < 0.5 and (pa is None or abs(pa) < 0.5):
            continue
        d, rel = delta(a, pa)
        share = pct(a, total) if base == "metric" else pct(a, rev)
        rows.append(dict(code=code, label=component_label(code), amount=a, sign=sign, share=share,
                         rev_pct=pct(a, rev), prev=pa, d=d, rel=rel))
    return pd.DataFrame(rows)
