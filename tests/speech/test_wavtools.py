import pytest

from app.speech import wavtools
from app.speech.mock import silent_wav


def test_split_keeps_every_frame_and_each_part_short():
    parts = wavtools.split(silent_wav(61.0), 29.0)
    assert len(parts) == 3
    assert all(wavtools.seconds(p) <= 29.0 for p in parts)
    assert sum(wavtools.seconds(p) for p in parts) == pytest.approx(61.0, abs=0.001)


def test_join_and_pcm():
    joined = wavtools.join([silent_wav(0.5), silent_wav(0.25)])
    assert wavtools.seconds(joined) == pytest.approx(0.75)
    with pytest.raises(wavtools.WavError):
        wavtools.join([silent_wav(0.1, rate=16000), silent_wav(0.1, rate=24000)])
    assert wavtools.seconds(wavtools.from_pcm(b"\x00\x00" * 24000 + b"\x01", 24000)) == pytest.approx(1.0)


def test_not_a_wav():
    with pytest.raises(wavtools.WavError):
        wavtools.seconds(b"OggS....")


def test_split_text_keeps_all_words_within_the_limit():
    text = "पहला वाक्य। दूसरा वाक्य है? " + "शब्द " * 50 + "x" * 30
    pieces = wavtools.split_text(text, 25)
    assert all(len(p) <= 25 for p in pieces)
    assert "".join(pieces).replace(" ", "") == text.replace(" ", "")
    assert wavtools.split_text("  छोटा  ", 25) == ["छोटा"]
    assert wavtools.split_text("   ", 25) == []
