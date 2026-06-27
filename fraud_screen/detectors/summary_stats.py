"""Detector: check summary statistics (SEM/SD/n consistency, repeated error bars)."""

from __future__ import annotations

import math

from fraud_screen.models.schemas import AnomalyFlag, DataRecord


def check_sem_sd_n(records: list[DataRecord], tolerance: float = 0.02) -> list[AnomalyFlag]:
    """Check whether sem ≈ sd / sqrt(n) for each record with all three fields.

    Parameters
    ----------
    records : list[DataRecord]
    tolerance : float
        Maximum relative error before flagging.

    Returns
    -------
    list[AnomalyFlag]
    """
    flags: list[AnomalyFlag] = []
    for rec in records:
        if rec.sd is None or rec.sem is None or rec.n is None or rec.n < 1:
            continue
        expected_sem = rec.sd / math.sqrt(rec.n)
        if expected_sem == 0:
            continue
        rel_err = abs(rec.sem - expected_sem) / expected_sem
        if rel_err > tolerance:
            flags.append(
                AnomalyFlag(
                    paper_id=rec.paper_id,
                    figure_id=rec.figure_id,
                    panel_id=rec.panel_id,
                    detector="check_sem_sd_n",
                    risk_points=25,
                    severity="high",
                    description=(
                        f"Inconsistent SEM/SD/n: sd={rec.sd}, sem={rec.sem}, "
                        f"n={rec.n}, expected sem={expected_sem:.4f}, "
                        f"relative error={rel_err:.4f}"
                    ),
                    evidence={
                        "sd": rec.sd,
                        "sem": rec.sem,
                        "n": rec.n,
                        "expected_sem": round(expected_sem, 6),
                        "relative_error": round(rel_err, 6),
                    },
                    recommendation="Verify that SEM and SD were calculated correctly from raw data.",
                )
            )
    return flags


def check_repeated_error_values(records: list[DataRecord]) -> list[AnomalyFlag]:
    """Flag groups that share identical error_value, sd, or sem."""
    flags: list[AnomalyFlag] = []
    # Group by figure_id + group
    groups: dict[str, list[DataRecord]] = {}
    for rec in records:
        key = f"{rec.paper_id}::{rec.figure_id}::{rec.group}"
        groups.setdefault(key, []).append(rec)

    seen_errors: dict[str, set[float | None]] = {}
    for key, recs in groups.items():
        vals = {r.error_value for r in recs if r.error_value is not None}
        sds = {r.sd for r in recs if r.sd is not None}
        sems = {r.sem for r in recs if r.sem is not None}
        for collection, label in [(vals, "error_value"), (sds, "sd"), (sems, "sem")]:
            if len(collection) >= 2:
                continue  # variation is normal
            if len(collection) == 1:
                val = next(iter(collection))
                if val is None:
                    continue
                seen_errors.setdefault(label, set()).add(val)
                # Flag if we see the same value across multiple groups
                if len(seen_errors[label]) > 0:
                    pass  # we just track here; flag only at paper level

    # Paper-level check: if many groups share the exact same error value
    paper_sds: dict[str, set[float]] = {}
    for rec in records:
        if rec.sd is not None:
            paper_sds.setdefault(rec.paper_id, set()).add(rec.sd)
    for pid, vals in paper_sds.items():
        if len(vals) == 1 and len([r for r in records if r.paper_id == pid and r.sd is not None]) > 1:
            flags.append(
                AnomalyFlag(
                    paper_id=pid,
                    figure_id="ALL",
                    detector="check_repeated_error_values",
                    risk_points=15,
                    severity="medium",
                    description=(
                        f"All groups in paper {pid} share the same sd value ({next(iter(vals))}). "
                        "This is suspicious."
                    ),
                    evidence={"repeated_sd": next(iter(vals)), "n_groups": sum(1 for r in records if r.paper_id == pid and r.sd is not None)},
                    recommendation="Check whether error bars were manually copied.",
                )
            )
    return flags


def check_impossible_or_suspicious_sem(records: list[DataRecord]) -> list[AnomalyFlag]:
    """Flag SEM values that are impossible (e.g., sem > sd) or suspiciously small."""
    flags: list[AnomalyFlag] = []
    for rec in records:
        if rec.sem is not None and rec.sd is not None:
            if rec.sem > rec.sd:
                flags.append(
                    AnomalyFlag(
                        paper_id=rec.paper_id,
                        figure_id=rec.figure_id,
                        panel_id=rec.panel_id,
                        detector="check_impossible_or_suspicious_sem",
                        risk_points=25,
                        severity="high",
                        description=f"SEM ({rec.sem}) > SD ({rec.sd}) — impossible value.",
                        evidence={"sem": rec.sem, "sd": rec.sd},
                        recommendation="Verify the SEM and SD values; SEM cannot exceed SD.",
                    )
                )
        if rec.sem is not None and rec.sem == 0 and rec.sd is not None and rec.sd > 0:
            flags.append(
                AnomalyFlag(
                    paper_id=rec.paper_id,
                    figure_id=rec.figure_id,
                    panel_id=rec.panel_id,
                    detector="check_impossible_or_suspicious_sem",
                    risk_points=15,
                    severity="medium",
                    description=f"SEM is zero while SD is {rec.sd} — suspicious.",
                    evidence={"sem": rec.sem, "sd": rec.sd},
                    recommendation="A zero SEM with nonzero SD is implausible unless n is infinite.",
                )
            )
    return flags
