from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, current_user, get_client_for_firm
from ..models import ClientBusiness, Entry, EntryStatus, User
from ..schemas import ClientIn, ClientOut

router = APIRouter(tags=["clients"])


def _out(db: Session, c: ClientBusiness) -> ClientOut:
    out = ClientOut.model_validate(c)
    out.messenger_linked = c.messenger_psid is not None
    out.pending_review = db.scalar(
        select(func.count()).select_from(Entry).where(
            Entry.client_id == c.id, Entry.status == EntryStatus.proposed
        )
    ) or 0
    return out


@router.get("/clients", response_model=list[ClientOut])
def list_clients(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(ClientBusiness).where(ClientBusiness.firm_id == user.firm_id).order_by(ClientBusiness.name)
    ).all()
    return [_out(db, c) for c in rows]


@router.post("/clients", response_model=ClientOut, status_code=201)
def create_client(body: ClientIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = ClientBusiness(firm_id=user.firm_id, name=body.name, industry=body.industry, tin=body.tin)
    db.add(c)
    db.flush()
    audit(db, user, user.firm_id, "client.created", f"client:{c.id}", name=c.name)
    db.commit()
    return _out(db, c)


@router.get("/clients/{client_id}", response_model=ClientOut)
def get_client(client_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _out(db, get_client_for_firm(db, client_id, user))
