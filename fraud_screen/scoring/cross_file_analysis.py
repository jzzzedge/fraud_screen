"""Cross-file similarity analysis for Nature Source Data extractions."""

from __future__ import annotations

import csv
import itertools
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

from fraud_screen.models.schemas import AnomalyFlag, DataRecord


def run_cross_file_analysis(
    all_records: list[DataRecord],
    paper_id: str,
) -> list[AnomalyFlag]:
    """Compare vectors across files, figures, and sheets.

    Returns a list of AnomalyFlag objects for suspicious cross-file similarities.
    """
    flags: list[AnomalyFlag] = []

    # Group records by figure_id for vector comparisons
    figure_groups: dict[str, list[float]] = defaultdict(list)
    for rec in all_records:
        if rec.y_value is not None:
            figure_groups[rec.figure_id].append(rec.y_value)

    # Filter groups with enough points
    fig_vectors = {k: np.array(v) for k, v in figure_groups.items() if len(v) >= 4}

    # Compare every pair of figure vectors
    for fig_a, fig_b in itertools.combinations(fig_vectors.keys(), 2):
        va = fig_vectors[fig_a]
        vb = fig_vectors[fig_b]

        min_len = min(len(va), len(vb))
        if min_len < 4:
            continue

        va_t = va[:min_len]
        vb_t = vb[:min_len]

        # Exact duplicate
        if np.array_equal(va_t, vb_t):
            flags.append(_cross_flag(paper_id, fig_a, fig_b, min_len,
                                     "Exact duplicate across figures", 40,
                                     {"correlation": 1.0, "exact_match": True}))

        # Rounded duplicate
        ra = np.round(va_t, 3)
        rb = np.round(vb_t, 3)
        if np.array_equal(ra, rb) and not np.array_equal(va_t, vb_t):
            flags.append(_cross_flag(paper_id, fig_a, fig_b, min_len,
                                     "Rounded duplicate across figures", 30,
                                     {"correlation": 1.0, "rounded_decimals": 3}))

        # Pearson correlation
        corr = np.corrcoef(va_t, vb_t)[0, 1]
        if not math.isnan(corr) and corr > 0.995:
            flags.append(_cross_flag(paper_id, fig_a, fig_b, min_len,
                                     f"Near-perfect linear across figures (r={corr:.4f})", 25,
                                     {"correlation": round(corr, 6)}))

        # Constant offset check
        diff = vb_t - va_t
        mean_off = float(np.mean(diff))
        sd_off = float(np.std(diff, ddof=1)) if min_len > 1 else 0.0
        if sd_off < 1e-3 and abs(mean_off) > 1e-3:
            flags.append(_cross_flag(paper_id, fig_a, fig_b, min_len,
                                     f"Constant offset across figures ({mean_off:.4f})", 35,
                                     {"mean_offset": round(mean_off, 6), "offset_sd": round(sd_off, 6)}))

        # Constant ratio check
        mask = np.abs(va_t) > 1e-6
        if np.sum(mask) >= 4:
            ratio = vb_t[mask] / va_t[mask]
            mean_rat = float(np.mean(ratio))
            sd_rat = float(np.std(ratio, ddof=1)) if np.sum(mask) > 1 else 0.0
            if sd_rat < 1e-3:
                flags.append(_cross_flag(paper_id, fig_a, fig_b, min_len,
                                         f"Constant ratio across figures ({mean_rat:.4f})", 35,
                                         {"mean_ratio": round(mean_rat, 6), "ratio_sd": round(sd_rat, 6)}))

    return flags


def _cross_flag(paper_id: str, fig_a: str, fig_b: str, n_points: int,
                description: str, risk_points: int, evidence: dict) -> AnomalyFlag:
    return AnomalyFlag(
        paper_id=paper_id,
        figure_id=f"{fig_a} vs {fig_b}",
        detector="cross_file_similarity",
        risk_points=risk_points,
        severity="high" if risk_points >= 30 else "medium",
        description=description,
        evidence={
            "figure_a": fig_a,
            "figure_b": fig_b,
            "n_points": n_points,
            **evidence,
        },
        recommendation="Check whether these two figures/panels represent distinct measurements or the same data reused.",
    )