"""Checks the persona helper itself. The persona journeys go in their own test files."""

from types import SimpleNamespace

import pytest

from app.engine import STAGES
from tests.e2e.helper import WebChat, play, tap, upload, voice


@pytest.fixture
def greeting_only(monkeypatch):
    """Pin S0 to always answer with the greeting, so these checks don't change when S0 grows."""
    monkeypatch.setitem(STAGES, "S0", SimpleNamespace(handle=lambda turn: turn.say("greeting")))


def test_every_kind_of_answer_goes_through_web_message_in_one_session(chat, greeting_only):
    assert chat.ids("namaste") == ["greeting"]
    session = chat.session
    chat.send(tap("consent_ask:start"))
    chat.send(voice("do lakh"))
    chat.send(upload("bill.jpg", b"made-up photo", "image/jpeg", caption="Sharma ji ka bill"))
    assert chat.session == session
    assert [what.describe() for what, _ in chat.history] == [
        "text 'namaste'",
        "tap 'consent_ask:start'",
        "voice 'do lakh'",
        "file 'bill.jpg' with 'Sharma ji ka bill'",
    ]


def test_play_checks_the_ids_that_come_back_and_explains_a_mismatch(client, greeting_only):
    play(client, [("namaste", ["greeting"]), (tap("consent_ask:start"), ["greeting"])])
    with pytest.raises(AssertionError, match=r"step 2: expected \['consent_ask'\], got \['greeting'\]"):
        play(client, [("namaste", ["greeting"]), ("phir se", ["consent_ask"])])


def test_two_chats_do_not_mix(client, greeting_only):
    first, second = WebChat(client), WebChat(client)
    first.send("namaste")
    second.send("namaste")
    assert first.session != second.session
