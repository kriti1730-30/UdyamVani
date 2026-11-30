"""Sarvam provider, offline: an httpx MockTransport stands in for api.sarvam.ai."""

import base64
import json
import logging

import httpx2 as httpx
import pytest

from app import config
from app.speech import get_stt, get_tts, wavtools
from app.speech.mock import silent_wav
from app.speech.remote import SpeechProviderError
from app.speech.sarvam import SarvamSTT, SarvamTTS

KEY = "test-sarvam-key-not-real"


def recorder(reply):
    """A transport that records every request and answers with reply(request)."""
    seen = []

    def handle(request):
        seen.append(request)
        return reply(request)

    return httpx.MockTransport(handle), seen


def form_field(request, name):
    body = request.content.decode("latin-1")
    marker = f'name="{name}"\r\n\r\n'
    if marker not in body:
        return None
    return body.split(marker, 1)[1].split("\r\n", 1)[0]


def test_stt_sends_the_wav_with_key_model_and_language():
    transport, seen = recorder(lambda r: httpx.Response(200, json={"request_id": "r1", "transcript": "दो लाख", "language_code": "hi-IN"}))
    stt = SarvamSTT(KEY, "saaras:v4", "transcribe", transport=transport)
    transcript = stt.transcribe(silent_wav(1.0), "hi")

    assert (transcript.text, transcript.language, transcript.confidence) == ("दो लाख", "hi", 1.0)
    request = seen[0]
    assert str(request.url) == "https://api.sarvam.ai/speech-to-text"
    assert request.headers["api-subscription-key"] == KEY
    assert form_field(request, "model") == "saaras:v4"
    assert form_field(request, "language_code") == "hi-IN"
    assert form_field(request, "mode") == "transcribe"
    assert b'filename="voice.wav"' in request.content


def test_stt_without_a_hint_asks_sarvam_to_detect_and_uses_its_probability():
    transport, seen = recorder(lambda r: httpx.Response(200, json={"transcript": "maro dhandho", "language_code": "gu-IN", "language_probability": 0.62}))
    transcript = SarvamSTT(KEY, "saaras:v4", transport=transport).transcribe(silent_wav(1.0))
    assert form_field(seen[0], "language_code") == "unknown"
    assert form_field(seen[0], "mode") is None  # no mode set
    assert (transcript.language, transcript.confidence) == ("gu", 0.62)


def test_stt_sends_a_long_note_in_parts_under_30_seconds_and_joins_them():
    replies = iter(["पहला हिस्सा", "दूसरा हिस्सा", "तीसरा"])
    transport, seen = recorder(lambda r: httpx.Response(200, json={"transcript": next(replies), "language_code": "hi-IN"}))
    transcript = SarvamSTT(KEY, "saaras:v4", transport=transport).transcribe(silent_wav(70.0), "hi")
    assert len(seen) == 3
    assert transcript.text == "पहला हिस्सा दूसरा हिस्सा तीसरा"


def test_stt_hears_nothing_in_an_empty_note_without_calling():
    transport, seen = recorder(lambda r: httpx.Response(500))
    transcript = SarvamSTT(KEY, "saaras:v4", transport=transport).transcribe(b"", "hi")
    assert (transcript.text, transcript.confidence) == ("", 0.0) and seen == []
    empty = SarvamSTT(KEY, "saaras:v4", transport=recorder(lambda r: httpx.Response(200, json={"transcript": ""}))[0])
    assert empty.transcribe(silent_wav(0.5), "hi").confidence == 0.0


def test_tts_sends_text_language_and_pace_and_returns_wav():
    audio = silent_wav(0.3, rate=22050)
    transport, seen = recorder(lambda r: httpx.Response(200, json={"request_id": "r2", "audios": [base64.b64encode(audio).decode()]}))
    tts = SarvamTTS(KEY, "bulbul:v3", speaker="", preprocess=True, transport=transport)
    wav = tts.speak("नमस्ते", "hi", 0.85)

    assert wavtools.seconds(wav) == pytest.approx(0.3, abs=0.01)
    body = json.loads(seen[0].content)
    assert seen[0].headers["api-subscription-key"] == KEY
    assert body == {"text": "नमस्ते", "language_code": "hi-IN", "model": "bulbul:v3", "pace": 0.85, "enable_preprocessing": True}


def test_tts_names_the_speaker_when_set_and_keeps_pace_in_range():
    transport, seen = recorder(lambda r: httpx.Response(200, json={"audios": [base64.b64encode(silent_wav(0.1)).decode()]}))
    SarvamTTS(KEY, "bulbul:v3", speaker="ritu", transport=transport).speak("hello", "en", 5.0)
    body = json.loads(seen[0].content)
    assert (body["speaker"], body["pace"], body["language_code"]) == ("ritu", 2.0, "en-IN")


def test_tts_cuts_long_text_after_sentences_and_joins_the_audio():
    transport, seen = recorder(lambda r: httpx.Response(200, json={"audios": [base64.b64encode(silent_wav(0.5)).decode()]}))
    sentence = "यह एक वाक्य है। " * 300  # about 4,800 characters
    wav = SarvamTTS(KEY, "bulbul:v3", transport=transport).speak(sentence, "hi", 1.0)
    texts = [json.loads(r.content)["text"] for r in seen]
    assert len(texts) >= 2 and all(len(t) <= 2500 for t in texts)
    assert all(t.endswith("।") for t in texts)
    assert wavtools.seconds(wav) == pytest.approx(0.5 * len(texts), abs=0.01)


def test_tts_refuses_a_language_it_does_not_speak():
    with pytest.raises(SpeechProviderError):
        SarvamTTS(KEY, "bulbul:v3").speak("bonjour", "fr")


@pytest.mark.parametrize("reply", [
    lambda r: httpx.Response(403, json={"error": {"request_id": "rq-9", "message": "secret detail दो लाख", "code": "x"}}),
    lambda r: httpx.Response(200, text="not json"),
    lambda r: httpx.Response(200, json={"audios": []}),
    lambda r: httpx.Response(200, json={"audios": ["***"]}),
])
def test_tts_failures_raise_without_text_or_key_in_the_error(reply, caplog):
    transport, _ = recorder(reply)
    with caplog.at_level(logging.DEBUG), pytest.raises(SpeechProviderError) as raised:
        SarvamTTS(KEY, "bulbul:v3", transport=transport).speak("मेरा PAN", "hi")
    message = str(raised.value) + caplog.text
    assert KEY not in message and "दो लाख" not in message and "मेरा PAN" not in message


def test_stt_network_failure_raises_a_provider_error(caplog):
    def broken(request):
        raise httpx.ConnectError("down", request=request)

    with caplog.at_level(logging.DEBUG), pytest.raises(SpeechProviderError):
        SarvamSTT(KEY, "saaras:v4", transport=httpx.MockTransport(broken)).transcribe(silent_wav(0.5), "hi")
    assert KEY not in caplog.text


def test_sarvam_is_chosen_from_env_only_with_a_key(monkeypatch):
    monkeypatch.setenv("STT_PROVIDER", "sarvam")
    monkeypatch.setenv("TTS_PROVIDER", "sarvam")
    config.get_settings.cache_clear()
    assert get_stt().__class__.__name__ == "MockSTT"  # no key: the mock

    monkeypatch.setenv("SARVAM_API_KEY", KEY)
    monkeypatch.setenv("SARVAM_STT_MODEL", "")  # empty lines, as in .env.example: the defaults
    monkeypatch.setenv("SARVAM_TTS_MODEL", "")
    monkeypatch.setenv("SARVAM_TTS_SPEAKER", "shubh_enhi_ads")
    monkeypatch.setenv("SARVAM_TTS_SPEAKER_HI", "ritu_hi_customer")
    config.get_settings.cache_clear()
    stt, tts = get_stt().chains["gu"][0], get_tts().chains["te"][0]
    assert isinstance(stt, SarvamSTT) and stt.model == "saaras:v4"
    assert isinstance(tts, SarvamTTS) and tts.model == "bulbul:v4-flash"
    assert tts.speaker == "shubh_enhi_ads" and tts.speakers == {"hi": "ritu_hi_customer"}

    monkeypatch.setenv("SARVAM_TTS_MODEL", "bulbul:v3")  # a model named in .env wins
    config.get_settings.cache_clear()
    assert get_tts().chains["hi"][0].model == "bulbul:v3"


def test_tts_uses_the_speaker_set_for_the_language():
    transport, seen = recorder(lambda r: httpx.Response(200, json={"audios": [base64.b64encode(silent_wav(0.1)).decode()]}))
    tts = SarvamTTS(KEY, "bulbul:v4-flash", speaker="shubh_enhi_ads", speakers={"hi": "ritu_hi_customer", "ta": ""},
                    transport=transport)
    tts.speak("नमस्ते", "hi")
    tts.speak("hello", "en")
    tts.speak("வணக்கம்", "ta")
    said = [(json.loads(r.content)["speaker"], json.loads(r.content)["model"]) for r in seen]
    assert said == [("ritu_hi_customer", "bulbul:v4-flash"), ("shubh_enhi_ads", "bulbul:v4-flash"),
                    ("shubh_enhi_ads", "bulbul:v4-flash")]
