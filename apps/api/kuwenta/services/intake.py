"""Shared intake for web uploads and chat attachments."""

import hashlib
import mimetypes

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import ClientBusiness, DocSource, Document
from ..storage import get_storage

ALLOWED_MIME = {
    "image/jpeg", "image/png", "image/webp", "image/heic", "image/heif", "image/tiff", "image/bmp",
    "application/pdf", "text/plain",
}


def sniff_mime(data: bytes, filename: str, declared: str | None) -> str:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"%PDF":
        return "application/pdf"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    guessed = mimetypes.guess_type(filename)[0]
    return (declared or guessed or "application/octet-stream").split(";")[0].strip().lower()


def create_document(
    db: Session,
    client: ClientBusiness,
    data: bytes,
    filename: str,
    declared_mime: str | None,
    source: DocSource,
) -> Document:
    s = get_settings()
    if not data:
        raise HTTPException(400, "Empty file")
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File larger than {s.max_upload_mb} MB")
    mime = sniff_mime(data, filename, declared_mime)
    if mime not in ALLOWED_MIME:
        raise HTTPException(415, f"Unsupported file type: {mime}")

    digest = hashlib.sha256(data).hexdigest()
    dup = db.scalars(
        select(Document.id).where(Document.client_id == client.id, Document.sha256 == digest)
    ).first()

    path = get_storage().put(data, filename or "upload", prefix=f"{client.firm_id}/{client.id}")
    doc = Document(
        client_id=client.id,
        source=source,
        blob_path=path,
        mime=mime,
        filename=(filename or "")[:300],
        sha256=digest,
        duplicate_of=dup,
    )
    db.add(doc)
    db.flush()
    return doc
