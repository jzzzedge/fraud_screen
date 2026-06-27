"""Excel file ingestion for fraud_screen."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from fraud_screen.data_ingestion.read_csv import _records_from_dataframe
from fraud_screen.models.schemas import DataRecord


def read_excel(filepath: str | Path) -> list[DataRecord]:
    """Read an Excel file and return a list of DataRecord objects.

    Parameters
    ----------
    filepath : str or Path
        Path to the .xlsx or .xls file.

    Returns
    -------
    list[DataRecord]
        Parsed records.
    """
    filepath = Path(filepath)
    if filepath.suffix.lower() not in (".xlsx", ".xls"):
        msg = f"Expected .xlsx or .xls file, got {filepath.suffix}"
        raise ValueError(msg)

    df = pd.read_excel(filepath)
    return _records_from_dataframe(df, str(filepath))
