"""Convert PDF extractions into DataRecord objects."""

from __future__ import annotations

from fraud_screen.models.schemas import DataRecord


def convert_pdf_extractions_to_records(
    pdf_extraction: dict, paper_id: str
) -> list[DataRecord]:
    """Convert confidently extracted table/text numbers into DataRecord objects.

    Parameters
    ----------
    pdf_extraction : dict
        Output from read_pdf_file().
    paper_id : str

    Returns
    -------
    list[DataRecord]
        Records with source='pdf_table' or source='pdf_text'.
        Unknown figure_id/panel_id/group are left as None.
    """
    records: list[DataRecord] = []

    for page in pdf_extraction.get("pages", []):
        page_num = page["page_number"]

        # From tables
        for t in page.get("tables", []):
            raw = t.get("raw_data", [])
            if not raw or len(raw) < 2:
                continue
            header = raw[0]
            for row in raw[1:]:
                _try_table_row(row, header, paper_id, page_num, records)

        # From statistical numbers in text
        for stat in page.get("statistical_numbers", []):
            _try_stat_to_record(stat, paper_id, page_num, records)

    return records


def _try_table_row(
    row: list[str],
    header: list[str],
    paper_id: str,
    page_num: int,
    records: list[DataRecord],
) -> None:
    """Attempt to convert one table row into a DataRecord."""
    if not row:
        return
    rec = DataRecord(
        paper_id=paper_id,
        source=f"pdf_table_p{page_num}",
    )
    numeric_val: float | None = None
    for col_idx, cell in enumerate(row):
        cell = cell.strip()
        if not cell:
            continue
        col_name = header[col_idx].strip().lower() if col_idx < len(header) else ""
        val = _parse_number(cell)
        if val is not None:
            if "sd" in col_name or "sem" in col_name or "error" in col_name:
                rec.error_value = val
                rec.error_type = "sd" if "sd" in col_name else "sem" if "sem" in col_name else None
            elif col_name == "n" or col_name.startswith("n("):
                rec.n = int(val)
            elif numeric_val is None:
                numeric_val = val
                rec.y_value = val
        else:
            if any(k in col_name for k in ("group", "condition", "treatment")):
                rec.group = cell
            elif any(k in col_name for k in ("label", "x", "time", "concentration")):
                rec.x_label = cell
            elif rec.group is None and rec.x_label is None:
                rec.group = cell
    if rec.y_value is not None:
        records.append(rec)


def _try_stat_to_record(
    stat: dict, paper_id: str, page_num: int, records: list[DataRecord]
) -> None:
    """Convert a statistical number extraction into a DataRecord."""
    vt = stat.get("value_type", "")
    if vt in ("mean_sd", "mean_sem"):
        rec = DataRecord(
            paper_id=paper_id,
            y_value=stat.get("value"),
            error_value=stat.get("error_value"),
            error_type=stat.get("error_type"),
            n=stat.get("n"),
            source=f"pdf_text_p{page_num}",
        )
        records.append(rec)
    elif vt == "n_value":
        rec = DataRecord(
            paper_id=paper_id,
            n=stat.get("value"),
            source=f"pdf_text_p{page_num}",
        )
        records.append(rec)


def _parse_number(s: str) -> float | None:
    """Try to parse a number from a string, handling common delimiters."""
    s = s.strip().replace(",", "").replace("\u2212", "-").replace("\uff0d", "-")
    try:
        return float(s)
    except ValueError:
        return None