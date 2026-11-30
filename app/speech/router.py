"""Choose a speech provider per language, with fallback.

STT_PROVIDER_BY_LANGUAGE / TTS_PROVIDER_BY_LANGUAGE ("hi=xai,gu=sarvam") pick the provider for a
language; a language not named uses STT_PROVIDER / TTS_PROVIDER. For each language the router
keeps a chain: the chosen provider, then every other provider that has a key and speaks the
language. A provider that does not speak the language (xAI for gu, mr, ta, te) is skipped. When a
call fails, the next provider in the chain is tried; when all fail, the mock answers (speech-to-
text hears nothing, so the engine asks again; text-to-speech gives a short silence) and the
badge says "Spec-mock".

badge / last_provider say what answered the last call, for the Live / Sandbox / Spec-mock badges.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from typing import Any

from app.config import Settings
from app.speech import audio
from app.speech.base import Transcript
from app.speech.mock import MockSTT, MockTTS
from app.speech.remote import SpeechProviderError

log = logging.getLogger("app.speech")


def parse_by_language(value: str) -> dict[str, str]:
    """ "hi=xai, gu=sarvam" as {"hi": "xai", "gu": "sarvam"}."""
    chosen: dict[str, str] = {}
    for item in value.split(","):
        if "=" in item:
            lang, name = item.split("=", 1)
            if lang.strip() and name.strip():
                chosen[lang.strip().lower()] = name.strip().lower()
    return chosen


def speaks(provider: Any, lang: str | None) -> bool:
    languages = getattr(provider, "languages", None)
    return lang is None or languages is None or lang in languages


def build_chains(
    kind: str,
    default: str,
    by_language: Mapping[str, str],
    registry: Mapping[str, Callable[[Settings], Any]],
    settings: Settings,
) -> dict[str | None, list[Any]]:
    """For each language (and None, for no language yet) the providers to try, in order."""
    default = (default or "mock").strip().lower()
    asked = [n for n in dict.fromkeys([default, *by_language.values()]) if n != "mock"]
    made: dict[str, Any] = {}
    for name in dict.fromkeys([*asked, *registry]):
        factory = registry.get(name)
        if factory is None:
            log.warning("%s provider %r is not available; using the mock", kind, name)
            continue
        provider = factory(settings)
        if provider is None:
            if name in asked:
                log.warning("%s provider %r cannot run (no key?); using the mock", kind, name)
            continue
        made[name] = provider

    chains: dict[str | None, list[Any]] = {}
    for lang in [None, *settings.language_list]:
        if lang:
            first = by_language.get(lang, default)
        else:  # no language yet: the default, or else the first provider named for a language
            first = default if default != "mock" or not asked else asked[0]
        if first == "mock":
            chains[lang] = []  # the mock was chosen on purpose: no fallback to a paid provider
            continue
        order = dict.fromkeys([first, *asked, *made])
        chains[lang] = [made[n] for n in order if n in made and speaks(made[n], lang)]
    return chains


class _Router:
    def __init__(self, chains: dict[str | None, list[Any]], mock: Any) -> None:
        self.chains = chains
        self.mock = mock
        self.last_provider = ""  # nothing called yet
        self.badge = "Live" if any(chains.values()) else "Spec-mock"

    def describe(self) -> dict[str, list[str]]:
        """Provider names per language ("detect" = no language yet), in the order tried, for /admin."""
        return {
            lang or "detect": [getattr(p, "name", type(p).__name__) for p in chain] or ["mock"]
            for lang, chain in self.chains.items()
        }

    def _answered(self, provider: Any) -> None:
        self.last_provider = getattr(provider, "name", type(provider).__name__)
        self.badge = getattr(provider, "badge", "Live")

    def _failed(self, provider: Any, error: SpeechProviderError, what: str) -> None:
        log.warning("%s %s failed: %s; trying the next provider", getattr(provider, "name", "?"), what, error)


class RoutedSTT(_Router):
    def __init__(self, chains: dict[str | None, list[Any]]) -> None:
        super().__init__(chains, MockSTT())

    def transcribe(self, wav: bytes, lang_hint: str | None = None) -> Transcript:
        chain = self.chains.get(lang_hint) if lang_hint in self.chains else self.chains.get(None, [])
        note = audio.to_wav(wav) if chain else wav  # a browser or WhatsApp voice note as WAV
        for provider in chain:
            try:
                transcript = provider.transcribe(note, lang_hint)
            except SpeechProviderError as error:
                self._failed(provider, error, "speech-to-text")
                continue
            self._answered(provider)
            return transcript
        self._answered(self.mock)
        return self.mock.transcribe(wav, lang_hint)


class RoutedTTS(_Router):
    def __init__(self, chains: dict[str | None, list[Any]]) -> None:
        super().__init__(chains, MockTTS())

    def speak(self, text: str, lang: str, rate: float = 1.0) -> bytes:
        for provider in self.chains.get(lang, []):
            try:
                audio = provider.speak(text, lang, rate)
            except SpeechProviderError as error:
                self._failed(provider, error, "text-to-speech")
                continue
            self._answered(provider)
            return audio
        if text.strip():
            log.warning("no text-to-speech provider answered for %r; sending silence", lang)
        self._answered(self.mock)
        return self.mock.speak(text, lang, rate)


def tts_rate(mode: str | None, settings: Settings) -> float:
    """The text-to-speech speed for a talking mode (quick, normal, slow)."""
    rates = {"quick": settings.tts_rate_quick, "normal": settings.tts_rate_normal, "slow": settings.tts_rate_slow}
    return rates.get((mode or "").strip().lower(), rates.get(settings.default_mode, settings.tts_rate_normal))
