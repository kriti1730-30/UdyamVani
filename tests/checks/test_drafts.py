from app.checks.drafts import validate_drafts


def test_draft_gates():
    data = dict(assets=[1000], liabilities=[300], capital=700, revenue=[10000],
                expenses=[9000], profit=1000, itr_turnover=10000, presumptive_floor=800)
    assert validate_drafts(**data) == []
    assert 'negative_capital' in validate_drafts(**{**data, 'capital': -1})
    assert 'presumptive_floor' in validate_drafts(**{**data, 'profit': 799})
    assert 'itr_turnover' in validate_drafts(**{**data, 'itr_turnover': 10101})
