"""WAV helpers and the ffmpeg calls shared by speech and voice notes.

ffmpeg is required. A missing binary or a failed conversion raises RuntimeError.
"""

from __future__ import annotations

import io
import shutil
import subprocess
import tempfile
import wave
from array import array
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class WavInfo:
    channels: int
    sampwidth: int
    rate: int
    frames: int


def wav_info(data: bytes) -> WavInfo | None:
    try:
        with wave.open(io.BytesIO(data), "rb") as incoming:
            return WavInfo(
                incoming.getnchannels(),
                incoming.getsampwidth(),
                incoming.getframerate(),
                incoming.getnframes(),
            )
    except (wave.Error, EOFError):
        return None


def silent_wav(seconds: float, rate: int = 16000) -> bytes:
    """A mono 16-bit WAV of silence."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as outgoing:
        outgoing.setnchannels(1)
        outgoing.setsampwidth(2)
        outgoing.setframerate(rate)
        outgoing.writeframes(b"\x00\x00" * int(seconds * rate))
    return buffer.getvalue()


def pcm_samples(data: bytes) -> tuple[array, int]:
    """16-bit mono samples and the sample rate. The WAV must already be that shape."""
    info = wav_info(data)
    if info is None or info.channels != 1 or info.sampwidth != 2:
        raise ValueError("expected 16-bit mono wav")
    with wave.open(io.BytesIO(data), "rb") as incoming:
        samples = array("h")
        samples.frombytes(incoming.readframes(incoming.getnframes()))
    return samples, info.rate


def pack_wav(samples: array, rate: int) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as outgoing:
        outgoing.setnchannels(1)
        outgoing.setsampwidth(2)
        outgoing.setframerate(rate)
        outgoing.writeframes(samples.tobytes())
    return buffer.getvalue()


def split_wav(data: bytes, seconds: float = 25.0) -> list[bytes]:
    """Pieces of at most `seconds`, each a 16-bit mono WAV. A quiet gap in the last 2s wins."""
    samples, rate = pcm_samples(data)
    window = int(seconds * rate)
    if window <= 0 or len(samples) <= window:
        return [data]
    pieces: list[bytes] = []
    start = 0
    total = len(samples)
    while start < total:
        end = min(start + window, total)
        if end < total:
            end = _quiet_cut(samples, start, end, rate)
        if end <= start:
            end = min(start + window, total)
        pieces.append(pack_wav(samples[start:end], rate))
        start = end
    return pieces


def join_wavs(parts: list[bytes]) -> bytes:
    """One WAV. Later pieces are resampled when their rate does not match the first."""
    if not parts:
        return silent_wav(0.2)
    if len(parts) == 1:
        return parts[0]
    first = wav_info(parts[0])
    if first is None:
        raise RuntimeError("not a wav")
    frames: list[bytes] = []
    for part in parts:
        info = wav_info(part)
        if info is None:
            raise RuntimeError("not a wav")
        if (info.rate, info.channels, info.sampwidth) != (first.rate, 1, 2):
            part = ffmpeg(part, ["-ac", "1", "-ar", str(first.rate), "-c:a", "pcm_s16le"], ".wav")
        with wave.open(io.BytesIO(part), "rb") as incoming:
            frames.append(incoming.readframes(incoming.getnframes()))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as outgoing:
        outgoing.setnchannels(1)
        outgoing.setsampwidth(2)
        outgoing.setframerate(first.rate)
        outgoing.writeframes(b"".join(frames))
    return buffer.getvalue()


def to_stt_wav(data: bytes) -> bytes:
    """16 kHz mono 16-bit WAV, which is the rate speech-to-text expects."""
    info = wav_info(data)
    if info is not None and info.channels == 1 and info.sampwidth == 2 and info.rate == 16000:
        return data
    wav = ffmpeg(data, ["-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le"], ".wav")
    if wav_info(wav) is None:
        raise RuntimeError("ffmpeg failed")
    return wav


def wav_to_ogg(wav: bytes) -> bytes:
    """Ogg/Opus voice note: mono, 48 kHz, 24 kbit/s, VoIP application."""
    ogg = ffmpeg(
        wav,
        ["-ac", "1", "-ar", "48000", "-c:a", "libopus", "-b:a", "24k", "-application", "voip"],
        ".ogg",
    )
    if not ogg.startswith(b"OggS"):
        raise RuntimeError("ffmpeg failed")
    return ogg


def ffmpeg(source: bytes, output_args: list[str], suffix: str) -> bytes:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is not on PATH")
    with tempfile.TemporaryDirectory() as folder:
        src = Path(folder) / "in.bin"
        dst = Path(folder) / f"out{suffix}"
        src.write_bytes(source)
        proc = subprocess.run(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src), *output_args, str(dst)],
            capture_output=True,
            timeout=60,
            check=False,
        )
        if proc.returncode != 0 or not dst.is_file() or dst.stat().st_size == 0:
            raise RuntimeError("ffmpeg failed")
        return dst.read_bytes()


def _quiet_cut(samples: array, start: int, end: int, rate: int) -> int:
    """The quietest 20 ms frame in the last 2 seconds, when it is clearly quieter than the rest."""
    look = min(int(2 * rate), end - start)
    region = end - look
    frame = max(int(0.02 * rate), 1)
    best_at = end
    best: float | None = None
    energies: list[float] = []
    pos = region
    while pos + frame <= end:
        window = samples[pos : pos + frame]
        energy = sum(abs(sample) for sample in window) / frame
        energies.append(energy)
        if best is None or energy < best:
            best = energy
            best_at = pos
        pos += frame
    if not energies or best is None:
        return end
    mean = sum(energies) / len(energies)
    if mean > 0 and best <= mean * 0.5 and best_at > start:
        return best_at
    return end
