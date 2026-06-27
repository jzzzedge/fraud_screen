"""Extract tables from PDF pages."""

from __future__ import annotations

from pathlib import Path

import pdfplumber


def extract_tables_by_page(pdf_path: str | Path) -> list[dict]:
    """Extract tables from each PDF page using pdfplumber.

    Parameters
    ----------
    pdf_path : str or Path
        Path to the PDF file.

    Returns
    -------
    list[dict]
        Each dict: page_number, table_index, raw_data (list of rows),
        extraction_method, n_rows, n_cols.
    """
    pdf_path = Path(pdf_path)
    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError(f"Expected .pdf file, got {pdf_path.suffix}")

    results: list[dict] = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page_num, page in enumerate(pdf.pages, start=1):
                tables = page.extract_tables()
                for t_idx, table in enumerate(tables):
                    rows = []
                    for row in table:
                        cleaned = [(str(cell).strip() if cell is not None else "") for cell in row]
                        rows.append(cleaned)
                    results.append(
                        {
                            "page_number": page_num,
                            "table_index": t_idx,
                            "raw_data": rows,
                            "extraction_method": "pdfplumber",
                            "n_rows": len(rows),
                            "n_cols": max((len(r) for r in rows), default=0),
                        }
                    )
    except Exception as exc:
        results.append(
            {
                "page_number": 0,
                "table_index": 0,
                "raw_data": [],
                "extraction_method": "error",
                "error": str(exc),
            }
        )
    return results
