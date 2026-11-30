"""Where each person is in the conversation, saved after every turn so he can stop and come back.

One row per user in `engine_state` (owned by the engine): the step whose answer we are waiting
for, the values to ask it again with, and the engine's working data (checklist, misses, the
answer waiting for a read-back). The stage itself stays in users.stage.
"""

from __future__ import annotations

import weakref
from datetime import datetime
from typing import Any, Optional

from sqlalchemy.engine import Engine
from sqlalchemy.orm import registry
from sqlalchemy.orm.attributes import flag_modified
from sqlmodel import JSON, Field, Session, SQLModel

from app.db import get_engine
from app.models import utcnow


class _EngineTables(SQLModel, registry=registry()):
    """The engine's own tables, kept out of the shared data model (app/models.py, SQLModel.metadata)."""


class EngineState(_EngineTables, table=True):
    __tablename__ = "engine_state"

    user_id: int = Field(primary_key=True)  # users.id (a separate metadata, so no foreign key)
    step: Optional[str] = None  # the message id whose answer we wait for
    data: dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    updated_at: datetime = Field(default_factory=utcnow)


# Engines that already have the table. Held weakly: a disposed engine's id() can be reused by a
# new engine on another database (tests reset the engine), which must still get its table.
_ready: "weakref.WeakSet[Engine]" = weakref.WeakSet()


def ensure_table(engine: Engine | None = None) -> None:
    """Create engine_state if this database does not have it yet (once per engine)."""
    engine = engine or get_engine()
    if engine not in _ready:
        EngineState.__table__.create(bind=engine, checkfirst=True)
        _ready.add(engine)


def load(db: Session, user_id: int) -> EngineState:
    """His state; call ensure_table() before opening the session (SQLite locks during a write)."""
    state = db.get(EngineState, user_id)
    if state is None:
        state = EngineState(user_id=user_id, data={})
        db.add(state)
    # Work on a copy so the JSON column sees a new value when it is saved.
    state.data = dict(state.data or {})
    return state


def save(db: Session, state: EngineState) -> None:
    state.data = dict(state.data)
    flag_modified(state, "data")  # a JSON column does not see changes inside the dict
    state.updated_at = utcnow()
    db.add(state)
