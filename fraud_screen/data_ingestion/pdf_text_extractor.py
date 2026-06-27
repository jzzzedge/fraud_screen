"""Extract text page by page from PDF files."""

from __future__ import annotations

from pathlib import Path

import pdfplumber
import pypdf


def extract_text_by_page(pdf_path: str | Path) -> list[dict]:
    """Extract text page by page using pdfplumber, falling back to pypdf.

    Parameters
    ----------
    pdf_path : str or Path
        Path to the PDF file.

    Returns
    -------
    list[dict]
        Each dict: page_number, text, has_text, warning (if no text).
    """
    pdf_path = Path(pdf_path)
    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError(f"Expected .pdf file, got {pdf_path.suffix}")

    pages: list[dict] = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for i, page in enumerate(pdf.pages):
                text = page.extract_text() or ""
                text = text.strip()
                entry: dict = {"page_number": i + 1, "text": text, "has_text": bool(text)}
                if not text:
                    entry["warning"] = (
                        "Page appears to be scanned or image-based. "
                        "OCR/manual extraction may be required."
                    )
                pages.append(entry)
    except Exception:
        # Fallback to pypdf
        with open(pdf_path, "rb") as fh:
            reader = pypdf.PdfReader(fh)
            for i in range(len(reader.pages)):
                page = reader.pages[i]
                text = page.extract_text() or ""
                text = text.strip()
                entry: dict = {"page_number": i + 1, "text": text, "has_text": bool(text)}
                if not text:
                    entry["warning"] = (
                        "Page appears to be scanned or image-based. "
                        "OCR/manual extraction may be required."
                    )
                pages.append(entry)
    return pages
