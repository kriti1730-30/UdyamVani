from datetime import date
from decimal import Decimal

import pytest

from app.checks.tax import new_regime_tax, presumptive_44ad, year_rules


def test_rebate_marginal_relief_and_firm():
    assert new_regime_tax('2025-26', 1210000)['before_cess'] == Decimal('10000')
    assert new_regime_tax('2025-26', 1200000)['total'] == 0
    assert new_regime_tax('2025-26', 1000000, firm=True)['total'] == Decimal('312000')
    assert new_regime_tax('2025-26', 1200000, resident_individual=False)['before_cess'] == 60000


def test_digital_deadline_and_cash_deposit():
    receipts = [(100000, 'UPI', date(2026, 8, 31), False),
                (100000, 'UPI', date(2026, 9, 1), False),
                (100000, 'UPI', date(2026, 8, 1), True)]
    assert presumptive_44ad('2025-26', receipts) == 22000


def test_unconfirmed_year_fails_closed():
    with pytest.raises(ValueError):
        year_rules('2026-27')
