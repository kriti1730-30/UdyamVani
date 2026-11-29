"""WhatsApp Flow endpoint for bank PDF passwords (canonical spec 6.2; R3 Q4). Mounted with Lane 0.

    POST /flows/endpoint

WhatsApp encrypts every request to our RSA public key (Data API 3.0):
  - encrypted_aes_key: a 128-bit AES key, RSA-OAEP with SHA-256 (MGF1 SHA-256)
  - encrypted_flow_data: AES-GCM ciphertext with the 16-byte tag at the end
  - initial_vector: the IV
The reply is the JSON encrypted with the same key and the IV with every bit flipped, sent as
base64 plain text. A request we cannot decrypt gets HTTP 421, so WhatsApp re-fetches the key.

The password he types is kept only in memory, for one use, keyed by the flow token issued when
the Flow was sent (issue_flow_token / take_password). It is never logged, stored or echoed back:
the Flow's completion message only carries the flow token.
"""

from __future__ import annotations

import base64
import json
import logging
import secrets
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse

from app.channels.settings import get_lane_settings
from app.channels.webhook import signature_ok
from app.config import get_settings

log = logging.getLogger("app.channels.flows")

router = APIRouter()

PASSWORD_SCREEN = "PASSWORD"
DONE_SCREEN = "SUCCESS"
TOKEN_TTL_SECONDS = 15 * 60  # a sent Flow can be answered for 15 minutes
PASSWORD_TTL_SECONDS = 5 * 60  # an unused password is dropped from memory after 5 minutes


# The Flow's words come from data/messages.json in his language, sent as screen data at INIT,
# so one Flow serves all six languages and the Flow JSON holds no user-facing text.
FLOW_TEXT_KEYS = {
    "title": "flow_pdf_password_title",
    "intro": "flow_pdf_password_intro",
    "label": "flow_pdf_password_label",
    "error": "flow_pdf_password_error",
    "submit": "flow_pdf_password_submit",
}
# The chat message that opens the Flow: its body and its button (flow_cta).
FLOW_MESSAGE_KEYS = {"body": "flow_pdf_password_body", "cta": "flow_pdf_password_cta"}
FLOW_JSON_VERSION = "7.3"
DATA_API_VERSION = "3.0"


class FlowDecryptError(Exception):
    pass


def missing_flow_messages() -> list[str]:
    from app.content import get_content

    content = get_content()
    keys = [*FLOW_TEXT_KEYS.values(), *FLOW_MESSAGE_KEYS.values()]
    return [key for key in keys if not content.has_message(key)]


def flow_text(lang: str) -> dict[str, str]:
    from app.content import get_content

    content = get_content()
    return {field: content.text(key, lang) for field, key in FLOW_TEXT_KEYS.items()}


def flow_json() -> dict[str, Any]:
    """The password Flow's JSON, for upload to Meta. Every word is screen data."""
    text = {field: {"type": "string", "__example__": key} for field, key in FLOW_TEXT_KEYS.items()}
    return {
        "version": FLOW_JSON_VERSION,
        "data_api_version": DATA_API_VERSION,
        "routing_model": {PASSWORD_SCREEN: []},
        "screens": [
            {
                "id": PASSWORD_SCREEN,
                "title": "${data.title}",
                "terminal": True,
                "data": {**text, "error_message_visible": {"type": "boolean", "__example__": False}},
                "layout": {
                    "type": "SingleColumnLayout",
                    "children": [
                        {"type": "TextBody", "text": "${data.intro}"},
                        {
                            "type": "TextInput",
                            "name": "password",
                            "label": "${data.label}",
                            "input-type": "password",
                            "required": True,
                        },
                        {"type": "TextCaption", "text": "${data.error}", "visible": "${data.error_message_visible}"},
                        {
                            "type": "Footer",
                            "label": "${data.submit}",
                            "on-click-action": {"name": "data_exchange", "payload": {"password": "${form.password}"}},
                        },
                    ],
                },
            }
        ],
    }


# Crypto


@lru_cache
def _load_private_key(pem: bytes, passphrase: str) -> rsa.RSAPrivateKey:
    key = serialization.load_pem_private_key(pem, password=passphrase.encode() if passphrase else None)
    if not isinstance(key, rsa.RSAPrivateKey):
        raise ValueError("FLOW_PRIVATE_KEY is not an RSA key")
    return key


def private_key() -> rsa.RSAPrivateKey:
    lane = get_lane_settings()
    pem = lane.flow_private_key_pem()
    if not pem:
        raise FlowDecryptError("FLOW_PRIVATE_KEY is not set")
    return _load_private_key(pem, lane.flow_private_key_passphrase)


def decrypt_request(body: dict[str, Any], key: rsa.RSAPrivateKey) -> tuple[dict[str, Any], bytes, bytes]:
    """The request JSON, the AES key and the IV."""
    try:
        aes_key = key.decrypt(
            base64.b64decode(body["encrypted_aes_key"]),
            padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None),
        )
        iv = base64.b64decode(body["initial_vector"])
        plain = AESGCM(aes_key).decrypt(iv, base64.b64decode(body["encrypted_flow_data"]), None)
        data = json.loads(plain.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 - any failure means "cannot decrypt"
        raise FlowDecryptError(type(exc).__name__) from None
    if not isinstance(data, dict):
        raise FlowDecryptError("not a JSON object")
    return data, aes_key, iv


def encrypt_response(data: dict[str, Any], aes_key: bytes, iv: bytes) -> str:
    flipped = bytes(b ^ 0xFF for b in iv)
    sealed = AESGCM(aes_key).encrypt(flipped, json.dumps(data).encode("utf-8"), None)
    return base64.b64encode(sealed).decode("ascii")


def generate_key_pair(passphrase: str) -> tuple[bytes, bytes]:
    """A new 2048-bit RSA key pair: (private PEM encrypted with the passphrase, public PEM)."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(passphrase.encode()) if passphrase else serialization.NoEncryption(),
    )
    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return private_pem, public_pem


# Flow tokens and passwords, in memory only


@dataclass
class _Pending:
    user_key: str
    purpose: str  # for example "D4" or a document id; never the password
    lang: str
    expires: float
    password: str | None = None
    password_expires: float = 0.0


class PasswordInbox:
    def __init__(self, clock=time.monotonic) -> None:
        self._pending: dict[str, _Pending] = {}
        self._lock = threading.Lock()
        self.clock = clock

    def issue(self, user_key: str, purpose: str, lang: str) -> str:
        token = secrets.token_urlsafe(24)
        with self._lock:
            self._sweep()
            self._pending[token] = _Pending(user_key, purpose, lang, self.clock() + TOKEN_TTL_SECONDS)
        return token

    def lang(self, token: str) -> str | None:
        with self._lock:
            self._sweep()
            pending = self._pending.get(token)
            return None if pending is None else pending.lang

    def put(self, token: str, password: str) -> bool:
        with self._lock:
            self._sweep()
            pending = self._pending.get(token)
            if pending is None:
                return False
            pending.password = password
            pending.password_expires = self.clock() + PASSWORD_TTL_SECONDS
            return True

    def take(self, token: str, user_key: str) -> str | None:
        """The password for this flow token, once, and only for the user it was issued to."""
        with self._lock:
            self._sweep()
            pending = self._pending.get(token)
            if pending is None or pending.user_key != user_key or pending.password is None:
                return None
            del self._pending[token]
            return pending.password

    def _sweep(self) -> None:
        now = self.clock()
        for token, pending in list(self._pending.items()):
            if pending.expires < now and (pending.password is None or pending.password_expires < now):
                del self._pending[token]
            elif pending.password is not None and pending.password_expires < now:
                del self._pending[token]


inbox = PasswordInbox()


def issue_flow_token(user_key: str, purpose: str, lang: str) -> str:
    """A flow token to send with the password Flow to this user."""
    return inbox.issue(user_key, purpose, lang)


def take_password(flow_token: str, user_key: str) -> str | None:
    """The password he entered in the Flow, once. Use it in memory only; never store or log it."""
    return inbox.take(flow_token, user_key)


# The exchange


def handle_exchange(request: dict[str, Any]) -> dict[str, Any]:
    """The reply to one decrypted Flow request."""
    action = request.get("action")
    data = request.get("data") or {}
    token = str(request.get("flow_token") or "")
    if action == "ping":
        return {"data": {"status": "active"}}
    if isinstance(data, dict) and "error" in data:
        log.warning("flow client error %s", str(data.get("error"))[:64])
        return {"data": {"acknowledged": True}}
    lang = inbox.lang(token) or get_settings().default_language
    if action in ("INIT", "BACK"):
        return {"screen": PASSWORD_SCREEN, "data": {**flow_text(lang), "error_message_visible": False}}
    if action == "data_exchange":
        password = data.get("password") if isinstance(data, dict) else None
        if not isinstance(password, str) or not password or not inbox.put(token, password):
            return {"screen": PASSWORD_SCREEN, "data": {**flow_text(lang), "error_message_visible": True}}
        return {
            "screen": DONE_SCREEN,
            "data": {"extension_message_response": {"params": {"flow_token": token}}},
        }
    return {"screen": PASSWORD_SCREEN, "data": {**flow_text(lang), "error_message_visible": False}}


@router.post("/flows/endpoint", response_class=PlainTextResponse)
async def flow_endpoint(request: Request) -> PlainTextResponse:
    raw = await request.body()
    secret = get_settings().whatsapp_app_secret
    if not signature_ok(raw, request.headers.get("x-hub-signature-256"), secret):
        raise HTTPException(status_code=403, detail="bad signature")
    try:
        body = json.loads(raw)
        decrypted, aes_key, iv = decrypt_request(body, private_key())
    except (ValueError, KeyError, TypeError, FlowDecryptError) as exc:
        log.warning("flow request not decrypted: %s", type(exc).__name__)
        return PlainTextResponse("cannot decrypt", status_code=421)
    reply = handle_exchange(decrypted)
    log.info("flow %s -> %s", decrypted.get("action"), reply.get("screen") or "data")
    return PlainTextResponse(encrypt_response(reply, aes_key, iv))
