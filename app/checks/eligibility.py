"""ITR-4 eligibility. A known exclusion is routed; a missing fact is never filled in."""
from decimal import Decimal

from app.checks.tax import rule_path, year_rules
from app.content import get_content

# Locked form ids (05_ITR_FILING.md). Rates and limits stay in rules.json.
_FALLBACK_FORM = {
    'sole_prop': 'ITR-3',
    'individual': 'ITR-3',
    'huf': 'ITR-3',
    'partnership': 'ITR-5',
}
_LOCKED_FORM = {'company': 'ITR-6', 'llp': 'ITR-5'}
_PERSON = {'sole_prop': 'individual', 'individual': 'individual', 'huf': 'huf'}


def _d(value):
    return Decimal(str(value))


def _present(facts, key):
    return key in facts and facts[key] is not None


def _exclusion_flags(facts, names):
    if isinstance(facts.get('excluded_income'), (list, tuple)):
        found = set(facts['excluded_income'])
        return {name: name in found for name in names}
    if all(_present(facts, name) for name in names):
        return {name: bool(facts[name]) for name in names}
    return None


def _resolve(ref):
    current = get_content().rules
    for part in str(ref).split('.'):
        current = current[part]
    return current


def _crosses(value, threshold, operator):
    value, threshold = _d(value), _d(threshold)
    if operator == 'gt':
        return value > threshold
    if operator == 'gte':
        return value >= threshold
    raise ValueError(f'Unknown filing operator {operator}')


def _basic_exemption(year, facts):
    """Return (limit, regime) or (None, None) when the regime is not known."""
    if facts.get('earlier_10iea') is True:
        return _d(rule_path(year, 'new_regime.old_regime_basic_exemption')), 'old'
    if facts.get('earlier_10iea') is False:
        return _d(rule_path(year, 'new_regime.basic_exemption')), 'new'
    if facts.get('belated') is True and rule_path(year, 'regime_for_belated_business_return.default') == 'new':
        return _d(rule_path(year, 'new_regime.basic_exemption')), 'new'
    return None, None


def _tds_state(year, facts):
    """True, False, or None when age/residency would change the answer."""
    if not _present(facts, 'tds_tcs'):
        return None
    base_hit = _crosses(
        facts['tds_tcs'],
        rule_path(year, 'mandatory_filing_triggers')['tds_tcs'],
        rule_path(year, 'mandatory_filing_operators')['tds_tcs'],
    )
    senior_hit = _crosses(
        facts['tds_tcs'],
        rule_path(year, 'tds_tcs_override.threshold'),
        rule_path(year, 'tds_tcs_override.operator'),
    )
    if base_hit == senior_hit:
        return base_hit
    resident = facts.get('resident_individual')
    age_known = _present(facts, 'age')
    if resident is True and age_known:
        senior = facts['age'] >= rule_path(year, 'tds_tcs_override.minimum_age_any_time_in_year')
        return senior_hit if senior else base_hit
    if resident is False:
        return base_hit
    return None


def _trigger_state(year, facts):
    fired, unknown = [], []
    tds = _tds_state(year, facts)
    if tds is None:
        unknown.append('tds_tcs')
    elif tds:
        fired.append('tds_tcs')
    triggers = rule_path(year, 'mandatory_filing_triggers')
    operators = rule_path(year, 'mandatory_filing_operators')
    for key, threshold in triggers.items():
        if key == 'tds_tcs':
            continue
        if not _present(facts, key):
            unknown.append(key)
        elif _crosses(facts[key], threshold, operators[key]):
            fired.append(key)
    return fired, unknown


def filing_requirement(year, facts):
    """Legal duty and the product's optional sub-document-line route.

    Optional only for the configured borrower, below the document line, at or
    under the regime's basic exemption, with no mandatory trigger. Anything
    else known to fail that test is mandatory. Unknown facts stay incomplete.
    """
    year_rules(year)
    fired, unknown = _trigger_state(year, facts)
    exemption, regime = _basic_exemption(year, facts)
    income_known = _present(facts, 'total_income')
    legal = None
    legal_reasons = list(fired)
    if fired:
        legal = True
    elif income_known and exemption is not None and _d(facts['total_income']) > exemption:
        legal = True
        legal_reasons.append('total_income')
    elif not unknown and income_known and exemption is not None:
        legal = False

    borrower = rule_path(year, 'optional_filing.borrower')
    line = _d(_resolve(rule_path(year, 'optional_filing.loan_amount_below')))
    entity = facts.get('entity')
    loan_known = _present(facts, 'loan_amount')
    optional_closed = []
    if entity is not None and entity != borrower:
        optional_closed.append('borrower')
    if loan_known and _d(facts['loan_amount']) >= line:
        optional_closed.append('loan_amount')

    if legal is True or optional_closed:
        status = 'mandatory'
    elif (
        legal is False
        and not optional_closed
        and entity == borrower
        and loan_known
        and _d(facts['loan_amount']) < line
        and rule_path(year, 'optional_filing.requires_no_mandatory_filing_trigger')
    ):
        status = 'optional'
    else:
        status = 'incomplete'

    missing = list(unknown)
    if not income_known:
        missing.append('total_income')
    if exemption is None:
        missing.append('regime')
    if entity is None:
        missing.append('entity')
    if not loan_known:
        missing.append('loan_amount')
    return {
        'year': year,
        'status': status,
        'legally_required': legal,
        'regime': regime,
        'reasons': legal_reasons + optional_closed,
        'missing': [] if status != 'incomplete' else missing,
        'recommended_when_optional': status == 'optional',
        'citation': f'itr.by_tax_year.{year}.mandatory_filing_triggers',
    }


def _gains_state(year, facts):
    if 'capital_gains' not in facts or facts['capital_gains'] is None:
        return None
    limit = _d(rule_path(year, 'ltcg_112a_exempt_limit'))
    for gain in facts['capital_gains']:
        if gain.get('section') != '112A':
            return False
        if gain.get('amount') is None:
            return None
        if _d(gain['amount']) > limit:
            return False
    return True


def _turnover_state(year, facts):
    """True when 44AD turnover is inside the configured limit, False when outside, None if unknown."""
    if not _present(facts, 'turnover'):
        return None
    turnover = _d(facts['turnover'])
    limit = _d(rule_path(year, 'presumptive_44ad.turnover_limit'))
    higher = _d(rule_path(year, 'presumptive_44ad.turnover_limit_if_cash_receipts_within_5_percent'))
    cash_max = _d(rule_path(year, 'presumptive_44ad.cash_receipts_percent_max_for_higher_limit'))
    if turnover <= limit:
        return True
    if turnover <= higher:
        if not _present(facts, 'cash_receipts_percent'):
            return None
        return _d(facts['cash_receipts_percent']) <= cash_max
    return False


def _fallback(entity):
    return _FALLBACK_FORM.get(entity)


def route_itr4(year, facts):
    """Select ITR-4 or route to the locked other form. Never guess a missing fact."""
    rules = year_rules(year)
    eligibility = rules['itr4_eligibility']
    entity = facts.get('entity')
    result = {
        'year': year,
        'status': 'incomplete',
        'form': None,
        'reasons': [],
        'ca_flag': False,
        'missing': [],
        'citation': f'itr.by_tax_year.{year}.itr4_eligibility',
    }
    if entity in _LOCKED_FORM:
        result.update(status='selected', form=_LOCKED_FORM[entity], reasons=[entity])
        return result
    if entity not in _FALLBACK_FORM:
        result['missing'] = ['entity']
        return result

    names = list(rule_path(year, 'presumptive_44ad.excluded_income'))
    flags = _exclusion_flags(facts, names)
    if flags and any(flags.values()):
        result.update(
            status='routed',
            form=_fallback(entity),
            reasons=[name for name in names if flags[name]],
            ca_flag=True,
        )
        return result

    reasons = []
    missing = []
    person = _PERSON.get(entity, entity)
    if person not in eligibility['types'] and entity not in eligibility['types']:
        reasons.append('entity')
    residency = facts.get('residency') if _present(facts, 'residency') else None
    if residency is None:
        missing.append('residency')
    elif residency != eligibility['residency']:
        reasons.append('residency')
    if not _present(facts, 'total_income'):
        missing.append('total_income')
    elif _d(facts['total_income']) > _d(rules['itr4_total_income_limit']):
        reasons.append('total_income')
    if not _present(facts, 'house_properties'):
        missing.append('house_properties')
    elif facts['house_properties'] > rules['max_house_properties']:
        reasons.append('house_properties')
    gains = _gains_state(year, facts)
    if gains is None:
        missing.append('capital_gains')
    elif gains is False:
        reasons.append('capital_gains')
    if not _present(facts, 'agri_income'):
        missing.append('agri_income')
    elif _d(facts['agri_income']) > _d(rules['agri_income_itr4_limit']):
        reasons.append('agri_income')
    for name in eligibility['exclusions']:
        if not _present(facts, name):
            missing.append(name)
        elif facts[name]:
            reasons.append(name)
    if flags is None:
        missing.append('excluded_income')

    specified = facts.get('specified_profession') is True
    section = facts.get('section')
    qualifying = eligibility['qualifying_presumptive_sections']
    uses_44ad = not specified and section in (None, '44AD')
    if specified:
        section = section or '44ADA'
    elif section is None and facts.get('presumptive') is True:
        section = '44AD'
    if section is not None and section not in qualifying and not specified:
        reasons.append('section')
    if not specified and facts.get('presumptive') is False:
        reasons.append('not_presumptive')
    elif not specified and 'presumptive' not in facts and section is None:
        missing.append('presumptive')
    if uses_44ad and (facts.get('presumptive') is True or section == '44AD'):
        turnover = _turnover_state(year, facts)
        if turnover is None:
            missing.append('turnover' if not _present(facts, 'turnover') else 'cash_receipts_percent')
        elif turnover is False:
            reasons.append('turnover')

    if reasons:
        result.update(status='routed', form=_fallback(entity), reasons=reasons)
        return result
    if missing:
        result['missing'] = missing
        return result
    result.update(status='selected', form='ITR-4', reasons=['itr4_eligible'])
    return result
