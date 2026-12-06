"""Извлечение текста из PDF. Интерфейс: extract_text(path, stop_event=None) -> str | None."""

import io

try:
    import pymupdf as fitz
except ImportError:
    fitz = None

try:
    from PIL import Image
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = r"D:\Program Files\Tesseract-OCR\tesseract.exe"
    OCR_LANG = "rus+eng"
    OCR_DPI = 300
    OCR_AVAILABLE = True
except Exception:
    OCR_AVAILABLE = False


def extract_text(pdf_path, stop_event=None):
    """Текстовый слой; если пуст — OCR через Tesseract."""
    def stopped():
        return stop_event is not None and stop_event.is_set()

    if fitz is None:
        return None

    try:
        doc = fitz.open(pdf_path)
    except Exception:
        return None

    try:
        text = "\n".join(page.get_text("text") for page in doc) # type: ignore
        if text.strip():
            return text

        if not OCR_AVAILABLE or stopped():
            return None

        ocr_parts = []
        for page in doc:
            if stopped():
                return None
            try:
                pix = page.get_pixmap(dpi=OCR_DPI)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                ocr_parts.append(pytesseract.image_to_string(img, lang=OCR_LANG))
            except pytesseract.TesseractNotFoundError:
                return None
            except Exception:
                ocr_parts.append("")
        text = "\n".join(ocr_parts)
        return text if text.strip() else None
    finally:
        try:
            doc.close()
        except Exception:
            pass