from app.checks.drafts import validate_capital_rollforward, validate_drafts, validate_line_totals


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
