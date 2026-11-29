"""S7 After (02_USER_FLOW.md): reminders, outcome, wait countdown, deletion.

Not built yet (reminders are Lane E, deletion Lane D). Until then a message here gets the help
line, so he always hears what he can say.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.engine.core import Turn


def enter(turn: Turn) -> None:
    turn.state.step = None


def handle(turn: Turn) -> None:
    turn.say("help")
