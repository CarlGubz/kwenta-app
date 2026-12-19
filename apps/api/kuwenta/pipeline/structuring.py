"""Structuring step: OCR output → one structured entry (dict matching the JSON schema).

Order of preference:
1. Azure OpenAI with structured outputs (JSON schema), when configured.
2. Fields pre-extracted by Document Intelligence's prebuilt models.
3. A rule-based parser for printed receipts and simple sales notebooks.
"""

import json
import re
from datetime import date, datetime
from pathlib import Path

import httpx

from ..config import get_settings
from .ocr import OcrResult

PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"
PROMPT_VERSION = "extract_entry_v1"

AMOUNT_RE = re.compile(r"(?<![\d.])(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+\.\d{2}|\d+)\s*$")
TOTAL_WORDS = ("total", "amount due", "kabuuan", "grand total", "total sales", "net amount")
SKIP_WORDS = ("subtotal", "sub-total", "change", "sukli", "cash tendered", "tendered", "vatable",
              "vat-exempt", "vat exempt", "zero-rated", "zero rated", "tin", "vat reg", "or no", "invoice no",
              "account no", "acct no", "si no", "receipt no")
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


def structure(ocr: OcrResult, accounts: list[str], vendor_memory: dict[str, str]) -> tuple[dict, str]:
    """Returns (structured_entry, engine_name)."""
    s = get_settings()
    if s.llm_enabled:
        return _llm(ocr, accounts, vendor_memory), f"azure-openai:{s.aoai_deployment}:{PROMPT_VERSION}"
    parsed = parse_text(ocr.text)
    if ocr.fields:
        parsed = _merge_docintel(parsed, ocr.fields)
        return parsed, "docintel-fields+rules"
    return parsed, "rules"


# ---------------------------------------------------------------- LLM


def _llm(ocr: OcrResult, accounts: list[str], vendor_memory: dict[str, str]) -> dict:
    s = get_settings()
    system = (PROMPT_DIR / f"{PROMPT_VERSION}.md").read_text().format(
        accounts="\n".join(f"- {a}" for a in accounts) or "(default)",
        vendor_memory="\n".join(f"- {v}: {a}" for v, a in vendor_memory.items()) or "(none yet)",
    )
    schema = json.loads((PROMPT_DIR / f"{PROMPT_VERSION}.schema.json").read_text())
    user = "OCR text:\n<<<\n" + ocr.text[:12000] + "\n>>>"
    if ocr.fields:
        user += "\n\nFields pre-extracted by the OCR model (may be wrong):\n" + json.dumps(ocr.fields, default=str)
    url = (
        f"{s.aoai_endpoint.rstrip('/')}/openai/deployments/{s.aoai_deployment}/chat/completions"
        f"?api-version={s.aoai_api_version}"
    )
    body = {
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "entry", "strict": True, "schema": schema},
        },
    }
    r = httpx.post(url, json=body, headers={"api-key": s.aoai_key}, timeout=60)
    r.raise_for_status()
    content = r.json()["choices"][0]["message"]["content"]
    return json.loads(content)


# ---------------------------------------------------------------- Document Intelligence fields


def _merge_docintel(parsed: dict, f: dict) -> dict:
    out = dict(parsed)
    if f.get("vendor"):
        out["vendor"] = f["vendor"]
        out["confidence"]["vendor"] = 0.9
    if f.get("date"):
        out["date"] = str(f["date"])[:10]
        out["confidence"]["date"] = 0.9
    if f.get("total") is not None:
        out["total"] = float(f["total"])
        out["confidence"]["total"] = 0.9
    if f.get("vat") is not None:
        out["vat"] = float(f["vat"])
    if f.get("items"):
        out["line_items"] = [
            {
                "item": it.get("item") or "",
                "qty": _num(it.get("qty")),
                "unit_price": _num(it.get("unit_price")),
                "amount": _num(it.get("amount")),
            }
            for it in f["items"]
        ]
    return out


def _num(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- Rule-based parser


def _has_word(text: str, words) -> bool:
    return any(re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", text) for w in words)


def to_amount(s: str) -> float:
    return float(s.replace(",", ""))


def parse_date(text: str) -> str | None:
    t = text.lower()
    m = re.search(r"\b(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})\b", t)
    if m:
        return _iso(int(m[1]), int(m[2]), int(m[3]))
    m = re.search(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](20\d{2}|\d{2})\b", t)
    if m:  # PH receipts use MM/DD/YYYY
        y = int(m[3]) + (2000 if len(m[3]) == 2 else 0)
        return _iso(y, int(m[1]), int(m[2]))
    m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2}),?\s+(20\d{2})\b", t)
    if m:
        return _iso(int(m[3]), MONTHS[m[1]], int(m[2]))
    m = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s+(20\d{2})\b", t)
    if m:
        return _iso(int(m[3]), MONTHS[m[2]], int(m[1]))
    return None


def _iso(y: int, mo: int, d: int) -> str | None:
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return None


def _payment(t: str) -> str | None:
    t = t.lower()
    for key, val in (("gcash", "gcash"), ("maya", "maya"), ("paymaya", "maya"), ("visa", "card"),
                     ("mastercard", "card"), ("credit card", "card"), ("bank transfer", "bank_transfer"),
                     ("utang", "credit"), ("on account", "credit"), ("cash", "cash")):
        if key in t:
            return val
    return None


def parse_text(text: str) -> dict:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    low = text.lower()

    is_sales = any(w in low for w in ("sales today", "daily sales", "benta", "sales record", "total sales"))
    doc_type = "sales_record" if is_sales else ("invoice" if "invoice" in low else "receipt")

    vendor = None
    for ln in lines[:4]:
        l = ln.lower()
        if re.search(r"[a-z]{3,}", l) and not any(
            w in l for w in ("official receipt", "sales invoice", "receipt", "invoice", "date", "tin", "vat reg")
        ):
            vendor = ln.strip(" -*")
            break
    if is_sales:
        vendor = None

    total = None
    vat = None
    items: list[dict] = []
    for ln in lines:
        l = ln.lower()
        m = AMOUNT_RE.search(ln)
        if not m:
            continue
        amt = to_amount(m[1])
        if re.search(r"\bvat\b", l) and not any(w in l for w in ("vatable", "vat-exempt", "vat exempt", "vat reg")):
            vat = amt
            continue
        if (any(w in l for w in TOTAL_WORDS) or l.startswith("amount")) and "subtotal" not in l and "sub-total" not in l:
            total = amt  # last total line wins
            continue
        if _has_word(l, SKIP_WORDS) or parse_date(ln):
            continue
        if re.match(r"^(cash|gcash|maya|card|payment|paid)\b", l):
            continue
        at = re.search(r"(\d+(?:\.\d+)?)\s*(?:l|kg|pcs|g)?\s*@\s*(\d+(?:\.\d+)?)\s*$", l)
        if at:  # "Unleaded 20.5L @ 61.20" → qty × unit price
            qty, unit = float(at[1]), float(at[2])
            name = ln[: at.start()].strip()
            items.append({"item": name or "item", "qty": qty, "unit_price": unit, "amount": round(qty * unit, 2)})
            continue
        name = AMOUNT_RE.sub("", ln).rstrip(" .:-₱P").strip()
        if not re.search(r"[a-zA-Z]{2,}", name) or name == vendor:
            continue
        qty = None
        unit = None
        q = re.search(r"\s[xX@]\s?(\d+(?:\.\d+)?)\s*$", name) or re.search(r"^(\d+(?:\.\d+)?)\s*(?:pcs|x)\s", name)
        if q:
            qty = float(q[1])
            name = (name[: q.start()] if q.start() > 0 else name[q.end():]).strip()
            unit = round(amt / qty, 2) if qty else None
        items.append({"item": name, "qty": qty, "unit_price": unit, "amount": amt})

    total_from_items = False
    if total is None and items:
        total = round(sum(i["amount"] for i in items), 2)
        total_from_items = True

    d = parse_date(text)
    return {
        "doc_type": doc_type,
        "kind": "sale" if is_sales else "expense",
        "vendor": vendor,
        "date": d,
        "total": total,
        "vat": vat,
        "line_items": items,
        "payment_method": _payment(text),
        "account_hint": "sales" if is_sales else None,
        "confidence": {
            "vendor": 0.7 if vendor else 0.0,
            "date": 0.85 if d else 0.0,
            "total": (0.55 if total_from_items else 0.85) if total is not None else 0.0,
        },
    }


def parse_iso_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
