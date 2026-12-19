import datetime as dt
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- auth
class RegisterIn(BaseModel):
    firm_name: str = Field(min_length=2, max_length=200)
    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    token: str


class UserOut(ORM):
    id: str
    email: str
    full_name: str
    role: str
    firm_id: str
    firm_name: str = ""


# --- accounts
class AccountOut(ORM):
    id: str
    code: str
    name: str
    type: str


# --- clients
class ClientIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    industry: str = ""
    tin: str | None = None


class ClientOut(ORM):
    id: str
    name: str
    industry: str
    tin: str | None
    link_code: str
    upload_token: str
    messenger_linked: bool = False
    pending_review: int = 0
    created_at: datetime


# --- documents / entries
class LineOut(ORM):
    item: str
    qty: Decimal | None
    unit_price: Decimal | None
    amount: Decimal


class EntryOut(ORM):
    id: str
    client_id: str
    client_name: str = ""
    document_id: str | None
    kind: str
    date: dt.date | None
    counterparty: str
    description: str
    amount: Decimal
    vat_amount: Decimal | None
    account_id: str | None
    account_name: str | None = None
    payment_method: str | None
    confidence: float
    status: str
    reject_reason: str | None
    field_confidence: dict = {}
    flags: list[str] = []
    lines: list[LineOut] = []
    created_at: datetime


class EntryPatch(BaseModel):
    kind: str | None = None
    date: dt.date | None = None
    counterparty: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=500)
    amount: Decimal | None = Field(default=None, ge=0)
    vat_amount: Decimal | None = Field(default=None, ge=0)
    account_id: str | None = None
    payment_method: str | None = None


class RejectIn(BaseModel):
    reason: str = Field(default="", max_length=300)


class DocumentOut(ORM):
    id: str
    client_id: str
    source: str
    mime: str
    filename: str
    doc_type: str | None
    status: str
    duplicate_of: str | None
    error: str | None
    received_at: datetime


class DocumentDetail(DocumentOut):
    extraction: dict | None = None
    entries: list[EntryOut] = []


class SummaryOut(BaseModel):
    client_id: str
    period_start: date
    period_end: date
    sales: Decimal
    expenses: Decimal
    estimated_profit: Decimal
    approved_entries: int
    pending_review: int
    top_expenses: list[dict]
