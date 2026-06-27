"""Tests for duplicate_vector detector."""

from __future__ import annotations

from fraud_screen.detectors.duplicate_vector import (
    detect_exact_duplicate_vectors,
    detect_rounded_duplicate_vectors,
    detect_similar_zscore_patterns,
)
from fraud_screen.models.schemas import DataRecord


def test_exact_duplicate_detected():
    """Two groups with identical vectors should be flagged as exact duplicates."""
    records = []
    base = [1.0, 2.0, 3.0, 4.0, 5.0]
    for i, val in enumerate(base):
        records.append(
            DataRecord(paper_id="p001", figure_id="fig1", panel_id="A", group="ctrl", x_label=f"x{i}", y_value=val)
        )
        records.append(
            DataRecord(paper_id="p001", figure_id="fig1", panel_id="A", group="treat", x_label=f"x{i}", y_value=val)
        )
    flags = detect_exact_duplicate_vectors(records)
    assert len(flags) >= 1
    assert flags[0].risk_points == 40


def test_rounded_duplicate_detected():
    """Two groups with vectors identical after rounding should be flagged."""
    records = []
    base = [1.0001, 2.0002, 3.0003, 4.0004, 5.0005]
    for i, val in enumerate(base):
        records.append(
            DataRecord(paper_id="p001", figure_id="fig1", panel_id="A", group="ctrl", x_label=f"x{i}", y_value=val)
        )
        records.append(
            DataRecord(paper_id="p001", figure_id="fig1", panel_id="A", group="treat", x_label=f"x{i}", y_value=val + 0.0009)
        )
    flags = detect_rounded_duplicate_vectors(records, decimals=2)
    assert len(flags) >= 1
    assert flags[0].risk_points == 30


def test_similar_zscore_pattern():
    """Two groups with highly correlated z-score patterns should be flagged."""
    records = []
    base = [10.0, 20.0, 30.0, 40.0, 50.0]
    for i, val in enumerate(base):
        records.append(
            DataRecord(paper_id="p001", figure_id="fig1", panel_id="A", group="ctrl", x_label=f"x{i}", y_value=val)
        )
        records.append(
            DataRecord(paper_id="p001", figure_id="fig1", panel_id="A", group="treat", x_label=f"x{i}", y_value=val * 100 + 50)
        )
    flags = detect_similar_zscore_patterns(records)
    assert len(flags) >= 1
    assert flags[0].risk_points == 25
