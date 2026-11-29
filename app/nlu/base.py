"""The understanding interface from "Speech and understanding" in 04_WHATSAPP_VOICE_TECH.md.

    nlu.match(step, expected, transcript, lang) -> Match, or None for "unknown"

`expected` are the answers this step accepts, from data/*.json: dicts with an "id" and their
titles by language, such as the buttons or list rows of the step's message. Understanding only
maps what he said to one of them; it never writes a reply.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class Match:
    answer_id: str
    value: Any = None  # for example the amount in rupees
    confidence: float = 1.0


class Understanding(Protocol):
    def match(
        self, step: str, expected: Sequence[Mapping[str, Any]], transcript: str, lang: str
    ) -> Match | None: ...
