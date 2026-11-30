"""ffmpeg audio: a voice note as the WAV that speech-to-text reads (04, "Speech and understanding").

Voice notes come as WebM/Opus or MP4/AAC from the browser chat and as OGG/Opus from WhatsApp.
The speech providers are sent 16 kHz mono 16-bit WAV. to_wav() leaves WAV (and bytes it does not
know, such as the mock's test text) as they are. When ffmpeg is missing or cannot read the note,
the note is kept as it came, and file_for() names its real type so the provider can still try.
Nothing here logs audio.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.speech import wavtools

log = logging.getLogger("app.speech")

RATE = 16000  # Hz, mono, 16-bit: what Sarvam and xAI read best
TIMEOUT_SECONDS = 60

EXTENSIONS = {"wav": "wav", "ogg": "ogg", "webm": "webm", "mp4": "m4a", "mp3": "mp3", "amr": "amr"}
MIME_TYPES = {
    "wav": "audio/wav",
    "ogg": "audio/ogg",
    "webm": "audio/webm",
    "mp4": "audio/mp4",
    "mp3": "audio/mpeg",
    "amr": "audio/amr",
}


def kind(audio: bytes) -> str:
    """The container, from the first bytes: wav, ogg, webm, mp4, mp3 or amr; "" when not known."""
    head = audio[:12]
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "wav"
    if head[:4] == b"OggS":
        return "ogg"
    if head[:4] == b"\x1a\x45\xdf\xa3":  # EBML: WebM and Matroska
        return "webm"
    if head[4:8] == b"ftyp":
        return "mp4"
    if head[:3] == b"ID3" or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        return "mp3"
    if head[:5] == b"#!AMR":
        return "amr"
    return ""


def file_for(audio: bytes) -> tuple[str, bytes, str]:
    """(file name, bytes, MIME type) for a provider's upload, named after what the bytes are."""
    found = kind(audio) or "wav"
    return f"voice.{EXTENSIONS[found]}", audio, MIME_TYPES[found]


def ffmpeg() -> str | None:
    return shutil.which("ffmpeg")


def to_wav(audio: bytes) -> bytes:
    """The voice note as 16 kHz mono WAV, or unchanged when it is WAV already or cannot be read."""
    found = kind(audio)
    if found in ("", "wav"):
        return audio
    binary = ffmpeg()
    if binary is None:
        log.warning("ffmpeg is not installed, so the %s voice note goes to speech-to-text as it came", found)
        return audio
    # A file, not a pipe: an MP4 note can keep its index at the end, which a pipe cannot reach.
    with tempfile.TemporaryDirectory(prefix="uv-voice-") as folder:
        source = Path(folder) / f"note.{EXTENSIONS[found]}"
        source.write_bytes(audio)
        command = [binary, "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(source),
                   "-vn", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-acodec", "pcm_s16le", "pipe:1"]
        try:
            done = subprocess.run(command, capture_output=True, timeout=TIMEOUT_SECONDS, check=False)
        except (OSError, subprocess.TimeoutExpired) as error:
            log.warning("ffmpeg could not convert the %s voice note: %s", found, type(error).__name__)
            return audio
    if done.returncode != 0 or not done.stdout:
        log.warning("ffmpeg could not read the %s voice note (exit code %s)", found, done.returncode)
        return audio
    # Raw samples wrapped here, so the WAV header has the real length (a piped WAV would not).
    return wavtools.from_pcm(done.stdout, RATE)


def wav_to_ogg(wav: bytes) -> bytes:
    """Ogg/Opus voice note: mono, 48 kHz, 24 kbit/s. Raises RuntimeError when ffmpeg cannot do it."""
    binary = ffmpeg()
    if binary is None:
        raise RuntimeError("ffmpeg is not on PATH")
    with tempfile.TemporaryDirectory(prefix="uv-voice-") as folder:
        source = Path(folder) / "note.wav"
        target = Path(folder) / "note.ogg"
        source.write_bytes(wav)
        command = [
            binary, "-y", "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(source),
            "-ac", "1", "-ar", "48000", "-c:a", "libopus", "-b:a", "24k", "-application", "voip",
            str(target),
        ]
        try:
            done = subprocess.run(command, capture_output=True, timeout=TIMEOUT_SECONDS, check=False)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise RuntimeError("ffmpeg failed") from error
        if done.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
            raise RuntimeError("ffmpeg failed")
        audio = target.read_bytes()
    if not audio.startswith(b"OggS"):
        raise RuntimeError("ffmpeg failed")
    return audio
