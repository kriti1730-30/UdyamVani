"""A real speech round trip with the keys in .env: text-to-speech -> WhatsApp voice note
(Ogg/Opus) -> WAV -> speech-to-text, for every configured provider.

    python -m app.speech.roundtrip [--lang hi] [--mode slow] [--message scam_guard_notice] [--out D:\\tmp]

The text is a message from data/messages.json in that language. For each text-to-speech
provider it prints the seconds taken and the voice-note size, then what each speech-to-text
provider heard back. --out (outside the repository) keeps the .ogg files to listen to.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from app.config import get_settings
from app.content import get_content
from app.speech import STT_PROVIDERS, TTS_PROVIDERS, tts_rate, wavtools
from app.speech.compare import _ffmpeg, _inside_repo, configured, to_wav
from app.speech.remote import SpeechProviderError

# The encoder settings from 04, "Outgoing WhatsApp messages".
OPUS_ARGS = ["-ac", "1", "-ar", "48000", "-c:a", "libopus", "-b:a", "24k", "-application", "voip", "-f", "ogg"]


def to_voice_note(wav: bytes) -> bytes:
    """The WAV as one WhatsApp voice note, through app/speech/audio.py when it is there."""
    try:
        from app.speech import audio  # Lane 0's ffmpeg pipeline
    except ImportError:
        return _ffmpeg(wav, OPUS_ARGS)
    return audio.to_voice_notes(wav)[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--lang", default="hi")
    parser.add_argument("--mode", default="normal", help="talking mode: quick, normal or slow")
    parser.add_argument("--message", default="scam_guard_notice", help="message id in data/messages.json")
    parser.add_argument("--out", type=Path, default=None, help="folder to keep the .ogg voice notes (outside the repository)")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.out is not None and _inside_repo(args.out):
        print(f"{args.out} is inside the repository; choose a folder outside it.")
        return 2

    settings = get_settings()
    text = get_content().message(args.message, args.lang).text
    rate = tts_rate(args.mode, settings)
    speakers = {n: p for n, p in configured(TTS_PROVIDERS, settings).items() if args.lang in p.languages}
    listeners = {n: p for n, p in configured(STT_PROVIDERS, settings).items() if args.lang in p.languages}
    if not speakers or not listeners:
        print(f"Need a key in .env for a provider that speaks {args.lang!r} (SARVAM_API_KEY, XAI_API_KEY).")
        return 2

    print(f"Text ({args.lang}, {args.message}, mode {args.mode} = speed {rate}):\n  {text}\n")
    failures = 0
    for speaker_name, speaker in speakers.items():
        started = time.perf_counter()
        try:
            wav = speaker.speak(text, args.lang, rate)
        except SpeechProviderError as error:
            print(f"TTS {speaker_name}: error: {error}")
            failures += 1
            continue
        took = time.perf_counter() - started
        note = to_voice_note(wav)
        print(f"TTS {speaker_name}: {took:.2f} s, {wavtools.seconds(wav):.1f} s of speech, voice note {len(note) // 1024} KB")
        if args.out:
            args.out.mkdir(parents=True, exist_ok=True)
            (args.out / f"roundtrip_{speaker_name}_{args.lang}.ogg").write_bytes(note)
        heard_wav = to_wav(note)  # as if he had forwarded it back to us
        for listener_name, listener in listeners.items():
            started = time.perf_counter()
            try:
                transcript = listener.transcribe(heard_wav, args.lang)
            except SpeechProviderError as error:
                print(f"  STT {listener_name}: error: {error}")
                failures += 1
                continue
            print(f"  STT {listener_name}: {time.perf_counter() - started:.2f} s "
                  f"[{transcript.language}, {transcript.confidence:.2f}]  {transcript.text}")
            if not transcript.text:
                failures += 1
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
