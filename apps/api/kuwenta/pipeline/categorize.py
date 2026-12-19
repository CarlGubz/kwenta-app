"""Pick an account for a structured entry.

1. The client's vendor memory (learned from approved entries) wins.
2. Keyword rules for common Philippine vendors and expense types.
3. The LLM's account_hint, matched against account names.
4. A safe default the reviewer will notice (Miscellaneous / Sales).
"""

import re

from ..models import Account

# account code -> keywords (lowercase). Extend per firm as you learn.
KEYWORD_RULES: dict[str, tuple[str, ...]] = {
    "4000": ("sales today", "daily sales", "benta", "total sales", "sales record"),
    "6100": ("meralco", "electric", "kuryente", "maynilad", "manila water", "water district", "tubig"),
    "6700": ("globe", "smart", "pldt", "converge", "dito", "load", "internet", "wifi", "sky fiber"),
    "6300": ("petron", "shell", "caltex", "seaoil", "phoenix", "diesel", "unleaded", "gasoline",
             "grab", "angkas", "lalamove", "toll", "easytrip", "autosweep", "jeep", "tricycle"),
    "6500": ("hardware", "cement", "paint", "nails", "plywood", "plumbing", "repair", "wilcon"),
    "6400": ("bookstore", "bond paper", "ink", "printer", "office", "supplies", "packaging",
             "plastic bag", "cellophane", "tape"),
    "6000": ("rent", "upa", "lease"),
    "6600": ("jollibee", "mcdonald", "mang inasal", "chowking", "restaurant", "cafe", "coffee", "meal"),
    "5000": ("wholesale", "supplier", "puregold", "s&r", "landers", "divisoria", "palengke", "stock",
             "delivery receipt", "purchase order"),
    "6900": ("bir", "permit", "barangay clearance", "mayor's permit", "business permit", "license"),
    "6800": ("professional fee", "accounting fee", "legal fee", "consultancy"),
    "6200": ("salary", "sahod", "payroll", "wage"),
}

HINT_TO_CODE = {
    "sales": "4000", "utilities": "6100", "communication": "6700", "internet": "6700",
    "fuel": "6300", "transport": "6300", "repairs": "6500", "supplies": "6400", "store supplies": "6400",
    "office supplies": "6400", "rent": "6000", "meals": "6600", "inventory": "5000",
    "inventory purchase": "5000", "purchases": "5000", "taxes": "6900", "permits": "6900",
    "professional fees": "6800", "salaries": "6200",
}


def normalize_vendor(v: str | None) -> str:
    if not v:
        return ""
    v = v.lower()
    v = re.sub(r"[^a-z0-9 ]+", " ", v)
    v = re.sub(r"\b(inc|corp|corporation|co|ltd|store|enterprises?|trading)\b", " ", v)
    return re.sub(r"\s+", " ", v).strip()


def categorize(
    structured: dict,
    ocr_text: str,
    accounts: list[Account],
    vendor_memory: dict[str, str],
) -> tuple[Account | None, float, str]:
    """Returns (account, confidence, method)."""
    by_code = {a.code: a for a in accounts}
    by_id = {a.id: a for a in accounts}

    vendor_key = normalize_vendor(structured.get("vendor"))
    if vendor_key and vendor_key in vendor_memory and vendor_memory[vendor_key] in by_id:
        return by_id[vendor_memory[vendor_key]], 0.95, "vendor_memory"

    if structured.get("kind") == "sale" and "4000" in by_code:
        return by_code["4000"], 0.9, "kind"

    haystack = " ".join(
        [structured.get("vendor") or "", ocr_text[:2000]]
        + [li.get("item", "") for li in structured.get("line_items", [])]
    ).lower()
    for code, words in KEYWORD_RULES.items():
        if code in by_code and any(re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", haystack) for w in words):
            return by_code[code], 0.8, "keyword_rule"

    hint = (structured.get("account_hint") or "").lower().strip()
    if hint:
        code = HINT_TO_CODE.get(hint)
        if code and code in by_code:
            return by_code[code], 0.7, "llm_hint"
        for a in accounts:
            if hint in a.name.lower() or a.name.lower() in hint:
                return a, 0.65, "llm_hint"

    fallback = by_code.get("4000" if structured.get("kind") == "sale" else "6990")
    return fallback, 0.3, "default"
