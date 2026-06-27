"""
Pydantic models for DataRecord, AnomalyFlag, and RiskReport.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class DataRecord(BaseModel):
    """A single numerical data point extracted from a figure or table."""

    paper_id: str = ""
    figure_id: str = ""
    panel_id: str | None = None
    group: str | None = None
    x_label: str | None = None
    y_value: float | None = None
    error_type: str | None = None
    error_value: float | None = None
    sd: float | None = None
    sem: float | None = None
    n: int | None = None
    source: str | None = None
    precision: int | None = None


class AnomalyFlag(BaseModel):
    """A single flagged anomaly with evidence and a recommendation."""

    paper_id: str
    figure_id: str
    panel_id: str | None = None
    detector: str
    risk_points: int
    severity: str
    description: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    recommendation: str = ""


class RiskReport(BaseModel):
    """Aggregated risk report for one paper."""

    paper_id: str
    total_score: int = 0
    risk_level: str = "no obvious anomaly detected"
    flags: list[AnomalyFlag] = Field(default_factory=list)
