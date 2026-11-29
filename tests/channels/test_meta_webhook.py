"""Lane 0: the live webhook, run on fixtures/webhook_samples.json against a fake Graph API."""

import copy
import json
from pathlib import Path

from sqlmodel import select

from app.channels.cloud_api import parse_statuses, parse_webhook
from app.channels.store import WaContact, WaInbound, WaStatus
from app.content import get_content
from app.db import decrypt_bytes, session_scope
from app.models import MessageLog, User
from tests.channels.conftest import SAMPLES, VERIFY_TOKEN, post_sample, signed


def test_meta_verification_answers_the_challenge_only_with_the_right_token(live_client):
    ok = live_client.get(
        "/webhook", params={"hub.mode": "subscribe", "hub.verify_token": VERIFY_TOKEN, "hub.challenge": "12345"}
    )
    assert ok.status_code == 200 and ok.text == "12345"
    bad = live_client.get(
        "/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "12345"}
    )
    assert bad.status_code == 403


def test_the_webhook_is_not_mounted_without_the_lane_flag(client):
    assert client.get("/webhook").status_code == 404
    assert client.post("/flows/endpoint").status_code == 404


def test_an_unsigned_or_wrongly_signed_body_is_refused(live_client, graph):
    body = json.dumps(SAMPLES["text"]).encode()
    assert live_client.post("/webhook", content=body).status_code == 403
    headers = signed(body + b" ")
    assert live_client.post("/webhook", content=body, headers=headers).status_code == 403
    assert graph.sends() == []


def test_a_text_message_gets_the_engine_reply_on_whatsapp(live_client, graph):
    assert post_sample(live_client, SAMPLES["text"]).status_code == 200
    sends = graph.sends()
    expected = get_content().message("greeting", "hi")  # the S0 stub's reply on main
    assert sends and sends[-1]["to"] == "919800000001"
    assert sends[-1]["type"] == "text" and sends[-1]["text"]["body"] == expected.text
    # The mock TTS's silent clip is never sent to a real phone.
    assert not any(send["type"] == "audio" for send in sends)


def test_a_voice_note_is_downloaded_at_once_and_stored_encrypted(live_client, graph):
    post_sample(live_client, SAMPLES["voice_note"])
    downloads = [call for call in graph.calls if call[0] == "GET"]
    assert len(downloads) == 2  # the media URL, then the bytes
    with session_scope() as db:
        row = db.exec(select(WaInbound).where(WaInbound.message_id == "wamid.TEST_VOICE_1")).one()
    assert row.status == "processed" and row.type == "audio"
    assert row.media_bytes == len(graph.media) and row.media_sha256
    stored = Path(row.media_path).read_bytes()
    assert stored != graph.media and decrypt_bytes(stored) == graph.media


def test_every_sample_message_type_is_handled(live_client, graph):
    for name in ("text", "voice_note", "button_reply", "list_reply", "document_pdf", "image_bill_photo"):
        assert post_sample(live_client, SAMPLES[name]).status_code == 200
    with session_scope() as db:
        rows = db.exec(select(WaInbound).order_by(WaInbound.id)).all()
        heard = db.exec(select(MessageLog).where(MessageLog.direction == "in").order_by(MessageLog.id)).all()
    assert [r.status for r in rows] == ["processed"] * 6
    assert [(h.type, h.text) for h in heard] == [
        ("text", "do lakh chahiye silai machine ke liye"),
        ("audio", None),
        ("interactive", "q2_purpose:term"),
        ("interactive", "q5_business_type:sole_prop"),
        ("document", "AIS"),
        ("image", "Sharma ji ka bill"),
    ]


def test_a_retried_webhook_is_handled_once(live_client, graph):
    post_sample(live_client, SAMPLES["text"])
    first = len(graph.sends())
    post_sample(live_client, SAMPLES["text"])
    assert len(graph.sends()) == first
    with session_scope() as db:
        assert len(db.exec(select(MessageLog).where(MessageLog.direction == "in")).all()) == 1


def test_status_webhooks_are_logged_and_send_nothing(live_client, graph):
    assert post_sample(live_client, SAMPLES["status_update"]).status_code == 200
    with session_scope() as db:
        statuses = db.exec(select(WaStatus)).all()
    assert [(s.message_id, s.status) for s in statuses] == [("wamid.OUR_MSG", "read")]
    assert graph.sends() == []


def test_wa_id_and_bsuid_are_stored_together(live_client):
    sample = copy.deepcopy(SAMPLES["text"])
    value = sample["entry"][0]["changes"][0]["value"]
    value["contacts"][0]["user_id"] = "IN.13491208655302741918"
    value["messages"][0]["from_user_id"] = "IN.13491208655302741918"
    post_sample(live_client, sample)
    with session_scope() as db:
        contact = db.exec(select(WaContact)).one()
        inbound = db.exec(select(WaInbound)).one()
    assert (contact.wa_id, contact.bsuid) == ("919800000001", "IN.13491208655302741918")
    assert (inbound.wa_id, inbound.bsuid) == ("919800000001", "IN.13491208655302741918")


def test_a_username_user_without_a_phone_number_is_keyed_by_bsuid(live_client, graph):
    sample = copy.deepcopy(SAMPLES["text"])
    value = sample["entry"][0]["changes"][0]["value"]
    value["contacts"] = [{"profile": {"name": "Dada ji"}, "user_id": "IN.777"}]
    message = value["messages"][0]
    del message["from"]
    message["from_user_id"] = "IN.777"
    message["id"] = "wamid.BSUID_ONLY"
    post_sample(live_client, sample)
    with session_scope() as db:
        assert db.exec(select(User)).one().wa_id == "IN.777"
    assert graph.sends()[-1]["recipient"] == "IN.777"


def test_parsing_reads_statuses_errors_and_flow_completions():
    status = copy.deepcopy(SAMPLES["status_update"])
    status["entry"][0]["changes"][0]["value"]["statuses"][0].update(
        {"status": "failed", "errors": [{"code": 131056, "title": "pair rate limit"}]}
    )
    [update] = parse_statuses(status)
    assert (update.status, update.error_codes) == ("failed", (131056,))

    flow = copy.deepcopy(SAMPLES["button_reply"])
    message = flow["entry"][0]["changes"][0]["value"]["messages"][0]
    message["interactive"] = {"type": "nfm_reply", "nfm_reply": {"response_json": '{"flow_token": "tok123"}'}}
    [inbound] = parse_webhook(flow)
    assert inbound.type == "interactive" and inbound.reply_id == "flow:tok123"
