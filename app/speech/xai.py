"""xAI speech-to-text and text-to-speech (Live) for hi and en only.

API: https://docs.x.ai/developers/model-capabilities/audio/speech-to-text and
.../text-to-speech (POST https://api.x.ai/v1/stt and /v1/tts). The key is XAI_API_KEY from .env,
sent as a Bearer token. The STT model and the TTS voice come from .env.

Speech-to-text: xAI gives no confidence, so a transcript counts as 1.0 and an empty one as 0.0
(money is always read back anyway). Text-to-speech asks for raw 16-bit PCM and wraps it as WAV;
speed is the talking-mode rate within xAI's range.
"""

from __future__ import annotations

import httpx2 as httpx

from app.config import Settings
from app.speech import remote, wavtools
from app.speech.audio import file_for as audio_file
from app.speech.base import Transcript

STT_URL = "https://api.x.ai/v1/stt"
TTS_URL = "https://api.x.ai/v1/tts"
NAME = "xai"

LANGUAGES = frozenset({"hi", "en"})

# From the API reference.
TTS_SAMPLE_RATE = 24000
SPEED_MIN, SPEED_MAX = 0.7, 1.5


class XaiSTT:
    name = NAME
    badge = "Live"
    languages = LANGUAGES

    def __init__(self, api_key: str, model: str, timeout: float = 30.0,
                 transport: httpx.BaseTransport | None = None) -> None:
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self.model = model
        self.timeout = timeout
        self._transport = transport

    def transcribe(self, wav: bytes, lang_hint: str | None = None) -> Transcript:
        if not wav:
            return Transcript(text="", language=lang_hint, confidence=0.0)
        data = {"model": self.model}
        if lang_hint in LANGUAGES:
            data["language"] = lang_hint
        # httpx writes the form fields before the file, as xAI asks.
        response = remote.post(NAME, STT_URL, headers=self._headers, timeout=self.timeout,
                               transport=self._transport, data=data,
                               files={"file": audio_file(wav)})
        body = remote.json_body(NAME, response)
        text = body.get("text")
        text = text.strip() if isinstance(text, str) else ""
        heard = body.get("language")
        language = heard.split("-")[0].lower() if isinstance(heard, str) and heard else lang_hint
        return Transcript(text=text, language=language, confidence=1.0 if text else 0.0)


class XaiTTS:
    name = NAME
    badge = "Live"
    languages = LANGUAGES

    def __init__(self, api_key: str, voice: str = "", timeout: float = 30.0,
                 transport: httpx.BaseTransport | None = None) -> None:
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self.voice = voice
        self.timeout = timeout
        self._transport = transport

    def speak(self, text: str, lang: str, rate: float = 1.0) -> bytes:
        if lang not in LANGUAGES:
            raise remote.SpeechProviderError(NAME, f"does not speak {lang!r}")
        if not text.strip():
            raise remote.SpeechProviderError(NAME, "nothing to say")
        body: dict = {
            "text": text,
            "language": lang,
            "speed": max(SPEED_MIN, min(SPEED_MAX, float(rate))),
            "output_format": {"codec": "pcm", "sample_rate": TTS_SAMPLE_RATE},
        }
        if self.voice:
            body["voice_id"] = self.voice
        response = remote.post(NAME, TTS_URL, headers=self._headers, timeout=self.timeout,
                               transport=self._transport, json=body)
        if not response.content:
            raise remote.SpeechProviderError(NAME, "reply has no audio", response.status_code)
        if response.content[:4] == b"RIFF":  # already WAV
            try:
                return wavtools.join([response.content])
            except wavtools.WavError:
                raise remote.SpeechProviderError(NAME, "reply audio is not readable", response.status_code) from None
        if response.headers.get("content-type", "").startswith("application/json"):
            raise remote.SpeechProviderError(NAME, "reply is JSON, not audio", response.status_code)
        return wavtools.from_pcm(response.content, TTS_SAMPLE_RATE)


def make_stt(settings: Settings) -> XaiSTT | None:
    if not settings.xai_api_key:
        return None
    return XaiSTT(settings.xai_api_key, settings.xai_stt_model, settings.speech_timeout_seconds)


def make_tts(settings: Settings) -> XaiTTS | None:
    if not settings.xai_api_key:
        return None
    return XaiTTS(settings.xai_api_key, settings.xai_tts_voice, settings.speech_timeout_seconds)
