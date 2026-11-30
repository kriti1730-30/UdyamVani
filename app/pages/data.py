"""Page copy and thresholds, read from data/*.json.

Borrower-facing sentences come from the message catalogue. A control the
catalogue does not name yet keeps the English word used in the cheap-phone
spec, and is replaced automatically once that message id exists.
"""

from __future__ import annotations

import json
import re
from typing import Any

from app.content import get_content
from app.contracts.adapters import FIXTURES

# Message ids for controls that are not in the catalogue yet.
CONTROL_MESSAGES = {
    "record": "try_record_start",
    "stop": "try_record_stop",
    "cancel": "try_record_cancel",
    "photo": "try_photo_button",
    "send": "try_send_button",
    "saved": "try_saved_badge",
    "type": "try_type_button",
}

# Cheap-phone spec words. Not translations, and not new sentences.
SPEC_CONTROLS = {
    "record": "Record",
    "stop": "Stop",
    "cancel": "Cancel",
    "photo": "Photo",
    "send": "Send",
    "saved": "saved",
    "type": "Type",
}

# Chrome the catalogue does not name yet. The words are the ones in the page brief.
SITE_MESSAGES = {
    "home": "site_tab_home",
    "talk": "site_tab_talk",
    "progress": "site_tab_progress",
    "papers": "site_tab_papers",
    "whatsapp": "site_action_whatsapp",
    "talk_here": "site_action_talk",
    "done": "site_checklist_done",
    "pending": "site_checklist_pending",
    "not_needed": "site_checklist_not_needed",
    "help": "site_checklist_help",
    "next": "site_next",
}
SITE_WORDS = {
    "home": "Home",
    "talk": "Talk",
    "progress": "My progress",
    "papers": "Papers",
    "whatsapp": "Start on WhatsApp",
    "talk_here": "Talk here",
    "done": "Done",
    "pending": "Pending",
    "not_needed": "Not needed",
    "help": "Help path",
    "next": "Next step",
}
STAGE_MESSAGES = {
    "S0": "stage_s0",
    "S1": "stage_s1",
    "S2": "stage_s2",
    "S3": "stage_s3",
    "S4": "stage_s4",
    "S5": "stage_s5",
    "S6": "stage_s6",
    "S7": "stage_s7",
    "WAIT": "stage_wait",
}

PAPER_MESSAGE = re.compile(r"^(d\d+|l1_|bt_|bank_set)")
DONE_STATUSES = frozenset({"received", "verified", "demo"})
SKIPPED_STATUSES = frozenset({"not_applicable"})
HELP_STATUSES = frozenset({"dont_have", "help_in_progress"})
STAGE_ORDER = ("S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7")


def ui() -> dict[str, Any]:
    return get_content().rules["ui"]


def product_name(lang: str | None = None) -> str:
    product = get_content().rules["product"]
    if lang == "hi" and isinstance(product.get("name_hi"), str) and product["name_hi"].strip():
        return product["name_hi"]
    return product["name"]


def stage_label(stage: str, lang: str) -> str:
    message_id = STAGE_MESSAGES.get(stage, "")
    if message_id and get_content().has_message(message_id):
        return text(message_id, lang)
    return stage


def mudra_category(category: str | None, lang: str) -> str:
    """His Q3 Mudra category, in his language. Empty until he has one."""
    if not category:
        return ""
    for question in get_content().intake["questions"]:
        if question.get("id") != "q3_amount":
            continue
        for item in question.get("categories") or []:
            if item.get("id") == category:
                return pick(item, lang)
    return ""


def spoken_how_id(item: dict[str, Any]) -> str:
    """The spoken how-to id: the document's how, else {code}_how, else its ask."""
    messages = item.get("messages") if isinstance(item.get("messages"), dict) else {}
    how_id = str(messages.get("how") or "")
    if not how_id:
        candidate = f"{str(item.get('code') or '').lower()}_how"
        if get_content().has_message(candidate):
            how_id = candidate
    if how_id and get_content().has_message(how_id):
        return how_id
    ask = str(messages.get("ask") or "")
    return ask if ask and get_content().has_message(ask) else ""


def paper_cards(lang: str) -> list[dict[str, str]]:
    """Every catalogue paper: its name, who it belongs to, and the spoken how-to."""
    cards = []
    for item in catalogue_documents():
        how_id = spoken_how_id(item)
        code = str(item.get("code") or "")
        cards.append(
            {
                "code": code,
                "name": pick(item.get("name"), lang),
                "who": whose_line(code, lang),
                "steps": safe_text(how_id, lang) if how_id else "",
                "speak": f"/papers/speak/{code}",
            }
        )
    return cards


def whose_line(code: str, lang: str) -> str:
    whose = get_content().documents.get("whose") or {}
    person = whose.get("person") or []
    message_id = "site_whose_person" if code in person else "site_whose_business"
    if get_content().has_message(message_id):
        return text(message_id, lang)
    return ""


def languages() -> list[str]:
    return list(get_content().languages)


def text(message_id: str, lang: str, **values: Any) -> str:
    return get_content().text(message_id, lang, **values)


def safe_text(message_id: str, lang: str) -> str:
    """Catalogue text, or empty when the id is missing or still has an unfilled placeholder."""
    if not message_id or not get_content().has_message(message_id):
        return ""
    try:
        return get_content().text(message_id, lang)
    except KeyError:
        return ""


def control_label(key: str, lang: str) -> str:
    """The catalogue string when it exists, otherwise the spec's English word."""
    message_id = CONTROL_MESSAGES[key]
    if get_content().has_message(message_id):
        return get_content().text(message_id, lang)
    return SPEC_CONTROLS[key]


def site_label(key: str, lang: str) -> str:
    """A tab, action, or checklist word from the catalogue, or the brief's English word."""
    message_id = SITE_MESSAGES[key]
    if get_content().has_message(message_id):
        return get_content().text(message_id, lang)
    return SITE_WORDS[key]


def whatsapp_number() -> str:
    """Digits for wa.me. The display number in .env, otherwise the sandbox from-number."""
    from app.config import get_settings

    settings = get_settings()
    raw = settings.whatsapp_display_number or settings.sandbox_from_number
    return "".join(ch for ch in raw if ch.isdigit())


def is_status_reply(message: dict[str, Any]) -> bool:
    """True when this returned bubble is the status message. Reads ids only."""
    ids = [message.get("id")]
    ids.extend(message.get("parts") or [])
    return "status" in ids


def language_choices() -> list[dict[str, str]]:
    """Native-script language buttons, with the one-line description from the catalogue."""
    menu = get_content().message("language_ask", "hi").list_menu
    if menu is None:
        return []
    raw_rows = get_content().file("messages")["language_ask"]["list"]["rows"]
    descriptions = {row["id"]: row.get("description") or row.get("hi_desc") or "" for row in raw_rows}
    return [
        {
            "id": row.option,
            "title": row.title,
            "description": descriptions.get(row.option) or (row.description or ""),
        }
        for row in menu.rows
    ]


def native_name(lang: str) -> str:
    for choice in language_choices():
        if choice["id"] == lang:
            return choice["title"]
    return lang


def list_button(message_id: str, lang: str) -> str:
    menu = get_content().message(message_id, lang).list_menu
    return "" if menu is None else menu.button


def two_steps(message: str) -> tuple[str, str]:
    """Split a two-sentence catalogue line into the two steps of the mic guide."""
    if "।" in message:
        head, _, tail = message.partition("।")
        return f"{head}।".strip(), tail.strip()
    if ". " in message:
        head, tail = message.split(". ", 1)
        return f"{head}.", tail.strip()
    return message, ""


def pick(values: dict[str, Any] | None, lang: str) -> str:
    """A language string from a data file, Hindi then English when it is missing."""
    if not isinstance(values, dict):
        return ""
    chosen = values.get(lang)
    if isinstance(chosen, str) and chosen.strip():
        return chosen
    for code in ("hi", "en"):
        fallback = values.get(code)
        if isinstance(fallback, str) and fallback.strip():
            return fallback
    return ""


def catalogue_documents() -> list[dict[str, Any]]:
    rows = []
    for item in get_content().documents["documents"]:
        if item.get("code") and isinstance(item.get("name"), dict):
            rows.append(item)
    return rows


def provenance_catalogue() -> dict[str, Any]:
    for item in get_content().documents["documents"]:
        if item.get("code") == "D4" and isinstance(item.get("provenance"), dict):
            return item["provenance"]
    return {}


def handoff_levels() -> set[str]:
    return set(get_content().rules["checks"]["d4_handoff_levels"])


def warning_entry(code: str) -> dict[str, Any] | None:
    for item in get_content().warnings["warnings"]:
        if item.get("id") == code:
            return item
    return None


def is_paper_message(message_id: str | None) -> bool:
    return bool(message_id and PAPER_MESSAGE.match(message_id))


def simulated_ack_label() -> str:
    """The acknowledgement stamp from the ERI fixture. It reads SIMULATED."""
    payload = json.loads(FIXTURES.read_text(encoding="utf-8"))
    return str(payload["eri"]["acknowledgement"]["label"])


def loan_page(stage: str, route: str | None) -> str | None:
    """The JanSamarth page from intake.json, once the case is loan-ready."""
    if stage != "S6":
        return None
    routes = get_content().intake["routes"]
    if route == "other":
        return routes["other_business_schemes"]["page"]
    if route == "kcc":
        return None
    return routes["mudra"]["page"]


def reply_label(stored: str, lang: str) -> str:
    """The button title for a tapped id. The stored id stays in the log."""
    message_id, separator, _option = stored.partition(":")
    if not separator or not get_content().has_message(message_id):
        return stored
    for button in buttons_for(message_id, lang):
        if button["id"] == stored:
            return button["title"]
    try:
        menu = get_content().message(message_id, lang).list_menu
    except KeyError:
        menu = None
    if menu is not None:
        for row in menu.rows:
            if row.id == stored:
                return row.title
    return stored


def buttons_for(message_id: str | None, lang: str) -> list[dict[str, str]]:
    """Buttons for a logged reply. Placeholder messages keep their stored text only."""
    if not message_id or not get_content().has_message(message_id):
        return []
    try:
        message = get_content().message(message_id, lang)
    except KeyError:
        return []
    return [{"id": button.id, "title": button.title} for button in message.buttons]
