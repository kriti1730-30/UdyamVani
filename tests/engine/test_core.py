from types import SimpleNamespace

from sqlmodel import select

from app.channels import InboundMessage
from app.content import get_content
from app.db import session_scope
from app.engine import STAGES, handle
from app.models import MessageLog, User


def inbound(**fields):
    fields.setdefault("channel", "web")
    fields.setdefault("user_key", "session-one")
    fields.setdefault("type", "text")
    return InboundMessage(**fields)


def test_every_stage_has_its_own_file():
    assert list(STAGES) == ["S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7", "WAIT"]
    assert len({module.__name__ for module in STAGES.values()}) == 9


def test_a_new_user_hears_the_greeting_in_the_default_language(database):
    replies = handle(inbound(text="namaste"))
    assert replies[0] == get_content().message("greeting", "hi")


def test_one_user_per_wa_id_or_web_session(database):
    handle(inbound(text="first"))
    handle(inbound(text="second"))
    handle(inbound(channel="meta", user_key="919800000001", text="third"))
    with session_scope() as db:
        users = db.exec(select(User)).all()
    assert sorted((u.channel, u.wa_id, u.web_session) for u in users) == [
        ("meta", "919800000001", None),
        ("web", None, "session-one"),
    ]
    assert all(u.last_inbound_at is not None for u in users)


def test_a_voice_note_is_transcribed_and_the_turn_is_logged(database):
    replies = handle(inbound(type="audio", media="do lakh".encode("utf-8"), message_id="web.1"))
    with session_scope() as db:
        logs = db.exec(select(MessageLog).order_by(MessageLog.id)).all()
    heard, *answered = logs
    assert (heard.direction, heard.type, heard.message_id, heard.transcript, heard.confidence) == (
        "in",
        "audio",
        "web.1",
        "do lakh",
        1.0,
    )
    assert [(log.direction, log.message_id, log.text) for log in answered] == [
        ("out", reply.id, reply.text) for reply in replies
    ]


def test_a_password_he_sends_is_never_logged(database, monkeypatch):
    def password_step(turn):
        turn.redact_inbound = True
        turn.say("greeting")

    monkeypatch.setitem(STAGES, "S0", SimpleNamespace(handle=password_step))
    handle(inbound(text="Secret@123"))
    with session_scope() as db:
        heard = db.exec(select(MessageLog).where(MessageLog.direction == "in")).one()
    assert heard.text is None and heard.transcript is None
