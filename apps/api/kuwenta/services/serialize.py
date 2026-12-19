from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Entry, Extraction
from ..schemas import EntryOut


def latest_extraction(db: Session, document_id: str | None) -> Extraction | None:
    if not document_id:
        return None
    return db.scalars(
        select(Extraction)
        .where(Extraction.document_id == document_id)
        .order_by(Extraction.created_at.desc())
    ).first()


def entry_out(db: Session, e: Entry, client_name: str = "") -> EntryOut:
    ex = latest_extraction(db, e.document_id)
    out = EntryOut.model_validate(e)
    out.client_name = client_name
    out.account_name = e.account.name if e.account else None
    out.field_confidence = ex.field_confidence if ex else {}
    out.flags = ex.flags if ex else []
    return out
