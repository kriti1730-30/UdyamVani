"""Persona 10, the judge on the browser chat, as far as the page can take it.

The conversation engine still answers from S0, so this does not claim loan-ready.
It checks the cheap-phone page: language first, a voice upload, a tapped reply,
and the labelled demo-paper button.
"""

from sqlmodel import select

from app.content import get_content
from app.db import session_scope
from app.models import MessageLog


def test_persona_10_browser_chat(client):
    picker = client.get("/try")
    assert picker.status_code == 200
    assert "हिन्दी" in picker.text
    assert get_content().text("trust_line", "hi") in picker.text

    chat = client.post("/try/language", data={"lang": "hi"}, follow_redirects=True)
    assert get_content().text("greeting", "hi") in chat.text
    assert get_content().text("web_demo_paper_button", "hi") in chat.text

    uploaded = client.post(
        "/try/upload",
        data={"message_id": "persona10voice", "index": 0, "total": 1, "mime": "audio/webm", "filename": "note.webm"},
        files={"chunk": ("note.webm", "namaste".encode("utf-8"), "audio/webm")},
    )
    assert uploaded.status_code == 200
    assert uploaded.json()["saved"] is True
    replay = client.get(uploaded.json()["messages"][0]["replay"])
    assert replay.content.startswith(b"RIFF")

    client.post("/try/send", data={"reply": "consent_ask:start"}, follow_redirects=True)
    client.post("/try/demo-paper", follow_redirects=True)
    with session_scope() as db:
        inbound = db.exec(select(MessageLog).where(MessageLog.direction == "in")).all()
    texts = [(row.type, row.text) for row in inbound]
    assert ("interactive", "consent_ask:start") in texts
    # The demo paper arrives as a labelled demo document (status "demo" on a paper step).
    assert ("document", get_content().text("web_demo_paper_button", "hi")) in texts
    assert any(row.type == "audio" for row in inbound)
