"""A voice note from fixtures/webhook_samples.json, through the mock channel and mock speech."""

import json
from pathlib import Path

from sqlmodel import select

from app.channels import MockChannel
from app.content import get_content
from app.db import session_scope
from app.models import MessageLog, User
from app.speech import MockTTS

FIXTURES = json.loads(
    (Path(__file__).resolve().parents[2] / "fixtures" / "webhook_samples.json").read_text(encoding="utf-8")
)


def test_a_voice_note_from_the_fixtures_gets_a_voice_note_and_the_greeting_back(database):
    payload = FIXTURES["voice_note"]
    media_id = payload["entry"][0]["changes"][0]["value"]["messages"][0]["audio"]["id"]
    channel = MockChannel(media={media_id: "namaste".encode("utf-8")})  # what the mock STT hears
    tts = MockTTS()

    replies = channel.handle_webhook(payload, tts=tts)

    greeting = get_content().message("greeting", "hi")
    assert replies[0] == greeting
    # A voice note first, then the same words as text, to the sender.
    assert [sent.kind for sent in channel.sent[:2]] == ["voice", "message"]
    assert channel.sent[1].message == greeting
    assert {sent.to for sent in channel.sent} == {"919800000001"}
    assert tts.spoken[0] == (greeting.text, "hi", 1.0)

    with session_scope() as db:
        user = db.exec(select(User)).one()
        heard = db.exec(select(MessageLog).where(MessageLog.direction == "in")).one()
    assert (user.channel, user.wa_id) == ("meta", "919800000001")
    assert (heard.type, heard.message_id, heard.transcript) == ("audio", "wamid.TEST_VOICE_1", "namaste")
