"""Entry points for the engine (Lane A, S3) to call Lane B. Nothing else is needed.

Gate every call on `enabled()` (ENABLE_LANE_B). Each function returns a `D4Result` (or
`AadhaarResult`) of plain data: what to store, what to say next, and what it means.

    ingest_bank_pdf(data, bank=..., held=..., password_consent=None, case_id=...)
        A D4 file that arrived as a PDF. Handles unlocking, forensics, chain, netting, CC/OD.
        Call again with password_consent=True/False after the consent question, or call
        ingest_bank_pdf_with_password(...) with the password from the secure Flow.
    ingest_aa_statement(rows, opening=..., badge=...)
        Bank data fetched through Account Aggregator (L1).
    ingest_passbook(pages, window_from=..., window_to=...)
        Passbook photo pages already read into fields (L4, analysis only).
    ingest_aadhaar_image(image)
        D1 photo: Secure QR verification + masking, in memory. Store only `masked_image`.

status values:
    "analysed"            figures and flags are ready (they may still be a hard fail)
    "consent_required"    send doc_password_bank_format_consent {bank}
    "needs_password"      send doc_password_ask (the secure Flow)
    "password_failed"     send doc_password_failed
    "needs_reader"        a photo or scanned PDF: no photo reader is configured yet
    "incomplete"          passbook pages missing or unreadable: send the listed messages
    "cannot_analyse"      passbook compressed entries: send passbook_branch_statement_ask
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Mapping, Sequence

from app.config import get_settings
from app.documents import aadhaar, d4, pdf_unlock
from app.documents.pdf_unlock import Held

__all__ = [
    "AadhaarResult", "D4Result", "Held", "Message", "enabled", "ingest_aa_statement",
    "ingest_aadhaar_image", "ingest_bank_pdf", "ingest_bank_pdf_with_password", "ingest_passbook",
]


def enabled() -> bool:
    """ENABLE_LANE_B: S3 uses these entry points only when it is on."""
    return get_settings().enable_lane_b


@dataclass(frozen=True)
class Message:
    id: str  # a key in data/messages.json
    values: Mapping[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "values": dict(self.values)}


@dataclass
class D4Result:
    status: str
    provenance_level: str | None = None  # L1..L4, or None (not assessed / hard fail)
    verification_status: str = "unverified"  # verified | unverified | tamper_fail
    handoff_allowed: bool = False  # only L1/L2 (rules.checks.d4_handoff_levels)
    wait_allowed: bool = False  # False for suspect figures: never enter WAIT from them
    findings: list[dict[str, str]] = field(default_factory=list)  # {severity, warning, reason}
    messages: list[Message] = field(default_factory=list)  # send in order
    figures: dict[str, Any] | None = None  # None when the figures must not be used
    needs_sanctioned_limit: bool = False  # CC/OD with no limit in the header: ask by voice
    manual_review: bool = False
    lender_note: str | None = None  # "Signed by <signer>"
    evidence: dict[str, Any] = field(default_factory=dict)  # producer, creator, signer: admin only
    internal_reasons: list[str] = field(default_factory=list)  # admin only, never to the borrower
    outcomes: set[str] = field(default_factory=set)
    opened_pdf: bytes | None = None  # the unlocked PDF; store this, never the password

    def record(self) -> dict[str, Any]:
        """Values for documents / document_files: provenance_level, verification_status, checks_json."""
        return {
            "provenance_level": self.provenance_level,
            "verification_status": self.verification_status,
            "checks_json": {
                "status": self.status,
                "findings": self.findings,
                "handoff_allowed": self.handoff_allowed,
                "wait_allowed": self.wait_allowed,
                "manual_review": self.manual_review,
                "lender_note": self.lender_note,
                "evidence": self.evidence,
                "internal_reasons": self.internal_reasons,
                "figures": self.figures,
            },
        }


def _money(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _from_analysis(analysis: d4.D4Analysis, *, opened_pdf: bytes | None = None) -> D4Result:
    a = analysis.assessment
    result = D4Result(
        status="needs_reader" if analysis.needs_reader else "analysed",
        provenance_level=a.level,
        verification_status=a.verification_status,
        handoff_allowed=a.handoff_allowed,
        wait_allowed=a.wait_allowed and not analysis.needs_reader,
        findings=[{"severity": s, "warning": w, "reason": r} for s, w, r in analysis.findings],
        manual_review=a.manual_review,
        lender_note=a.lender_note,
        evidence=dict(a.evidence),
        internal_reasons=list(a.internal_reasons),
        outcomes=analysis.outcomes,
        opened_pdf=opened_pdf,
    )
    if a.message:
        result.messages.append(Message(a.message))
    net = analysis.netting
    if net is not None:
        status = analysis.cc_od_status
        result.figures = {
            "gross_credits": _money(net.gross_credits),
            "excluded_credits": _money(net.excluded_credits),
            "unresolved_credits": _money(net.unresolved_credits),
            "net_credits": _money(net.net_credits),
            "net_credits_by_month": {k: str(v) for k, v in net.net_credits_by_month().items()},
            "excluded_by_tag": {k: str(v) for k, v in net.by_tag().items()},
            "cc_od": bool(analysis.cc_od_detection and analysis.cc_od_detection.is_cc_od),
            "cc_od_stage": status.stage if status else None,
            "running_debt": _money(analysis.running_debt),
            "rows": [
                {"index": r.index, "date": r.date.isoformat(), "direction": r.direction,
                 "amount": str(r.amount), "balance": str(r.balance), "tags": r.tags}
                for r in net.rows
            ],
        }
        det = analysis.cc_od_detection
        result.needs_sanctioned_limit = bool(det and det.needs_limit_ask)
    return result


def ingest_bank_pdf(data: bytes, *, bank: str | None, held: Held, password_consent: bool | None = None,
                    case_id: int | str | None = None, prior_failures: int = 0,
                    sanctioned_limit: Decimal | None = None,
                    declared: Mapping[int, str] | None = None) -> D4Result:
    """A D4 PDF as received. `bank` is the issuer if known (for its password formats).

    `password_consent`: None until asked; then the borrower's answer to
    doc_password_bank_format_consent. `sanctioned_limit`: the spoken answer when a CC/OD header
    lacks it. `prior_failures`: earlier hard fails on this case (repeat -> manual review).
    """
    unlocked = pdf_unlock.unlock_bank_statement(data, bank=bank, held=held, consent=password_consent,
                                                case_id=case_id)
    if unlocked.status == "consent_required":
        return D4Result("consent_required", messages=[Message(unlocked.message, unlocked.values)])
    if unlocked.status == "needs_password":
        return D4Result("needs_password", messages=[Message(unlocked.message)])
    return _analyse_opened(unlocked.data, prior_failures=prior_failures, sanctioned_limit=sanctioned_limit,
                           declared=declared, was_locked=unlocked.status == "opened")


def ingest_bank_pdf_with_password(data: bytes, password: str, *, prior_failures: int = 0,
                                  sanctioned_limit: Decimal | None = None,
                                  declared: Mapping[int, str] | None = None) -> D4Result:
    """The password from the secure Flow (or intercepted from chat). Used once, never kept."""
    unlocked = pdf_unlock.open_with_password(data, password)
    del password
    if unlocked.status == "failed":
        return D4Result("password_failed", messages=[Message(unlocked.message)])
    return _analyse_opened(unlocked.data, prior_failures=prior_failures, sanctioned_limit=sanctioned_limit,
                           declared=declared, was_locked=unlocked.status == "opened")


def _analyse_opened(data: bytes, *, prior_failures: int, sanctioned_limit: Decimal | None,
                    declared: Mapping[int, str] | None, was_locked: bool) -> D4Result:
    analysis = d4.analyse_pdf(data, prior_failures=prior_failures, sanctioned_limit=sanctioned_limit,
                              declared=declared)
    return _from_analysis(analysis, opened_pdf=data if was_locked else None)


def ingest_aa_statement(rows: Sequence[Mapping[str, Any]], *, opening: Any, badge: str,
                        closing: Any = None, period_from: date | None = None, period_to: date | None = None,
                        sanctioned_limit: Decimal | None = None, drawing_power: Decimal | None = None,
                        declared: Mapping[int, str] | None = None) -> D4Result:
    """AA data (badge from the AA adapter's Result). A Spec-mock fixture never allows handoff."""
    return _from_analysis(d4.analyse_rows(
        rows, opening=opening, source="aa", badge=badge, closing=closing, period_from=period_from,
        period_to=period_to, sanctioned_limit=sanctioned_limit, drawing_power=drawing_power, declared=declared))


def _photo_number(photo: Any) -> str:
    digits = re.findall(r"\d+", str(photo))
    return digits[-1] if digits else str(photo)


def ingest_passbook(pages: Sequence[Mapping[str, Any]], *, window_from: date, window_to: date,
                    declared: Mapping[int, str] | None = None) -> D4Result:
    """Passbook pages already read into fields (see app.documents.passbook)."""
    analysis = d4.analyse_passbook(pages, window_from=window_from, window_to=window_to, declared=declared)
    pb = analysis.passbook
    result = _from_analysis(analysis)
    if pb.status == "cannot_analyse":
        result.status = "cannot_analyse"
        result.messages.append(Message("passbook_branch_statement_ask", {
            "from_month": window_from.strftime("%Y-%m"), "to_month": window_to.strftime("%Y-%m")}))
    elif pb.status == "incomplete":
        result.status = "incomplete"
        for photo in dict.fromkeys(pb.photos_to_resend):
            result.messages.append(Message("passbook_resend_photo", {"photo_number": _photo_number(photo)}))
    result.messages.append(Message(pb.message))  # always: analysis only, offer AA
    result.internal_reasons.extend(pb.reasons)
    return result


@dataclass
class AadhaarResult:
    safe_to_store: bool
    masked_image: bytes | None  # the only Aadhaar bytes that may be stored or sent anywhere
    qr_verified: bool
    qr_badge: str | None  # "Sandbox" when the Secure QR was checked in process
    qr_certificate: str | None  # file name of the UIDAI certificate that verified
    fields: dict[str, str]  # name, date_or_year_of_birth, gender, address, pincode, aadhaar_last4
    messages: list[Message] = field(default_factory=list)

    def __repr__(self) -> str:
        return f"AadhaarResult(safe_to_store={self.safe_to_store}, qr_verified={self.qr_verified})"


def ingest_aadhaar_image(image: bytes) -> AadhaarResult:
    """A D1 photo, in memory. Never write `image` anywhere; store only `masked_image`."""
    got = aadhaar.ingest_image(image)
    qr = got.qr
    return AadhaarResult(
        safe_to_store=got.safe_to_store,
        masked_image=got.masked_image,
        qr_verified=bool(qr and qr.verified),
        qr_badge=qr.badge if qr else None,
        qr_certificate=qr.certificate if qr else None,
        fields=dict(qr.fields) if qr and qr.verified else {},
        messages=[Message(got.message)] if got.message else [],
    )
