"""In-process readers for Aadhaar images: QR decoding (zxing-cpp) and OCR (RapidOCR, ONNX).

Both run inside this process with models shipped in the installed packages, so an unmasked
Aadhaar image never reaches an outside service. Engines load lazily, once per process.
"""

from __future__ import annotations

import io
from functools import lru_cache
from typing import Sequence

from app.documents.aadhaar import Box

QR_MARGIN_PX = 8  # paint a little past the finder patterns so no module survives masking


def _array(image: bytes):
    import numpy as np
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(image)) as src:
        return np.array(ImageOps.exif_transpose(src).convert("RGB"))


def _bounds(points) -> Box:
    xs = [int(p[0]) for p in points]
    ys = [int(p[1]) for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def read_qr_codes(image: bytes) -> list[tuple[str, Box]]:
    """Every QR code in the image: (decoded text, bounding box)."""
    import zxingcpp

    out = []
    for code in zxingcpp.read_barcodes(_array(image), formats=zxingcpp.BarcodeFormat.QRCode):
        p = code.position
        corners = [(p.top_left.x, p.top_left.y), (p.top_right.x, p.top_right.y),
                   (p.bottom_right.x, p.bottom_right.y), (p.bottom_left.x, p.bottom_left.y)]
        left, top, right, bottom = _bounds(corners)
        out.append((code.text, (left - QR_MARGIN_PX, top - QR_MARGIN_PX,
                                right + QR_MARGIN_PX, bottom + QR_MARGIN_PX)))
    return out


@lru_cache(maxsize=1)
def _ocr_engine():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR()


def ocr_words(image: bytes) -> list[tuple[str, Box]]:
    """Text boxes found by local OCR, as (text, bounding box)."""
    result, _ = _ocr_engine()(_array(image))
    return [(text, _bounds(box)) for box, text, _score in (result or [])]


class LocalAadhaarLocator:
    """The production Locator for app.documents.aadhaar.mask_image."""

    def words(self, image: bytes) -> Sequence[tuple[str, Box]]:
        return ocr_words(image)

    def qr_boxes(self, image: bytes) -> Sequence[Box]:
        return [box for _, box in read_qr_codes(image)]
