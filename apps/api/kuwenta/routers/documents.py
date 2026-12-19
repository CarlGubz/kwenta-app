from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, current_user, get_client_for_firm
from ..models import ClientBusiness, DocSource, Document, Entry, User
from ..schemas import DocumentDetail, DocumentOut
from ..services.intake import create_document
from ..services.serialize import entry_out, latest_extraction
from ..storage import get_storage

router = APIRouter(tags=["documents"])


def _doc_for_user(db: Session, doc_id: str, user: User) -> Document:
    doc = db.get(Document, doc_id)
    if doc is None or doc.client.firm_id != user.firm_id:
        raise HTTPException(404, "Document not found")
    return doc


@router.post("/clients/{client_id}/documents", response_model=DocumentOut, status_code=201)
async def upload(
    client_id: str,
    file: UploadFile = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    client = get_client_for_firm(db, client_id, user)
    data = await file.read()
    doc = create_document(db, client, data, file.filename or "upload", file.content_type, DocSource.web)
    audit(db, user, client.firm_id, "document.uploaded", f"document:{doc.id}")
    db.commit()
    return doc


@router.get("/clients/{client_id}/documents", response_model=list[DocumentOut])
def list_documents(client_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    client = get_client_for_firm(db, client_id, user)
    return db.scalars(
        select(Document).where(Document.client_id == client.id).order_by(Document.received_at.desc()).limit(200)
    ).all()


@router.get("/documents/{doc_id}", response_model=DocumentDetail)
def get_document(doc_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = _doc_for_user(db, doc_id, user)
    ex = latest_extraction(db, doc.id)
    out = DocumentDetail.model_validate(doc)
    if ex:
        out.extraction = {
            "pipeline": ex.pipeline,
            "structured": ex.structured,
            "field_confidence": ex.field_confidence,
            "flags": ex.flags,
            "ocr_text": (ex.raw_ocr or {}).get("text", "")[:5000],
        }
    entries = db.scalars(select(Entry).where(Entry.document_id == doc.id)).all()
    out.entries = [entry_out(db, e, doc.client.name) for e in entries]
    return out


@router.get("/documents/{doc_id}/file")
def get_document_file(doc_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = _doc_for_user(db, doc_id, user)
    audit(db, user, doc.client.firm_id, "document.viewed", f"document:{doc.id}")
    db.commit()
    return Response(
        content=get_storage().get(doc.blob_path),
        media_type=doc.mime,
        headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"},
    )


# ---------------------------------------------------------------- owner upload page (no login)


@router.get("/public/upload/{token}")
def public_upload_info(token: str, db: Session = Depends(get_db)):
    client = db.scalars(select(ClientBusiness).where(ClientBusiness.upload_token == token)).first()
    if client is None:
        raise HTTPException(404, "Upload link not found")
    return {"business_name": client.name, "firm_name": client.firm.name}


@router.post("/public/upload/{token}", status_code=201)
async def public_upload(token: str, file: UploadFile = File(...), db: Session = Depends(get_db)):
    client = db.scalars(select(ClientBusiness).where(ClientBusiness.upload_token == token)).first()
    if client is None:
        raise HTTPException(404, "Upload link not found")
    data = await file.read()
    doc = create_document(db, client, data, file.filename or "upload", file.content_type, DocSource.web)
    audit(db, None, client.firm_id, "document.uploaded_by_owner", f"document:{doc.id}")
    db.commit()
    return {"received": True, "document_id": doc.id}
