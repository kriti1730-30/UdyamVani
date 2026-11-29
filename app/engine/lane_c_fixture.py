"""STAND-IN for Lane C's S4 (checks) and S5 (filing), used until app/engine/s4_checks.py and
s5_filing.py define enter(turn) and handle(turn). Lane C owns those files; this keeps the
journey running end to end on fixtures.

S4  sync the warnings (ports.checks()), checks_intro, each open warning by bucket with why /
    where / fix from warnings.json (or all_clear), then S5 if he has no filed ITR, else S6.
S5  itr_intro, itr_consent_ask; [Send request] -> a SIMULATED approval, filing and
    e-verification (ports.filing()) -> itr_filed + itr_verified -> S6.

The interface Lane C gets (see app/engine/core.py, class Turn): turn.say / turn.ask /
turn.answer / turn.not_understood / turn.go(stage), turn.profile, turn.snapshot(),
turn.sync_warnings(), turn.data (saved per user).
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING

from app.engine import ports
from app.engine.common import doc_name, find, labels

if TYPE_CHECKING:
    from app.engine.core import Turn
    from app.models import LoanWarning

BUCKET_ORDER = ("fix", "wait", "inform")


def say_warning(turn: Turn, warning: LoanWarning) -> None:
    """warn_fix / warn_wait / warn_inform with why, where and fix from data/warnings.json."""
    entry = find(turn.content.warnings["warnings"], warning.code)
    where = doc_name(warning.where or "") or {"en": entry.get("where") or warning.where or "-"}
    template = turn.content.warnings["buckets"][warning.bucket]["message_template"]
    values = {"why": labels(entry.get("why")), "fix": labels(entry.get("fix"))}
    if template != "warn_wait":
        values["where"] = where
    turn.say(template, **values)


def say_warnings(turn: Turn, warnings: list[LoanWarning]) -> None:
    for warning in sorted(warnings, key=lambda w: BUCKET_ORDER.index(w.bucket)):
        say_warning(turn, warning)


def needs_filing(turn: Turn) -> bool:
    return not turn.data.get("itr_filed") and turn.profile.filed_itr_before is not True


def s4_enter(turn: Turn) -> None:
    warnings = turn.sync_warnings()
    turn.say("checks_intro")
    if warnings:
        say_warnings(turn, warnings)
    else:
        turn.say("all_clear")
    turn.go("S5" if needs_filing(turn) else "S6")


def s4_handle(turn: Turn) -> None:
    s4_enter(turn)


def s5_enter(turn: Turn) -> None:
    if not needs_filing(turn):
        turn.go("S6")
        return
    itr_form = ports.checks().itr_form(turn.snapshot()) or "-"
    turn.say("itr_intro", itr_form=itr_form)
    turn.ask("itr_consent_ask")


def s5_handle(turn: Turn) -> None:
    match = turn.answer()
    if match is None:
        turn.not_understood()
        return
    if match.answer_id != "send":
        turn.say("pause")
        turn.data["paused"] = True
        return
    turn.say("itr_consent_sent")
    outcome = ports.filing().file_return(turn.snapshot())  # SIMULATED approval, filing, e-verification
    turn.say("itr_consent_approved")
    turn.data.update(itr_filed=outcome.filed, itr_verified=outcome.verified, drafts_ready=outcome.drafts_ready,
                     itr_acknowledgement=outcome.acknowledgement, filing_badge=outcome.badge)
    turn.event("itr_filed")
    turn.say("itr_filed", ack=outcome.acknowledgement or "-")
    if outcome.verified:
        turn.event("itr_verified")
        turn.say("itr_verified")
    turn.go("S6")


STAGES = {
    "S4": SimpleNamespace(enter=s4_enter, handle=s4_handle, __name__="lane_c_fixture.S4"),
    "S5": SimpleNamespace(enter=s5_enter, handle=s5_handle, __name__="lane_c_fixture.S5"),
}
