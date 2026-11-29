from app.speech import STT_PROVIDERS, TTS_PROVIDERS, roundtrip
from app.speech.base import Transcript
from app.speech.mock import silent_wav


class Speaker:
    name, languages = "fake", {"hi"}

    def __init__(self):
        self.calls = []

    def speak(self, text, lang, rate=1.0):
        self.calls.append((text, lang, rate))
        return silent_wav(1.0)


class Listener:
    name, languages = "fake", {"hi"}

    def transcribe(self, wav, lang_hint=None):
        return Transcript(text="हम कभी पैसे नहीं माँगेंगे", language="hi", confidence=1.0)


def test_round_trip_speaks_a_message_at_the_mode_speed_and_hears_it_back(monkeypatch, tmp_path, capsys):
    speaker = Speaker()
    for registry in (STT_PROVIDERS, TTS_PROVIDERS):
        for name in list(registry):
            monkeypatch.delitem(registry, name)
    monkeypatch.setitem(TTS_PROVIDERS, "fake", lambda s: speaker)
    monkeypatch.setitem(STT_PROVIDERS, "fake", lambda s: Listener())
    monkeypatch.setattr(roundtrip, "to_voice_note", lambda wav: b"OggS" + wav)
    monkeypatch.setattr(roundtrip, "to_wav", lambda note: note[4:])

    assert roundtrip.main(["--mode", "slow", "--out", str(tmp_path)]) == 0
    printed = capsys.readouterr().out
    assert speaker.calls[0][1:] == ("hi", 0.85)
    assert "STT fake" in printed and "माँगेंगे" in printed
    assert (tmp_path / "roundtrip_fake_hi.ogg").read_bytes().startswith(b"OggS")


def test_round_trip_needs_a_key(capsys):
    assert roundtrip.main([]) == 2
    assert "Need a key" in capsys.readouterr().out
