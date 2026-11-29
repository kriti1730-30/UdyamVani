"""Which of the six languages his first message gives away (canonical spec 3.2, auto-detect path).

Kriti, 29 Nov ("Only if certain"): skip the picker only when the language is certain:
Gujarati, Tamil or Telugu script, or a voice note whose language speech-to-text reports.
Devanagari (Hindi or Marathi) and Latin (English or Hinglish) get the picker.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable

# Unicode script name (the first word of a character's name) -> language. Only scripts that
# belong to exactly one of the six languages.
UNAMBIGUOUS_SCRIPTS = {"GUJARATI": "gu", "TAMIL": "ta", "TELUGU": "te"}


def script_language(text: str, languages: Iterable[str]) -> str | None:
    """The language whose script most letters are in, if that script is unambiguous."""
    counts: dict[str, int] = {}
    letters = 0
    for ch in text or "":
        if not (ch.isalpha() or unicodedata.category(ch).startswith("M")):
            continue
        letters += 1
        script = unicodedata.name(ch, "").split(" ", 1)[0]
        lang = UNAMBIGUOUS_SCRIPTS.get(script)
        if lang:
            counts[lang] = counts.get(lang, 0) + 1
    if not counts or not letters:
        return None
    lang, count = max(counts.items(), key=lambda item: item[1])
    allowed = set(languages)
    return lang if lang in allowed and count * 2 > letters else None


def detected_language(text: str, heard_language: str | None, languages: Iterable[str]) -> str | None:
    """The language to confirm with lang_autodetect_confirm, or None for the picker."""
    allowed = list(languages)
    if heard_language:
        code = heard_language.split("-", 1)[0].lower()
        if code in allowed:
            return code
    return script_language(text, allowed)
