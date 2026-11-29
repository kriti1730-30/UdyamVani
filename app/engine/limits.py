"""WhatsApp length limits in every language, counted in Unicode code points (canonical spec 9.2).

Meta does not document how it counts Indic text, so we count code points (len() of a Python
str), which is stricter than visible letters: "नमस्ते" is 6 code points. Limits come from
rules.whatsapp_limits.

Button rule (R4 Q3): if ANY language's button title at a step is longer than
button_title_max_chars, that step is sent as a list message in ALL languages. Never truncate.

    problems(content)          -> every limit broken in data/*.json (the CI check)
    needs_list(content, msg)   -> True when the step must go out as a list
    text_problems(content)     -> code-point problems in any string in data/*.json
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from app.content import Content

_PLACEHOLDER = re.compile(r"\{[A-Za-z0-9_]+\}|\{\{\d+\}\}")


@dataclass(frozen=True)
class Problem:
    where: str  # for example "messages.q2_purpose.buttons.term.gu"
    rule: str  # the rules.whatsapp_limits key, or a text rule
    length: int
    limit: int | None = None

    def __str__(self) -> str:
        limit = "" if self.limit is None else f" > {self.limit}"
        return f"{self.where}: {self.rule} {self.length}{limit}"


def length(text: str) -> int:
    """Code points, not counting {placeholders} (they are checked when filled)."""
    return len(_PLACEHOLDER.sub("", text))


def _languages(entry: Mapping[str, Any], languages: list[str]) -> Iterator[tuple[str, str]]:
    for lang in languages:
        value = entry.get(lang)
        if isinstance(value, str) and value.strip():
            yield lang, value


def _raw_messages(content: Content) -> Mapping[str, Mapping[str, Any]]:
    return content._messages  # the merged catalogue: messages.json plus messages_<lang>.json


def needs_list(content: Content, message_id: str) -> bool:
    """True when some language's button title at this step is over the button limit."""
    limits = content.rules["whatsapp_limits"]
    entry = _raw_messages(content).get(message_id, {})
    buttons = entry.get("buttons") or []
    if len(buttons) > limits["reply_buttons_max"]:
        return True
    return any(
        length(title) > limits["button_title_max_chars"]
        for button in buttons
        for _, title in _languages(button, content.languages)
    )


def problems(content: Content) -> list[Problem]:
    """Every WhatsApp limit broken by a message or template, in any language."""
    limits = content.rules["whatsapp_limits"]
    languages = content.languages
    found: list[Problem] = []

    def check(where: str, text: str, rule: str) -> None:
        if length(text) > limits[rule]:
            found.append(Problem(where, rule, length(text), limits[rule]))

    for message_id, entry in _raw_messages(content).items():
        base = f"messages.{message_id}"
        buttons = entry.get("buttons") or []
        menu = entry.get("list")
        as_list = bool(buttons) and needs_list(content, message_id)
        body_rule = "list_body_max_chars" if (menu or as_list) else "body_text_max_chars"
        for lang, text in _languages(entry, languages):
            check(f"{base}.{lang}", text, body_rule)
        for button in buttons:
            for lang, title in _languages(button, languages):
                # A step that falls back to a list carries its button titles as row titles.
                rule = "list_row_title_max_chars" if as_list else "button_title_max_chars"
                check(f"{base}.buttons.{button.get('id')}.{lang}", title, rule)
        if as_list and len(buttons) > limits["list_rows_max_total"]:
            found.append(Problem(f"{base}.buttons", "list_rows_max_total", len(buttons), limits["list_rows_max_total"]))
        if menu:
            rows = menu.get("rows") or []
            if len(rows) > limits["list_rows_max_total"]:
                found.append(Problem(f"{base}.list.rows", "list_rows_max_total", len(rows), limits["list_rows_max_total"]))
            for lang, title in _languages(menu.get("button") or {}, languages):
                check(f"{base}.list.button.{lang}", title, "list_button_text_max_chars")
            for row in rows:
                where = f"{base}.list.rows.{row.get('id')}"
                for lang, title in _languages(row, languages):
                    check(f"{where}.{lang}", title, "list_row_title_max_chars")
                for key, text in row.items():
                    if (key.endswith("_desc") or key == "description") and isinstance(text, str):
                        check(f"{where}.{key}", text, "list_row_description_max_chars")

    for template in content.templates.get("templates", []):
        base = f"whatsapp_templates.{template.get('name')}"
        for lang, text in _languages(template.get("body") or {}, languages):
            check(f"{base}.body.{lang}", text, "body_text_max_chars")
        for part in ("header", "footer"):
            for lang, text in _languages(template.get(part) or {}, languages):
                check(f"{base}.{part}.{lang}", text, "header_footer_max_chars")
        for index, button in enumerate(template.get("buttons") or []):
            for lang, text in _languages(button.get("text") or {}, languages):
                check(f"{base}.buttons.{index}.{lang}", text, "button_title_max_chars")
    return found


def _strings(value: Any, where: str) -> Iterator[tuple[str, str]]:
    if isinstance(value, str):
        yield where, value
    elif isinstance(value, Mapping):
        for key, item in value.items():
            yield from _strings(item, f"{where}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _strings(item, f"{where}.{index}")


def text_problems(content: Content) -> list[Problem]:
    """Code points in any data/*.json string that WhatsApp or text-to-speech would garble:
    control characters, the replacement character, private-use or unassigned code points,
    lone surrogates, and text that is not in Unicode NFC form."""
    found = []
    for name, data in content._files.items():
        for where, text in _strings(data, name):
            for ch in text:
                category = unicodedata.category(ch)
                if (category == "Cc" and ch not in "\n\t") or category in ("Co", "Cn", "Cs") or ch == "�":
                    found.append(Problem(where, f"code point U+{ord(ch):04X} ({category})", len(text)))
                    break
            else:
                if unicodedata.normalize("NFC", text) != text:
                    found.append(Problem(where, "not NFC", len(text)))
    return found
