"""Lane 0 tables: inbound WhatsApp messages (dedupe), wa_id and BSUID pairs, delivery statuses.

They hold ids, types, sizes and hashes only: no message text and no media bytes. Downloaded media
is written encrypted (DATA_ENCRYPTION_KEY) under FILES_DIR/wa_media/ and its path is stored
encrypted. The deletion rules (app/deletion/) own removing it.
"""

from __future__ import annotations

import hashlib
import weakref
from datetime import datetime
from pathlib import Path
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import registry
from sqlmodel import Field, Session, SQLModel, select

from app.channels.base import InboundMessage
from app.channels.cloud_api import StatusUpdate
from app.config import get_settings
from app.db import EncryptedString, EncryptionKeyMissing, encrypt_bytes, get_engine, session_scope
from app.models import utcnow


class LaneZeroTable(SQLModel, registry=registry()):
    """Lane 0's own metadata: these tables stay out of the shared data model (app/models.py) and
    are created on first use by ensure_tables()."""


_ready: weakref.WeakSet = weakref.WeakSet()  # engines whose Lane 0 tables exist


def ensure_tables() -> None:
    engine = get_engine()
    if engine not in _ready:
        LaneZeroTable.metadata.create_all(engine)
        _ready.add(engine)


class WaInbound(LaneZeroTable, table=True):
    """One inbound WhatsApp message, claimed once by its message id."""

    __tablename__ = "wa_inbound"

    id: Optional[int] = Field(default=None, primary_key=True)
    message_id: str = Field(unique=True, index=True)
    wa_id: Optional[str] = Field(default=None, index=True)
    bsuid: Optional[str] = Field(default=None, index=True)
    type: str
    sent_at: Optional[int] = None  # WhatsApp's timestamp, Unix seconds
    received_at: datetime = Field(default_factory=utcnow)
    media_id: Optional[str] = None
    mime_type: Optional[str] = None
    media_bytes: Optional[int] = None
    media_sha256: Optional[str] = Field(default=None, index=True)
    media_path: Optional[str] = Field(default=None, sa_type=EncryptedString)
    status: str = "received"  # received, downloaded, processed or failed
    error: Optional[str] = None  # an error class or Meta error code, never content


class WaContact(LaneZeroTable, table=True):
    """A WhatsApp user's phone-number id and business-scoped user id, seen together."""

    __tablename__ = "wa_contacts"

    id: Optional[int] = Field(default=None, primary_key=True)
    wa_id: Optional[str] = Field(default=None, index=True)
    bsuid: Optional[str] = Field(default=None, index=True)
    first_seen: datetime = Field(default_factory=utcnow)
    last_seen: datetime = Field(default_factory=utcnow)


class WaStatus(LaneZeroTable, table=True):
    """A delivery status webhook for a message we sent."""

    __tablename__ = "wa_statuses"

    id: Optional[int] = Field(default=None, primary_key=True)
    message_id: Optional[str] = Field(default=None, index=True)
    status: str
    error_codes: Optional[str] = None
    sent_at: Optional[int] = None
    received_at: datetime = Field(default_factory=utcnow)


def claim(inbound: InboundMessage) -> bool:
    """Record the message; False when this message id was already seen (a webhook retry)."""
    if not inbound.message_id:
        return True
    ensure_tables()
    try:
        with session_scope() as db:
            db.add(
                WaInbound(
                    message_id=inbound.message_id,
                    wa_id=inbound.wa_id,
                    bsuid=inbound.bsuid,
                    type=inbound.type,
                    sent_at=inbound.timestamp,
                    media_id=inbound.media_id,
                    mime_type=inbound.mime_type,
                )
            )
            _remember_contact(db, inbound.wa_id, inbound.bsuid)
    except IntegrityError:
        return False
    return True


def _remember_contact(db: Session, wa_id: str | None, bsuid: str | None) -> None:
    if not (wa_id or bsuid):
        return
    found = None
    if wa_id:
        found = db.exec(select(WaContact).where(WaContact.wa_id == wa_id)).first()
    if found is None and bsuid:
        found = db.exec(select(WaContact).where(WaContact.bsuid == bsuid)).first()
    if found is None:
        db.add(WaContact(wa_id=wa_id, bsuid=bsuid))
        return
    found.wa_id = found.wa_id or wa_id
    if bsuid and found.bsuid != bsuid:
        found.bsuid = bsuid  # a BSUID can rotate (user_id_update); keep the latest
    found.last_seen = utcnow()
    db.add(found)


def save_media(inbound: InboundMessage) -> None:
    """Hash the downloaded media, write it encrypted, and record size, hash and path."""
    data = inbound.media or b""
    inbound.media_sha256 = hashlib.sha256(data).hexdigest()
    path = None
    try:
        sealed = encrypt_bytes(data)
        folder = Path(get_settings().files_dir) / "wa_media"
        folder.mkdir(parents=True, exist_ok=True)
        name = hashlib.sha256((inbound.message_id or inbound.media_sha256).encode()).hexdigest()[:32]
        path = folder / f"{name}.bin"
        path.write_bytes(sealed)
    except EncryptionKeyMissing:
        path = None  # without a key nothing is written to disk; the bytes stay in memory only
    update(inbound.message_id, status="downloaded", media_bytes=len(data), media_sha256=inbound.media_sha256,
           media_path=None if path is None else str(path))


def update(message_id: str | None, **fields: object) -> None:
    if not message_id:
        return
    ensure_tables()
    with session_scope() as db:
        row = db.exec(select(WaInbound).where(WaInbound.message_id == message_id)).first()
        if row is None:
            return
        for key, value in fields.items():
            setattr(row, key, value)
        db.add(row)


def record_status(status: StatusUpdate) -> None:
    ensure_tables()
    with session_scope() as db:
        db.add(
            WaStatus(
                message_id=status.message_id,
                status=status.status,
                error_codes=",".join(str(code) for code in status.error_codes) or None,
                sent_at=status.timestamp,
            )
        )
