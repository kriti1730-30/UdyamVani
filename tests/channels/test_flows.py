"""Lane 0: the encrypted WhatsApp Flow endpoint for bank PDF passwords."""

import base64
import json
import logging
import os

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.channels import flows
from app.channels.settings import get_lane_settings
from tests.channels.conftest import signed

PASSPHRASE = "tests-only-passphrase"
FAKE_TEXT = {field: f"<{key}>" for field, key in flows.FLOW_TEXT_KEYS.items()}


@pytest.fixture
def flow_key(tmp_path, monkeypatch, lane0_env):
    private_pem, public_pem = flows.generate_key_pair(PASSPHRASE)
    path = tmp_path / "flow_private.pem"
    path.write_bytes(private_pem)
    monkeypatch.setenv("FLOW_PRIVATE_KEY", str(path))
    monkeypatch.setenv("FLOW_PRIVATE_KEY_PASSPHRASE", PASSPHRASE)
    get_lane_settings.cache_clear()
    # The Flow's words are not in data/messages.json yet; tests stand in for them.
    monkeypatch.setattr(flows, "flow_text", lambda lang: dict(FAKE_TEXT))
    return serialization.load_pem_public_key(public_pem)


def encrypt_like_whatsapp(public_key, payload: dict) -> tuple[dict, bytes, bytes]:
    aes_key, iv = os.urandom(16), os.urandom(16)
    encrypted_key = public_key.encrypt(
        aes_key, padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
    )
    body = {
        "encrypted_flow_data": base64.b64encode(AESGCM(aes_key).encrypt(iv, json.dumps(payload).encode(), None)).decode(),
        "encrypted_aes_key": base64.b64encode(encrypted_key).decode(),
        "initial_vector": base64.b64encode(iv).decode(),
    }
    return body, aes_key, iv


def exchange(client, public_key, payload: dict):
    body, aes_key, iv = encrypt_like_whatsapp(public_key, payload)
    raw = json.dumps(body).encode()
    response = client.post("/flows/endpoint", content=raw, headers=signed(raw))
    if response.status_code != 200:
        return response, None
    flipped = bytes(b ^ 0xFF for b in iv)
    reply = AESGCM(aes_key).decrypt(flipped, base64.b64decode(response.text), None)
    return response, json.loads(reply)


def test_ping_answers_active(live_client, flow_key):
    _, reply = exchange(live_client, flow_key, {"version": "3.0", "action": "ping"})
    assert reply == {"data": {"status": "active"}}


def test_init_shows_the_password_screen_in_his_language(live_client, flow_key):
    token = flows.issue_flow_token("919800000001", "D4", "hi")
    _, reply = exchange(live_client, flow_key, {"version": "3.0", "action": "INIT", "flow_token": token})
    assert reply["screen"] == flows.PASSWORD_SCREEN
    assert reply["data"] == {**FAKE_TEXT, "error_message_visible": False}


def test_a_submitted_password_is_kept_once_for_the_right_user_only(live_client, flow_key, caplog):
    caplog.set_level(logging.DEBUG)
    token = flows.issue_flow_token("919800000001", "D4", "hi")
    secret = "SBI-unlock-1234"
    _, reply = exchange(
        live_client,
        flow_key,
        {"version": "3.0", "action": "data_exchange", "screen": "PASSWORD", "flow_token": token,
         "data": {"password": secret}},
    )
    assert reply == {
        "screen": "SUCCESS",
        "data": {"extension_message_response": {"params": {"flow_token": token}}},
    }
    assert secret not in json.dumps(reply)
    assert secret not in caplog.text
    assert flows.take_password(token, "919800000002") is None
    assert flows.take_password(token, "919800000001") == secret
    assert flows.take_password(token, "919800000001") is None


def test_an_unknown_flow_token_gets_the_error_shown(live_client, flow_key):
    _, reply = exchange(
        live_client,
        flow_key,
        {"version": "3.0", "action": "data_exchange", "flow_token": "made-up", "data": {"password": "x"}},
    )
    assert reply["screen"] == flows.PASSWORD_SCREEN and reply["data"]["error_message_visible"] is True


def test_client_error_notifications_are_acknowledged(live_client, flow_key):
    _, reply = exchange(
        live_client,
        flow_key,
        {"version": "3.0", "action": "data_exchange", "flow_token": "t", "data": {"error": "x", "error_message": "y"}},
    )
    assert reply == {"data": {"acknowledged": True}}


def test_a_request_that_cannot_be_decrypted_gets_421(live_client, flow_key):
    body, _, _ = encrypt_like_whatsapp(flow_key, {"action": "ping"})
    body["encrypted_flow_data"] = base64.b64encode(b"tampered" * 4).decode()
    raw = json.dumps(body).encode()
    assert live_client.post("/flows/endpoint", content=raw, headers=signed(raw)).status_code == 421


def test_an_unsigned_flow_request_is_refused(live_client, flow_key):
    body, _, _ = encrypt_like_whatsapp(flow_key, {"action": "ping"})
    assert live_client.post("/flows/endpoint", json=body).status_code == 403


def test_the_flow_json_holds_no_user_facing_words():
    flow = flows.flow_json()
    assert flow["version"] == flows.FLOW_JSON_VERSION and flow["data_api_version"] == flows.DATA_API_VERSION
    screen = flow["screens"][0]
    assert screen["title"].startswith("${data.")
    for child in screen["layout"]["children"]:
        for key in ("text", "label"):
            if key in child:
                assert child[key].startswith("${data."), child


def test_the_password_flow_message_opens_in_draft_mode(meta, graph, monkeypatch):
    from app.content import get_content

    content = get_content()
    monkeypatch.setattr(content, "text", lambda key, lang, **_: f"<{key}>")
    token = meta.send_password_flow("919800000001", "hi", "D4", flow_id="999", draft=True)
    action = graph.sends()[-1]["interactive"]["action"]
    assert action["name"] == "flow"
    assert action["parameters"]["mode"] == "draft" and action["parameters"]["flow_id"] == "999"
    assert action["parameters"]["flow_token"] == token
