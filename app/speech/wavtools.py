"""Small WAV helpers for the speech providers (Python's wave module, no ffmpeg).

ffmpeg conversion to and from WhatsApp voice notes stays in app/speech/audio.py.
"""

from __future__ import annotations

import io
import math
import re
import wave


class WavError(ValueError):
    """The bytes are not a PCM WAV file."""


def _open(wav: bytes) -> tuple[wave._wave_params, bytes]:
    try:
        with wave.open(io.BytesIO(wav), "rb") as reader:
            return reader.getparams(), reader.readframes(reader.getnframes())
    except (wave.Error, EOFError) as error:
        raise WavError(str(error)) from None


def _write(channels: int, width: int, rate: int, frames: bytes) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(channels)
        out.setsampwidth(width)
        out.setframerate(rate)
        out.writeframes(frames)
    return buffer.getvalue()


def seconds(wav: bytes) -> float:
    params, _ = _open(wav)
    return params.nframes / float(params.framerate)


def split(wav: bytes, max_seconds: float) -> list[bytes]:
    """The WAV cut into equal parts of at most max_seconds each."""
    params, frames = _open(wav)
    frame_bytes = params.nchannels * params.sampwidth
    total = len(frames) // frame_bytes
    limit = int(max_seconds * params.framerate)
    if total <= limit:
        return [wav]
    parts = math.ceil(total / limit)
    step = math.ceil(total / parts)
    return [
        _write(params.nchannels, params.sampwidth, params.framerate, frames[i * step * frame_bytes : (i + 1) * step * frame_bytes])
        for i in range(parts)
    ]


def join(wavs: list[bytes]) -> bytes:
    """One WAV from several with the same format, one after the other."""
    if not wavs:
        raise WavError("nothing to join")
    opened = [_open(w) for w in wavs]
    first = opened[0][0]
    for params, _ in opened[1:]:
        if (params.nchannels, params.sampwidth, params.framerate) != (first.nchannels, first.sampwidth, first.framerate):
            raise WavError("the parts have different formats")
    return _write(first.nchannels, first.sampwidth, first.framerate, b"".join(frames for _, frames in opened))


def from_pcm(pcm: bytes, rate: int, channels: int = 1, width: int = 2) -> bytes:
    """Raw signed 16-bit little-endian PCM as a WAV file."""
    usable = len(pcm) - len(pcm) % (channels * width)
    return _write(channels, width, rate, pcm[:usable])


_SENTENCE_END = re.compile(r"(?<=[.!?।॥\n])\s+")


def split_text(text: str, max_chars: int) -> list[str]:
    """The text in pieces of at most max_chars, cut after sentences where possible, else at spaces."""
    text = text.strip()
    if len(text) <= max_chars:
        return [text] if text else []
    pieces: list[str] = []
    current = ""
    for sentence in _SENTENCE_END.split(text):
        for word_piece in _fit(sentence, max_chars):
            candidate = f"{current} {word_piece}".strip() if current else word_piece
            if len(candidate) <= max_chars:
                current = candidate
            else:
                pieces.append(current)
                current = word_piece
    if current:
        pieces.append(current)
    return pieces


def _fit(sentence: str, max_chars: int) -> list[str]:
    """A sentence longer than max_chars, cut at spaces (or hard, for one very long word)."""
    if len(sentence) <= max_chars:
        return [sentence]
    out: list[str] = []
    current = ""
    for word in sentence.split():
        while len(word) > max_chars:
            if current:
                out.append(current)
                current = ""
            out.append(word[:max_chars])
            word = word[max_chars:]
        candidate = f"{current} {word}".strip()
        if len(candidate) <= max_chars:
            current = candidate
        else:
            out.append(current)
            current = word
    if current:
        out.append(current)
    return out
