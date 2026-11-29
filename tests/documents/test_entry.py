import copy
import io
import json
from datetime import date
from decimal import Decimal

from pypdf import PdfReader, PdfWriter

from app import config
from app.documents import entry
from app.documents.entry import Held

from .helpers import load
from .pdfmaker import edit_page, make_pdf, statement_pages

HELD = Held(mobile="+91 90000 12345", dob=date(1961, 3, 7))  # SIMULATED
WINDOW = dict(window_from=date(2026, 5, 1), window_to=date(2026, 10, 31))


def sweep_pdf():
    fx = load("sweep_mod.json")
    pages = statement_pages(fx["rows"], opening=fx["opening"], closing=fx["closing"], per_page=4)
    return pages, make_pdf(pages)


def lock(pdf, password):
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf)))
    writer.encrypt(user_password=password, algorithm="AES-256")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def ids(result):
    return [m.id for m in result.messages]


def test_flag_follows_enable_lane_b(monkeypatch):
    assert not entry.enabled()
    monkeypatch.setenv("ENABLE_LANE_B", "true")
    config.get_settings.cache_clear()
    assert entry.enabled()


def test_clean_pdf_gives_l2_figures_and_a_storable_record():
    _, pdf = sweep_pdf()
    result = entry.ingest_bank_pdf(pdf, bank="SBI", held=HELD)
    assert result.status == "analysed" and result.provenance_level == "L2" and result.handoff_allowed
    assert result.figures["net_credits"] == "37500.00" and result.messages == []
    assert result.opened_pdf is None  # it was never locked
    record = result.record()
    assert record["provenance_level"] == "L2" and record["verification_status"] == "verified"
    json.dumps(record)  # checks_json is plain JSON


def test_locked_sbi_pdf_consent_flow():
    _, pdf = sweep_pdf()
    locked = lock(pdf, "12345070361")
    asked = entry.ingest_bank_pdf(locked, bank="SBI", held=HELD)
    assert asked.status == "consent_required"
    assert [m.to_dict() for m in asked.messages] == [{"id": "doc_password_bank_format_consent", "values": {"bank": "SBI"}}]
    declined = entry.ingest_bank_pdf(locked, bank="SBI", held=HELD, password_consent=False)
    assert declined.status == "needs_password" and ids(declined) == ["doc_password_ask"]
    opened = entry.ingest_bank_pdf(locked, bank="SBI", held=HELD, password_consent=True, case_id=7)
    assert opened.status == "analysed" and opened.provenance_level is not None
    assert opened.opened_pdf and not PdfReader(io.BytesIO(opened.opened_pdf)).is_encrypted


def test_flow_password_path():
    _, pdf = sweep_pdf()
    locked = lock(pdf, "flow-pass-1")
    assert ids(entry.ingest_bank_pdf(locked, bank="HDFC", held=HELD)) == ["doc_password_ask"]
    assert ids(entry.ingest_bank_pdf_with_password(locked, "wrong")) == ["doc_password_failed"]
    assert entry.ingest_bank_pdf_with_password(locked, "flow-pass-1").status == "analysed"


def test_tampered_pdf_says_only_the_neutral_message_and_hides_figures():
    pages, pdf = sweep_pdf()
    edited = [line.replace("18,000.00 40,000.00", "48,000.00 40,000.00") for line in pages[0]]
    result = entry.ingest_bank_pdf(edit_page(pdf, 0, edited), bank=None, held=HELD)
    assert result.verification_status == "tamper_fail" and result.provenance_level is None
    assert ids(result) == ["pdf_tamper_neutral_fail"]
    assert result.figures is None and not result.wait_allowed and not result.handoff_allowed
    assert "balance_chain" in result.record()["checks_json"]["internal_reasons"]


def test_cc_od_without_limit_asks_for_it_and_with_limit_counts_it():
    fx = load("cc_od.json")
    pages = statement_pages(fx["rows"], opening=fx["opening"], closing=fx["closing"])
    pdf = make_pdf(pages)
    first = entry.ingest_bank_pdf(pdf, bank=None, held=HELD)
    assert first.needs_sanctioned_limit and first.figures["cc_od"]
    second = entry.ingest_bank_pdf(pdf, bank=None, held=HELD, sanctioned_limit=Decimal("200000"))
    assert not second.needs_sanctioned_limit
    assert second.figures["running_debt"] == "200000" and second.figures["cc_od_stage"] == "regular"


def test_passbook_messages():
    fx = load("passbook.json")
    ok = entry.ingest_passbook(fx["pages"], **WINDOW)
    assert ok.status == "analysed" and ok.provenance_level == "L4" and ids(ok) == ["passbook_analysis_only_aa_offer"]

    missing = [p for p in copy.deepcopy(fx["pages"]) if p["photo"] != "photo_3"]
    gap = entry.ingest_passbook(missing, **WINDOW)
    assert gap.status == "incomplete"
    assert [m.to_dict() for m in gap.messages][0] == {"id": "passbook_resend_photo", "values": {"photo_number": "4"}}

    compressed = copy.deepcopy(fx["pages"])
    next(p for p in compressed if p["photo"] == "photo_3")["rows"][1]["narration"] = "COMPRESSED ENTRIES"
    stop = entry.ingest_passbook(compressed, **WINDOW)
    assert stop.status == "cannot_analyse"
    assert stop.messages[0].to_dict() == {"id": "passbook_branch_statement_ask",
                                          "values": {"from_month": "2026-05", "to_month": "2026-10"}}


def test_scanned_pdf_needs_reader():
    result = entry.ingest_bank_pdf(make_pdf([[]]), bank=None, held=HELD)
    assert result.status == "needs_reader" and result.messages == [] and not result.wait_allowed


def test_message_keys_exist_or_are_pending_lane_l():
    """Every key entry.py can return is in messages.json, or is one of the four Lane L is writing."""
    from app.content import get_content

    pending = {"doc_password_bank_format_consent", "passbook_branch_statement_ask",
               "passbook_resend_photo", "aadhaar_masked_copy_ask"}
    used = {"doc_password_ask", "doc_password_failed", "pdf_tamper_neutral_fail",
            "passbook_analysis_only_aa_offer"} | pending
    content = get_content()
    missing = {k for k in used if not content.has_message(k)}
    assert missing <= pending
