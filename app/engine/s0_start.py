"""S0 Start (02_USER_FLOW.md): greeted, trust line said, consent given, language and talking mode set.

STUB from the foundation: every message gets the greeting from data/messages.json. Task M3
builds the real S0.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.engine.core import Turn


def handle(turn: Turn) -> None:
    turn.say("greeting")
