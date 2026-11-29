"""The SQLite database: engine, sessions, and encryption at rest.

The foundation tables and the versioned borrower-case contracts share one database.
"""

from __future__ import annotations

import base64
import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet
from sqlalchemy import String, event
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.types import TypeDecorator
from sqlmodel import Session, SQLModel, create_engine

from app.config import get_settings

_engine: Engine | None = None


def get_engine() -> Engine:
    """The engine for DATABASE_URL, made on first use."""
    global _engine
    if _engine is None:
        url = get_settings().database_url
        connect_args = {}
        if url.startswith("sqlite"):
            # FastAPI runs request handlers in a thread pool.
            connect_args["check_same_thread"] = False
            database = make_url(url).database
            if database and database != ":memory:":
                Path(database).parent.mkdir(parents=True, exist_ok=True)
        _engine = create_engine(url, connect_args=connect_args)
        if url.startswith("sqlite"):
            @event.listens_for(_engine, "connect")
            def enable_foreign_keys(connection, _record):
                connection.execute("PRAGMA foreign_keys = ON")
    return _engine


def init_db() -> None:
    """Create every table in app/models.py that does not exist yet."""
    from app import models  # noqa: F401  (importing the models registers their tables)

    from app.contracts.migrate import migrate

    engine = get_engine()
    SQLModel.metadata.create_all(engine)
    if not get_settings().borrower_case_contracts:
        return
    connection = engine.raw_connection()
    try:
        migrate(connection.driver_connection)
    finally:
        connection.close()
    models.BorrowerTables.prepare(engine)


def reset_engine() -> None:
    """Close the engine, so the next use reads DATABASE_URL again (used by tests)."""
    global _engine
    if _engine is not None:
        _engine.dispose()
    _engine = None


@contextmanager
def session_scope() -> Iterator[Session]:
    """A session that commits at the end, or rolls back if something fails."""
    with Session(get_engine(), expire_on_commit=False) as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise


# Encryption at rest ("Privacy and trust" in 04: files and PANs are encrypted at rest).


class EncryptionKeyMissing(RuntimeError):
    """DATA_ENCRYPTION_KEY is empty, so nothing can be stored encrypted."""


@lru_cache
def _fernet(key: str) -> Fernet:
    try:
        return Fernet(key.encode("ascii"))
    except ValueError:
        # Not a Fernet key: derive one from the text, so any long random string works.
        digest = hashlib.sha256(key.encode("utf-8")).digest()
        return Fernet(base64.urlsafe_b64encode(digest))


def _cipher() -> Fernet:
    key = get_settings().data_encryption_key
    if not key:
        raise EncryptionKeyMissing("Set DATA_ENCRYPTION_KEY in .env to store PANs and files.")
    return _fernet(key)


def encrypt_bytes(data: bytes) -> bytes:
    """Encrypt bytes with DATA_ENCRYPTION_KEY, for example a file before it is written."""
    return _cipher().encrypt(data)


def decrypt_bytes(token: bytes) -> bytes:
    """Decrypt bytes made by encrypt_bytes."""
    return _cipher().decrypt(token)


class EncryptedString(TypeDecorator):
    """A text column stored encrypted with DATA_ENCRYPTION_KEY; it reads back as plain text."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return encrypt_bytes(value.encode("utf-8")).decode("ascii")

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return decrypt_bytes(value.encode("ascii")).decode("utf-8")
