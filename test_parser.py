"""Reconcile the parser and P&L engine against the workbook's own numbers.

Run:  pytest -q tests/            (or)  python tests/test_parser.py [path/to.xlsx]

For every P&L sheet, every month column and every line it checks:
  * section totals == sum of their sub-items (3 = 3.1 ∓ 3.2)
  * recomputed REV, GP, EBITDA, EBIT, TOTEXP, NET == the sheet's own cells
  * recomputed % of revenue, Gross margin %, Markup, EBITDA %, Net margin % == the sheet's ratio cells
  * the sheet's annual total column == the engine's range total over the populated months
  * unfilled months (#DIV/0!, blanks, zeros) are flagged as not populated
"""
from __future__ import annotations

import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dashboard import config as C  # noqa: E402
from dashboard import data as D  # noqa: E402
from dashboard import metrics as M  # noqa: E402

DEFAULT_XLSX = ROOT / "data" / "P-L-China.xlsx"
TOL_AMD = 1.0       # ֏
TOL_RATIO = 1e-6
NOTES: list[str] = []  # workbook typos found (not parser errors)

RATIO_ROWS = {  # label prefix -> metric key
    "համախառն շահույթ (%)": "GP_PCT",
    "առեվտրային մարժա": "MARKUP",
    "ebitda շահույթ": "EBITDA_PCT",
    "շահույթաբերությունը": "NET_PCT",
    "շահութաբերությունը": "NET_PCT",
}
SHEET_TOTALS = ["REV", "GP", "EBITDA", "EBIT", "TOTEXP", "NET"]


def reconcile(path: Path) -> tuple[int, list[str]]:
    content = path.read_bytes()
    data = D.finalize(D.merge([D.parse_workbook(content)]))
    wb = openpyxl.load_workbook(path, data_only=True)
    wbf = openpyxl.load_workbook(path)  # formulas, to spot hard-typed % cells
    checks, errors = 0, []

    for ws in wb.worksheets:
        brand = D.sheet_brand(ws.title, "primary")
        if brand is None:
            continue
        sheet_year = int(D.YEAR_RE.search(ws.title).group(1))
        _, cols = D._find_month_columns(ws, sheet_year)
        total_col = None
        for c in range(1, ws.max_column + 1):
            v = ws.cell(4, c).value
            if isinstance(v, str) and D.normalize_label(v).startswith("ընդամենը"):
                total_col = c
        header_row, _ = D._find_month_columns(ws, sheet_year)
        rows, _ = D.map_rows(ws, header_row)
        for r in range(header_row + 1, ws.max_row + 1):
            code, label = D._row_identity(ws, r)
            nl = D.normalize_label(label)
            for pref, key in RATIO_ROWS.items():
                if code is None and nl.startswith(pref):
                    rows.setdefault(key, r)
        wsf = wbf[ws.title]

        populated = []
        for col, month, year, _ in cols:
            ym = year * 12 + month - 1
            mrow = data.months[(data.months.brand == brand) & (data.months.ym == ym)].iloc[0]
            rev_cell = D.to_number(ws.cell(rows["REV"], col).value)
            exp_cell = D.to_number(ws.cell(rows["TOTEXP"], col).value)
            expect_pop = rev_cell > 0 or exp_cell > 0
            checks += 1
            if bool(mrow.has_data) != expect_pop:
                errors.append(f"{ws.title} {M.ym_label(ym)}: has_data={mrow.has_data}, expected {expect_pop}")
            if not expect_pop:
                if M.pnl(data, brand, [ym]) is not None:
                    errors.append(f"{ws.title} {M.ym_label(ym)}: unfilled month returned a P&L")
                continue
            populated.append(ym)
            p = M.pnl(data, brand, [ym])

            # 1) native totals
            for key in SHEET_TOTALS:
                if key not in rows:
                    continue
                cell = D.to_number(ws.cell(rows[key], col).value)
                checks += 1
                if abs(cell - p[key]) > TOL_AMD:
                    errors.append(f"{ws.title} {M.ym_label(ym)} {key}: sheet {cell:,.2f} vs engine {p[key]:,.2f}")
            # 2) every coded line read exactly + its % of revenue
            for code, r in rows.items():
                if not D.CODE_RE.match(code):
                    continue
                cell = D.to_number(ws.cell(r, col).value)
                checks += 1
                if abs(cell - p.get(code, 0.0)) > TOL_AMD:
                    errors.append(f"{ws.title} {M.ym_label(ym)} {code}: sheet {cell:,.2f} vs engine {p.get(code, 0):,.2f}")
                pc = ws.cell(r, col + 1).value
                is_formula = str(wsf.cell(r, col + 1).value or "").startswith("=")
                if isinstance(pc, (int, float)) and code.split(".")[0] not in ("1", "2", "3"):
                    checks += 1
                    mine = M.pct(p.get(code, 0.0), p["REV"]) or 0.0
                    if not is_formula and abs(pc - mine) > 1e-4:
                        NOTES.append(f"{ws.title.strip()} {M.ym_label(ym)} {code} %: typed constant {pc:.4f} "
                                     f"in the workbook; true share is {mine:.4f} (dashboard uses the true share)")
                    elif abs(pc - mine) > 1e-4:
                        errors.append(f"{ws.title} {M.ym_label(ym)} {code} %: sheet {pc:.5f} vs engine {mine:.5f}")
            # 3) section totals == sum of sub-items
            for sec in C.SECTIONS:
                subs = [c for c in rows if c.startswith(sec + ".")]
                if not subs or sec not in rows:
                    continue
                total = 0.0
                for c in subs:
                    sign = data.signs[brand].get(c, 1) if sec == "3" and c != "3.1" else 1
                    total += sign * p.get(c, 0.0)
                checks += 1
                if abs(total - p.get(sec, 0.0)) > TOL_AMD:
                    errors.append(f"{ws.title} {M.ym_label(ym)} section {sec}: subs {total:,.2f} vs total {p[sec]:,.2f}")
            # 4) ratio rows
            for key in set(RATIO_ROWS.values()):
                if key not in rows:
                    continue
                cell = ws.cell(rows[key], col).value
                if not isinstance(cell, (int, float)):
                    continue
                checks += 1
                if abs(cell - (p[key] or 0)) > TOL_RATIO * max(1, abs(cell)):
                    errors.append(f"{ws.title} {M.ym_label(ym)} {key}: sheet {cell:.6f} vs engine {p[key]:.6f}")

        # 5) annual total column == range total of populated months
        if total_col and populated:
            tot = M.pnl(data, brand, populated)
            for key in SHEET_TOTALS + [c for c in rows if D.CODE_RE.match(c)]:
                if key not in rows:
                    continue
                cell = D.to_number(ws.cell(rows[key], total_col).value)
                checks += 1
                if abs(cell - tot.get(key, 0.0)) > max(TOL_AMD, abs(cell) * 1e-9):
                    errors.append(f"{ws.title} ANNUAL {key}: sheet {cell:,.2f} vs engine {tot.get(key, 0):,.2f}")
    return checks, errors


def test_workbook_reconciles():
    checks, errors = reconcile(DEFAULT_XLSX)
    assert checks > 500
    assert not errors, "\n".join(errors[:50])


def test_consolidation_sums_amounts_then_recomputes_ratios():
    data = D.finalize(D.merge([D.parse_workbook(DEFAULT_XLSX.read_bytes())]))
    china = M.populated_yms(data, C.BRAND_CHINA)
    nani = M.populated_yms(data, C.BRAND_NANI)
    allp = M.pnl(data, C.BRAND_ALL, sorted(set(china) | set(nani)))
    a, b = M.pnl(data, C.BRAND_CHINA, china), M.pnl(data, C.BRAND_NANI, nani)
    for k in ("REV", "GP", "TOTEXP", "NET", "PRIME"):
        assert abs(allp[k] - (a[k] + b[k])) < 1
    assert abs(allp["NET_PCT"] - (a["NET"] + b["NET"]) / (a["REV"] + b["REV"])) < 1e-12


def test_helpers():
    assert D.normalize_code("4․10․") == "4.10"
    assert D.normalize_code(3) == "3"
    assert D.normalize_code("1․1") == "1.1"
    assert D.to_number("#DIV/0!") == 0.0
    assert D.to_number(None) == 0.0
    assert D.detect_month("Փետերվար 2024") == (2, 2024)
    assert D.detect_month("ԸՆԴԱՄԵՆԸ 2024") is None
    assert D.normalize_url("https://www.dropbox.com/x?rlkey=a&dl=0").endswith("dl=1")


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_XLSX
    n, errs = reconcile(path)
    print(f"{n} checks, {len(errs)} errors")
    for note in NOTES:
        print("  ⚠", note)
    for e in errs[:100]:
        print("  ✗", e)
    sys.exit(1 if errs else 0)
