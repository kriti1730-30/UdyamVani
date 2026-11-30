"""Voice notes from the browser (WebM) and WhatsApp (OGG) reach speech-to-text as 16 kHz WAV."""

import subprocess

import pytest

from app.speech import audio, wavtools
from app.speech.base import Transcript
from app.speech.mock import silent_wav
from app.speech.router import RoutedSTT

needs_ffmpeg = pytest.mark.skipif(audio.ffmpeg() is None, reason="ffmpeg is not installed")


def _note(container: str, seconds: float = 1.0) -> bytes:
    """A tone recorded the way the browser (webm) or WhatsApp (ogg) sends it, made with ffmpeg."""
    done = subprocess.run(
        [audio.ffmpeg(), "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
         "-i", f"sine=frequency=440:duration={seconds}", "-c:a", "libopus", "-f", container, "pipe:1"],
        capture_output=True, check=True, timeout=60,
    )
    return done.stdout


def test_kind_reads_the_first_bytes():
    assert audio.kind(silent_wav(0.1)) == "wav"
    assert audio.kind(b"OggS\x00\x02" + b"\x00" * 20) == "ogg"
    assert audio.kind(b"\x1a\x45\xdf\xa3" + b"\x00" * 20) == "webm"
    assert audio.kind(b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 8) == "mp4"
    assert audio.kind(b"ID3\x04" + b"\x00" * 20) == "mp3"
    assert audio.kind(b"#!AMR\n" + b"\x00" * 10) == "amr"
    assert audio.kind(b"hello") == ""
    assert audio.file_for(b"OggS" + b"\x00" * 20)[0::2] == ("voice.ogg", "audio/ogg")
    assert audio.file_for(silent_wav(0.1))[0::2] == ("voice.wav", "audio/wav")


def test_wav_and_unknown_bytes_are_left_alone(monkeypatch):
    monkeypatch.setattr(audio, "ffmpeg", lambda: pytest.fail("ffmpeg must not run"))
    wav = silent_wav(0.2)
    assert audio.to_wav(wav) is wav
    assert audio.to_wav(b"hello") == b"hello"  # the mock's test notes are text
    assert audio.to_wav(b"") == b""


def test_without_ffmpeg_the_note_is_kept_as_it_came(monkeypatch):
    monkeypatch.setattr(audio, "ffmpeg", lambda: None)
    note = b"\x1a\x45\xdf\xa3" + b"\x00" * 40
    assert audio.to_wav(note) == note


@needs_ffmpeg
@pytest.mark.parametrize("container", ["webm", "ogg"])
def test_browser_and_whatsapp_notes_become_16k_mono_wav(container):
    note = _note(container)
    assert audio.kind(note) == container
    wav = audio.to_wav(note)
    assert audio.kind(wav) == "wav"
    assert 0.9 <= wavtools.seconds(wav) <= 1.1
    import io
    import wave

    with wave.open(io.BytesIO(wav)) as reader:
        assert (reader.getnchannels(), reader.getframerate(), reader.getsampwidth()) == (1, audio.RATE, 2)


@needs_ffmpeg
def test_a_note_ffmpeg_cannot_read_is_kept():
    broken = b"\x1a\x45\xdf\xa3" + b"not really webm" * 10
    assert audio.to_wav(broken) == broken


class _Heard:
    name = "fake"
    badge = "Live"
    languages = None

    def __init__(self):
        self.got = []

    def transcribe(self, wav, lang_hint=None):
        self.got.append(wav)
        return Transcript(text="namaste", language=lang_hint, confidence=1.0)


@needs_ffmpeg
def test_the_router_sends_the_provider_wav():
    provider = _Heard()
    stt = RoutedSTT({None: [provider], "hi": [provider]})
    assert stt.transcribe(_note("webm"), "hi").text == "namaste"
    assert audio.kind(provider.got[0]) == "wav"


def test_with_only_the_mock_nothing_is_converted(monkeypatch):
    monkeypatch.setattr(audio, "ffmpeg", lambda: pytest.fail("ffmpeg must not run for the mock"))
    stt = RoutedSTT({None: [], "hi": []})
    assert stt.transcribe("haan".encode(), "hi").text == "haan"
