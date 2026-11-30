"""MOCK speech providers: simulations for tests and for running without keys.

- MockSTT hears nothing. Test audio is UTF-8 text, and that text is the transcript; real audio
  gives an empty transcript.
- MockTTS says nothing. It returns a short silent WAV and records what it was asked to say.
- MockTranslator translates nothing. It marks the Hindi text with the language, for example
  "[gu] नमस्ते". Never ship its output as a real message file.
"""

from __future__ import annotations

import io
import wave
from typing import Any

from app.speech.base import Transcript


class MockSTT:
    name = "mock"
    badge = "Spec-mock"

    def transcribe(self, wav: bytes, lang_hint: str | None = None) -> Transcript:
        try:
            text = wav.decode("utf-8").strip()
        except UnicodeDecodeError:
            text = ""
        if any(ch < " " and ch not in "\t\n\r" for ch in text):
            text = ""  # real audio, which the mock cannot hear
        return Transcript(text=text, language=lang_hint, confidence=1.0 if text else 0.0)


class MockTTS:
    name = "mock"
    badge = "Spec-mock"

    def __init__(self) -> None:
        self.spoken: list[tuple[str, str, float]] = []

    def speak(self, text: str, lang: str, rate: float = 1.0) -> bytes:
        self.spoken.append((text, lang, rate))
        return silent_wav(0.2)


class MockTranslator:
    def build(self, messages: dict[str, Any], lang: str) -> dict[str, Any]:
        built: dict[str, Any] = {"_about": f"MOCK translation into {lang!r} for tests. Not a real translation."}
        for message_id, entry in messages.items():
            if message_id.startswith("_"):
                continue
            item: dict[str, Any] = {lang: _mark(entry.get("hi", ""), lang)}
            if "buttons" in entry:
                item["buttons"] = [{"id": b["id"], lang: _mark(b.get("hi", ""), lang)} for b in entry["buttons"]]
            if "list" in entry:
                menu = entry["list"]
                rows = []
                for row in menu.get("rows", []):
                    translated = {"id": row["id"], lang: _mark(row.get("hi", ""), lang)}
                    if "hi_desc" in row:
                        translated[f"{lang}_desc"] = _mark(row["hi_desc"], lang)
                    rows.append(translated)
                item["list"] = {"button": {lang: _mark(menu.get("button", {}).get("hi", ""), lang)}, "rows": rows}
            built[message_id] = item
        return built


def _mark(text: str, lang: str) -> str:
    return f"[{lang}] {text}"


def silent_wav(seconds: float, rate: int = 16000) -> bytes:
    """A mono 16-bit WAV of silence."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(b"\x00\x00" * int(seconds * rate))
    return buffer.getvalue()
