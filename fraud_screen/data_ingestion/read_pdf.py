"""PDF file ingestion orchestrator for fraud_screen."""

from __future__ import annotations

from pathlib import Path

from fraud_screen.data_ingestion.pdf_text_extractor import extract_text_by_page
from fraud_screen.data_ingestion.pdf_table_extractor import extract_tables_by_page
from fraud_screen.data_ingestion.pdf_number_extractor import (
    extract_statistical_numbers,
    detect_figure_mentions,
    detect_table_mentions,
)


def read_pdf_file(pdf_path: str | Path) -> dict:
    """Read a PDF file and return a structured extraction dict.

    Parameters
    ----------
    pdf_path : str or Path

    Returns
    -------
    dict with keys:
        pages : list[dict]  -- each page has text, tables, figure_mentions, table_mentions
        metadata : dict
        extraction_warnings : list[str]
    """
    pdf_path = Path(pdf_path)
    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError(f"Expected .pdf file, got {pdf_path.suffix}")

    # 1. Extract text
    text_pages = extract_text_by_page(pdf_path)

    # 2. Extract tables
    table_pages = extract_tables_by_page(pdf_path)
    tables_by_page: dict[int, list[dict]] = {}
    for t in table_pages:
        pn = t["page_number"]
        tables_by_page.setdefault(pn, []).append(t)

    # 3. Combine
    warnings: list[str] = []
    combined_pages: list[dict] = []

    for tp in text_pages:
        pn = tp["page_number"]
        text = tp.get("text", "")

        page_entry: dict = {
            "page_number": pn,
            "text": text,
            "has_text": tp.get("has_text", False),
            "tables": tables_by_page.get(pn, []),
            "figure_mentions": [],
            "table_mentions": [],
        }

        if not text:
            page_entry["warning"] = tp.get("warning", "")
            if page_entry["warning"]:
                warnings.append(f"Page {pn}: {page_entry['warning']}")
        else:
            # Run statistical number extraction
            stats = extract_statistical_numbers(text, page_number=pn)
            page_entry["statistical_numbers"] = stats

            # Run figure/table mention detection
            figs = detect_figure_mentions(text)
            page_entry["figure_mentions"] = figs
            tabs = detect_table_mentions(text)
            page_entry["table_mentions"] = tabs

        combined_pages.append(page_entry)

    # Collect metadata
    metadata = {
        "filename": pdf_path.name,
        "n_pages": len(combined_pages),
        "n_pages_with_text": sum(1 for p in combined_pages if p.get("has_text")),
        "n_pages_scanned": sum(1 for p in combined_pages if not p.get("has_text")),
        "n_tables_extracted": sum(len(p.get("tables", [])) for p in combined_pages),
        "n_figure_mentions": sum(len(p.get("figure_mentions", [])) for p in combined_pages),
        "n_table_mentions": sum(len(p.get("table_mentions", [])) for p in combined_pages),
        "n_statistical_numbers": sum(len(p.get("statistical_numbers", [])) for p in combined_pages),
    }

    return {
        "pages": combined_pages,
        "metadata": metadata,
        "extraction_warnings": warnings,
    }