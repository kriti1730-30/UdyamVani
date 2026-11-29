"""How the engine reaches the other lanes, and the fixtures it uses until they are switched on.

The engine never reads a document, computes a tax or decides a warning itself. It calls:

    documents()  Lane B: a paper he sent for step `code`.
                 Lane B on (ENABLE_LANE_B and app.documents.entry): D4 PDFs and D1 photos go to
                 entry.ingest_bank_pdf / entry.ingest_aadhaar_image. Everything else, and Lane B
                 off: FixtureDocuments (badge Spec-mock), which accepts the file as the paper
                 asked for, with the SIMULATED fields in fixtures/engine_ports.json.
    checks()     Lane C: app.checks.evaluate(snapshot) -> [Hit] and app.checks.itr_form(snapshot)
                 when Lane C exports them; until then FixtureChecks, a stand-in for a few
                 warnings.json triggers, clearly labelled.
    filing()     Lane C / E: app.itr_sim.file_return(snapshot) when exported; until then
                 FixtureFiling, which marks a SIMULATED filing and e-verification.

Snapshot is everything another lane may read about the case; it carries no PAN, no Aadhaar
number and no file contents.
"""

from __future__ import annotations

import importlib
import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from app.channels.base import InboundMessage
from app.config import get_settings
from app.content import get_content

log = logging.getLogger("app.engine")

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "engine_ports.json"


@lru_cache
def fixture_data() -> dict[str, Any]:
    return json.loads(FIXTURES.read_text(encoding="utf-8"))


@dataclass
class Snapshot:
    """The case as other lanes see it. Statuses use models.DOCUMENT_STATUSES."""

    user_id: int
    language: str | None
    sector: str | None = None
    agri_purpose: str | None = None
    loan_type: str | None = None
    amount: int | None = None
    category: str | None = None
    route: str | None = None
    loan_history: str | None = None
    business_type: str | None = None
    gst_registered: bool | None = None
    gst_scheme: str | None = None
    filed_itr_before: bool | None = None
    documents: dict[str, str] = field(default_factory=dict)  # code -> status
    itr_filed: bool = False
    itr_verified: bool = False
    drafts_ready: bool = False  # D11/D14 drafts made (Lane C)


# Documents (Lane B)


@dataclass
class DocOutcome:
    """What happened to a paper he sent.

    status: received, wrong, unreadable, needs_password, password_failed, consent_required,
    tamper_fail, needs_reader.
    """

    status: str
    code: str | None = None  # the paper it really is, when recognised
    fields: dict[str, str] = field(default_factory=dict)  # values for <doc>_received
    messages: list[tuple[str, dict[str, str]]] = field(default_factory=list)  # Lane B's message ids to say
    record: dict[str, Any] = field(default_factory=dict)  # provenance / checks for documents rows
    badge: str = "Spec-mock"


class Documents(Protocol):
    def receive(self, code: str, inbound: InboundMessage, snapshot: Snapshot) -> DocOutcome: ...


class FixtureDocuments:
    """Spec-mock: accepts any file as the paper asked for, with SIMULATED fields."""

    badge = "Spec-mock"

    def receive(self, code: str, inbound: InboundMessage, snapshot: Snapshot) -> DocOutcome:
        if not inbound.media:
            return DocOutcome("unreadable", code=code)
        fields = dict(fixture_data()["documents"].get(code, {}))
        return DocOutcome("received", code=code, fields=fields, record={"source": "fixture"}, badge=self.badge)


class LaneBDocuments:
    """Lane B's entry points for the papers they cover; the fixture for the rest."""

    badge = "Live"

    def __init__(self, entry: Any) -> None:
        self.entry = entry
        self.fallback = FixtureDocuments()

    def receive(self, code: str, inbound: InboundMessage, snapshot: Snapshot) -> DocOutcome:
        data = inbound.media or b""
        mime = (inbound.mime_type or "").lower()
        if code == "D4" and mime == "application/pdf":
            held = self.entry.Held()
            result = self.entry.ingest_bank_pdf(data, bank=None, held=held, case_id=snapshot.user_id)
            return _from_d4(result)
        if code == "D1" and mime.startswith("image/"):
            result = self.entry.ingest_aadhaar_image(data)
            status = "received" if result.safe_to_store else "unreadable"
            return DocOutcome(status, code="D1", messages=[(m.id, dict(m.values)) for m in result.messages],
                              record={"qr_verified": result.qr_verified, "qr_badge": result.qr_badge})
        return self.fallback.receive(code, inbound, snapshot)


def _from_d4(result: Any) -> DocOutcome:
    statuses = {"analysed": "received", "consent_required": "consent_required", "needs_password": "needs_password",
                "password_failed": "password_failed", "needs_reader": "needs_reader",
                "incomplete": "unreadable", "cannot_analyse": "unreadable"}
    status = statuses.get(result.status, "unreadable")
    if result.status == "analysed" and result.verification_status == "tamper_fail":
        status = "tamper_fail"
    return DocOutcome(status, code="D4", messages=[(m.id, dict(m.values)) for m in result.messages],
                      record=result.record(), badge="Live")


def documents() -> Documents:
    if getattr(get_settings(), "enable_lane_b", False):
        try:
            entry = importlib.import_module("app.documents.entry")
        except ImportError:
            log.warning("ENABLE_LANE_B is on but app.documents.entry is missing; using the fixture")
        else:
            return LaneBDocuments(entry)
    return FixtureDocuments()


# Checks (Lane C)


@dataclass(frozen=True)
class Hit:
    """A warning from data/warnings.json that applies now."""

    code: str
    where: str | None = None


class Checks(Protocol):
    def evaluate(self, snapshot: Snapshot) -> list[Hit]: ...
    def itr_form(self, snapshot: Snapshot) -> str | None: ...


class FixtureChecks:
    """STAND-IN for Lane C: a few warnings.json triggers, read literally. Lane C replaces it."""

    badge = "Spec-mock"

    def evaluate(self, s: Snapshot) -> list[Hit]:
        loan = get_content().rules["loan"]
        line, mudra_max = loan["document_line_amount"], loan["mudra_max"]
        big = s.amount is not None and s.amount >= line
        hits = []
        if s.filed_itr_before is False and not s.itr_filed and (big or s.business_type not in (None, "sole_prop")):
            hits.append(Hit("W_NO_ITR", "D3"))
        if s.business_type == "sole_prop" and s.documents.get("BANK_SET") == "dont_have" and not s.itr_filed:
            hits.append(Hit("W_SECOND_PROOF_MISSING", "BANK_SET"))
        if s.gst_registered is False:
            hits.append(Hit("W_GST_NOT_REGISTERED", "D7"))
        if big and s.documents.get("D11") == "dont_have" and not s.drafts_ready:
            hits.append(Hit("W_BALANCE_SHEET_MISSING", "D11"))
        if s.sector == "agriculture" and s.agri_purpose in ("crop", "both"):
            hits.append(Hit("W_AGRI_CROP", "q1"))
        if s.category == "above_20" or (s.amount is not None and s.amount > mudra_max):
            hits.append(Hit("W_AMOUNT_ABOVE_MUDRA", "q3"))
        if s.category == "tarun_plus" and s.loan_history != "repaid":
            hits.append(Hit("W_TARUN_PLUS_NOT_ELIGIBLE", "q3"))
        if s.loan_history == "trouble":
            hits.append(Hit("W_PAST_LOAN_TROUBLE", "q4"))
        return hits

    def itr_form(self, s: Snapshot) -> str | None:
        return fixture_data()["itr_form"].get(s.business_type or "")


class _ModuleChecks:
    def __init__(self, module: Any) -> None:
        self.module = module
        self.badge = "Live"

    def evaluate(self, snapshot: Snapshot) -> list[Hit]:
        return [h if isinstance(h, Hit) else Hit(h["code"], h.get("where")) for h in self.module.evaluate(snapshot)]

    def itr_form(self, snapshot: Snapshot) -> str | None:
        return self.module.itr_form(snapshot)


def checks() -> Checks:
    module = importlib.import_module("app.checks")
    if callable(getattr(module, "evaluate", None)) and callable(getattr(module, "itr_form", None)):
        return _ModuleChecks(module)
    return FixtureChecks()


# Filing (Lane C / E)


@dataclass
class FilingOutcome:
    filed: bool
    verified: bool
    acknowledgement: str | None = None
    drafts_ready: bool = False
    badge: str = "Spec-mock"


class Filing(Protocol):
    def file_return(self, snapshot: Snapshot) -> FilingOutcome: ...


class FixtureFiling:
    """STAND-IN for S5: a SIMULATED filing, e-verification and D11/D14 drafts."""

    def file_return(self, snapshot: Snapshot) -> FilingOutcome:
        ack = fixture_data()["filing"]["acknowledgement"]
        return FilingOutcome(filed=True, verified=True, acknowledgement=ack, drafts_ready=True)


def filing() -> Filing:
    module = importlib.import_module("app.itr_sim")
    if callable(getattr(module, "file_return", None)):
        return module  # type: ignore[return-value]
    return FixtureFiling()


def as_values(fields: Mapping[str, Any]) -> dict[str, str]:
    return {key: str(value) for key, value in fields.items()}
