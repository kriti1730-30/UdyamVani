"""S2 Plan, told in advance (02_USER_FLOW.md): he hears every paper he will need and taps to start.

2.1 plan_summary (Mudra) or plan_summary_other (above the Mudra limit)
2.2 plan_docs_list    the general papers in documents.json order (D12 only if Q4 is not "never")
2.3 plan_business_docs the bank documents for his type (business_types.json)
2.4 plan_quotation    term and composite loans only
2.5 plan_timing       the first papers to start today
2.6 plan_bank_will_ask documents.json bank_also_asks_inform_only
2.7 plan_start_ask    [Start] [Later]

The messages compose into as few bubbles as the body limit allows (app/engine/compose.py).
"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING

from app.engine.common import business_type, doc_name, join, labels
from app.engine.s1_questions import category_label, loan_type_label

if TYPE_CHECKING:
    from app.engine.core import Turn

log = logging.getLogger("app.engine")

TIMING_DOCS = ("D1", "D2", "D3", "D4")  # 02, step 2.5: Aadhaar, PAN, (business proof), previous ITR, bank statements


def general_papers(turn: Turn) -> list[str]:
    """The general paper codes he will be asked for, in collection order (L1 is told separately)."""
    order = turn.content.documents["collection_order"]["order"]
    out = []
    for code in order:
        if not code.startswith("D"):
            continue
        if code == "D12" and turn.profile.loan_history in (None, "never"):
            continue
        out.append(code)
    return out


def bank_set_items(type_id: str | None) -> list[dict[str, str]]:
    """Labels of the bank documents for the type: the type's own proof labels named in bank_set.collect.

    business_types.json labels only the identify_any_one items; the rest of bank_set.collect
    (MOA, AOA, Board resolution, partners' or directors' KYC) has no label yet and is left out
    and logged (requested from Lane L).
    """
    btype = business_type(type_id)
    proofs = {item["id"]: labels(item.get("label")) for item in btype.get("identify_any_one", [])}
    found = []
    for entry in btype.get("bank_set", {}).get("collect", []):
        ids = re.findall(r"[a-z]+(?:_[a-z]+)+", entry)
        named = [proofs[i] for i in ids if i in proofs]
        if not named:
            log.info("bank_set item %r for %r has no label in data; left out of plan_business_docs", entry, type_id)
        found.extend(named)
    return found


def bank_extra(turn: Turn) -> list[dict[str, str]]:
    """The inform-only items that apply: 'always', and the amount rule from rules.loan."""
    line = turn.content.rules["loan"]["document_line_amount"]
    amount = turn.profile.amount
    out = []
    for item in turn.content.documents["bank_also_asks_inform_only"]["items"]:
        when = item.get("when", "")
        if when == "always" or (when.startswith("amount >=") and amount is not None and amount >= line):
            out.append(labels(item))
    return out


def enter(turn: Turn) -> None:
    languages = turn.content.languages
    profile = turn.profile
    loan_type = loan_type_label(profile.loan_type)
    if profile.route == "other":
        turn.say("plan_summary_other", loan_type=loan_type)
    else:
        turn.say("plan_summary", category=category_label(profile.category, turn), loan_type=loan_type)
    turn.say("plan_docs_list", doc_list=join((doc_name(c) for c in general_papers(turn)), languages))
    btype = business_type(profile.business_type)
    turn.say("plan_business_docs", type=labels(btype.get("label")), bank_set=join(bank_set_items(profile.business_type), languages))
    if profile.loan_type in ("term", "composite"):
        turn.say("plan_quotation")
    turn.say("plan_timing", first_docs=join((doc_name(c) for c in TIMING_DOCS), languages))
    extra = bank_extra(turn)
    if extra:
        turn.say("plan_bank_will_ask", bank_extra=join(extra, languages))
    turn.ask("plan_start_ask")


def handle(turn: Turn) -> None:
    match = turn.answer()
    if match is None:
        turn.not_understood()
        return
    if match.answer_id == "start_itr":
        turn.go("S3")
    else:
        turn.say("pause")
        turn.data["paused"] = True
