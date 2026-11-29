"""Keyword-rules understanding: the fallback that runs without keys (04, "Speech and understanding").

It maps what he typed or said to one of the step's expected answers, using only the words in
data/*.json: each answer's id and its titles in every language (a Gujarati speaker may say the
Hindi words, or the English ones). It never writes a reply.

    exact    the whole message is an answer's id or one of its titles
    contains exactly one answer's title appears inside the message as whole words
    amount   the step expects an amount ({"id": "amount", "kind": "amount"}): app.nlu.numbers

Synonyms ("haan ji", "machine ke liye") are the language model's job (Kriti, 29 Nov: "LLM +
title match"); an answer may also carry "keywords" from data, which count like titles.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from app.nlu.base import Match
from app.nlu.mock import normalise
from app.nlu.numbers import parse_amount

MIN_CONTAINED_LENGTH = 2  # a title shorter than this never matches inside a sentence


def names_of(answer: Mapping[str, Any]) -> list[str]:
    """Every way the answer is written in data: its id, titles in any language, keywords."""
    names = [str(answer.get("id", "")).replace("_", " ")]
    for key, value in answer.items():
        if key in ("id", "kind"):
            continue
        if isinstance(value, str):
            names.append(value)
        elif key == "keywords" and isinstance(value, (list, tuple)):
            names.extend(str(v) for v in value)
    return [n for n in (normalise(name) for name in names) if n]


class RulesNLU:
    def match(
        self, step: str, expected: Sequence[Mapping[str, Any]], transcript: str, lang: str
    ) -> Match | None:
        said = normalise(transcript)
        if not said:
            return None

        for answer in expected:
            if answer.get("kind") == "amount":
                continue
            if said in names_of(answer):
                return Match(answer_id=str(answer["id"]), confidence=1.0)

        found = []
        for answer in expected:
            if answer.get("kind") == "amount":
                continue
            for name in names_of(answer):
                if len(name) >= MIN_CONTAINED_LENGTH and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", said):
                    found.append((len(name), str(answer["id"])))
                    break
        ids = {answer_id for _, answer_id in found}
        if len(ids) == 1:
            return Match(answer_id=ids.pop(), confidence=0.8)

        for answer in expected:
            if answer.get("kind") == "amount":
                amount = parse_amount(transcript, lang)
                if amount.status == "ok":
                    return Match(answer_id=str(answer["id"]), value=amount.value, confidence=0.9)
                if amount.status in ("range", "ambiguous"):
                    return Match(answer_id=str(answer["id"]), value=None, confidence=0.0)
        return None
