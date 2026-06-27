"""Enhanced column type integration for Nature Excel records."""

from __future__ import annotations

import re
from pathlib import Path

from fraud_screen.normalization.column_types import classify_column


def annotate_extractions_with_column_types(
    extractions: list[dict],
    file_name: str,
    sheet_name: str,
) -> list[dict]:
    """Add column_type and confidence to each extraction based on column headers."""
    for ext in extractions:
        raw_header = ext.get("raw_header", "")
        ctype, conf = classify_column(raw_header) if raw_header else ("unknown", 0.1)
        ext["column_type"] = ctype
        ext["column_type_confidence"] = conf
    return extractions


def get_figure_id_from_filename(filename: str) -> str:
    """Extract figure ID from a Source Data filename, handling variations."""
    name = Path(filename).stem
    patterns = [
        (r"Source[-_\s]?Data[-_\s]?Extended[-_\s]?Data[-_\s]?Fig\.?[-_\s]*(\d+[a-zA-Z]?)", True),
        (r"Extended[-_\s]?Data[-_\s]?Fig\.?[-_\s]*(\d+[a-zA-Z]?)", True),
        (r"ED[-_\s]?Fig\.?[-_\s]*(\d+[a-zA-Z]?)", True),
        (r"Source[-_\s]?Data[-_\s]?Fig\.?[-_\s]*(\d+[a-zA-Z]?)", False),
        (r"Fig\.?[-_\s]*(\d+[a-zA-Z]?)", False),
        (r"Supplementary[-_\s]?Tables", None),
    ]
    for pat, is_extended in patterns:
        m = re.search(pat, name, re.IGNORECASE)
        if m:
            if is_extended is None:
                return "Supplementary Tables"
            num = m.group(1)
            if is_extended:
                return f"Extended Data Fig. {num}"
            return f"Fig. {num}"
    return name
