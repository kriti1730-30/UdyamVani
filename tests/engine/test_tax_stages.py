from datetime import date

from sqlmodel import select

from app.channels.base import InboundMessage
from app.db import session_scope
from app.engine import handle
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


def ids(session, **fields):
    return [reply.id for reply in handle(inbound(session, **fields))]


def test_s4_with_nothing_to_check_is_clear(database):
    session = make_user(database, 'S4')
    assert ids(session, text='ready') == ['checks_intro', 'all_clear']


def test_books_answer_selects_itr4_and_a_missing_fact_does_not(database):
    session = make_user(database, 'S5', business_type='sole_prop', prefill=FACTS)
    assert ids(session, text='file') == ['itr_books_ask']
    assert ids(session, type='interactive', reply_id='itr_books_ask:no_books') == [
        'itr_intro', 'itr_login_check',
    ]
    with session_scope() as db:
        itr = db.exec(select(Itr)).one()
    assert itr.form == 'ITR-4' and itr.return_json['routing']['ca_flag'] is False

    other = make_user(database, 'S5', session='filer-gap', business_type='sole_prop', prefill={})
    assert ids(other, text='file') == ['itr_books_ask']
    assert ids(other, type='interactive', reply_id='itr_books_ask:no_books') == []
    with session_scope() as db:
        user = db.exec(select(User).where(User.web_session == other)).one()
        gap = db.exec(select(Itr).where(Itr.user_id == user.id)).one()
    assert gap.form is None and gap.return_json['step'] == 'needs_facts'


def test_commission_and_company_are_routed_without_a_guess(database):
    commission = make_user(
        database, 'S5', session='commission', business_type='sole_prop',
        prefill={'excluded_income': ['commission']},
    )
    replies = handle(inbound(commission, text='file'))
    assert [reply.id for reply in replies] == ['itr_intro', 'itr_login_check']
    assert 'ITR-3' in replies[0].text
    with session_scope() as db:
        user = db.exec(select(User).where(User.web_session == commission)).one()
        itr = db.exec(select(Itr).where(Itr.user_id == user.id)).one()
    assert itr.return_json['routing']['ca_flag'] is True

    company = make_user(database, 'S5', session='company', business_type='company')
    assert ids(company, text='file') == ['itr_intro', 'itr_filer_choice']


def test_read_back_keeps_the_estimate_and_does_not_invent_an_acknowledgement(database, monkeypatch):
    monkeypatch.setattr('app.engine.s5_filing.today', lambda: date(2026, 11, 29))
    session = make_user(database, 'S5', session='readback', business_type='sole_prop', prefill=FACTS)
    ids(session, text='file')
    ids(session, type='interactive', reply_id='itr_books_ask:no_books')
    ids(session, type='interactive', reply_id='itr_login_check:yes')
    assert ids(session, type='interactive', reply_id='itr_consent_ask:send') == ['itr_consent_sent']
    with session_scope() as db:
        user = db.exec(select(User).where(User.web_session == session)).one()
        itr = db.exec(select(Itr).where(Itr.user_id == user.id)).one()
        itr.client_status = 'APPROVED'
        db.add(itr)
    replies = handle(inbound(session, text='approved'))
    assert [reply.id for reply in replies] == [
        'itr_consent_approved', 'itr_44ad_warning', 'itr_late_fee_info', 'itr_summary_readback',
    ]
    assert ids(session, type='interactive', reply_id='itr_summary_readback:file') == []
    with session_scope() as db:
        user = db.exec(select(User).where(User.web_session == session)).one()
        itr = db.exec(select(Itr).where(Itr.user_id == user.id)).one()
    assert itr.ack_no is None and itr.return_json['step'] == 'ready_to_submit'
    assert itr.return_json['estimate']['s234a'] is None
    assert itr.return_json['estimate']['label'].startswith('Estimate')
