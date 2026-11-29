"""MOCK understanding, a simulation for tests and for running without keys.

It matches only when he says an answer's id or one of its titles exactly, ignoring case,
punctuation and extra spaces. Anything else is unknown (None).
"""

from __future__ import annotations

import unicodedata
from collections.abc import Mapping, Sequence
from typing import Any

from app.nlu.base import Match


class MockNLU:
    def match(
        self, step: str, expected: Sequence[Mapping[str, Any]], transcript: str, lang: str
    ) -> Match | None:
        said = normalise(transcript)
        if not said:
            return None
        for answer in expected:
            names = [answer.get("id", "")] + [v for k, v in answer.items() if k != "id" and isinstance(v, str)]
            if any(normalise(name) == said for name in names):
                return Match(answer_id=answer["id"], confidence=1.0)
        return None


def normalise(text: str) -> str:
    """Lower case, punctuation and symbols as spaces, single spaces. Keeps Indic vowel signs."""
    folded = "".join(" " if unicodedata.category(ch)[0] in "PS" else ch for ch in text.casefold())
    return " ".join(folded.split())
