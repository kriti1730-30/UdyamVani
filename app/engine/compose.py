"""One turn's replies, combined into as few WhatsApp messages as the limits allow (R4 Q3).

Consecutive narrative messages at a step go into one text bubble (and so one voice note),
closed by the message that carries buttons or a list. A bubble never passes the body limit in
rules.whatsapp_limits; a longer run is split. So the first S0 turn, "greeting + trust_line +
language_ask", is one voice note + one list message: rules.flow.s0_max_messages = 2.

When any language's button at a step is too long (app.engine.limits.needs_list), the step's
buttons go out as list rows in every language, under the list button label in
LIST_BUTTON_MESSAGE. That label is not in data/messages.json yet; until it is, the buttons are
kept and the fallback is logged (no message overflows today).
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from app.content import ListMenu, ListRow, Message, get_content
from app.engine import limits

log = logging.getLogger("app.engine")

SEPARATOR = "\n\n"
LIST_BUTTON_MESSAGE = "list_button_choose"  # requested from Lane L


@dataclass(frozen=True)
class ComposedMessage(Message):
    """One outgoing bubble made of one or more messages from data/messages.json."""

    parts: tuple[str, ...] = ()  # the message ids, in order
    speech: str = ""  # what the voice note says (amounts in words when the tables allow)

    def to_dict(self) -> dict[str, Any]:
        out = super().to_dict()
        out["parts"] = list(self.parts)
        out["speech"] = self.speech
        return out


@dataclass(frozen=True)
class Said:
    """One message as rendered for the bubble, and as it should be spoken."""

    message: Message
    speech: str


def _limit(message: Message) -> int:
    limits_ = get_content().rules["whatsapp_limits"]
    if message.list_menu is not None:
        return limits_["list_body_max_chars"]
    if message.buttons:
        return limits_["body_text_max_chars"]
    return limits_["list_body_max_chars"]  # plain text bubbles allow 4096


def _as_list(message: Message) -> Message:
    content = get_content()
    if not message.buttons or not limits.needs_list(content, message.id):
        return message
    if not content.has_message(LIST_BUTTON_MESSAGE):
        log.warning("step %r needs a list (a button is too long) but %r is missing", message.id, LIST_BUTTON_MESSAGE)
        return message
    label = content.text(LIST_BUTTON_MESSAGE, message.lang)
    rows = tuple(ListRow(id=b.id, option=b.option, title=b.title) for b in message.buttons)
    return Message(id=message.id, lang=message.lang, text=message.text, list_menu=ListMenu(button=label, rows=rows))


def compose(said: Iterable[Said]) -> list[ComposedMessage]:
    out: list[ComposedMessage] = []
    group: list[Said] = []

    def flush() -> None:
        if not group:
            return
        last = _as_list(group[-1].message)
        out.append(
            ComposedMessage(
                id=last.id,
                lang=last.lang,
                text=SEPARATOR.join(s.message.text for s in group),
                buttons=last.buttons,
                list_menu=last.list_menu,
                parts=tuple(s.message.id for s in group),
                speech=SEPARATOR.join(s.speech for s in group),
            )
        )
        group.clear()

    for item in said:
        if group:
            joined = len(SEPARATOR.join(s.message.text for s in group + [item]))
            if joined > _limit(item.message):
                flush()
        group.append(item)
        if item.message.buttons or item.message.list_menu is not None:
            flush()
    flush()
    return out
