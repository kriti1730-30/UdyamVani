"""S5 ITR stage (02_USER_FLOW.md).

enter() introduces the form app.checks.itr_form selected. When the sales, income and
tax figures are already known, they are read back and the return is filed only after
that confirmation, through ports.filing().file_return. Lane E supplies
app.itr_sim.file_return; until it does, the port's stand-in answers.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlmodel import select

from app.checks.eligibility import filing_requirement, route_itr4
from app.checks.tax import interest_and_fees, new_regime_tax, year_rules
from app.content import get_content
from app.engine import ports
from app.models import Itr, utcnow

if TYPE_CHECKING:
    from app.engine.core import Turn


def today():
    return date.today()


def enter(turn: Turn) -> None:
    from app.engine.s4_checks import needs_filing

    if not needs_filing(turn):
        turn.go('S6')
        return
    routing = _routing(turn)
    form = routing['form'] if routing else None
    _remember(turn, routing)
    turn.say('itr_intro', itr_form=form or '-')
    if form in ('ITR-5', 'ITR-6'):
        turn.ask('itr_filer_choice')
        return
    turn.ask('itr_consent_ask')


def handle(turn: Turn) -> None:
    if turn.step is None:
        enter(turn)
        return
    if turn.step == 'itr_filer_choice':
        _filer(turn)
        return
    if turn.step == 'itr_summary_readback':
        _after_readback(turn)
        return
    if turn.step == 'itr_consent_ask':
        _consent(turn)
        return
    turn.not_understood()


def _consent(turn: Turn) -> None:
    match = turn.answer()
    if match is None:
        turn.not_understood()
        return
    if match.answer_id != 'send':
        turn.say('pause')
        turn.data['paused'] = True
        return
    turn.say('itr_consent_sent')
    facts = _facts(turn)
    if _ready(facts) and _form(turn) == 'ITR-4':
        _ask_readback(turn, facts)
        return
    _file(turn)


def _after_readback(turn: Turn) -> None:
    match = turn.answer()
    if match is None:
        turn.not_understood()
        return
    if match.answer_id != 'file':
        turn.reask()
        return
    _file(turn)


def _filer(turn: Turn) -> None:
    match = turn.answer()
    if match is None:
        turn.not_understood()
        return
    if match.answer_id == 'we_file':
        turn.ask('itr_consent_ask')
        return
    if match.answer_id == 'ca_files':
        turn.say('itr_ca_files')
        return
    if match.answer_id == 'no_dsc':
        turn.say('itr_dsc_needed')
        return
    turn.not_understood()


def _file(turn: Turn) -> None:
    """File only through the filing port, after the read-back when there was one."""
    outcome = ports.filing().file_return(turn.snapshot())
    turn.say('itr_consent_approved')
    turn.data.update(
        itr_filed=outcome.filed,
        itr_verified=outcome.verified,
        drafts_ready=outcome.drafts_ready,
        itr_acknowledgement=outcome.acknowledgement,
        filing_badge=outcome.badge,
    )
    itr = _itr(turn)
    itr.ack_no = outcome.acknowledgement
    itr.client_status = 'APPROVED'
    itr.approved_at = utcnow()
    if outcome.filed:
        itr.filed_at = utcnow()
    if outcome.verified:
        itr.verified_at = utcnow()
    state = dict(itr.return_json or {})
    state['step'] = 'filed'
    itr.return_json = state
    turn.db.add(itr)
    turn.event('itr_filed')
    turn.say('itr_filed', ack=outcome.acknowledgement or '-')
    if outcome.verified:
        turn.event('itr_verified')
        turn.say('itr_verified')
    turn.go('S6')


def _ask_readback(turn: Turn, facts: dict[str, Any]) -> None:
    year = _open_year()
    window = _window(year, today())
    checked = dict(facts)
    checked['belated'] = window == 'belated'
    requirement = filing_requirement(year, checked)
    resident = facts.get('residency') == year_rules(year)['itr4_eligibility']['residency']
    tax = new_regime_tax(year, facts['total_income'], resident_individual=resident, firm=False)
    estimate = interest_and_fees(
        year,
        tax=tax['total'],
        total_income=facts['total_income'],
        filing_date=today(),
        required_to_file=requirement['legally_required'],
        tds=facts['tds'],
        advance_tax_paid=facts['advance_tax_paid'] if 'advance_tax_paid' in facts else None,
        presumptive_44ad=True,
    )
    itr = _itr(turn)
    itr.form = 'ITR-4'
    state = dict(itr.return_json or {})
    state['estimate'] = {key: _plain(value) for key, value in estimate.items()}
    state['tax_total'] = _plain(tax['total'])
    state['step'] = 'summary'
    itr.return_json = state
    turn.db.add(itr)
    if window == 'belated':
        turn.say('itr_late_fee_info')
    turn.say('itr_44ad_warning')
    turn.ask(
        'itr_summary_readback',
        turnover=facts['turnover'],
        digital=facts['digital'],
        income=facts['total_income'],
        tds=facts['tds'],
        tax=_plain(tax['total']),
    )


def _routing(turn: Turn) -> dict[str, Any] | None:
    year = _open_year()
    try:
        return route_itr4(year, _facts(turn))
    except ValueError:
        return None


def _remember(turn: Turn, routing: dict[str, Any] | None) -> None:
    itr = _itr(turn)
    if routing is None:
        return
    itr.form = routing['form']
    state = dict(itr.return_json or {})
    state['routing'] = {
        'status': routing['status'],
        'form': routing['form'],
        'reasons': routing['reasons'],
        'ca_flag': routing['ca_flag'],
        'missing': routing['missing'],
    }
    itr.return_json = state
    turn.db.add(itr)


def _facts(turn: Turn) -> dict[str, Any]:
    itr = turn.db.exec(select(Itr).where(Itr.user_id == turn.user.id)).first()
    facts = dict(itr.prefill_json or {}) if itr is not None and isinstance(itr.prefill_json, dict) else {}
    profile = turn.profile
    if profile.business_type:
        facts['entity'] = profile.business_type
    if profile.presumptive is not None and 'presumptive' not in facts:
        facts['presumptive'] = profile.presumptive
    if profile.audited is not None and 'audited' not in facts:
        facts['audited'] = profile.audited
    if profile.amount is not None and 'loan_amount' not in facts:
        facts['loan_amount'] = profile.amount
    if 'digital' not in facts and facts.get('digital_receipts') is not None:
        facts['digital'] = facts['digital_receipts']
    return facts


def _form(turn: Turn) -> str | None:
    return ports.checks().itr_form(turn.snapshot())


def _ready(facts: dict[str, Any]) -> bool:
    return all(facts.get(key) is not None for key in ('turnover', 'digital', 'total_income', 'tds'))


def _itr(turn: Turn) -> Itr:
    itr = turn.db.exec(select(Itr).where(Itr.user_id == turn.user.id)).first()
    if itr is None:
        itr = Itr(user_id=turn.user.id)
        turn.db.add(itr)
        turn.db.flush()
    return itr


def _open_year() -> str:
    return get_content().rules['itr']['fy_open_for_belated']


def _window(year: str, on: date) -> str:
    rules = year_rules(year)
    due = date.fromisoformat(rules['itr4_due_date'])
    belated = date.fromisoformat(rules['belated_deadline'])
    if on <= due:
        return 'in_time'
    if on <= belated:
        return 'belated'
    return 'closed'


def _plain(value: Any):
    if isinstance(value, Decimal):
        return format(value, 'f')
    return value
