"""Amount parser for bank statements and passbooks (canonical spec 8.3, R4 Q1).

Accepts Indian grouping (1,50,000.00) and Western grouping (150,000.00), a Dr/Cr suffix, a
leading minus or (brackets) for negatives, and a rupee sign. Invalid digit grouping is rejected
instead of guessed, so a lost comma or dot breaks loudly here or in the balance chain.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

_INDIAN = re.compile(r"^\d{1,2}(,\d{2})*,\d{3}$")
_WESTERN = re.compile(r"^\d{1,3}(,\d{3})+$")
_PLAIN = re.compile(r"^\d+$")
_SUFFIX = re.compile(r"\s*(dr|cr)\.?$", re.IGNORECASE)


class AmountError(ValueError):
    """The text is not a well-formed amount."""


def parse_amount(text: str | int | Decimal) -> Decimal:
    """The signed amount. "Dr", a minus sign or brackets make it negative."""
    if isinstance(text, Decimal):
        return text
    if isinstance(text, int):
        return Decimal(text)
    if not isinstance(text, str):
        raise AmountError(f"unsupported amount type {type(text).__name__}")
    raw = text.strip().replace("₹", "").replace("Rs.", "").replace("INR", "").strip()
    sign = 1
    suffix = _SUFFIX.search(raw)
    if suffix:
        if suffix.group(1).lower() == "dr":
            sign = -1
        raw = raw[: suffix.start()].strip()
    if raw.startswith("(") and raw.endswith(")"):
        sign, raw = -sign, raw[1:-1].strip()
    if raw.startswith("-"):
        sign, raw = -sign, raw[1:].strip()
    elif raw.startswith("+"):
        raw = raw[1:].strip()
    whole, dot, fraction = raw.partition(".")
    if not whole or (dot and not re.fullmatch(r"\d{1,2}", fraction)):
        raise AmountError("malformed amount")
    if "," in whole and not (_INDIAN.match(whole) or _WESTERN.match(whole)):
        raise AmountError("invalid digit grouping")
    if "," not in whole and not _PLAIN.match(whole):
        raise AmountError("malformed amount")
    try:
        value = Decimal(whole.replace(",", "") + (dot + fraction if dot else ""))
    except InvalidOperation as exc:  # pragma: no cover - guarded by the patterns above
        raise AmountError("malformed amount") from exc
    return sign * value
