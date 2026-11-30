"""Language-model understanding over any OpenAI-compatible chat API (xAI, OpenAI, a local server).

04, "Speech and understanding": the model gets the current step, the expected answers from
data/*.json and what he said, and returns only {answer_id, value, confidence}, or "unknown".
It never writes a reply. Kriti, 29 Nov: "LLM + title match": an exact id or title match from
the rules answers at once without a call; anything the model cannot settle (no key, a timeout,
an error, an answer that is not expected) falls back to the rules.

Settings (.env):
    NLU_PROVIDER=llm          (also accepted: openai, openai_compatible, xai)
    NLU_BASE_URL=https://api.x.ai/v1     the API root; /chat/completions is added
    NLU_MODEL=<model name>
    NLU_API_KEY=<key>         sent as "Authorization: Bearer <key>" (and as api-subscription-key
                              to Sarvam; with NLU_BASE_URL=https://api.sarvam.ai/v1 an empty
                              NLU_API_KEY takes SARVAM_API_KEY, see app/config.py)

Privacy (canonical spec 6.4): PAN, GSTIN, Aadhaar numbers, account and phone numbers and email
addresses are replaced with tokens such as <PAN_1> before the text leaves the process, and put
back only in the value returned. Personal names are not tokenised here: the understanding
interface does not receive his name (Lane D owns name tokenisation).
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import urlparse

import httpx2

from app.config import is_sarvam_url
from app.nlu.base import Match
from app.nlu.rules import RulesNLU

log = logging.getLogger("app.nlu")

TIMEOUT_SECONDS = 8.0

# Most specific first, so a PAN inside a GSTIN is tokenised as the GSTIN.
_PII = [
    ("GSTIN", re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b", re.IGNORECASE)),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.IGNORECASE)),
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("AADHAAR", re.compile(r"\b\d{4}[ -]\d{4}[ -]\d{4}\b")),
    ("PHONE", re.compile(r"(?<!\d)(?:\+?91[ -]?)?[6-9]\d{9}(?!\d)")),
    ("NUMBER", re.compile(r"(?<!\d)(?<!\d[,.])\d{9,18}(?!\d|[,.]\d)")),  # Aadhaar without spaces, account numbers
]

SYSTEM = (
    "You map what a small business owner said in a WhatsApp chat to one of the answers the current "
    "step expects. He may speak Hindi, English, Gujarati, Marathi, Tamil or Telugu, mixed, in any "
    "script, and the text may be a noisy voice transcript. Reply with JSON only: "
    '{"answer_id": "<one of the expected ids, or unknown>", "value": <null, or the amount in rupees as '
    'a number when an expected answer has kind amount, or a short string the answer needs>, '
    '"confidence": <0 to 1>}. Use "unknown" when he gives two different answers, a range of amounts, '
    "or nothing that fits. Never write a reply or advice. Tokens like <PAN_1> stand for hidden details."
)


_client: httpx2.Client | None = None


def _shared_client() -> httpx2.Client:
    """One connection pool for the process (get_nlu() runs on every turn)."""
    global _client
    if _client is None:
        _client = httpx2.Client(timeout=TIMEOUT_SECONDS)
    return _client


def tokenise(text: str) -> tuple[str, dict[str, str]]:
    """The text with personal identifiers replaced by tokens, and the tokens' original values."""
    found: dict[str, str] = {}
    counts: dict[str, int] = {}

    def replace(kind: str):
        def sub(match: re.Match[str]) -> str:
            counts[kind] = counts.get(kind, 0) + 1
            token = f"<{kind}_{counts[kind]}>"
            found[token] = match.group(0)
            return token

        return sub

    for kind, pattern in _PII:
        text = pattern.sub(replace(kind), text)
    return text, found


def _restore(value: Any, tokens: Mapping[str, str]) -> Any:
    if isinstance(value, str):
        for token, original in tokens.items():
            value = value.replace(token, original)
    return value


def _json_object(text: str) -> dict[str, Any] | None:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, count=1, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            data = json.loads(text[start : end + 1])
        except ValueError:
            return None
    return data if isinstance(data, dict) else None


class LLMNLU:
    def __init__(self, base_url: str, model: str, api_key: str, *, client: httpx2.Client | None = None,
                 fallback: Any = None) -> None:
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self.api_key = api_key
        self.client = client or _shared_client()
        self.fallback = fallback or RulesNLU()

    def _headers(self) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {self.api_key}"}
        if is_sarvam_url(self.url):
            headers["api-subscription-key"] = self.api_key  # Sarvam's own header for the same key
        return headers

    def match(self, step: str, expected: Sequence[Mapping[str, Any]], transcript: str, lang: str) -> Match | None:
        quick = self.fallback.match(step, expected, transcript, lang)
        if quick is not None and quick.confidence >= 1.0:
            return quick  # an exact id or title: no call needed
        if not transcript.strip():
            return None
        try:
            answer = self._ask(step, expected, transcript, lang)
        except (httpx2.HTTPError, ValueError, KeyError, IndexError, TypeError) as error:
            log.warning("understanding: %s failed (%s); using the rules", self.url, type(error).__name__)
            return quick
        return answer if answer is not None else quick

    def _ask(self, step: str, expected: Sequence[Mapping[str, Any]], transcript: str, lang: str) -> Match | None:
        said, tokens = tokenise(transcript)
        answers = [{k: v for k, v in a.items() if isinstance(v, (str, list))} for a in expected]
        payload = {
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": json.dumps(
                    {"step": step, "language": lang, "expected": answers, "said": said}, ensure_ascii=False)},
            ],
        }
        if is_sarvam_url(self.url):
            # Thinking is on by default and can spend the whole reply before the JSON.
            payload["reasoning_effort"] = None
            payload["max_tokens"] = 256
        response = self.client.post(self.url, json=payload, headers=self._headers())
        response.raise_for_status()
        message = response.json()["choices"][0]["message"]
        content = message.get("content") if isinstance(message, dict) else None
        data = _json_object(content or "")
        if data is None:
            raise ValueError("not JSON")
        answer_id = str(data.get("answer_id") or "unknown")
        ids = {str(a.get("id")): a for a in expected}
        if answer_id not in ids:
            return None  # "unknown", or an id the step does not expect
        value = _restore(data.get("value"), tokens)
        if ids[answer_id].get("kind") == "amount":
            value = _amount(value)
            if value is None:
                return Match(answer_id=answer_id, value=None, confidence=0.0)  # ask again for one number
        try:
            confidence = min(max(float(data.get("confidence", 0.5)), 0.0), 1.0)
        except (TypeError, ValueError):
            confidence = 0.5
        return Match(answer_id=answer_id, value=value, confidence=confidence)


def _sarvam(url: str) -> bool:
    return urlparse(url).hostname == "api.sarvam.ai"


def _amount(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        amount = int(round(float(str(value).replace(",", ""))))
    except ValueError:
        return None
    return amount if amount > 0 else None


def from_settings(settings: Any) -> LLMNLU | None:
    """The provider, or None (then the rules run) when NLU_BASE_URL, NLU_MODEL or NLU_API_KEY is missing."""
    base_url = getattr(settings, "nlu_base_url", "")
    if not (base_url and settings.nlu_model and settings.nlu_api_key):
        return None
    return LLMNLU(base_url, settings.nlu_model, settings.nlu_api_key)
