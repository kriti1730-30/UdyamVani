"""Amounts he says or types, and amounts spoken back (canonical spec 9.1).

    parse_amount("1,50,000", "hi")        -> Amount(value=150000, status="ok")
    parse_amount("दो लाख", "hi")           -> needs the scale table (see below)
    format_inr(150000)                    -> "₹1,50,000"     (text bubbles: digits)
    amount_words(150000, "hi")            -> spoken words, or None without the scale table

Everything language-specific comes from data/number_words.json (rules.speech.number_words_tables):

    words        {"<lang>": [1..99 words]}                     present today
    scales       {"<lang>": {"<word>": 100 | 1000 | 100000 | 10000000}}
    fractions    {"<lang>": {"<word>": {"value": 1.5} | {"add": 0.25}}}
    romanized    {"<lang>": [1..99 words in Latin script]}      for typed or transcribed Hinglish
    range_words  {"<lang>": ["se", "ya", ...]}                  "teen se chaar lakh" -> ask one number
    spoken_scales {"<lang>": {"100": "...", "1000": "...", "100000": "...", "10000000": "..."}}
    currency     {"<lang>": "rupaye"}

Only `words` exists in the file today; the other tables are requested from Lane L. Until they
arrive, digits (Latin and native), Indian or Western grouping, and the native 1-99 words parse,
and amount_words() returns None so callers keep digits. Nothing here is hard-coded per language
except Unicode's own digit values.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

# Indian 1,50,000.00 or Western 150,000.00; anything else with commas is rejected, not guessed.
_INDIAN = re.compile(r"^\d{1,2}(,\d{2})*,\d{3}(\.\d+)?$")
_WESTERN = re.compile(r"^\d{1,3}(,\d{3})+(\.\d+)?$")
_PLAIN = re.compile(r"^\d+(\.\d+)?$")
_DASHES = "-–"


@dataclass(frozen=True)
class Amount:
    value: int | None
    status: str  # ok, none (no number heard), ambiguous (two numbers), range, invalid (bad grouping)


def native_digits_to_ascii(text: str) -> str:
    """०-९, ૦-૯, ௦-௯, ౦-౯ and every other Unicode decimal digit become 0-9."""
    return "".join(str(unicodedata.digit(ch)) if unicodedata.category(ch) == "Nd" else ch for ch in text)


def _norm(word: str) -> str:
    return unicodedata.normalize("NFC", word.casefold().strip())


@dataclass
class Tables:
    """The number tables for parsing, merged across every language (mixed speech is normal)."""

    numbers: dict[str, int]
    scales: dict[str, int]
    fractions: dict[str, Mapping[str, float]]
    range_words: set[str]

    @classmethod
    def from_data(cls, data: Mapping[str, Any]) -> Tables:
        numbers: dict[str, int] = {}
        for key in ("words", "romanized"):
            for words in (data.get(key) or {}).values():
                for index, word in enumerate(words, start=1):
                    numbers[_norm(word)] = index
                    if "-" in word:  # "twenty-one" is also heard as "twenty one"; handled by pairing
                        numbers[_norm(word.replace("-", ""))] = index
        scales = {_norm(w): int(v) for table in (data.get("scales") or {}).values() for w, v in table.items()}
        fractions = {_norm(w): v for table in (data.get("fractions") or {}).values() for w, v in table.items()}
        range_words = {_norm(w) for words in (data.get("range_words") or {}).values() for w in words}
        return cls(numbers=numbers, scales=scales, fractions=fractions, range_words=range_words)


def _tokens(text: str) -> list[str]:
    """Words, keeping Indic vowel signs, digit groups with , and ., and dashes as their own token."""
    spaced = []
    for ch in text:
        if ch in _DASHES:
            spaced.append(f" {ch} ")
        elif ch in ",." or not unicodedata.category(ch)[0] in "PSZ":
            spaced.append(ch)
        else:
            spaced.append(" ")
    return [w.strip(",.") or w for w in "".join(spaced).split() if w.strip(",.")]


def _tables(tables: Tables | Mapping[str, Any] | None) -> Tables:
    if isinstance(tables, Tables):
        return tables
    if tables is None:
        from app.content import get_content

        tables = get_content().file("number_words")
    return Tables.from_data(tables)


def _number(token: str) -> float | None:
    """A digit token: 150000, 1.5, 1,50,000 or 150,000. None if it is not a number; raises on bad grouping."""
    token = token.strip(".")
    if not token or not token[0].isdigit():
        return None
    if "," in token:
        if not (_INDIAN.match(token) or _WESTERN.match(token)):
            raise ValueError(token)
        token = token.replace(",", "")
    if not _PLAIN.match(token):
        return None
    return float(token)


def parse_amount(text: str, lang: str | None = None, tables: Tables | Mapping[str, Any] | None = None) -> Amount:
    """The one amount in rupees in what he said, read with the Indian system.

    Scales must come down (crore, lakh, hazaar, sau); a scale that does not come down starts a
    second number, which is "ambiguous". Two numbers with a range word or a dash between them,
    or two bare numbers in a row ("teen chaar lakh"), are a "range": ask him for one number.
    """
    t = _tables(tables)
    words = [_norm(w) for w in _tokens(native_digits_to_ascii(text or ""))]

    total = 0.0  # finished part, above the current scale
    current: float | None = None  # the number waiting for a scale
    pending: Mapping[str, float] | None = None  # a fraction word waiting for its number
    last_scale: int | None = None
    numbers_seen = 0
    previous_was_number = False
    range_marker = False

    def close_number() -> None:
        nonlocal total, current
        if current is not None:
            total += current
            current = None

    for word in words:
        if word in _DASHES or word in t.range_words:
            range_marker = previous_was_number or range_marker
            previous_was_number = False
            continue
        try:
            value = _number(word)
        except ValueError:
            return Amount(None, "invalid")
        if value is None and word in t.numbers:
            value = float(t.numbers[word])
        if value is not None:
            if pending is not None:
                value = value + pending.get("add", 0.0)
                pending = None
            if previous_was_number and current is not None:
                if current >= 20 and current % 10 == 0 and value < 10 and current < 100:
                    current += value  # "twenty five"
                    continue
                return Amount(None, "range")
            if range_marker:
                return Amount(None, "range")
            if current is not None:
                close_number()
            current = value
            numbers_seen += 1
            previous_was_number = True
            continue
        if word in t.fractions:
            fraction = t.fractions[word]
            if "value" in fraction:
                if current is not None and previous_was_number:
                    return Amount(None, "range")
                current = float(fraction["value"])
                numbers_seen += 1
                previous_was_number = True
            else:
                pending = fraction
            continue
        if word in t.scales:
            scale = t.scales[word]
            if last_scale is not None and scale >= last_scale:
                return Amount(None, "ambiguous")
            if current is None:
                current = 1.0 + (pending.get("add", 0.0) if pending else 0.0)
                pending = None
                numbers_seen += 1
            total += current * scale
            current = None
            last_scale = scale
            previous_was_number = False
            continue
        previous_was_number = False  # any other word: "chahiye", "rupaye", "loan"

    if range_marker and numbers_seen > 1:
        return Amount(None, "range")
    if numbers_seen == 0:
        return Amount(None, "none")
    if current is not None:
        if last_scale is not None and current >= last_scale:
            return Amount(None, "ambiguous")  # "do lakh 300000"
        total += current
    if total <= 0:
        return Amount(None, "none")
    return Amount(int(round(total)), "ok")


def format_inr(amount: int) -> str:
    """₹ with Indian grouping: 150000 -> "₹1,50,000"."""
    digits = str(int(amount))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ",".join(groups + [tail])
    return f"₹{digits}"


def amount_words(amount: int, lang: str, data: Mapping[str, Any] | None = None) -> str | None:
    """The amount in Indian-system words in `lang`, ending with the currency word.

    Uses words (1-99) plus spoken_scales and currency for `lang`. Returns None when a table is
    missing, so the caller keeps the digits (and the text-to-speech provider reads them).
    """
    if data is None:
        from app.content import get_content

        data = get_content().file("number_words")
    ones = (data.get("words") or {}).get(lang)
    spoken = (data.get("spoken_scales") or {}).get(lang)
    currency = (data.get("currency") or {}).get(lang)
    if not ones or not spoken or not currency:
        return None
    amount = int(amount)
    if amount <= 0:
        return None
    parts: list[str] = []
    for scale in (10000000, 100000, 1000, 100):
        name = spoken.get(str(scale))
        if name is None:
            return None
        count, amount = divmod(amount, scale)
        if count:
            if count > 99:  # above 99 crore: say the crores in words recursively
                inner = amount_words(count, lang, {**data, "currency": {lang: ""}})
                if inner is None:
                    return None
                parts.append(inner.strip())
            else:
                parts.append(ones[count - 1])
            parts.append(name)
    if amount:
        parts.append(ones[amount - 1])
    parts.append(currency)
    return " ".join(p for p in parts if p)
