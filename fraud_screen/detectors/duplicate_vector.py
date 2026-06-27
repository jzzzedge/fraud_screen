"""Detector: duplicate or highly similar vectors between groups."""

from __future__ import annotations

import itertools

import numpy as np

from fraud_screen.models.schemas import AnomalyFlag, DataRecord


def _group_vectors(
    records: list[DataRecord],
) -> dict[str, dict[str, list[float]]]:
    """Group records by paper_id::figure_id::panel_id::group and extract y_value vectors."""
    groups: dict[str, dict[str, list[float]]] = {}
    for rec in records:
        if rec.y_value is None:
            continue
        fig_key = f"{rec.paper_id}::{rec.figure_id}::{rec.panel_id or ''}"
        inner = groups.setdefault(fig_key, {})
        inner.setdefault(rec.group or "", []).append(rec.y_value)
    return groups


def _make_vector_id(fig_key: str, group: str) -> str:
    parts = fig_key.split("::")
    return f"paper={parts[0]},fig={parts[1]},panel={parts[2]},group={group}"


def detect_exact_duplicate_vectors(
    records: list[DataRecord],
    min_points: int = 4,
) -> list[AnomalyFlag]:
    """Detect exact duplicate numeric vectors across groups within a figure."""
    flags: list[AnomalyFlag] = []
    grouped = _group_vectors(records)

    for fig_key, groups in grouped.items():
        paper_id, figure_id, panel_id = fig_key.split("::", 2)
        group_names = list(groups.keys())
        for grp_a, grp_b in itertools.combinations(group_names, 2):
            va = groups[grp_a]
            vb = groups[grp_b]
            if len(va) < min_points or len(vb) < min_points:
                continue
            if len(va) != len(vb):
                continue
            if np.allclose(va, vb, atol=0, rtol=0):
                flags.append(
                    AnomalyFlag(
                        paper_id=paper_id,
                        figure_id=figure_id,
                        panel_id=panel_id or None,
                        detector="detect_exact_duplicate_vectors",
                        risk_points=40,
                        severity="critical",
                        description=(
                            f"Exact duplicate vector: group '{grp_a}' == group '{grp_b}'"
                        ),
                        evidence={
                            "vector_a_id": _make_vector_id(fig_key, grp_a),
                            "vector_b_id": _make_vector_id(fig_key, grp_b),
                            "n_points": len(va),
                            "correlation": 1.0,
                        },
                        recommendation="Check whether the two groups are meant to be distinct measurements.",
                    )
                )
    return flags


def detect_rounded_duplicate_vectors(
    records: list[DataRecord],
    min_points: int = 4,
    decimals: int = 3,
) -> list[AnomalyFlag]:
    """Detect vectors that become identical after rounding to *decimals* places."""
    flags: list[AnomalyFlag] = []
    grouped = _group_vectors(records)

    for fig_key, groups in grouped.items():
        paper_id, figure_id, panel_id = fig_key.split("::", 2)
        group_names = list(groups.keys())
        for grp_a, grp_b in itertools.combinations(group_names, 2):
            va = groups[grp_a]
            vb = groups[grp_b]
            if len(va) < min_points or len(vb) < min_points:
                continue
            if len(va) != len(vb):
                continue
            ra = np.round(va, decimals)
            rb = np.round(vb, decimals)
            if np.array_equal(ra, rb):
                flags.append(
                    AnomalyFlag(
                        paper_id=paper_id,
                        figure_id=figure_id,
                        panel_id=panel_id or None,
                        detector="detect_rounded_duplicate_vectors",
                        risk_points=30,
                        severity="high",
                        description=(
                            f"Rounded duplicate vector after {decimals} decimal places: "
                            f"group '{grp_a}' ≈ group '{grp_b}'"
                        ),
                        evidence={
                            "vector_a_id": _make_vector_id(fig_key, grp_a),
                            "vector_b_id": _make_vector_id(fig_key, grp_b),
                            "n_points": len(va),
                            "decimals": decimals,
                            "rounded_values": ra.tolist(),
                        },
                        recommendation=(
                            "Check whether the two groups are measurements or derived data."
                        ),
                    )
                )
    return flags


def detect_similar_zscore_patterns(
    records: list[DataRecord],
    min_points: int = 4,
    corr_threshold: float = 0.995,
) -> list[AnomalyFlag]:
    """Detect groups whose z-score standardized patterns are nearly identical."""
    flags: list[AnomalyFlag] = []
    grouped = _group_vectors(records)

    for fig_key, groups in grouped.items():
        paper_id, figure_id, panel_id = fig_key.split("::", 2)
        group_names = list(groups.keys())
        for grp_a, grp_b in itertools.combinations(group_names, 2):
            va = np.array(groups[grp_a], dtype=float)
            vb = np.array(groups[grp_b], dtype=float)
            if len(va) < min_points or len(vb) < min_points:
                continue
            if len(va) != len(vb):
                continue
            za = (va - np.mean(va)) / (np.std(va, ddof=1) or 1)
            zb = (vb - np.mean(vb)) / (np.std(vb, ddof=1) or 1)
            corr = float(np.corrcoef(za, zb)[0, 1])
            if corr >= corr_threshold:
                flags.append(
                    AnomalyFlag(
                        paper_id=paper_id,
                        figure_id=figure_id,
                        panel_id=panel_id or None,
                        detector="detect_similar_zscore_patterns",
                        risk_points=25,
                        severity="medium",
                        description=(
                            f"Highly similar z-score pattern between '{grp_a}' and '{grp_b}'. "
                            f"correlation={corr:.4f}"
                        ),
                        evidence={
                            "vector_a_id": _make_vector_id(fig_key, grp_a),
                            "vector_b_id": _make_vector_id(fig_key, grp_b),
                            "n_points": len(va),
                            "correlation": round(corr, 6),
                        },
                        recommendation=(
                            "Check whether the two groups share the same underlying pattern "
                            "with different scaling/offset."
                        ),
                    )
                )
    return flags
