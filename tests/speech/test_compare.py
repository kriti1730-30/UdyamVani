import csv

from app.speech import STT_PROVIDERS, compare
from app.speech.base import Transcript
from app.speech.mock import silent_wav
from app.speech.remote import SpeechProviderError


class Fake:
    def __init__(self, name, languages, fail=False):
        self.name, self.languages, self.fail = name, languages, fail

    def transcribe(self, wav, lang_hint=None):
        if self.fail:
            raise SpeechProviderError(self.name, "down", 503)
        return Transcript(text=f"{self.name} सुना", language=lang_hint or "hi", confidence=0.9)


def setup(monkeypatch, tmp_path):
    monkeypatch.setattr(compare, "to_wav", lambda data: data)  # no ffmpeg needed in tests
    for name in list(STT_PROVIDERS):
        monkeypatch.delitem(STT_PROVIDERS, name)
    monkeypatch.setitem(STT_PROVIDERS, "good", lambda s: Fake("good", {"hi", "gu"}))
    monkeypatch.setitem(STT_PROVIDERS, "hindi", lambda s: Fake("hindi", {"hi"}))
    monkeypatch.setitem(STT_PROVIDERS, "broken", lambda s: Fake("broken", {"hi"}, fail=True))
    monkeypatch.setitem(STT_PROVIDERS, "nokey", lambda s: None)
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "a.wav").write_bytes(silent_wav(1.5))
    (notes / "b.ogg").write_bytes(silent_wav(0.5))
    (notes / "readme.txt").write_text("not audio")
    return notes


def test_prints_transcript_and_seconds_per_file_and_provider(monkeypatch, tmp_path, capsys):
    notes = setup(monkeypatch, tmp_path)
    out_csv = tmp_path / "out.csv"
    assert compare.main([str(notes), "--lang", "gu", "--csv", str(out_csv)]) == 0
    printed = capsys.readouterr().out
    assert "a.wav  (1.5 s of audio)" in printed and "b.ogg" in printed and "readme" not in printed
    assert "good सुना" in printed
    assert "hindi    skipped: does not take gu" in printed
    assert "nokey" not in printed

    rows = list(csv.DictReader(out_csv.open(encoding="utf-8-sig")))
    assert [(r["file"], r["provider"]) for r in rows] == [("a.wav", "good"), ("b.ogg", "good")]
    assert all(float(r["seconds"]) >= 0 for r in rows)


def test_errors_are_shown_and_counted(monkeypatch, tmp_path, capsys):
    notes = setup(monkeypatch, tmp_path)
    assert compare.main([str(notes), "--providers", "broken,hindi"]) == 0
    printed = capsys.readouterr().out
    assert "error: broken: down (HTTP 503)" in printed
    assert "broken   no transcripts (2 errors)" in printed
    assert "hindi    2 notes" in printed


def test_refuses_a_folder_inside_the_repository(capsys):
    assert compare.main([str(compare.REPO / "fixtures")]) == 2
    assert "inside the repository" in capsys.readouterr().out
