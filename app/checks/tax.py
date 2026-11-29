"""Tax computations using the explicitly configured financial-year parameters."""
from datetime import date, timedelta
from decimal import Decimal

from app.content import get_content

# Leaves the calculators read. A year that omits any of these fails closed.
CALCULATION_PARAMETERS = (
    'assessment_year',
    'belated_deadline',
    'itr4_total_income_limit',
    'max_house_properties',
    'ltcg_112a_exempt_limit',
    'agri_income_itr4_limit',
    'itr4_eligibility.residency',
    'itr4_eligibility.types',
    'itr4_eligibility.qualifying_presumptive_sections',
    'itr4_eligibility.only_permitted_capital_gain',
    'itr4_eligibility.exclusions',
    'mandatory_filing_triggers',
    'mandatory_filing_operators',
    'tds_tcs_override.resident_individual',
    'tds_tcs_override.minimum_age_any_time_in_year',
    'tds_tcs_override.threshold',
    'tds_tcs_override.operator',
    'optional_filing.borrower',
    'optional_filing.loan_amount_below',
    'optional_filing.requires_no_mandatory_filing_trigger',
    'presumptive_44ad.rate_digital_receipts',
    'presumptive_44ad.rate_other',
    'presumptive_44ad.turnover_limit',
    'presumptive_44ad.cash_receipts_percent_max_for_higher_limit',
    'presumptive_44ad.turnover_limit_if_cash_receipts_within_5_percent',
    'presumptive_44ad.digital_receipt_deadline_field',
    'presumptive_44ad.digital_receipt_modes',
    'presumptive_44ad.excluded_income',
    'presumptive_44ada.rate',
    'new_regime.slabs',
    'new_regime.basic_exemption',
    'new_regime.old_regime_basic_exemption',
    'new_regime.rebate_87a_max',
    'new_regime.rebate_87a_income_limit',
    'new_regime.marginal_relief',
    'new_regime.cess',
    'firm_and_llp_rate',
    'firm_cess',
    'regime_for_belated_business_return.default',
    'interest_and_fees.s234a_monthly_rate',
    'interest_and_fees.s234b_monthly_rate',
    'interest_and_fees.advance_tax_min_percent',
    'interest_and_fees.s234b_from',
    'interest_and_fees.s234c_44ad_rate',
    'interest_and_fees.s234c_44ad_months',
    'interest_and_fees.s234c_44ad_due_date',
    'interest_and_fees.s234c_44ad_target_percent',
    'interest_and_fees.advance_tax_threshold',
    'interest_and_fees.s234f.income_breakpoint',
    'interest_and_fees.s234f.income_at_or_below',
    'interest_and_fees.s234f.income_above',
    'interest_and_fees.s234f.not_required_to_file',
    'estimate_label',
)


def _d(value):
    return Decimal(str(value))


def _dig(block, path):
    current = block
    for part in path.split('.'):
        if not isinstance(current, dict) or part not in current or current[part] is None:
            return None
        current = current[part]
    return current


def year_block(year):
    try:
        return get_content().rules['itr']['by_tax_year'][year]
    except KeyError:
        raise ValueError(f'Tax year {year} is not in rules.json') from None


def missing_year_parameters(year):
    """Dotted paths in CALCULATION_PARAMETERS that this year does not set."""
    block = year_block(year)
    return [path for path in CALCULATION_PARAMETERS if _dig(block, path) is None]


def year_rules(year):
    missing = missing_year_parameters(year)
    if missing:
        raise ValueError(
            f'Tax calculation parameters are unavailable for {year}: {", ".join(missing)}'
        )
    return year_block(year)


def rule_path(year, path):
    """One configured value. Refuses a year whose calculation parameters are incomplete."""
    return _dig(year_rules(year), path)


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


def months_or_part(start, end):
    """Calendar months touched by the inclusive period from start through end."""
    if end < start:
        return 0
    return (end.year - start.year) * 12 + (end.month - start.month) + 1


def _month_day(block, token):
    """MM-DD placed in the financial year. March belongs to the year the FY ends."""
    month, day = (int(part) for part in token.split('-'))
    start = date.fromisoformat(block['fy_start_date'])
    end = date.fromisoformat(block['fy_end_date'])
    return date(end.year if month < start.month else start.year, month, day)


def interest_and_fees(year, *, tax, total_income, filing_date, required_to_file,
                      tds=0, advance_tax_paid=0, advance_tax_by_march=None,
                      presumptive_44ad=True, due_date=None):
    """Sections 234A, 234B, 234C (44AD installment only) and 234F.

    The result is an estimate. A non-44AD 234C schedule is not in rules.json,
    so that amount stays unset instead of being invented. 234F stays unset
    when it is not known whether a return was required.
    """
    rules = year_rules(year)
    fees = rules['interest_and_fees']
    tax, total_income, tds = _d(tax), _d(total_income), _d(tds)
    advance_known = advance_tax_paid is not None
    if advance_known:
        advance_tax_paid = _d(advance_tax_paid)
    if min(tax, total_income, tds) < 0 or (advance_known and advance_tax_paid < 0):
        raise ValueError('Negative tax input')
    if not advance_known:
        due = due_date or date.fromisoformat(rules['itr4_due_date'])
        a_months = section_a = b_months = section_b = None
        c_months = section_c = None
        c_status = 'incomplete'
        advance_applies = None
        late = fees['s234f']
        section_f, f_status = _late_fee(late, total_income, filing_date, due, required_to_file)
        return _estimate(rules, year, section_a, a_months, section_b, b_months, section_c, c_months,
                         c_status, section_f, f_status, advance_applies)
    assessed = max(Decimal(0), tax - tds)
    due = due_date or date.fromisoformat(rules['itr4_due_date'])
    threshold = _d(fees['advance_tax_threshold'])
    advance_applies = assessed >= threshold
    paid_by_march = advance_tax_paid if advance_tax_by_march is None else _d(advance_tax_by_march)

    if filing_date > due:
        unpaid = max(Decimal(0), assessed - advance_tax_paid)
        a_months = months_or_part(due + timedelta(days=1), filing_date)
        section_a = unpaid * _d(fees['s234a_monthly_rate']) * a_months
    else:
        a_months, section_a = 0, Decimal(0)

    ay_start = date.fromisoformat(rules['fy_end_date']) + timedelta(days=1)
    minimum = assessed * _d(fees['advance_tax_min_percent']) / Decimal(100)
    if advance_applies and advance_tax_paid < minimum and filing_date >= ay_start:
        b_months = months_or_part(ay_start, filing_date)
        section_b = max(Decimal(0), assessed - advance_tax_paid) * _d(fees['s234b_monthly_rate']) * b_months
    else:
        b_months, section_b = 0, Decimal(0)

    if not presumptive_44ad:
        c_months, section_c, c_status = None, None, 'not_44ad'
    elif not advance_applies:
        c_months, section_c, c_status = 0, Decimal(0), 'computed'
    else:
        installment = _month_day(rules, fees['s234c_44ad_due_date'])
        c_months = int(fees['s234c_44ad_months'])
        if filing_date <= installment:
            section_c = Decimal(0)
        else:
            target = assessed * _d(fees['s234c_44ad_target_percent']) / Decimal(100)
            shortfall = max(Decimal(0), target - paid_by_march)
            section_c = shortfall * _d(fees['s234c_44ad_rate']) * c_months
        c_status = 'computed'

    section_f, f_status = _late_fee(fees['s234f'], total_income, filing_date, due, required_to_file)
    return _estimate(rules, year, section_a, a_months, section_b, b_months, section_c, c_months,
                     c_status, section_f, f_status, advance_applies)


def _late_fee(late, total_income, filing_date, due, required_to_file):
    if required_to_file is None:
        return None, 'incomplete'
    if filing_date <= due:
        return Decimal(0), 'computed'
    if not required_to_file:
        return _d(late['not_required_to_file']), 'computed'
    if total_income <= _d(late['income_breakpoint']):
        return _d(late['income_at_or_below']), 'computed'
    return _d(late['income_above']), 'computed'


def _estimate(rules, year, section_a, a_months, section_b, b_months, section_c, c_months,
              c_status, section_f, f_status, advance_applies):
    return {
        'label': rules['estimate_label'],
        'citation': f'itr.by_tax_year.{year}.interest_and_fees',
        's234a': section_a,
        's234a_months': a_months,
        's234b': section_b,
        's234b_months': b_months,
        's234c': section_c,
        's234c_months': c_months,
        's234c_status': c_status,
        's234f': section_f,
        's234f_status': f_status,
        'advance_tax_applies': advance_applies,
    }
