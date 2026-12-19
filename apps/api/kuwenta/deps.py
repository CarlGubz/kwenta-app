from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .db import get_db
from .models import AuditLog, ClientBusiness, User
from .security import decode_token

_bearer = HTTPBearer(auto_error=False)


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    try:
        payload = decode_token(creds.credentials)
    except Exception:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")
    user = db.get(User, payload.get("sub"))
    if user is None or user.firm_id != payload.get("firm"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid session")
    return user


def get_client_for_firm(db: Session, client_id: str, user: User) -> ClientBusiness:
    """Tenancy guard: a client is only visible to users of the firm that owns it."""
    client = db.get(ClientBusiness, client_id)
    if client is None or client.firm_id != user.firm_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Client not found")
    return client


def audit(db: Session, user: User | None, firm_id: str, action: str, target: str, **payload) -> None:
    db.add(
        AuditLog(
            firm_id=firm_id,
            actor_id=user.id if user else None,
            action=action,
            target=target,
            payload=payload,
        )
    )
