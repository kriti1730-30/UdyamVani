"""Open password-protected PDFs without storing the password (canonical spec 6.2; R3 Q4).

Order for a bank statement:
1. With the borrower's consent, try the issuer's known format from rules.pdf_passwords
   .bank_formats using data we already hold. Most users never type a password.
2. Otherwise ask through the encrypted WhatsApp Flow (messages.doc_password_ask).
3. A password typed in chat is intercepted before logging by the channel layer and handed to
   open_with_password once; it is never stored.

Passwords live only in local variables here. Results carry the opened bytes, never the password,
and nothing is logged.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import date
from typing import Callable, Mapping

from pypdf import PdfReader, PdfWriter

from app.content import get_content

ASK_MESSAGE = "doc_password_ask"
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


# One function per key in rules.pdf_passwords (bank formats under "bank_formats"). Each mirrors
# the format text in rules.json and returns None when the needed data is missing.
DERIVERS: dict[str, Callable[[Held], str | None]] = {
    "sbi_emailed_statement": lambda h: (
        _digits(h.mobile)[-5:] + h.dob.strftime("%d%m%y")
        if len(_digits(h.mobile)) >= 5 and h.dob else None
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


def known_formats() -> dict[str, str]:
    rules = get_content().rules["pdf_passwords"]
    out = {k: v for k, v in rules["bank_formats"].items()}
    out.update({k: v for k, v in rules.items() if k in DERIVERS})
    return out


def try_known_format(data: bytes, *, format_key: str, held: Held, consent: bool) -> UnlockResult:
    """Try the issuer's documented format. A bank format needs the borrower's consent first."""
    if not is_encrypted(data):
        return UnlockResult("not_encrypted", data)
    bank = format_key in get_content().rules["pdf_passwords"]["bank_formats"]
    if format_key not in known_formats() or format_key not in DERIVERS:
        return UnlockResult("needs_password", message=ASK_MESSAGE)
    if bank and not consent:
        return UnlockResult("consent_required")
    candidate = DERIVERS[format_key](held)
    opened = _decrypt(data, candidate) if candidate else None
    if opened is None:
        return UnlockResult("needs_password", message=ASK_MESSAGE)
    return UnlockResult("opened", opened)


def open_with_password(data: bytes, password: str) -> UnlockResult:
    """Use a password from the Flow, or one intercepted from chat, exactly once."""
    if not is_encrypted(data):
        return UnlockResult("not_encrypted", data)
    opened = _decrypt(data, password)
    if opened is None:
        return UnlockResult("failed", message=FAILED_MESSAGE)
    return UnlockResult("opened", opened)


def unlock(data: bytes, *, format_keys: list[str], held: Held,
           consent: Mapping[str, bool] | bool) -> UnlockResult:
    """Try each candidate issuer format in turn; stop at the first that opens."""
    last = UnlockResult("needs_password", message=ASK_MESSAGE)
    for key in format_keys:
        allowed = consent if isinstance(consent, bool) else consent.get(key, False)
        last = try_known_format(data, format_key=key, held=held, consent=allowed)
        if last.status in ("opened", "not_encrypted", "consent_required"):
            return last
    return last
