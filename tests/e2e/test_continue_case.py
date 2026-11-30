"""The five questions are never asked again (02_USER_FLOW.md S1; the portal brief, fix 2).

(a) On the web: answer Q1-Q5, reload, change language, come back later, change one answer.
(b) On WhatsApp (the webhook samples), then the status link's "continue this case here": the browser
    chat is the same user, with the same answers, papers and stage.
Plus the helper's link, which stays read only.
"""

import copy
import json
import re
from html import unescape
from pathlib import Path

import pytest
from sqlmodel import select

from app import config
from app.channels import MockChannel
from app.content import get_content
from app.db import session_scope
from app.models import Document, MessageLog, Profile, User
from app.speech import MockTTS

SAMPLES = json.loads((Path(__file__).resolve().parents[2] / "fixtures" / "webhook_samples.json").read_text(encoding="utf-8"))
JSON = {"Accept": "application/json"}
FIVE = ["q1_sector:service", "q2_purpose:term", "q2_readback:yes", "q3_amount:kishor", "q4_history:never",
        "q5_business_type:sole_prop"]


@pytest.fixture(autouse=True)
def lane_a(monkeypatch):
    monkeypatch.setenv("ENABLE_LANE_A", "true")
    config.get_settings.cache_clear()


def _title(message_id, option, lang):
    message = get_content().message(message_id, lang)
    rows = list(message.buttons) + list(message.list_menu.rows if message.list_menu else [])
    return next(row.title for row in rows if row.option == option)


def _outbound(user_id, message_id):
    with session_scope() as db:
        return db.exec(select(MessageLog).where(MessageLog.user_id == user_id, MessageLog.direction == "out",
                                                MessageLog.message_id == message_id)).all()


def _tap(client, reply):
    response = client.post("/try/send", data={"reply": reply}, headers=JSON)
    assert response.status_code == 200, response.text
    return response.json()


def _ids(payload):
    return [message["id"] for message in payload["messages"]]


def _only_user():
    with session_scope() as db:
        user = db.exec(select(User)).one()
        return user.id, user.status_token


def test_web_answers_are_never_asked_again(client):
    client.post("/try/language", data={"lang": "hi"})
    _tap(client, "consent_ask:start")
    assert _ids(_tap(client, "mode_ask:normal")) == ["q1_sector"]
    for reply in FIVE[:-1]:
        assert "summary" not in _tap(client, reply)
    last = _tap(client, FIVE[-1])
    assert _ids(last)[-1] == "plan_start_ask"
    # The answers card: each answer's option title, in his language, with its change tap.
    card = last["summary"]
    assert [row["value"] for row in card["rows"]] == [
        _title("q1_sector", "service", "hi"), _title("q2_purpose", "term", "hi"), _title("q3_amount", "kishor", "hi"),
        _title("q4_history", "never", "hi"), _title("q5_business_type", "sole_prop", "hi")]
    assert [row["reply"] for row in card["rows"]][2] == "badlo_field_ask:q3_amount"
    assert card["heading"] == get_content().text("try_answers_heading", "hi")
    user_id, _token = _only_user()

    # Reload: the card is in the thread where the plan begins; Q1's options are no longer live.
    page = unescape(client.get("/try?chosen=1").text)
    assert 'class="answers in-thread"' in page
    assert page.index('class="answers in-thread"') < page.index(get_content().text("plan_start_ask", "hi"))
    assert 'value="q1_sector:service" disabled' in page

    # Change language: the waiting question comes back in English, not Q1.
    client.post("/try/language", data={"lang": "en", "next": "/try"})
    with session_scope() as db:
        last_two = db.exec(select(MessageLog).where(MessageLog.user_id == user_id, MessageLog.direction == "out")
                           .order_by(MessageLog.id.desc()).limit(1)).all()
    assert last_two[0].message_id == "plan_start_ask"
    assert last_two[0].language == "en"
    english = unescape(client.get("/try?chosen=1").text)
    assert _title("plan_start_ask", "start_itr", "en") in english
    assert _title("q3_amount", "kishor", "en") in english  # the card follows his language

    # Come back later (the same cookies): still where he was.
    assert _ids(_tap(client, "plan_start_ask:start_itr"))[-1] == "d1_ask"

    # Change one answer from the card: only that question, then back to the paper he was on.
    assert _ids(_tap(client, "badlo_field_ask:q3_amount")) == ["q3_amount"]
    changed = _tap(client, "q3_amount:tarun")
    assert _ids(changed)[-1] == "d1_ask"
    assert changed["summary"]["rows"][2]["value"] == _title("q3_amount", "tarun", "en")
    with session_scope() as db:
        assert db.get(Profile, user_id).category == "tarun"
        assert db.get(User, user_id).stage == "S3"
    assert len(_outbound(user_id, "q1_sector")) == 1  # Q1 was asked once, ever


def test_changing_an_answer_at_the_plan_tells_the_plan_again(client):
    client.post("/try/language", data={"lang": "en"})
    for reply in ["consent_ask:start", "mode_ask:normal", *FIVE]:
        _tap(client, reply)
    assert _ids(_tap(client, "badlo_field_ask:q4_history")) == ["q4_history"]
    replies = _tap(client, "q4_history:repaid")
    assert _ids(replies)[-1] == "plan_start_ask"  # the plan again, now with D12
    assert "q5_business_type" not in _ids(replies)
    user_id, _ = _only_user()
    assert len(_outbound(user_id, "q1_sector")) == 1


def _webhook(kind, value, number):
    payload = copy.deepcopy(SAMPLES["text" if kind == "text" else "button_reply"])
    message = payload["entry"][0]["changes"][0]["value"]["messages"][0]
    message["id"] = f"wamid.CONTINUE_{number}"
    if kind == "text":
        message["text"]["body"] = value
    else:
        message["interactive"]["button_reply"] = {"id": value, "title": value}
    return payload


def _whatsapp(steps):
    tts = MockTTS()
    for number, (kind, value) in enumerate(steps, start=1):
        MockChannel().handle_webhook(_webhook(kind, value, number), tts=tts)


def test_whatsapp_case_continues_in_the_browser(client):
    _whatsapp([("text", "namaste"), ("tap", "language_ask:hi"), ("tap", "consent_ask:start"),
               ("tap", "mode_ask:normal"), *[("tap", reply) for reply in FIVE], ("tap", "plan_start_ask:start_itr")])
    with session_scope() as db:
        whatsapp = db.exec(select(User)).one()
        user_id, token, wa_id = whatsapp.id, whatsapp.status_token, whatsapp.wa_id
        whatsapp_window = whatsapp.last_inbound_at
        db.add(Document(user_id=user_id, code="D1", status="received"))
        logs = len(db.exec(select(MessageLog)).all())
    assert whatsapp.channel == "meta" and whatsapp.stage == "S3"

    # His status link: same case, no name, and the offer to continue it here. GET writes nothing.
    status = client.get(f"/s/{token}")
    assert status.status_code == 200
    body = unescape(status.text)
    assert "Dada" not in body
    assert get_content().text("try_case_continue", "hi") in body
    assert _title("q5_business_type", "sole_prop", "hi") in body  # his WhatsApp answers
    assert get_content().text("progress_status_done", "hi") in body  # his WhatsApp paper
    assert 'name="reply" value="badlo_field_ask' not in body  # not his browser yet: no change taps
    with session_scope() as db:
        assert len(db.exec(select(MessageLog)).all()) == logs
        assert db.get(User, user_id).web_session is None

    # Continue needs the page's own token.
    assert client.post(f"/s/{token}/continue", data={"csrf": "forged-token"}).status_code == 403
    csrf = re.search(r'name="csrf" value="([^"]+)"', status.text).group(1)
    moved = client.post(f"/s/{token}/continue", data={"csrf": csrf}, follow_redirects=False)
    assert moved.status_code == 303 and moved.headers["location"] == "/try?chosen=1"
    with session_scope() as db:
        linked = db.get(User, user_id)
        assert linked.web_session == client.cookies.get("uv_session")
        assert (linked.channel, linked.wa_id) == ("meta", wa_id)  # the same user, not a copy
        assert len(db.exec(select(User)).all()) == 1

    # The browser chat continues the WhatsApp case: its thread, its answers, its next step.
    chat = unescape(client.get("/try?chosen=1").text)
    assert get_content().text("d1_ask", "hi").split("\n")[0][:20] in chat
    assert 'class="answers in-thread"' in chat
    assert _ids(_tap(client, "d1_ask:dont_have"))[-1] != "q1_sector"
    assert len(_outbound(user_id, "q1_sector")) == 1
    with session_scope() as db:  # a browser turn does not reopen WhatsApp's 24-hour window
        assert db.get(User, user_id).last_inbound_at == whatsapp_window

    # My progress shows the same case, now with his first name and the change taps.
    progress = unescape(client.get("/dashboard").text)
    assert get_content().text("progress_hello", "hi", name="Dada") in progress
    assert 'value="badlo_field_ask:q1_sector"' in progress
    assert _title("q1_sector", "service", "hi") in progress
    assert get_content().text("progress_stage_S3", "hi") in progress


def test_helper_link_is_read_only(client):
    _whatsapp([("text", "namaste"), ("tap", "language_ask:en"), ("tap", "consent_ask:start"),
               ("tap", "mode_ask:normal"), *[("tap", reply) for reply in FIVE]])
    user_id, token = _only_user()
    owner = client.get(f"/s/{token}").text
    helper = re.search(r'data-copy="(/h/[^"]+)"', owner).group(1)
    page = client.get(helper)
    assert page.status_code == 200
    body = unescape(page.text)
    assert get_content().text("progress_papers_heading", "en") in body
    assert "/continue" not in body
    assert 'name="csrf"' not in body
    assert get_content().text("try_answers_heading", "en") not in body  # answers stay private
    assert "Dada" not in body
    assert token not in body  # the owner's link cannot be read off the helper's page
    assert client.get(helper[:-2] + "xx").status_code == 404
    assert client.post(helper + "/continue").status_code in (404, 405)
    with session_scope() as db:
        assert db.get(User, user_id).web_session is None
