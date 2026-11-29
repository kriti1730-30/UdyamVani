"""S6 Loan-ready (02_USER_FLOW.md): no blocking warning left; JanSamarth link sent.

Loan-ready when every applicable paper is in or has its help path, no fix or wait warning is
open (warnings.json buckets.blocks_loan_ready), and the ITR, if needed, is filed and verified.

The readiness result is saved per user (readiness(user_id)) for the status page, the lender
handoff and /admin. A first-time filer at or above rules.loan.document_line_amount gets the
documents.json first_time_financials package; the missing second year is inform-only.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.config import get_settings
from app.engine import ports
from app.engine.s1_questions import category_label, loan_type_label

if TYPE_CHECKING:
    from app.engine.core import Turn
    from app.models import LoanWarning


def build_readiness(turn: Turn, warnings: list[LoanWarning]) -> dict[str, Any]:
    content = turn.content
    buckets = content.warnings["buckets"]
    blocking = [w.code for w in warnings if buckets[w.bucket]["blocks_loan_ready"]]
    profile = turn.profile
    line = content.rules["loan"]["document_line_amount"]
    first_time = profile.filed_itr_before is False and profile.amount is not None and profile.amount >= line
    ftf = content.documents["first_time_financials"]
    itr_needed = profile.filed_itr_before is not True
    itr_done = bool(turn.data.get("itr_filed")) and bool(turn.data.get("itr_verified"))
    return {
        "ready": not blocking and (itr_done or not itr_needed),
        "route": profile.route,
        "category": profile.category,
        "loan_type": profile.loan_type,
        "business_type": profile.business_type,
        "blocking": blocking,
        "inform": [w.code for w in warnings if not buckets[w.bucket]["blocks_loan_ready"]],
        "papers": dict(turn.docs()),
        "itr": {"needed": itr_needed, "filed": bool(turn.data.get("itr_filed")),
                "verified": bool(turn.data.get("itr_verified")),
                "acknowledgement": turn.data.get("itr_acknowledgement"),
                "badge": turn.data.get("filing_badge")},
        "first_time_financials": first_time,
        "package": list(ftf["readiness"]) if first_time else [],
        "missing_second_year": ftf["missing_second_year"] if first_time else None,
        "next_filing": ftf["next_filing"] if first_time else None,
        "badges": {"checks": getattr(ports.checks(), "badge", "Spec-mock"),
                   "documents": getattr(ports.documents(), "badge", "Spec-mock")},
    }


def readiness(user_id: int) -> dict[str, Any] | None:
    """The last readiness result for a user, or None before S6."""
    from app.db import session_scope
    from app.engine import state

    state.ensure_table()
    with session_scope() as db:
        row = db.get(state.EngineState, user_id)
        return None if row is None else (row.data or {}).get("readiness")


def status_url(turn: Turn) -> str:
    return f"{get_settings().public_base_url.rstrip('/')}/s/{turn.user.status_token}"


def enter(turn: Turn) -> None:
    from app.engine.lane_c_fixture import say_warnings

    warnings = turn.sync_warnings()
    result = build_readiness(turn, warnings)
    turn.data["readiness"] = result
    if not result["ready"]:
        blocking = [w for w in warnings if w.code in result["blocking"]]
        say_warnings(turn, blocking)
        turn.state.step = None
        return
    turn.event("loan_ready", turn.profile.route)
    routes = turn.content.intake["routes"]
    loan_type = loan_type_label(turn.profile.loan_type)
    if turn.profile.route == "other":
        turn.say("loan_ready_other", loan_type=loan_type, url=routes["other_business_schemes"]["page"])
    else:
        turn.say("loan_ready", category=category_label(turn.profile.category, turn), loan_type=loan_type,
                 url=routes["mudra"]["page"])
    turn.say("status_link", status_url=status_url(turn))
    turn.ask("ask_applied")


def handle(turn: Turn) -> None:
    if turn.step != "ask_applied":
        enter(turn)
        return
    match = turn.answer()
    if match is None:
        turn.not_understood()
        return
    if match.answer_id == "applied":
        turn.say("applied_ok")
        turn.user.stage = "S7"
        turn.state.step = None
    elif match.answer_id == "help":
        turn.say("helper_share")
        enter(turn)
    else:
        turn.say("pause")
        turn.data["paused"] = True
