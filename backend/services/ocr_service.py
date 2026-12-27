"""OCR helper using pytesseract with honest availability detection."""

from __future__ import annotations

import logging
from io import BytesIO

from backend.config import detect_tesseract

logger = logging.getLogger(__name__)


def is_ocr_available() -> bool:
    info = detect_tesseract()
    if not info["available"]:
        return False
    try:
        import pytesseract  # noqa: F401
        return True
    except Exception:
        return False


def ocr_image_bytes(image_bytes: bytes, lang: str = "eng") -> tuple[str, str | None]:
    """Run OCR on PNG/JPEG image bytes. Returns (text, warning_or_none)."""
    info = detect_tesseract()
    if not info["available"]:
        return "", "Tesseract OCR binary is not installed on this system. Install Tesseract to extract text from scanned pages."

    try:
        import pytesseract
        from PIL import Image

        if info["path"]:
            pytesseract.pytesseract.tesseract_cmd = info["path"]

        image = Image.open(BytesIO(image_bytes))
        text = pytesseract.image_to_string(image, lang=lang)
        return (text or "").strip(), None
    except Exception as exc:
        logger.warning("OCR failed: %s", exc)
        return "", f"OCR processing error: {exc}"
