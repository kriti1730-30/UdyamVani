"""Voice notes leave as Ogg/Opus. A failed conversion still sends the text."""

import wave
import io

from app.channels import MockChannel, deliver
from app.content import get_content
from app.speech import MockTTS
from app.speech.audio import wav_to_ogg


def test_a_voice_note_is_ogg_opus():
    channel, tts = MockChannel(), MockTTS()
    deliver(channel, "919800000001", [get_content().message("greeting", "hi")], tts)
    voice, text = channel.sent
    assert voice.kind == "voice" and text.kind == "message"
    assert voice.audio.startswith(b"OggS")
    with wave.open(io.BytesIO(tts.speak("नमस्ते", "hi"))) as wav:
        assert wav.getnchannels() == 1


def test_wav_to_ogg_matches_the_voice_note_command():
    audio = wav_to_ogg(MockTTS().speak("नमस्ते", "hi"))
    assert audio.startswith(b"OggS") and len(audio) > 32


def test_a_failed_conversion_still_sends_the_text(monkeypatch, caplog):
    def broken(wav):
        raise RuntimeError("ffmpeg failed")

    monkeypatch.setattr("app.channels.base.wav_to_ogg", broken)
    channel = MockChannel()
    with caplog.at_level("WARNING", logger="app.channels"):
        deliver(channel, "919800000001", [get_content().message("greeting", "hi")], MockTTS())
    assert [item.kind for item in channel.sent] == ["message"]
    assert any("voice note skipped" in record.message for record in caplog.records)
