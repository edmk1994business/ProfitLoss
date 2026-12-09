"""Static configuration: data sources, brand palettes, Armenian P&L schema, CFO benchmarks.

Everything that a non-developer may want to tweak lives here, so the other
modules never need hard-coded labels, colours or thresholds.
"""
from __future__ import annotations

from pathlib import Path

# ---------------------------------------------------------------------------
# Paths & data sources
# ---------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
DATA_DIR = ROOT_DIR / "data"

# Primary workbook (ChinaTown, may also contain the "Nani" tabs).
PL_URL = (
    "https://www.dropbox.com/scl/fi/wtz8kvhgpy8brt6gkph2p/P-L-China.xlsx"
    "?rlkey=i8md01f2kbmexsboeiw7xgd2v&dl=1"
)
# Optional separate Nani workbook. Leave empty if the Nani tabs live in PL_URL.
# Can be overridden with st.secrets["NANI_PL_URL"].
NANI_PL_URL = ""

# Local fallbacks used when Dropbox is unreachable (or for offline dev).
LOCAL_FALLBACKS = {
    "primary": [DATA_DIR / "P-L-China.xlsx", DATA_DIR / "P&L.xlsx"],
    "nani": [DATA_DIR / "P-L-Nani.xlsx"],
}

CACHE_TTL_SECONDS = 600  # 10 minutes

# Which year to trust when the sheet name and the month headers disagree.
#   "header" -> the year written in row 4 ("Հունվար 2023")
#   "sheet"  -> the year in the tab name ("P&L 2024 Nani")   (default, confirmed by the owner)
YEAR_SOURCE = "sheet"

# ---------------------------------------------------------------------------
# Brands & palettes
# ---------------------------------------------------------------------------
BRAND_CHINA = "chinatown"
BRAND_NANI = "nani"
BRAND_ALL = "all"

BRANDS = {
    BRAND_CHINA: {
        "label": "Չայնաթաուն",
        "label_en": "ChinaTown",
        "logo": "chinatown.png",
        "primary": "#D9383A",
        "primary_dark": "#A9262A",
        "soft": "#FDECEC",
        "bg": "#FFF8F6",
        "accent2": "#F08A5D",
    },
    BRAND_NANI: {
        "label": "Նանի",
        "label_en": "Nani",
        "logo": "nani.png",
        "primary": "#E6A100",
        "primary_dark": "#B87600",
        "soft": "#FFF4D6",
        "bg": "#FFFCF5",
        "accent2": "#D48806",
    },
    BRAND_ALL: {
        "label": "Միասնական",
        "label_en": "ChinaTown + Nani",
        "logo": None,
        "primary": "#334155",
        "primary_dark": "#1E293B",
        "soft": "#EEF2F7",
        "bg": "#F8FAFC",
        "accent2": "#C9A227",
    },
}

POSITIVE = "#1E9E5A"
NEGATIVE = "#D92D20"
NEUTRAL = "#64748B"
TEXT = "#0F172A"
MUTED = "#64748B"

# ---------------------------------------------------------------------------
# Calendar
# ---------------------------------------------------------------------------
MONTHS_HY = [
    "Հունվար", "Փետրվար", "Մարտ", "Ապրիլ", "Մայիս", "Հունիս",
    "Հուլիս", "Օգոստոս", "Սեպտեմբեր", "Հոկտեմբեր", "Նոյեմբեր", "Դեկտեմբեր",
]
MONTHS_HY_SHORT = [
    "Հնվ", "Փտր", "Մրտ", "Ապր", "Մյս", "Հնս",
    "Հլս", "Օգս", "Սպտ", "Հկտ", "Նյմ", "Դկտ",
]
# Stems used to recognise month headers, tolerant to spelling variants
# (e.g. "Փետերվար" vs "Փետրվար").
MONTH_STEMS = [
    ("հունվ", 1), ("փետ", 2), ("մարտ", 3), ("ապր", 4), ("մայ", 5), ("հունիս", 6),
    ("հուլ", 7), ("օգոս", 8), ("սեպտ", 9), ("հոկտ", 10), ("նոյ", 11), ("դեկտ", 12),
]

# ---------------------------------------------------------------------------
# P&L schema
# ---------------------------------------------------------------------------
# kind: "rev" (revenue, up = good) or "cost" (up = bad)
SECTIONS = {
    "1": {"label": "Իրացում հիմնական գործունեությունից", "short": "Հիմնական եկամուտ", "kind": "rev", "icon": "💰"},
    "2": {"label": "Այլ վաճառքներ եվ եկամուտներ", "short": "Այլ եկամուտներ", "kind": "rev", "icon": "➕"},
    "3": {"label": "Նյութածախս", "short": "Նյութածախս", "kind": "cost", "icon": "🥬"},
    "4": {"label": "Արտադրական (ռեստորանային) ծախսեր", "short": "Արտադրական ծախսեր", "kind": "cost", "icon": "🏭"},
    "5": {"label": "Անձնակազմի ծախսեր", "short": "Անձնակազմի ծախսեր", "kind": "cost", "icon": "👥"},
    "6": {"label": "Մարքեթինգային եվ գովազդային ծախսեր", "short": "Մարքեթինգ", "kind": "cost", "icon": "📣"},
    "7": {"label": "Ներկայացուցչական ծախսեր", "short": "Ներկայացուցչական", "kind": "cost", "icon": "🥂"},
    "8": {"label": "Բանկային ծախսեր", "short": "Բանկային ծախսեր", "kind": "cost", "icon": "🏦"},
    "9": {"label": "Ամորտիզացիոն եվ մաշվածության ծախսեր", "short": "Ամորտիզացիա", "kind": "cost", "icon": "📉"},
    "10": {"label": "Բանկային տոկոսների ծախսեր", "short": "Բանկային տոկոսներ", "kind": "cost", "icon": "💳"},
    "11": {"label": "Հարկեր եվ տուրքեր", "short": "Հարկեր", "kind": "cost", "icon": "🧾"},
}

SUB_ITEMS = {
    "1.1": "Ռեստորանների վաճառքներից եկամուտ",
    "1.2": "Թեյավճարներ",
    "2.1": "Եկամուտներ ոչ հիմնական գործունեությունից",
    "2.2": "Գույքագրման ավելցում/(պակասորդ)",
    "2.3": "Այլ եկամուտներ",
    "3.1": "Վաճառվող ապրանքների ինքնարժեք",
    "3.2": "Ինքնարժեքի ճշգրտում",
    "4.1": "Վարձակալության ծախսեր",
    "4.2": "Էլ.էներգիա ծախսեր",
    "4.3": "Ջրամատակարարման ծախսեր",
    "4.4": "Գազի ծախսեր",
    "4.5": "Տնտ. ապրանքների ծախսեր",
    "4.6": "Աղբահանության ծախսեր",
    "4.7": "Հեռախոսակապի և ինտերնետի ծախսեր",
    "4.8": "Լվացքի եվ մաքրության ծախսեր",
    "4.9": "Անձնակազմի հագուստի ծախսեր",
    "4.10": "Աշխատակազմի սննդի ծախսեր",
    "4.11": "Տրանսպորտային ծախսեր",
    "4.12": "Փաթեթավորման պարագաներ և նյութեր",
    "4.13": "Վերանորոգման և բարեկարգման ծախսեր",
    "4.14": "Լիցենզիայի եվ թույլտվության ծախսեր",
    "4.15": "Սպասարկման ծախսեր",
    "4.16": "Անվտանգության և պահպանման ծախսեր",
    "4.17": "Խոհանոցային պարագաների փչացման եվ ջարդի ծախսեր",
    "4.18": "Փոքր խոհանոցային պարագաների գնման ծախս",
    "4.19": "Սննդի դուրսգրման և սննդի փչացման ծախսեր",
    "4.20": "Առաքման միջնորդավճարների ծախսեր",
    "4.21": "Այլ արտադրական եվ ռեստորանային ծախսեր",
    "5.1": "Անձնակազմի աշխատավարձի ծախսեր",
    "5.2": "Պարգևատրման և բոնուսային ծախսեր",
    "5.3": "Հարկեր աշխատավարձից",
    "5.4": "Բժշկական ծառայությունների ծախսեր",
    "5.5": "Այլ անձնակազմի հետ կապված ծախսեր",
    "6.1": "Մարքեթինգային և գովազդային ծախսեր",
    "6.2": "Տպագիր նյութերի ծախսեր",
    "6.3": "Այլ մարքեթինգային և գովազդային ծախսեր",
    "7.1": "Ներկայացուցչական (հյուրասիրության) ծախսեր",
    "7.2": "Հիմնադիրների ներկայացուցչական ծախսեր",
    "7.3": "Այլ ներկայացուցչական ծախսեր",
    "8.1": "Բանկային ծառայությունների ծախսեր",
    "8.2": "Այլ բանկային ծախսերը (POS-ի %)",
    "9.1": "Հիմնական միջոցների ամորտիզացիոն ծախսեր",
    "10.1": "Բանկային տոկոսների ծախսեր",
    "11.1": "Շրջանառության հարկ",
    "11.2": "Պետական տուրքեր",
    "11.3": "Այլ հարկերի գծով ծախսեր",
}

# Totals / subtotals written without an item code. Keys are matched against a
# normalised (lower-case, single-spaced) version of the label, by prefix.
TOTAL_LABELS = {
    "ընդամենը եկամտային մասով": "REV",
    "համախառն շահույթ (դրամով)": "GP",
    "ebitda (դրամով)": "EBITDA",
    "ebit (դրամով)": "EBIT",
    "ebt (դրամով)": "EBT",
    "ընդամենը ծախսային մասով": "TOTEXP",
    "շահույթ/վնաս": "NET",
}
# Helper / ratio rows that must never be summed.
SKIP_LABEL_PREFIXES = (
    "նյութածախսի %",
    "համախառն շահույթ (%)",
    "առեվտրային մարժա",
    "առևտրային մարժա",
    "ebitda շահույթ",
    "շահույթաբերությունը",
    "շահութաբերությունը",
)
HEADER_LABELS = ("եկամտային մաս", "ինքնարժեք", "ծախսային մաս")

DERIVED_LABELS = {
    "REV": "Ընդամենը Եկամտային մասով",
    "GP": "ՀԱՄԱԽԱՌՆ ՇԱՀՈՒՅԹ (Դրամով)",
    "GP_PCT": "ՀԱՄԱԽԱՌՆ ՇԱՀՈՒՅԹ (%)",
    "MARKUP": "ԱՌԵՎՏՐԱՅԻՆ ՄԱՐԺԱ",
    "EBITDA": "EBITDA (դրամով)",
    "EBITDA_PCT": "EBITDA Շահույթ (%-ով)",
    "EBIT": "EBIT (դրամով)",
    "EBT": "EBT (դրամով)",
    "TOTEXP": "Ընդամենը Ծախսային մասով (Բաժին 4–11, առանց նյութածախսի)",
    "ALLCOST": "Ընդամենը բոլոր ծախսերը (COGS + Բաժին 4–11)",
    "NET": "Շահույթ/Վնաս",
    "NET_PCT": "Շահութաբերությունը",
    "PRIME": "Առաջնային ինքնարժեք (Prime Cost)",
    "CTRL": "Վերահսկելի շահույթ",
}

# Order in which the full statement is printed: (key, style)
# style: "header" | "section" | "item" | "total" | "ratio"
STATEMENT_ORDER = (
    [("H:ԵԿԱՄՏԱՅԻՆ ՄԱՍ", "header")]
    + [("1", "section"), ("1.1", "item"), ("1.2", "item"),
       ("2", "section"), ("2.1", "item"), ("2.2", "item"), ("2.3", "item"),
       ("REV", "total"),
       ("H:ԻՆՔՆԱՐԺԵՔ", "header"),
       ("3", "section"), ("3.1", "item"), ("3.2", "item"),
       ("GP", "total"), ("GP_PCT", "ratio"), ("MARKUP", "ratio"),
       ("H:ԾԱԽՍԱՅԻՆ ՄԱՍ", "header"),
       ("4", "section")]
    + [(f"4.{i}", "item") for i in range(1, 22)]
    + [("5", "section")] + [(f"5.{i}", "item") for i in range(1, 6)]
    + [("6", "section")] + [(f"6.{i}", "item") for i in range(1, 4)]
    + [("7", "section")] + [(f"7.{i}", "item") for i in range(1, 4)]
    + [("8", "section"), ("8.1", "item"), ("8.2", "item"),
       ("EBITDA", "total"), ("EBITDA_PCT", "ratio"),
       ("9", "section"), ("9.1", "item"),
       ("EBIT", "total"),
       ("10", "section"), ("10.1", "item"),
       ("EBT", "total"),
       ("11", "section"), ("11.1", "item"), ("11.2", "item"), ("11.3", "item"),
       ("TOTEXP", "total"),
       ("ALLCOST", "total"),
       ("NET", "total"), ("NET_PCT", "ratio")]
)

OPEX_SECTIONS = ["4", "5", "6", "7", "8"]          # above EBITDA
BELOW_EBITDA = ["9", "10", "11"]
EXPENSE_SECTIONS = ["4", "5", "6", "7", "8", "9", "10", "11"]
# Cards shown on the overview (order matters)
CARD_SECTIONS = ["1", "3", "4", "5", "6", "7", "8", "10", "11"]

# Higher-is-better metrics (everything else is treated as a cost)
GOOD_UP = {"1", "2", "REV", "GP", "GP_PCT", "MARKUP", "EBITDA", "EBITDA_PCT",
           "EBIT", "EBT", "NET", "NET_PCT", "CTRL", "CTRL_PCT"}

# ---------------------------------------------------------------------------
# CFO benchmarks & alert thresholds
# ---------------------------------------------------------------------------
BENCHMARKS = {
    "prime_pct": 0.58,     # Prime cost (COGS + labour) < 58% of revenue
    "rent_pct": 0.09,      # Rent / occupancy < 9%
    "cogs_pct": 0.32,      # Food cost guideline
    "labor_pct": 0.30,     # Labour guideline
    "delivery_pct": 0.12,  # Delivery commissions – watch level
    "net_pct": 0.05,       # Healthy net margin floor
}
SPIKE_THRESHOLD = 0.25        # sub-item > 25% above trailing average
SPIKE_TRAILING_MONTHS = 3     # trailing window for the average
SPIKE_MIN_AMOUNT = 100_000    # ignore noise on tiny lines (֏ increase)
SPIKE_MIN_BASE = 50_000       # below this trailing average a % jump is meaningless
SPIKE_NEW_ITEM_AMOUNT = 500_000  # flag a "new" cost line only when it is at least this big
MAX_SPIKE_ALERTS = 6

# Break-even model: costs that move with sales. Everything else in sections
# 4–11 is treated as fixed overhead & debt service.
VARIABLE_COST_CODES = ["4.12", "4.20", "8.2", "11.1"]
