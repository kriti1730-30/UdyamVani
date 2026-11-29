"""xAI provider, offline: an httpx MockTransport stands in for api.x.ai."""

import json
import logging

import httpx2 as httpx
import pytest

from app import config
from app.speech import get_stt, get_tts, wavtools
from app.speech.mock import silent_wav
from app.speech.remote import SpeechProviderError
from app.speech.xai import XaiSTT, XaiTTS

KEY = "test-xai-key-not-real"


def recorder(reply):
    seen = []

    def handle(request):
        seen.append(request)
        return reply(request)

    return httpx.MockTransport(handle), seen


def test_stt_sends_model_language_then_the_file():
    transport, seen = recorder(lambda r: httpx.Response(200, json={"text": " दो लाख ", "language": "hi", "duration": 1.0}))
    transcript = XaiSTT(KEY, "grok-voice-transcribe-2.0", transport=transport).transcribe(silent_wav(1.0), "hi")

    assert (transcript.text, transcript.language, transcript.confidence) == ("दो लाख", "hi", 1.0)
    request = seen[0]
    assert str(request.url) == "https://api.x.ai/v1/stt"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    body = request.content
    assert b'name="model"\r\n\r\ngrok-voice-transcribe-2.0' in body
    assert b'name="language"\r\n\r\nhi' in body
    assert body.index(b'name="language"') < body.index(b'name="file"')  # the file comes last


def test_stt_leaves_out_a_language_xai_does_not_take_and_reports_what_it_heard():
    transport, seen = recorder(lambda r: httpx.Response(200, json={"text": "hello", "language": "en-IN"}))
    transcript = XaiSTT(KEY, "grok-voice-transcribe-2.0", transport=transport).transcribe(silent_wav(0.5), "gu")
    assert b'name="language"' not in seen[0].content
    assert transcript.language == "en"


def test_stt_empty_reply_and_empty_note():
    transport, seen = recorder(lambda r: httpx.Response(200, json={"text": ""}))
    stt = XaiSTT(KEY, "m", transport=transport)
    assert stt.transcribe(silent_wav(0.5), "hi").confidence == 0.0
    assert stt.transcribe(b"", "hi").text == "" and len(seen) == 1


def test_tts_asks_for_pcm_and_returns_wav():
    pcm = b"\x01\x00" * 24000  # one second at 24 kHz
    transport, seen = recorder(lambda r: httpx.Response(200, content=pcm, headers={"content-type": "audio/pcm"}))
    wav = XaiTTS(KEY, voice="", transport=transport).speak("नमस्ते", "hi", 0.85)

    assert wavtools.seconds(wav) == pytest.approx(1.0)
    body = json.loads(seen[0].content)
    assert str(seen[0].url) == "https://api.x.ai/v1/tts"
    assert body == {"text": "नमस्ते", "language": "hi", "speed": 0.85, "output_format": {"codec": "pcm", "sample_rate": 24000}}


def test_tts_names_the_voice_keeps_speed_in_range_and_accepts_wav():
    transport, seen = recorder(lambda r: httpx.Response(200, content=silent_wav(0.4, 24000), headers={"content-type": "audio/wav"}))
    wav = XaiTTS(KEY, voice="eve", transport=transport).speak("hello", "en", 0.5)
    body = json.loads(seen[0].content)
    assert (body["voice_id"], body["speed"]) == ("eve", 0.7)
    assert wavtools.seconds(wav) == pytest.approx(0.4)


def test_tts_speaks_only_hindi_and_english():
    with pytest.raises(SpeechProviderError):
        XaiTTS(KEY).speak("કેમ છો", "gu")


@pytest.mark.parametrize("reply", [
    lambda r: httpx.Response(401, json={"error": "bad key " + KEY}),
    lambda r: httpx.Response(200, json={"oops": True}),
    lambda r: httpx.Response(200, content=b""),
])
def test_tts_failures_raise_without_text_or_key(reply, caplog):
    transport, _ = recorder(reply)
    with caplog.at_level(logging.DEBUG), pytest.raises(SpeechProviderError) as raised:
        XaiTTS(KEY, transport=transport).speak("मेरा PAN", "hi")
    message = str(raised.value) + caplog.text
    assert KEY not in message and "मेरा PAN" not in message


def test_stt_timeout_raises_a_provider_error():
    def slow(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(SpeechProviderError, match="timed out"):
        XaiSTT(KEY, "m", transport=httpx.MockTransport(slow)).transcribe(silent_wav(0.5), "hi")


def test_xai_is_chosen_from_env_only_with_a_key(monkeypatch):
    monkeypatch.setenv("STT_PROVIDER", "xai")
    monkeypatch.setenv("TTS_PROVIDER", "xai")
    config.get_settings.cache_clear()
    assert get_tts().__class__.__name__ == "MockTTS"

    monkeypatch.setenv("XAI_API_KEY", KEY)
    monkeypatch.setenv("XAI_TTS_VOICE", "eve")
    config.get_settings.cache_clear()
    stt, tts = get_stt(), get_tts()
    assert isinstance(stt.chains["hi"][0], XaiSTT) and isinstance(stt.chains["en"][0], XaiSTT)
    assert isinstance(tts.chains["hi"][0], XaiTTS) and tts.chains["hi"][0].voice == "eve"
    assert tts.chains["gu"] == []  # xAI does not speak Gujarati and there is no other key: the mock
