"""Small helpers the stage files share, kept apart from core.py so they import without cycles."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from app.config import get_settings
from app.content import get_content


def enabled() -> bool:
    """ENABLE_LANE_A: the conversation engine is on."""
    return bool(getattr(get_settings(), "enable_lane_a", False))


# The browser chat's labelled demo paper (02_USER_FLOW.md, "Our site": web_demo_paper_button).
# It arrives as a file of this type; the paper is then kept with status "demo", never "received".
DEMO_MIME = "application/x-demo-paper"


def is_demo(inbound: Any) -> bool:
    return (getattr(inbound, "mime_type", None) or "").lower() == DEMO_MIME


@dataclass(frozen=True)
class Spoken:
    """A placeholder value written one way and spoken another: digits in text, words in voice."""

    text: Any  # str, or {lang: str}
    speech: Any  # str, or {lang: str}


def store(values: Mapping[str, Any]) -> dict[str, Any]:
    """Placeholder values as JSON, to ask the same question again later."""
    return {k: ({"__spoken__": [v.text, v.speech]} if isinstance(v, Spoken) else v) for k, v in values.items()}


def restore(values: Mapping[str, Any] | None) -> dict[str, Any]:
    out = {}
    for key, value in (values or {}).items():
        if isinstance(value, Mapping) and "__spoken__" in value:
            value = Spoken(*value["__spoken__"])
        out[key] = value
    return out


def expected_answers(message_id: str | None) -> list[dict[str, Any]]:
    """The answers a step accepts: its buttons or list rows, with their titles in every language."""
    entry = get_content()._messages.get(message_id or "", {})
    options = list(entry.get("buttons") or []) + list((entry.get("list") or {}).get("rows") or [])
    return [dict(option) for option in options]


def language_name(code: str) -> str:
    """The language's own name, from intake.json (for example "தமிழ்")."""
    for language in get_content().intake["start_questions"]["language"]["languages"]:
        if language["id"] == code:
            return language["name"]
    return code


def labels(value: Mapping[str, Any] | None) -> dict[str, str]:
    """Only the {lang: text} strings of a label."""
    return {k: v for k, v in (value or {}).items() if isinstance(v, str) and k not in ("id", "status")}


def find(items: Iterable[Mapping[str, Any]], item_id: str) -> Mapping[str, Any]:
    for item in items:
        if item.get("id") == item_id or item.get("code") == item_id:
            return item
    return {}


def join(parts: Iterable[Mapping[str, str]], languages: Iterable[str], sep: str = ", ") -> dict[str, str]:
    """Several {lang: text} labels joined per language; a missing language uses Hindi, then English."""
    parts = list(parts)
    out = {}
    for lang in languages:
        words = [p.get(lang) or p.get("hi") or p.get("en") or "" for p in parts]
        out[lang] = sep.join(w for w in words if w)
    return out


def doc_name(code: str) -> dict[str, str]:
    """A paper's name from documents.json, {lang: name}."""
    return labels(find(get_content().documents["documents"], code).get("name"))


def business_type(type_id: str | None) -> Mapping[str, Any]:
    return find(get_content().business_types["types"], type_id or "")


def intake_question(question_id: str) -> Mapping[str, Any]:
    return find(get_content().intake["questions"], question_id)
