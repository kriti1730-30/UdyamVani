"""Lane B persona checks: fixtures/personas.json verification_cases for D4.

Each case reads its expected outcome tokens from the persona fixture and runs the matching
SIMULATED statement through app.documents.d4. The engine wiring of D4 (S3) belongs to the
engine lane; these tests call the documents layer directly.
"""

import json
from datetime import date
from pathlib import Path

import pytest

from app.documents import d4
from app.documents.amounts import parse_amount
from tests.documents.helpers import load
from tests.documents.pdfmaker import edit_page, make_pdf, statement_pages

PERSONAS = json.loads((Path(__file__).resolve().parents[2] / "fixtures" / "personas.json").read_text(encoding="utf-8"))


def expected(given_prefix):
    case = next(c for c in PERSONAS["verification_cases"] if c["given"].startswith(given_prefix))
    return set(case["expect"])


def sweep_pdf():
    fx = load("sweep_mod.json")
    pages = statement_pages(fx["rows"], opening=fx["opening"], closing=fx["closing"], per_page=4,
                            summary={"credits": "1,82,812.00", "debits": "70,000.00"})
    return pages, make_pdf(pages)


def test_sweep_and_mod_credits_are_excluded_from_sales():
    _, pdf = sweep_pdf()
    result = d4.analyse_pdf(pdf)
    assert expected("FD sweep and reversal") <= result.outcomes
    assert result.assessment.level == "L2"
    assert result.netting.net_credits == parse_amount(load("sweep_mod.json")["expected"]["net_credits"])


def test_cc_od_account_uses_sanctioned_limit_and_never_bounces_on_dr_balance():
    fx = load("cc_od.json")
    result = d4.analyse_rows(
        fx["rows"], opening=fx["opening"], closing=fx["closing"], source="aa", badge="Sandbox",
        period_from=date.fromisoformat(fx["period_from"]), period_to=date.fromisoformat(fx["period_to"]),
        sanctioned_limit=parse_amount(fx["sanctioned_limit"]), drawing_power=parse_amount(fx["drawing_power"]),
    )
    assert expected("CC/OD account") <= result.outcomes
    assert result.assessment.level == "L1"
    assert result.findings == []


def test_passbook_is_l4_draft_only_with_aa_offer():
    fx = load("passbook.json")
    result = d4.analyse_passbook(fx["pages"], window_from=date.fromisoformat(fx["window_from"]),
                                 window_to=date.fromisoformat(fx["window_to"]))
    assert expected("Passbook cover") <= result.outcomes
    assert result.passbook.message == "passbook_analysis_only_aa_offer"
    assert not result.assessment.handoff_allowed


@pytest.mark.parametrize("prior_failures", [0, 1])
def test_tampered_pdf_fails_neutrally_without_wait_or_handoff(prior_failures):
    pages, pdf = sweep_pdf()
    edited = [line.replace("18,000.00 40,000.00", "48,000.00 40,000.00") for line in pages[0]]
    result = d4.analyse_pdf(edit_page(pdf, 0, edited), prior_failures=prior_failures)
    assert expected("Bank PDF running balance fails") <= result.outcomes
    assert result.assessment.message == "pdf_tamper_neutral_fail"
    assert result.assessment.level is None
    assert result.assessment.manual_review is bool(prior_failures)


def test_reprint_is_l3_draft_only():
    fx = load("sweep_mod.json")
    pages = statement_pages(fx["rows"], opening=fx["opening"], closing=fx["closing"], per_page=4)
    result = d4.analyse_pdf(make_pdf(pages, producer="Microsoft: Print To PDF"))
    assert {"L3", "draft_only", "no_handoff"} <= result.outcomes
    assert ("INFORM", "W_PDF_UNVERIFIED_REPRINT", "unverified_reprint") in result.findings
