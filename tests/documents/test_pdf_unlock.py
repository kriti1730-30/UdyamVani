import io
import logging
from datetime import date

from pypdf import PdfReader, PdfWriter

from app.content import get_content
from app.documents import d4, pdf_unlock
from app.documents.pdf_unlock import Held

from .helpers import load
from .pdfmaker import make_pdf, statement_pages

# SIMULATED borrower data, not a real person.
HELD = Held(mobile="+91 90000 12345", dob=date(1961, 3, 7), name="Sim Lal", pan="ABCPS1234Z")
SBI_PASSWORD = "12345" + "070361"


def encrypted_statement(password):
    fx = load("sweep_mod.json")
    pdf = make_pdf(statement_pages(fx["rows"], opening=fx["opening"], closing=fx["closing"]))
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf)))
    writer.encrypt(user_password=password, algorithm="AES-256")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_every_bank_format_in_rules_has_a_deriver():
    for key in get_content().rules["pdf_passwords"]["bank_formats"]:
        assert key in pdf_unlock.DERIVERS


def test_sbi_format_opens_only_with_consent():
    data = encrypted_statement(SBI_PASSWORD)
    refused = pdf_unlock.try_known_format(data, format_key="sbi_emailed_statement", held=HELD, consent=False)
    assert refused.status == "consent_required" and refused.data is None
    opened = pdf_unlock.try_known_format(data, format_key="sbi_emailed_statement", held=HELD, consent=True)
    assert opened.status == "opened"
    assert not PdfReader(io.BytesIO(opened.data)).is_encrypted
    assert d4.analyse_pdf(opened.data).chain.ok


def test_wrong_format_falls_back_to_the_secure_form():
    data = encrypted_statement("something-else")
    result = pdf_unlock.unlock(data, format_keys=["sbi_emailed_statement"], held=HELD, consent=True)
    assert result.status == "needs_password" and result.message == "doc_password_ask"


def test_flow_password_used_once_and_never_exposed(caplog):
    data = encrypted_statement("flow-secret-77")
    with caplog.at_level(logging.DEBUG):
        bad = pdf_unlock.open_with_password(data, "nope")
        good = pdf_unlock.open_with_password(data, "flow-secret-77")
    assert bad.status == "failed" and bad.message == "doc_password_failed"
    assert good.status == "opened"
    assert "flow-secret-77" not in repr(good) and "flow-secret-77" not in caplog.text
    assert "12345" not in repr(HELD)


def test_unencrypted_pdf_passes_through():
    fx = load("sweep_mod.json")
    pdf = make_pdf(statement_pages(fx["rows"], opening=fx["opening"], closing=fx["closing"]))
    assert pdf_unlock.unlock(pdf, format_keys=["sbi_emailed_statement"], held=HELD, consent=False).status == "not_encrypted"


def test_tax_document_formats():
    assert pdf_unlock.DERIVERS["e_aadhaar"](HELD) == "SIML1961"
    assert pdf_unlock.DERIVERS["e_pan"](HELD) == "abcps1234z07031961"
    assert pdf_unlock.DERIVERS["form_26as"](HELD) == "07031961"
