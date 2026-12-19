from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, current_user
from ..models import (
    Account,
    ClientBusiness,
    Correction,
    DocStatus,
    Entry,
    EntryKind,
    EntryStatus,
    User,
    VendorMemory,
)
from ..pipeline.categorize import normalize_vendor
from ..schemas import EntryOut, EntryPatch, RejectIn
from ..services.serialize import entry_out

router = APIRouter(tags=["review"])


def _entry_for_user(db: Session, entry_id: str, user: User) -> Entry:
    e = db.get(Entry, entry_id)
    if e is None:
        raise HTTPException(404, "Entry not found")
    client = db.get(ClientBusiness, e.client_id)
    if client.firm_id != user.firm_id:
        raise HTTPException(404, "Entry not found")
    return e


@router.get("/review-queue", response_model=list[EntryOut])
def review_queue(
    client_id: str | None = None,
    status: EntryStatus = EntryStatus.proposed,
    limit: int = Query(100, le=500),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    q = (
        select(Entry, ClientBusiness.name)
        .join(ClientBusiness, ClientBusiness.id == Entry.client_id)
        .where(ClientBusiness.firm_id == user.firm_id, Entry.status == status)
        # lowest confidence first: those need a human most
        .order_by(Entry.confidence.asc(), Entry.created_at.asc())
        .limit(limit)
    )
    if client_id:
        q = q.where(Entry.client_id == client_id)
    return [entry_out(db, e, name) for e, name in db.execute(q).all()]


@router.patch("/entries/{entry_id}", response_model=EntryOut)
def edit_entry(entry_id: str, body: EntryPatch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    e = _entry_for_user(db, entry_id, user)
    if e.status != EntryStatus.proposed:
        raise HTTPException(409, "Only proposed entries can be edited")
    changes = body.model_dump(exclude_unset=True)
    if "account_id" in changes and changes["account_id"] is not None:
        acct = db.get(Account, changes["account_id"])
        if acct is None or acct.firm_id != user.firm_id:
            raise HTTPException(400, "Unknown account")
    if "kind" in changes:
        changes["kind"] = EntryKind(changes["kind"])
    for field, new in changes.items():
        old = getattr(e, field)
        if str(old) != str(new):
            db.add(Correction(entry_id=e.id, field=field, old_value=str(old), new_value=str(new), user_id=user.id))
            setattr(e, field, new)
    audit(db, user, user.firm_id, "entry.edited", f"entry:{e.id}", fields=list(changes))
    db.commit()
    return entry_out(db, e)


@router.post("/entries/{entry_id}/approve", response_model=EntryOut)
def approve(entry_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    e = _entry_for_user(db, entry_id, user)
    if e.status != EntryStatus.proposed:
        raise HTTPException(409, f"Entry is already {e.status.value}")
    if e.date is None or e.account_id is None or e.amount is None or e.amount <= 0:
        raise HTTPException(422, "Set a date, a positive amount and an account before approving")
    e.status = EntryStatus.approved
    e.approved_by = user.id
    e.approved_at = datetime.now(timezone.utc)
    if e.document:
        e.document.status = DocStatus.approved

    # Learn: this vendor → this account for this client.
    key = normalize_vendor(e.counterparty)
    if key:
        mem = db.scalars(
            select(VendorMemory).where(VendorMemory.client_id == e.client_id, VendorMemory.vendor_normalized == key)
        ).first()
        if mem is None:
            db.add(VendorMemory(client_id=e.client_id, vendor_normalized=key, account_id=e.account_id))
        elif mem.account_id == e.account_id:
            mem.hits += 1
        else:
            mem.account_id, mem.hits = e.account_id, 1
    audit(db, user, user.firm_id, "entry.approved", f"entry:{e.id}", amount=str(e.amount))
    db.commit()
    return entry_out(db, e)


@router.post("/entries/{entry_id}/reject", response_model=EntryOut)
def reject(entry_id: str, body: RejectIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    e = _entry_for_user(db, entry_id, user)
    if e.status != EntryStatus.proposed:
        raise HTTPException(409, f"Entry is already {e.status.value}")
    e.status = EntryStatus.rejected
    e.reject_reason = body.reason or None
    if e.document:
        e.document.status = DocStatus.rejected
    audit(db, user, user.firm_id, "entry.rejected", f"entry:{e.id}", reason=body.reason)
    db.commit()
    return entry_out(db, e)
