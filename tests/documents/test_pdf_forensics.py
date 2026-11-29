from decimal import Decimal

from app.documents import d4, pdf_forensics

from .helpers import load
from .pdfmaker import edit_page, make_pdf, statement_pages


def sweep_statement(**kw):
    fx = load("sweep_mod.json")
    summary = {"credits": "1,82,812.00", "debits": "70,000.00"}
    pages = statement_pages(fx["rows"], opening=fx["opening"], closing=fx["closing"], per_page=4, summary=summary)
    return pages, make_pdf(pages, **kw)


def test_clean_bank_original_is_l2_and_handoff_ready():
    _, pdf = sweep_statement()
    result = d4.analyse_pdf(pdf)
    assert result.forensics.clean_original, result.forensics
    assert result.chain.ok and len(result.chain.rows) == 10
    assert result.assessment.level == "L2" and result.assessment.verification_status == "verified"
    assert result.assessment.handoff_allowed
    assert result.netting.net_credits == Decimal("37500.00")


def test_print_to_pdf_that_reconciles_is_l3_with_inform():
    _, pdf = sweep_statement(producer="Microsoft: Print To PDF")
    result = d4.analyse_pdf(pdf)
    assert result.assessment.level == "L3"
    assert not result.assessment.handoff_allowed
    assert ("INFORM", "W_PDF_UNVERIFIED_REPRINT", "unverified_reprint") in result.findings
    assert {"L3", "draft_only", "no_handoff"} <= result.outcomes
    assert result.netting is not None  # draft analysis still runs


def test_edited_amount_breaks_the_chain_and_fails_neutrally():
    pages, pdf = sweep_statement()
    edited = [line.replace("18,000.00 40,000.00", "48,000.00 40,000.00") for line in pages[0]]
    assert edited != pages[0]
    tampered = edit_page(pdf, 0, edited)
    result = d4.analyse_pdf(tampered)
    a = result.assessment
    assert a.verification_status == "tamper_fail" and a.level is None
    assert a.message == "pdf_tamper_neutral_fail"
    assert "balance_chain" in a.internal_reasons and "font_added_by_edit" in a.internal_reasons
    assert result.netting is None and result.cc_od_status is None  # figures excluded
    assert not a.wait_allowed and not a.handoff_allowed
    assert not a.manual_review
    assert d4.analyse_pdf(tampered, prior_failures=1).assessment.manual_review


def test_hidden_white_text_is_a_hard_fail_even_when_math_reconciles():
    _, pdf = sweep_statement(hidden_text={1: "NEFT SALARY 9,99,999.00"})
    report = pdf_forensics.inspect(pdf)
    assert "hidden_text" in report.hard_failures
    assert d4.analyse_pdf(pdf).assessment.verification_status == "tamper_fail"


def test_white_rectangle_over_text_is_covered_text():
    _, pdf = sweep_statement(cover_rect={0: (30, 700, 400, 20)})
    assert "covered_text" in pdf_forensics.inspect(pdf).hard_failures


def test_missing_page_breaks_page_x_of_y():
    pages, _ = sweep_statement()
    pdf = make_pdf([pages[0], pages[2]])
    result = d4.analyse_pdf(pdf)
    assert "page_numbering" in result.forensics.hard_failures
    assert result.assessment.verification_status == "tamper_fail"


def test_text_layer_must_agree_with_ocr_when_ocr_runs():
    pages, pdf = sweep_statement()
    agree = d4.analyse_pdf(pdf, ocr=lambda i: "\n".join(pages[i]))
    assert agree.forensics.ocr_checked and agree.assessment.level == "L2"
    differ = d4.analyse_pdf(pdf, ocr=lambda i: "\n".join(pages[i]).replace("12,000.00", "2,000.00"))
    assert "text_ocr_disagree" in differ.assessment.internal_reasons


def test_summary_block_mismatch_fails():
    fx = load("sweep_mod.json")
    pages = statement_pages(fx["rows"], opening=fx["opening"], closing=fx["closing"], per_page=5,
                            summary={"credits": "1,92,812.00", "debits": "70,000.00"})
    result = d4.analyse_pdf(make_pdf(pages))
    assert "summary_block_mismatch" in result.assessment.internal_reasons


def test_cc_od_statement_with_limit_in_header():
    fx = load("cc_od.json")
    pages = statement_pages(fx["rows"], opening=fx["opening"], closing=fx["closing"], per_page=12)
    pages[0].insert(4, f"Sanctioned Limit: {fx['sanctioned_limit']}")
    pages[0].insert(5, f"Drawing Power: {fx['drawing_power']}")
    result = d4.analyse_pdf(make_pdf(pages))
    assert result.assessment.level == "L2"
    assert result.cc_od_detection.is_cc_od and result.cc_od_status.stage == "regular"
    assert result.running_debt == Decimal("200000.00")
    assert {"use_sanctioned_limit", "no_bounce_from_negative_balance"} <= result.outcomes


def test_signed_bank_pdf_stays_l2_and_names_the_signer():
    from .signing import SIGNER_NAME, sign

    _, pdf = sweep_statement()
    signed = sign(pdf)
    report = pdf_forensics.inspect(signed)
    assert report.revisions == 2  # the original plus the signature's own revision
    assert report.signals == [] and report.hard_failures == []
    result = d4.analyse_pdf(signed)
    a = result.assessment
    assert a.level == "L2" and a.handoff_allowed
    assert a.lender_note == f"Signed by {SIGNER_NAME}"
    assert a.evidence["signature_chain_validated"] is False
    assert a.evidence["producer"].startswith("SIMULATED Bank Statement Engine")


def test_change_after_signing_is_a_hard_fail():
    from .signing import sign

    pages, pdf = sweep_statement()
    signed = sign(pdf)
    edited = edit_page(signed, 0, pages[0], font="F1")  # same text, new revision after signing
    result = d4.analyse_pdf(edited)
    assert "changed_after_signing" in result.assessment.internal_reasons
    assert result.assessment.verification_status == "tamper_fail"


def test_bytes_changed_inside_the_signed_range_break_the_signature():
    from .signing import sign

    _, pdf = sweep_statement()
    signed = sign(pdf)
    assert b"RAMESH" in signed
    broken = signed.replace(b"RAMESH", b"RAMESX", 1)  # same length; the balance chain still holds
    result = d4.analyse_pdf(broken)
    assert result.chain.ok
    assert "signature_broken" in result.assessment.internal_reasons
    assert result.assessment.verification_status == "tamper_fail"


def test_unsigned_extra_revision_still_drops_out_of_l2():
    pages, pdf = sweep_statement()
    resaved = edit_page(pdf, 0, pages[0], font="F1", producer="SIMULATED Bank Statement Engine")
    result = d4.analyse_pdf(resaved)
    assert result.assessment.level == "L3"
    assert "incremental_update" in result.forensics.signals


def test_scanned_pdf_without_text_layer_needs_a_reader_not_a_tamper_fail():
    pdf = make_pdf([[], []], producer="SIMULATED Scanner")
    result = d4.analyse_pdf(pdf)
    assert result.needs_reader
    assert result.assessment.verification_status == "unverified" and result.assessment.message is None
    assert "neutral_error" not in result.outcomes
