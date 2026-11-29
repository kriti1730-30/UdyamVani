from sqlmodel import select

from app.content import get_content
from app.db import session_scope
from app.models import MessageLog, User


def test_the_first_message_gets_a_session_and_the_greeting(client):
    answer = client.post("/web/message", json={"text": "namaste"})
    assert answer.status_code == 200
    body = answer.json()
    assert len(body["session"]) >= 8
    assert body["messages"][0] == get_content().message("greeting", "hi").to_dict()


def test_the_same_session_is_the_same_user(client):
    session = client.post("/web/message", json={"text": "namaste"}).json()["session"]
    again = client.post("/web/message", json={"session": session, "text": "phir se"})
    assert again.json()["session"] == session
    with session_scope() as db:
        assert len(db.exec(select(User)).all()) == 1


def test_taps_voice_notes_and_files_come_in_as_messages(client):
    session = "session-for-test"
    client.post("/web/message", json={"session": session, "reply": "consent_ask:start"})
    client.post(
        "/web/message",
        data={"session": session},
        files={"file": ("note.webm", "do lakh".encode("utf-8"), "audio/webm")},
    )
    client.post(
        "/web/message",
        data={"session": session, "text": "AIS"},
        files={"file": ("ais.pdf", b"%PDF-1.4 made-up test file", "application/pdf")},
    )
    with session_scope() as db:
        heard = db.exec(select(MessageLog).where(MessageLog.direction == "in").order_by(MessageLog.id)).all()
    assert [(log.type, log.text, log.transcript) for log in heard] == [
        ("interactive", "consent_ask:start", None),
        ("audio", None, "do lakh"),
        ("document", "AIS", None),
    ]


def test_an_empty_message_still_gets_an_answer(client):
    answer = client.post("/web/message")
    assert answer.status_code == 200 and answer.json()["messages"]


def test_a_bad_session_or_body_is_refused(client):
    assert client.post("/web/message", json={"session": "../../etc"}).status_code == 400
    bad_json = client.post("/web/message", content=b"not json", headers={"content-type": "application/json"})
    assert bad_json.status_code == 400
    assert client.post("/web/message", json=["a list"]).status_code == 400
