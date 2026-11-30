"""My loan: his loan at a glance, for the browser that chats in his case only (never a shared link).

What we recommend from his five answers and why, whether he fits it (rules.json loan categories
and the open warnings), when to apply for his sector, what we hold about him, and when it is
deleted (rules.json deletion, locked 28 Nov). Every word comes from data/*.json.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from app.content import get_content
from app.engine import s1_questions
from app.nlu.numbers import format_inr
from app.pages import case, data, records


def view(user: Any, lang: str) -> dict[str, Any]:
    content = get_content()
    profile = records.profile_of(user.id)
    answers = records.answers_of(user.id)
    papers = case.paper_rows(user, lang)
    done = [paper for paper in papers if paper["state"] == "done"]
    scheme = case.scheme_card(user, lang, papers)
    raised = case.open_warnings_by_paper(user.id, lang)
    warnings = [warning for found in raised.values() for warning in found]

    criteria: list[dict[str, Any]] = []
    ranges = content.rules["loan"]["categories"]
    if profile.category in ranges:
        low, high = ranges[profile.category]
        label = s1_questions.category_label(profile.category, None)
        if profile.amount:
            criteria.append({"ok": low <= profile.amount <= high,
                             "text": case._text("loan_criteria_range", lang, category=label, min=format_inr(low),
                                                max=format_inr(high), amount=format_inr(profile.amount))})
        else:  # he picked the band, not an amount
            criteria.append({"ok": True, "text": case._text("loan_criteria_range_plain", lang, category=label,
                                                            min=format_inr(low), max=format_inr(high))})
    if profile.route == "other":
        criteria.append({"ok": True, "text": case._text("q3_above_mudra", lang)})
    for warning in warnings:
        criteria.append({"ok": False, "text": warning["why"], "fix": warning["fix"],
                         "bucket": data.bucket_label(warning["bucket"], lang) if warning["bucket"] else ""})
    if criteria and not warnings:
        criteria.append({"ok": True, "text": case._text("loan_criteria_ok", lang)})

    when: list[str] = []
    sector = data._option_title("q1_sector", profile.sector, lang) if profile.sector else ""
    if sector:
        when.append(case._text("loan_when_sector", lang, sector=sector))
    if profile.route == "kcc":
        when.append(case._text("agri_crop_kcc", lang))
    elif scheme is not None:
        when.append(scheme["status"])
        when.append(case._text("loan_when_papers", lang, done=len(done), total=len(papers)))
        if user.stage in ("S2", "S3") and len(done) < len(papers):
            first = [paper["name"] for paper in papers if paper["state"] != "done"][:4]
            when.append(case._text("plan_timing", lang, first_docs=", ".join(first)))

    dates = records.case_dates(user.id)
    rules = content.rules["deletion"]
    last = dates["last_inbound_at"] or dates["created_at"]
    deletion = []
    if dates["loan_approved_at"] is not None:
        on = dates["loan_approved_at"] + timedelta(days=rules["after_loan_approved_days"])
        deletion.append(case._text("loan_delete_approved_on", lang, date=case._date(on)))
    else:
        deletion.append(case._text("loan_delete_approved", lang, days=rules["after_loan_approved_days"]))
    if last is not None:
        silent = last + timedelta(days=rules["after_silence_days"])
        deletion.append(case._text("loan_delete_silence", lang, days=rules["after_silence_days"], date=case._date(silent)))
    if rules.get("on_request"):
        deletion.append(case._text("loan_delete_ask", lang))
    if user.channel == "web":
        deletion.append(case._text("loan_delete_demo", lang, hours=rules["web_demo_sessions_hours"]))

    whatsapp = user.channel in ("meta", "sandbox")
    details = [
        {"label": case._text("loan_detail_name", lang), "value": (user.first_name or "").split()[0] if user.first_name else ""},
        {"label": case._text("loan_detail_language", lang), "value": data.native_name(user.language) if user.language else ""},
        {"label": case._text("loan_detail_channel", lang),
         "value": case._text("loan_channel_whatsapp" if whatsapp else "loan_channel_web", lang)},
        {"label": case._text("loan_detail_started", lang), "value": case._date(dates["created_at"])},
        {"label": case._text("loan_detail_last", lang), "value": case._date(dates["last_inbound_at"])},
        {"label": case._text("loan_detail_messages", lang), "value": str(records.message_count(user.id))},
    ]
    return {
        "title": case._text("loan_title", lang),
        "reco_heading": case._text("loan_reco_heading", lang),
        "scheme": scheme,
        "answers": data.answers_card(answers, lang),
        "criteria_heading": case._text("loan_criteria_heading", lang),
        "criteria": criteria,
        "when_heading": case._text("loan_when_heading", lang),
        "when": [line for line in when if line],
        "details_heading": case._text("loan_details_heading", lang),
        "details": [row for row in details if row["value"]],
        "papers_heading": case._text("loan_detail_papers", lang),
        "papers": done,
        "none": case._text("loan_detail_none", lang),
        "delete_heading": case._text("loan_delete_heading", lang),
        "promise": case._text("trust_promise", lang),
        "deletion": [line for line in deletion if line],
        "keep": case._text("loan_delete_keep", lang),
    }
