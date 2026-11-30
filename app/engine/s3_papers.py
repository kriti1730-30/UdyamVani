"""S3 ITR stage, papers (02_USER_FLOW.md, 3A-3D): Aadhaar, PAN, business-type proof, the bank
documents for his type, D3 to D14, then the quotation if needed.

Order (locked, documents.json collection_order): D1, D2, TYPE_PROOF, BANK_SET, D3 ... D14, L1,
with the portal login check moved right before D5 (collection_order.before, R1 Q4).

Each paper: does it apply? -> its `ask` message -> [How to get it?] the `how` message ->
a file goes to Lane B (app/engine/ports.documents()) -> `<doc>_received` + doc_received_progress
-> the next paper. "I don't have it" sends the paper's help message, keeps it open on his
checklist and moves on. The checklist lives in the engine state (docs) and in documents /
business_docs.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from app.content import get_content
from app.engine import ports
from app.engine.common import business_type, doc_name, expected_answers, find, is_demo, labels
from app.models import utcnow

if TYPE_CHECKING:
    from app.engine.core import Turn

log = logging.getLogger("app.engine")

LOGIN_CHECK = "LOGIN_CHECK"
SENT_KEEP = 5  # the last files kept on record per paper (what he sent, never the file itself)
DONE = ("received", "verified", "demo", "done")
CLOSED = DONE + ("not_applicable", "dont_have")
MULTI_FILE = ("D9", "D10")  # many bills; [Sent all] closes


# The sequence


def sequence(turn: Turn) -> list[str]:
    order = list(turn.content.documents["collection_order"]["order"])
    before = turn.content.documents["collection_order"].get("before", {})
    for code in before:
        if code in order:
            order.insert(order.index(code), LOGIN_CHECK)
    return order


def doc_entry(code: str, turn: Turn) -> dict[str, Any]:
    return dict(find(turn.content.documents["documents"], code))


def applies(code: str, turn: Turn) -> bool:
    profile = turn.profile
    if code == "D8":
        return profile.gst_registered is True
    if code == "D12":
        return profile.loan_history not in (None, "never")
    if code == "L1":
        return profile.loan_type in ("term", "composite")
    return True


def papers(turn: Turn) -> list[str]:
    """The general papers on his checklist (D1-D14, L1) that apply."""
    return [c for c in sequence(turn) if (c.startswith("D") or c == "L1") and applies(c, turn)]


def progress(turn: Turn) -> tuple[int, int, dict[str, str] | str]:
    """(papers done, papers on his list, the next paper's name) for status and doc_received_progress."""
    docs = turn.docs()
    listed = papers(turn)
    done = sum(1 for c in listed if docs.get(c) in DONE)
    nxt = next((c for c in listed if docs.get(c) not in CLOSED), None)
    return done, len(listed), doc_name(nxt) if nxt else "-"


# Moving through the list


def enter(turn: Turn) -> None:
    turn.say("itr_stage_intro")
    next_item(turn)


def next_item(turn: Turn) -> None:
    docs = turn.docs()
    for code in sequence(turn):
        if docs.get(code):
            continue
        if not applies(code, turn):
            turn.docs()[code] = "not_applicable"
            if code in ("D12", "L1"):
                turn.say("skip_not_needed", doc=doc_name(code))
            if code.startswith("D") or code == "L1":
                turn.set_doc(code, "not_applicable")
            continue
        ask_item(turn, code)
        return
    turn.data.pop("item", None)
    turn.go("S4")


def ask_of(code: str, profile: Any, lang: str) -> tuple[str, dict[str, Any]]:
    """The message that asks him for this paper, and its values (the chat and My progress use it)."""
    content = get_content()
    if code == "TYPE_PROOF":
        return f"bt_proof_ask_{profile.business_type}", {}
    if code == "BANK_SET":
        return f"bank_set_{profile.business_type}", {}
    if code == LOGIN_CHECK:
        return "itr_login_check", {}
    if code == "D4":
        whose = content.text("d4_whose_sole_prop", lang) if profile.business_type == "sole_prop" else \
            content.text("d4_whose_entity", lang, entity=labels(business_type(profile.business_type).get("label")))
        return "d4_ask", {"whose": whose}
    if code == "D8":
        return ("d8_ask_composition" if profile.gst_scheme == "composition" else "d8_ask_regular"), {}
    return find(content.documents["documents"], code)["messages"]["ask"], {}


def ask_item(turn: Turn, code: str) -> None:
    turn.data["item"] = code
    message_id, values = ask_of(code, turn.profile, turn.lang)
    turn.ask(message_id, **values)


# His answer


def handle(turn: Turn) -> None:
    code = turn.data.get("item")
    step = turn.step
    if code is None:
        enter(turn)
        return
    special = SPECIAL_STEPS.get(step)
    if special:
        special(turn, code)
    elif code == "TYPE_PROOF":
        _type_proof_list(turn)
    elif code == "BANK_SET":
        _bank_set(turn)
    elif code == LOGIN_CHECK:
        _login_check(turn)
    else:
        _paper(turn, code)


def _paper(turn: Turn, code: str) -> None:
    if turn.has_file:
        _receive(turn, code)
        return
    match = turn.answer()
    if match is None:
        turn.not_understood()
        return
    entry = doc_entry(code, turn)
    option = match.answer_id
    if option == "how":
        how = entry.get("messages", {}).get("how")
        if how:
            turn.say(how)
        else:
            turn.reask()
    elif option == "done" and code in MULTI_FILE:
        got = turn.data.get("files", {}).get(code, 0)
        _close(turn, code, _got(turn, code) if got else "dont_have")
        next_item(turn)
    elif option in ("dont_have", "no_gst", "done"):
        _dont_have(turn, code, entry)
        next_item(turn)
    else:
        turn.not_understood()


def _dont_have(turn: Turn, code: str, entry: dict[str, Any]) -> None:
    message = entry.get("dont_have", {}).get("message")
    if message:
        turn.say(message)
    _close(turn, code, "dont_have")
    turn.event("paper_dont_have", code)
    if code == "D3":
        turn.profile.filed_itr_before = False
    elif code == "D7":
        turn.profile.gst_registered = False


def _close(turn: Turn, code: str, status: str, **extracted: Any) -> None:
    turn.set_doc(code, status, **extracted)


def _got(turn: Turn, code: str) -> str:
    """"received", or "demo" for the browser chat's labelled demo paper (a paper closed with
    [Sent all] stays "demo" when a demo paper was sent for it)."""
    shown = turn.data.setdefault("demo_papers", [])
    if is_demo(turn.inbound) and code not in shown:
        shown.append(code)
    return "demo" if code in shown else "received"


def _remember(turn: Turn, code: str, outcome: ports.DocOutcome) -> None:
    """What he sent for this paper, for My progress: the file's name, type, size and time and the
    reader that took it (Live or Spec-mock). Never the file, its contents or what was read."""
    inbound = turn.inbound
    sent = turn.data.setdefault("sent", {}).setdefault(code, [])
    sent.append({
        "channel": inbound.channel,
        "message_id": inbound.message_id,
        "filename": inbound.filename,
        "mime": inbound.mime_type,
        "bytes": len(inbound.media or b""),
        "at": utcnow().isoformat(timespec="seconds"),
        "reader": getattr(outcome, "badge", "Spec-mock"),
        "demo": is_demo(inbound),
    })
    del sent[:-SENT_KEEP]


def _receive(turn: Turn, code: str) -> None:
    outcome = ports.documents().receive(code, turn.inbound, turn.snapshot())
    for message_id, values in outcome.messages:
        if turn.content.has_message(message_id):
            turn.say(message_id, **values)
        else:
            log.warning("Lane B asked for message %r, which is not in data/messages.json", message_id)
    status = outcome.status
    if status == "received":
        _remember(turn, code, outcome)
        _received(turn, code, outcome)
    elif status == "wrong" and outcome.code:
        turn.say("doc_wrong", got=doc_name(outcome.code), want=doc_name(code))
    elif status == "needs_password" and not outcome.messages:
        turn.say("doc_password_ask")
    elif status == "password_failed" and not outcome.messages:
        turn.say("doc_password_failed")
    elif status == "tamper_fail" and not outcome.messages:
        turn.say("pdf_tamper_neutral_fail")
    elif not outcome.messages:
        turn.say("doc_unreadable")


def _received(turn: Turn, code: str, outcome: ports.DocOutcome) -> None:
    files = turn.data.setdefault("files", {})
    files[code] = files.get(code, 0) + 1
    turn.event("paper_received", code)
    if code == "D3":
        turn.profile.filed_itr_before = True
    elif code == "D7":
        turn.profile.gst_registered = True
        if outcome.fields.get("scheme") == "composition":
            turn.profile.gst_scheme = "composition"
    received = doc_entry(code, turn).get("messages", {}).get("received")
    said = False
    if received:
        try:
            turn.say(received, **ports.as_values(outcome.fields))
            said = True
        except KeyError:  # the extraction did not give every value this message needs
            log.info("%s: %r needs values the document port did not give", code, received)
    if code in MULTI_FILE:
        if said and turn.replies[-1].buttons:  # d9_received asks "Is that right?"
            turn.state.step = received
        else:
            turn.reask()  # wait for more bills or [Sent all]
        turn.set_doc(code, _got(turn, code), **outcome.fields)
        return
    _close(turn, code, _got(turn, code), **outcome.fields)
    done, total, _ = progress(turn)
    turn.say("doc_received_progress", doc=doc_name(code), done=done, total=total)
    next_item(turn)


def _bill_readback(turn: Turn, code: str) -> None:
    match = turn.answer()
    if match is None:
        turn.not_understood()
        return
    turn.ask(doc_entry(code, turn)["messages"]["ask"])  # yes: next bill; no: send it again


# Business-type proof (3.3-3.5)


def _proof_label(turn: Turn, proof: str) -> dict[str, str]:
    btype = business_type(turn.profile.business_type)
    return labels(find(btype.get("identify_any_one", []), proof).get("label"))


def _type_proof_list(turn: Turn) -> None:
    if turn.has_file:
        turn.data["proof"] = None
        _proof_file(turn)
        return
    match = turn.answer()
    if match is None:
        turn.not_understood()
        return
    if match.answer_id == "none":
        turn.say("bt_none_sole_prop" if turn.profile.business_type == "sole_prop" else "bt_none_other")
        turn.reask()
        return
    turn.data["proof"] = match.answer_id
    turn.ask("bt_proof_send", proof=_proof_label(turn, match.answer_id))


def _proof_send(turn: Turn, code: str) -> None:
    if turn.has_file or turn.text.strip():
        _proof_file(turn)
    else:
        turn.not_understood()


def _proof_file(turn: Turn) -> None:
    if not turn.has_file and not any(ch.isdigit() for ch in turn.text):
        turn.not_understood()  # FIXTURE: Lane B validates GSTIN, CIN, LLPIN and Udyam numbers
        return
    outcome = ports.documents().receive("TYPE_PROOF", turn.inbound, turn.snapshot()) if turn.has_file else \
        ports.DocOutcome("received", code="TYPE_PROOF")
    if outcome.status != "received":
        turn.say("doc_unreadable")
        return
    if turn.has_file:
        _remember(turn, "TYPE_PROOF", outcome)
    detected = outcome.fields.get("business_type")
    selected = turn.profile.business_type
    if detected and detected != selected:
        turn.data["detected_type"] = detected
        turn.ask("bt_proof_wrong_type", detected_doc=labels(outcome.fields.get("doc_label") or {}) or "-",
                 detected_type=labels(business_type(detected).get("label")),
                 selected_type=labels(business_type(selected).get("label")))
        return
    _proof_ok(turn, outcome.fields)


def _proof_ok(turn: Turn, fields: dict[str, Any]) -> None:
    btype = business_type(turn.profile.business_type)
    itr_form = ports.checks().itr_form(turn.snapshot()) or "-"
    turn.say("bt_proof_ok", type=labels(btype.get("label")), itr_form=itr_form)
    turn.set_doc("TYPE_PROOF", _got(turn, "TYPE_PROOF"), item=turn.data.get("proof") or "type_proof")
    turn.event("paper_received", "TYPE_PROOF")
    next_item(turn)


def _wrong_type(turn: Turn, code: str) -> None:
    match = turn.answer()
    if match is None:
        turn.not_understood()
        return
    if match.answer_id == "switch":
        turn.profile.business_type = turn.data.pop("detected_type")
        turn.event("business_type_switched", turn.profile.business_type)
        _proof_ok(turn, {})
    else:
        turn.ask("bt_proof_send", proof=_proof_label(turn, turn.data.get("proof") or ""))


# Bank documents for his type (3.6-3.7)


def _bank_set(turn: Turn) -> None:
    sole = turn.profile.business_type == "sole_prop"
    if turn.has_file:
        outcome = ports.documents().receive("BANK_SET", turn.inbound, turn.snapshot())
        if outcome.status != "received":
            turn.say("doc_unreadable")
            return
        _remember(turn, "BANK_SET", outcome)
        turn.event("paper_received", "BANK_SET")
        if sole:
            turn.set_doc("BANK_SET", _got(turn, "BANK_SET"), item="second_proof")
            turn.say("bank_set_done")
            next_item(turn)
        else:
            files = turn.data.setdefault("files", {})
            files["BANK_SET"] = files.get("BANK_SET", 0) + 1
            _got(turn, "BANK_SET")  # remember a demo paper for [All sent]
        return
    # A partnership, LLP or company sends several items and closes with "All sent" (kyc_person_ask).
    match = turn.answer(extra=[] if sole else expected_answers("kyc_person_ask"))
    if match is None:
        turn.not_understood()
        return
    if match.answer_id == "dont_have":
        turn.set_doc("BANK_SET", "dont_have", item="second_proof")
        turn.event("paper_dont_have", "BANK_SET")
        next_item(turn)
    elif match.answer_id == "all_sent":
        got = turn.data.get("files", {}).get("BANK_SET", 0)
        turn.set_doc("BANK_SET", _got(turn, "BANK_SET") if got else "dont_have", item="bank_set")
        if got:
            turn.say("bank_set_done")
        next_item(turn)
    else:
        turn.not_understood()


# Portal login before D5 / D6 (R1 Q4)


def _login_check(turn: Turn) -> None:
    match = turn.answer()
    if match is None:
        turn.not_understood()
        return
    if match.answer_id == "yes":
        turn.docs()[LOGIN_CHECK] = "done"
        next_item(turn)
        return
    _register(turn)


def _register(turn: Turn) -> None:
    individual = turn.profile.business_type == "sole_prop"
    turn.say("itr_register_guide" if individual else "itr_register_entity")
    turn.ask("itr_register_done_ask")


def _register_done(turn: Turn, code: str) -> None:
    match = turn.answer()
    if match is None:
        turn.not_understood()
        return
    if match.answer_id == "done":
        turn.docs()[LOGIN_CHECK] = "done"
        next_item(turn)
    else:
        _register(turn)


SPECIAL_STEPS = {
    "bt_proof_send": _proof_send,
    "bt_proof_wrong_type": _wrong_type,
    "itr_register_done_ask": _register_done,
    "d9_received": _bill_readback,
}
