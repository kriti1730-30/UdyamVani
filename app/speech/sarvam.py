"""Sarvam speech-to-text and text-to-speech (Live) for hi, en, gu, mr, ta, te.

API: https://docs.sarvam.ai/api-reference-docs/speech-to-text/transcribe and
https://docs.sarvam.ai/api-reference-docs/text-to-speech/convert. The key is SARVAM_API_KEY
from .env, sent in the api-subscription-key header. Model, mode and speaker come from .env.

Speech-to-text: the REST endpoint is for audio under 30 seconds, so a longer WAV is sent in
parts and the transcripts are joined. Sarvam gives no transcript confidence; when it detects
the language itself it gives language_probability, which is used as the confidence. Otherwise a
transcript counts as confidence 1.0 and an empty one as 0.0 (money is always read back anyway).

Text-to-speech: up to 2,500 characters per call, so longer text is cut after sentences and the
WAV parts are joined. pace is the talking-mode rate.

Empty SARVAM_*_MODEL lines use the models below. A speaker must belong to the text-to-speech
model (Sarvam answers 400 otherwise): bulbul:v4-flash has personas such as ritu_hi_customer, and
an empty speaker is the model's default voice. SARVAM_TTS_SPEAKER_<LANG> overrides
SARVAM_TTS_SPEAKER for that language.
"""

from __future__ import annotations

import base64
import binascii

import httpx2 as httpx

from app.config import Settings
from app.speech import remote, wavtools
from app.speech.audio import file_for as audio_file
from app.speech.base import Transcript

STT_URL = "https://api.sarvam.ai/speech-to-text"
TTS_URL = "https://api.sarvam.ai/text-to-speech"
NAME = "sarvam"

# Our language codes and Sarvam's (BCP-47).
LANGUAGE_CODES = {"hi": "hi-IN", "en": "en-IN", "gu": "gu-IN", "mr": "mr-IN", "ta": "ta-IN", "te": "te-IN"}
LANGUAGES = frozenset(LANGUAGE_CODES)

# Defaults for empty SARVAM_*_MODEL lines (the ones checked with scripts/sarvam_smoke.py).
DEFAULT_STT_MODEL = "saaras:v4"
DEFAULT_TTS_MODEL = "bulbul:v4-flash"

# Limits from the API reference.
STT_MAX_SECONDS = 29.0  # REST is for audio under 30 seconds
TTS_MAX_CHARS = 2500
PACE_MIN, PACE_MAX = 0.5, 2.0


def _our_language(code: object) -> str | None:
    if not isinstance(code, str) or not code:
        return None
    return code.split("-")[0].lower()


class SarvamSTT:
    name = NAME
    badge = "Live"
    languages = LANGUAGES

    def __init__(self, api_key: str, model: str, mode: str = "", timeout: float = 30.0,
                 transport: httpx.BaseTransport | None = None) -> None:
        self._headers = {"api-subscription-key": api_key}
        self.model = model
        self.mode = mode
        self.timeout = timeout
        self._transport = transport

    def transcribe(self, wav: bytes, lang_hint: str | None = None) -> Transcript:
        if not wav:
            return Transcript(text="", language=lang_hint, confidence=0.0)
        try:
            parts = wavtools.split(wav, STT_MAX_SECONDS)
        except wavtools.WavError:
            parts = [wav]  # not a WAV; Sarvam reads most audio formats itself
        texts: list[str] = []
        heard: str | None = None
        probabilities: list[float] = []
        for part in parts:
            body = self._call(part, lang_hint)
            text = body.get("transcript")
            if isinstance(text, str) and text.strip():
                texts.append(text.strip())
            heard = heard or _our_language(body.get("language_code"))
            probability = body.get("language_probability")
            if isinstance(probability, (int, float)) and not isinstance(probability, bool):
                probabilities.append(float(probability))
        text = " ".join(texts)
        if not text:
            confidence = 0.0
        elif probabilities:
            confidence = max(0.0, min(1.0, min(probabilities)))
        else:
            confidence = 1.0
        return Transcript(text=text, language=heard or lang_hint, confidence=confidence)

    def _call(self, audio: bytes, lang_hint: str | None) -> dict:
        data = {"model": self.model, "language_code": LANGUAGE_CODES.get(lang_hint or "", "unknown")}
        if self.mode and self.model.startswith("saaras"):
            data["mode"] = self.mode
        response = remote.post(
            NAME, STT_URL, headers=self._headers, timeout=self.timeout, transport=self._transport,
            data=data, files={"file": audio_file(audio)},
        )
        return remote.json_body(NAME, response)


class SarvamTTS:
    name = NAME
    badge = "Live"
    languages = LANGUAGES

    def __init__(self, api_key: str, model: str, speaker: str = "", preprocess: bool = True,
                 timeout: float = 30.0, transport: httpx.BaseTransport | None = None,
                 speakers: dict[str, str] | None = None) -> None:
        self._headers = {"api-subscription-key": api_key}
        self.model = model
        self.speaker = speaker  # every language without its own
        self.speakers = {lang: name for lang, name in (speakers or {}).items() if name}
        self.preprocess = preprocess
        self.timeout = timeout
        self._transport = transport

    def speak(self, text: str, lang: str, rate: float = 1.0) -> bytes:
        code = LANGUAGE_CODES.get(lang)
        if code is None:
            raise remote.SpeechProviderError(NAME, f"does not speak {lang!r}")
        pieces = wavtools.split_text(text, TTS_MAX_CHARS)
        if not pieces:
            raise remote.SpeechProviderError(NAME, "nothing to say")
        pace = max(PACE_MIN, min(PACE_MAX, float(rate)))
        speaker = self.speakers.get(lang) or self.speaker
        wavs: list[bytes] = []
        for piece in pieces:
            wavs.extend(self._call(piece, code, pace, speaker))
        try:
            return wavtools.join(wavs)
        except wavtools.WavError:
            raise remote.SpeechProviderError(NAME, "reply audio is not WAV") from None

    def _call(self, text: str, code: str, pace: float, speaker: str) -> list[bytes]:
        body: dict = {
            "text": text,
            "language_code": code,
            "model": self.model,
            "pace": pace,
            "enable_preprocessing": self.preprocess,
        }
        if speaker:
            body["speaker"] = speaker
        response = remote.post(NAME, TTS_URL, headers=self._headers, timeout=self.timeout,
                               transport=self._transport, json=body)
        audios = remote.json_body(NAME, response).get("audios")
        if not isinstance(audios, list) or not audios:
            raise remote.SpeechProviderError(NAME, "reply has no audio", response.status_code)
        try:
            return [base64.b64decode(item, validate=True) for item in audios]
        except (binascii.Error, TypeError, ValueError):
            raise remote.SpeechProviderError(NAME, "reply audio is not base64", response.status_code) from None


def make_stt(settings: Settings) -> SarvamSTT | None:
    if not settings.sarvam_api_key:
        return None
    return SarvamSTT(settings.sarvam_api_key, settings.sarvam_stt_model or DEFAULT_STT_MODEL,
                     settings.sarvam_stt_mode, settings.speech_timeout_seconds)


def make_tts(settings: Settings) -> SarvamTTS | None:
    if not settings.sarvam_api_key:
        return None
    speakers = {lang: getattr(settings, f"sarvam_tts_speaker_{lang}", "") for lang in LANGUAGE_CODES}
    return SarvamTTS(settings.sarvam_api_key, settings.sarvam_tts_model or DEFAULT_TTS_MODEL,
                     settings.sarvam_tts_speaker, settings.sarvam_tts_preprocess,
                     settings.speech_timeout_seconds, speakers=speakers)


def make_translator(settings: Settings):
    """Build-time translation. None when there is no key, and then the mock is used."""
    from app.speech.sarvam_translate import sarvam_translator

    return sarvam_translator(settings)
