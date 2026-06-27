"""Tests for risk_score module."""

from __future__ import annotations

from fraud_screen.models.schemas import AnomalyFlag
from fraud_screen.scoring.risk_score import calculate_risk_report


def test_no_flags_low_risk():
    """No flags should yield level 0 risk."""
    report = calculate_risk_report("p001", [])
    assert report.total_score == 0
    assert report.risk_level == "no obvious anomaly detected"


def test_single_flag():
    """One 40-point flag gives moderate anomaly signal."""
    flag = AnomalyFlag(
        paper_id="p001",
        figure_id="fig1",
        detector="test",
        risk_points=40,
        severity="high",
        description="Test flag",
        recommendation="Review",
    )
    report = calculate_risk_report("p001", [flag])
    assert report.total_score == 40
    assert "moderate" in report.risk_level


def test_high_risk():
    """Flags totaling ≥70 points give very high risk."""
    flags = [
        AnomalyFlag(paper_id="p001", figure_id="fig1", detector="dup", risk_points=40, severity="critical", description="Test", recommendation=""),
        AnomalyFlag(paper_id="p001", figure_id="fig2", detector="offset", risk_points=35, severity="high", description="Test", recommendation=""),
    ]
    report = calculate_risk_report("p001", flags)
    assert report.total_score >= 70
    assert report.risk_level == "very high anomaly signal"
