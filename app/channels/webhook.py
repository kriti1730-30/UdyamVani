"""The live WhatsApp webhook (04, "WhatsApp Cloud API setup"). Mounted when ENABLE_LANE_0=true.

    GET  /webhook   Meta's verification: answers hub.challenge when hub.verify_token matches
                    WHATSAPP_VERIFY_TOKEN.
    POST /webhook   Checks X-Hub-Signature-256 (HMAC-SHA256 of the raw body with
                    WHATSAPP_APP_SECRET), logs delivery statuses, claims each message once by its
                    id (Meta retries webhooks), answers 200 at once, then in the background:
                    downloads the media straight away (Meta's media URLs expire), runs the engine
                    and queues the replies on his send queue.

Messages in one webhook body are handled in WhatsApp's timestamp order, and one user's messages
are handled one at a time.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import threading
from collections import defaultdict

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from app.channels import store
from app.channels.base import Channel, InboundMessage, deliver
from app.channels.cloud_api import parse_statuses
from app.config import get_settings

log = logging.getLogger("app.channels.webhook")

router = APIRouter()

_user_locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)


def meta_channel() -> Channel:
    """The channel replies go out on. Tests replace this."""
    from app.channels import get_channel

    return get_channel("meta")


@router.get("/webhook", response_class=PlainTextResponse)
def verify(
    mode: str = Query("", alias="hub.mode"),
    token: str = Query("", alias="hub.verify_token"),
    challenge: str = Query("", alias="hub.challenge"),
) -> str:
    expected = get_settings().whatsapp_verify_token
    if mode == "subscribe" and expected and hmac.compare_digest(token, expected):
        log.info("webhook verified by Meta")
        return challenge
    log.warning("webhook verification refused (mode %r, token %s)", mode, "missing" if not token else "wrong")
    raise HTTPException(status_code=403, detail="verification failed")


def signature_ok(body: bytes, header: str | None, secret: str) -> bool:
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header.removeprefix("sha256="), expected)


@router.post("/webhook")
async def receive(request: Request, background: BackgroundTasks) -> dict[str, str]:
    body = await request.body()
    if not signature_ok(body, request.headers.get("x-hub-signature-256"), get_settings().whatsapp_app_secret):
        log.warning("webhook refused: X-Hub-Signature-256 missing or not made with WHATSAPP_APP_SECRET")
        raise HTTPException(status_code=403, detail="bad signature")
    try:
        payload = json.loads(body)
    except ValueError:
        raise HTTPException(status_code=400, detail="not JSON") from None
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="not a JSON object")

    for status in parse_statuses(payload):
        log.info("status %s for %s%s", status.status, status.message_id,
                 f" errors {list(status.error_codes)}" if status.error_codes else "")
        store.record_status(status)

    channel = meta_channel()
    fresh = []
    for inbound in sorted(channel.parse(payload), key=lambda m: m.timestamp or 0):
        if store.claim(inbound):
            log.info("received %s %s", inbound.type, inbound.message_id)
            fresh.append(inbound)
        else:
            log.info("duplicate webhook for %s ignored", inbound.message_id)
    if fresh:
        background.add_task(process, channel, fresh)
    return {"status": "ok"}


def process(channel: Channel, messages: list[InboundMessage]) -> None:
    for inbound in messages:
        with _user_locks[inbound.user_key]:
            process_one(channel, inbound)


def process_one(channel: Channel, inbound: InboundMessage) -> None:
    from app import engine

    try:
        if inbound.media_id and inbound.media is None:
            inbound.media = channel.download_media(inbound.media_id)
            store.save_media(inbound)
            log.info("downloaded %s media for %s (%d bytes)", inbound.type, inbound.message_id, len(inbound.media))
        mark_read = getattr(channel, "mark_read", None)
        if mark_read and inbound.message_id:
            mark_read(inbound.message_id)
        replies = engine.handle(inbound)
        log.info("replying to %s with %s", inbound.message_id, [reply.id for reply in replies])
        deliver(channel, inbound.user_key, replies)
        store.update(inbound.message_id, status="processed")
    except Exception as exc:  # noqa: BLE001 - log the class or Meta code only, never content
        code = getattr(exc, "code", None)
        log.error("message %s failed: %s", inbound.message_id, code or type(exc).__name__)
        log.debug("traceback", exc_info=True)
        store.update(inbound.message_id, status="failed", error=str(code or type(exc).__name__))
