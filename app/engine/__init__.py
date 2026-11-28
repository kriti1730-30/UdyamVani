"""Conversation engine: a state machine over data/*.json, one file per stage (S0 to S7 and WAIT).

The stages are in 02_USER_FLOW.md. handle(inbound) runs one turn and returns his replies; the
shared code is in app/engine/core.py.
"""

from app.engine.core import STAGES, Turn, handle

__all__ = ["STAGES", "Turn", "handle"]
