"""The speech interfaces from "Speech and understanding" in 04_WHATSAPP_VOICE_TECH.md.

    stt.transcribe(wav, lang_hint) -> Transcript
    tts.speak(text, lang, rate) -> WAV bytes
    translate.build(messages, lang) -> the content of data/messages_<lang>.json (build time only)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class Transcript:
    text: str
    language: str | None  # the language heard, when the provider can tell
    confidence: float  # 0 to 1


class SpeechToText(Protocol):
    def transcribe(self, wav: bytes, lang_hint: str | None = None) -> Transcript:
        """What he said, in any of the six languages, including mixed speech."""
        ...


class TextToSpeech(Protocol):
    def speak(self, text: str, lang: str, rate: float = 1.0) -> bytes:
        """The text spoken in `lang`, as WAV bytes."""
        ...


class Translator(Protocol):
    def build(self, messages: dict[str, Any], lang: str) -> dict[str, Any]:
        """Build time only: data/messages.json translated into `lang`, in the shape that
        app/content reads (every message, button and row id and every placeholder kept).
        Never called at run time."""
        ...
