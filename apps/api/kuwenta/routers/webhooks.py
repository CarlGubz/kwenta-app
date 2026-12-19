"""Messenger webhook.

Owners link their chat by sending their business's link code (e.g. "KW-3F9A21").
After that, every image or file they send becomes a document in the review pipeline.
"""

import json
import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import audit
from ..models import ClientBusiness, DocSource
from ..services import messenger
from ..services.intake import create_document

router = APIRouter(tags=["webhooks"])
log = logging.getLogger("kuwenta.webhooks")
CODE_RE = re.compile(r"\bKW-[0-9A-F]{6}\b", re.IGNORECASE)


@router.get("/webhooks/messenger", response_class=PlainTextResponse)
def verify(
    mode: str = Query(alias="hub.mode"),
    token: str = Query(alias="hub.verify_token"),
    challenge: str = Query(alias="hub.challenge"),
):
    expected = get_settings().messenger_verify_token
    if mode == "subscribe" and expected and token == expected:
        return challenge
    raise HTTPException(403, "Verification failed")


@router.post("/webhooks/messenger")
async def receive(request: Request, db: Session = Depends(get_db)):
    body = await request.body()
    if not messenger.verify_signature(body, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(403, "Bad signature")
    payload = json.loads(body)
    for entry in payload.get("entry", []):
        for event in entry.get("messaging", []):
            try:
                _handle_event(db, event)
            except Exception:
                db.rollback()
                log.exception("failed to handle Messenger event")
    return {"ok": True}


def _handle_event(db: Session, event: dict) -> None:
    psid = (event.get("sender") or {}).get("id")
    message = event.get("message") or {}
    if not psid or message.get("is_echo"):
        return
    client = db.scalars(select(ClientBusiness).where(ClientBusiness.messenger_psid == psid)).first()

    text = message.get("text") or ""
    code = CODE_RE.search(text)
    if code:
        target = db.scalars(
            select(ClientBusiness).where(ClientBusiness.link_code == code[0].upper())
        ).first()
        if target is None:
            messenger.send_text(psid, "Sorry, that code wasn't recognized. Please check it with your accountant.")
            return
        if target.messenger_psid and target.messenger_psid != psid:
            messenger.send_text(psid, "That business is already linked to another account. Please contact your accountant.")
            return
        if client and client.id != target.id:
            client.messenger_psid = None
        target.messenger_psid = psid
        audit(db, None, target.firm_id, "client.messenger_linked", f"client:{target.id}")
        db.commit()
        messenger.send_text(
            psid,
            f"Linked to {target.name}. Send photos of receipts, invoices or your sales notebook here "
            f"and {target.firm.name} will review them.",
        )
        return

    if client is None:
        messenger.send_text(psid, "Hi! Please send the link code from your accountant (it looks like KW-1A2B3C).")
        return

    received = 0
    for att in message.get("attachments", []):
        if att.get("type") not in ("image", "file"):
            continue
        url = (att.get("payload") or {}).get("url")
        if not url:
            continue
        data, ctype = messenger.download_attachment(url)
        create_document(db, client, data, url.split("?")[0].rsplit("/", 1)[-1], ctype, DocSource.messenger)
        received += 1
    if received:
        db.commit()
        messenger.send_text(psid, f"Got it, {received} document{'s' if received > 1 else ''} received. Salamat!")
    elif text:
        messenger.send_text(psid, "Send a photo of a receipt, invoice or sales notebook page and I'll pass it to your accountant.")
