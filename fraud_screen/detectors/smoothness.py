"""Detector: overly smooth trends and low residual variance."""

from __future__ import annotations

from collections import defaultdict

import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score

from fraud_screen.models.schemas import AnomalyFlag, DataRecord


def _group_sorted_vectors(
    records: list[DataRecord],
) -> dict[str, dict[str, np.ndarray]]:
    """Group y_values by figure/panel/group, sorted by x_label when possible.

    Returns outer key: paper_id::figure_id::panel_id, inner key: group, value: y array.
    """
    raw: dict[str, dict[str, list[tuple[float, float]]]] = defaultdict(lambda: defaultdict(list))
    for rec in records:
        if rec.y_value is None:
            continue
        fig_key = f"{rec.paper_id}::{rec.figure_id}::{rec.panel_id or ''}"
        try:
            x = float(rec.x_label) if rec.x_label is not None else float(len(raw[fig_key][rec.group or ""]))
        except (ValueError, TypeError):
            x = float(len(raw[fig_key][rec.group or ""]))
        raw[fig_key][rec.group or ""].append((x, rec.y_value))

    result: dict[str, dict[str, np.ndarray]] = {}
    for fig_key, groups in raw.items():
        inner: dict[str, np.ndarray] = {}
        for grp, pairs in groups.items():
            pairs.sort(key=lambda p: p[0])
            inner[grp] = np.array([p[1] for p in pairs])
        result[fig_key] = inner
    return result


def detect_overly_smooth_monotonic_trend(
    records: list[DataRecord],
    min_points: int = 5,
) -> list[AnomalyFlag]:
    """Detect unusually smooth monotonic (always increasing or decreasing) trends."""
    flags: list[AnomalyFlag] = []
    grouped = _group_sorted_vectors(records)

    for fig_key, groups in grouped.items():
        paper_id, figure_id, panel_id = fig_key.split("::", 2)
        for grp, vals in groups.items():
            if len(vals) < min_points:
                continue
            diffs = np.diff(vals)
            all_increasing = np.all(diffs >= 0) and np.any(diffs > 0)
            all_decreasing = np.all(diffs <= 0) and np.any(diffs < 0)
            if not (all_increasing or all_decreasing):
                continue
            direction = "increasing" if all_increasing else "decreasing"

            # Fit linear and 2nd-order polynomial
            x = np.arange(len(vals), dtype=float)
            # Linear
            lr = LinearRegression().fit(x.reshape(-1, 1), vals)
            r2_linear = float(r2_score(vals, lr.predict(x.reshape(-1, 1))))
            # Poly degree 2
            coeffs = np.polyfit(x, vals, 2)
            pred = np.polyval(coeffs, x)
            r2_poly = float(r2_score(vals, pred))
            residuals = vals - pred
            residual_sd = float(np.std(residuals, ddof=1)) if len(residuals) > 1 else 0.0

            if r2_poly > 0.995:
                flags.append(
                    AnomalyFlag(
                        paper_id=paper_id,
                        figure_id=figure_id,
                        panel_id=panel_id or None,
                        detector="detect_overly_smooth_monotonic_trend",
                        risk_points=20,
                        severity="medium",
                        description=(
                            f"Unusually smooth {direction} monotonic trend in group '{grp}'. "
                            f"R?(poly)={r2_poly:.4f}, residual_sd={residual_sd:.6f}"
                        ),
                        evidence={
                            "group": grp,
                            "n_points": len(vals),
                            "r2_linear": round(r2_linear, 6),
                            "r2_poly": round(r2_poly, 6),
                            "residual_sd": round(residual_sd, 6),
                            "monotonic_direction": direction,
                            "values": [round(float(v), 6) for v in vals],
                        },
                        recommendation=(
                            "Check whether the trend is a known theoretical curve or "
                            "was artificially generated."
                        ),
                    )
                )
    return flags


def detect_repeated_error_bars(
    records: list[DataRecord],
    min_points: int = 4,
) -> list[AnomalyFlag]:
    """Re-export from summary_stats for convenience."""
    from fraud_screen.detectors.summary_stats import check_repeated_error_values

    return check_repeated_error_values(records)


def detect_low_residual_variance(
    records: list[DataRecord],
    min_points: int = 5,
    r2_threshold: float = 0.995,
) -> list[AnomalyFlag]:
    """Detect groups that fit a 2nd-order polynomial with extremely low residual variance."""
    flags: list[AnomalyFlag] = []
    grouped = _group_sorted_vectors(records)

    for fig_key, groups in grouped.items():
        paper_id, figure_id, panel_id = fig_key.split("::", 2)
        for grp, vals in groups.items():
            if len(vals) < min_points:
                continue
            x = np.arange(len(vals), dtype=float)
            coeffs = np.polyfit(x, vals, 2)
            pred = np.polyval(coeffs, x)
            r2 = float(r2_score(vals, pred))
            residuals = vals - pred
            residual_sd = float(np.std(residuals, ddof=1)) if len(residuals) > 1 else 0.0

            if r2 >= r2_threshold and residual_sd < 0.01:
                flags.append(
                    AnomalyFlag(
                        paper_id=paper_id,
                        figure_id=figure_id,
                        panel_id=panel_id or None,
                        detector="detect_low_residual_variance",
                        risk_points=20,
                        severity="medium",
                        description=(
                            f"Extremely low residual variance in group '{grp}'. "
                            f"R?={r2:.6f}, residual_sd={residual_sd:.6f}"
                        ),
                        evidence={
                            "group": grp,
                            "n_points": len(vals),
                            "r2": round(r2, 6),
                            "residual_sd": round(residual_sd, 6),
                            "values": [round(float(v), 6) for v in vals],
                        },
                        recommendation=(
                            "Check whether the observed values are measurements or "
                            "were generated from a fitted model."
                        ),
                    )
                )
    return flags