import io
import json
import logging
import re
import wave

from app import config
from app.content import DATA_DIR, Content
from app.speech import STT_PROVIDERS, MockSTT, MockTranslator, MockTTS, get_stt, get_translator, get_tts
from app.speech.mock import silent_wav

MESSAGES = json.loads((DATA_DIR / "messages.json").read_text(encoding="utf-8"))


def placeholders(text):
    return sorted(re.findall(r"\{[A-Za-z0-9_]+\}", text))


def test_mock_stt_hears_test_audio_as_text():
    transcript = MockSTT().transcribe("do lakh".encode("utf-8"), "hi")
    assert (transcript.text, transcript.language, transcript.confidence) == ("do lakh", "hi", 1.0)


def test_mock_stt_hears_nothing_in_silence_or_in_real_audio():
    assert MockSTT().transcribe(b"").confidence == 0.0
    real_audio = MockSTT().transcribe(silent_wav(0.5))
    assert (real_audio.text, real_audio.confidence) == ("", 0.0)


def test_mock_tts_returns_a_wav_and_records_what_it_said():
    tts = MockTTS()
    audio = tts.speak("नमस्ते", "hi", 0.85)
    with wave.open(io.BytesIO(audio)) as wav:
        assert wav.getnchannels() == 1 and wav.getnframes() > 0
    assert tts.spoken == [("नमस्ते", "hi", 0.85)]


def test_mock_translation_keeps_every_id_and_placeholder_and_loads(tmp_path):
    built = MockTranslator().build(MESSAGES, "gu")
    for message_id, source in MESSAGES.items():
        if message_id.startswith("_"):
            continue
        entry = built[message_id]
        assert placeholders(entry["gu"]) == placeholders(source["hi"]), message_id
        assert [b["id"] for b in entry.get("buttons", [])] == [b["id"] for b in source.get("buttons", [])]
        if "list" in source:
            assert [r["id"] for r in entry["list"]["rows"]] == [r["id"] for r in source["list"]["rows"]]

    (tmp_path / "messages.json").write_text(json.dumps(MESSAGES, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "messages_gu.json").write_text(json.dumps(built, ensure_ascii=False), encoding="utf-8")
    gujarati = Content(tmp_path).message("q1_sector", "gu")
    assert gujarati.text == "[gu] " + MESSAGES["q1_sector"]["hi"]
    assert gujarati.list_menu.rows[0].title == "[gu] " + MESSAGES["q1_sector"]["list"]["rows"][0]["hi"]


def test_providers_default_to_the_mocks():
    assert isinstance(get_stt(), MockSTT)
    assert isinstance(get_tts(), MockTTS)
    assert isinstance(get_translator(), MockTranslator)


def test_an_unknown_or_unready_provider_falls_back_to_the_mock(monkeypatch, caplog):
    monkeypatch.setenv("STT_PROVIDER", "someprovider")
    config.get_settings.cache_clear()
    with caplog.at_level(logging.WARNING, logger="app.config"):
        assert isinstance(get_stt(), MockSTT)  # not registered
        monkeypatch.setitem(STT_PROVIDERS, "someprovider", lambda settings: None)
        assert isinstance(get_stt(), MockSTT)  # registered, but cannot run (no key)
    assert len(caplog.records) == 2 and all("someprovider" in r.getMessage() for r in caplog.records)

    real = MockSTT()
    monkeypatch.setitem(STT_PROVIDERS, "someprovider", lambda settings: real)
    assert get_stt().chains["hi"] == [real]
