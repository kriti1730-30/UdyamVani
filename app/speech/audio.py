"""ffmpeg audio for WhatsApp (04, "Outgoing WhatsApp messages").

    to_voice_notes(wav) -> [ogg, ...]   Ogg/Opus mono voice notes, each within the play-icon limit
    to_wav(audio)       -> wav          any voice note or browser recording as 16 kHz mono WAV

The size limit is rules.whatsapp_limits.voice_note_play_icon_max_kb: above it WhatsApp shows the
note as a file, not a playable voice message, so longer speech is split into several notes.
ffmpeg must be on PATH (the Docker image installs it).
"""

from __future__ import annotations

import io
import math
import shutil
import subprocess
import wave

from app.content import get_content

# The encoder settings from 04: mono, 48 kHz, Opus at 24 kbit/s tuned for speech.
OPUS_ARGS = ["-ac", "1", "-ar", "48000", "-c:a", "libopus", "-b:a", "24k", "-application", "voip"]


class AudioError(RuntimeError):
    """ffmpeg is missing or could not convert the audio."""


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def voice_note_limit_bytes() -> int:
    return int(get_content().rules["whatsapp_limits"]["voice_note_play_icon_max_kb"]) * 1024


def to_voice_notes(wav: bytes, limit_bytes: int | None = None) -> list[bytes]:
    """The WAV as one or more Ogg/Opus voice notes, each at most limit_bytes."""
    limit = limit_bytes or voice_note_limit_bytes()
    ogg = _ffmpeg(wav, "wav", ["-f", "ogg", *OPUS_ARGS])
    if len(ogg) <= limit:
        return [ogg]
    duration = wav_seconds(wav)
    # Split into equal parts, with headroom for the container overhead of each part.
    parts = math.ceil(len(ogg) / (limit * 0.9))
    while parts <= 64:
        step = duration / parts
        notes = [
            _ffmpeg(wav, "wav", ["-ss", f"{i * step:.3f}", "-t", f"{step:.3f}", "-f", "ogg", *OPUS_ARGS])
            for i in range(parts)
        ]
        if all(len(note) <= limit for note in notes):
            return notes
        parts += 1
    raise AudioError("speech is too long to split into voice notes")


def to_wav(audio: bytes, rate: int = 16000) -> bytes:
    """Any audio ffmpeg can read (ogg/opus, webm, mp4, mp3) as mono 16-bit WAV."""
    return _ffmpeg(audio, None, ["-ac", "1", "-ar", str(rate), "-c:a", "pcm_s16le", "-f", "wav"])


def wav_seconds(wav: bytes) -> float:
    with wave.open(io.BytesIO(wav), "rb") as reader:
        return reader.getnframes() / float(reader.getframerate())


def _ffmpeg(data: bytes, input_format: str | None, output_args: list[str]) -> bytes:
    binary = shutil.which("ffmpeg")
    if binary is None:
        raise AudioError("ffmpeg is not on PATH")
    command = [binary, "-hide_banner", "-loglevel", "error"]
    if input_format:
        command += ["-f", input_format]
    command += ["-i", "pipe:0", *output_args, "pipe:1"]
    done = subprocess.run(command, input=data, capture_output=True, timeout=120, check=False)
    if done.returncode != 0 or not done.stdout:
        raise AudioError(f"ffmpeg failed: {done.stderr.decode('utf-8', 'replace')[-300:]}")
    return done.stdout
