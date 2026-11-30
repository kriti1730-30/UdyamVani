"""Speech-to-text, text-to-speech, translation (build time only) and ffmpeg audio.

See "Speech and understanding" in 04_WHATSAPP_VOICE_TECH.md. get_translator() picks the provider
named in TRANSLATE_PROVIDER. get_stt() and get_tts() pick one per language (STT_PROVIDER /
TTS_PROVIDER, or *_PROVIDER_BY_LANGUAGE) with fallback to the next provider; see router.py.
A real provider registers a factory below that takes the settings and returns the provider, or
None when it cannot run (for example, no key); then the mock is used.

Real providers: sarvam (hi en gu mr ta te), xai (hi en). tts_rate(mode) is the speed for the
talking mode, to pass as tts.speak(text, lang, rate).
"""

from __future__ import annotations

from collections.abc import Callable

from app.config import Settings, choose_provider, get_settings
from app.speech.base import SpeechToText, TextToSpeech, Transcript, Translator
from app.speech.mock import MockSTT, MockTranslator, MockTTS
from app.speech.router import RoutedSTT, RoutedTTS, build_chains, parse_by_language
from app.speech.router import tts_rate as _tts_rate

STT_PROVIDERS: dict[str, Callable[[Settings], SpeechToText | None]] = {"sarvam": sarvam_stt}
TTS_PROVIDERS: dict[str, Callable[[Settings], TextToSpeech | None]] = {"sarvam": sarvam_tts}
TRANSLATE_PROVIDERS: dict[str, Callable[[Settings], Translator | None]] = {"sarvam": sarvam_translator}

from app.speech import sarvam, xai  # noqa: E402  (after the registries they fill)

STT_PROVIDERS["sarvam"] = sarvam.make_stt
TTS_PROVIDERS["sarvam"] = sarvam.make_tts
STT_PROVIDERS["xai"] = xai.make_stt
TTS_PROVIDERS["xai"] = xai.make_tts


def get_stt(settings: Settings | None = None) -> SpeechToText:
    """The mock, or a RoutedSTT that picks the provider by the language hint."""
    settings = settings or get_settings()
    chains = build_chains("speech-to-text", settings.stt_provider,
                          parse_by_language(settings.stt_provider_by_language), STT_PROVIDERS, settings)
    return RoutedSTT(chains) if any(chains.values()) else MockSTT()


def get_tts(settings: Settings | None = None) -> TextToSpeech:
    """The mock, or a RoutedTTS that picks the provider by language."""
    settings = settings or get_settings()
    chains = build_chains("text-to-speech", settings.tts_provider,
                          parse_by_language(settings.tts_provider_by_language), TTS_PROVIDERS, settings)
    return RoutedTTS(chains) if any(chains.values()) else MockTTS()


def tts_rate(mode: str | None, settings: Settings | None = None) -> float:
    """The text-to-speech speed for talking mode quick, normal or slow (TTS_RATE_* in .env)."""
    return _tts_rate(mode, settings or get_settings())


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
    "RoutedSTT",
    "RoutedTTS",
    "SpeechToText",
    "TextToSpeech",
    "Transcript",
    "Translator",
    "get_stt",
    "get_translator",
    "get_tts",
    "tts_rate",
]
