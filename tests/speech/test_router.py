"""Per-language provider choice, fallback and talking-mode speed."""

import logging

import pytest

from app import config
from app.speech import STT_PROVIDERS, TTS_PROVIDERS, MockSTT, MockTTS, get_stt, get_tts, tts_rate
from app.speech.base import Transcript
from app.speech.remote import SpeechProviderError
from app.speech.router import parse_by_language


class FakeSTT:
    def __init__(self, name, languages, fail=False):
        self.name, self.languages, self.fail, self.badge = name, languages, fail, "Live"
        self.calls = []

    def transcribe(self, wav, lang_hint=None):
        self.calls.append(lang_hint)
        if self.fail:
            raise SpeechProviderError(self.name, "down", 503)
        return Transcript(text=f"{self.name} heard", language=lang_hint, confidence=1.0)


class FakeTTS:
    def __init__(self, name, languages, fail=False):
        self.name, self.languages, self.fail, self.badge = name, languages, fail, "Live"
        self.calls = []

    def speak(self, text, lang, rate=1.0):
        self.calls.append((lang, rate))
        if self.fail:
            raise SpeechProviderError(self.name, "down", 503)
        return self.name.encode()


ALL = frozenset({"hi", "en", "gu", "mr", "ta", "te"})


@pytest.fixture
def fakes(monkeypatch):
    """Fake sarvam (all six) and xai (hi, en) in place of the real ones."""
    made = {
        "stt": {"sarvam": FakeSTT("sarvam", ALL), "xai": FakeSTT("xai", {"hi", "en"})},
        "tts": {"sarvam": FakeTTS("sarvam", ALL), "xai": FakeTTS("xai", {"hi", "en"})},
    }
    for name in ("sarvam", "xai"):
        monkeypatch.setitem(STT_PROVIDERS, name, lambda s, n=name: made["stt"][n])
        monkeypatch.setitem(TTS_PROVIDERS, name, lambda s, n=name: made["tts"][n])
    return made


def env(monkeypatch, **values):
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    config.get_settings.cache_clear()


def test_parse_by_language():
    assert parse_by_language(" hi=XAI, gu = sarvam,bad, =x,te=") == {"hi": "xai", "gu": "sarvam"}


def test_each_language_uses_its_chosen_provider(fakes, monkeypatch):
    env(monkeypatch, STT_PROVIDER="sarvam", STT_PROVIDER_BY_LANGUAGE="hi=xai,en=xai",
        TTS_PROVIDER="sarvam", TTS_PROVIDER_BY_LANGUAGE="hi=xai")
    stt, tts = get_stt(), get_tts()

    assert stt.transcribe(b"x", "hi").text == "xai heard" and stt.last_provider == "xai"
    assert stt.transcribe(b"x", "ta").text == "sarvam heard" and stt.last_provider == "sarvam"
    assert stt.transcribe(b"x", None).text == "sarvam heard"  # no language yet: the default
    assert tts.speak("t", "hi") == b"xai" and tts.speak("t", "en") == b"sarvam"
    assert stt.describe()["hi"] == ["xai", "sarvam"] and stt.describe()["gu"] == ["sarvam"]
    assert stt.badge == "Live"


def test_a_provider_is_never_asked_for_a_language_it_does_not_speak(fakes, monkeypatch):
    env(monkeypatch, TTS_PROVIDER="xai", STT_PROVIDER="xai")
    assert get_tts().speak("t", "gu") == b"sarvam"  # xai skipped, sarvam has a key
    assert fakes["tts"]["xai"].calls == []
    get_stt().transcribe(b"x", "mr")
    assert fakes["stt"]["xai"].calls == [] and fakes["stt"]["sarvam"].calls == ["mr"]


def test_a_failed_call_tries_the_next_provider_then_the_mock(fakes, monkeypatch, caplog):
    fakes["stt"]["xai"].fail = True
    env(monkeypatch, STT_PROVIDER="xai")
    stt = get_stt()
    with caplog.at_level(logging.WARNING):
        assert stt.transcribe(b"x", "hi").text == "sarvam heard"
    assert "xai speech-to-text failed" in caplog.text

    fakes["stt"]["sarvam"].fail = True
    transcript = stt.transcribe(b"\x00\x01real audio", "hi")
    assert (transcript.text, transcript.confidence) == ("", 0.0)  # the engine asks again
    assert (stt.last_provider, stt.badge) == ("mock", "Spec-mock")


def test_tts_falls_back_to_silence_when_every_provider_fails(fakes, monkeypatch):
    fakes["tts"]["sarvam"].fail = True
    env(monkeypatch, TTS_PROVIDER="sarvam")
    tts = get_tts()
    audio = tts.speak("नमस्ते", "gu", 0.85)
    assert audio.startswith(b"RIFF") and tts.badge == "Spec-mock"


def test_mock_chosen_for_a_language_stays_the_mock(fakes, monkeypatch):
    env(monkeypatch, TTS_PROVIDER="sarvam", TTS_PROVIDER_BY_LANGUAGE="te=mock")
    tts = get_tts()
    tts.speak("t", "te")
    assert fakes["tts"]["sarvam"].calls == [] and tts.last_provider == "mock"


def test_only_per_language_choice_still_covers_the_first_message(fakes, monkeypatch):
    env(monkeypatch, STT_PROVIDER_BY_LANGUAGE="hi=xai")  # STT_PROVIDER stays mock
    stt = get_stt()
    assert stt.transcribe(b"x", None).text == "xai heard"
    stt.transcribe(b"x", "gu")  # gu uses the default, the mock
    assert stt.last_provider == "mock" and fakes["stt"]["sarvam"].calls == []


def test_no_choice_means_the_mock_even_with_keys(monkeypatch):
    env(monkeypatch, SARVAM_API_KEY="k", XAI_API_KEY="k")
    assert isinstance(get_stt(), MockSTT) and isinstance(get_tts(), MockTTS)


def test_speed_follows_the_talking_mode(monkeypatch):
    assert [tts_rate(m) for m in ("quick", "normal", "slow")] == [1.0, 0.95, 0.85]
    assert tts_rate(None) == 0.95 and tts_rate("unknown") == 0.95  # DEFAULT_MODE is normal
    env(monkeypatch, TTS_RATE_SLOW="0.8", DEFAULT_MODE="slow")
    assert tts_rate("slow") == 0.8 and tts_rate(None) == 0.8
