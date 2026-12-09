"""Excel ingestion: Dropbox download with offline fallback + dynamic P&L parser.

The parser never relies on fixed column letters. It finds the month headers
(row ~4), takes the "ՀՀ Դրամ" column under each month, then walks the rows
and identifies every line by its item code (col A/B) or, for code-less totals,
by its Armenian label.

Output is a tidy long table (brand, year, month, code, amount) so that any
period / brand combination can be aggregated by summing AMD amounts first and
recomputing every ratio afterwards.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd
import requests

from . import config as C

ERROR_STRINGS = {"#DIV/0!", "#VALUE!", "#REF!", "#N/A", "#NAME?", "#NUM!", "#NULL!"}
CODE_RE = re.compile(r"^\d{1,2}(\.\d{1,2})?$")
YEAR_RE = re.compile(r"(20\d{2})")
PL_SHEET_RE = re.compile(r"p\s*&\s*l", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def normalize_url(url: str) -> str:
    """Force Dropbox links to direct-download mode (dl=1)."""
    if not url:
        return url
    url = url.strip()
    if "dropbox.com" in url:
        if "dl=0" in url:
            url = url.replace("dl=0", "dl=1")
        elif "dl=1" not in url:
            url += ("&" if "?" in url else "?") + "dl=1"
    return url


def to_number(value) -> float:
    """Coerce Excel values to float. Errors, blanks and text become 0.0."""
    if value is None or isinstance(value, bool):
        return 0.0
    if isinstance(value, (int, float)):
        f = float(value)
        return 0.0 if f != f or f in (float("inf"), float("-inf")) else f
    s = str(value).strip()
    if not s or s.upper() in ERROR_STRINGS or s.startswith("#"):
        return 0.0
    s = s.replace(" ", "").replace(" ", "").replace(",", "")
    try:
        return float(s)
    except ValueError:
        return 0.0


def normalize_code(value) -> str | None:
    """'4․10․' / '1.1' / 3 / '1․1' -> '4.10' / '1.1' / '3' / '1.1'."""
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    s = str(value).strip()
    s = s.replace("․", ".").replace("։", ".").replace(",", ".").replace(" ", "")
    s = s.rstrip(".")
    return s if CODE_RE.match(s) else None


def normalize_label(value) -> str:
    s = str(value or "").replace("․", ".").replace(" ", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def detect_month(text) -> tuple[int, int | None] | None:
    """Return (month, year|None) when a cell looks like an Armenian month header."""
    if not isinstance(text, str):
        return None
    t = normalize_label(text)
    if t.startswith("ընդամենը"):
        return None
    for stem, month in C.MONTH_STEMS:
        if t.startswith(stem):
            m = YEAR_RE.search(t)
            return month, (int(m.group(1)) if m else None)
    return None


def sheet_brand(sheet_name: str, source: str) -> str | None:
    """Classify a sheet into a brand, or None when it is not a P&L tab."""
    name = sheet_name.lower()
    if not PL_SHEET_RE.search(name) or not YEAR_RE.search(name):
        return None
    if "nani" in name or "նանի" in name:
        return C.BRAND_NANI
    if source == "nani" and not any(k in name for k in ("china", "չայնա")):
        return C.BRAND_NANI
    return C.BRAND_CHINA


# ---------------------------------------------------------------------------
# Result container
# ---------------------------------------------------------------------------
@dataclass
class PLData:
    values: pd.DataFrame            # brand, year, month, ym, code, amount, sheet
    months: pd.DataFrame            # brand, year, month, ym, has_data, sheet
    labels: dict = field(default_factory=dict)       # brand -> code -> label
    signs: dict = field(default_factory=dict)        # brand -> code -> +1/-1 (within its section)
    issues: list = field(default_factory=list)       # parser notes
    sources: list = field(default_factory=list)      # human readable source info
    loaded_at: str = ""

    @property
    def brands(self) -> list[str]:
        return sorted(self.months["brand"].unique().tolist()) if not self.months.empty else []


# ---------------------------------------------------------------------------
# Sheet parser
# ---------------------------------------------------------------------------
def _find_month_columns(ws, sheet_year: int | None):
    """Scan the first rows for month headers. Returns header_row, [(col, month, year, header_year)]."""
    best_row, best = None, []
    for r in range(1, min(ws.max_row, 15) + 1):
        found = []
        for c in range(1, ws.max_column + 1):
            det = detect_month(ws.cell(r, c).value)
            if det:
                found.append((c, det[0], det[1]))
        if len(found) > len(best):
            best_row, best = r, found
    cols = []
    for c, month, hdr_year in best:
        if C.YEAR_SOURCE == "sheet" and sheet_year:
            year = sheet_year
        else:
            year = hdr_year or sheet_year
        if year:
            cols.append((c, month, year, hdr_year))
    return best_row, cols


def _row_identity(ws, r: int):
    """Return (code, label) for row r. Code from col A/B, label from first text cell in A–G."""
    code, label = None, None
    for c in range(1, 8):
        v = ws.cell(r, c).value
        if v is None or (isinstance(v, str) and not v.strip()):
            continue
        if code is None and c <= 2:
            nc = normalize_code(v)
            if nc:
                code = nc
                continue
        if label is None and isinstance(v, str):
            label = v.strip()
    return code, label


def map_rows(ws, header_row: int) -> tuple[dict[str, int], dict[str, str]]:
    """Map every P&L line to its row: item codes, plus code-less totals by label."""
    row_map: dict[str, int] = {}
    labels: dict[str, str] = {}
    current_section: str | None = None
    for r in range(header_row + 1, ws.max_row + 1):
        code, label = _row_identity(ws, r)
        nl = normalize_label(label)
        if code is None:
            if not nl:
                continue
            if nl.startswith(C.SKIP_LABEL_PREFIXES) or any(nl == h for h in C.HEADER_LABELS):
                continue
            key = next((v for k, v in C.TOTAL_LABELS.items() if nl.startswith(k)), None)
            if key:
                row_map.setdefault(key, r)
                current_section = None
                continue
            # Code-less line inside a section (e.g. Nani "Այլ եկամուտների ինքնարժեք"
            # sits where ChinaTown has 3.2) -> give it the next free sub-code.
            if current_section:
                n = 1
                while f"{current_section}.{n}" in row_map:
                    n += 1
                code = f"{current_section}.{n}"
            else:
                continue
        if "." not in code:
            current_section = code
        if code in row_map:
            continue
        row_map[code] = r
        labels[code] = label or C.SUB_ITEMS.get(code) or C.SECTIONS.get(code, {}).get("label", code)

    return row_map, labels


def parse_sheet(ws, brand: str, issues: list) -> tuple[list[dict], list[dict], dict]:
    sheet_year_m = YEAR_RE.search(ws.title)
    sheet_year = int(sheet_year_m.group(1)) if sheet_year_m else None
    header_row, month_cols = _find_month_columns(ws, sheet_year)
    if not month_cols:
        issues.append(f"«{ws.title}»: ամիսների վերնագրեր չեն գտնվել, թերթը բաց է թողնված։")
        return [], [], {}

    hdr_years = {hy for _, _, _, hy in month_cols if hy}
    if sheet_year and hdr_years and hdr_years != {sheet_year}:
        used = sorted({y for _, _, y, _ in month_cols})
        issues.append(
            f"«{ws.title.strip()}»: թերթի անվան տարին ({sheet_year}) չի համընկնում ամիսների "
            f"վերնագրերի տարվա հետ ({', '.join(map(str, sorted(hdr_years)))}). "
            f"Օգտագործված է՝ {', '.join(map(str, used))} (config.YEAR_SOURCE = \"{C.YEAR_SOURCE}\")."
        )

    row_map, labels = map_rows(ws, header_row)

    missing = [s for s in C.SECTIONS if s not in row_map]
    if missing:
        issues.append(f"«{ws.title.strip()}»: չգտնված բաժիններ՝ {', '.join(missing)} (հաշվարկվում են որպես 0)։")

    values, months = [], []
    for col, month, year, _ in month_cols:
        vals = {code: to_number(ws.cell(r, col).value) for code, r in row_map.items()}
        rev = vals.get("REV", vals.get("1", 0.0) + vals.get("2", 0.0))
        exp = vals.get("TOTEXP", sum(vals.get(s, 0.0) for s in C.EXPENSE_SECTIONS))
        has_data = rev > 0 or exp > 0
        months.append(dict(brand=brand, year=year, month=month, ym=year * 12 + month - 1,
                           has_data=has_data, sheet=ws.title.strip()))
        for code, amount in vals.items():
            values.append(dict(brand=brand, year=year, month=month, ym=year * 12 + month - 1,
                               code=code, amount=amount, sheet=ws.title.strip()))
    return values, months, labels


def _section3_sign(values: pd.DataFrame, brand: str) -> int:
    """ChinaTown: 3 = 3.1 − 3.2 (adjustment). Nani: 3 = 3.1 + other-income COGS. Detect which."""
    v = values[values["brand"] == brand].pivot_table(index="ym", columns="code", values="amount", aggfunc="sum")
    if not {"3", "3.1", "3.2"} <= set(v.columns):
        return -1
    v = v[(v["3.2"].abs() > 0)]
    if v.empty:
        return -1
    err_minus = (v["3"] - (v["3.1"] - v["3.2"])).abs().sum()
    err_plus = (v["3"] - (v["3.1"] + v["3.2"])).abs().sum()
    return 1 if err_plus < err_minus else -1


def parse_workbook(content: bytes, source: str = "primary") -> PLData:
    wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=False)
    all_values, all_months, labels, issues = [], [], {}, []
    for ws in wb.worksheets:
        brand = sheet_brand(ws.title, source)
        if brand is None:
            continue
        v, m, lab = parse_sheet(ws, brand, issues)
        all_values += v
        all_months += m
        for code, l in lab.items():
            labels.setdefault(brand, {}).setdefault(code, l)
    values = pd.DataFrame(all_values, columns=["brand", "year", "month", "ym", "code", "amount", "sheet"])
    months = pd.DataFrame(all_months, columns=["brand", "year", "month", "ym", "has_data", "sheet"])
    return PLData(values=values, months=months, labels=labels, issues=issues)


def merge(parts: list[PLData]) -> PLData:
    """Combine several workbooks. A (brand, month) already populated is never overwritten."""
    months = pd.concat([p.months for p in parts], ignore_index=True) if parts else pd.DataFrame()
    values = pd.concat([p.values for p in parts], ignore_index=True) if parts else pd.DataFrame()
    issues, labels, sources = [], {}, []
    for p in parts:
        issues += p.issues
        sources += p.sources
        for b, d in p.labels.items():
            for k, l in d.items():
                labels.setdefault(b, {}).setdefault(k, l)
    if not months.empty:
        # keep, per brand+month, the first populated record (else the first one)
        months["_order"] = range(len(months))
        months = months.sort_values(["brand", "ym", "has_data", "_order"], ascending=[True, True, False, True])
        keep = months.drop_duplicates(["brand", "ym"], keep="first")
        values = values.merge(keep[["brand", "ym", "sheet"]], on=["brand", "ym", "sheet"], how="inner")
        months = keep.drop(columns="_order").sort_values(["brand", "ym"]).reset_index(drop=True)
    out = PLData(values=values, months=months, labels=labels, issues=issues, sources=sources)
    return out


def finalize(data: PLData) -> PLData:
    v = data.values
    if not v.empty:
        # if duplicate (brand, ym, code) rows exist (two workbooks), keep the first
        v = v.drop_duplicates(["brand", "ym", "code"], keep="first").reset_index(drop=True)
        data.values = v
        for b in v["brand"].unique():
            data.signs[b] = {"3.2": _section3_sign(v, b)}
    data.loaded_at = datetime.now().strftime("%d.%m.%Y %H:%M")
    return data


# ---------------------------------------------------------------------------
# Download with fallback
# ---------------------------------------------------------------------------
def download(url: str, timeout: int = 30) -> bytes:
    resp = requests.get(normalize_url(url), timeout=timeout, headers={"User-Agent": "pl-dashboard/1.0"})
    resp.raise_for_status()
    content = resp.content
    if not content.startswith(b"PK"):
        raise ValueError("Ներբեռնված ֆայլը Excel (.xlsx) չէ")
    return content


def read_local(paths: list[Path]) -> tuple[bytes, Path] | None:
    for p in paths:
        if p.exists():
            return p.read_bytes(), p
    return None


def fetch_source(url: str, fallback_key: str) -> tuple[bytes | None, str]:
    """Try Dropbox first, then local copies in data/. Returns (bytes, description)."""
    err = None
    if url:
        try:
            content = download(url)
            try:  # refresh the offline copy so the next outage still has recent data
                target = C.LOCAL_FALLBACKS[fallback_key][0]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
            except OSError:
                pass
            return content, "Dropbox"
        except Exception as exc:  # network, HTTP, bad file
            err = str(exc)
    local = read_local(C.LOCAL_FALLBACKS.get(fallback_key, []))
    if local:
        content, path = local
        note = f"տեղային պատճեն՝ data/{path.name}"
        if err:
            note += " (Dropbox-ը հասանելի չէ)"
        return content, note
    return None, f"աղբյուրը հասանելի չէ{': ' + err if err else ''}"


def load_all(primary_url: str, nani_url: str = "") -> PLData:
    parts: list[PLData] = []
    errors = []
    for url, key in ((primary_url, "primary"), (nani_url, "nani")):
        if key == "nani" and not nani_url and not read_local(C.LOCAL_FALLBACKS["nani"]):
            continue
        content, note = fetch_source(url, key)
        if content is None:
            errors.append(note)
            continue
        try:
            p = parse_workbook(content, source=key)
        except Exception as exc:
            errors.append(f"{key}: {exc}")
            continue
        p.sources.append(("Հիմնական ֆայլ" if key == "primary" else "Նանի ֆայլ") + " — " + note)
        parts.append(p)
    data = finalize(merge(parts)) if parts else PLData(values=pd.DataFrame(), months=pd.DataFrame())
    data.issues = errors + data.issues
    return data
