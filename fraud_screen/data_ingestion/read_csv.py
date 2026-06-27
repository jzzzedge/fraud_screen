"""CSV file ingestion for fraud_screen."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from fraud_screen.models.schemas import DataRecord


def read_csv(filepath: str | Path) -> list[DataRecord]:
    """Read a CSV file and return a list of DataRecord objects.

    Parameters
    ----------
    filepath : str or Path
        Path to the CSV file.

    Returns
    -------
    list[DataRecord]
        Parsed records.
    """
    filepath = Path(filepath)
    if not filepath.suffix.lower() in (".csv",):
        msg = f"Expected a .csv file, got {filepath.suffix}"
        raise ValueError(msg)

    try:
        df = pd.read_csv(filepath, encoding="utf-8-sig")
    except (UnicodeDecodeError, UnicodeError):
        try:
            df = pd.read_csv(filepath, encoding="gbk")
        except (UnicodeDecodeError, UnicodeError):
            df = pd.read_csv(filepath, encoding="utf-8", errors="replace")
    return _records_from_dataframe(df, str(filepath))


def _records_from_dataframe(df: pd.DataFrame, source: str) -> list[DataRecord]:
    """Convert a DataFrame into a list of DataRecords, tolerating missing columns."""
    records: list[DataRecord] = []

    col = {c.lower(): c for c in df.columns}

    def _get(colname: str) -> str | None:
        return col.get(colname.lower())

    for _, row in df.iterrows():
        rec = DataRecord(
            paper_id=_safe_str(row, _get("paper_id")) or "",
            figure_id=_safe_str(row, _get("figure_id")) or "",
            panel_id=_safe_str(row, _get("panel_id")),
            group=_safe_str(row, _get("group")),
            x_label=_safe_str(row, _get("x_label")),
            y_value=_safe_float(row, _get("y_value")),
            error_type=_safe_str(row, _get("error_type")),
            error_value=_safe_float(row, _get("error_value")),
            sd=_safe_float(row, _get("sd")),
            sem=_safe_float(row, _get("sem")),
            n=_safe_int(row, _get("n")),
            source=source,
            precision=None,  # determined later during normalization
        )
        records.append(rec)
    return records


def _safe_str(row, colname: str | None) -> str | None:
    if colname is None:
        return None
    val = row[colname]
    if pd.isna(val):
        return None
    return str(val)


def _safe_float(row, colname: str | None) -> float | None:
    if colname is None:
        return None
    val = row[colname]
    if pd.isna(val):
        return None
    return float(val)


def _safe_int(row, colname: str | None) -> int | None:
    if colname is None:
        return None
    val = row[colname]
    if pd.isna(val):
        return None
    return int(val)