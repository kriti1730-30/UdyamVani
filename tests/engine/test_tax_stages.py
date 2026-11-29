"""S4 and S5 on Lane C's enter(), with the engine on."""
from datetime import date

import pytest
from sqlmodel import select

from app import config
from app.channels.base import InboundMessage
from app.checks.evaluate import case_facts, evaluate, itr_form
from app.db import session_scope
from app.engine import handle, s4_checks, s5_filing
from app.engine.core import stage_module
from app.engine.ports import Snapshot
from app.models import Itr, Profile, User


FACTS = {
    'residency': 'resident_other_than_rnor',
    'total_income': 800000,
    'house_properties': 1,
    'capital_gains': [],
    'agri_income': 0,
    'foreign_assets': False,
    'company_director': False,
    'unlisted_shares': False,
    'brought_forward_losses': False,
    'excluded_income': [],
    'turnover': 1000000,
    'specified_profession': False,
    'digital': 600000,
    'tds': 0,
}


@pytest.fixture(autouse=True)
def lane_a(monkeypatch, database):
    monkeypatch.setenv('ENABLE_LANE_A', 'true')
    config.get_settings.cache_clear()


def inbound(session, **fields):
    fields.setdefault('channel', 'web')
    fields.setdefault('type', 'text')
    return InboundMessage(user_key=session, **fields)


def make_user(database, stage, session='filer-one', **profile):
    prefill = profile.pop('prefill', None)
    with session_scope() as db:
        user = User(channel='web', web_session=session, stage=stage, language='en')
        db.add(user)
        db.flush()
        if profile:
            db.add(Profile(user_id=user.id, **profile))
        if prefill is not None:
            db.add(Itr(user_id=user.id, prefill_json=prefill))
    return session


def parts(session, **fields):
    found = []
    for reply in handle(inbound(session, **fields)):
        found.extend(getattr(reply, 'parts', ()) or (reply.id,))
    return found


def test_the_engine_uses_lane_c_stages_not_the_fixture():
    assert stage_module('S4') is s4_checks
    assert stage_module('S5') is s5_filing
    assert callable(s4_checks.enter) and callable(s5_filing.enter)


def test_s4_with_nothing_to_check_says_clear_and_opens_filing(database):
    session = make_user(database, 'S4')
    got = parts(session, text='ready')
    assert got[:2] == ['checks_intro', 'all_clear']
    assert got[-1] == 'itr_consent_ask'
    with session_scope() as db:
        user = db.exec(select(User).where(User.web_session == session)).one()
    assert user.stage == 'S5'


def test_a_missing_fact_does_not_guess_a_form(database):
    session = make_user(database, 'S5', business_type='sole_prop', prefill={})
    replied = handle(inbound(session, text='file'))
    text = ' '.join(reply.text for reply in replied)
    assert 'ITR-4' not in text
    assert '-' in text
    with session_scope() as db:
        user = db.exec(select(User).where(User.web_session == session)).one()
        gap = db.exec(select(Itr).where(Itr.user_id == user.id)).one()
        form = itr_form(Snapshot(user_id=user.id, language='en', business_type='sole_prop'))
    assert form is None and gap.form is None
    assert gap.return_json['routing']['status'] == 'incomplete'


def test_commission_and_company_are_routed_without_a_guess(database):
    commission = make_user(
        database, 'S5', session='commission', business_type='sole_prop',
        prefill={'excluded_income': ['commission']},
    )
    replies = handle(inbound(commission, text='file'))
    assert 'ITR-3' in replies[0].text
    assert 'ITR-4' not in replies[0].text
    with session_scope() as db:
        user = db.exec(select(User).where(User.web_session == commission)).one()
        itr = db.exec(select(Itr).where(Itr.user_id == user.id)).one()
    assert itr.return_json['routing']['ca_flag'] is True
    assert itr.form == 'ITR-3'

    company = make_user(database, 'S5', session='company', business_type='company')
    assert parts(company, text='file') == ['itr_intro', 'itr_filer_choice']
    with session_scope() as db:
        user = db.exec(select(User).where(User.web_session == company)).one()
        itr = db.exec(select(Itr).where(Itr.user_id == user.id)).one()
    assert itr.form == 'ITR-6'


def test_read_back_then_the_filing_port(database, monkeypatch):
    monkeypatch.setattr('app.engine.s5_filing.today', lambda: date(2026, 11, 29))
    session = make_user(
        database, 'S5', session='readback', business_type='sole_prop', presumptive=True,
        category='kishor', route='mudra', loan_type='term', prefill=FACTS,
    )
    assert 'itr_consent_ask' in parts(session, text='file')
    assert parts(session, type='interactive', reply_id='itr_consent_ask:send') == [
        'itr_consent_sent', 'itr_late_fee_info', 'itr_44ad_warning', 'itr_summary_readback',
    ]
    with session_scope() as db:
        user = db.exec(select(User).where(User.web_session == session)).one()
        itr = db.exec(select(Itr).where(Itr.user_id == user.id)).one()
    assert itr.ack_no is None and itr.return_json['step'] == 'summary'
    assert itr.return_json['estimate']['s234a'] is None
    assert itr.return_json['estimate']['label'].startswith('Estimate')

    filed = parts(session, type='interactive', reply_id='itr_summary_readback:file')
    assert filed[:4] == ['itr_consent_approved', 'itr_filed', 'itr_verified', 'loan_ready']
    with session_scope() as db:
        user = db.exec(select(User).where(User.web_session == session)).one()
        itr = db.exec(select(Itr).where(Itr.user_id == user.id)).one()
    assert itr.ack_no == 'SIMULATED-ACK-0001'
    assert user.stage == 'S6'


def test_first_time_snapshot_keeps_the_four_catalogue_warnings():
    snapshot = Snapshot(
        user_id=0,
        language='hi',
        loan_type='term',
        amount=200000,
        business_type='sole_prop',
        gst_registered=False,
        filed_itr_before=False,
        documents={'BANK_SET': 'dont_have', 'D11': 'dont_have', 'D3': 'dont_have'},
    )
    codes = [hit.code for hit in evaluate(snapshot)]
    assert codes == [
        'W_NO_ITR', 'W_SECOND_PROOF_MISSING', 'W_GST_NOT_REGISTERED', 'W_BALANCE_SHEET_MISSING',
    ]


def test_case_facts_do_not_invent_presumptive():
    snapshot = Snapshot(user_id=0, language='en', business_type='sole_prop', amount=200000)
    assert case_facts(snapshot)['entity'] == 'sole_prop'
    assert 'presumptive' not in case_facts(snapshot)
