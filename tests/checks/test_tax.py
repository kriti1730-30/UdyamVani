from datetime import date
from decimal import Decimal

import pytest

from app.checks.tax import interest_and_fees, new_regime_tax, presumptive_44ad, year_rules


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


def test_interest_and_late_fee_follow_the_configured_rates():
    filed = date(2026, 10, 15)
    estimate = interest_and_fees(
        '2025-26', tax=20000, total_income=600000, filing_date=filed,
        required_to_file=True, advance_tax_paid=10000, advance_tax_by_march=15000,
    )
    assert estimate['label'].startswith('Estimate')
    assert estimate['s234a_months'] == 2 and estimate['s234a'] == Decimal('200')
    assert estimate['s234b_months'] == 7 and estimate['s234b'] == Decimal('700')
    assert estimate['s234c'] == Decimal('50') and estimate['s234c_status'] == 'computed'
    assert estimate['s234f'] == Decimal('5000')

    on_time = interest_and_fees(
        '2025-26', tax=20000, total_income=400000, filing_date=date(2026, 8, 31),
        required_to_file=True, advance_tax_paid=18000,
    )
    assert on_time['s234a'] == 0 and on_time['s234b'] == 0 and on_time['s234f'] == 0

    small = interest_and_fees(
        '2025-26', tax=9999, total_income=500000, filing_date=filed,
        required_to_file=False,
    )
    assert small['advance_tax_applies'] is False
    assert small['s234b'] == 0 and small['s234c'] == 0 and small['s234f'] == 0

    other = interest_and_fees(
        '2025-26', tax=20000, total_income=500000, filing_date=filed,
        required_to_file=None, presumptive_44ad=False, advance_tax_paid=0,
    )
    assert other['s234c'] is None and other['s234c_status'] == 'not_44ad'
    assert other['s234f'] is None and other['s234f_status'] == 'incomplete'
