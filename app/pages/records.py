"""Read and update the rows the pages show. Public reads do not write."""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import datetime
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
    HELP_STATUSES,
    SKIPPED_STATUSES,
    STAGE_ORDER,
    catalogue_documents,
    handoff_levels,
    loan_page,
    mudra_category,
    pick,
    provenance_catalogue,
    reply_label,
    safe_text,
    site_label,
    stage_label,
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
    first_name: str | None


def _person(user: User) -> Person:
    return Person(
        id=int(user.id),
        language=user.language,
        stage=user.stage,
        deleted_at=user.deleted_at,
        status_token=user.status_token,
        first_name=user.first_name,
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


def thread_messages(user_id: int, lang: str) -> list[dict[str, Any]]:
    """The chat, oldest first. Empty rows (the language post) are left out."""
    with session_scope() as db:
        rows = db.exec(
            select(MessageLog).where(MessageLog.user_id == user_id).order_by(MessageLog.id)
        ).all()
        thread = []
        for row in rows:
            shown = row.text or row.transcript or ""
            if row.direction == "in":
                shown = reply_label(shown, lang)
            if not shown.strip():
                continue
            thread.append(
                {
                    "log_id": row.id,
                    "message_id": row.message_id,
                    "text": shown,
                    "direction": row.direction,
                    "replay": f"/try/replay/{row.id}" if row.direction == "out" and row.text else "",
                }
            )
        return thread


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


def _bucket(status: str) -> str:
    if status in DONE_STATUSES:
        return "done"
    if status in SKIPPED_STATUSES:
        return "not_needed"
    if status in HELP_STATUSES:
        return "help"
    return "pending"


def _outside_badge(code: str, provenance: str | None) -> str:
    """A badge only when the paper was fetched from outside. An upload he sent has none."""
    if code != "D4" or provenance != "L1":
        return ""
    from app.pages.badges import integration_status

    for item in integration_status():
        if item["service"] == "aa":
            return str(item["badge"])
    return ""


def status_view(user: User, lang: str) -> dict[str, Any]:
    """Checklist for his own link. First name only: no PAN, no extracted fields, no file path."""
    stored = {row["code"]: row for row in document_rows(user.id)}
    names = {item["code"]: pick(item.get("name"), lang) for item in catalogue_documents()}
    papers = []
    done = 0
    pending_name = None
    grouped: dict[str, list[dict[str, Any]]] = {"done": [], "pending": [], "not_needed": [], "help": []}
    spoken: list[str] = []

    def clip(*parts: object) -> list[int]:
        indexes = []
        for part in parts:
            text = str(part or "").strip()
            if text:
                indexes.append(len(spoken))
                spoken.append(text)
        return indexes

    for item in catalogue_documents():
        row = stored.get(item["code"])
        status = row["status"] if row else "pending"
        bucket = _bucket(status)
        if status in DONE_STATUSES:
            done += 1
        name = names.get(item["code"], "")
        if pending_name is None and bucket == "pending":
            pending_name = name
        help_text = ""
        if bucket == "help":
            dont = item.get("dont_have") if isinstance(item.get("dont_have"), dict) else {}
            help_text = safe_text(str(dont.get("message") or ""), lang)
        provenance = row.get("provenance_level") if row else None
        paper = {
            "code": item["code"],
            "name": name,
            "status": status,
            "bucket": bucket,
            "help": help_text,
            "badge": _outside_badge(item["code"], provenance),
        }
        papers.append(paper)
        grouped[bucket].append(paper)
    warnings = []
    for warning in open_warnings(user.id):
        entry = warning_entry(warning["code"])
        if entry is None:
            continue
        where = entry.get("where") or warning["where"] or ""
        warnings.append(
            {
                "code": warning["code"],
                "where": where,
                "where_name": names.get(where, where),
                "why": pick(entry.get("why"), lang),
                "fix": pick(entry.get("fix"), lang),
            }
        )
    if pending_name is None:
        summary = message_text("all_clear", lang)
    else:
        summary = message_text(
            "status",
            lang,
            done=done,
            total=len(papers),
            next=pending_name,
            warnings_count=len(warnings),
        )
    route, category = _profile_bits(user.id)
    category_label = mudra_category(category, lang)
    first_name = user.first_name or ""
    header_speak = clip(first_name, category_label)
    stage_ids = list(STAGE_ORDER)
    if user.stage == "WAIT":
        stage_ids.append("WAIT")
    current_index = stage_ids.index(user.stage) if user.stage in stage_ids else -1
    stages = []
    for index, stage in enumerate(stage_ids):
        if index == current_index:
            state = "current"
        elif current_index >= 0 and index < current_index:
            state = "done"
        else:
            state = "upcoming"
        label = stage_label(stage, lang)
        stages.append({"id": stage, "label": label, "state": state})
    stage_speak = clip(*(stage["label"] for stage in stages))
    groups = []
    for key in ("done", "pending", "not_needed", "help"):
        if not grouped[key]:
            continue
        label = site_label(key, lang)
        for paper in grouped[key]:
            paper["speak"] = clip(paper["name"], label, paper["help"])
        groups.append({"key": key, "label": label, "papers": grouped[key]})
    for warning in warnings:
        warning["speak"] = clip(warning["where_name"], warning["why"], warning["fix"])
    next_speak = clip(summary)
    stage_now = STAGE_ORDER.index(user.stage) + 1 if user.stage in STAGE_ORDER else 0
    return {
        "stage": user.stage,
        "stage_now": stage_now,
        "stage_max": len(STAGE_ORDER),
        "stage_pct": round(100 * stage_now / len(STAGE_ORDER)),
        "first_name": first_name,
        "category": category_label,
        "summary": summary,
        "papers": papers,
        "groups": groups,
        "warnings": warnings,
        "stages": stages,
        "header_speak": header_speak,
        "stage_speak": stage_speak,
        "next_speak": next_speak,
        "loan_url": loan_page(user.stage, route),
        "spoken": spoken,
    }


def _profile_bits(user_id: int) -> tuple[str | None, str | None]:
    with session_scope() as db:
        profile = db.get(Profile, user_id)
        if profile is None:
            return None, None
        return profile.route, profile.category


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
