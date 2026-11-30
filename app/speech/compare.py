"""Compare the speech-to-text providers on real voice notes (04, "Speech and understanding":
test 2-3 providers on 20 real noisy voice notes before choosing).

    python -m app.speech.compare D:\\voice-notes [--lang hi] [--providers sarvam,xai] [--csv out.csv]

Runs every provider that has a key in .env on every audio file in the folder (not in
subfolders), the same way the app does: the note is first converted to 16 kHz mono WAV.
Prints, per file and provider, the note length, the seconds the provider took, the language it
heard and the transcript. Keep the folder and any CSV outside the repository: they hold
personal speech.
"""

from __future__ import annotations

import argparse
import csv
import shutil
import statistics
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from app.config import Settings, get_settings
from app.speech import STT_PROVIDERS, wavtools
from app.speech.remote import SpeechProviderError

AUDIO_SUFFIXES = {".ogg", ".opus", ".oga", ".wav", ".mp3", ".m4a", ".mp4", ".aac", ".amr", ".webm", ".flac"}
REPO = Path(__file__).resolve().parents[2]


def configured(registry: Mapping[str, Callable[[Settings], Any]], settings: Settings,
               only: list[str] | None = None) -> dict[str, Any]:
    """Every registered provider that can run with the keys in .env (optionally only some)."""
    made = {}
    for name, factory in registry.items():
        if only and name not in only:
            continue
        provider = factory(settings)
        if provider is not None:
            made[name] = provider
    return made


def _ffmpeg(data: bytes, output_args: list[str]) -> bytes:
    binary = shutil.which("ffmpeg")
    if binary is None:
        raise SystemExit("ffmpeg is not on PATH")
    done = subprocess.run([binary, "-hide_banner", "-loglevel", "error", "-i", "pipe:0", *output_args, "pipe:1"],
                          input=data, capture_output=True, timeout=120, check=False)
    if done.returncode != 0 or not done.stdout:
        raise ValueError("ffmpeg could not read this audio")
    return done.stdout


def to_wav(data: bytes) -> bytes:
    """Any voice note as 16 kHz mono WAV, through app/speech/audio.py when it is there."""
    try:
        from app.speech import audio  # Lane 0's ffmpeg pipeline
    except ImportError:
        return _ffmpeg(data, ["-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "-f", "wav"])
    return audio.to_wav(data)


def _inside_repo(path: Path) -> bool:
    try:
        path.resolve().relative_to(REPO)
    except ValueError:
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("folder", type=Path, help="folder with the voice notes (outside the repository)")
    parser.add_argument("--lang", default=None, help="language hint (hi, en, gu, mr, ta, te); default: let the provider detect")
    parser.add_argument("--providers", default="", help="comma-separated, for example sarvam,xai; default: every provider with a key")
    parser.add_argument("--csv", type=Path, default=None, help="also write the results to this CSV file")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Indic scripts on a Windows console

    for path in (args.folder, args.csv):
        if path is not None and _inside_repo(path):
            print(f"{path} is inside the repository; keep voice notes and results outside it.")
            return 2
    if not args.folder.is_dir():
        print(f"{args.folder} is not a folder")
        return 2
    files = sorted(p for p in args.folder.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_SUFFIXES)
    if not files:
        print(f"No audio files in {args.folder}")
        return 2
    only = [n.strip().lower() for n in args.providers.split(",") if n.strip()] or None
    providers = configured(STT_PROVIDERS, get_settings(), only)
    if not providers:
        print("No speech-to-text provider has a key in .env (SARVAM_API_KEY, XAI_API_KEY).")
        return 2

    rows: list[dict[str, Any]] = []
    for path in files:
        try:
            wav = to_wav(path.read_bytes())
            length = wavtools.seconds(wav)
        except (ValueError, OSError) as error:
            print(f"\n{path.name}: cannot read ({error})")
            continue
        print(f"\n{path.name}  ({length:.1f} s of audio)")
        for name, provider in providers.items():
            if args.lang and args.lang not in getattr(provider, "languages", {args.lang}):
                print(f"  {name:<8} skipped: does not take {args.lang}")
                continue
            started = time.perf_counter()
            try:
                transcript = provider.transcribe(wav, args.lang)
            except SpeechProviderError as error:
                took = time.perf_counter() - started
                print(f"  {name:<8} {took:5.2f} s  error: {error}")
                rows.append({"file": path.name, "audio_s": round(length, 2), "provider": name,
                             "seconds": round(took, 2), "language": "", "confidence": "", "transcript": "", "error": str(error)})
                continue
            took = time.perf_counter() - started
            print(f"  {name:<8} {took:5.2f} s  [{transcript.language or '?'}, {transcript.confidence:.2f}]  {transcript.text}")
            rows.append({"file": path.name, "audio_s": round(length, 2), "provider": name, "seconds": round(took, 2),
                         "language": transcript.language or "", "confidence": round(transcript.confidence, 2),
                         "transcript": transcript.text, "error": ""})

    print("\nSummary (target from 04: under about 3 s for a 15 s note)")
    for name in providers:
        ok = [r for r in rows if r["provider"] == name and not r["error"]]
        failed = sum(1 for r in rows if r["provider"] == name and r["error"])
        if not ok:
            print(f"  {name:<8} no transcripts ({failed} errors)")
            continue
        per_15 = statistics.mean(r["seconds"] / max(r["audio_s"], 0.1) * 15 for r in ok)
        print(f"  {name:<8} {len(ok)} notes, mean {statistics.mean(r['seconds'] for r in ok):.2f} s, "
              f"max {max(r['seconds'] for r in ok):.2f} s, about {per_15:.2f} s per 15 s of audio, {failed} errors")

    if args.csv:
        with args.csv.open("w", newline="", encoding="utf-8-sig") as out:
            writer = csv.DictWriter(out, fieldnames=list(rows[0]) if rows else ["file"])
            writer.writeheader()
            writer.writerows(rows)
        print(f"\nWrote {args.csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
