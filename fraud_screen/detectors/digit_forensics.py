"""Detector: digit forensics — terminal digit and Benford analysis."""

from __future__ import annotations

import math
from collections import Counter

import numpy as np
from scipy.stats import chi2

from fraud_screen.models.schemas import AnomalyFlag, DataRecord

# Minimum sample size for terminal digit anomaly detection.
# Small samples (< 50) can produce spurious chi-square results.
MIN_TERMINAL_DIGIT_N = 50


def extract_terminal_digits(values: list[float], decimals: int | None = None) -> list[int]:
    """Extract the last non-zero digit (or specified decimal) from each value.

    Parameters
    ----------
    values : list[float]
    decimals : int or None
        If None, extract the last non-zero decimal digit.

    Returns
    -------
    list[int]
    """
    digits: list[int] = []
    for v in values:
        if decimals is not None:
            s = f"{v:.{decimals}f}"
        else:
            s = f"{v:.10f}".rstrip("0")
        # Find the last digit
        s = s.rstrip("0")
        if "." in s:
            last_digit = s[-1]
            if last_digit.isdigit():
                digits.append(int(last_digit))
        else:
            # Integer
            s_digit = s.rstrip("0")
            if s_digit:
                digits.append(int(s_digit[-1]))
    return digits


def _gather_values(records: list[DataRecord]) -> list[float]:
    """Gather all y_value, error_value, sd, sem values."""
    vals: list[float] = []
    for rec in records:
        if rec.y_value is not None:
            vals.append(rec.y_value)
        if rec.error_value is not None:
            vals.append(rec.error_value)
        if rec.sd is not None:
            vals.append(rec.sd)
        if rec.sem is not None:
            vals.append(rec.sem)
    return vals


def check_terminal_digit_uniformity(
    records: list[DataRecord],
    min_values: int = 50,
) -> list[AnomalyFlag]:
    """Chi-square test for uniform distribution of terminal digits 0-9."""
    flags: list[AnomalyFlag] = []
    values = _gather_values(records)
    if len(values) < min_values:
        # Sample too small — skip terminal digit check (V1.1.14 false positive control)
        return flags

    digits = extract_terminal_digits(values)
    if len(digits) < min_values:
        # Insufficient digits extracted — skip
        return flags

    counter = Counter(digits)
    observed = np.array([counter.get(d, 0) for d in range(10)], dtype=float)
    expected = np.full(10, len(digits) / 10.0)

    # Chi-square statistic
    chi_sq = float(np.sum((observed - expected) ** 2 / expected))
    p_value = 1.0 - chi2.cdf(chi_sq, 9)

    max_digit = int(np.argmax(observed))
    max_share = float(np.max(observed) / len(digits))
    zero_five_share = float((counter.get(0, 0) + counter.get(5, 0)) / len(digits))

    severity = "low"
    points = 0
    reasons: list[str] = []
    if p_value < 0.01:
        reasons.append(f"chi-square p={p_value:.4f} < 0.01")
        points = 15
        severity = "medium"
    if max_share > 0.35:
        reasons.append(f"digit {max_digit} appears {max_share:.1%} of the time")
        points = max(points, 15)
        severity = "medium"
    if zero_five_share > 0.45:
        reasons.append(f"digits 0 and 5 together appear {zero_five_share:.1%} of the time")
        points = max(points, 15)
        severity = "medium"

    if points > 0:
        # Use first record's paper_id
        pid = records[0].paper_id if records else ""
        entropy = float(-sum((c / len(digits)) * math.log(c / len(digits)) for c in counter.values() if c > 0))
        flags.append(
            AnomalyFlag(
                paper_id=pid,
                figure_id="ALL",
                detector="check_terminal_digit_uniformity",
                risk_points=points,
                severity=severity,
                description="Terminal digit distribution deviates from uniform: " + "; ".join(reasons),
                evidence={
                    "digit_counts": {str(k): v for k, v in sorted(counter.items())},
                    "chi_square_p": round(p_value, 6),
                    "entropy": round(entropy, 6),
                    "max_digit": max_digit,
                    "max_digit_share": round(max_share, 6),
                    "evidence_strength": "weak",
                    "priority": "P3",
                    "review_message": "数字尾数分布异常属于弱证据筛查信号，建议作为背景观察，不能单独解释为数据问题。",
                },
                recommendation="Check whether terminal digits were intentionally chosen or rounded.",
            )
        )
    return flags


def check_digit_preference(
    records: list[DataRecord],
    min_values: int = 50,
) -> list[AnomalyFlag]:
    """Check for unusual preference for specific terminal digits (e.g., 0, 5)."""
    flags: list[AnomalyFlag] = []
    values = _gather_values(records)
    if len(values) < min_values:
        # Sample too small — skip digit preference check (V1.1.14 false positive control)
        return flags

    digits = extract_terminal_digits(values)
    if len(digits) < min_values:
        # Insufficient digits extracted — skip
        return flags

    counter = Counter(digits)
    preferred = [0, 5]
    preferred_share = sum(counter.get(d, 0) for d in preferred) / len(digits)
    if preferred_share > 0.45:
        pid = records[0].paper_id if records else ""
        flags.append(
            AnomalyFlag(
                paper_id=pid,
                figure_id="ALL",
                detector="check_digit_preference",
                risk_points=15,
                severity="medium",
                description=(
                    f"Terminal digits 0 and 5 together appear {preferred_share:.1%} of the time, "
                    "suggesting rounding preference."
                ),
                evidence={
                    "digit_0_count": counter.get(0, 0),
                    "digit_5_count": counter.get(5, 0),
                    "total_digits": len(digits),
                    "preferred_share": round(preferred_share, 6),
                    "evidence_strength": "weak",
                    "priority": "P3",
                    "review_message": "数字尾数分布异常属于弱证据筛查信号，建议作为背景观察，不能单独解释为数据问题。",
                },
                recommendation="Check whether values were rounded or estimated.",
            )
        )
    return flags


def check_benford_first_digit(
    records: list[DataRecord],
    min_values: int = 30,
) -> list[AnomalyFlag]:
    """Check first-digit distribution against Benford's Law for values spanning ≥2 orders of magnitude."""
    flags: list[AnomalyFlag] = []
    values = _gather_values(records)
    # Only positive values
    pos_values = [v for v in values if v > 0]
    if len(pos_values) < min_values:
        return flags

    log10_vals = [math.log10(v) for v in pos_values]
    magnitude_range = max(log10_vals) - min(log10_vals)
    if magnitude_range < 2.0:
        return flags  # Need at least 2 orders of magnitude

    first_digits = [int(str(v)[0]) for v in pos_values]
    counter = Counter(first_digits)

    # Expected Benford probabilities for digits 1-9
    expected_probs = {d: math.log10(1 + 1 / d) for d in range(1, 10)}
    total = len(first_digits)
    observed = np.array([counter.get(d, 0) for d in range(1, 10)], dtype=float)
    expected = np.array([expected_probs[d] * total for d in range(1, 10)])

    chi_sq = float(np.sum((observed - expected) ** 2 / expected))
    p_value = 1.0 - chi2.cdf(chi_sq, 8)

    if p_value < 0.01:
        pid = records[0].paper_id if records else ""
        flags.append(
            AnomalyFlag(
                paper_id=pid,
                figure_id="ALL",
                detector="check_benford_first_digit",
                risk_points=15,
                severity="medium",
                description=(
                    f"First-digit distribution deviates from Benford's Law "
                    f"(p={p_value:.4f}, n={total}, magnitude_range={magnitude_range:.1f})"
                ),
                evidence={
                    "digit_counts": {str(k): v for k, v in sorted(counter.items())},
                    "expected_benford": {str(k): round(expected_probs[k], 4) for k in range(1, 10)},
                    "chi_square_p": round(p_value, 6),
                    "n_values": total,
                    "magnitude_range": round(magnitude_range, 2),
                },
                recommendation="Check whether data deviate from natural numerical distributions.",
            )
        )
    return flags
