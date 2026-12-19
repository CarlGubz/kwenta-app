"""Run one document through the whole pipeline and create a proposed entry."""

import logging
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    Account,
    DocStatus,
    Document,
    Entry,
    EntryKind,
    EntryLine,
    EntryStatus,
    Extraction,
    VendorMemory,
)
from ..storage import get_storage
from . import PIPELINE_VERSION
from .categorize import categorize
from .confidence import score
from .ocr import OcrUnavailable, run_ocr
from .structuring import parse_iso_date, structure

log = logging.getLogger("kuwenta.pipeline")


def _dec(v) -> Decimal | None:
    if v is None:
        return None
    return Decimal(str(round(float(v), 2)))


def process_document(db: Session, doc: Document) -> Entry | None:
    client = doc.client
    accounts = list(db.scalars(select(Account).where(Account.firm_id == client.firm_id)))
    memory_rows = db.scalars(select(VendorMemory).where(VendorMemory.client_id == client.id))
    vendor_memory = {m.vendor_normalized: m.account_id for m in memory_rows}
    acct_names = {a.id: a.name for a in accounts}

    data = get_storage().get(doc.blob_path)
    try:
        ocr = run_ocr(data, doc.mime)
    except OcrUnavailable as e:
        doc.status = DocStatus.failed
        doc.error = str(e)
        return None

    structured, struct_engine = structure(
        ocr,
        accounts=[f"{a.code} {a.name}" for a in accounts],
        vendor_memory={v: acct_names.get(a, "") for v, a in vendor_memory.items()},
    )
    account, cat_conf, cat_method = categorize(structured, ocr.text, accounts, vendor_memory)
    field_conf, flags, overall = score(
        structured, ocr.confidence, cat_conf, is_duplicate=doc.duplicate_of is not None
    )

    db.add(
        Extraction(
            document_id=doc.id,
            pipeline={
                "version": PIPELINE_VERSION,
                "ocr": ocr.engine,
                "structuring": struct_engine,
                "categorization": cat_method,
            },
            raw_ocr={"text": ocr.text[:20000], "confidence": ocr.confidence, "fields": ocr.fields, **ocr.raw},
            structured=structured,
            field_confidence=field_conf,
            flags=flags,
        )
    )
    doc.doc_type = structured.get("doc_type")

    entry = Entry(
        client_id=client.id,
        document_id=doc.id,
        kind=EntryKind(structured.get("kind") or "expense"),
        date=parse_iso_date(structured.get("date")),
        counterparty=(structured.get("vendor") or "")[:200],
        description=", ".join(li["item"] for li in structured.get("line_items", [])[:5])[:500],
        amount=_dec(structured.get("total")) or Decimal("0"),
        vat_amount=_dec(structured.get("vat")),
        account_id=account.id if account else None,
        payment_method=structured.get("payment_method"),
        confidence=overall,
        status=EntryStatus.proposed,
    )
    for li in structured.get("line_items", []):
        if li.get("amount") is None:
            continue
        entry.lines.append(
            EntryLine(
                item=(li.get("item") or "")[:300],
                qty=_dec(li.get("qty")),
                unit_price=_dec(li.get("unit_price")),
                amount=_dec(li["amount"]),
            )
        )
    db.add(entry)
    db.flush()
    doc.status = DocStatus.needs_review
    doc.error = None
    log.info("document %s → entry %s (confidence %.2f, flags %s)", doc.id, entry.id, overall, flags)
    return entry
