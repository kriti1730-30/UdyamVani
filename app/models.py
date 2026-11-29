"""The SQLite data model: "Data model" in 04_WHATSAPP_VOICE_TECH.md.

All times are timezone-aware and come back in UTC; use utcnow(), never a naive datetime.
Encrypted columns hold ciphertext in the database and read back as plain text
(DATA_ENCRYPTION_KEY).
"""

import secrets
from datetime import datetime, timezone
from typing import Any, Optional

from sqlmodel import JSON, Field, SQLModel

from app.db import EncryptedString
from sqlalchemy import Column
from sqlalchemy.ext.declarative import DeferredReflection
from sqlalchemy.orm import DeclarativeBase


class BorrowerTables(DeferredReflection, DeclarativeBase):
    """Map the versioned tables after the atomic migration has installed them."""
    __abstract__ = True


class BorrowerProfile(BorrowerTables):
    __tablename__ = "profiles"
    sahayak_pan_enc = Column(EncryptedString)


class BorrowerCase(BorrowerTables):
    __tablename__ = "cases"
    pan_enc = Column(EncryptedString)


class CaseDocument(BorrowerTables):
    __tablename__ = "documents"
    file_path = Column(EncryptedString)


class DocumentFile(BorrowerTables):
    __tablename__ = "document_files"
    file_path_enc = Column(EncryptedString)


class Consent(BorrowerTables):
    __tablename__ = "consents"
    binding_snapshot_enc = Column(EncryptedString)

# documents.status values (04, "Data model").
DOCUMENT_STATUSES = (
    "pending",
    "received",
    "verified",
    "rejected",
    "not_applicable",
    "dont_have",
    "help_in_progress",
    "demo",
)

# events.name values, for the impact numbers (04, "Data model").
EVENT_NAMES = (
    "consent_given",
    "question_answered",
    "route_decided",
    "paper_received",
    "paper_dont_have",
    "warning_raised",
    "loan_ready",
    "itr_filed",
    "itr_verified",
    "reminder_sent",
    "reapplied_after_wait",
    "misheard_corrected",
    "language_changed",
    "deleted",
)


def utcnow() -> datetime:
    """The current time in UTC, timezone-aware, the way every table stores it."""
    return datetime.now(timezone.utc)


def new_status_token() -> str:
    """A random token for his status page /s/{token}."""
    return secrets.token_urlsafe(16)


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: Optional[int] = Field(default=None, primary_key=True)
    channel: str  # meta, sandbox or web
    wa_id: Optional[str] = Field(default=None, unique=True, index=True)  # WhatsApp users
    web_session: Optional[str] = Field(default=None, unique=True, index=True)  # browser chat users
    first_name: Optional[str] = None
    language: Optional[str] = None  # hi, en, gu, mr, ta or te
    mode: Optional[str] = None  # quick, normal or slow
    consent_at: Optional[datetime] = None
    status_token: str = Field(default_factory=new_status_token, unique=True, index=True)
    stage: str = "S0"  # S0 to S7, or WAIT
    created_at: datetime = Field(default_factory=utcnow)
    last_inbound_at: Optional[datetime] = None
    loan_approved_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None


class Profile(SQLModel, table=True):
    __tablename__ = "profile"

    user_id: int = Field(primary_key=True, foreign_key="users.id")
    sector: Optional[str] = None
    agri_purpose: Optional[str] = None
    loan_type: Optional[str] = None
    amount: Optional[int] = None  # rupees
    category: Optional[str] = None
    route: Optional[str] = None  # mudra, other or kcc
    loan_history: Optional[str] = None
    business_type: Optional[str] = None
    business_pan: Optional[str] = Field(default=None, sa_type=EncryptedString)  # encrypted
    gst_registered: Optional[bool] = None
    gst_scheme: Optional[str] = None
    presumptive: Optional[bool] = None
    filed_itr_before: Optional[bool] = None
    audited: Optional[bool] = None
    who_files: Optional[str] = None


class Document(SQLModel, table=True):
    __tablename__ = "documents"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    code: str  # D1 to D14, or L1
    status: str = "pending"  # one of DOCUMENT_STATUSES
    file_path: Optional[str] = Field(default=None, sa_type=EncryptedString)  # encrypted
    extracted_json: Optional[Any] = Field(default=None, sa_type=JSON)
    checks_json: Optional[Any] = Field(default=None, sa_type=JSON)
    received_at: Optional[datetime] = None


class BusinessDoc(SQLModel, table=True):
    __tablename__ = "business_docs"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    kind: str  # type_proof or bank_set
    item: str  # for example moa, aoa, board_resolution, partner_kyc
    person_index: Optional[int] = None  # which partner or director, for KYC items
    status: str = "pending"
    file_path: Optional[str] = Field(default=None, sa_type=EncryptedString)  # encrypted, as in documents
    extracted_json: Optional[Any] = Field(default=None, sa_type=JSON)


class LoanWarning(SQLModel, table=True):
    """A warning raised for him; codes and buckets are in data/warnings.json.

    Named LoanWarning so it does not hide Python's built-in Warning.
    """

    __tablename__ = "warnings"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    code: str  # for example W_NO_ITR
    bucket: str  # fix, wait or inform
    where: Optional[str] = None  # for example D3
    status: str = "open"  # open or resolved
    created_at: datetime = Field(default_factory=utcnow)
    resolved_at: Optional[datetime] = None


class Itr(SQLModel, table=True):
    __tablename__ = "itr"

    user_id: int = Field(primary_key=True, foreign_key="users.id")
    ay: Optional[str] = None  # assessment year
    form: Optional[str] = None  # ITR-3, ITR-4, ITR-5 or ITR-6
    who_files: Optional[str] = None
    login_status: Optional[str] = None
    client_status: Optional[str] = None  # the simulated add-client request
    requested_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    prefill_json: Optional[Any] = Field(default=None, sa_type=JSON)
    return_json: Optional[Any] = Field(default=None, sa_type=JSON)
    ack_no: Optional[str] = None
    filed_at: Optional[datetime] = None
    everify_due: Optional[datetime] = None
    verified_at: Optional[datetime] = None


class Reminder(SQLModel, table=True):
    __tablename__ = "reminders"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    kind: str
    due_at: datetime
    sent_at: Optional[datetime] = None
    template_name: Optional[str] = None  # from data/whatsapp_templates.json
    language: Optional[str] = None


class MessageLog(SQLModel, table=True):
    """Every message in and out. A password he types is never logged (Turn.redact_inbound)."""

    __tablename__ = "messages_log"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    direction: str  # in or out
    type: str  # text, audio, interactive, document, image or template
    message_id: Optional[str] = Field(default=None, index=True)  # in: the channel's id; out: the messages.json id
    text: Optional[str] = None
    transcript: Optional[str] = None
    confidence: Optional[float] = None
    language: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)


class Event(SQLModel, table=True):
    """One event for the impact numbers (EVENT_NAMES). user_id is cleared when his data is deleted."""

    __tablename__ = "events"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, foreign_key="users.id", index=True)
    name: str = Field(index=True)
    value: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)
