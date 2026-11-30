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
    "type": "try_type_hint",
    "continue": "try_continue",
    "close": "try_close",
    "talk": "try_nav_talk",
    "progress": "try_nav_progress",
    "loan": "try_nav_loan",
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
    "continue": "Continue",
    "close": "Close",
    "talk": "Talk",
    "progress": "My progress",
    "loan": "My loan",
}

FEATURES = (
    ("itr", "try_feature_itr"),
    ("papers", "try_feature_papers"),
    ("stuck", "try_feature_stuck"),
)

PAPER_STATE_MESSAGES = {
    "done": "progress_status_done",
    "pending": "progress_status_pending",
    "skipped": "progress_status_skipped",
}

PAPER_MESSAGE = re.compile(r"^(d\d+|l1_|bt_|bank_set)")
DONE_STATUSES = frozenset({"received", "verified", "demo"})
SKIPPED_STATUSES = frozenset({"not_applicable"})


def ui() -> dict[str, Any]:
    return get_content().rules["ui"]


def product_name() -> str:
    return get_content().rules["product"]["name"]


def languages() -> list[str]:
    return list(get_content().languages)


def text(message_id: str, lang: str, **values: Any) -> str:
    return get_content().text(message_id, lang, **values)


def control_label(key: str, lang: str) -> str:
    """The catalogue string when it exists, otherwise the spec's English word."""
    message_id = CONTROL_MESSAGES[key]
    if get_content().has_message(message_id):
        return get_content().text(message_id, lang)
    return SPEC_CONTROLS[key]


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


def buttons_for(message_id: str | None, lang: str) -> list[dict[str, str]]:
    """Buttons, or list rows, for a logged reply. Placeholder messages keep their stored text only."""
    if not message_id or not get_content().has_message(message_id):
        return []
    try:
        message = get_content().message(message_id, lang)
    except KeyError:
        return []
    return options_of(message.to_dict())


def options_of(message: dict[str, Any]) -> list[dict[str, str]]:
    """The choices he can tap under a reply: its buttons, or the rows of its list."""
    choices = [{"id": button["id"], "title": button["title"]} for button in message.get("buttons") or []]
    menu = message.get("list")
    if not choices and isinstance(menu, dict):
        choices = [{"id": row["id"], "title": row["title"]} for row in menu.get("rows") or []]
    return choices


def features(lang: str) -> list[dict[str, str]]:
    """The three things UdyamVani does, as short labels for the welcome tiles."""
    return [{"key": key, "title": text(message_id, lang)} for key, message_id in FEATURES]


def paper_state(status: str) -> str:
    if status in DONE_STATUSES:
        return "done"
    if status in SKIPPED_STATUSES:
        return "skipped"
    return "pending"


def paper_state_label(state: str, lang: str) -> str:
    return text(PAPER_STATE_MESSAGES[state], lang)


def display_name(lang: str) -> str:
    """The product name in the script he reads: Devanagari for Hindi and Marathi."""
    product = get_content().rules["product"]
    if lang in ("hi", "mr") and product.get("name_hi"):
        return str(product["name_hi"])
    return str(product["name"])


# --- the redesigned portal: answers card, stage stepper, warnings, hero image ---

QUESTIONS = ("q1_sector", "q2_purpose", "q3_amount", "q4_history", "q5_business_type")
CHANGE_REPLY = "badlo_field_ask"  # app.engine.s1_questions.CHANGE: the change-a-field tap
STAGE_ORDER = ("S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7")
PLAN_MESSAGES = frozenset(
    {
        "bt_opc_note",
        "plan_summary",
        "plan_summary_other",
        "plan_docs_list",
        "plan_business_docs",
        "plan_quotation",
        "plan_timing",
        "plan_bank_will_ask",
        "plan_start_ask",
    }
)
STATIC_DIR = __import__("pathlib").Path(__file__).with_name("static")


def _option_title(message_id: str, option: str | None, lang: str) -> str:
    if not option:
        return ""
    for choice in buttons_for(message_id, lang):
        if choice["id"] == f"{message_id}:{option}":
            return choice["title"]
    return ""


def answers_card(answers: dict[str, Any], lang: str) -> dict[str, Any]:
    """The five answers with the option titles he chose, in his language, and their change taps."""
    from app.nlu.numbers import format_inr

    sector = answers.get("sector")
    loan_type = answers.get("loan_type")
    q2 = _option_title("q2_purpose", loan_type, lang) if loan_type else _option_title(
        "q2_purpose_agri", answers.get("agri_purpose"), lang
    )
    amount = answers.get("amount")
    values = {
        "q1_sector": (_option_title("q1_sector", sector, lang), ""),
        "q2_purpose": (q2, ""),
        "q3_amount": (_option_title("q3_amount", answers.get("category"), lang), format_inr(int(amount)) if amount else ""),
        "q4_history": (_option_title("q4_history", answers.get("loan_history"), lang), ""),
        "q5_business_type": (_option_title("q5_business_type", answers.get("business_type"), lang), ""),
    }
    rows = []
    for question in QUESTIONS:
        title, detail = values[question]
        rows.append(
            {
                "question": question,
                "label": text(f"try_answer_{question}", lang),
                "value": title,
                "detail": detail,
                "reply": f"{CHANGE_REPLY}:{question}",
            }
        )
    return {
        "heading": text("try_answers_heading", lang),
        "change": text("try_answer_change", lang),
        "pending": text("progress_status_pending", lang),
        "rows": rows,
        "complete": all(row["value"] for row in rows),
        "any": any(row["value"] for row in rows),
    }


def change_title(reply_id: str, lang: str) -> str | None:
    """His own bubble for a change tap: "Change: Loan amount"."""
    message_id, _, question = reply_id.partition(":")
    if message_id != CHANGE_REPLY or question not in QUESTIONS:
        return None
    return f"{text('try_answer_change', lang)}: {text(f'try_answer_{question}', lang)}"


def stages(stage: str, lang: str) -> list[dict[str, str]]:
    """S0 to S7 (and WAIT while he waits), each done, current or to do."""
    order = list(STAGE_ORDER)
    if stage == "WAIT":
        order.insert(order.index("S6"), "WAIT")
    current = order.index(stage) if stage in order else 0
    return [
        {
            "code": code,
            "name": text(f"progress_stage_{code}", lang),
            "state": "done" if index < current else ("current" if index == current else "todo"),
        }
        for index, code in enumerate(order)
    ]


def bucket_label(bucket: str, lang: str) -> str:
    entry = get_content().warnings["buckets"].get(bucket) or {}
    return pick({key: value for key, value in entry.items() if key in ("hi", "en", "gu", "mr", "ta", "te")}, lang)


def document_name(code: str | None, lang: str) -> str:
    for item in catalogue_documents():
        if item.get("code") == code:
            return pick(item["name"], lang)
    return ""


def hero_image() -> str | None:
    """The hero photo: static/hero.webp, made once from hero.png or hero.jpg (app/pages/hero.py)."""
    target = STATIC_DIR / "hero.webp"
    if not target.is_file() and any((STATIC_DIR / name).is_file() for name in ("hero.png", "hero.jpg", "hero.jpeg")):
        try:
            from app.pages import hero

            hero.make(next(STATIC_DIR / name for name in ("hero.png", "hero.jpg", "hero.jpeg")
                           if (STATIC_DIR / name).is_file()), target)
        except Exception:  # an unreadable photo: keep the drawn rings
            return None
    return "/pages-static/hero.webp" if target.is_file() else None


def whatsapp_href() -> str | None:
    """wa.me link to our WhatsApp number (WHATSAPP_DISPLAY_NUMBER), or None when it is not set."""
    from app.config import get_settings

    number = re.sub(r"\D", "", str(getattr(get_settings(), "whatsapp_display_number", "") or ""))
    return f"https://wa.me/{number}" if number else None
