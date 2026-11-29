"""Shared engine code: one turn of the conversation.

handle() finds or makes the user, turns a voice note into text with speech-to-text, runs the
handler of his stage, logs the turn and returns the replies: messages from data/messages.json
in his language. A stage file defines handle(turn) and adds replies with turn.say(message_id).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from types import ModuleType
from typing import Any

from sqlmodel import Session, select

from app.channels.base import InboundMessage
from app.config import get_settings
from app.content import Message, get_content
from app.db import session_scope
from app.engine import s0_start, s1_questions, s2_plan, s3_papers, s4_checks, s5_filing, s6_loan_ready, s7_after, wait
from app.models import MessageLog, User, utcnow
from app.speech import SpeechToText, Transcript, get_stt

# users.stage -> the file that handles it.
STAGES: dict[str, ModuleType] = {
    "S0": s0_start,
    "S1": s1_questions,
    "S2": s2_plan,
    "S3": s3_papers,
    "S4": s4_checks,
    "S5": s5_filing,
    "S6": s6_loan_ready,
    "S7": s7_after,
    "WAIT": wait,
}


@dataclass
class Turn:
    """One message from him, and the replies to it."""

    db: Session
    user: User
    inbound: InboundMessage
    text: str  # what he typed, or the transcript of his voice note
    transcript: Transcript | None = None
    replies: list[Message] = field(default_factory=list)
    redact_inbound: bool = False  # set it when his message is a password, so it is never logged

    @property
    def lang(self) -> str:
        """His language, or DEFAULT_LANGUAGE until he has one."""
        return self.user.language or get_settings().default_language

    def say(self, message_id: str, **values: Any) -> Message:
        """Add a reply: the message from data/messages.json in his language."""
        message = get_content().message(message_id, self.lang, **values)
        self.replies.append(message)
        return message


def handle(inbound: InboundMessage, *, stt: SpeechToText | None = None) -> list[Message]:
    """Run one turn for a message from him and return the replies, in order."""
    with session_scope() as db:
        user = _find_or_make_user(db, inbound)
        transcript = None
        text = inbound.text or ""
        if inbound.type == "audio":
            transcript = (stt or get_stt()).transcribe(inbound.media or b"", user.language)
            text = transcript.text
        turn = Turn(db=db, user=user, inbound=inbound, text=text, transcript=transcript)
        _stage_handler(user.stage)(turn)
        user.last_inbound_at = utcnow()
        db.add(user)
        _log(db, turn)
        return list(turn.replies)


def _find_or_make_user(db: Session, inbound: InboundMessage) -> User:
    web = inbound.channel == "web"
    key = User.web_session if web else User.wa_id
    user = db.exec(select(User).where(key == inbound.user_key)).first()
    if user is None:
        user = User(channel=inbound.channel)
        if web:
            user.web_session = inbound.user_key
        else:
            user.wa_id = inbound.user_key
        db.add(user)
        db.flush()
    return user


def _stage_handler(stage: str) -> Callable[[Turn], None]:
    handler = getattr(STAGES.get(stage), "handle", None)
    if handler is None:
        raise NotImplementedError(f"stage {stage!r} has no handler yet")
    return handler


def _log(db: Session, turn: Turn) -> None:
    inbound, transcript = turn.inbound, turn.transcript
    db.add(
        MessageLog(
            user_id=turn.user.id,
            direction="in",
            type=inbound.type,
            message_id=inbound.message_id,
            text=None if turn.redact_inbound else (inbound.text or inbound.reply_id or inbound.caption),
            transcript=None if turn.redact_inbound or transcript is None else transcript.text,
            confidence=None if transcript is None else transcript.confidence,
            language=(transcript.language if transcript else None) or turn.user.language,
        )
    )
    for reply in turn.replies:
        db.add(
            MessageLog(
                user_id=turn.user.id,
                direction="out",
                type="interactive" if reply.buttons or reply.list_menu else "text",
                message_id=reply.id,
                text=reply.text,
                language=reply.lang,
            )
        )
