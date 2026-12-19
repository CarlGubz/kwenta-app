"""Database models. Every tenant-owned row is reachable from a Firm.

JSON columns use JSONB on PostgreSQL and plain JSON elsewhere (SQLite for tests).
"""

import datetime as dt
import enum
import secrets
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _link_code() -> str:
    return "KW-" + secrets.token_hex(3).upper()


class Role(str, enum.Enum):
    admin = "admin"
    reviewer = "reviewer"


class AccountType(str, enum.Enum):
    income = "income"
    expense = "expense"
    asset = "asset"
    liability = "liability"
    equity = "equity"


class DocSource(str, enum.Enum):
    web = "web"
    messenger = "messenger"
    viber = "viber"


class DocStatus(str, enum.Enum):
    received = "received"
    processing = "processing"
    needs_review = "needs_review"
    approved = "approved"
    rejected = "rejected"
    failed = "failed"


class EntryStatus(str, enum.Enum):
    proposed = "proposed"
    approved = "approved"
    rejected = "rejected"


class EntryKind(str, enum.Enum):
    expense = "expense"
    sale = "sale"


class Firm(Base):
    __tablename__ = "firms"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200))
    plan: Mapped[str] = mapped_column(String(30), default="pilot")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    users: Mapped[list["User"]] = relationship(back_populates="firm")
    clients: Mapped[list["ClientBusiness"]] = relationship(back_populates="firm")


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    firm_id: Mapped[str] = mapped_column(ForeignKey("firms.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    full_name: Mapped[str] = mapped_column(String(200), default="")
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[Role] = mapped_column(Enum(Role, native_enum=False), default=Role.reviewer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    firm: Mapped[Firm] = relationship(back_populates="users")


class ClientBusiness(Base):
    __tablename__ = "client_businesses"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    firm_id: Mapped[str] = mapped_column(ForeignKey("firms.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    industry: Mapped[str] = mapped_column(String(100), default="")
    tin: Mapped[str | None] = mapped_column(String(30), nullable=True)
    # Owner types this code in Messenger to link their chat to this business.
    link_code: Mapped[str] = mapped_column(String(20), unique=True, default=_link_code)
    # Secret token for the owner's web upload page.
    upload_token: Mapped[str] = mapped_column(
        String(64), unique=True, default=lambda: secrets.token_urlsafe(24)
    )
    messenger_psid: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    firm: Mapped[Firm] = relationship(back_populates="clients")


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (UniqueConstraint("firm_id", "code"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    firm_id: Mapped[str] = mapped_column(ForeignKey("firms.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(120))
    type: Mapped[AccountType] = mapped_column(Enum(AccountType, native_enum=False))


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    client_id: Mapped[str] = mapped_column(
        ForeignKey("client_businesses.id", ondelete="CASCADE"), index=True
    )
    source: Mapped[DocSource] = mapped_column(Enum(DocSource, native_enum=False))
    blob_path: Mapped[str] = mapped_column(String(500))
    mime: Mapped[str] = mapped_column(String(100))
    filename: Mapped[str] = mapped_column(String(300), default="")
    doc_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    status: Mapped[DocStatus] = mapped_column(
        Enum(DocStatus, native_enum=False), default=DocStatus.received, index=True
    )
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    duplicate_of: Mapped[str | None] = mapped_column(String(36), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    client: Mapped[ClientBusiness] = relationship()
    extractions: Mapped[list["Extraction"]] = relationship(back_populates="document")
    entries: Mapped[list["Entry"]] = relationship(back_populates="document")


class Extraction(Base):
    __tablename__ = "extractions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    pipeline: Mapped[dict] = mapped_column(JSONType, default=dict)  # which OCR/LLM/prompt versions
    raw_ocr: Mapped[dict] = mapped_column(JSONType, default=dict)
    structured: Mapped[dict] = mapped_column(JSONType, default=dict)
    field_confidence: Mapped[dict] = mapped_column(JSONType, default=dict)
    flags: Mapped[list] = mapped_column(JSONType, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    document: Mapped[Document] = relationship(back_populates="extractions")


class Entry(Base):
    __tablename__ = "entries"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    client_id: Mapped[str] = mapped_column(
        ForeignKey("client_businesses.id", ondelete="CASCADE"), index=True
    )
    document_id: Mapped[str | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    kind: Mapped[EntryKind] = mapped_column(Enum(EntryKind, native_enum=False), default=EntryKind.expense)
    date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    counterparty: Mapped[str] = mapped_column(String(200), default="")
    description: Mapped[str] = mapped_column(String(500), default="")
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    vat_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    account_id: Mapped[str | None] = mapped_column(ForeignKey("accounts.id"), nullable=True)
    payment_method: Mapped[str | None] = mapped_column(String(40), nullable=True)
    confidence: Mapped[float] = mapped_column(default=0.0)
    status: Mapped[EntryStatus] = mapped_column(
        Enum(EntryStatus, native_enum=False), default=EntryStatus.proposed, index=True
    )
    reject_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    document: Mapped[Document | None] = relationship(back_populates="entries")
    account: Mapped[Account | None] = relationship()
    lines: Mapped[list["EntryLine"]] = relationship(
        back_populates="entry", cascade="all, delete-orphan"
    )


class EntryLine(Base):
    __tablename__ = "entry_lines"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    entry_id: Mapped[str] = mapped_column(ForeignKey("entries.id", ondelete="CASCADE"), index=True)
    item: Mapped[str] = mapped_column(String(300))
    qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))

    entry: Mapped[Entry] = relationship(back_populates="lines")


class Correction(Base):
    __tablename__ = "corrections"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    entry_id: Mapped[str] = mapped_column(ForeignKey("entries.id", ondelete="CASCADE"), index=True)
    field: Mapped[str] = mapped_column(String(50))
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class VendorMemory(Base):
    """Learned vendor -> account mapping per client, built from approvals."""

    __tablename__ = "vendor_memory"
    __table_args__ = (UniqueConstraint("client_id", "vendor_normalized"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    client_id: Mapped[str] = mapped_column(
        ForeignKey("client_businesses.id", ondelete="CASCADE"), index=True
    )
    vendor_normalized: Mapped[str] = mapped_column(String(200))
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    hits: Mapped[int] = mapped_column(Integer, default=1)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    firm_id: Mapped[str] = mapped_column(ForeignKey("firms.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    action: Mapped[str] = mapped_column(String(60))
    target: Mapped[str] = mapped_column(String(120))
    payload: Mapped[dict] = mapped_column(JSONType, default=dict)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
