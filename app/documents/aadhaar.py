"""Aadhaar: Secure QR signature verification and in-process masking (canonical spec 6.1; R3 Q4).

Secure QR (UIDAI format, V2 and the earlier layout): the QR holds a big decimal integer. Its
bytes are gzip data; the decompressed record is fields separated by 0xFF, then the photo and
hashes, and the last 256 bytes are an RSA-2048 SHA-256 signature over everything before them.
The signature is checked in process against each certificate in UIDAI_QR_CERT_PATHS through the
"uidai_qr" adapter (badge "Sandbox": real local verification, unregistered with UIDAI). The
certificate that verified is recorded. No certificate, or none that verifies, gives "not
verified" and the badge stays Sandbox.

We keep only name, date or year of birth, gender, address, pincode and the last four digits.

Masking: before any Aadhaar image reaches disk or an external OCR/LLM call, the first
rules.security.aadhaar_masked_prefix_digits digits and every QR code are painted over in memory.
Finding them uses an in-process locator (an OCR/QR reader behind an interface). If the number
cannot be found, the image is not safe to store and the caller must ask for a masked e-Aadhaar.
"""

from __future__ import annotations

import io
import logging
import re
import zlib
from dataclasses import dataclass, field
from typing import Protocol, Sequence

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

from app.content import get_content
from app.contracts.adapters import invoke

log = logging.getLogger("app.documents.aadhaar")
SIGNATURE_BYTES = 256
_V2_FIELDS = ("version", "email_mobile_indicator", "reference_id", "name", "dob", "gender", "care_of",
              "district", "landmark", "house", "location", "pincode", "post_office", "state", "street",
              "sub_district", "vtc", "mobile_last4")
_V1_FIELDS = _V2_FIELDS[1:17]
_ADDRESS_ORDER = ("care_of", "house", "street", "landmark", "location", "vtc", "post_office",
                  "sub_district", "district", "state")
KEEP = ("name", "date_or_year_of_birth", "gender", "address", "pincode", "aadhaar_last4")

Box = tuple[int, int, int, int]  # left, top, right, bottom in pixels


class QrError(ValueError):
    """Not a readable UIDAI Secure QR."""


@dataclass
class QrResult:
    verified: bool
    badge: str
    fields: dict[str, str]  # only the KEEP fields, and only when verified
    certificate: str | None = None  # file name of the certificate that verified
    signature: str = ""  # valid | invalid | no_certificate

    def __repr__(self) -> str:
        return (f"QrResult(verified={self.verified}, badge={self.badge!r}, "
                f"certificate={self.certificate!r}, fields=<redacted>)")


def _record(qr_text: str) -> bytes:
    text = qr_text.strip()
    if not text.isdigit():
        raise QrError("not a Secure QR number")
    number = int(text)
    raw = number.to_bytes((number.bit_length() + 7) // 8, "big")
    try:
        return zlib.decompress(raw, 16 + zlib.MAX_WBITS)
    except zlib.error as exc:
        raise QrError("not a Secure QR payload") from exc


def _parse(record: bytes) -> dict[str, str]:
    if len(record) <= SIGNATURE_BYTES:
        raise QrError("record too short")
    v2 = record.startswith(b"V")
    names = _V2_FIELDS if v2 else _V1_FIELDS
    parts = record[:-SIGNATURE_BYTES].split(b"\xff", len(names))
    if len(parts) <= len(names) - 1:
        raise QrError("missing fields")
    raw = {n: parts[i].decode("latin-1").strip() for i, n in enumerate(names)}
    address = ", ".join(raw[k] for k in _ADDRESS_ORDER if raw.get(k))
    return {
        "name": raw["name"],
        "date_or_year_of_birth": raw["dob"],
        "gender": raw["gender"],
        "address": address,
        "pincode": raw["pincode"],
        "aadhaar_last4": raw["reference_id"][:4],
    }


def _public_key(certificate: bytes):
    try:
        cert = x509.load_pem_x509_certificate(certificate)
    except ValueError:
        try:
            cert = x509.load_der_x509_certificate(certificate)
        except ValueError:
            return serialization.load_pem_public_key(certificate)
    return cert.public_key()


def _load_certificates() -> list[tuple[str, bytes]]:
    from pathlib import Path

    from app.config import get_settings

    out = []
    for raw in get_settings().uidai_qr_cert_path_list:
        path = Path(raw).expanduser()
        try:
            out.append((path.name, path.read_bytes()))
        except OSError:
            log.warning("UIDAI certificate %s could not be read", path.name)
    return out


def verify_qr(qr_text: str, *, certificates: list[tuple[str, bytes]] | None = None) -> QrResult:
    """Decode, verify the UIDAI signature in process, and keep only the needed fields.

    `certificates` is [(name, PEM or DER bytes)]; by default the files in UIDAI_QR_CERT_PATHS.
    Each is tried in turn and the one that verified is recorded. No certificate, or none that
    verifies, gives "not verified"; the badge stays Sandbox (real local check, unregistered).
    """
    record = _record(qr_text)
    fields = _parse(record)
    certs = _load_certificates() if certificates is None else certificates

    def local_verify(operation: str, request):
        if not certs:
            return {"signature": "no_certificate"}
        for name, cert in certs:
            try:
                key = _public_key(cert)
            except ValueError:
                continue
            try:
                key.verify(record[-SIGNATURE_BYTES:], record[:-SIGNATURE_BYTES], padding.PKCS1v15(), hashes.SHA256())
                return {"signature": "valid", "certificate": name}
            except InvalidSignature:
                continue
        return {"signature": "invalid"}

    result = invoke("uidai_qr", "verify_signature", {}, "Sandbox", transport=local_verify)
    verified = result.badge != "Spec-mock" and result.payload.get("signature") == "valid"
    return QrResult(verified, result.badge, fields if verified else {},
                    certificate=result.payload.get("certificate") if verified else None,
                    signature=str(result.payload.get("signature")))


# Masking


class Locator(Protocol):
    """In-process reader for an Aadhaar image. Must not call an external service."""

    def words(self, image: bytes) -> Sequence[tuple[str, Box]]: ...

    def qr_boxes(self, image: bytes) -> Sequence[Box]: ...


@dataclass
class MaskResult:
    safe_to_store: bool
    image: bytes | None  # the masked image; None when unsafe
    reason: str | None = None
    masked_boxes: list[Box] = field(default_factory=list)


_GROUP = re.compile(r"^[0-9Xx*]{4}$")
_FULL = re.compile(r"^[0-9Xx*]{12}$")


def _number_boxes(words: Sequence[tuple[str, Box]], prefix: int) -> tuple[list[Box], bool] | None:
    """Boxes covering the first `prefix` digits, and whether they were already masked."""
    tokens = [(t.replace(" ", ""), b) for t, b in words]
    for i, (text, box) in enumerate(tokens):
        if _FULL.match(text):
            left, top, right, bottom = box
            cut = left + (right - left) * prefix // 12
            return [(left, top, cut, bottom)], not text[:prefix].isdigit()
        if i + 2 < len(tokens) and all(_GROUP.match(tokens[i + k][0]) for k in range(3)):
            groups = tokens[i:i + 3]
            if not any(any(c.isdigit() for c in g[0]) for g in groups):
                continue
            covered = [g[1] for g in groups[: prefix // 4]]
            already = not "".join(g[0] for g in groups[: prefix // 4]).isdigit()
            return covered, already
    return None


def mask_image(image: bytes, locator: Locator) -> MaskResult:
    """Paint over the first digits and any QR code. Never returns an unmasked image."""
    from PIL import Image, ImageDraw  # imported here so the rest works without Pillow

    prefix = get_content().rules["security"]["aadhaar_masked_prefix_digits"]
    found = _number_boxes(locator.words(image), prefix)
    if found is None:
        return MaskResult(False, None, "aadhaar_number_not_found")
    boxes, _already_masked = found
    boxes = list(boxes) + list(locator.qr_boxes(image))
    with Image.open(io.BytesIO(image)) as src:
        img = src.convert("RGB")
    draw = ImageDraw.Draw(img)
    for box in boxes:
        draw.rectangle(box, fill=(0, 0, 0))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=90)
    return MaskResult(True, out.getvalue(), masked_boxes=boxes)
