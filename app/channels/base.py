"""The channel interface. Every channel turns what he sends into an InboundMessage and sends back
the engine's replies, which are messages from data/messages.json rendered in his language.

A WhatsApp-style adapter (meta, sandbox or the mock) implements Channel. Each reply goes out as a
voice note first, then the same words as text with buttons or a list (04, "Outgoing WhatsApp
messages"): see deliver().
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from app.content import Message
from app.speech import MockTTS, TextToSpeech, get_tts


@dataclass
class InboundMessage:
    """One message from him, the same for every channel."""

    channel: str  # meta, sandbox or web
    user_key: str  # his wa_id, or the web session id
    type: str  # text, audio, interactive, document or image (other WhatsApp types keep their name)
    message_id: str | None = None  # the channel's id for this message
    text: str | None = None  # what he typed
    reply_id: str | None = None  # the button or list row he tapped: "<step>:<option>"
    reply_title: str | None = None
    media_id: str | None = None  # the WhatsApp media id, before download
    media: bytes | None = None  # the voice note, document or photo, once downloaded
    mime_type: str | None = None
    filename: str | None = None
    caption: str | None = None
    voice: bool = False  # a recorded voice note
    profile_name: str | None = None  # his WhatsApp profile name
    wa_id: str | None = None  # his phone-number id on WhatsApp (absent for some username users)
    bsuid: str | None = None  # his business-scoped user id (webhook "user_id"), stored next to wa_id
    timestamp: int | None = None  # when he sent it, Unix seconds, as WhatsApp reports it
    media_sha256: str | None = None  # SHA-256 of the downloaded media, for exact-duplicate checks


class Channel(ABC):
    """A WhatsApp-style channel adapter."""

    name: str = "meta"
    skip_mock_voice: bool = False  # a live channel sets this: the mock TTS's silent clip is not sent

    @abstractmethod
    def parse(self, payload: Mapping[str, Any]) -> list[InboundMessage]:
        """The messages in a webhook body. Statuses and unknown parts are skipped."""

    @abstractmethod
    def download_media(self, media_id: str) -> bytes:
        """The bytes of a voice note, document or photo he sent."""

    @abstractmethod
    def send_voice(self, to: str, audio: bytes) -> str:
        """Send a voice note made from WAV bytes; returns the channel's message id."""

    @abstractmethod
    def send_message(self, to: str, message: Message) -> str:
        """Send the text with its buttons or list; returns the channel's message id."""

    def handle_webhook(self, payload: Mapping[str, Any], *, tts: TextToSpeech | None = None) -> list[Message]:
        """Run the engine for each message in a webhook body, send the replies and return them."""
        from app import engine  # imported here because the engine imports this module

        tts = tts or get_tts()
        replies: list[Message] = []
        for inbound in self.parse(payload):
            if inbound.media_id and inbound.media is None:
                inbound.media = self.download_media(inbound.media_id)
            answer = engine.handle(inbound)
            deliver(self, inbound.user_key, answer, tts)
            replies.extend(answer)
        return replies


def deliver(
    channel: Channel,
    to: str,
    messages: Iterable[Message],
    tts: TextToSpeech | None = None,
    rate: float = 1.0,
) -> None:
    """Send each message as a voice note in his language, then as text with buttons or a list."""
    tts = tts or get_tts()
    speak = not (channel.skip_mock_voice and isinstance(tts, MockTTS))
    for message in messages:
        if speak:
            channel.send_voice(to, tts.speak(message.text, message.lang, rate))
        channel.send_message(to, message)
