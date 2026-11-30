"""Read and update the rows the pages show. Public reads do not write."""

from __future__ import annotations

import calendar
import secrets
from dataclasses import dataclass
from datetime import datetime
from types import SimpleNamespace
from typing import Any

from sqlalchemy import text
from sqlmodel import select

from app.db import session_scope
from app.models import (
    BusinessDoc,
    Document,
    Itr,
    LoanWarning,
    MessageLog,
    Profile,
    Reminder,
    User,
    new_status_token,
    utcnow,
)
from app.pages.data import (
    DONE_STATUSES,
    SKIPPED_STATUSES,
    catalogue_documents,
    handoff_levels,
    loan_page,
    paper_state,
    paper_state_label,
    pick,
    provenance_catalogue,
    text as message_text,
    warning_entry,
)


@dataclass(frozen=True)
class Person:
    """Fields a page may show. Loaded before the session closes."""

    id: int
    language: str | None
    stage: str
    deleted_at: datetime | None
    status_token: str
    first_name: str | None = None  # shown only to the case's own browser, never on a shared link
    channel: str = "web"
    web_session: str | None = None


def _person(user: User) -> Person:
    return Person(
        id=int(user.id),
        language=user.language,
        stage=user.stage,
        deleted_at=user.deleted_at,
        status_token=user.status_token,
        first_name=user.first_name,
        channel=user.channel,
        web_session=user.web_session,
    )


def user_by_id(user_id: int) -> Person | None:
    with session_scope() as db:
        user = db.get(User, user_id)
        return None if user is None else _person(user)


def web_user(session: str) -> Person | None:
    with session_scope() as db:
        user = db.exec(select(User).where(User.web_session == session)).first()
        return None if user is None else _person(user)


def user_by_token(token: str) -> Person | None:
    with session_scope() as db:
        user = db.exec(select(User).where(User.status_token == token)).first()
        return None if user is None else _person(user)


def link_case(token: str) -> str | None:
    """Open his WhatsApp case in this browser: the case gets a fresh browser session, so the
    browser chat continues the same user, with his answers, papers and stage. Returns it."""
    session = secrets.token_urlsafe(16)
    with session_scope() as db:
        user = db.exec(select(User).where(User.status_token == token)).first()
        if user is None or user.deleted_at is not None:
            return None
        user.web_session = session
        db.add(user)
    return session


def engine_state(user_id: int) -> tuple[str | None, dict[str, Any]]:
    """(the step the engine waits on, its working data). Read only; (None, {}) before the engine ran."""
    import json

    with session_scope() as db:
        try:
            row = db.execute(text("SELECT step, data FROM engine_state WHERE user_id = :id"), {"id": user_id}).first()
        except Exception:  # the engine has not made its table yet
            return None, {}
        if row is None:
            return None, {}
        data = row[1]
        if isinstance(data, str):
            data = json.loads(data or "{}")
        return row[0], dict(data or {})


def current_step(user_id: int) -> str | None:
    """The step he is answering: the engine's waiting step, else the last message we sent."""
    step, _data = engine_state(user_id)
    if step:
        return step
    with session_scope() as db:
        row = db.exec(
            select(MessageLog)
            .where(MessageLog.user_id == user_id, MessageLog.direction == "out")
            .order_by(MessageLog.id.desc())
        ).first()
        return None if row is None else row.message_id


def answers_of(user_id: int) -> dict[str, Any]:
    """His answers to the five questions, as saved in profile."""
    with session_scope() as db:
        profile = db.get(Profile, user_id)
        if profile is None:
            return {}
        return {
            "sector": profile.sector,
            "agri_purpose": profile.agri_purpose,
            "loan_type": profile.loan_type,
            "amount": profile.amount,
            "category": profile.category,
            "loan_history": profile.loan_history,
            "business_type": profile.business_type,
            "filed_itr_before": profile.filed_itr_before,
            "route": profile.route,
        }


def itr_progress(user_id: int) -> dict[str, Any]:
    """Where his ITR filing is: the itr row and the engine's filing flags. No PAN, no figures."""
    _step, data = engine_state(user_id)
    with session_scope() as db:
        itr = db.get(Itr, user_id)
        profile = db.get(Profile, user_id)
        row = None if itr is None else {
            "requested": itr.requested_at is not None or bool(itr.client_status),
            "approved": itr.approved_at is not None,
            "filed": itr.filed_at is not None,
            "verified": itr.verified_at is not None,
            "ack_no": itr.ack_no,
        }
        filed_before = None if profile is None else profile.filed_itr_before
    row = row or {"requested": False, "approved": False, "filed": False, "verified": False, "ack_no": None}
    row["filed"] = row["filed"] or bool(data.get("itr_filed"))
    row["verified"] = row["verified"] or bool(data.get("itr_verified"))
    row["filed_before"] = filed_before
    row["readiness"] = data.get("readiness")
    return row


def set_web_language(session: str, lang: str) -> int:
    """Find or create the browser user and store the chosen language. Does not greet."""
    with session_scope() as db:
        user = db.exec(select(User).where(User.web_session == session)).first()
        if user is None:
            user = User(channel="web", web_session=session, language=lang)
            db.add(user)
        else:
            user.language = lang
            db.add(user)
        db.flush()
        return int(user.id)


def has_outbound(user_id: int) -> bool:
    with session_scope() as db:
        row = db.exec(
            select(MessageLog).where(MessageLog.user_id == user_id, MessageLog.direction == "out")
        ).first()
        return row is not None


def log_outbound(user_id: int, message_id: str, body: str, lang: str) -> None:
    with session_scope() as db:
        db.add(
            MessageLog(
                user_id=user_id,
                direction="out",
                type="text",
                message_id=message_id,
                text=body,
                language=lang,
            )
        )


def thread_messages(user_id: int) -> list[dict[str, Any]]:
    """The chat, oldest first. Empty rows (the language post) are left out."""
    with session_scope() as db:
        rows = db.exec(
            select(MessageLog).where(MessageLog.user_id == user_id).order_by(MessageLog.id)
        ).all()
        thread = []
        for row in rows:
            shown = row.text or row.transcript or ""
            if not shown.strip():
                continue
            thread.append(
                {
                    "log_id": row.id,
                    "message_id": row.message_id,
                    "text": shown,
                    "direction": row.direction,
                    "type": row.type,
                    "replay": f"/try/replay/{row.id}" if row.direction == "out" and row.text else "",
                }
            )
        return thread


def heard(session: str, message_id: str) -> dict[str, str] | None:
    """What the page shows as his own bubble for one inbound message: his words, or what we heard."""
    with session_scope() as db:
        user = db.exec(select(User).where(User.web_session == session)).first()
        if user is None:
            return None
        row = db.exec(
            select(MessageLog)
            .where(MessageLog.user_id == user.id, MessageLog.direction == "in", MessageLog.message_id == message_id)
            .order_by(MessageLog.id.desc())
        ).first()
        if row is None:
            return None
        return {"type": row.type, "text": row.text or row.transcript or ""}


def outbound_for_replay(session: str, log_id: int) -> tuple[str, str] | None:
    with session_scope() as db:
        user = db.exec(select(User).where(User.web_session == session)).first()
        log = db.get(MessageLog, log_id)
        if user is None or log is None or log.user_id != user.id or log.direction != "out" or not log.text:
            return None
        return log.text, log.language or user.language or "hi"


def document_rows(user_id: int, *, include_extracted: bool = False) -> list[dict[str, Any]]:
    """Checklist rows. The public page does not select extracted fields or file paths."""
    with session_scope() as db:
        columns = {row[1] for row in db.execute(text("PRAGMA table_info(documents)"))}
        provenance = "provenance_level" if "provenance_level" in columns else "NULL"
        verification = "verification_status" if "verification_status" in columns else "NULL"
        extracted = "extracted_json" if include_extracted and "extracted_json" in columns else "NULL"
        sql = (
            f"SELECT id, code, status, {provenance} AS provenance_level, "
            f"{verification} AS verification_status, {extracted} AS extracted_json "
            "FROM documents WHERE user_id = :user_id ORDER BY id"
        )
        return [dict(row) for row in db.execute(text(sql), {"user_id": user_id}).mappings()]


def message_count(user_id: int) -> int:
    """How many messages his chat holds, both ways."""
    with session_scope() as db:
        row = db.execute(text("SELECT COUNT(*) FROM messages_log WHERE user_id = :id"), {"id": user_id}).first()
        return int(row[0]) if row else 0


def case_dates(user_id: int) -> dict[str, datetime | None]:
    """When his case started, his last message, and when his loan was approved (for deletion dates)."""
    with session_scope() as db:
        user = db.get(User, user_id)
        if user is None:
            return {"created_at": None, "last_inbound_at": None, "loan_approved_at": None}
        return {"created_at": user.created_at, "last_inbound_at": user.last_inbound_at,
                "loan_approved_at": user.loan_approved_at}


def open_warnings(user_id: int) -> list[dict[str, Any]]:
    with session_scope() as db:
        rows = db.exec(
            select(LoanWarning).where(LoanWarning.user_id == user_id, LoanWarning.status == "open")
        ).all()
        return [{"code": row.code, "where": row.where} for row in rows]


def profile_route(user_id: int) -> str | None:
    with session_scope() as db:
        profile = db.get(Profile, user_id)
        return None if profile is None else profile.route


def profile_of(user_id: int) -> SimpleNamespace:
    """His profile as plain values (None everywhere before the questions), for the engine's rules."""
    with session_scope() as db:
        profile = db.get(Profile, user_id)
        values = {} if profile is None else profile.model_dump()
    return SimpleNamespace(**{name: values.get(name) for name in Profile.model_fields})


def paper_records(user_id: int) -> dict[str, dict[str, Any]]:
    """Each paper's stored status and the time it came. Never extracted fields or file paths."""
    found: dict[str, dict[str, Any]] = {}
    with session_scope() as db:
        rows = db.execute(text("SELECT code, status, received_at FROM documents WHERE user_id = :id ORDER BY id"),
                          {"id": user_id}).mappings()
        for row in rows:
            found[row["code"]] = {"status": row["status"], "received_at": row["received_at"]}
        kinds = db.execute(text("SELECT kind, status FROM business_docs WHERE user_id = :id ORDER BY id"),
                           {"id": user_id}).mappings()
        for row in kinds:
            code = {"type_proof": "TYPE_PROOF", "bank_set": "BANK_SET"}.get(row["kind"])
            if code:
                found[code] = {"status": row["status"], "received_at": None}
    return found


def status_view(user: User, lang: str, *, helper: bool = False) -> dict[str, Any]:
    """PII-free status: no name, no PAN, no extracted fields, no file path.

    papers: his checklist in the order the chat asks for it (app.pages.case). spoken: the clips
    the page can play, in this order: the summary, what to do now (never on a helper's link),
    each warning's why and fix, then one clip per paper (its ask and how-to, at paper["clip"]).
    The page's Listen plays the first main_clips of them.
    """
    from app.pages import case

    papers = case.paper_rows(user, lang)
    done = sum(1 for paper in papers if paper["state"] == "done")
    upcoming = next((paper for paper in papers if paper["state"] == "current"), None) or next(
        (paper for paper in papers if paper["state"] == "pending"), None)
    now = None if helper else case.now_card(user, lang)
    warnings = []
    for warning in open_warnings(user.id):
        entry = warning_entry(warning["code"])
        if entry is None:
            continue
        warnings.append(
            {
                "code": warning["code"],
                "where": entry.get("where") or warning["where"] or "",
                "why": pick(entry.get("why"), lang),
                "fix": pick(entry.get("fix"), lang),
            }
        )
    if upcoming is None:
        summary = message_text("all_clear", lang)
    else:
        summary = message_text(
            "status",
            lang,
            done=done,
            total=len(papers),
            next=upcoming["name"],
            warnings_count=len(warnings),
        )
    spoken = [summary]
    if now is not None:
        now["clip"] = len(spoken)
        spoken.append(now["speech"])
    for warning in warnings:
        spoken.extend(part for part in (warning["why"], warning["fix"]) if part.strip())
    main_clips = len(spoken)
    for paper in papers:
        paper["clip"] = None
        if paper["speech"].strip():
            paper["clip"] = len(spoken)
            spoken.append(paper["speech"])
    return {
        "stage": user.stage,
        "summary": summary,
        "papers": papers,
        "done": done,
        "now": now,
        "warnings": warnings,
        "loan_url": loan_page(user.stage, profile_route(user.id)),
        "spoken": spoken,
        "main_clips": main_clips,
    }


def handoff_view(user: User, lang: str) -> dict[str, Any]:
    catalogue = {item["code"]: item for item in catalogue_documents()}
    levels = handoff_levels()
    described = provenance_catalogue()
    rows = []
    d4_levels: list[str | None] = []
    for row in document_rows(user.id):
        level = row.get("provenance_level")
        item = catalogue.get(row["code"], {})
        if row["code"] == "D4":
            d4_levels.append(level)
        rows.append(
            {
                "code": row["code"],
                "name": pick(item.get("name"), lang) if item else row["code"],
                "status": row["status"],
                "level": level,
                "meaning": described.get(level, "") if level else "",
                "verification": row.get("verification_status"),
            }
        )
    ready = bool(d4_levels) and all(level in levels for level in d4_levels)
    return {
        "rows": rows,
        "ready": ready,
        "failure": "" if ready else described.get("failure", ""),
        "spoken": _handoff_spoken(rows, ready, described),
    }


def _handoff_spoken(rows: list[dict[str, Any]], ready: bool, described: dict[str, Any]) -> list[str]:
    spoken = []
    for row in rows:
        level = row["level"] or ""
        meaning = row["meaning"] or ""
        spoken.append(" ".join(part for part in (row["code"], level, meaning) if part))
    if not ready and described.get("failure"):
        spoken.append(str(described["failure"]))
    return spoken


def itr_for(user_id: int) -> dict[str, Any] | None:
    with session_scope() as db:
        itr = db.get(Itr, user_id)
        if itr is None:
            return None
        return {
            "approved_at": itr.approved_at,
            "ack_no": itr.ack_no,
            "client_status": itr.client_status,
        }


def approve_itr(user_id: int) -> bool:
    """Record the borrower's Approve tap. Returns False when there is no request."""
    with session_scope() as db:
        itr = db.get(Itr, user_id)
        if itr is None or itr.approved_at is not None:
            return itr is not None and itr.approved_at is not None
        itr.approved_at = utcnow()
        itr.client_status = "approved"
        db.add(itr)
        return True


def filing_view(user: User | None, lang: str) -> dict[str, Any]:
    """One borrower's simulation. Never a list of other people."""
    from app.pages.data import simulated_ack_label

    label = simulated_ack_label()
    spoken = ["Filing simulation"]
    empty = {
        "pending": False,
        "approved": False,
        "approved_text": "",
        "ack_no": None,
        "ack_label": label,
        "spoken": spoken,
    }
    if user is None:
        return empty
    itr = itr_for(user.id)
    if itr is None:
        return empty
    approved = itr["approved_at"] is not None
    approved_text = message_text("itr_consent_approved", lang) if approved else ""
    if approved_text:
        spoken.append(approved_text)
    if itr["ack_no"]:
        spoken.append(f"{label} {itr['ack_no']}")
    return {
        "pending": not approved,
        "approved": approved,
        "approved_text": approved_text,
        "ack_no": itr["ack_no"],
        "ack_label": label,
        "client_status": itr["client_status"],
        "spoken": list(spoken),
    }


def shift_month(value: datetime, months: int) -> datetime:
    index = value.month - 1 + months
    year = value.year + index // 12
    month = index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def fast_forward(user_id: int) -> int:
    """Move unsent reminders one month earlier, which is a one-month fast-forward."""
    with session_scope() as db:
        rows = db.exec(select(Reminder).where(Reminder.user_id == user_id, Reminder.sent_at.is_(None))).all()
        for row in rows:
            row.due_at = shift_month(row.due_at, -1)
            db.add(row)
        return len(rows)


def reset_user(user_id: int) -> bool:
    """Clear one demo user's case and return him to S0. Consents stay; they are immutable."""
    with session_scope() as db:
        user = db.get(User, user_id)
        if user is None:
            return False
        for model in (MessageLog, Reminder, LoanWarning, Document, BusinessDoc):
            for row in db.exec(select(model).where(model.user_id == user_id)).all():
                db.delete(row)
        itr = db.get(Itr, user_id)
        if itr is not None:
            db.delete(itr)
        profile = db.get(Profile, user_id)
        if profile is not None:
            db.delete(profile)
        user.stage = "S0"
        user.loan_approved_at = None
        user.consent_at = None
        user.first_name = None
        user.status_token = new_status_token()
        db.add(user)
        return True


def admin_snapshot() -> list[dict[str, Any]]:
    """Operator view. PAN columns are left out."""
    with session_scope() as db:
        users = db.exec(select(User).order_by(User.id)).all()
        snapshot = []
        for user in users:
            logs = db.exec(
                select(MessageLog).where(MessageLog.user_id == user.id).order_by(MessageLog.id)
            ).all()
            profile = db.get(Profile, user.id)
            itr = db.get(Itr, user.id)
            warnings = db.exec(select(LoanWarning).where(LoanWarning.user_id == user.id)).all()
            reminders = db.exec(select(Reminder).where(Reminder.user_id == user.id)).all()
            snapshot.append(
                {
                    "id": user.id,
                    "channel": user.channel,
                    "language": user.language,
                    "stage": user.stage,
                    "first_name": user.first_name,
                    "status_token": user.status_token,
                    "profile": _profile_dict(profile),
                    "timeline": [
                        {
                            "direction": log.direction,
                            "type": log.type,
                            "text": log.text,
                            "transcript": log.transcript,
                            "at": log.created_at,
                        }
                        for log in logs[-50:]
                    ],
                    "papers": document_rows(user.id, include_extracted=True),
                    "warnings": [
                        {"code": warning.code, "bucket": warning.bucket, "status": warning.status, "where": warning.where}
                        for warning in warnings
                    ],
                    "itr": None
                    if itr is None
                    else {
                        "form": itr.form,
                        "client_status": itr.client_status,
                        "ack_no": itr.ack_no,
                        "approved_at": itr.approved_at,
                        "filed_at": itr.filed_at,
                        "verified_at": itr.verified_at,
                    },
                    "reminders": [
                        {"kind": reminder.kind, "due_at": reminder.due_at, "sent_at": reminder.sent_at, "template": reminder.template_name}
                        for reminder in reminders
                    ],
                }
            )
        return snapshot


def _profile_dict(profile: Profile | None) -> dict[str, Any] | None:
    if profile is None:
        return None
    return {
        "sector": profile.sector,
        "loan_type": profile.loan_type,
        "amount": profile.amount,
        "category": profile.category,
        "route": profile.route,
        "business_type": profile.business_type,
    }
