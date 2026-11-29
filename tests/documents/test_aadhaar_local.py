"""Aadhaar ingest with the real in-process readers (zxing-cpp QR, RapidOCR).

The card, number and key are SIMULATED and generated here. No real Aadhaar is used.
"""

import io
import socket

import numpy as np
import pytest
import zxingcpp
from PIL import Image, ImageDraw, ImageFont

from app.documents import aadhaar, local_readers

from .test_aadhaar import _keypair, make_qr

NUMBER = "4000 1111 2222"  # simulated; not a valid Aadhaar number


@pytest.fixture(scope="module")
def keys():
    return _keypair()


def card(qr_text=None, number=NUMBER):
    img = Image.new("RGB", (1000, 560), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=40)
    draw.text((50, 50), "SIMULATED TEST CARD", fill="black", font=font)
    if number:
        draw.text((260, 470), number, fill="black", font=font)
    if qr_text:
        qr = zxingcpp.create_barcode(qr_text, zxingcpp.BarcodeFormat.QRCode).to_image(scale=3)
        img.paste(Image.fromarray(np.asarray(qr)).convert("RGB"), (640, 40))
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("Aadhaar ingest tried to open a network connection")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def ocr_digits(image):
    return "".join(t for t, _ in local_readers.ocr_words(image)).replace(" ", "")


def test_readers_find_the_number_and_the_qr(keys):
    key, _ = keys
    raw = card(make_qr(key))
    assert "400011112222" in ocr_digits(raw)
    assert len(local_readers.read_qr_codes(raw)) == 1


def test_ingest_verifies_then_masks_in_memory(keys, no_network):
    key, cert = keys
    result = aadhaar.ingest_image(card(make_qr(key)), certificates=[("sim.pem", cert)])
    assert result.safe_to_store and result.qr.verified and result.qr.certificate == "sim.pem"
    assert set(result.qr.fields) == set(aadhaar.KEEP)
    masked = result.masked_image
    assert local_readers.read_qr_codes(masked) == []
    digits = ocr_digits(masked)
    assert "4000" not in digits and "1111" not in digits and "2222" in digits


def test_no_unmasked_file_remains_after_in_place_masking(tmp_path, keys):
    key, cert = keys
    raw = card(make_qr(key))
    path = tmp_path / "upload.png"
    path.write_bytes(raw)
    result = aadhaar.mask_file_in_place(path)
    assert result.safe_to_store
    assert [p.name for p in tmp_path.iterdir()] == ["upload.png"]
    stored = path.read_bytes()
    assert stored != raw and stored == result.masked_image
    assert "40001111" not in ocr_digits(stored)


def test_unmaskable_image_is_deleted_and_asks_for_masked_copy(tmp_path):
    path = tmp_path / "upload.png"
    path.write_bytes(card(number=None))
    result = aadhaar.mask_file_in_place(path)
    assert not result.safe_to_store and result.masked_image is None
    assert result.message == "aadhaar_masked_copy_ask"
    assert list(tmp_path.iterdir()) == []
