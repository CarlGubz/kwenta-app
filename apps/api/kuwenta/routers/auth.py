from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, current_user
from ..models import Account, Firm, Role, User
from ..schemas import AccountOut, LoginIn, RegisterIn, TokenOut, UserOut
from ..security import create_token, hash_password, verify_password
from ..services.seed import seed_accounts

router = APIRouter(tags=["auth"])


@router.post("/auth/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise HTTPException(409, "An account with this email already exists")
    firm = Firm(name=body.firm_name)
    db.add(firm)
    db.flush()
    user = User(
        firm_id=firm.id,
        email=email,
        full_name=body.full_name,
        password_hash=hash_password(body.password),
        role=Role.admin,
    )
    db.add(user)
    seed_accounts(db, firm.id)
    db.flush()
    audit(db, user, firm.id, "firm.created", f"firm:{firm.id}")
    db.commit()
    return TokenOut(token=create_token(user.id, firm.id))


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalars(select(User).where(func.lower(User.email) == body.email.lower())).first()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return TokenOut(token=create_token(user.id, user.firm_id))


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    out = UserOut.model_validate(user)
    out.firm_name = user.firm.name
    return out


@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Account).where(Account.firm_id == user.firm_id).order_by(Account.code)).all()
