"""Provenance level per D4 file, L1–L4 (canonical spec 8.2; rules.checks.d4_provenance).

    L1  AA-fetched, bank-signed data            fully trusted
    L2  untouched original bank PDF              trusted
    L3  reprint passing every check              draft analysis only + W_PDF_UNVERIFIED_REPRINT
    L4  photo or passbook                        analysis only
Lender handoff needs a level in rules.checks.d4_handoff_levels.

A hard failure gives no level: verification_status "tamper_fail", the neutral message
messages.pdf_tamper_neutral_fail, and every action in rules.checks.d4_hard_fail_actions. The
reason codes stay internal and are never shown to the borrower.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.content import get_content
from app.documents.balance_chain import ChainResult
from app.documents.pdf_forensics import ForensicReport

NEUTRAL_FAIL_MESSAGE = "pdf_tamper_neutral_fail"
REPRINT_WARNING = "W_PDF_UNVERIFIED_REPRINT"


@dataclass
class Assessment:
    level: str | None
    verification_status: str  # verified | unverified | tamper_fail (documents table)
    handoff_allowed: bool
    findings: list[tuple[str, str, str]] = field(default_factory=list)  # (severity, warning, reason)
    message: str | None = None
    actions: list[str] = field(default_factory=list)
    internal_reasons: list[str] = field(default_factory=list)  # for the admin log only
    manual_review: bool = False
    simulated: bool = False

    @property
    def figures_usable(self) -> bool:
        return self.verification_status != "tamper_fail"

    @property
    def wait_allowed(self) -> bool:
        """Suspect figures never trigger WAIT."""
        return self.figures_usable

    @property
    def label(self) -> str | None:
        return get_content().rules["checks"]["d4_provenance"].get(self.level) if self.level else None


def _checks() -> dict:
    return get_content().rules["checks"]


def _handoff(level: str | None) -> bool:
    return level in _checks()["d4_handoff_levels"]


def hard_fail(reasons: list[str], *, prior_failures: int = 0) -> Assessment:
    return Assessment(
        level=None,
        verification_status="tamper_fail",
        handoff_allowed=False,
        message=NEUTRAL_FAIL_MESSAGE,
        actions=list(_checks()["d4_hard_fail_actions"]),
        internal_reasons=reasons,
        manual_review=prior_failures >= 1,
    )


def assess_pdf(report: ForensicReport, chain: ChainResult, *, prior_failures: int = 0) -> Assessment:
    reasons = list(report.hard_failures) + sorted({f.check for f in chain.failures})
    if not chain.rows:
        reasons.append("no_rows_read")
    if reasons:
        return hard_fail(reasons, prior_failures=prior_failures)
    if report.clean_original:
        return Assessment("L2", "verified", _handoff("L2"), internal_reasons=list(report.notes))
    return Assessment(
        "L3", "verified", _handoff("L3"),
        findings=[("INFORM", REPRINT_WARNING, "unverified_reprint")],
        internal_reasons=list(report.signals) + list(report.notes),
    )


def assess_aa(chain: ChainResult, *, badge: str) -> Assessment:
    """AA data is bank-signed. A fixture (Spec-mock) never authorises a real lender handoff."""
    if not chain.ok:
        return hard_fail(sorted({f.check for f in chain.failures}))
    simulated = badge == "Spec-mock"
    return Assessment("L1", "verified", _handoff("L1") and not simulated, simulated=simulated)


def assess_photo(chain: ChainResult | None) -> Assessment:
    """Photos and passbooks: analysis only."""
    status = "verified" if chain is not None and chain.ok else "unverified"
    return Assessment("L4", status, _handoff("L4"))
