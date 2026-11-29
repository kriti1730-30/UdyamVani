"""Open password-protected PDFs without storing the password (canonical spec 6.2; R3 Q4).

Order for a bank statement:
1. With the borrower's consent (messages.doc_password_bank_format_consent), try the bank's known
   formats from rules.pdf_passwords.bank_formats using data we already hold. A bank with no
   known format goes straight to step 2.
2. Otherwise ask through the encrypted WhatsApp Flow (messages.doc_password_ask).
3. A password typed in chat is intercepted before logging by the channel layer and handed to
   open_with_password once; it is never stored.

Passwords live only in local variables here. Results carry the opened bytes, never the password,
and nothing is logged.
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass, field
from datetime import date
from typing import Callable

from pypdf import PdfReader, PdfWriter

from app.content import get_content
from app.documents import audit

ASK_MESSAGE = "doc_password_ask"
CONSENT_MESSAGE = "doc_password_bank_format_consent"  # {bank}; written by Lane L
FAILED_MESSAGE = "doc_password_failed"


@dataclass(frozen=True)
class Held:
    """Data already held for this borrower. Repr hides every value."""

    mobile: str | None = None
    dob: date | None = None
    name: str | None = None
    pan: str | None = None

    def __repr__(self) -> str:  # never print personal data
        return "Held(<redacted>)"


def _digits(value: str | None) -> str:
    return "".join(c for c in (value or "") if c.isdigit())


def _letters(value: str | None) -> str:
    return "".join(c for c in (value or "") if c.isalpha())


# One function per format key in rules.pdf_passwords (bank formats under "bank_formats"). Each
# mirrors the format text in rules.json and returns None when the needed data is missing.
DERIVERS: dict[str, Callable[[Held], str | None]] = {
    "sbi_emailed_statement": lambda h: (
        _digits(h.mobile)[-5:] + h.dob.strftime("%d%m%y")
        if len(_digits(h.mobile)) >= 5 and h.dob else None
    ),
    "sbi_yono_statement": lambda h: (
        h.dob.strftime("%d%m") + "@" + _digits(h.mobile)[-4:]
        if len(_digits(h.mobile)) >= 4 and h.dob else None
    ),
    "e_aadhaar": lambda h: (
        _letters(h.name)[:4].upper() + h.dob.strftime("%Y") if len(_letters(h.name)) >= 4 and h.dob else None
    ),
    "e_pan": lambda h: h.pan.strip().lower() + h.dob.strftime("%d%m%Y") if h.pan and h.dob else None,
    "ais_tis": lambda h: h.pan.strip().lower() + h.dob.strftime("%d%m%Y") if h.pan and h.dob else None,
    "itr_acknowledgement": lambda h: h.pan.strip().lower() + h.dob.strftime("%d%m%Y") if h.pan and h.dob else None,
    "form_26as": lambda h: h.dob.strftime("%d%m%Y") if h.dob else None,
}


@dataclass
class UnlockResult:
    status: str  # "not_encrypted" | "opened" | "consent_required" | "needs_password" | "failed"
    data: bytes | None = None
    message: str | None = None  # the message id to send next, if any
    values: dict[str, str] = field(default_factory=dict)  # placeholders for that message
    format_key: str | None = None  # the known format that opened the file

    def __repr__(self) -> str:
        return f"UnlockResult(status={self.status!r}, message={self.message!r}, format_key={self.format_key!r})"


def is_encrypted(data: bytes) -> bool:
    return PdfReader(io.BytesIO(data)).is_encrypted


def _decrypt(data: bytes, password: str) -> bytes | None:
    reader = PdfReader(io.BytesIO(data))
    try:
        if not reader.decrypt(password):
            return None
    except Exception:  # wrong key material or unsupported cipher: treat as not opened
        return None
    writer = PdfWriter(clone_from=reader)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def bank_formats(bank: str | None) -> list[str]:
    """The format keys in rules.pdf_passwords.bank_formats for this bank, in file order."""
    if not bank:
        return []
    formats = get_content().rules["pdf_passwords"]["bank_formats"]
    return [k for k, v in formats.items() if str(v.get("bank", "")).casefold() == bank.strip().casefold()]


def try_known_format(data: bytes, *, format_key: str, held: Held) -> UnlockResult:
    """Try one documented format (tax papers, or a bank format after consent)."""
    if not is_encrypted(data):
        return UnlockResult("not_encrypted", data)
    rules = get_content().rules["pdf_passwords"]
    if format_key not in DERIVERS or (format_key not in rules and format_key not in rules["bank_formats"]):
        return UnlockResult("needs_password", message=ASK_MESSAGE)
    candidate = DERIVERS[format_key](held)
    opened = _decrypt(data, candidate) if candidate else None
    if opened is None:
        return UnlockResult("needs_password", message=ASK_MESSAGE)
    return UnlockResult("opened", opened, format_key=format_key)


def unlock_bank_statement(data: bytes, *, bank: str | None, held: Held, consent: bool | None,
                          case_id: int | str | None = None) -> UnlockResult:
    """Open a bank statement. `consent` is None until the borrower has answered the question.

    - Not encrypted: passes through.
    - No known format for this bank: straight to the secure form (doc_password_ask).
    - Not asked yet: doc_password_bank_format_consent with {bank}. "Yes, try it" calls again
      with consent=True; "I'll type it" calls again with consent=False (-> doc_password_ask).
    - Consent given: recorded in the audit log (case, time, file hash; never the password),
      then each known format for the bank is tried in memory.
    """
    if not is_encrypted(data):
        return UnlockResult("not_encrypted", data)
    keys = bank_formats(bank)
    if not keys:
        return UnlockResult("needs_password", message=ASK_MESSAGE)
    if consent is None:
        return UnlockResult("consent_required", message=CONSENT_MESSAGE, values={"bank": str(bank)})
    if not consent:
        return UnlockResult("needs_password", message=ASK_MESSAGE)
    audit.record("bank_format_password_consent", case_id=case_id, file_sha256=hashlib.sha256(data).hexdigest(),
                 formats=",".join(keys))
    for key in keys:
        result = try_known_format(data, format_key=key, held=held)
        if result.status == "opened":
            return result
    return UnlockResult("needs_password", message=ASK_MESSAGE)


def open_with_password(data: bytes, password: str) -> UnlockResult:
    """Use a password from the Flow, or one intercepted from chat, exactly once."""
    if not is_encrypted(data):
        return UnlockResult("not_encrypted", data)
    opened = _decrypt(data, password)
    if opened is None:
        return UnlockResult("failed", message=FAILED_MESSAGE)
    return UnlockResult("opened", opened)
