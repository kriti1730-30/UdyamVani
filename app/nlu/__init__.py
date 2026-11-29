"""Understanding: maps what he said to one of the expected answers. It never writes replies.

See "Speech and understanding" in 04_WHATSAPP_VOICE_TECH.md. get_nlu() picks the provider named
in NLU_PROVIDER. A provider registers a factory below that takes the settings and returns the
provider, or None when it cannot run (for example, no key); then the mock is used.
"""

from __future__ import annotations

from collections.abc import Callable

from app.config import Settings, choose_provider, get_settings
from app.nlu.base import Match, Understanding
from app.nlu.mock import MockNLU

NLU_PROVIDERS: dict[str, Callable[[Settings], Understanding | None]] = {}


def get_nlu(settings: Settings | None = None) -> Understanding:
    settings = settings or get_settings()
    return choose_provider("understanding", settings.nlu_provider, NLU_PROVIDERS, MockNLU, settings)


__all__ = ["NLU_PROVIDERS", "Match", "MockNLU", "Understanding", "get_nlu"]
