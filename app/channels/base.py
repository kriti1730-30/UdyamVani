"""The channel interface. Every channel turns what he sends into an InboundMessage and sends back
the engine's replies, which are messages from data/messages.json rendered in his language.

A WhatsApp-style adapter (meta, sandbox or the mock) implements Channel. Each reply goes out as a
voice note first, then the same words as text with buttons or a list (04, "Outgoing WhatsApp
messages"): see deliver().
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from app.content import Message
from app.speech import TextToSpeech, get_tts
from app.speech.audio import wav_to_ogg

log = logging.getLogger("app.channels")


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


class Channel(ABC):
    """A WhatsApp-style channel adapter."""

    name: str = "meta"

    @abstractmethod
    def parse(self, payload: Mapping[str, Any]) -> list[InboundMessage]:
        """The messages in a webhook body. Statuses and unknown parts are skipped."""

    @abstractmethod
    def download_media(self, media_id: str) -> bytes:
        """The bytes of a voice note, document or photo he sent."""

    @abstractmethod
    def send_voice(self, to: str, audio: bytes) -> str:
        """Send an Ogg/Opus voice note (audio/ogg). Returns the channel's message id."""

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
    """Send each message as an Ogg/Opus voice note, then as text with buttons or a list.

    The note is the text-to-speech WAV converted with ffmpeg (mono, 48 kHz, Opus, 24 kbit/s).
    If ffmpeg is missing or the conversion fails, the text reply is still sent.
    """
    tts = tts or get_tts()
    for message in messages:
        try:
            channel.send_voice(to, wav_to_ogg(tts.speak(message.text, message.lang, rate)))
        except Exception as error:
            log.warning("voice note skipped (%s)", type(error).__name__)
        channel.send_message(to, message)
