"""MOCK WhatsApp channel, a simulation for tests and for running without keys.

It reads webhook bodies in the Cloud API shape (fixtures/webhook_samples.json), sends nothing,
and records what it would send. It stands in for the meta adapter; MockChannel(name="sandbox")
stands in for the sandbox.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.channels.base import Channel, InboundMessage
from app.channels.cloud_api import parse_webhook
from app.content import Message


@dataclass
class Sent:
    kind: str  # voice or message
    to: str
    id: str
    audio: bytes | None = None
    message: Message | None = None


class MockChannel(Channel):
    def __init__(self, media: Mapping[str, bytes] | None = None, name: str = "meta") -> None:
        self.name = name
        self.media = dict(media or {})  # media id -> the bytes download_media() returns
        self.sent: list[Sent] = []

    def parse(self, payload: Mapping[str, Any]) -> list[InboundMessage]:
        return parse_webhook(payload, self.name)

    def download_media(self, media_id: str) -> bytes:
        return self.media.get(media_id, b"")

    def send_voice(self, to: str, audio: bytes) -> str:
        return self._record(Sent(kind="voice", to=to, id="", audio=audio))

    def send_message(self, to: str, message: Message) -> str:
        return self._record(Sent(kind="message", to=to, id="", message=message))

    def _record(self, sent: Sent) -> str:
        sent.id = f"mock.{len(self.sent) + 1}"
        self.sent.append(sent)
        return sent.id
