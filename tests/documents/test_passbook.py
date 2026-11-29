import copy
from datetime import date

from app.documents import passbook

from .helpers import load


def run(pages=None):
    fx = load("passbook.json")
    return passbook.check(pages if pages is not None else fx["pages"],
                          window_from=date.fromisoformat(fx["window_from"]),
                          window_to=date.fromisoformat(fx["window_to"]))


def pages():
    return copy.deepcopy(load("passbook.json")["pages"])


def test_cover_and_out_of_order_pages_with_continuous_balance_pass():
    result = run()
    assert result.status == "ok", result.reasons
    assert result.chain.ok
    assert result.provenance == "L4" and result.usage == "analysis_only" and result.offer == "aa"
    assert result.message == "passbook_analysis_only_aa_offer"
    assert result.outcomes >= {"L4", "draft_only", "offer_aa"}


def test_missing_middle_page_is_a_gap_and_names_the_photo_after_it():
    p = [x for x in pages() if x["photo"] != "photo_3"]
    result = run(p)
    assert result.status == "incomplete"
    assert "page_gap" in result.reasons and result.photos_to_resend == ["photo_4"]
    assert "draft_only" not in result.outcomes


def test_compressed_entry_inside_window_cannot_be_analysed():
    p = pages()
    page = next(x for x in p if x["photo"] == "photo_3")
    page["rows"][2]["narration"] = "COMPRESSED ENTRIES"
    result = run(p)
    assert result.status == "cannot_analyse"
    assert result.action == "request_branch_issued_statement"


def test_cover_needs_name_account_and_branch():
    p = pages()
    next(x for x in p if x.get("cover"))["cover"]["branch"] = ""
    result = run(p)
    assert result.status == "incomplete" and "cover_fields_missing:branch" in result.reasons
    assert run([x for x in pages() if not x.get("cover")]).reasons == ["cover_missing"]


def test_altered_balance_on_one_page_fails_the_chain():
    p = pages()
    page = next(x for x in p if x["photo"] == "photo_2")
    page["rows"][3]["amount"] = "2,800.00"  # was 1,800.00
    result = run(p)
    assert result.status == "incomplete" and "balance_chain" in result.reasons
    assert result.photos_to_resend == ["photo_2"]


def test_window_must_be_covered():
    p = [x for x in pages() if x["photo"] in ("photo_1", "photo_2", "photo_3")]
    assert "window_not_covered" in run(p).reasons
