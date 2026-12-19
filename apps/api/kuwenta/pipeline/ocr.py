"""OCR step.

- Azure AI Document Intelligence (prebuilt-receipt / prebuilt-invoice) when configured.
- Otherwise a local fallback: plain-text files are read directly (handy for tests and
  evals), and images use Tesseract if `pytesseract` is installed.
"""

import time
from dataclasses import dataclass, field

import httpx

from ..config import get_settings

DOCINTEL_API_VERSION = "2024-11-30"


class OcrUnavailable(RuntimeError):
    """No OCR engine can read this file type in the current configuration."""


@dataclass
class OcrResult:
    text: str
    engine: str
    confidence: float = 0.9
    # Pre-extracted fields from a prebuilt model, if any (merchant, date, total, items...)
    fields: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)


def run_ocr(data: bytes, mime: str, hint: str = "receipt") -> OcrResult:
    s = get_settings()
    if s.ocr_enabled and not mime.startswith("text/"):
        return _azure_docintel(data, mime, hint)
    return _local(data, mime)


def _local(data: bytes, mime: str) -> OcrResult:
    if mime.startswith("text/"):
        return OcrResult(text=data.decode("utf-8", errors="replace"), engine="plaintext", confidence=1.0)
    if mime.startswith("image/"):
        try:
            import io

            import pytesseract
            from PIL import Image
        except ImportError as e:
            raise OcrUnavailable(
                "No OCR engine configured. Set DOCINTEL_ENDPOINT/DOCINTEL_KEY or install pytesseract."
            ) from e
        img = Image.open(io.BytesIO(data))
        text = pytesseract.image_to_string(img)
        return OcrResult(text=text, engine="tesseract", confidence=0.7)
    raise OcrUnavailable(f"Local OCR cannot read {mime}. Configure Azure Document Intelligence.")


def _azure_docintel(data: bytes, mime: str, hint: str) -> OcrResult:
    s = get_settings()
    model = "prebuilt-invoice" if hint == "invoice" else "prebuilt-receipt"
    url = (
        f"{s.docintel_endpoint.rstrip('/')}/documentintelligence/documentModels/{model}:analyze"
        f"?api-version={DOCINTEL_API_VERSION}"
    )
    headers = {"Ocp-Apim-Subscription-Key": s.docintel_key, "Content-Type": mime}
    with httpx.Client(timeout=60) as http:
        r = http.post(url, content=data, headers=headers)
        r.raise_for_status()
        op_url = r.headers["Operation-Location"]
        for _ in range(60):
            time.sleep(1)
            poll = http.get(op_url, headers={"Ocp-Apim-Subscription-Key": s.docintel_key})
            poll.raise_for_status()
            body = poll.json()
            if body.get("status") == "succeeded":
                break
            if body.get("status") == "failed":
                raise RuntimeError(f"Document Intelligence failed: {body.get('error')}")
        else:
            raise TimeoutError("Document Intelligence timed out")

    result = body.get("analyzeResult", {})
    docs = result.get("documents") or [{}]
    doc = docs[0]
    fields = _flatten_docintel_fields(doc.get("fields", {}))
    words = [w for p in result.get("pages", []) for w in p.get("words", [])]
    conf = sum(w.get("confidence", 0) for w in words) / len(words) if words else doc.get("confidence", 0.5)
    return OcrResult(
        text=result.get("content", ""),
        engine=f"azure-docintel:{model}",
        confidence=float(conf),
        fields=fields,
        raw={"model": model, "docType": doc.get("docType"), "confidence": doc.get("confidence")},
    )


def _val(f: dict | None):
    if not f:
        return None
    for key in ("valueCurrency", "valueNumber", "valueDate", "valueString", "content"):
        if key in f:
            v = f[key]
            return v.get("amount") if key == "valueCurrency" else v
    return None


def _flatten_docintel_fields(fields: dict) -> dict:
    """Map receipt/invoice model fields to one neutral shape."""
    out = {
        "vendor": _val(fields.get("MerchantName") or fields.get("VendorName")),
        "date": _val(fields.get("TransactionDate") or fields.get("InvoiceDate")),
        "total": _val(fields.get("Total") or fields.get("InvoiceTotal")),
        "vat": _val(fields.get("TotalTax")),
        "items": [],
    }
    items = (fields.get("Items") or {}).get("valueArray", [])
    for it in items:
        obj = it.get("valueObject", {})
        out["items"].append(
            {
                "item": _val(obj.get("Description")) or "",
                "qty": _val(obj.get("Quantity")),
                "unit_price": _val(obj.get("Price") or obj.get("UnitPrice")),
                "amount": _val(obj.get("TotalPrice") or obj.get("Amount")),
            }
        )
    return out
