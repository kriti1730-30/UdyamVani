"""Aadhaar QR and masking tests. Every value here is SIMULATED; the key is generated per run."""

import datetime as dt
import gzip
import io

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID
from PIL import Image

from app import config
from app.documents import aadhaar


def _keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "SIMULATED UIDAI TEST")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now).not_valid_after(now + dt.timedelta(days=1))
            .sign(key, hashes.SHA256()))
    return key, cert.public_bytes(serialization.Encoding.PEM)


@pytest.fixture(scope="module")
def keypair():
    return _keypair()


def make_qr(key, *, tamper=False):
    fields = [b"V2", b"3", b"0000" + b"20261129101010123", b"Sim Kumar", b"07-03-1961", b"M",
              b"S/O Sim Lal", b"Simdistrict", b"", b"12", b"Sim Mohalla", b"999999", b"Simpost",
              b"Simstate", b"Sim Gali", b"Simtehsil", b"Simvillage", b"0000"]
    body = b"\xff".join(fields) + b"\xff" + b"JP2-PHOTO-PLACEHOLDER" + b"\x00" * 32
    signature = key.sign(body, padding.PKCS1v15(), hashes.SHA256())
    if tamper:
        body = body.replace(b"Sim Kumar", b"Sim Kumaar")
    record = gzip.compress(body + signature)
    return str(int.from_bytes(record, "big"))


def test_valid_signature_keeps_only_needed_fields(keypair):
    key, cert = keypair
    result = aadhaar.verify_qr(make_qr(key), certificates=[("sim-uidai.pem", cert)])
    assert result.verified and result.badge == "Sandbox" and result.certificate == "sim-uidai.pem"
    assert set(result.fields) == set(aadhaar.KEEP)
    assert result.fields["aadhaar_last4"] == "0000"
    assert result.fields["date_or_year_of_birth"] == "07-03-1961"
    assert "Sim Kumar" not in repr(result)


def test_altered_record_fails_verification(keypair):
    key, cert = keypair
    result = aadhaar.verify_qr(make_qr(key, tamper=True), certificates=[("sim-uidai.pem", cert)])
    assert not result.verified and result.fields == {} and result.signature == "invalid"


def other_cert():
    key, cert = _keypair()
    return cert


def test_tries_each_configured_certificate_and_records_the_one_that_verified(keypair, tmp_path, monkeypatch):
    key, cert = keypair
    expired = tmp_path / "expired-2020.cer"
    expired.write_bytes(other_cert())
    ekyc = tmp_path / "offline-ekyc.cer"
    ekyc.write_bytes(cert)
    monkeypatch.setenv("UIDAI_QR_CERT_PATHS", f"{expired},{tmp_path / 'missing.cer'},{ekyc}")
    config.get_settings.cache_clear()
    result = aadhaar.verify_qr(make_qr(key))
    assert result.verified and result.certificate == "offline-ekyc.cer"


def test_no_certificate_or_none_verifying_is_not_verified_and_stays_sandbox(keypair, monkeypatch):
    key, _ = keypair
    result = aadhaar.verify_qr(make_qr(key))  # UIDAI_QR_CERT_PATHS is unset in tests
    assert result.badge == "Sandbox" and not result.verified and result.signature == "no_certificate"
    result = aadhaar.verify_qr(make_qr(key), certificates=[("other.pem", other_cert())])
    assert result.badge == "Sandbox" and not result.verified and result.signature == "invalid"


def test_not_a_secure_qr():
    with pytest.raises(aadhaar.QrError):
        aadhaar.verify_qr("https://example.invalid", certificates=[])


class FakeLocator:
    """Stands in for the in-process OCR/QR reader."""

    def __init__(self, words, qr=()):
        self._words, self._qr = words, qr

    def words(self, image):
        return self._words

    def qr_boxes(self, image):
        return self._qr


def card():
    out = io.BytesIO()
    Image.new("RGB", (600, 400), "white").save(out, format="PNG")
    return out.getvalue()


def black(img, box):
    left, top, right, bottom = box
    return img.getpixel(((left + right) // 2, (top + bottom) // 2))[0] < 40


def test_masks_first_eight_digits_and_qr_in_memory():
    groups = [("0000", (100, 300, 160, 330)), ("1111", (170, 300, 230, 330)), ("2222", (240, 300, 300, 330))]
    qr = (450, 50, 580, 180)
    result = aadhaar.mask_image(card(), FakeLocator([("Name", (10, 10, 60, 30))] + groups, [qr]))
    assert result.safe_to_store
    img = Image.open(io.BytesIO(result.image)).convert("RGB")
    assert black(img, groups[0][1]) and black(img, groups[1][1]) and black(img, qr)
    assert not black(img, groups[2][1])  # last four stay visible


def test_single_token_number_masks_its_first_two_thirds():
    result = aadhaar.mask_image(card(), FakeLocator([("000011112222", (100, 300, 340, 330))]))
    assert result.masked_boxes == [(100, 300, 260, 330)]


def test_unfound_number_is_never_stored():
    result = aadhaar.mask_image(card(), FakeLocator([("Government of India", (0, 0, 10, 10))]))
    assert not result.safe_to_store and result.image is None
