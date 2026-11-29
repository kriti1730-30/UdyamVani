"""Understanding: maps what he said to one of the expected answers. It never writes replies.

See "Speech and understanding" in 04_WHATSAPP_VOICE_TECH.md. get_nlu() picks the provider named
in NLU_PROVIDER. A provider registers a factory below that takes the settings and returns the
provider, or None when it cannot run (for example, no key); then the mock is used.

    rules   keyword rules over the titles in data/*.json, plus the number parser (no key needed)
    llm     a language model on any OpenAI-compatible API (app/nlu/llm.py), rules as fallback
    mock    exact id or title only, for tests
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from app.config import Settings, choose_provider, get_settings
from app.nlu.base import Match, Understanding
from app.nlu.llm import LLMNLU
from app.nlu.llm import from_settings as _llm
from app.nlu.mock import MockNLU
from app.nlu.rules import RulesNLU

log = logging.getLogger("app.nlu")


def _llm_or_rules(settings: Settings) -> Understanding:
    provider = _llm(settings)
    if provider is None:
        log.warning("understanding: NLU_BASE_URL, NLU_MODEL or NLU_API_KEY is missing; using the rules")
        return RulesNLU()
    return provider


NLU_PROVIDERS: dict[str, Callable[[Settings], Understanding | None]] = {
    "rules": lambda settings: RulesNLU(),
    # Any OpenAI-compatible chat API (xAI, OpenAI, a local server), with the rules as fallback.
    "llm": _llm_or_rules,
    "openai": _llm_or_rules,
    "openai_compatible": _llm_or_rules,
    "xai": _llm_or_rules,
}


def get_nlu(settings: Settings | None = None) -> Understanding:
    settings = settings or get_settings()
    return choose_provider("understanding", settings.nlu_provider, NLU_PROVIDERS, MockNLU, settings)


__all__ = ["LLMNLU", "NLU_PROVIDERS", "Match", "MockNLU", "RulesNLU", "Understanding", "get_nlu"]
