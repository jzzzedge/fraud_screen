"""Safe Demo Mode configuration and limits."""

from __future__ import annotations

SAFE_MODE_LIMITS = {
    "max_files": 20,
    "max_sheets_per_file": 10,
    "max_rows_per_sheet": 5000,
    "max_columns_per_sheet": 100,
    "max_numeric_cells_per_file": 50000,
    "max_total_numeric_cells": 200000,
    "max_pairwise_comparisons": 5000,
    "max_runtime_seconds": 120,
    "max_pdf_pages": 5,
    "max_zscore_columns": 30,
}

LIGHT_DETECTORS = [
    "detect_exact_duplicate_vectors",
    "detect_rounded_duplicate_vectors",
    "check_sem_sd_n",
    "detect_constant_offsets",
    "detect_constant_ratios",
    "check_repeated_error_values",
    "check_terminal_digit_uniformity",
    "check_digit_preference",
]

DISABLED_IN_SAFE_MODE = [
    "cross_file_similarity",
    "detect_similar_zscore_patterns",
    "detect_near_perfect_linear_relationship",
    "detect_overly_smooth_monotonic_trend",
    "detect_low_residual_variance",
    "check_benford_first_digit",
    "targeted_audit",
    "adcc_binding_deep_scan",
]


def check_limits(file_count=0, sheet_count=0, row_count=0, col_count=0,
                 numeric_cells=0, total_numeric_cells=0, pdf_pages=0) -> list[str]:
    """Check if data exceeds safe mode limits. Returns list of warnings."""
    warnings = []
    if file_count > SAFE_MODE_LIMITS["max_files"]:
        warnings.append(f"file_count ({file_count}) exceeds max ({SAFE_MODE_LIMITS['max_files']})")
    if sheet_count > SAFE_MODE_LIMITS["max_sheets_per_file"]:
        warnings.append(f"sheet_count ({sheet_count}) exceeds max ({SAFE_MODE_LIMITS['max_sheets_per_file']})")
    if row_count > SAFE_MODE_LIMITS["max_rows_per_sheet"]:
        warnings.append(f"row_count ({row_count}) exceeds max ({SAFE_MODE_LIMITS['max_rows_per_sheet']})")
    if col_count > SAFE_MODE_LIMITS["max_columns_per_sheet"]:
        warnings.append(f"col_count ({col_count}) exceeds max ({SAFE_MODE_LIMITS['max_columns_per_sheet']})")
    if numeric_cells > SAFE_MODE_LIMITS["max_numeric_cells_per_file"]:
        warnings.append(f"numeric_cells ({numeric_cells}) exceeds max ({SAFE_MODE_LIMITS['max_numeric_cells_per_file']})")
    if total_numeric_cells > SAFE_MODE_LIMITS["max_total_numeric_cells"]:
        warnings.append(f"total_numeric_cells ({total_numeric_cells}) exceeds max ({SAFE_MODE_LIMITS['max_total_numeric_cells']})")
    return warnings