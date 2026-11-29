"""Lane C acceptance: Persona 2's turnover warning, and a first-time filer's package."""
from sqlmodel import select

from app.checks.drafts import draft_statements, first_time_readiness, project_statements
from app.content import get_content
from app.db import session_scope
from app.models import Document, LoanWarning, Profile, User


def test_persona_2_fires_turnover_mismatch(chat):
    """GST turnover 12% above the ITR (560000 vs 500000) on the FY window."""
    chat.ids('namaste')
    with session_scope() as db:
        user = db.exec(select(User).where(User.web_session == chat.session)).one()
        user.stage = 'S4'
        user.language = 'en'
        db.add(Profile(
            user_id=user.id, business_type='partnership', amount=800000,
            gst_registered=True, audited=False,
        ))
        db.add(Document(
            user_id=user.id, code='D8', status='received',
            extracted_json={'registered': True, 'fy_taxable_turnover': 560000},
        ))
        db.add(Document(
            user_id=user.id, code='D3', status='received',
            extracted_json={'turnover': 500000},
        ))
        db.add(user)
    assert chat.ids('papers are in') == ['checks_intro', 'warn_fix']
    with session_scope() as db:
        warning = db.exec(select(LoanWarning)).one()
    assert warning.code == 'W_TURNOVER_MISMATCH' and warning.bucket == 'fix'


def test_first_time_filer_passes_readiness():
    draft = draft_statements(
        '2025-26', bank_window='financial_year', bank_closing=5000, cash_in_hand=1000,
        stock=2000, debtors=3000, creditors=400, loans=600, revenue=10000, expenses=9000,
    )
    projected = project_statements(draft, loan_type='working_capital')
    rules = get_content().rules['loan']
    ready = first_time_readiness(
        filed_before=False, loan_amount=rules['document_line_amount'], fy_itr=True,
        balance_sheet=draft['verified'], pnl=draft['verified'],
        projected_balance_sheet=projected['status'] == 'projected',
        projected_pnl=bool(projected['projected_pnl']), current_sales=True,
        second_year_present=False,
    )
    assert draft['verified'] is True
    assert projected['years'] == rules['projected_years_working_capital']
    assert ready['ready'] is True
    assert ready['blocks_on_two_years'] is False
    assert ready['inform'] == ['missing_second_year']
