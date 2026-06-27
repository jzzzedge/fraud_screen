"""Precision inference helper."""

from __future__ import annotations

import re


def infer_precision(value: float) -> int:
    """Infer the number of decimal places from a float.

    Parameters
    ----------
    value : float
        A numeric value.

    Returns
    -------
    int
        Number of decimal places (0 for integers / large rounding).
    """
    s = f"{value:.10f}".rstrip("0")
    match = re.search(r"\.(\d+)$", s)
    if match:
        return len(match.group(1))
    return 0
