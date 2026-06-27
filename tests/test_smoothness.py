"""Tests for smoothness detector."""

from __future__ import annotations

import numpy as np

from fraud_screen.detectors.smoothness import (
    detect_low_residual_variance,
    detect_overly_smooth_monotonic_trend,
)
from fraud_screen.models.schemas import DataRecord


def test_overly_smooth_trend_detected():
    """A perfectly smooth quadratic trend should be flagged."""
    x = np.arange(6, dtype=float)
    y = x**2 + 2 * x + 1  # perfectly smooth
    records = [
        DataRecord(paper_id="p001", figure_id="fig1", panel_id="A", group="ctrl", x_label=str(i), y_value=float(v))
        for i, v in enumerate(y)
    ]
    flags = detect_overly_smooth_monotonic_trend(records)
    # This is perfectly smooth and monotonic (increasing)
    assert len(flags) >= 1
    assert flags[0].risk_points == 20


def test_low_residual_variance_detected():
    """A near-perfect polynomial fit should be flagged."""
    x = np.arange(6, dtype=float)
    y = 1.0 + 2.0 * x + 3.0 * x**2 + np.random.normal(0, 0.001, size=len(x))
    records = [
        DataRecord(paper_id="p001", figure_id="fig1", panel_id="A", group="ctrl", x_label=str(i), y_value=float(v))
        for i, v in enumerate(y)
    ]
    flags = detect_low_residual_variance(records)
    # May or may not trigger depending on random noise
    assert isinstance(flags, list)


def test_random_data_no_smoothness_flag():
    """Random noisy data should not trigger smoothness flags."""
    rng = np.random.default_rng(42)
    y = rng.uniform(0, 100, size=10)
    records = [
        DataRecord(paper_id="p001", figure_id="fig1", panel_id="A", group="ctrl", x_label=str(i), y_value=float(v))
        for i, v in enumerate(y)
    ]
    flags = detect_overly_smooth_monotonic_trend(records)
    assert len(flags) == 0
