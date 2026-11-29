"""PDF tamper forensics for D4 statements (canonical spec 8.2; R3 Q3).

Structural checks on the file itself. Figures (balance chain, summary block, date order,
duplicate references) are checked by app.documents.balance_chain; provenance.py combines both.

Hard failures (any one excludes the figures):
    hidden_text            text drawn in white or in invisible render mode
    covered_text           a white filled rectangle painted over text
    overlapping_text       two different strings drawn at the same position
    page_numbering         "Page X of Y" missing pages, repeats or a wrong total
    text_ocr_disagree      amounts in the text layer differ from OCR of the rendered page
    font_added_by_edit     an incremental update brings a font no other page uses
    signature_broken       a digital signature whose signed bytes no longer match, or that
                           cannot be read
    changed_after_signing  a signature that does not cover the whole file (later revisions)
Signals that stop L2 but allow L3 when every check passes:
    incremental_update     more than one revision (%%EOF / startxref beyond linearisation)
    mod_date_differs       ModDate after CreationDate
    reprint_producer       a print-to-PDF or PDF-editing tool wrote the file

Digital signatures are verified with pyHanko: the signed bytes must be intact and the signature
must cover the whole file. A revision added only by a signature that verifies does not count as
an edit, and neither does the ModDate the signing set. The signer's name is recorded for the
lender view. The certificate chain is not validated (no trust roots are configured), so the
report never claims the signer is trusted.
"""

from __future__ import annotations

import io
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, Optional

from pypdf import PdfReader
from pypdf.generic import ContentStream

from app.documents.statement_text import PAGE_OF

# Tools that print, convert or edit PDFs. Text in the Producer / Creator field, lower-case.
# A bank's own generator is anything else; it still needs a single revision for L2.
REPRINT_TOOLS = (
    "microsoft: print to pdf", "microsoft print to pdf", "skia/pdf", "chromium", "quartz pdfcontext",
    "ghostscript", "cups-pdf", "cutepdf", "pdfcreator", "dopdf", "bullzip", "primopdf", "camscanner",
    "ilovepdf", "smallpdf", "sejda", "pdfescape", "pdf-xchange", "foxit phantompdf", "foxit pdf editor",
    "nitro", "pdf editor", "wondershare", "pdfelement", "libreoffice", "microsoft® word", "microsoft word",
)
_MONEY = re.compile(r"\d[\d,]*\.\d{2}")
OcrFn = Callable[[int], Optional[str]]


@dataclass
class ForensicReport:
    pages: int
    page_texts: list[str]
    producer: str | None
    creator: str | None
    revisions: int
    hard_failures: list[str] = field(default_factory=list)
    signals: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    ocr_checked: bool = False
    signatures: list["SignatureCheck"] = field(default_factory=list)

    @property
    def signed_by(self) -> str | None:
        good = [sig.signer for sig in self.signatures if sig.ok]
        return good[-1] if good else None

    @property
    def clean_original(self) -> bool:
        return not self.hard_failures and not self.signals


@dataclass(frozen=True)
class SignatureCheck:
    signer: str | None
    intact: bool
    covers_whole_file: bool
    signed_revision: int | None
    chain_validated: bool = False  # never True without configured trust roots

    @property
    def ok(self) -> bool:
        return self.intact and self.covers_whole_file


def _common_name(cert) -> str | None:
    try:
        return cert.subject.native.get("common_name") or cert.subject.human_friendly
    except Exception:  # pragma: no cover - malformed subject
        return None


def check_signatures(data: bytes) -> list[SignatureCheck] | None:
    """Verify every embedded signature. None when the signatures cannot be read at all."""
    import logging

    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign.general import CMSExtractionError, CMSStructuralError
    from pyhanko.sign.validation import validate_pdf_signature
    from pyhanko_certvalidator import ValidationContext

    noisy = [logging.getLogger(n) for n in ("pyhanko", "pyhanko_certvalidator")]
    levels = [lg.level for lg in noisy]
    for lg in noisy:  # chain-building failures are expected without trust roots
        lg.setLevel(logging.CRITICAL)
    try:
        reader = PdfFileReader(io.BytesIO(data), strict=False)
        out = []
        for sig in reader.embedded_signatures:
            try:
                # No trust roots: integrity and coverage are checked, chain trust is not claimed.
                status = validate_pdf_signature(sig, ValidationContext(trust_roots=[]))
            except (CMSExtractionError, CMSStructuralError, ValueError, KeyError):
                out.append(SignatureCheck(None, False, False, None))
                continue
            whole = status.coverage is not None and status.coverage.name == "ENTIRE_FILE"
            out.append(SignatureCheck(_common_name(status.signing_cert), bool(status.intact and status.valid),
                                      whole, sig.signed_revision))
        return out
    except Exception:
        return None
    finally:
        for lg, level in zip(noisy, levels):
            lg.setLevel(level)


def _revisions(data: bytes) -> int:
    count = len(re.findall(rb"startxref\s+\d+", data))
    if re.search(rb"/Linearized\s", data[:2048]):
        count -= 1
    return max(count, 1)


def _is_white(op: str, operands: list) -> bool:
    try:
        values = [float(v) for v in operands]
    except (TypeError, ValueError):
        return False
    if op == "g":
        return values == [1.0]
    if op == "rg":
        return values == [1.0, 1.0, 1.0]
    if op == "k":
        return values == [0.0, 0.0, 0.0, 0.0]
    return False


def _shown_text(op: str, operands: list) -> str:
    if op == "TJ":
        return "".join(str(x) for x in operands[0] if not isinstance(x, (int, float)))
    if op in ("Tj", "'"):
        return str(operands[0])
    if op == '"':
        return str(operands[2])
    return ""


def _scan_page(page, reader) -> tuple[list[str], set[str]]:
    """Hidden, covered and overlapping text on one page, plus its font names."""
    problems: list[str] = []
    fonts: set[str] = set()
    resources = page.get("/Resources") or {}
    for font in (resources.get("/Font") or {}).values():
        font = font.get_object()
        fonts.add(str(font.get("/BaseFont", "?")))
    contents = page.get_contents()
    if contents is None:
        return problems, fonts
    state = {"white": False, "mode": 0}
    stack: list[dict] = []
    x = y = 0.0
    drawn: list[tuple[float, float, str]] = []
    pending_rect: list[tuple[float, float, float, float]] = []
    white_rects: list[tuple[float, float, float, float]] = []
    for operands, op in ContentStream(contents, reader).operations:
        op = op.decode("latin-1") if isinstance(op, bytes) else op
        if op == "q":
            stack.append(dict(state))
        elif op == "Q" and stack:
            state = stack.pop()
        elif op in ("g", "rg", "k"):
            state["white"] = _is_white(op, operands)
        elif op == "Tr":
            state["mode"] = int(operands[0])
        elif op == "BT":
            x = y = 0.0
        elif op == "Tm":
            x, y = float(operands[4]), float(operands[5])
        elif op in ("Td", "TD"):
            x, y = x + float(operands[0]), y + float(operands[1])
        elif op == "re":
            pending_rect.append(tuple(float(v) for v in operands))
        elif op in ("f", "F", "f*"):
            if state["white"]:
                white_rects.extend(pending_rect)
            pending_rect = []
        elif op in ("n", "S", "s", "B", "b"):
            pending_rect = []
        text = _shown_text(op, operands) if op in ("Tj", "TJ", "'", '"') else ""
        if text.strip():
            if state["white"] or state["mode"] == 3:
                problems.append("hidden_text")
            for ox, oy, other in drawn:
                if abs(ox - x) < 2 and abs(oy - y) < 2 and other != text:
                    problems.append("overlapping_text")
            drawn.append((x, y, text))
    for rx, ry, rw, rh in white_rects:
        if any(rx <= tx <= rx + rw and ry <= ty <= ry + rh for tx, ty, _ in drawn):
            problems.append("covered_text")
    return sorted(set(problems)), fonts


def _page_numbering(texts: list[str]) -> bool:
    """True when "Page X of Y" is present and consistent, or absent everywhere."""
    found = [PAGE_OF.findall(t) for t in texts]
    if not any(found):
        return True
    if not all(len(f) == 1 for f in found):
        return False
    xs = [int(f[0][0]) for f in found]
    ys = {int(f[0][1]) for f in found}
    return ys == {len(texts)} and xs == list(range(1, len(texts) + 1))


def inspect(data: bytes, *, ocr: OcrFn | None = None) -> ForensicReport:
    """Structural forensics on an opened (decrypted) PDF. OCR is optional and injected."""
    reader = PdfReader(io.BytesIO(data))
    meta = reader.metadata or {}
    producer = str(meta.get("/Producer") or "") or None
    creator = str(meta.get("/Creator") or "") or None
    texts = [page.extract_text() or "" for page in reader.pages]
    report = ForensicReport(len(reader.pages), texts, producer, creator, _revisions(data))

    signed_revisions = 0
    if b"/ByteRange" in data:
        checks = check_signatures(data)
        if checks is None or (not checks and b"/Sig" in data):
            report.hard_failures.append("signature_broken")
        else:
            report.signatures = checks
            if any(not sig.intact for sig in checks):
                report.hard_failures.append("signature_broken")
            elif any(not sig.covers_whole_file for sig in checks):
                report.hard_failures.append("changed_after_signing")
            signed_revisions = sum(1 for sig in checks if sig.ok and (sig.signed_revision or 0) >= 1)

    # A revision added only by a signature that verifies is not an edit; nor is its ModDate.
    only_signing = signed_revisions > 0 and report.revisions - signed_revisions <= 1
    if report.revisions > 1 and not only_signing:
        report.signals.append("incremental_update")
    created, modified = meta.get("/CreationDate"), meta.get("/ModDate")
    if created and modified and str(modified)[:16] != str(created)[:16] and not only_signing:
        report.signals.append("mod_date_differs")
    tool_text = f"{producer or ''} {creator or ''}".lower()
    if any(t in tool_text for t in REPRINT_TOOLS):
        report.signals.append("reprint_producer")

    font_pages: Counter[str] = Counter()
    per_page_fonts = []
    for page in reader.pages:
        problems, fonts = _scan_page(page, reader)
        report.hard_failures.extend(p for p in problems if p not in report.hard_failures)
        per_page_fonts.append(fonts)
        font_pages.update(fonts)
    if len(per_page_fonts) > 1:
        lonely = {f for f, n in font_pages.items() if n == 1}
        if lonely and "incremental_update" in report.signals:
            report.hard_failures.append("font_added_by_edit")
        elif lonely:
            report.notes.append("font_used_on_one_page")

    if not _page_numbering(texts):
        report.hard_failures.append("page_numbering")

    if ocr is not None:
        for i, text in enumerate(texts):
            seen = ocr(i)
            if seen is None:
                continue
            report.ocr_checked = True
            if Counter(_MONEY.findall(text)) != Counter(_MONEY.findall(seen)):
                report.hard_failures.append("text_ocr_disagree")
                break
    return report
