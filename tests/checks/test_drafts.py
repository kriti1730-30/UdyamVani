import pytest

from app.checks.drafts import (
    draft_statements,
    first_time_readiness,
    project_statements,
    validate_capital_rollforward,
    validate_drafts,
    validate_line_totals,
)
from app.content import get_content


def test_draft_gates():
    data = dict(assets=[1000], liabilities=[300], capital=700, revenue=[10000],
                expenses=[9000], profit=1000, itr_turnover=10000, presumptive_floor=800)
    assert validate_drafts(**data) == []
    assert 'negative_capital' in validate_drafts(**{**data, 'capital': -1})
    assert 'presumptive_floor' in validate_drafts(**{**data, 'profit': 799})
    assert 'itr_turnover' in validate_drafts(**{**data, 'itr_turnover': 10101})


def test_itr4_line_totals_and_capital_rollforward():
    assert validate_line_totals({'assets': {'lines': [400, 600], 'total': 1000}}) == []
    assert validate_line_totals({'assets': {'lines': [400, 600], 'total': 1101}}) == ['assets']
    assert validate_capital_rollforward(opening=None, profit=100, drawings=20, closing=80) == []
    assert validate_capital_rollforward(opening=500, profit=200, drawings=50, closing=650) == []
    assert validate_capital_rollforward(opening=500, profit=200, drawings=50, closing=751) == ['capital_rollforward']
    assert validate_capital_rollforward(opening=500, profit=200, drawings=None, closing=700) == [
        'capital_rollforward_incomplete'
    ]


def _draft(**overrides):
    values = dict(
        year='2025-26', bank_window='financial_year', bank_closing=5000, cash_in_hand=1000,
        stock=2000, debtors=3000, creditors=400, loans=600, revenue=10000, expenses=9000,
    )
    values.update(overrides)
    return draft_statements(**values)


def test_d11_uses_the_full_year_statement_and_plugs_capital():
    draft = _draft()
    assert draft['as_on'] == '2026-03-31'
    assert draft['marked'] == 'draft'
    assert draft['balance_sheet']['capital'] == 10000
    assert draft['financial_particulars']['cash_in_hand'] == 1000
    assert draft['financial_particulars']['capital'] == draft['balance_sheet']['capital']
    assert draft['verified'] is True
    with pytest.raises(ValueError, match='D4'):
        _draft(bank_window='d4')
    with pytest.raises(ValueError, match='stock'):
        _draft(stock=None)


def test_projected_sheet_keeps_the_balance_and_readiness_ignores_the_missing_year():
    draft = _draft()
    projected = project_statements(draft, loan_type='working_capital')
    rules = get_content().rules['loan']
    assert projected['years'] == rules['projected_years_working_capital']
    sheet = projected['sheets'][-1]
    assets = sum(sheet['assets'].values())
    assert assets - sum(sheet['liabilities'].values()) == sheet['capital']
    assert sheet['assets']['cash_in_hand'] == 2000
    assert project_statements(draft, loan_type='term')['status'] == 'incomplete'
    assert project_statements(draft, loan_type='composite')['missing'] == ['projection_period']
    ready = first_time_readiness(
        filed_before=False, loan_amount=rules['document_line_amount'], fy_itr=True,
        balance_sheet=draft['verified'], pnl=draft['verified'],
        projected_balance_sheet=True, projected_pnl=True, current_sales=True,
        second_year_present=False,
    )
    assert ready['ready'] is True and ready['blocks_on_two_years'] is False
    assert ready['inform'] == ['missing_second_year']
    below = first_time_readiness(
        filed_before=False, loan_amount=rules['document_line_amount'] - 1, fy_itr=True,
        balance_sheet=True, pnl=True, projected_balance_sheet=True, projected_pnl=True,
        current_sales=True, second_year_present=False,
    )
    assert below['applies'] is False
