"""Reading webhook bodies in the WhatsApp Cloud API shape (04, "Incoming WhatsApp messages").

Real payloads may carry extra fields, so everything is read defensively.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.channels.base import InboundMessage

MEDIA_TYPES = ("audio", "document", "image")


def parse_webhook(payload: Mapping[str, Any], channel: str = "meta") -> list[InboundMessage]:
    """The messages in a webhook body. Statuses are skipped (log only)."""
    found = []
    for entry in _items(payload.get("entry")):
        for change in _items(entry.get("changes")):
            value = change.get("value") or {}
            names = {
                str(contact.get("wa_id")): (contact.get("profile") or {}).get("name")
                for contact in _items(value.get("contacts"))
            }
            for message in _items(value.get("messages")):
                found.append(_read_message(message, names, channel))
    return found


def _read_message(message: Mapping[str, Any], names: Mapping[str, Any], channel: str) -> InboundMessage:
    kind = str(message.get("type") or "unknown")
    sender = str(message.get("from") or "")
    inbound = InboundMessage(
        channel=channel,
        user_key=sender,
        type=kind,
        message_id=message.get("id"),
        profile_name=names.get(sender),
    )
    if kind == "text":
        inbound.text = (message.get("text") or {}).get("body")
    elif kind == "interactive":
        interactive = message.get("interactive") or {}
        reply = interactive.get("button_reply") or interactive.get("list_reply") or {}
        inbound.reply_id = reply.get("id")
        inbound.reply_title = reply.get("title")
    elif kind in MEDIA_TYPES:
        media = message.get(kind) or {}
        inbound.media_id = media.get("id")
        inbound.mime_type = media.get("mime_type")
        inbound.filename = media.get("filename")
        inbound.caption = media.get("caption")
        inbound.voice = bool(media.get("voice"))
    return inbound


def _items(value: Any) -> list[Mapping[str, Any]]:
    return [item for item in value if isinstance(item, Mapping)] if isinstance(value, list) else []
