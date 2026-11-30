"""One real call to each Sarvam service. The key is read from the environment, never printed.

    py -3 scripts/sarvam_smoke.py
"""

from __future__ import annotations

import base64
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402

WELCOME = "नमस्ते, उद्यमवाणी में आपका स्वागत है"
OUT = ROOT / "files" / "sarvam_smoke.wav"


def _mask(text: str, key: str) -> str:
    if key:
        text = text.replace(key, "***")
    return text


def _call(name: str, key: str, fn):
    started = time.perf_counter()
    try:
        result = fn()
    except Exception as error:
        elapsed = time.perf_counter() - started
        detail = _mask("".join(traceback.format_exception_only(type(error), error)).strip(), key)
        print(f"{name}: FAIL {elapsed:.2f}s {detail}")
        return None
    elapsed = time.perf_counter() - started
    print(f"{name}: ok {elapsed:.2f}s {result}")
    return result


def main() -> int:
    settings = get_settings()
    key = settings.sarvam_api_key
    if not key:
        print("SARVAM_API_KEY is not set")
        return 1

    from sarvamai import SarvamAI

    client = SarvamAI(api_subscription_key=key, timeout=60)
    options = {"timeout_in_seconds": 60, "max_retries": 1}
    OUT.parent.mkdir(parents=True, exist_ok=True)

    def speak():
        response = client.text_to_speech.convert(
            text=WELCOME,
            language_code="hi-IN",
            model="bulbul:v4-flash",
            speaker="ritu_hi_customer",
            output_audio_codec="wav",
            speech_sample_rate=22050,
            enable_preprocessing=True,
            request_options=options,
        )
        audio = b"".join(base64.b64decode(part) for part in response.audios)
        # A short line is one WAV. Several parts are separate WAVs; keep the first header.
        if len(response.audios) > 1:
            audio = _join_wavs([base64.b64decode(part) for part in response.audios])
        OUT.write_bytes(audio)
        return f"wav {OUT.relative_to(ROOT).as_posix()} {len(audio)} bytes"

    if _call("tts", key, speak) is None:
        return 1
    wav = OUT.read_bytes()

    def hear():
        response = client.speech_to_text.transcribe(
            file=("sarvam_smoke.wav", wav, "audio/wav"),
            model="saaras:v4",
            mode="transcribe",
            language_code="hi-IN",
            request_options=options,
        )
        return f"lang={response.language_code} {response.transcript!r}"

    if _call("stt", key, hear) is None:
        return 1

    def translate():
        response = client.text.translate(
            input=WELCOME,
            source_language_code="hi-IN",
            target_language_code="ta-IN",
            model="sarvam-translate:v1",
            mode="formal",
            numerals_format="international",
            request_options=options,
        )
        # mayura:v1 modern-colloquial returned English for this line. sarvam-translate:v1
        # returns Tamil. Fail closed if the script ever regresses to Latin-only text.
        if not any("\u0b80" <= char <= "\u0bff" for char in response.translated_text):
            raise RuntimeError("translation was not Tamil")
        return response.translated_text

    if _call("translate", key, translate) is None:
        return 1

    def chat():
        response = client.chat.completions(
            model="sarvam-105b",
            temperature=0,
            max_tokens=256,
            reasoning_effort=None,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": "Reply with JSON only."},
                {"role": "user", "content": 'Return {"ok": true, "service": "chat"}'},
            ],
            request_options=options,
        )
        content = response.choices[0].message.content or ""
        return content.strip().replace("\n", " ")[:240]

    if _call("chat", key, chat) is None:
        return 1
    return 0


def _join_wavs(parts: list[bytes]) -> bytes:
    import io
    import wave

    frames = []
    params = None
    for part in parts:
        with wave.open(io.BytesIO(part), "rb") as incoming:
            if params is None:
                params = incoming.getparams()
            frames.append(incoming.readframes(incoming.getnframes()))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as outgoing:
        outgoing.setparams(params)
        outgoing.writeframes(b"".join(frames))
    return buffer.getvalue()


if __name__ == "__main__":
    raise SystemExit(main())
