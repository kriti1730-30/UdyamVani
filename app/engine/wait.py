"""WAIT, banking-history wait (02_USER_FLOW.md): 6 months pass; fresh statement rechecked.

Not built yet (the countdown templates are Lane E, the S4 recheck Lane C). Until then a message
here gets the help line.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.engine.core import Turn


def enter(turn: Turn) -> None:
    turn.state.step = None


def handle(turn: Turn) -> None:
    turn.say("help")
