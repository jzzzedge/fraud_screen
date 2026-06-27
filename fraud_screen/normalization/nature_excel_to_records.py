"""Convert Nature Source Data extractions into consolidated records."""

from __future__ import annotations

import re
from pathlib import Path

from fraud_screen.models.schemas import DataRecord


def infer_figure_id_from_filename(filename: str) -> str:
    """Extract figure ID from a Nature Source Data filename."""
    name = Path(filename).stem
    patterns = [
        (r"Source Data Extended Data Fig\.?\s*(\d+[a-zA-Z]?)", True),
        (r"Source Data Fig\.?\s*(\d+[a-zA-Z]?)", False),
        (r"Supplementary Tables", None),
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


def convert_nature_extractions(extractions: list[dict], paper_id: str) -> list[DataRecord]:
    """Convert Nature Source Data extractions to DataRecord objects.

    Also returns metadata about the conversion process.
    """
    records: list[DataRecord] = []
    records_by_source: dict[str, list[DataRecord]] = {}

    for ext in extractions:
        rec = DataRecord(
            paper_id=paper_id,
            figure_id=ext.get("figure_id") or ext.get("file_name", ""),
            panel_id=ext.get("panel_id"),
            group=ext.get("group"),
            x_label=ext.get("x_label"),
            y_value=ext.get("y_value"),
            error_type=ext.get("error_type"),
            error_value=ext.get("error_value"),
            sd=ext.get("sd"),
            sem=ext.get("sem"),
            n=ext.get("n"),
            source=f"NatureSourceData_{ext.get('file_name', '')}_{ext.get('sheet_name', '')}",
        )
        records.append(rec)

        src_key = ext.get("file_name", "unknown")
        records_by_source.setdefault(src_key, []).append(rec)

    return records


def build_extraction_csv(records: list[DataRecord], extractions: list[dict], output_path: str | Path) -> None:
    """Write all extracted records to a standardized CSV."""
    import csv as csvmod

    with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
        fieldnames = [
            "paper_id", "raw_file_name", "sheet_name", "figure_id", "panel_id",
            "group", "x_label", "y_value", "error_type", "error_value",
            "sd", "sem", "n", "p_value", "source", "cell_range", "extraction_confidence", "notes",
        ]
        writer = csvmod.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for ext in extractions:
            row = {
                "paper_id": "unknown_paper",
                "raw_file_name": ext.get("file_name", ""),
                "sheet_name": ext.get("sheet_name", ""),
                "figure_id": ext.get("figure_id", ""),
                "panel_id": ext.get("panel_id", ""),
                "group": ext.get("group", ""),
                "x_label": ext.get("x_label", ""),
                "y_value": ext.get("y_value"),
                "error_type": ext.get("error_type", ""),
                "error_value": ext.get("error_value"),
                "sd": ext.get("sd"),
                "sem": ext.get("sem"),
                "n": ext.get("n"),
                "p_value": ext.get("p_value"),
                "source": f"NatureSourceData_{ext.get('file_name', '')}",
                "cell_range": ext.get("cell_range", ""),
                "extraction_confidence": ext.get("extraction_confidence", 0),
                "notes": ext.get("notes", ""),
            }
            writer.writerow(row)