"""Sarvam providers with a fake client. No network."""

import base64
import io
import wave
from array import array
from types import SimpleNamespace

from app import config
from app.config import Settings
from app.speech import MockSTT, MockTTS, MockTranslator, get_stt, get_translator, get_tts
from app.speech.audio import pack_wav, silent_wav, wav_info
from app.speech.sarvam import (
    SarvamSTT,
    SarvamTTS,
    SarvamTranslator,
    cut_words,
    protect,
    restore,
)

HI = "नमस्ते {first_name}, ITR 20"


def seconds(data):
    info = wav_info(data)
    return info.frames / info.rate


def tone(duration, rate=16000, level=8000):
    count = int(duration * rate)
    return array("h", [level] * count)


class Speech:
    def __init__(self, transcript="हाँ", language="hi-IN", probability=None, boom=False):
        self.calls = []
        self.transcript = transcript
        self.language = language
        self.probability = probability
        self.boom = boom

    def transcribe(self, **kwargs):
        if self.boom:
            raise RuntimeError("down")
        self.calls.append(kwargs)
        return SimpleNamespace(
            transcript=self.transcript,
            language_code=self.language,
            language_probability=self.probability,
        )


class Voice:
    def __init__(self, boom=False):
        self.calls = []
        self.boom = boom

    def convert(self, **kwargs):
        if self.boom:
            raise RuntimeError("down")
        self.calls.append(kwargs)
        wav = silent_wav(0.2, 22050)
        return SimpleNamespace(audios=[base64.b64encode(wav).decode("ascii")])


class Translate:
    def __init__(self, reply=None):
        self.calls = []
        self.reply = reply

    def translate(self, **kwargs):
        self.calls.append(kwargs)
        text = self.reply if self.reply is not None else kwargs["input"]
        return SimpleNamespace(translated_text=text, source_language_code=kwargs["source_language_code"])


class Chat:
    def __init__(self, text="छोटा"):
        self.calls = []
        self.text = text

    def completions(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.text))])


def client(speech=None, voice=None, translate=None, chat=None):
    return SimpleNamespace(
        speech_to_text=speech or Speech(),
        text_to_speech=voice or Voice(),
        text=translate or Translate(),
        chat=chat or Chat(),
    )


def test_stt_sends_saaras_transcribe_and_maps_the_language():
    speech = Speech(probability=0.82)
    heard = SarvamSTT("test-key", client=client(speech=speech)).transcribe(silent_wav(1), "hi")
    call = speech.calls[0]
    assert call["model"] == "saaras:v4" and call["mode"] == "transcribe"
    assert call["language_code"] == "hi-IN"
    assert (heard.text, heard.language, heard.confidence) == ("हाँ", "hi", 0.82)


def test_stt_uses_a_fallback_confidence_when_the_api_omits_one():
    heard = SarvamSTT("test-key", client=client()).transcribe(silent_wav(0.5), "en")
    assert heard.confidence == 0.9 and heard.language == "hi"


def test_a_long_note_is_split_into_chunks_of_at_most_25_seconds():
    speech = Speech(transcript="एक")
    wav = pack_wav(tone(45), 16000)
    heard = SarvamSTT("test-key", client=client(speech=speech)).transcribe(wav, "hi")
    assert len(speech.calls) == 2
    assert all(seconds(call["file"][1]) <= 25 for call in speech.calls)
    assert heard.text == "एक एक"


def test_a_quiet_gap_is_preferred_to_a_hard_cut():
    samples = tone(23) + tone(1.5, level=0) + tone(15)
    pieces = __import__("app.speech.audio", fromlist=["split_wav"]).split_wav(pack_wav(samples, 16000), 25)
    assert seconds(pieces[0]) < 24


def test_stt_failure_returns_an_empty_transcript():
    heard = SarvamSTT("test-key", client=client(speech=Speech(boom=True))).transcribe(silent_wav(0.4), "hi")
    assert (heard.text, heard.confidence) == ("", 0.0)


def test_tts_preprocesses_numbers_and_joins_a_split_line(tmp_path):
    voice = Voice()
    text = ("राशि ₹1,500 है। " * 200).strip()
    audio = SarvamTTS("test-key", files_dir=tmp_path, client=client(voice=voice)).speak(text, "hi", 0.85)
    assert len(voice.calls) >= 2
    assert all(call["enable_preprocessing"] is True for call in voice.calls)
    assert voice.calls[0]["speaker"] == "ritu_hi_customer"
    assert voice.calls[0]["pace"] == 0.85
    assert voice.calls[0]["speech_sample_rate"] == 22050
    with wave.open(io.BytesIO(audio)) as wav:
        assert wav.getnframes() == int(0.2 * 22050) * len(voice.calls)


def test_tts_cache_skips_the_second_call(tmp_path):
    voice = Voice()
    speaker = SarvamTTS("test-key", files_dir=tmp_path, client=client(voice=voice))
    first, second = speaker.speak("नमस्ते", "hi"), speaker.speak("नमस्ते", "hi")
    assert first == second and len(voice.calls) == 1


def test_tts_failure_returns_a_wav(tmp_path):
    audio = SarvamTTS("test-key", files_dir=tmp_path, client=client(voice=Voice(boom=True))).speak("नमस्ते", "hi")
    assert wav_info(audio) is not None


def test_placeholders_are_protected_and_an_existing_translation_is_kept(tmp_path):
    translate = Translate()
    speaker = SarvamTranslator("test-key", files_dir=tmp_path, workers=1, client=client(translate=translate))
    built = speaker.build(
        {
            "hello": {"hi": HI, "en": "Hello {first_name}"},
            "keep": {"hi": "हिन्दी", "gu": "જૂનું"},
        },
        "gu",
    )
    assert built["keep"]["gu"] == "જૂનું"
    assert "{first_name}" not in translate.calls[0]["input"]
    assert "ITR" not in translate.calls[0]["input"]
    assert built["hello"]["gu"].count("{first_name}") == 1
    assert "ITR" in built["hello"]["gu"] and "20" in built["hello"]["gu"]
    assert translate.calls[0]["model"] == "sarvam-translate:v1"
    assert translate.calls[0]["target_language_code"] == "gu-IN"


def test_a_failed_call_leaves_the_language_unset(tmp_path):
    class Down(Translate):
        def translate(self, **kwargs):
            raise RuntimeError("402")

    speaker = SarvamTranslator("test-key", files_dir=tmp_path, workers=1, client=client(translate=Down()))
    built = speaker.build({"hello": {"hi": HI}}, "ta")
    assert "ta" not in built["hello"]
    assert "not translated" in speaker.flagged[0]["reason"]


def test_a_lost_placeholder_keeps_the_source(tmp_path):
    speaker = SarvamTranslator(
        "test-key", files_dir=tmp_path, workers=1, client=client(translate=Translate(reply="மட்டும்"))
    )
    built = speaker.build({"hello": {"hi": HI}}, "ta")
    assert built["hello"]["ta"] == HI
    assert speaker.flagged and "placeholder" in speaker.flagged[0]["reason"]


def test_an_overlong_label_is_shortened_then_cut(tmp_path):
    long = "one two three four five"
    speaker = SarvamTranslator(
        "test-key",
        files_dir=tmp_path,
        workers=1,
        limits=__import__("app.speech.sarvam", fromlist=["Limits"]).Limits(button=8),
        client=client(translate=Translate(reply=long), chat=Chat(text="still much longer than eight")),
    )
    built = speaker.build({"ask": {"hi": "बटन", "buttons": [{"id": "go", "hi": "बटन"}]}}, "mr")
    assert built["ask"]["buttons"][0]["mr"] == "one two"
    assert len(built["ask"]["buttons"][0]["mr"]) <= 8
    assert any("word boundary" in item["reason"] for item in speaker.flagged)


def test_protect_round_trip():
    hidden, tokens = protect("see {status_url} and उद्यमवाणी OTP 98")
    assert "{status_url}" not in hidden and "OTP" not in hidden
    assert restore(hidden, tokens) == "see {status_url} and उद्यमवाणी OTP 98"


def test_cut_words_stops_on_a_space():
    assert cut_words("one two three", 7) == "one two"


def test_no_key_uses_the_mocks(monkeypatch):
    monkeypatch.setenv("STT_PROVIDER", "sarvam")
    monkeypatch.setenv("TTS_PROVIDER", "sarvam")
    monkeypatch.setenv("TRANSLATE_PROVIDER", "sarvam")
    config.get_settings.cache_clear()
    assert isinstance(get_stt(), MockSTT)
    assert isinstance(get_tts(), MockTTS)
    assert isinstance(get_translator(), MockTranslator)


def test_a_sarvam_key_fills_the_provider_key_used_by_the_badge():
    settings = Settings(_env_file=None, stt_provider="sarvam", sarvam_api_key="test-key")
    assert settings.stt_api_key == "test-key"
    assert settings.tts_api_key == ""
