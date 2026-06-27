"""Tests for constant_relation detector."""

from __future__ import annotations

from fraud_screen.detectors.constant_relation import (
    detect_constant_offsets,
    detect_constant_ratios,
    detect_near_perfect_linear_relationship,
)
from fraud_screen.models.schemas import DataRecord


def test_constant_offset_detected():
    """Two groups with a constant offset should be flagged."""
    records = []
    for i in range(6):
        records.append(
            DataRecord(paper_id="p001", figure_id="fig1", panel_id="A", group="ctrl", x_label=f"x{i}", y_value=float(i * 10))
        )
        records.append(
            DataRecord(paper_id="p001", figure_id="fig1", panel_id="A", group="treat", x_label=f"x{i}", y_value=float(i * 10 + 5))
        )
    flags = detect_constant_offsets(records)
    assert len(flags) >= 1
    assert flags[0].risk_points == 35


def test_constant_ratio_detected():
    """Two groups with a constant ratio should be flagged."""
    records = []
    for i in range(1, 7):
        records.append(
            DataRecord(paper_id="p001", figure_id="fig1", panel_id="A", group="ctrl", x_label=f"x{i}", y_value=float(i))
        )
        records.append(
            DataRecord(paper_id="p001", figure_id="fig1", panel_id="A", group="treat", x_label=f"x{i}", y_value=float(i * 2.5))
        )
    flags = detect_constant_ratios(records)
    assert len(flags) >= 1
    assert flags[0].risk_points == 35


def test_near_perfect_linear():
    """Two groups with a near-perfect linear relationship should be flagged."""
    records = []
    for i in range(6):
        records.append(
            DataRecord(paper_id="p001", figure_id="fig1", panel_id="A", group="ctrl", x_label=f"x{i}", y_value=float(i))
        )
        records.append(
            DataRecord(paper_id="p001", figure_id="fig1", panel_id="A", group="treat", x_label=f"x{i}", y_value=float(i * 3 + 1))
        )
    flags = detect_near_perfect_linear_relationship(records)
    assert len(flags) >= 1
    assert flags[0].risk_points == 25
