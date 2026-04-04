"""
PDF text extraction for optional slide context.
Uses PyMuPDF (fitz) — fast, accurate, handles multi-column layouts well.

Install: pip install pymupdf
"""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

MAX_PDF_CHARS = 80_000  # ~20k tokens — enough for a full slide deck


def extract_pdf_text(pdf_path: str | Path) -> str:
    """
    Extract all text from a PDF file.
    Returns plain text with page separators.
    Truncates at MAX_PDF_CHARS to avoid blowing the LLM context window.
    """
    try:
        import fitz  # PyMuPDF
    except ImportError:
        raise RuntimeError(
            "PyMuPDF is not installed. Run: pip install pymupdf"
        )

    doc = fitz.open(str(pdf_path))
    pages: list[str] = []

    for i, page in enumerate(doc, start=1):
        text = page.get_text("text").strip()
        if text:
            pages.append(f"[Page {i}]\n{text}")

    doc.close()
    full_text = "\n\n".join(pages)

    if len(full_text) > MAX_PDF_CHARS:
        logger.warning(
            "PDF text truncated from %d to %d chars to fit LLM context.",
            len(full_text), MAX_PDF_CHARS,
        )
        full_text = full_text[:MAX_PDF_CHARS] + "\n\n[... PDF truncated ...]"

    logger.info("Extracted %d chars from %d PDF pages.", len(full_text), len(pages))
    return full_text
