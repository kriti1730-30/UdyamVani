"""S5 ITR stage, filing (02_USER_FLOW.md).

The form is selected by route_itr4. This stage asks the books question, the
filer choice, login and consent, then the read-back when the figures are
already known. It does not invent an acknowledgement; submit belongs to the
ERI adapter.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlmodel import select

from app.checks.eligibility import filing_requirement, route_itr4
from app.checks.record import record_warning
from app.checks.tax import interest_and_fees, new_regime_tax, year_block, year_rules
from app.content import get_content
from app.models import Itr, Profile, utcnow

if TYPE_CHECKING:
    from app.engine.core import Turn

_FIRM = ('partnership', 'llp', 'company')
_BOOKS = ('sole_prop', 'partnership')


def today():
    return date.today()


def handle(turn: Turn) -> None:
    profile, itr = _load(turn)
    facts = _facts(profile, itr)
    state = dict(itr.return_json or {})
    step = state.get('step', 'start')
    if step == 'start':
        _start(turn, profile, itr, facts, state, ask_books=True)
    elif step == 'books':
        _books(turn, profile, itr, facts, state)
    elif step == 'filer':
        _filer(turn, itr, facts, state)
    elif step == 'login':
        _login(turn, itr, facts, state)
    elif step == 'register':
        _register(turn, itr, facts, state)
    elif step == 'consent':
        _consent(turn, itr, state)
    elif step in ('consent_sent', 'summary'):
        _after_consent(turn, itr, facts, state)
    elif step == 'ca':
        turn.say('itr_ca_files')


def _open_year():
    return get_content().rules['itr']['fy_open_for_belated']


def _load(turn):
    profile = turn.db.exec(select(Profile).where(Profile.user_id == turn.user.id)).first()
    itr = turn.db.exec(select(Itr).where(Itr.user_id == turn.user.id)).first()
    if itr is None:
        itr = Itr(user_id=turn.user.id)
        turn.db.add(itr)
        turn.db.flush()
    return profile, itr


def _facts(profile, itr):
    facts = dict(itr.prefill_json or {})
    if profile is None:
        return facts
    if profile.business_type:
        facts['entity'] = profile.business_type
    if profile.presumptive is not None:
        facts['presumptive'] = profile.presumptive
    if profile.audited is not None:
        facts['audited'] = profile.audited
    if profile.amount is not None and facts.get('loan_amount') is None:
        facts['loan_amount'] = profile.amount
    return facts


def _save(itr, state):
    itr.return_json = dict(state)


def _option(turn, message_id):
    reply = turn.inbound.reply_id or ''
    prefix = message_id + ':'
    return reply[len(prefix):] if reply.startswith(prefix) else None


def _start(turn, profile, itr, facts, state, *, ask_books):
    year = _open_year()
    try:
        routing = route_itr4(year, facts)
    except ValueError:
        state['step'] = 'unavailable'
        _save(itr, state)
        return
    if routing['form']:
        _announce(turn, itr, facts, state, routing, year)
        return
    if ask_books and facts.get('entity') in _BOOKS and 'presumptive' not in facts:
        state['step'] = 'books'
        state['missing'] = routing['missing']
        _save(itr, state)
        turn.say('itr_books_ask')
        return
    state['step'] = 'needs_facts'
    state['missing'] = routing['missing']
    _save(itr, state)


def _announce(turn, itr, facts, state, routing, year):
    itr.form = routing['form']
    itr.ay = year_block(year)['assessment_year']
    state['routing'] = {
        'status': routing['status'], 'form': routing['form'], 'reasons': routing['reasons'],
        'ca_flag': routing['ca_flag'], 'missing': routing['missing'],
    }
    if _needs_filer_choice(year, facts):
        state['step'] = 'filer'
        _save(itr, state)
        turn.say('itr_intro', itr_form=routing['form'])
        turn.say('itr_filer_choice')
        return
    itr.who_files = 'we'
    state['step'] = 'login'
    _save(itr, state)
    turn.say('itr_intro', itr_form=routing['form'])
    turn.say('itr_login_check')


def _needs_filer_choice(year, facts):
    entity = facts.get('entity')
    if entity == 'company':
        return True
    if entity not in ('partnership', 'llp'):
        return False
    if facts.get('audited') is True:
        return True
    if facts.get('turnover') is None:
        return False
    rules = year_rules(year)
    cash_max = rules['presumptive_44ad']['cash_receipts_percent_max_for_higher_limit']
    audit = rules['tax_audit_44ab']
    cash = facts.get('cash_receipts_percent')
    limit = audit['turnover_if_cash_within_5_percent'] if cash is not None and cash <= cash_max else audit['turnover']
    if facts['turnover'] > limit:
        return True
    if entity == 'llp':
        llp = get_content().rules['itr']['llp_audit']
        contribution = facts.get('contribution')
        if facts['turnover'] > llp['turnover_above']:
            return True
        if contribution is not None and contribution > llp['contribution_above']:
            return True
    return False


def _books(turn, profile, itr, facts, state):
    option = _option(turn, 'itr_books_ask')
    if option is None:
        turn.say('itr_books_ask')
        return
    if profile is not None:
        profile.presumptive = option == 'no_books'
        facts['presumptive'] = profile.presumptive
    else:
        facts['presumptive'] = option == 'no_books'
    _start(turn, profile, itr, facts, state, ask_books=False)


def _filer(turn, itr, facts, state):
    option = _option(turn, 'itr_filer_choice')
    if option == 'ca_files':
        itr.who_files = 'ca'
        state['step'] = 'ca'
        _save(itr, state)
        turn.say('itr_ca_files')
    elif option == 'we_file':
        itr.who_files = 'we'
        state['step'] = 'login'
        _save(itr, state)
        turn.say('itr_login_check')
    elif option == 'no_dsc':
        itr.who_files = 'no_dsc'
        state['step'] = 'no_dsc'
        _save(itr, state)
        record_warning(turn.db, turn.user.id, 'W_DSC_NEEDED')
        turn.say('itr_dsc_needed')
    else:
        turn.say('itr_filer_choice')


def _login(turn, itr, facts, state):
    option = _option(turn, 'itr_login_check')
    if option == 'yes':
        state['step'] = 'consent'
        _save(itr, state)
        turn.say('itr_consent_ask')
    elif option in ('no', 'unsure'):
        guide = 'itr_register_entity' if facts.get('entity') in _FIRM else 'itr_register_guide'
        state['step'] = 'register'
        _save(itr, state)
        turn.say(guide)
        turn.say('itr_register_done_ask')
    else:
        turn.say('itr_login_check')


def _register(turn, itr, facts, state):
    option = _option(turn, 'itr_register_done_ask')
    if option == 'done':
        state['step'] = 'consent'
        _save(itr, state)
        turn.say('itr_consent_ask')
    elif option == 'help':
        guide = 'itr_register_entity' if facts.get('entity') in _FIRM else 'itr_register_guide'
        turn.say(guide)
        turn.say('itr_register_done_ask')
    else:
        turn.say('itr_register_done_ask')


def _consent(turn, itr, state):
    if _option(turn, 'itr_consent_ask') != 'send':
        turn.say('itr_consent_ask')
        return
    itr.client_status = 'PENDING'
    itr.requested_at = utcnow()
    state['step'] = 'consent_sent'
    _save(itr, state)
    turn.say('itr_consent_sent')


def _window(year, on):
    rules = year_rules(year)
    due = date.fromisoformat(rules['itr4_due_date'])
    belated = date.fromisoformat(rules['belated_deadline'])
    if on <= due:
        return 'in_time'
    if on <= belated:
        return 'belated'
    return 'closed'


def _after_consent(turn, itr, facts, state):
    if state.get('step') == 'summary':
        if _option(turn, 'itr_summary_readback') == 'file':
            state['step'] = 'ready_to_submit'
            _save(itr, state)
            return
    if itr.client_status != 'APPROVED':
        turn.say('itr_consent_sent')
        return
    year = _open_year()
    turn.say('itr_consent_approved')
    if not _ready_to_read_back(facts) or facts.get('entity') == 'company':
        state['step'] = 'summary'
        _save(itr, state)
        return
    _read_back(turn, itr, facts, state, year)


def _ready_to_read_back(facts):
    return all(facts.get(key) is not None for key in ('turnover', 'digital', 'total_income', 'tds'))


def _read_back(turn, itr, facts, state, year):
    window = _window(year, today())
    checked = dict(facts)
    checked['belated'] = window == 'belated'
    requirement = filing_requirement(year, checked)
    firm = facts.get('entity') in ('partnership', 'llp')
    resident = (
        facts.get('entity') in ('sole_prop', 'individual', 'huf')
        and facts.get('residency') == year_rules(year)['itr4_eligibility']['residency']
    )
    tax = new_regime_tax(year, facts['total_income'], resident_individual=resident, firm=firm)
    estimate = interest_and_fees(
        year, tax=tax['total'], total_income=facts['total_income'], filing_date=today(),
        required_to_file=requirement['legally_required'], tds=facts['tds'],
        advance_tax_paid=facts['advance_tax_paid'] if 'advance_tax_paid' in facts else None,
        presumptive_44ad=itr.form == 'ITR-4',
    )
    state['estimate'] = {key: _plain(value) for key, value in estimate.items()}
    state['tax_total'] = _plain(tax['total'])
    state['step'] = 'summary'
    _save(itr, state)
    if itr.form == 'ITR-4':
        turn.say('itr_44ad_warning')
    if window == 'belated':
        turn.say('itr_late_fee_info')
    turn.say(
        'itr_summary_readback', turnover=facts['turnover'], digital=facts['digital'],
        income=facts['total_income'], tds=facts['tds'], tax=_plain(tax['total']),
    )


def _plain(value):
    if isinstance(value, Decimal):
        return format(value, 'f')
    return value
