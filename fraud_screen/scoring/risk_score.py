"""Risk scoring: aggregate anomaly flags into a RiskReport."""

from __future__ import annotations

from fraud_screen.models.schemas import AnomalyFlag, RiskReport


RISK_LEVELS = [
    (10, "no obvious anomaly detected"),
    (30, "low anomaly signal"),
    (50, "moderate anomaly signal"),
    (70, "high anomaly signal"),
    (float("inf"), "very high anomaly signal"),
]


def _risk_level(score: int) -> str:
    for threshold, label in RISK_LEVELS:
        if score < threshold:
            return label
    return "very high anomaly signal"


def calculate_risk_report(paper_id: str, flags: list[AnomalyFlag]) -> RiskReport:
    """Aggregate anomaly flags into a single risk report.

    Parameters
    ----------
    paper_id : str
    flags : list[AnomalyFlag]

    Returns
    -------
    RiskReport
    """
    total_score = sum(f.risk_points for f in flags)
    # V1.1.14: cap overall risk when only weak evidence flags are present
    if _has_only_weak_flags(flags):
        total_score = min(total_score, 20)
    level = _risk_level(total_score)
    return RiskReport(
        paper_id=paper_id,
        total_score=total_score,
        risk_level=level,
        flags=flags,
    )
def _has_only_weak_flags(flags: list[AnomalyFlag]) -> bool:
    """Return True if all flags have evidence_strength == 'weak'."""
    if not flags:
        return False
    for flag in flags:
        ev = flag.evidence if isinstance(flag.evidence, dict) else {}
        if ev.get("evidence_strength") != "weak":
            return False
    return True
