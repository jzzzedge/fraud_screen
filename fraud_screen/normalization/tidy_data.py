"""Normalization: tidy data and infer numeric precision."""

from __future__ import annotations

from fraud_screen.models.schemas import DataRecord
from fraud_screen.normalization.precision import infer_precision


def tidy_records(records: list[DataRecord]) -> list[DataRecord]:
    """Normalize and clean records in-place.

    - Infer precision from y_value when possible.
    - Strip whitespace from string fields.
    """
    for rec in records:
        _trim_strings(rec)
        if rec.precision is None and rec.y_value is not None:
            rec.precision = infer_precision(rec.y_value)
    return records


def _trim_strings(rec: DataRecord) -> None:
    for field in ("paper_id", "figure_id", "panel_id", "group", "x_label", "error_type", "source"):
        val = getattr(rec, field, None)
        if isinstance(val, str):
            setattr(rec, field, val.strip())