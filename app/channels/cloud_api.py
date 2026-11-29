"""Reading webhook bodies in the WhatsApp Cloud API shape (04, "Incoming WhatsApp messages").

Real payloads may carry extra fields, so everything is read defensively.

Identity: WhatsApp sends his phone-number id as `wa_id` (contacts) and `from` (messages), and his
business-scoped user id (BSUID) as `user_id` (contacts) or `from_user_id` (messages). A user with
a WhatsApp username may arrive with a BSUID and no phone number, so either may be missing. Both
are kept; user_key is the wa_id when there is one, else the BSUID.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.channels.base import InboundMessage

MEDIA_TYPES = ("audio", "document", "image", "video", "sticker")


@dataclass(frozen=True)
class StatusUpdate:
    """A delivery status for a message we sent (sent, delivered, read or failed). Log only."""

    message_id: str | None
    status: str
    recipient: str | None
    timestamp: int | None
    error_codes: tuple[int, ...] = ()


def parse_webhook(payload: Mapping[str, Any], channel: str = "meta") -> list[InboundMessage]:
    """The messages in a webhook body. Statuses are skipped (see parse_statuses)."""
    found = []
    for value in _values(payload):
        contacts = _items(value.get("contacts"))
        for message in _items(value.get("messages")):
            found.append(_read_message(message, contacts, channel))
    return found


def parse_statuses(payload: Mapping[str, Any]) -> list[StatusUpdate]:
    """The delivery statuses in a webhook body."""
    found = []
    for value in _values(payload):
        for status in _items(value.get("statuses")):
            codes = tuple(
                int(error["code"]) for error in _items(status.get("errors")) if str(error.get("code", "")).isdigit()
            )
            found.append(
                StatusUpdate(
                    message_id=status.get("id"),
                    status=str(status.get("status") or "unknown"),
                    recipient=status.get("recipient_id") or status.get("recipient_user_id"),
                    timestamp=_int(status.get("timestamp")),
                    error_codes=codes,
                )
            )
    return found


def _values(payload: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    values = []
    for entry in _items(payload.get("entry")):
        for change in _items(entry.get("changes")):
            value = change.get("value")
            if isinstance(value, Mapping):
                values.append(value)
    return values


def _contact_for(message: Mapping[str, Any], contacts: list[Mapping[str, Any]]) -> Mapping[str, Any]:
    sender = message.get("from")
    sender_bsuid = message.get("from_user_id")
    for contact in contacts:
        if sender and str(contact.get("wa_id")) == str(sender):
            return contact
        if sender_bsuid and contact.get("user_id") == sender_bsuid:
            return contact
    return contacts[0] if len(contacts) == 1 else {}


def _read_message(message: Mapping[str, Any], contacts: list[Mapping[str, Any]], channel: str) -> InboundMessage:
    kind = str(message.get("type") or "unknown")
    contact = _contact_for(message, contacts)
    wa_id = _str(message.get("from")) or _str(contact.get("wa_id"))
    bsuid = _str(message.get("from_user_id")) or _str(contact.get("user_id"))
    inbound = InboundMessage(
        channel=channel,
        user_key=wa_id or bsuid or "",
        type=kind,
        message_id=message.get("id"),
        profile_name=(contact.get("profile") or {}).get("name"),
        wa_id=wa_id,
        bsuid=bsuid,
        timestamp=_int(message.get("timestamp")),
    )
    if kind == "text":
        inbound.text = (message.get("text") or {}).get("body")
    elif kind == "interactive":
        interactive = message.get("interactive") or {}
        reply = interactive.get("button_reply") or interactive.get("list_reply")
        if reply:
            inbound.reply_id = reply.get("id")
            inbound.reply_title = reply.get("title")
        elif interactive.get("nfm_reply"):
            # A WhatsApp Flow was completed. Its response_json holds only what our Flow endpoint
            # returned (the flow token), never what he typed into the Flow.
            response = _json(interactive["nfm_reply"].get("response_json"))
            inbound.reply_id = f"flow:{response.get('flow_token', '')}"
    elif kind == "button":
        # A quick-reply button on a template message.
        button = message.get("button") or {}
        inbound.type = "interactive"
        inbound.reply_id = button.get("payload")
        inbound.reply_title = button.get("text")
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


def _str(value: Any) -> str | None:
    return str(value) if value not in (None, "") else None


def _int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _json(value: Any) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    try:
        parsed = json.loads(value or "{}")
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, Mapping) else {}
