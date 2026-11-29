from datetime import date
from decimal import Decimal

from app.checks.turnover import (
    current_window_findings,
    financial_year_findings,
    gst_due_date,
    gst_returns_missing,
    low_bank_use,
)
from app.content import get_content


def _codes(findings):
    return [item['code'] for item in findings]


def test_persona_2_gst_twelve_percent_above_itr_fires_mismatch():
    findings = financial_year_findings(registered=True, gst_taxable=560000, itr_turnover=500000)
    assert findings == [{'code': 'W_TURNOVER_MISMATCH', 'reason': 'itr_below_gst', 'severity': 'WARN'}]


def test_fy_directions_and_the_gst_tax_gap_are_not_reimplemented():
    included = financial_year_findings(
        registered=True, gst_taxable=400000, itr_turnover=502000, outward_tax=100000,
    )
    assert included[0]['reason'] == 'ITR turnover seems to include GST'
    assert included[0]['code'] is None
    assert financial_year_findings(registered=False, gst_taxable=560000, itr_turnover=500000) == []
    assert financial_year_findings(registered=True, gst_taxable=200000, itr_turnover=0) == []
    bank = financial_year_findings(registered=True, gst_tax_inclusive=200000, bank_credits=300000)
    assert bank[0]['reason'] == 'excess_bank_credits'
    assert financial_year_findings(registered=True, pnl_revenue=10101, itr_turnover=10000)[0]['reason'] == 'pnl_vs_itr'
    assert financial_year_findings(registered=True, pnl_revenue=10100, itr_turnover=10000) == []


def test_current_window_uses_only_enclosed_due_quarters():
    periods = [
        {'start': date(2026, 4, 1), 'end': date(2026, 6, 30), 'return': 'GSTR-3B',
         'tax_inclusive': 1000, 'bank_credits': 999999, 'filed': True},
        {'start': date(2026, 7, 1), 'end': date(2026, 9, 30), 'return': 'GSTR-3B',
         'tax_inclusive': 100000, 'bank_credits': 100000, 'filed': True},
        {'start': date(2026, 10, 1), 'end': date(2026, 10, 31), 'return': 'GSTR-3B',
         'tax_inclusive': 1000, 'bank_credits': 999999, 'filed': True},
    ]
    findings, pending = current_window_findings(
        window_start=date(2026, 5, 1), window_end=date(2026, 10, 31), periods=periods,
        frequency='qrmp', as_of=date(2026, 10, 31), registered=True, state='Gujarat',
    )
    assert findings == [] and pending == []
    early, _ = current_window_findings(
        window_start=date(2026, 5, 1), window_end=date(2026, 10, 31), periods=periods,
        frequency='qrmp', as_of=date(2026, 10, 22), registered=True, state='Gujarat',
    )
    assert early == []
    mismatch, _ = current_window_findings(
        window_start=date(2026, 7, 1), window_end=date(2026, 9, 30),
        periods=[periods[1] | {'bank_credits': 300000, 'tax_inclusive': 200000}],
        frequency='qrmp', as_of=date(2026, 10, 31), registered=True, state='Gujarat',
    )
    assert mismatch[0]['reason'] == 'excess_bank_credits'


def test_unknown_qrmp_state_stays_pending_and_composition_ignores_3b():
    quarter = {'start': date(2026, 7, 1), 'end': date(2026, 9, 30), 'return': 'GSTR-3B',
               'tax_inclusive': 200000, 'bank_credits': 300000, 'filed': False}
    findings, pending = current_window_findings(
        window_start=date(2026, 7, 1), window_end=date(2026, 9, 30), periods=[quarter],
        frequency='qrmp', as_of=date(2026, 11, 1), registered=True, state='Unknown',
    )
    assert findings == [] and pending == [quarter]
    composition, _ = current_window_findings(
        window_start=date(2026, 7, 1), window_end=date(2026, 9, 30), periods=[quarter],
        frequency='cmp08', as_of=date(2026, 11, 1), registered=True, scheme='composition',
    )
    assert composition == []


def test_due_dates_and_missing_returns_come_from_rules():
    rules = get_content().rules['gst']['due_dates']
    assert gst_due_date(date(2026, 5, 31), frequency='monthly') == date(2026, 6, rules['monthly_3b_day'])
    assert gst_due_date(date(2026, 9, 30), frequency='qrmp', state='Gujarat') == date(2026, 10, 22)
    assert gst_due_date(date(2026, 9, 30), frequency='qrmp', state='Delhi') == date(2026, 10, 24)
    assert gst_due_date(date(2026, 9, 30), frequency='cmp08') == date(2026, 10, rules['cmp08_day'])
    assert gst_due_date(date(2026, 3, 31), frequency='annual') == date(2026, 6, 30)
    assert gst_due_date(date(2026, 9, 30), frequency='qrmp', state='Nowhere') is None

    month = {'start': date(2026, 5, 1), 'end': date(2026, 5, 31), 'return': 'GSTR-3B', 'filed': False}
    open_returns, _ = gst_returns_missing(
        [month], frequency='monthly', as_of=date(2026, 6, 21), registered=True,
    )
    not_yet, _ = gst_returns_missing(
        [month], frequency='monthly', as_of=date(2026, 6, 20), registered=True,
    )
    assert _codes(open_returns) == ['W_GST_RETURNS_MISSING'] and not_yet == []
    assert gst_returns_missing([month], frequency='monthly', as_of=date(2026, 7, 1), registered=False) == ([], [])


def test_low_bank_use_reads_the_configured_percent():
    percent = get_content().rules['flow']['low_bank_use_percent']
    sales = 100000
    at_floor = Decimal(percent) * sales / 100
    assert low_bank_use(sales=sales, digital_receipts=at_floor) == []
    assert low_bank_use(sales=sales, digital_receipts=at_floor - 1)[0]['code'] == 'W_LOW_BANK_USE'
    assert low_bank_use(sales=sales, net_credits=0)[0]['reason'] == 'zero_credits'
    assert low_bank_use(sales=0, net_credits=0, digital_receipts=0) == []
