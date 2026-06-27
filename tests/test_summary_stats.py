"""Tests for summary_stats detector."""

from __future__ import annotations

import math

from fraud_screen.detectors.summary_stats import (
    check_impossible_or_suspicious_sem,
    check_repeated_error_values,
    check_sem_sd_n,
)
from fraud_screen.models.schemas import DataRecord


def _make_records(paper_id: str = "p001", figure_id: str = "fig1", **overrides) -> list[DataRecord]:
    defaults = dict(paper_id=paper_id, figure_id=figure_id)
    defaults.update(overrides)
    return [DataRecord(**defaults)]


def test_sem_sd_n_consistent():
    """SEM ≈ SD / sqrt(n) should not flag."""
    sd = 2.0
    n = 10
    sem = sd / math.sqrt(n)
    records = [DataRecord(paper_id="p001", figure_id="fig1", panel_id="A", group="ctrl", y_value=5.0, sd=sd, sem=sem, n=n)]
    flags = check_sem_sd_n(records)
    assert len(flags) == 0


def test_sem_sd_n_inconsistent():
    """Inconsistent SEM/SD/n should flag."""
    records = [DataRecord(paper_id="p001", figure_id="fig1", panel_id="A", group="ctrl", y_value=5.0, sd=2.0, sem=5.0, n=10)]
    flags = check_sem_sd_n(records)
    assert len(flags) >= 1
    assert flags[0].risk_points == 25


def test_repeated_error_values():
    """All groups sharing the exact same SD should be flagged."""
    records = [
        DataRecord(paper_id="p001", figure_id="fig1", group="A", y_value=1.0, sd=0.5),
        DataRecord(paper_id="p001", figure_id="fig1", group="B", y_value=2.0, sd=0.5),
        DataRecord(paper_id="p001", figure_id="fig1", group="C", y_value=3.0, sd=0.5),
    ]
    flags = check_repeated_error_values(records)
    assert len(flags) >= 1


def test_impossible_sem():
    """SEM > SD should be flagged."""
    records = [DataRecord(paper_id="p001", figure_id="fig1", y_value=5.0, sd=1.0, sem=2.0)]
    flags = check_impossible_or_suspicious_sem(records)
    assert len(flags) >= 1
