"""Persona 1 / first-time filer: language picker to the readiness result, in Hindi and in English,
through /web/message and through the WhatsApp webhook samples (fixtures/webhook_samples.json)."""

import copy
import json
from pathlib import Path

import pytest
from sqlmodel import select

from app import config
from app.channels import MockChannel
from app.content import get_content
from app.db import session_scope
from app.engine.s6_loan_ready import readiness
from app.models import LoanWarning, User
from app.speech import MockTTS
from tests.e2e.first_time_filer import check_readiness, steps
from tests.e2e.helper import WebChat, tap, upload, voice

SAMPLES = json.loads((Path(__file__).resolve().parents[2] / "fixtures" / "webhook_samples.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def lane_a(monkeypatch):
    monkeypatch.setenv("ENABLE_LANE_A", "true")
    config.get_settings.cache_clear()


def parts(replies):
    return [part for reply in replies for part in reply["parts"]]


def web_send(kind, value):
    if kind == "text":
        return value
    if kind == "tap":
        return tap(value)
    if kind == "voice":
        return voice(value)
    name, mime = value
    return upload(name, b"SIMULATED demo paper", mime)


@pytest.mark.parametrize("lang", ["hi", "en"])
def test_first_time_filer_through_web_message(client, lang):
    chat = WebChat(client)
    for number, (kind, value, expected) in enumerate(steps(lang), start=1):
        replies = chat.send(web_send(kind, value))
        assert parts(replies) == expected, f"step {number} ({kind} {value!r})\n{chat.conversation()}"
        if number > 1:  # after the picker, every reply is in his language
            assert {r["lang"] for r in replies} == {lang}, f"step {number}"

    with session_scope() as db:
        user = db.exec(select(User)).one()
        open_codes = {w.code for w in db.exec(select(LoanWarning).where(LoanWarning.status == "open"))}
    assert (user.language, user.mode, user.stage) == (lang, "slow", "S6")
    assert open_codes == {"W_GST_NOT_REGISTERED"}  # W_NO_ITR, second proof and balance sheet resolved
    check_readiness(readiness(user.id))

    # Every bubble keeps to WhatsApp's body limits.
    limits = get_content().rules["whatsapp_limits"]
    for _, replies in chat.history:
        for reply in replies:
            limit = limits["body_text_max_chars"] if reply["buttons"] else limits["list_body_max_chars"]
            assert len(reply["text"]) <= limit


def test_the_first_reply_carries_the_trust_line_in_hindi_and_english(client):
    reply = WebChat(client).send("namaste")
    assert len(reply) == 1
    for lang in ("hi", "en"):
        assert get_content().text("trust_line", lang) in reply[0]["text"]


# The same journey through the WhatsApp channel, built from the webhook samples.


def _payload(kind, value, number):
    if kind in ("text", "voice"):
        payload = copy.deepcopy(SAMPLES["text" if kind == "text" else "voice_note"])
    elif kind == "tap":
        payload = copy.deepcopy(SAMPLES["button_reply"])
    else:
        name, mime = value
        payload = copy.deepcopy(SAMPLES["document_pdf" if mime == "application/pdf" else "image_bill_photo"])
    message = payload["entry"][0]["changes"][0]["value"]["messages"][0]
    message["id"] = f"wamid.FTF_{number}"
    media = {}
    if kind == "text":
        message["text"]["body"] = value
    elif kind == "voice":
        message["audio"]["id"] = f"MEDIA_{number}"
        media[f"MEDIA_{number}"] = value.encode("utf-8")  # the mock speech-to-text hears these words
    elif kind == "tap":
        message["interactive"]["button_reply"] = {"id": value, "title": value}
    else:
        kind_key = "document" if mime == "application/pdf" else "image"
        message[kind_key]["id"] = f"MEDIA_{number}"
        if kind_key == "document":
            message[kind_key]["filename"] = name
        media[f"MEDIA_{number}"] = b"SIMULATED demo paper"
    return payload, media


def test_first_time_filer_through_the_whatsapp_webhook_samples(database):
    wa_id = SAMPLES["text"]["entry"][0]["changes"][0]["value"]["messages"][0]["from"]
    tts = MockTTS()
    for number, (kind, value, expected) in enumerate(steps("hi"), start=1):
        payload, media = _payload(kind, value, number)
        channel = MockChannel(media=media)
        replies = channel.handle_webhook(payload, tts=tts)
        assert [p for r in replies for p in r.parts] == expected, f"step {number} ({kind} {value!r})"
        # Each bubble goes out as a voice note, then the same words as text with buttons or a list.
        assert [s.kind for s in channel.sent] == ["voice", "message"] * len(replies)
        assert {s.to for s in channel.sent} == {wa_id}
        if number <= 4:  # S0: at most rules.flow.s0_max_messages WhatsApp messages per turn
            assert len(channel.sent) <= get_content().rules["flow"]["s0_max_messages"]

    with session_scope() as db:
        user = db.exec(select(User)).one()
    assert (user.channel, user.wa_id, user.first_name, user.language) == ("meta", wa_id, "Dada", "hi")
    check_readiness(readiness(user.id))
