import pytest

from app.checks.eligibility import filing_requirement, route_itr4
from app.checks.tax import CALCULATION_PARAMETERS, missing_year_parameters, year_rules

YEAR = '2025-26'


def eligible(**overrides):
    facts = {
        'entity': 'sole_prop',
        'residency': 'resident_other_than_rnor',
        'total_income': 800000,
        'house_properties': 1,
        'capital_gains': [],
        'agri_income': 0,
        'foreign_assets': False,
        'company_director': False,
        'unlisted_shares': False,
        'brought_forward_losses': False,
        'excluded_income': [],
        'presumptive': True,
        'turnover': 1000000,
        'specified_profession': False,
    }
    facts.update(overrides)
    return facts


def quiet_filing(**overrides):
    facts = {
        'entity': 'sole_prop',
        'loan_amount': 100000,
        'total_income': 300000,
        'belated': True,
        'earlier_10iea': False,
        'resident_individual': True,
        'age': 40,
        'turnover': 0,
        'professional_receipts': 0,
        'foreign_travel_self_or_others': 0,
        'electricity': 0,
        'tds_tcs': 0,
        'current_deposits': 0,
        'savings_deposits': 0,
    }
    facts.update(overrides)
    return facts


def test_confirmed_year_has_every_calculation_parameter():
    assert missing_year_parameters(YEAR) == []


def test_next_year_fails_closed_on_the_missing_parameters():
    missing = missing_year_parameters('2026-27')
    assert missing == list(CALCULATION_PARAMETERS)
    assert 'itr4_due_date' not in missing
    assert 'new_regime.slabs' in missing
    with pytest.raises(ValueError, match='new_regime.slabs'):
        year_rules('2026-27')


def test_resident_proprietor_on_44ad_stays_on_itr4():
    assert route_itr4(YEAR, eligible())['form'] == 'ITR-4'
    assert route_itr4(YEAR, eligible(house_properties=2))['status'] == 'selected'


def test_two_houses_is_still_itr4_and_a_third_is_routed():
    assert route_itr4(YEAR, eligible(house_properties=2))['form'] == 'ITR-4'
    routed = route_itr4(YEAR, eligible(house_properties=3))
    assert routed['status'] == 'routed' and routed['form'] == 'ITR-3'


def test_out_of_scope_cases_are_routed_and_missing_facts_are_not_guessed():
    commission = route_itr4(YEAR, eligible(excluded_income=['commission']))
    assert commission['form'] == 'ITR-3' and commission['ca_flag'] is True
    firm = route_itr4(YEAR, eligible(entity='partnership', excluded_income=['agency']))
    assert firm['form'] == 'ITR-5' and firm['ca_flag'] is True
    assert route_itr4(YEAR, {'entity': 'llp'})['form'] == 'ITR-5'
    assert route_itr4(YEAR, {'entity': 'company'})['form'] == 'ITR-6'
    professional = route_itr4(YEAR, eligible(specified_profession=True, presumptive=False))
    assert professional['form'] == 'ITR-4' and professional['ca_flag'] is False
    unknown = route_itr4(YEAR, eligible(residency=None))
    assert unknown['form'] is None and unknown['status'] == 'incomplete'
    assert 'residency' in unknown['missing']
    above = route_itr4(YEAR, eligible(total_income=5000001, residency=None))
    assert above['form'] == 'ITR-3' and above['status'] == 'routed'


def test_capital_gains_and_turnover_limits():
    assert route_itr4(YEAR, eligible(capital_gains=[{'section': '112A', 'amount': 125000}]))['form'] == 'ITR-4'
    assert route_itr4(YEAR, eligible(capital_gains=[{'section': '112A', 'amount': 125001}]))['form'] == 'ITR-3'
    assert route_itr4(YEAR, eligible(capital_gains=[{'section': 'STCG', 'amount': 1}]))['form'] == 'ITR-3'
    assert route_itr4(YEAR, eligible(turnover=30000001))['form'] == 'ITR-3'
    between = route_itr4(YEAR, eligible(turnover=25000000))
    assert between['form'] is None and 'cash_receipts_percent' in between['missing']
    assert route_itr4(YEAR, eligible(turnover=25000000, cash_receipts_percent=5))['form'] == 'ITR-4'
    assert route_itr4(YEAR, eligible(turnover=25000000, cash_receipts_percent=6))['form'] == 'ITR-3'


def test_44ae_does_not_inherit_the_44ad_turnover_limit():
    routed = route_itr4(YEAR, eligible(section='44AE', turnover=30000001, presumptive=True))
    assert routed['form'] == 'ITR-4'


def test_optional_filing_uses_pre_rebate_income_and_the_configured_triggers():
    assert filing_requirement(YEAR, quiet_filing())['status'] == 'optional'
    assert filing_requirement(YEAR, quiet_filing(total_income=400001))['status'] == 'mandatory'
    assert filing_requirement(YEAR, quiet_filing(turnover=6000001))['legally_required'] is True
    assert filing_requirement(YEAR, quiet_filing(turnover=6000000))['status'] == 'optional'
    assert filing_requirement(YEAR, quiet_filing(tds_tcs=25000))['status'] == 'mandatory'
    senior = filing_requirement(YEAR, quiet_filing(age=60, tds_tcs=25000))
    assert senior['status'] == 'optional'
    assert filing_requirement(YEAR, quiet_filing(age=60, tds_tcs=50000))['status'] == 'mandatory'
    ambiguous = filing_requirement(YEAR, quiet_filing(age=None, tds_tcs=30000))
    assert ambiguous['status'] == 'incomplete' and 'tds_tcs' in ambiguous['missing']
    loan = filing_requirement(YEAR, quiet_filing(loan_amount=200000))
    assert loan['status'] == 'mandatory' and 'loan_amount' in loan['reasons']
    assert filing_requirement(YEAR, quiet_filing(entity='partnership'))['status'] == 'mandatory'
    old = filing_requirement(YEAR, quiet_filing(earlier_10iea=True, total_income=250000, belated=False))
    assert old['status'] == 'optional' and old['regime'] == 'old'
    assert filing_requirement(YEAR, quiet_filing(earlier_10iea=True, total_income=250001))['status'] == 'mandatory'
    with pytest.raises(ValueError):
        filing_requirement('2026-27', quiet_filing())
