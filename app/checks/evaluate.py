"""What the engine asks Lane C: which warnings apply, and which ITR form.

evaluate(snapshot) and itr_form(snapshot) are the two calls in app/engine/ports.py.
A missing fact stays missing. FY 2026-27 stays closed until its parameters are in rules.json.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from sqlmodel import Session, select

from app.checks.eligibility import route_itr4
from app.checks.turnover import (
    current_window_findings,
    financial_year_findings,
    gst_returns_missing,
    low_bank_use,
)
from app.content import get_content
from app.db import get_engine
from app.engine.ports import Hit, Snapshot
from app.models import Document, Itr, Profile


def evaluate(snapshot: Snapshot) -> list[Hit]:
    """Warnings that apply to this case. Catalogue triggers first, then stored figures."""
    hits = _catalogue(snapshot)
    seen = {hit.code for hit in hits}
    for code, where in _from_documents(snapshot.user_id):
        if code not in seen:
            hits.append(Hit(code, where))
            seen.add(code)
    return hits


def itr_form(snapshot: Snapshot) -> str | None:
    """The form route_itr4 selects, or None when a fact is still missing."""
    year = get_content().rules['itr']['fy_open_for_belated']
    try:
        routing = route_itr4(year, case_facts(snapshot))
    except ValueError:
        return None
    return routing['form']


def case_facts(snapshot: Snapshot) -> dict[str, Any]:
    """Facts the form decision may use. Nothing here is filled in by guessing."""
    facts: dict[str, Any] = {}
    profile, itr = _profile_and_itr(snapshot.user_id)
    if itr is not None and isinstance(itr.prefill_json, dict):
        facts.update(itr.prefill_json)
    if profile is not None:
        if profile.business_type and 'entity' not in facts:
            facts['entity'] = profile.business_type
        if profile.presumptive is not None and 'presumptive' not in facts:
            facts['presumptive'] = profile.presumptive
        if profile.audited is not None and 'audited' not in facts:
            facts['audited'] = profile.audited
        if profile.amount is not None and 'loan_amount' not in facts:
            facts['loan_amount'] = profile.amount
    if snapshot.business_type:
        facts['entity'] = snapshot.business_type
    if snapshot.amount is not None and 'loan_amount' not in facts:
        facts['loan_amount'] = snapshot.amount
    return facts


def _catalogue(snapshot: Snapshot) -> list[Hit]:
    """The warnings.json triggers a snapshot can decide, with limits from rules.json."""
    loan = get_content().rules['loan']
    line, mudra_max = loan['document_line_amount'], loan['mudra_max']
    big = snapshot.amount is not None and snapshot.amount >= line
    documents = snapshot.documents
    hits = []
    if snapshot.filed_itr_before is False and not snapshot.itr_filed and (
        big or snapshot.business_type not in (None, 'sole_prop')
    ):
        hits.append(Hit('W_NO_ITR', 'D3'))
    if snapshot.business_type == 'sole_prop' and documents.get('BANK_SET') == 'dont_have' and not snapshot.itr_filed:
        hits.append(Hit('W_SECOND_PROOF_MISSING', 'BANK_SET'))
    if snapshot.gst_registered is False:
        hits.append(Hit('W_GST_NOT_REGISTERED', 'D7'))
    if big and documents.get('D11') == 'dont_have' and not snapshot.drafts_ready:
        hits.append(Hit('W_BALANCE_SHEET_MISSING', 'D11'))
    if snapshot.sector == 'agriculture' and snapshot.agri_purpose in ('crop', 'both'):
        hits.append(Hit('W_AGRI_CROP', 'q1'))
    if snapshot.category == 'above_20' or (snapshot.amount is not None and snapshot.amount > mudra_max):
        hits.append(Hit('W_AMOUNT_ABOVE_MUDRA', 'q3'))
    if snapshot.category == 'tarun_plus' and snapshot.loan_history != 'repaid':
        hits.append(Hit('W_TARUN_PLUS_NOT_ELIGIBLE', 'q3'))
    if snapshot.loan_history == 'trouble':
        hits.append(Hit('W_PAST_LOAN_TROUBLE', 'q4'))
    return hits


def _from_documents(user_id: int) -> list[tuple[str, str]]:
    extracts = _extracts(user_id)
    d3, d4, d8, d14 = (extracts.get(code, {}) for code in ('D3', 'D4', 'D8', 'D14'))
    found: list[tuple[str, str]] = []
    taxable = _num(d8.get('fy_taxable_turnover'))
    inclusive = _num(d8.get('fy_tax_inclusive_turnover'))
    itr_turnover = _num(d3.get('turnover'))
    pnl = _num(d14.get('revenue'))
    filing_fy = d4.get('filing_fy') if isinstance(d4.get('filing_fy'), dict) else {}
    bank = _num(filing_fy.get('net_credits', d4.get('net_credits')))
    if any(value is not None for value in (taxable, inclusive, itr_turnover, pnl)):
        for finding in financial_year_findings(
            registered=d8.get('registered') is True,
            gst_taxable=taxable,
            itr_turnover=itr_turnover,
            outward_tax=_num(d8.get('fy_outward_tax')),
            gst_tax_inclusive=inclusive,
            bank_credits=bank,
            pnl_revenue=pnl,
            nil_returns=bool(d8.get('nil_returns')),
        ):
            if finding.get('code'):
                found.append((finding['code'], 'D8' if finding['code'] == 'W_TURNOVER_MISMATCH' else 'D3'))
    periods = d8.get('periods')
    if (
        d8.get('registered') is True
        and d8.get('as_of')
        and isinstance(periods, list)
        and periods
        and all(isinstance(item, dict) for item in periods)
    ):
        warnings, _pending = gst_returns_missing(
            periods,
            frequency=d8.get('frequency') or 'monthly',
            as_of=d8.get('as_of'),
            registered=True,
            scheme=d8.get('scheme') or 'regular',
            state=d8.get('state'),
        )
        for finding in warnings:
            found.append((finding['code'], 'D8'))
        window_start, window_end = d4.get('period_start'), d4.get('period_end')
        if window_start and window_end:
            window_findings, _pending = current_window_findings(
                window_start=window_start,
                window_end=window_end,
                periods=periods,
                frequency=d8.get('frequency') or 'monthly',
                as_of=d8.get('as_of'),
                registered=True,
                scheme=d8.get('scheme') or 'regular',
                state=d8.get('state'),
                nil_returns=bool(d8.get('nil_returns')),
            )
            for finding in window_findings:
                if finding.get('code'):
                    found.append((finding['code'], 'D4'))
    sales = _num(d4.get('sales'))
    digital = _num(d4.get('digital_receipts'))
    credits = _num(d4.get('net_credits'))
    if any(value is not None for value in (sales, digital, credits)):
        for finding in low_bank_use(sales=sales, digital_receipts=digital, net_credits=credits):
            if finding.get('code'):
                found.append((finding['code'], 'D4'))
    return found


def _extracts(user_id: int) -> dict[str, dict]:
    with Session(get_engine()) as db:
        rows = db.exec(select(Document).where(Document.user_id == user_id)).all()
        return {
            row.code: dict(row.extracted_json)
            for row in rows
            if isinstance(row.extracted_json, dict)
        }


def _profile_and_itr(user_id: int) -> tuple[Profile | None, Itr | None]:
    with Session(get_engine()) as db:
        return db.get(Profile, user_id), db.get(Itr, user_id)


def _num(value: Any):
    if isinstance(value, bool) or value is None or isinstance(value, str) and not value.strip():
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        try:
            return Decimal(value)
        except InvalidOperation:
            return None
    return None
