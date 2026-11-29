"""Multi-photo passbooks for D4 (canonical spec 7.3; R2 Q2; documents.json D4.passbook).

A passbook is accepted for UdyamVani's own analysis only (provenance L4):
- a cover page with name, account number and branch;
- pages covering the D4 window, in any photo order;
- a running balance continuous across pages (each page's brought-forward balance equals the
  previous page's last balance, and every row chains).
A compressed or summary entry inside the window means the entries cannot be analysed, so we
ask for a branch-issued statement. The lender needs a bank-issued statement, so we always offer
an Account Aggregator fetch with consent (messages.passbook_analysis_only_aa_offer).

Each page arrives as extracted fields from the photo reader:
    {"photo": "p3", "cover": {"name", "account_no", "branch"}}          # the cover
    {"photo": "p4", "brought_forward": {"date", "balance"}, "rows": [...], "printed_on": "..."}
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Mapping, Sequence

from app.content import get_content
from app.documents.amounts import AmountError, parse_amount
from app.documents.balance_chain import ChainResult, rows_from_dicts, run_chain

COVER_FIELDS = ("name", "account_no", "branch")
PROVENANCE = "L4"
_COMPRESSED = re.compile(r"\b(COMPRESS\w*|CONSOLIDATED|SUMMAR\w*)\b", re.IGNORECASE)


@dataclass
class PassbookResult:
    status: str  # "ok" | "incomplete" | "cannot_analyse"
    reasons: list[str] = field(default_factory=list)
    photos_to_resend: list[str] = field(default_factory=list)
    chain: ChainResult | None = None
    action: str | None = None  # documents.json D4.passbook.compressed_entries, when needed
    provenance: str = PROVENANCE
    usage: str = "analysis_only"
    offer: str = "aa"
    message: str = "passbook_analysis_only_aa_offer"

    @property
    def outcomes(self) -> set[str]:
        """Tokens matching fixtures/personas.json verification_cases."""
        out = {self.provenance, "offer_aa"}
        if self.status == "ok":
            out.add("draft_only")
        return out


def _first_date(page: Mapping[str, Any]) -> date:
    if page.get("brought_forward", {}).get("date"):
        return date.fromisoformat(page["brought_forward"]["date"])
    return date.fromisoformat(page["rows"][0]["date"])


def check(pages: Sequence[Mapping[str, Any]], *, window_from: date, window_to: date) -> PassbookResult:
    rule = get_content().documents
    passbook_rule = next(d for d in rule["documents"] if d["code"] == "D4")["passbook"]
    result = PassbookResult(status="ok", offer=passbook_rule["consented_alternative"],
                            usage=passbook_rule["usage"])

    covers = [p for p in pages if p.get("cover")]
    if not covers:
        result.reasons.append("cover_missing")
    else:
        missing = [f for f in COVER_FIELDS if not str(covers[0]["cover"].get(f) or "").strip()]
        if missing:
            result.reasons.append("cover_fields_missing:" + ",".join(missing))
            result.photos_to_resend.append(covers[0].get("photo", "cover"))

    entry_pages = sorted((p for p in pages if p.get("rows")), key=_first_date)
    if not entry_pages:
        result.reasons.append("no_entry_pages")
        result.status = "incomplete"
        return result

    # Compressed / summary entries inside the window -> cannot analyse.
    for page in entry_pages:
        for row in page["rows"]:
            in_window = window_from <= date.fromisoformat(row["date"]) <= window_to
            if in_window and (row.get("compressed") or _COMPRESSED.search(str(row.get("narration", "")))):
                result.status = "cannot_analyse"
                result.action = passbook_rule["compressed_entries"]
                result.reasons.append("compressed_entries_in_window")
                return result

    # Page-to-page continuity of the running balance.
    for before, after in zip(entry_pages, entry_pages[1:]):
        bf = after.get("brought_forward")
        try:
            last = parse_amount(before["rows"][-1]["balance"])
            if bf is None or parse_amount(bf["balance"]) != last:
                result.reasons.append("page_gap")
                result.photos_to_resend.append(after.get("photo", "?"))
        except AmountError:
            result.reasons.append("page_gap")
            result.photos_to_resend.append(after.get("photo", "?"))

    first = entry_pages[0]
    if not first.get("brought_forward"):
        result.reasons.append("opening_balance_missing")
        result.status = "incomplete"
        return result
    items = []
    for page in entry_pages:
        for row in page["rows"]:
            items.append({**row, "page": page.get("photo")})
    rows, pre = rows_from_dicts(items)
    result.chain = run_chain(rows, first["brought_forward"]["balance"], pre_failures=pre)
    # Page gaps already explain a break at a page boundary; any other break is a row failure.
    if not result.chain.ok and "page_gap" not in result.reasons:
        result.reasons.append("balance_chain")
        result.photos_to_resend.extend(sorted({str(rows[i].page) for i in result.chain.failed_rows}))

    covered_from = _first_date(first)
    printed = [date.fromisoformat(p["printed_on"]) for p in entry_pages if p.get("printed_on")]
    covered_to = max([rows[-1].date, *printed])
    if covered_from > window_from or covered_to < window_to:
        result.reasons.append("window_not_covered")

    if result.reasons:
        result.status = "incomplete"
    return result
