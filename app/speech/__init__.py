"""Speech-to-text, text-to-speech, translation (build time only) and ffmpeg audio.

See "Speech and understanding" in 04_WHATSAPP_VOICE_TECH.md. get_stt(), get_tts() and
get_translator() pick the provider named in STT_PROVIDER, TTS_PROVIDER and TRANSLATE_PROVIDER.
A real provider registers a factory below that takes the settings and returns the provider, or
None when it cannot run (for example, no key); then the mock is used.
"""

from __future__ import annotations

from collections.abc import Callable

from app.config import Settings, choose_provider, get_settings
from app.speech.base import SpeechToText, TextToSpeech, Transcript, Translator
from app.speech.mock import MockSTT, MockTranslator, MockTTS
from app.speech.sarvam import sarvam_stt, sarvam_translator, sarvam_tts

STT_PROVIDERS: dict[str, Callable[[Settings], SpeechToText | None]] = {"sarvam": sarvam_stt}
TTS_PROVIDERS: dict[str, Callable[[Settings], TextToSpeech | None]] = {"sarvam": sarvam_tts}
TRANSLATE_PROVIDERS: dict[str, Callable[[Settings], Translator | None]] = {"sarvam": sarvam_translator}


def get_stt(settings: Settings | None = None) -> SpeechToText:
    settings = settings or get_settings()
    return choose_provider("speech-to-text", settings.stt_provider, STT_PROVIDERS, MockSTT, settings)


def get_tts(settings: Settings | None = None) -> TextToSpeech:
    settings = settings or get_settings()
    return choose_provider("text-to-speech", settings.tts_provider, TTS_PROVIDERS, MockTTS, settings)


def get_translator(settings: Settings | None = None) -> Translator:
    settings = settings or get_settings()
    return choose_provider("translation", settings.translate_provider, TRANSLATE_PROVIDERS, MockTranslator, settings)


__all__ = [
    "STT_PROVIDERS",
    "TTS_PROVIDERS",
    "TRANSLATE_PROVIDERS",
    "MockSTT",
    "MockTTS",
    "MockTranslator",
    "SpeechToText",
    "TextToSpeech",
    "Transcript",
    "Translator",
    "get_stt",
    "get_translator",
    "get_tts",
]
