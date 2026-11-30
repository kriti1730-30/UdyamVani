"""What his case needs next, for the chat and My progress: the JanSamarth scheme card, his papers
in the order the chat asks for them (each opens to its rules), and what to do now.

Every word comes from data/*.json and every rule from the engine, so this page and the chat
never disagree: app.engine.s3_papers gives the papers, which apply and how each is asked for;
app.engine.s1_questions gives the category and loan-type labels; intake.json routes give the
JanSamarth pages. Nothing here shows extracted fields, file paths or his name.
"""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.config import get_settings
from app.content import get_content
from app.engine import s1_questions, s3_papers
from app.engine.common import Spoken, find, restore
from app.pages import data, records

DONE = frozenset({"received", "verified", "demo", "done"})
MISSING = frozenset({"dont_have"})
SKIPPED = frozenset({"not_applicable"})
NAMES = {"TYPE_PROOF": "progress_paper_type_proof", "BANK_SET": "progress_paper_bank_set"}
STATE_LABELS = {
    "done": "progress_status_done",
    "current": "progress_paper_now",
    "missing": "progress_status_dont_have",
    "pending": "progress_status_pending",
}
ICONS = {"done": "check", "current": "arrow", "missing": "alert", "pending": "clock"}
STEPS = {
    "mudra": ("scheme_step_eligibility", "scheme_step_choose_mudra", "scheme_step_apply",
              "scheme_step_approval", "scheme_step_track"),
    "other": ("scheme_step_eligibility", "scheme_step_choose_other", "scheme_step_apply",
              "scheme_step_approval", "scheme_step_track"),
}
READY_STAGES = ("S6", "S7")


def _text(message_id: str | None, lang: str, **values: Any) -> str:
    """The message's text, or "" when it is not in data or needs a value this page does not have."""
    if not message_id or not get_content().has_message(message_id):
        return ""
    try:
        return data.text(message_id, lang, **values)
    except KeyError:
        return ""


def _choices(message_id: str, lang: str) -> dict[str, str]:
    """{option: title} of a message's buttons, for example {"how": "How to get it?"}."""
    return {choice["id"].partition(":")[2] or choice["id"]: choice["title"]
            for choice in data.buttons_for(message_id, lang)}


def _local(value: Any) -> datetime | None:
    """A stored time (UTC, naive or aware, or ISO text) in his time zone (TZ in .env)."""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    try:
        return value.astimezone(ZoneInfo(get_settings().tz))
    except (ZoneInfoNotFoundError, ValueError):
        return value


def _date(value: Any) -> str:
    local = _local(value)
    return "" if local is None else f"{local.day:02d}/{local.month:02d}/{local.year}"


def _when(value: Any) -> str:
    local = _local(value)
    return "" if local is None else f"{_date(value)} {local.hour:02d}:{local.minute:02d}"


def _size(count: int) -> str:
    if count >= 1024 * 1024:
        return f"{count / (1024 * 1024):.1f} MB"
    return f"{max(1, round(count / 1024))} KB"


def _sent(item: dict[str, Any], lang: str) -> dict[str, Any]:
    """One file he sent for a paper, as the row shows it."""
    mime = (item.get("mime") or "").lower()
    demo = bool(item.get("demo"))
    whatsapp = item.get("channel") in ("meta", "sandbox")
    return {
        "name": _text("web_demo_paper_button", lang) if demo else (item.get("filename") or ""),
        "kind": "demo" if demo else "pdf" if mime == "application/pdf" else "photo" if mime.startswith("image/") else "file",
        "size": "" if demo else _size(int(item.get("bytes") or 0)),
        "when": _when(item.get("at")),
        "via": _text("progress_paper_via_whatsapp" if whatsapp else "progress_paper_via_chat", lang),
        # Only a browser upload is kept to show again; WhatsApp media and the demo paper are not.
        "view": item.get("message_id") if item.get("channel") == "web" and not demo else None,
    }


def _checks(latest: dict[str, Any] | None, warnings: list[dict[str, str]], lang: str) -> dict[str, Any] | None:
    """What was checked on this paper: the reader that took it, and the problems raised for it."""
    items: list[dict[str, str]] = []
    reader = (latest or {}).get("reader")
    if reader == "Live":
        items.append({"state": "ok", "text": _text("progress_checks_live", lang)})
    elif latest is not None:
        items.append({"state": "note", "text": _text("progress_checks_mock", lang)})
    for warning in warnings:
        items.append({"state": "warn", "text": warning["why"], "fix": warning["fix"]})
    if reader == "Live" and not warnings:
        items.append({"state": "ok", "text": _text("progress_checks_clear", lang)})
    return {"heading": _text("progress_checks_heading", lang), "items": items} if items else None


def open_warnings_by_paper(user_id: int, lang: str) -> dict[str, list[dict[str, str]]]:
    """His open warnings, by the paper (or question) they are about, with why and fix."""
    found: dict[str, list[dict[str, str]]] = {}
    for warning in records.open_warnings(user_id):
        entry = data.warning_entry(warning["code"]) or {}
        where = entry.get("where") or warning["where"] or ""
        found.setdefault(where, []).append({"code": warning["code"], "why": data.pick(entry.get("why"), lang),
                                            "fix": data.pick(entry.get("fix"), lang), "bucket": entry.get("bucket", "")})
    return found


def _ask(code: str, profile: Any, lang: str) -> tuple[str, dict[str, Any]]:
    try:
        return s3_papers.ask_of(code, profile, lang)
    except (KeyError, TypeError):  # a business type not chosen yet
        return "", {}


def paper_rows(user: Any, lang: str) -> list[dict[str, Any]]:
    """His papers in the order the chat asks for them, each with what the chat says about it."""
    profile = records.profile_of(user.id)
    _step, state = records.engine_state(user.id)
    docs = dict(state.get("docs") or {})
    stored = records.paper_records(user.id)
    plan = SimpleNamespace(content=get_content(), profile=profile)
    current = state.get("item") if user.stage == "S3" else None
    sent = state.get("sent") or {}
    raised = open_warnings_by_paper(user.id, lang)
    documents = get_content().documents["documents"]
    rows: list[dict[str, Any]] = []
    for code in s3_papers.sequence(plan):
        if code == s3_papers.LOGIN_CHECK or not s3_papers.applies(code, plan):
            continue
        status = docs.get(code) or (stored.get(code) or {}).get("status") or "pending"
        if status in SKIPPED:
            continue
        if status in DONE:
            state_name = "done"
        elif status in MISSING:
            state_name = "missing"
        elif code == current:
            state_name = "current"
        else:
            state_name = "pending"
        entry = find(documents, code)
        messages = entry.get("messages") or {}
        ask_id, values = _ask(code, profile, lang)
        choices = _choices(ask_id, lang) if ask_id else {}
        ask = _text(ask_id, lang, **values)
        how = _text(messages.get("how"), lang)
        dont_have = _text((entry.get("dont_have") or {}).get("message"), lang)
        link = (entry.get("get") or {}).get("link") or ""
        received = (stored.get(code) or {}).get("received_at")
        done = state_name == "done"
        row = {
            "code": code,
            "name": _text(NAMES[code], lang) if code in NAMES else data.document_name(code, lang),
            "status": status,
            "state": state_name,
            "state_label": _text(STATE_LABELS[state_name], lang),
            "icon": ICONS[state_name],
            "demo": status == "demo",
            "received_on": _text("progress_paper_received_on", lang, date=_date(received)) if done and _date(received) else "",
            "received_text": _text(messages.get("received"), lang) if done else "",
            "ask": "" if done else ask,
            "how_title": choices.get("how", ""),
            "how": "" if done else how,
            "dont_have_title": choices.get("dont_have") or choices.get("no_gst") or choices.get("done") or "",
            "dont_have": "" if done else dont_have,
            "link": "" if done else link,
            "link_host": urlsplit(link).netloc.removeprefix("www.") if link else "",
        }
        files = list(sent.get(code) or [])
        row["sent"] = [_sent(item, lang) for item in reversed(files)]
        row["checks"] = _checks(files[-1] if files else None, raised.get(code, []), lang) if (done or files) else None
        parts = [row["received_text"]] if done else [row["ask"], row["how"]]
        if state_name == "missing":
            parts.append(row["dont_have"])
        row["speech"] = " ".join(part for part in parts if part)
        rows.append(row)
    return rows


def now_card(user: Any, lang: str) -> dict[str, Any] | None:
    """The question the chat is waiting on, with its answers: what he should do now."""
    step, state = records.engine_state(user.id)
    if not step:
        return None
    values = restore(state.get("ask_values") or {})
    shown = {key: (value.text if isinstance(value, Spoken) else value) for key, value in values.items()}
    spoken = {key: (value.speech if isinstance(value, Spoken) else value) for key, value in values.items()}
    text = _text(step, lang, **shown)
    if not text:
        return None
    return {
        "heading": _text("progress_now_heading", lang),
        "text": text,
        "speech": _text(step, lang, **spoken) or text,
        "options": data.buttons_for(step, lang),
    }


def scheme_card(user: Any, lang: str, papers: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """His loan on JanSamarth once the five answers are in: the scheme, its page, its papers and
    how to apply there (intake.json routes; the plan's own summary message)."""
    profile = records.profile_of(user.id)
    if profile.route not in STEPS or not data.answers_card(records.answers_of(user.id), lang)["complete"]:
        return None
    routes = get_content().intake["routes"]
    loan_type = s1_questions.loan_type_label(profile.loan_type)
    if profile.route == "other":
        summary = _text("plan_summary_other", lang, loan_type=loan_type)
        page = routes["other_business_schemes"]["page"]
        chips = [data.pick(loan_type, lang)]
    else:
        category = s1_questions.category_label(profile.category, None)
        summary = _text("plan_summary", lang, category=category, loan_type=loan_type)
        page = routes["mudra"]["page"]
        chips = [data.pick(category, lang), data.pick(loan_type, lang)]
    ready = user.stage in READY_STAGES
    papers = paper_rows(user, lang) if papers is None else papers
    return {
        "heading": _text("scheme_heading", lang),
        "chips": [chip for chip in chips if chip],
        "summary": summary,
        "page": page,
        "open_label": _text("progress_loan_open", lang),
        "ready": ready,
        "status": _text("progress_loan_ready" if ready else "scheme_when", lang),
        "papers_heading": _text("scheme_papers_heading", lang),
        "papers": [{key: paper[key] for key in ("code", "name", "state", "icon", "state_label")} for paper in papers],
        "steps_heading": _text("scheme_steps_heading", lang),
        "steps": [_text(step, lang) for step in STEPS[profile.route]],
        "safety": _text("scheme_no_payment", lang),
    }
