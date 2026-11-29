import io
import logging
from datetime import date

import pytest
from pypdf import PdfReader, PdfWriter

from app.content import get_content
from app.documents import d4, pdf_unlock
from app.documents.pdf_unlock import Held

from .helpers import load
from .pdfmaker import make_pdf, statement_pages

# SIMULATED borrower data, not a real person.
HELD = Held(mobile="+91 90000 12345", dob=date(1961, 3, 7), name="Sim Lal", pan="ABCPS1234Z")
SBI_EMAILED = "12345" + "070361"
SBI_YONO = "0703" + "@" + "2345"


def encrypted_statement(password):
    fx = load("sweep_mod.json")
    pdf = make_pdf(statement_pages(fx["rows"], opening=fx["opening"], closing=fx["closing"]))
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf)))
    writer.encrypt(user_password=password, algorithm="AES-256")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_every_bank_format_has_a_deriver_a_bank_and_a_source():
    formats = get_content().rules["pdf_passwords"]["bank_formats"]
    assert set(formats) == {"sbi_emailed_statement", "sbi_yono_statement"}
    for key, entry in formats.items():
        assert key in pdf_unlock.DERIVERS and entry["bank"] and entry["source"] and entry["format"]


def test_asks_consent_first_with_the_bank_name():
    data = encrypted_statement(SBI_EMAILED)
    asked = pdf_unlock.unlock_bank_statement(data, bank="SBI", held=HELD, consent=None)
    assert asked.status == "consent_required" and asked.data is None
    assert asked.message == "doc_password_bank_format_consent" and asked.values == {"bank": "SBI"}
    declined = pdf_unlock.unlock_bank_statement(data, bank="SBI", held=HELD, consent=False)
    assert declined.status == "needs_password" and declined.message == "doc_password_ask"


@pytest.mark.parametrize("password, key", [(SBI_EMAILED, "sbi_emailed_statement"), (SBI_YONO, "sbi_yono_statement")])
def test_sbi_formats_open_after_consent_and_consent_is_audited(password, key, caplog):
    data = encrypted_statement(password)
    with caplog.at_level(logging.INFO, logger="app.audit"):
        opened = pdf_unlock.unlock_bank_statement(data, bank="sbi", held=HELD, consent=True, case_id=42)
    assert opened.status == "opened" and opened.format_key == key
    assert not PdfReader(io.BytesIO(opened.data)).is_encrypted
    assert d4.analyse_pdf(opened.data).chain.ok
    audit = [r.getMessage() for r in caplog.records if r.name == "app.audit"]
    assert len(audit) == 1 and "bank_format_password_consent" in audit[0] and "42" in audit[0]
    assert password not in caplog.text and "12345" not in caplog.text


def test_other_banks_go_straight_to_the_secure_form():
    data = encrypted_statement("whatever")
    for bank in ("HDFC", None):
        result = pdf_unlock.unlock_bank_statement(data, bank=bank, held=HELD, consent=None)
        assert result.status == "needs_password" and result.message == "doc_password_ask"


def test_wrong_format_falls_back_to_the_secure_form():
    data = encrypted_statement("something-else")
    result = pdf_unlock.unlock_bank_statement(data, bank="SBI", held=HELD, consent=True)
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
    assert pdf_unlock.unlock_bank_statement(pdf, bank="SBI", held=HELD, consent=None).status == "not_encrypted"


def test_tax_document_formats():
    assert pdf_unlock.DERIVERS["e_aadhaar"](HELD) == "SIML1961"
    assert pdf_unlock.DERIVERS["e_pan"](HELD) == "abcps1234z07031961"
    assert pdf_unlock.DERIVERS["form_26as"](HELD) == "07031961"
