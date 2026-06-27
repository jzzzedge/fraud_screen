"""Detector: constant offsets, constant ratios, and near-perfect linear relations."""

from __future__ import annotations

import itertools
from collections import defaultdict

import numpy as np

from fraud_screen.models.schemas import AnomalyFlag, DataRecord


def _fig_key(rec: DataRecord) -> str:
    return f"{rec.paper_id}::{rec.figure_id}::{rec.panel_id or ''}"


def _make_vector_id(fig_key: str, group: str) -> str:
    parts = fig_key.split("::")
    return f"paper={parts[0]},fig={parts[1]},panel={parts[2]},group={group}"


def _group_records(records: list[DataRecord]) -> dict[str, dict[str, list[DataRecord]]]:
    grouped: dict[str, dict[str, list[DataRecord]]] = defaultdict(lambda: defaultdict(list))
    for rec in records:
        if rec.y_value is None:
            continue
        grouped[_fig_key(rec)][rec.group or ""].append(rec)
    return grouped


def _has_unique_nonempty_x(recs: list[DataRecord]) -> bool:
    xs = [r.x_label for r in recs]
    return bool(xs) and all(x not in (None, "") for x in xs) and len(set(xs)) == len(xs)


def _aligned_arrays(a: list[DataRecord], b: list[DataRecord]) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Return aligned y-value arrays.

    Prefer alignment by unique x_label when both vectors have usable labels. If labels are
    missing, empty, or duplicated, fall back to original row order. This prevents repeated
    None x_label values from collapsing many rows into one point.
    """
    if _has_unique_nonempty_x(a) and _has_unique_nonempty_x(b):
        da = {str(r.x_label): float(r.y_value) for r in a if r.y_value is not None}
        db = {str(r.x_label): float(r.y_value) for r in b if r.y_value is not None}
        common = [x for x in da.keys() if x in db]
        if common:
            return (
                np.array([da[x] for x in common], dtype=float),
                np.array([db[x] for x in common], dtype=float),
                common,
            )

    n = min(len(a), len(b))
    va = np.array([float(r.y_value) for r in a[:n] if r.y_value is not None], dtype=float)
    vb = np.array([float(r.y_value) for r in b[:n] if r.y_value is not None], dtype=float)
    n2 = min(len(va), len(vb))
    return va[:n2], vb[:n2], [str(i + 1) for i in range(n2)]


def _constant(values: np.ndarray, tolerance: float) -> bool:
    if len(values) == 0:
        return False
    return bool(np.nanmax(values) - np.nanmin(values) <= tolerance)


def _severity(points: int) -> str:
    if points >= 35:
        return "high"
    if points >= 20:
        return "medium"
    return "low"


def detect_constant_offsets(
    records: list[DataRecord],
    min_points: int = 4,
    tolerance: float = 1e-9,
) -> list[AnomalyFlag]:
    """Detect paired vectors whose difference is essentially constant."""
    flags: list[AnomalyFlag] = []
    for fig_key, groups in _group_records(records).items():
        paper_id, figure_id, panel_id = fig_key.split("::", 2)
        for grp_a, grp_b in itertools.combinations(groups.keys(), 2):
            va, vb, labels = _aligned_arrays(groups[grp_a], groups[grp_b])
            if len(va) < min_points or len(vb) < min_points:
                continue
            diff = vb - va
            if _constant(diff, tolerance) and abs(float(np.mean(diff))) > tolerance:
                offset = float(np.mean(diff))
                flags.append(
                    AnomalyFlag(
                        paper_id=paper_id,
                        figure_id=figure_id,
                        panel_id=panel_id or None,
                        detector="detect_constant_offsets",
                        risk_points=35,
                        severity=_severity(35),
                        description=(
                            f"Constant offset between groups '{grp_a}' and '{grp_b}': "
                            f"difference ≈ {offset:.6g}."
                        ),
                        evidence={
                            "vector_a_id": _make_vector_id(fig_key, grp_a),
                            "vector_b_id": _make_vector_id(fig_key, grp_b),
                            "n_points": len(va),
                            "offset": round(offset, 10),
                            "x_labels": labels[:20],
                        },
                        recommendation="Check whether one series was derived from another by adding a constant.",
                    )
                )
    return flags


def detect_constant_ratios(
    records: list[DataRecord],
    min_points: int = 4,
    tolerance: float = 1e-9,
) -> list[AnomalyFlag]:
    """Detect paired vectors whose ratio is essentially constant."""
    flags: list[AnomalyFlag] = []
    for fig_key, groups in _group_records(records).items():
        paper_id, figure_id, panel_id = fig_key.split("::", 2)
        for grp_a, grp_b in itertools.combinations(groups.keys(), 2):
            va, vb, labels = _aligned_arrays(groups[grp_a], groups[grp_b])
            if len(va) < min_points or len(vb) < min_points:
                continue
            nonzero = np.abs(va) > tolerance
            if int(nonzero.sum()) < min_points:
                continue
            ratio = vb[nonzero] / va[nonzero]
            if _constant(ratio, tolerance) and abs(float(np.mean(ratio)) - 1.0) > tolerance:
                rmean = float(np.mean(ratio))
                flags.append(
                    AnomalyFlag(
                        paper_id=paper_id,
                        figure_id=figure_id,
                        panel_id=panel_id or None,
                        detector="detect_constant_ratios",
                        risk_points=35,
                        severity=_severity(35),
                        description=(
                            f"Constant ratio between groups '{grp_a}' and '{grp_b}': "
                            f"ratio ≈ {rmean:.6g}."
                        ),
                        evidence={
                            "vector_a_id": _make_vector_id(fig_key, grp_a),
                            "vector_b_id": _make_vector_id(fig_key, grp_b),
                            "n_points": int(nonzero.sum()),
                            "ratio": round(rmean, 10),
                            "x_labels": labels[:20],
                        },
                        recommendation="Check whether one series was derived from another by multiplying by a constant.",
                    )
                )
    return flags


def detect_near_perfect_linear_relationship(
    records: list[DataRecord],
    min_points: int = 4,
    corr_threshold: float = 0.999999,
) -> list[AnomalyFlag]:
    """Detect near-perfect linear relationships between two vectors."""
    flags: list[AnomalyFlag] = []
    for fig_key, groups in _group_records(records).items():
        paper_id, figure_id, panel_id = fig_key.split("::", 2)
        for grp_a, grp_b in itertools.combinations(groups.keys(), 2):
            va, vb, labels = _aligned_arrays(groups[grp_a], groups[grp_b])
            if len(va) < min_points or len(vb) < min_points:
                continue
            if np.std(va) == 0 or np.std(vb) == 0:
                continue
            corr = float(np.corrcoef(va, vb)[0, 1])
            if abs(corr) >= corr_threshold:
                slope, intercept = np.polyfit(va, vb, 1)
                flags.append(
                    AnomalyFlag(
                        paper_id=paper_id,
                        figure_id=figure_id,
                        panel_id=panel_id or None,
                        detector="detect_near_perfect_linear_relationship",
                        risk_points=25,
                        severity=_severity(25),
                        description=(
                            f"Near-perfect linear relationship between groups '{grp_a}' and '{grp_b}' "
                            f"(correlation={corr:.6f})."
                        ),
                        evidence={
                            "vector_a_id": _make_vector_id(fig_key, grp_a),
                            "vector_b_id": _make_vector_id(fig_key, grp_b),
                            "n_points": len(va),
                            "correlation": round(corr, 8),
                            "slope": round(float(slope), 8),
                            "intercept": round(float(intercept), 8),
                            "x_labels": labels[:20],
                        },
                        recommendation="Check whether the two series are independent measurements or linearly transformed values.",
                    )
                )
    return flags
