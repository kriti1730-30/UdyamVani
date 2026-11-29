"""Arithmetic gates for financial drafts; callers supply the extracted line items."""
from decimal import Decimal

from app.content import get_content


def _sum(lines):
    return sum((Decimal(str(value)) for value in lines), Decimal(0))


def validate_drafts(*, assets, liabilities, capital, revenue, expenses, profit,
                    itr_turnover, presumptive_floor):
    """Return failed gate identifiers. Never silently mark a failed draft verified."""
    tolerance = Decimal(str(get_content().rules['checks']['pnl_vs_itr_tolerance_rupees']))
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
