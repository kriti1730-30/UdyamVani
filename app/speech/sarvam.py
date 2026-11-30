"""Sarvam speech-to-text, text-to-speech and build-time translation.

The key is read from settings. It is never logged. A speech call that fails returns
silence or an empty transcript so a turn still finishes.

Models, checked against the docs on 30 Nov 2026:
    speech-to-text  saaras:v4, mode transcribe, POST /speech-to-text
    text-to-speech  bulbul:v4-flash, POST /text-to-speech, preprocessing on
    translation     sarvam-translate:v1, formal. mayura:v1 modern-colloquial
                    returned English for a Hindi sentence, so it is not the default.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from app.config import Settings
from app.speech.audio import join_wavs, silent_wav, split_wav, to_stt_wav, wav_info
from app.speech.base import Transcript

log = logging.getLogger("app.speech")

LANGS = {"hi": "hi-IN", "en": "en-IN", "gu": "gu-IN", "mr": "mr-IN", "ta": "ta-IN", "te": "te-IN"}
FROM_BCP = {code: short for short, code in LANGS.items()}

STT_MODEL = "saaras:v4"
TTS_MODEL = "bulbul:v4-flash"
TRANSLATE_MODEL = "sarvam-translate:v1"
CHAT_MODEL = "sarvam-105b"
TTS_RATE = 22050
TTS_LIMIT = 2400
TRANSLATE_LIMIT = 1800
CHUNK_SECONDS = 25

# Female personas where Bulbul v4 lists one. Tamil's list is gokul, aravind and vijay.
SPEAKERS = {
    "hi": "ritu_hi_customer",
    "en": "simran_en_customer",
    "gu": "pooja_gu_customer",
    "mr": "ishita_mr_conversational",
    "ta": "gokul_ta_narration",
    "te": "kavitha_te_conversation",
}

_CALL = {"max_retries": 1, "timeout_in_seconds": 25}
_TRANSLATE_CALL = {"max_retries": 2, "timeout_in_seconds": 40}
_SENTENCE = re.compile(r".+?(?:[।.?!]+|$)", re.DOTALL)
_KEEP = re.compile(
    r"https?://[^\s<>]+"
    r"|\{[A-Za-z0-9_]+\}"
    r"|\b(?:ITR|PAN|GST|OTP)\b"
    r"|UdyamVani"
    r"|उद्यमवाणी"
    r"|₹\s?\d+(?:[,.]\d+)*"
    r"|\d+(?:[,.]\d+)*"
)
_PLACEHOLDER = re.compile(r"\{[A-Za-z0-9_]+\}")


def bcp(lang: str | None) -> str:
    return LANGS.get((lang or "").strip().lower(), "unknown")


def our_code(language_code: str | None) -> str | None:
    if not language_code or language_code == "unknown":
        return None
    if language_code in FROM_BCP:
        return FROM_BCP[language_code]
    short = language_code.split("-", 1)[0].lower()
    return short if short in LANGS else None


def split_text(text: str, limit: int) -> list[str]:
    """Pieces under `limit`, broken on sentence ends when the text has them."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= limit:
        return [text]
    parts: list[str] = []
    current = ""
    for match in _SENTENCE.finditer(text):
        sentence = match.group(0).strip()
        if not sentence:
            continue
        while len(sentence) > limit:
            if current:
                parts.append(current)
                current = ""
            parts.append(sentence[:limit].rstrip())
            sentence = sentence[limit:].strip()
        if not sentence:
            continue
        if current and len(current) + 1 + len(sentence) > limit:
            parts.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip() if current else sentence
    if current:
        parts.append(current)
    return parts or [text[:limit]]


def protect(text: str) -> tuple[str, list[str]]:
    """Swap placeholders, URLs, fixed terms and numbers for tokens the translator must keep."""
    found: list[str] = []

    def sub(match: re.Match[str]) -> str:
        found.append(match.group(0))
        return f"[[PH{len(found) - 1}]]"

    return _KEEP.sub(sub, text), found


def restore(text: str, found: list[str]) -> str:
    for index, original in enumerate(found):
        text = re.sub(rf"\[+\s*PH\s*{index}\s*\]+", lambda _match, value=original: value, text)
    return text


def cut_words(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    clipped = text[:limit]
    boundary = clipped[-1:].isspace() or text[limit : limit + 1].isspace()
    if boundary:
        return clipped.rstrip()
    space = max(clipped.rfind(" "), clipped.rfind("\u00a0"))
    if space >= max(limit // 2, 1):
        return clipped[:space].rstrip()
    return clipped.rstrip()


def _status(error: BaseException) -> str:
    code = getattr(error, "status_code", None)
    return str(code) if code else type(error).__name__


def _model(settings: Settings, name: str, default: str) -> str:
    value = getattr(settings, name, "") or ""
    return value.strip() or default


def _key(settings: Settings, field: str) -> str:
    return (getattr(settings, field, "") or "") or settings.sarvam_api_key


def _open(key: str, client: Any) -> Any:
    if client is not None:
        return client
    from sarvamai import SarvamAI

    return SarvamAI(api_subscription_key=key, timeout=30)


class SarvamSTT:
    def __init__(self, api_key: str, model: str = STT_MODEL, client: Any = None) -> None:
        self.model = model
        self.client = _open(api_key, client)

    def transcribe(self, wav: bytes, lang_hint: str | None = None) -> Transcript:
        started = time.perf_counter()
        try:
            if not wav:
                return Transcript(text="", language=None, confidence=0.0)
            pieces = split_wav(to_stt_wav(wav), CHUNK_SECONDS)
            texts: list[str] = []
            language = our_code(bcp(lang_hint)) if lang_hint else None
            scores: list[float] = []
            for piece in pieces:
                response = self.client.speech_to_text.transcribe(
                    file=("note.wav", piece, "audio/wav"),
                    model=self.model,
                    mode="transcribe",
                    language_code=bcp(lang_hint),
                    request_options=_CALL,
                )
                texts.append((response.transcript or "").strip())
                heard = our_code(response.language_code)
                if heard:
                    language = heard
                if response.language_probability is not None:
                    scores.append(float(response.language_probability))
            text = " ".join(part for part in texts if part)
            if not text:
                confidence = 0.0
            elif scores:
                confidence = min(max(sum(scores) / len(scores), 0.0), 1.0)
            else:
                confidence = 0.9
            log.info(
                "stt ok ms=%d chunks=%d lang=%s",
                _ms(started),
                len(pieces),
                language or "",
            )
            return Transcript(text=text, language=language, confidence=confidence)
        except Exception as error:
            log.warning("stt failed ms=%d (%s)", _ms(started), _status(error))
            return Transcript(text="", language=None, confidence=0.0)


class SarvamTTS:
    def __init__(
        self,
        api_key: str,
        *,
        model: str = TTS_MODEL,
        speakers: dict[str, str] | None = None,
        files_dir: str | Path = "./files",
        client: Any = None,
    ) -> None:
        self.model = model
        self.speakers = {**SPEAKERS, **(speakers or {})}
        self.cache = Path(files_dir) / "tts_cache"
        self.client = _open(api_key, client)

    def speak(self, text: str, lang: str, rate: float = 1.0) -> bytes:
        started = time.perf_counter()
        voice = self.speakers.get(lang) or SPEAKERS["hi"]
        pace = min(max(float(rate or 1.0), 0.5), 2.0)
        digest = hashlib.sha256(
            json.dumps([text, lang, pace, voice, self.model], ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        path = self.cache / f"{digest}.wav"
        try:
            if path.is_file():
                log.info("tts cache ms=%d", _ms(started))
                return path.read_bytes()
            pieces = split_text(text, TTS_LIMIT) or [""]
            wavs = [self._convert(piece, lang, voice, pace) for piece in pieces if piece]
            audio = join_wavs(wavs) if wavs else silent_wav(0.2, TTS_RATE)
            self.cache.mkdir(parents=True, exist_ok=True)
            path.write_bytes(audio)
            log.info("tts ok ms=%d parts=%d", _ms(started), len(wavs))
            return audio
        except Exception as error:
            log.warning("tts failed ms=%d (%s)", _ms(started), _status(error))
            return silent_wav(0.2, TTS_RATE)

    def _convert(self, text: str, lang: str, voice: str, pace: float) -> bytes:
        response = self.client.text_to_speech.convert(
            text=text,
            language_code=LANGS.get(lang, "hi-IN"),
            model=self.model,
            speaker=voice,
            pace=pace,
            speech_sample_rate=TTS_RATE,
            output_audio_codec="wav",
            enable_preprocessing=True,
            request_options=_CALL,
        )
        return join_wavs([base64.b64decode(part) for part in response.audios])


class Limits:
    def __init__(self, body: int = 1024, button: int = 20, list_button: int = 20, row: int = 24, desc: int = 72):
        self.body = body
        self.button = button
        self.list_button = list_button
        self.row = row
        self.desc = desc


def limits_from_rules(rules: dict[str, Any]) -> Limits:
    ui = rules.get("whatsapp_limits") or {}
    return Limits(
        body=int(ui.get("body_text_max_chars", 1024)),
        button=int(ui.get("button_title_max_chars", 20)),
        list_button=int(ui.get("list_button_text_max_chars", 20)),
        row=int(ui.get("list_row_title_max_chars", 24)),
        desc=int(ui.get("list_row_description_max_chars", 72)),
    )


class _Job:
    def __init__(self, holder: dict[str, Any], key: str, text: str, source: str, limit: int, where: str) -> None:
        self.holder = holder
        self.key = key
        self.text = text
        self.source = source  # hi-IN or en-IN
        self.limit = limit
        self.where = where


class SarvamTranslator:
    """Build-time only. Nothing in a request calls build()."""

    def __init__(
        self,
        api_key: str,
        *,
        model: str = TRANSLATE_MODEL,
        files_dir: str | Path = "./files",
        limits: Limits | None = None,
        workers: int = 4,
        client: Any = None,
        pace_seconds: float = 0.0,
        retry_kept_source: bool = False,
    ) -> None:
        self.model = model
        self.cache = Path(files_dir) / "translate_cache"
        self.limits = limits or Limits()
        self.workers = max(1, workers)
        self.pace_seconds = pace_seconds
        self.retry_kept_source = retry_kept_source
        self.client = _open(api_key, client)
        self.flagged: list[dict[str, Any]] = []
        self.stopped = False
        self._not_before = 0.0
        self._lock = threading.Lock()

    def build(self, messages: dict[str, Any], lang: str) -> dict[str, Any]:
        jobs: list[_Job] = []
        built: dict[str, Any] = {}
        for message_id, entry in messages.items():
            if not isinstance(message_id, str) or message_id.startswith("_") or not isinstance(entry, dict):
                continue
            item: dict[str, Any] = {}
            built[message_id] = item
            self._queue(jobs, item, lang, entry, self.limits.body, f"{message_id} text")
            if "buttons" in entry:
                item["buttons"] = []
                for button in entry.get("buttons") or []:
                    if not isinstance(button, dict) or "id" not in button:
                        continue
                    translated = {"id": button["id"]}
                    item["buttons"].append(translated)
                    self._queue(jobs, translated, lang, button, self.limits.button, f"{message_id} button {button['id']}")
            if isinstance(entry.get("list"), dict):
                menu = entry["list"]
                button = menu.get("button") if isinstance(menu.get("button"), dict) else {}
                button_out: dict[str, Any] = {}
                rows_out: list[dict[str, Any]] = []
                item["list"] = {"button": button_out, "rows": rows_out}
                self._queue(jobs, button_out, lang, button, self.limits.list_button, f"{message_id} list button")
                for row in menu.get("rows") or []:
                    if not isinstance(row, dict) or "id" not in row:
                        continue
                    row_out = {"id": row["id"]}
                    rows_out.append(row_out)
                    self._queue(jobs, row_out, lang, row, self.limits.row, f"{message_id} row {row['id']}")
                    self._queue_desc(jobs, row_out, lang, row, f"{message_id} row {row['id']} description")
        if jobs:
            log.info("translate lang=%s strings=%d", lang, len(jobs))
            with ThreadPoolExecutor(max_workers=self.workers) as pool:
                list(pool.map(self._run, jobs))
        return built

    def _queue(self, jobs: list[_Job], holder: dict[str, Any], lang: str, source: dict[str, Any], limit: int, where: str) -> None:
        existing = source.get(lang)
        if isinstance(existing, str) and existing.strip():
            holder[lang] = self._fit(existing, lang, limit, where)
            return
        hindi = source.get("hi") if isinstance(source.get("hi"), str) else ""
        english = source.get("en") if isinstance(source.get("en"), str) else ""
        if hindi.strip():
            jobs.append(_Job(holder, lang, hindi, "hi-IN", limit, where))
        elif english.strip():
            jobs.append(_Job(holder, lang, english, "en-IN", limit, where))
        else:
            holder[lang] = ""

    def _queue_desc(self, jobs: list[_Job], holder: dict[str, Any], lang: str, row: dict[str, Any], where: str) -> None:
        key = f"{lang}_desc"
        existing = row.get(key)
        if isinstance(existing, str) and existing.strip():
            holder[key] = self._fit(existing, lang, self.limits.desc, where)
            return
        hindi = row.get("hi_desc") if isinstance(row.get("hi_desc"), str) else ""
        english = row.get("en_desc") if isinstance(row.get("en_desc"), str) else ""
        if hindi.strip():
            jobs.append(_Job(holder, key, hindi, "hi-IN", self.limits.desc, where))
        elif english.strip():
            jobs.append(_Job(holder, key, english, "en-IN", self.limits.desc, where))

    def _run(self, job: _Job) -> None:
        if self.stopped:
            cached = self._read_cache(job)
            if cached is not None:
                job.holder[job.key] = cached
            else:
                self._flag(job.where, job.key[:2], "not translated; stopped after the account ran out of credits", job.text)
            return
        try:
            job.holder[job.key] = self._translate_one(job)
        except Exception as error:
            # Leave the key unset. The loader then uses Hindi, and a later run can try again.
            # A 402 means the account is out of credits; do not store the Hindi source as a translation.
            status = _status(error)
            log.warning("translate failed (%s)", status)
            if status == "402":
                self.stopped = True
            self._flag(job.where, job.key[:2], f"not translated; the call failed ({status})", job.text)

    def _translate_one(self, job: _Job) -> str:
        stored = self._load_cache(job)
        cached = None if stored is None else stored.get("text")
        if cached is not None and not (self.retry_kept_source and cached == job.text):
            for item in stored.get("flags") or []:
                self._flag(
                    item.get("where", job.where),
                    item.get("lang", job.key[:2]),
                    item.get("reason", "cached"),
                    item.get("text", ""),
                )
            return cached
        protected, tokens = protect(job.text)
        pieces = []
        for piece in split_text(protected, TRANSLATE_LIMIT):
            self._pace()
            response = self.client.text.translate(
                input=piece,
                source_language_code=job.source,
                target_language_code=LANGS[job.key[:2]] if job.key[:2] in LANGS else bcp(job.key),
                model=self.model,
                mode="formal",
                numerals_format="international",
                request_options=_TRANSLATE_CALL,
            )
            pieces.append(response.translated_text or "")
        restored = restore(" ".join(pieces), tokens)
        if not _kept(job.text, tokens, restored):
            self._flag(job.where, job.key[:2], "kept the source; a placeholder or number was lost", job.text)
            self._write_cache(job, job.text)
            return job.text
        fitted = self._fit(restored, job.key[:2], job.limit, job.where)
        self._write_cache(job, fitted)
        return fitted

    def _fit(self, text: str, lang: str, limit: int, where: str) -> str:
        if len(text) <= limit:
            return text
        shorter = self._shorter(text, lang, limit)
        if shorter and len(shorter) <= limit and _kept(text, [], shorter):
            self._flag(where, lang, f"shortened to {len(shorter)} characters", shorter)
            return shorter
        cut = cut_words(text, limit)
        if " " not in text[:limit]:
            reason = "cut at the character limit; there was no word boundary"
        else:
            reason = "cut at a word boundary"
        self._flag(where, lang, reason, cut)
        return cut

    def _pace(self) -> None:
        """Space paid calls so a burst does not turn into rate-limit retries."""
        if self.pace_seconds <= 0:
            return
        with self._lock:
            now = time.monotonic()
            wait = self._not_before - now
            self._not_before = max(now, self._not_before) + self.pace_seconds
        if wait > 0:
            time.sleep(wait)

    def _shorter(self, text: str, lang: str, limit: int) -> str:
        try:
            self._pace()
            response = self.client.chat.completions(
                model=CHAT_MODEL,
                temperature=0,
                max_tokens=128,
                reasoning_effort=None,
                messages=[{
                    "role": "user",
                    "content": (
                        f"Rewrite this text in {limit} characters or fewer. Keep the same language. "
                        "Keep every {placeholder}, rupee amount, and the words ITR, PAN, GST and OTP exactly. "
                        "Reply with the text only.\n\n"
                        + text
                    ),
                }],
                request_options=_TRANSLATE_CALL,
            )
            return (response.choices[0].message.content or "").strip()
        except Exception as error:
            log.warning("shorten failed (%s)", _status(error))
            return ""

    def _flag(self, where: str, lang: str, reason: str, text: str = "") -> None:
        with self._lock:
            self.flagged.append({"where": where, "lang": lang, "reason": reason, "text": text})

    def _cache_path(self, job: _Job) -> Path:
        digest = hashlib.sha256(
            json.dumps([job.text, job.source, job.key, job.limit, self.model], ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        return self.cache / f"{digest}.json"

    def _load_cache(self, job: _Job) -> dict[str, Any] | None:
        path = self._cache_path(job)
        if not path.is_file():
            return None
        try:
            stored = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return stored if isinstance(stored, dict) else None

    def _read_cache(self, job: _Job) -> str | None:
        stored = self._load_cache(job)
        if stored is None:
            return None
        for item in stored.get("flags") or []:
            self._flag(
                item.get("where", job.where),
                item.get("lang", job.key[:2]),
                item.get("reason", "cached"),
                item.get("text", ""),
            )
        return stored.get("text")

    def _write_cache(self, job: _Job, text: str) -> None:
        path = self._cache_path(job)
        with self._lock:
            flags = [
                item for item in self.flagged
                if item["where"] == job.where and item["lang"] == job.key[:2]
            ]
        try:
            self.cache.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"text": text, "flags": flags}, ensure_ascii=False), encoding="utf-8")
        except OSError:
            log.warning("translate cache was not written")


def _kept(source: str, tokens: list[str], restored: str) -> bool:
    if set(_PLACEHOLDER.findall(source)) != set(_PLACEHOLDER.findall(restored)):
        return False
    return all(token in restored for token in tokens)


def _ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def _speakers(settings: Settings) -> dict[str, str]:
    chosen = {}
    for lang, default in SPEAKERS.items():
        override = getattr(settings, f"sarvam_tts_speaker_{lang}", "") or ""
        chosen[lang] = override.strip() or default
    return chosen


def sarvam_stt(settings: Settings) -> SarvamSTT | None:
    key = _key(settings, "stt_api_key")
    if not key:
        return None
    return SarvamSTT(key, _model(settings, "sarvam_stt_model", STT_MODEL))


def sarvam_tts(settings: Settings) -> SarvamTTS | None:
    key = _key(settings, "tts_api_key")
    if not key:
        return None
    return SarvamTTS(
        key,
        model=_model(settings, "sarvam_tts_model", TTS_MODEL),
        speakers=_speakers(settings),
        files_dir=settings.files_dir,
    )


def sarvam_translator(settings: Settings) -> SarvamTranslator | None:
    key = _key(settings, "translate_api_key")
    if not key:
        return None
    return SarvamTranslator(
        key,
        model=_model(settings, "sarvam_translate_model", TRANSLATE_MODEL),
        files_dir=settings.files_dir,
    )
