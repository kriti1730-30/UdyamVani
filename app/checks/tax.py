"""Tax computations using the explicitly configured financial-year parameters."""
from datetime import date
from decimal import Decimal

from app.content import get_content


def _d(value):
    return Decimal(str(value))


def year_rules(year):
    rules = get_content().rules['itr']['by_tax_year'][year]
    if 'new_regime' not in rules:
        raise ValueError(f'Tax calculation parameters are unavailable for {year}')
    return rules


def presumptive_44ad(year, receipts):
    """Receipts are (amount, mode, received_date, originally_cash) tuples."""
    rules = year_rules(year)
    scheme = rules['presumptive_44ad']
    deadline = date.fromisoformat(rules[scheme['digital_receipt_deadline_field']])
    total = Decimal(0)
    for amount, mode, received, originally_cash in receipts:
        amount = _d(amount)
        if amount < 0:
            raise ValueError('Negative receipt')
        digital = not originally_cash and mode in scheme['digital_receipt_modes'] and received <= deadline
        total += amount * _d(scheme['rate_digital_receipts'] if digital else scheme['rate_other'])
    return total


def new_regime_tax(year, income, *, resident_individual=True, firm=False):
    """Return tax before and after cess, without special-rate income or surcharge."""
    rules = year_rules(year)
    income = _d(income)
    if income < 0:
        raise ValueError('Negative taxable income')
    regime = rules['new_regime']
    if firm:
        tax = income * _d(rules['firm_and_llp_rate'])
        cess = _d(rules['firm_cess'])
    else:
        tax = sum((max(Decimal(0), min(income, _d(upper)) - _d(lower)) if upper is not None
                   else max(Decimal(0), income - _d(lower))) * _d(rate)
                  for lower, upper, rate in regime['slabs'])
        if resident_individual:
            limit = _d(regime['rebate_87a_income_limit'])
            if income <= limit:
                tax -= min(tax, _d(regime['rebate_87a_max']))
            elif regime['marginal_relief']:
                tax = min(tax, income - limit)
        cess = _d(regime['cess'])
    return {'before_cess': tax, 'cess': tax * cess, 'total': tax * (1 + cess)}
