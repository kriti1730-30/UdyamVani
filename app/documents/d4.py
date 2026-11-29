"""D4 bank statement analysis: one entry point per source (PDF, AA data, passbook photos).

Order: privacy controls and unlocking happen before this module sees the file. Then
forensics (PDF only) -> text reading -> balance chain -> provenance. Figures flow on to netting
and CC/OD checks only when the provenance allows them; a hard failure stops there.

The `outcomes` set uses the tokens in fixtures/personas.json verification_cases, so persona
tests compare against the fixture directly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Mapping, Sequence

from app.documents import cc_od, netting, passbook, pdf_forensics, provenance, statement_text
from app.documents.amounts import AmountError, parse_amount
from app.documents.balance_chain import ChainResult, rows_from_dicts, run_chain


@dataclass
class D4Analysis:
    assessment: provenance.Assessment
    chain: ChainResult | None = None
    netting: netting.NettingResult | None = None
    cc_od_detection: cc_od.CcOdDetection | None = None
    cc_od_status: cc_od.CcOdStatus | None = None
    forensics: pdf_forensics.ForensicReport | None = None
    passbook: passbook.PassbookResult | None = None
    header: dict[str, Any] = field(default_factory=dict)
    needs_reader: bool = False  # no text layer: the page images need a photo reader

    @property
    def findings(self) -> list[tuple[str, str, str]]:
        out = list(self.assessment.findings)
        if self.cc_od_status:
            out.extend(self.cc_od_status.findings)
        return out

    @property
    def running_debt(self) -> Decimal | None:
        """For Q4 / D12: the sanctioned limit of a CC/OD account, never its balance."""
        return self.cc_od_status.running_debt if self.cc_od_status else None

    @property
    def outcomes(self) -> set[str]:
        out: set[str] = set()
        a = self.assessment
        if a.level:
            out.add(a.level)
        if a.verification_status == "tamper_fail":
            out |= {"neutral_error", "exclude_figures"}
        if not a.wait_allowed:
            out.add("no_wait")
        if not a.handoff_allowed:
            out.add("no_handoff")
        if a.level == "L3":
            out.add("draft_only")
        if self.passbook is not None:
            out |= self.passbook.outcomes
        if self.netting is not None and any(
            t["status"] == netting.EXCLUDED for r in self.netting.rows for t in r.tags
        ):
            out.add("exclude_from_sales")
        if self.cc_od_detection and self.cc_od_detection.is_cc_od:
            if self.running_debt is not None:
                out.add("use_sanctioned_limit")
            # A Dr balance is how a CC/OD account works: no finding is ever raised for it.
            # Only the RBI out-of-order criteria in cc_od.evaluate can flag the account.
            if self.cc_od_detection.negative_balance_days:
                out.add("no_bounce_from_negative_balance")
        return out


def _amount(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        return abs(parse_amount(value))
    except AmountError:
        return None


def _figures(analysis: D4Analysis, *, period_from: date | None, period_to: date | None,
             sanctioned_limit: Decimal | None, drawing_power: Decimal | None,
             declared: Mapping[int, str] | None) -> D4Analysis:
    chain = analysis.chain
    if chain is None or not analysis.assessment.figures_usable or not chain.ok:
        return analysis
    analysis.netting = netting.net_account(chain.rows, declared=declared)
    det = cc_od.detect(chain.rows, sanctioned_limit=sanctioned_limit, drawing_power=drawing_power)
    analysis.cc_od_detection = det
    if det.is_cc_od and sanctioned_limit is not None and period_from and period_to:
        analysis.cc_od_status = cc_od.evaluate(
            chain.rows, chain.opening, period_from=period_from, period_to=period_to,
            sanctioned_limit=sanctioned_limit, drawing_power=drawing_power,
        )
    return analysis


def analyse_pdf(
    data: bytes,
    *,
    ocr: pdf_forensics.OcrFn | None = None,
    prior_failures: int = 0,
    sanctioned_limit: Decimal | None = None,
    declared: Mapping[int, str] | None = None,
) -> D4Analysis:
    """An opened bank PDF. `sanctioned_limit` is the borrower's spoken answer when the header lacks it."""
    report = pdf_forensics.inspect(data, ocr=ocr)
    if not any(t.strip() for t in report.page_texts) and not report.hard_failures:
        # A scanned PDF has no text layer. That is not tampering: it needs a photo reader.
        unread = provenance.Assessment(None, "unverified", False, internal_reasons=["no_text_layer"],
                                       evidence=provenance.pdf_evidence(report))
        return D4Analysis(unread, forensics=report, needs_reader=True)
    text = statement_text.read(report.page_texts)
    items = text.rows
    rows, pre = rows_from_dicts(items)
    opening = text.header.get("opening")
    if opening is None:
        chain = ChainResult(rows, Decimal(0), None, Decimal(0), Decimal(0), [])
        assessment = provenance.hard_fail(["opening_balance_missing"], prior_failures=prior_failures)
    else:
        chain = run_chain(rows, opening, closing=text.header.get("closing"),
                          summary=text.summary, pre_failures=pre)
        assessment = provenance.assess_pdf(report, chain, prior_failures=prior_failures)
    analysis = D4Analysis(assessment, chain=chain, forensics=report, header=dict(text.header))
    limit = _amount(text.header.get("sanctioned_limit")) or sanctioned_limit
    return _figures(analysis, period_from=text.period_from, period_to=text.period_to,
                    sanctioned_limit=limit, drawing_power=_amount(text.header.get("drawing_power")),
                    declared=declared)


def analyse_rows(
    items: Sequence[Mapping[str, Any]],
    *,
    opening: Any,
    source: str,
    badge: str = "Spec-mock",
    closing: Any = None,
    period_from: date | None = None,
    period_to: date | None = None,
    sanctioned_limit: Decimal | None = None,
    drawing_power: Decimal | None = None,
    declared: Mapping[int, str] | None = None,
) -> D4Analysis:
    """Structured rows: source "aa" (L1, bank-signed) or "photo" (L4)."""
    rows, pre = rows_from_dicts(items)
    chain = run_chain(rows, opening, closing=closing, pre_failures=pre)
    if source == "aa":
        assessment = provenance.assess_aa(chain, badge=badge)
    elif source == "photo":
        assessment = provenance.assess_photo(chain)
    else:
        raise ValueError(f"unknown row source {source!r}")
    analysis = D4Analysis(assessment, chain=chain)
    return _figures(analysis, period_from=period_from, period_to=period_to,
                    sanctioned_limit=sanctioned_limit, drawing_power=drawing_power, declared=declared)


def analyse_passbook(pages: Sequence[Mapping[str, Any]], *, window_from: date, window_to: date,
                     declared: Mapping[int, str] | None = None) -> D4Analysis:
    result = passbook.check(pages, window_from=window_from, window_to=window_to)
    usable = result.status == "ok"
    analysis = D4Analysis(provenance.assess_photo(result.chain if usable else None),
                          chain=result.chain if usable else None, passbook=result)
    return _figures(analysis, period_from=window_from, period_to=window_to,
                    sanctioned_limit=None, drawing_power=None, declared=declared)
