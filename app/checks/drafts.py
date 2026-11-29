"""Arithmetic gates for financial drafts; callers supply the extracted line items."""
from decimal import Decimal

from app.content import get_content


def _sum(lines):
    return sum((Decimal(str(value)) for value in lines), Decimal(0))


def _tolerance():
    return Decimal(str(get_content().rules['checks']['pnl_vs_itr_tolerance_rupees']))


def validate_drafts(*, assets, liabilities, capital, revenue, expenses, profit,
                    itr_turnover, presumptive_floor):
    """Return failed gate identifiers. Never silently mark a failed draft verified."""
    tolerance = _tolerance()
    capital, profit = Decimal(str(capital)), Decimal(str(profit))
    failures = []
    if capital < 0:
        failures.append('negative_capital')
    if abs(_sum(assets) - (_sum(liabilities) + capital)) > tolerance:
        failures.append('balance_sheet')
    if abs(_sum(revenue) - _sum(expenses) - profit) > tolerance:
        failures.append('profit_and_loss')
    if abs(_sum(revenue) - Decimal(str(itr_turnover))) > tolerance:
        failures.append('itr_turnover')
    if profit < Decimal(str(presumptive_floor)):
        failures.append('presumptive_floor')
    return failures


def validate_line_totals(schedules):
    """Each declared total must equal the sum of its own lines."""
    tolerance = _tolerance()
    failures = []
    for name, schedule in schedules.items():
        if abs(_sum(schedule['lines']) - Decimal(str(schedule['total']))) > tolerance:
            failures.append(name)
    return failures


def validate_capital_rollforward(*, opening, profit, drawings, closing):
    """Prior-year capital rolls forward only when every figure was supplied."""
    if opening is None:
        return []
    if profit is None or drawings is None or closing is None:
        return ['capital_rollforward_incomplete']
    expected = Decimal(str(opening)) + Decimal(str(profit)) - Decimal(str(drawings))
    if abs(expected - Decimal(str(closing))) > _tolerance():
        return ['capital_rollforward']
    return []
