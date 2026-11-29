"""S0 Start (02_USER_FLOW.md, canonical spec 3): language first, trust line, consent, talking mode.

The first reply on every entry path carries the greeting and the trust line (spec 3.1):

    picker       greeting + trust_line (in FALLBACK_LANGUAGES: Hindi and English) + language_ask
    auto-detect  greeting + trust_line + lang_autodetect_confirm, all in the detected language
                 (Kriti, 29 Nov: only when certain; see app/nlu/language.py)

Each composes into one bubble, so one voice note + one list or button message
(rules.flow.s0_max_messages). After the language (intake.json entry_paths.post_selection, with
Kriti's 29 Nov "one combined bubble"): trust_line + welcome + trust_promise + consent_ask in his
language. Then mode_ask, then S1 (lang_note + q1_sector).

With ENABLE_LANE_A off this stays the foundation stub: every message gets the greeting.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.content import FALLBACK_LANGUAGES
from app.engine.common import enabled, language_name
from app.models import utcnow
from app.nlu.language import detected_language

if TYPE_CHECKING:
    from app.engine.core import Turn


def enter(turn: Turn) -> None:
    first_message(turn)


def handle(turn: Turn) -> None:
    if not enabled():
        turn.say("greeting")
        return
    step = turn.step
    if turn.user.language is None and step not in ("language_ask", "lang_autodetect_confirm"):
        first_message(turn)
        return
    STEPS.get(step, _restart)(turn)


def first_message(turn: Turn) -> None:
    languages = turn.content.languages
    heard = turn.transcript.language if turn.transcript else None
    detected = detected_language(turn.text, heard, languages)
    if detected:
        turn.data["detected_language"] = detected
        turn.say("greeting", lang=detected)
        turn.say("trust_line", lang=detected)
        turn.ask("lang_autodetect_confirm", lang=detected, language_name=language_name(detected))
        return
    for lang in FALLBACK_LANGUAGES:
        turn.say("greeting", lang=lang)
        turn.say("trust_line", lang=lang)
    turn.ask("language_ask")


def _language_ask(turn: Turn) -> None:
    match = turn.answer()
    if match is None or match.answer_id not in turn.content.languages:
        turn.not_understood()
        return
    _set_language(turn, match.answer_id)


def _autodetect_confirm(turn: Turn) -> None:
    match = turn.answer()
    if match is None:
        turn.not_understood()
        return
    if match.answer_id == "yes":
        _set_language(turn, turn.data.get("detected_language") or turn.lang)
    else:
        turn.ask("language_ask", lang=turn.data.get("detected_language"))


def _set_language(turn: Turn, lang: str) -> None:
    turn.user.language = lang
    turn.event("language_changed", lang)
    turn.say("trust_line")
    turn.say("welcome")
    turn.say("trust_promise")
    turn.ask("consent_ask")


def _consent(turn: Turn) -> None:
    match = turn.answer()
    if match is None:
        turn.not_understood()
        return
    if match.answer_id == "start":
        turn.user.consent_at = utcnow()
        turn.event("consent_given")
        turn.ask("mode_ask")
    elif match.answer_id == "explain":
        turn.say("explain_more")
        turn.ask("consent_ask")
    else:  # later
        turn.say("later_ok")
        turn.data["paused"] = True


def _mode(turn: Turn) -> None:
    match = turn.answer()
    if match is None:
        turn.not_understood()
        return
    turn.user.mode = match.answer_id
    turn.go("S1")


def _restart(turn: Turn) -> None:
    turn.ask("consent_ask")


STEPS = {
    "language_ask": _language_ask,
    "lang_autodetect_confirm": _autodetect_confirm,
    "consent_ask": _consent,
    "mode_ask": _mode,
}
