"""S1 Five questions (02_USER_FLOW.md): Q1 to Q5 answered and confirmed; loan route decided.

The questions, options and categories are in data/intake.json; the amount limits in
rules.loan. A voice or typed answer is read back before saving where 02 says so: q2 and q3
always (q2_readback, q3_readback), q1, q4 and q5 when he spoke or typed (readback_value). A tap
is saved at once.

Changing one answer later (the answers card in the browser chat and on his progress page): the
tap "badlo_field_ask:<question>" asks that one question again, with its read-back, saves only
that answer and returns him to the step he was at. It never starts the five questions again.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.engine.common import Spoken, find, intake_question, labels
from app.nlu.numbers import amount_words, format_inr

if TYPE_CHECKING:
    from app.engine.core import Turn


QUESTIONS = ("q1_sector", "q2_purpose", "q3_amount", "q4_history", "q5_business_type")
CHANGE = "badlo_field_ask"  # the change-a-field flow; a tap "badlo_field_ask:q3_amount" changes Q3


def enter(turn: Turn) -> None:
    turn.say("lang_note")
    turn.ask("q1_sector")


# Changing one answer


def changing(turn: Turn) -> bool:
    return bool(turn.data.get("change"))


def start_change(turn: Turn, question: str) -> None:
    """Ask one of the five questions again; remember where he was (the first change wins)."""
    if not changing(turn):
        turn.data["change"] = {"stage": turn.user.stage, "step": turn.step, "pending": turn.data.get("pending"),
                               "values": turn.data.get("ask_values", {}), "lang": turn.data.get("ask_lang")}
    turn.data.pop("pending", None)
    turn.ask(question)


def _next(turn: Turn, question: str) -> None:
    """Ask the next question, or, while he changes one answer, return to where he was."""
    if changing(turn):
        _finish_change(turn)
    else:
        turn.ask(question)


def _finish_change(turn: Turn) -> None:
    from app.engine.common import restore
    from app.engine.core import stage_module

    saved = turn.data.pop("change")
    turn.user.stage = saved.get("stage") or turn.user.stage
    if turn.user.stage == "S2":  # the plan depends on the answers: tell it again
        turn.state.step = None
        stage_module("S2").enter(turn)
        return
    turn.state.step = saved.get("step")
    if saved.get("pending"):
        turn.data["pending"] = saved["pending"]  # a read-back was waiting when he asked to change
    turn.data["ask_values"] = saved.get("values", {})
    turn.data["ask_lang"] = saved.get("lang")
    turn.data["misses"] = 0
    if turn.state.step:
        turn.say(turn.state.step, saved.get("lang"), **restore(saved.get("values", {})))
    else:
        stage_module(turn.user.stage).enter(turn)


def handle(turn: Turn) -> None:
    step = turn.step
    if step in READBACKS:
        _readback(turn)
        return
    STEPS.get(step, enter)(turn)


def _option(turn: Turn, extra: list[dict[str, Any]] | None = None):
    match = turn.answer(extra=extra or ())
    if match is None:
        turn.not_understood()
    return match


def _spoken_or_typed(turn: Turn) -> bool:
    return turn.tapped() is None


def _title(message_id: str, option: str, turn: Turn) -> dict[str, str]:
    """An option's titles in every language, as written in data/messages.json."""
    from app.engine.common import expected_answers

    return labels(find(expected_answers(message_id), option))


# Q1


def _q1(turn: Turn) -> None:
    match = _option(turn)
    if match is None:
        return
    if _spoken_or_typed(turn):
        turn.readback("readback_value", "q1_sector", match.answer_id, value=_title("q1_sector", match.answer_id, turn))
    else:
        _apply_q1(turn, match.answer_id)


def _apply_q1(turn: Turn, sector: str) -> None:
    turn.profile.sector = sector
    turn.event("question_answered", "q1_sector")
    if sector == "agriculture":
        turn.ask("q2_purpose_agri")
    else:
        _next(turn, "q2_purpose")


def _q2_agri(turn: Turn) -> None:
    match = _option(turn)
    if match is None:
        return
    turn.profile.agri_purpose = match.answer_id
    turn.event("question_answered", "q2_purpose_agri")
    if match.answer_id == "crop":
        turn.profile.route = "kcc"
        turn.say("agri_crop_kcc")
        turn.ask("agri_also_business")
    elif match.answer_id == "both":
        turn.say("agri_crop_kcc")
        _next(turn, "q2_purpose")
    else:  # allied: Mudra covers it
        _next(turn, "q2_purpose")


def _agri_also(turn: Turn) -> None:
    match = _option(turn)
    if match is None:
        return
    if match.answer_id == "yes":
        _next(turn, "q2_purpose")
    else:
        if turn.data.pop("change", None):
            turn.user.stage = "S1"  # crop only: the case ends here, as it does the first time
        turn.say("agri_end")
        turn.event("route_decided", "kcc")
        turn.state.step = "agri_end"  # any later message starts the questions again


# Q2


def loan_type_label(option: str | None) -> dict[str, str]:
    """{lang: name} for the loan type: maps_to (English) and the option's Hindi title (intake.json)."""
    item = find(intake_question("q2_purpose").get("options", []), option or "")
    out = labels(item)
    if item.get("maps_to"):
        out["en"] = item["maps_to"]
    return out


def _q2(turn: Turn) -> None:
    match = _option(turn)
    if match is None:
        return
    turn.readback("q2_readback", "q2_purpose", match.answer_id, loan_type=loan_type_label(match.answer_id))


def _apply_q2(turn: Turn, loan_type: str) -> None:
    turn.profile.loan_type = loan_type
    turn.event("question_answered", "q2_purpose")
    _next(turn, "q3_amount")


# Q3


def category_of(amount: int, turn: Turn) -> str:
    loan = turn.content.rules["loan"]
    if amount > loan["mudra_max"]:
        return "above_20"
    for category, (low, high) in loan["categories"].items():
        if low <= amount <= high:
            return category
    return "above_20"


def category_label(category: str | None, turn: Turn) -> dict[str, str]:
    item = find(intake_question("q3_amount").get("categories", []), category or "")
    return labels(item) or _title("q3_amount", category or "", turn)


def spoken_amount(amount: int, turn: Turn) -> Spoken:
    words = {lang: amount_words(amount, lang) or format_inr(amount) for lang in turn.content.languages}
    return Spoken(text=format_inr(amount), speech=words)


def _q3(turn: Turn) -> None:
    match = _option(turn, extra=[{"id": "amount", "kind": "amount"}])
    if match is None:
        return
    if match.answer_id == "amount":
        if match.value is None:  # a range or two numbers: ask for one
            turn.not_understood()
            return
        amount = int(match.value)
        category = category_of(amount, turn)
        turn.readback("q3_readback", "q3_amount", category, keep=amount,
                      amount=spoken_amount(amount, turn), category=category_label(category, turn))
    else:  # he tapped a range
        _apply_q3(turn, match.answer_id, None)


def _apply_q3(turn: Turn, category: str, amount: int | None) -> None:
    profile = turn.profile
    profile.category = category
    profile.amount = amount
    profile.route = "other" if category == "above_20" else "mudra"
    turn.event("question_answered", "q3_amount")
    turn.event("route_decided", profile.route)
    if category == "above_20":
        turn.say("q3_above_mudra")
    elif category == "tarun_plus":
        turn.say("q3_tarun_plus_info")
    _next(turn, "q4_history")


# Q4, Q5


def _q4(turn: Turn) -> None:
    match = _option(turn)
    if match is None:
        return
    if _spoken_or_typed(turn):
        turn.readback("readback_value", "q4_history", match.answer_id, value=_title("q4_history", match.answer_id, turn))
    else:
        _apply_q4(turn, match.answer_id)


def _apply_q4(turn: Turn, history: str) -> None:
    turn.profile.loan_history = history
    turn.event("question_answered", "q4_history")
    if history == "running":
        turn.say("q4_running_note")
    elif history == "trouble":
        turn.say("q4_trouble_followup")
    _next(turn, "q5_business_type")


def _q5(turn: Turn) -> None:
    match = _option(turn)
    if match is None:
        return
    opc = match.answer_id == "company" and match.value == "opc"  # the language model marks "one person company"
    if _spoken_or_typed(turn):
        turn.readback("readback_value", "q5_business_type", match.answer_id, value=_title("q5_business_type", match.answer_id, turn))
        turn.data["pending"]["opc"] = opc
    else:
        _apply_q5(turn, match.answer_id, opc)


def _apply_q5(turn: Turn, business_type: str, opc: bool = False) -> None:
    turn.profile.business_type = business_type
    turn.event("question_answered", "q5_business_type")
    if opc:
        turn.say("bt_opc_note")
    if changing(turn):
        _finish_change(turn)
    else:
        turn.go("S2")


# Read-backs


def _readback(turn: Turn) -> None:
    match = turn.answer()
    if match is None:
        turn.not_understood()
        return
    pending = turn.pending()
    if match.answer_id != "yes":
        turn.event("misheard_corrected", pending.get("step"))
        turn.reask_pending()
        return
    turn.data.pop("pending", None)
    option, step = pending["option"], pending["step"]
    if step == "q1_sector":
        _apply_q1(turn, option)
    elif step == "q2_purpose":
        _apply_q2(turn, option)
    elif step == "q3_amount":
        _apply_q3(turn, option, pending.get("value"))
    elif step == "q4_history":
        _apply_q4(turn, option)
    elif step == "q5_business_type":
        _apply_q5(turn, option, bool(pending.get("opc")))


READBACKS = ("readback_value", "q2_readback", "q3_readback")
STEPS = {
    "q1_sector": _q1,
    "q2_purpose_agri": _q2_agri,
    "agri_also_business": _agri_also,
    "q2_purpose": _q2,
    "q3_amount": _q3,
    "q4_history": _q4,
    "q5_business_type": _q5,
    "agri_end": enter,
}
