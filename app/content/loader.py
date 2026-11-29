"""One loader for data/*.json, used by every module.

    from app.content import get_content
    content = get_content()
    content.rules["flow"]["languages"]              # any data file, parsed (read-only)
    content.message("consent_ask", "hi")            # a message in his language, with buttons
    content.message("q3_readback", "en", amount="₹1,50,000")

Messages. data/messages.json holds Hindi ("hi") and English ("en"). The generated files
data/messages_<lang>.json (gu, mr, ta, te) mirror its shape with their own language key, for
example {"consent_ask": {"gu": "...", "buttons": [{"id": "start", "gu": "..."}]}}; list rows
carry "<lang>" and "<lang>_desc", and the list button {"button": {"<lang>": "..."}}. They are
merged by message id and by button or row id.

Fallback (04_WHATSAPP_VOICE_TECH.md, "Six languages"): a string missing in a language falls back
to Hindi, then English, and is logged once. Row descriptions are optional: messages.json gives
some rows a Hindi description only, so English shows none there, while a generated language
falls back to the Hindi description.

Placeholders are {name}. A value can be text, or a dict by language such as
{"hi": "...", "en": "..."} (the same fallback applies). {name_hi} and {name_en} also take a
value given as name=..., so one call fills the right text in every language.
"""

from __future__ import annotations

import copy
import json
import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

log = logging.getLogger("app.content")

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
FALLBACK_LANGUAGES = ("hi", "en")  # Hindi, then English
MESSAGES = "messages"
_PLACEHOLDER = re.compile(r"\{([A-Za-z0-9_]+)\}")


@dataclass(frozen=True)
class Button:
    id: str  # "<message id>:<option id>", the reply id that comes back when he taps
    option: str  # the option id in data/messages.json
    title: str


@dataclass(frozen=True)
class ListRow:
    id: str  # "<message id>:<option id>"
    option: str
    title: str
    description: str | None = None


@dataclass(frozen=True)
class ListMenu:
    button: str
    rows: tuple[ListRow, ...]


@dataclass(frozen=True)
class Message:
    """One message from data/messages.json, rendered in one language."""

    id: str  # the message id, for example "greeting"
    lang: str
    text: str
    buttons: tuple[Button, ...] = ()
    list_menu: ListMenu | None = None

    def to_dict(self) -> dict[str, Any]:
        menu = self.list_menu
        return {
            "id": self.id,
            "lang": self.lang,
            "text": self.text,
            "buttons": [{"id": b.id, "title": b.title} for b in self.buttons],
            "list": None
            if menu is None
            else {
                "button": menu.button,
                "rows": [{"id": r.id, "title": r.title, "description": r.description} for r in menu.rows],
            },
        }


class Content:
    """Everything in data/*.json, read once."""

    def __init__(self, data_dir: Path | str = DATA_DIR) -> None:
        self.data_dir = Path(data_dir)
        self._files: dict[str, Any] = {
            path.stem: json.loads(path.read_text(encoding="utf-8"))
            for path in sorted(self.data_dir.glob("*.json"))
        }
        self._messages = self._merge_messages()
        self._language_codes = (
            set(FALLBACK_LANGUAGES)
            | set(self._files.get("rules", {}).get("flow", {}).get("languages", ()))
            | {name[len(MESSAGES) + 1 :] for name in self._files if name.startswith(MESSAGES + "_")}
        )
        self._logged: set[tuple[str, str, str, str]] = set()

    # Data files

    def file(self, name: str) -> Any:
        """The parsed JSON of data/<name>.json. Treat it as read-only."""
        try:
            return self._files[name]
        except KeyError:
            raise KeyError(f"data/{name}.json not found") from None

    @property
    def intake(self) -> dict[str, Any]:
        return self.file("intake")

    @property
    def documents(self) -> dict[str, Any]:
        return self.file("documents")

    @property
    def business_types(self) -> dict[str, Any]:
        return self.file("business_types")

    @property
    def warnings(self) -> dict[str, Any]:
        return self.file("warnings")

    @property
    def rules(self) -> dict[str, Any]:
        return self.file("rules")

    @property
    def templates(self) -> dict[str, Any]:
        return self.file("whatsapp_templates")

    @property
    def languages(self) -> list[str]:
        """The six languages, from rules.json."""
        return list(self.rules["flow"]["languages"])

    # Messages

    def message_ids(self) -> list[str]:
        return list(self._messages)

    def has_message(self, message_id: str) -> bool:
        return message_id in self._messages

    def message(self, message_id: str, lang: str, **values: Any) -> Message:
        """The message in his language, with its buttons or list, placeholders filled."""
        entry = self._messages.get(message_id)
        if entry is None:
            raise KeyError(f"message {message_id!r} is not in data/messages.json")

        def fill(strings: Mapping[str, Any], part: str) -> str:
            return self._fill(message_id, lang, self._pick(strings, lang, message_id, part), values)

        buttons = tuple(
            Button(id=f"{message_id}:{b['id']}", option=b["id"], title=fill(b, f"button {b['id']}"))
            for b in entry.get("buttons", ())
        )
        menu = None
        if "list" in entry:
            rows = []
            for row in entry["list"].get("rows", ()):
                description = self._description(row, lang, message_id)
                rows.append(
                    ListRow(
                        id=f"{message_id}:{row['id']}",
                        option=row["id"],
                        title=fill(row, f"row {row['id']}"),
                        description=None if description is None else self._fill(message_id, lang, description, values),
                    )
                )
            menu = ListMenu(button=fill(entry["list"].get("button", {}), "list button"), rows=tuple(rows))
        return Message(id=message_id, lang=lang, text=fill(entry, "text"), buttons=buttons, list_menu=menu)

    def text(self, message_id: str, lang: str, **values: Any) -> str:
        """Only the text of the message."""
        return self.message(message_id, lang, **values).text

    # Internals

    def _merge_messages(self) -> dict[str, dict[str, Any]]:
        if MESSAGES not in self._files:
            raise FileNotFoundError(f"{self.data_dir / 'messages.json'} is missing")
        catalogue = {k: copy.deepcopy(v) for k, v in self._files[MESSAGES].items() if not k.startswith("_")}
        for name, translated in self._files.items():
            if not name.startswith(MESSAGES + "_"):
                continue
            lang = name[len(MESSAGES) + 1 :]
            for message_id, entry in translated.items():
                if message_id.startswith("_"):
                    continue
                if message_id not in catalogue:
                    log.warning("data/%s.json: message %r is not in data/messages.json; ignored", name, message_id)
                    continue
                _merge_entry(catalogue[message_id], entry, lang)
        return catalogue

    def _pick(self, strings: Mapping[str, Any], lang: str, message_id: str, part: str) -> str:
        if _present(strings.get(lang)):
            return strings[lang]
        for fallback in FALLBACK_LANGUAGES:
            if fallback != lang and _present(strings.get(fallback)):
                self._log_fallback(message_id, part, lang, fallback)
                return strings[fallback]
        raise KeyError(f"message {message_id!r} has no {part} in {lang!r}, 'hi' or 'en'")

    def _description(self, row: Mapping[str, Any], lang: str, message_id: str) -> str | None:
        if _present(row.get(f"{lang}_desc")):
            return row[f"{lang}_desc"]
        if lang in FALLBACK_LANGUAGES:
            return None
        for fallback in FALLBACK_LANGUAGES:
            if _present(row.get(f"{fallback}_desc")):
                self._log_fallback(message_id, f"row {row['id']} description", lang, fallback)
                return row[f"{fallback}_desc"]
        return None

    def _fill(self, message_id: str, lang: str, template: str, values: Mapping[str, Any]) -> str:
        def replace(match: re.Match[str]) -> str:
            name = match.group(1)
            if name in values:
                value = values[name]
            else:
                base, _, suffix = name.rpartition("_")
                if not (base and suffix in self._language_codes and base in values):
                    raise KeyError(f"message {message_id!r} needs a value for {{{name}}}")
                value = values[base]
            if isinstance(value, Mapping):
                return str(self._pick(value, lang, message_id, f"value {{{name}}}"))
            return str(value)

        return _PLACEHOLDER.sub(replace, template)

    def _log_fallback(self, message_id: str, part: str, lang: str, used: str) -> None:
        key = (message_id, part, lang, used)
        if key not in self._logged:
            self._logged.add(key)
            log.warning("message %r: %s missing in %r; using %r", message_id, part, lang, used)


def _present(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _merge_entry(target: dict[str, Any], entry: Mapping[str, Any], lang: str) -> None:
    """Copy one language from a generated messages_<lang>.json entry into the catalogue."""
    if lang in entry:
        target[lang] = entry[lang]
    _merge_options(target.get("buttons", []), entry.get("buttons", []), lang)
    if "list" in target and isinstance(entry.get("list"), Mapping):
        translated = entry["list"]
        if isinstance(translated.get("button"), Mapping) and lang in translated["button"]:
            target["list"].setdefault("button", {})[lang] = translated["button"][lang]
        _merge_options(target["list"].get("rows", []), translated.get("rows", []), lang)


def _merge_options(targets: list[dict[str, Any]], translated: Any, lang: str) -> None:
    by_id = {o.get("id"): o for o in translated if isinstance(o, Mapping)} if isinstance(translated, list) else {}
    for option in targets:
        source = by_id.get(option.get("id"))
        if source:
            for key in (lang, f"{lang}_desc"):
                if key in source:
                    option[key] = source[key]


@lru_cache
def get_content() -> Content:
    """The content of data/*.json, read once per process."""
    return Content()
