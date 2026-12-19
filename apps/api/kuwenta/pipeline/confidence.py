"""Deterministic checks and field-level confidence.

The model's own confidence is never trusted alone: each field's score is capped by
checks we can verify (totals reconcile, date is plausible, OCR quality).
"""

from datetime import date, timedelta

from .structuring import parse_iso_date


def score(structured: dict, ocr_confidence: float, category_confidence: float,
          today: date | None = None, is_duplicate: bool = False) -> tuple[dict, list[str], float]:
    """Returns (field_confidence, flags, overall)."""
    today = today or date.today()
    model_conf = structured.get("confidence") or {}
    flags: list[str] = []

    # Total
    total = structured.get("total")
    items = structured.get("line_items") or []
    item_amounts = [i.get("amount") for i in items if i.get("amount") is not None]
    if total is None:
        total_conf = 0.0
        flags.append("missing_total")
    else:
        total_conf = float(model_conf.get("total", 0.6))
        if item_amounts:
            diff = abs(sum(item_amounts) - float(total))
            if diff <= 1.0:
                total_conf = min(1.0, total_conf + 0.15)
            else:
                total_conf = min(total_conf, 0.5)
                flags.append("items_do_not_sum_to_total")
        if float(total) <= 0:
            total_conf = 0.0
            flags.append("non_positive_total")

    vat = structured.get("vat")
    if vat is not None and total:
        # 12% VAT on a VAT-inclusive total is total * 12/112. Flag wild values only.
        if vat > float(total) * 0.2:
            flags.append("vat_looks_wrong")

    # Date
    d = parse_iso_date(structured.get("date"))
    if d is None:
        date_conf = 0.0
        flags.append("missing_date")
    else:
        date_conf = float(model_conf.get("date", 0.8))
        if d > today + timedelta(days=2):
            date_conf = min(date_conf, 0.2)
            flags.append("future_date")
        elif d < today - timedelta(days=400):
            date_conf = min(date_conf, 0.4)
            flags.append("date_over_a_year_old")

    # Vendor
    if structured.get("kind") == "sale" and not structured.get("vendor"):
        vendor_conf = 1.0  # a business's own sales record has no vendor; nothing to check
    else:
        vendor_conf = float(model_conf.get("vendor", 0.6)) if structured.get("vendor") else 0.0
        if not structured.get("vendor"):
            flags.append("missing_vendor")

    # OCR quality caps everything
    cap = max(0.3, min(1.0, ocr_confidence + 0.1))
    if ocr_confidence < 0.6:
        flags.append("low_ocr_quality")

    fc = {
        "total": round(min(total_conf, cap), 3),
        "date": round(min(date_conf, cap), 3),
        "vendor": round(min(vendor_conf, cap), 3),
        "account": round(category_confidence, 3),
    }
    if is_duplicate:
        flags.append("possible_duplicate")

    # Overall: amount and date matter most; duplicates are always reviewed carefully.
    overall = 0.4 * fc["total"] + 0.25 * fc["date"] + 0.15 * fc["vendor"] + 0.2 * fc["account"]
    overall = min(overall, fc["total"] + 0.1)
    if is_duplicate:
        overall = min(overall, 0.3)
    return fc, flags, round(overall, 3)
