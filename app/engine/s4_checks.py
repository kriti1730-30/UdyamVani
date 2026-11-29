"""S4 Checks and warnings (02_USER_FLOW.md): health check and matching done; warnings told.

Lane C speaks the tax, turnover and GST-return warnings it can compute from
documents already stored. Other lanes' open warnings are read out too.
Lane A still owns moving the stage on.
"""
from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from sqlmodel import select

from app.checks.record import record_warning, warning_spec
from app.checks.turnover import (
    current_window_findings,
    financial_year_findings,
    gst_returns_missing,
    low_bank_use,
)
from app.content import get_content
from app.models import Document, LoanWarning, Profile

if TYPE_CHECKING:
    from app.engine.core import Turn


def today():
    return date.today()


def handle(turn: Turn) -> None:
    turn.say('checks_intro')
    for finding in _findings(turn):
        if finding.get('code'):
            record_warning(turn.db, turn.user.id, finding['code'])
    rows = turn.db.exec(
        select(LoanWarning).where(LoanWarning.user_id == turn.user.id, LoanWarning.status == 'open')
    ).all()
    if not rows:
        turn.say('all_clear')
        return
    buckets = get_content().warnings['buckets']
    for row in rows:
        spec = warning_spec(row.code)
        if spec is None:
            continue
        template = buckets[row.bucket]['message_template']
        turn.say(
            template,
            why_hi=spec['why']['hi'], why_en=spec['why']['en'],
            where_hi=spec.get('where') or '', where_en=spec.get('where') or '',
            fix_hi=spec['fix']['hi'], fix_en=spec['fix']['en'],
        )


def _extracted(documents, code):
    row = documents.get(code)
    if row is None or not isinstance(row.extracted_json, dict):
        return {}
    return row.extracted_json


def _documents(turn):
    rows = turn.db.exec(select(Document).where(Document.user_id == turn.user.id)).all()
    return {row.code: row for row in rows}


def _findings(turn):
    documents = _documents(turn)
    profile = turn.db.exec(select(Profile).where(Profile.user_id == turn.user.id)).first()
    gst = _extracted(documents, 'D8')
    bank = _extracted(documents, 'D4')
    earlier = _extracted(documents, 'D3')
    pnl = _extracted(documents, 'D14')
    registered = gst['registered'] if 'registered' in gst else bool(profile and profile.gst_registered)
    itr_turnover = earlier.get('turnover')
    findings = []
    has_gst = gst.get('fy_taxable_turnover') is not None or gst.get('fy_tax_inclusive_turnover') is not None
    has_pnl = pnl.get('revenue') is not None
    if has_gst or has_pnl:
        filing_fy = bank.get('filing_fy') if isinstance(bank.get('filing_fy'), dict) else {}
        findings.extend(financial_year_findings(
            registered=bool(registered),
            gst_taxable=gst.get('fy_taxable_turnover'),
            itr_turnover=itr_turnover,
            outward_tax=gst.get('fy_outward_tax'),
            gst_tax_inclusive=gst.get('fy_tax_inclusive_turnover'),
            bank_credits=filing_fy.get('net_credits'),
            pnl_revenue=pnl.get('revenue'),
            nil_returns=bool(gst.get('nil_returns')),
        ))
    periods = gst.get('periods')
    if gst.get('frequency') and periods and bank.get('period_start') and bank.get('period_end'):
        window, _pending = current_window_findings(
            window_start=bank['period_start'], window_end=bank['period_end'], periods=periods,
            frequency=gst['frequency'], as_of=today(), registered=bool(registered),
            scheme=gst.get('scheme', 'regular'), state=gst.get('state'),
            nil_returns=bool(gst.get('nil_returns')),
        )
        findings.extend(window)
        missing, _pending = gst_returns_missing(
            periods, frequency=gst['frequency'], as_of=today(), registered=bool(registered),
            scheme=gst.get('scheme', 'regular'), state=gst.get('state'),
        )
        findings.extend(missing)
    if any(key in bank for key in ('sales', 'digital_receipts', 'net_credits')):
        findings.extend(low_bank_use(
            sales=bank.get('sales'), digital_receipts=bank.get('digital_receipts'),
            net_credits=bank.get('net_credits'),
        ))
    return findings
