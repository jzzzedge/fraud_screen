"""Extract statistical numbers and figure/table mentions from PDF text."""

from __future__ import annotations

import re


def extract_statistical_numbers(text: str, page_number: int = 0) -> list[dict]:
    """Extract statistical values from text using regex patterns."""
    results: list[dict] = []

    for m in re.finditer(r"(\d+\.?\d*)\s*(?:[\xb1\-\u2013]|\+/[\-\u2013]?)\s*(\d+\.?\d*)", text):
        results.append({
            "raw_text": m.group(0),
            "value_type": "mean_sd",
            "value": float(m.group(1)),
            "error_value": float(m.group(2)),
            "error_type": "sd",
            "n": None, "p_value": None,
            "page_number": page_number,
            "confidence_score": 0.7,
        })

    for m in re.finditer(r"(\d+\.?\d*)\s*[\xb1\-]\s*(\d+\.?\d*)\s+(SEM|sem)", text):
        results.append({
            "raw_text": m.group(0),
            "value_type": "mean_sem",
            "value": float(m.group(1)),
            "error_value": float(m.group(2)),
            "error_type": "sem",
            "n": None, "p_value": None,
            "page_number": page_number,
            "confidence_score": 0.8,
        })

    for m in re.finditer(r"[pP]\s*[=<>\u2264\u2265]\s*(\d+\.?\d*)", text):
        pv = float(m.group(1))
        results.append({
            "raw_text": m.group(0),
            "value_type": "p_value",
            "value": pv,
            "error_value": None, "error_type": None,
            "n": None, "p_value": pv,
            "page_number": page_number,
            "confidence_score": 0.9,
        })

    for m in re.finditer(r"[nN]\s*=\s*(\d+)", text):
        nv = int(m.group(1))
        results.append({
            "raw_text": m.group(0),
            "value_type": "n_value",
            "value": nv,
            "error_value": None, "error_type": None,
            "n": nv, "p_value": None,
            "page_number": page_number,
            "confidence_score": 0.9,
        })

    for m in re.finditer(r"(\d+\.?\d*)\s*%", text):
        results.append({
            "raw_text": m.group(0),
            "value_type": "percentage",
            "value": float(m.group(1)),
            "error_value": None, "error_type": None,
            "n": None, "p_value": None,
            "page_number": page_number,
            "confidence_score": 0.6,
        })

    for m in re.finditer(
        r"(?:95|99|90)\s*%\s*CI\s+(\d+\.?\d*)\s*[\u2013\u2014\-]\s*(\d+\.?\d*)",
        text, re.IGNORECASE,
    ):
        lo, hi = float(m.group(1)), float(m.group(2))
        results.append({
            "raw_text": m.group(0),
            "value_type": "confidence_interval",
            "value": (lo + hi) / 2,
            "error_value": (hi - lo) / 2,
            "error_type": "ci_half_width",
            "n": None, "p_value": None,
            "page_number": page_number,
            "confidence_score": 0.7,
        })

    for m in re.finditer(r"[Ff]\s*\(\s*(\d+)\s*,\s*(\d+)\s*\)\s*[=]\s*(\d+\.?\d*)", text):
        results.append({
            "raw_text": m.group(0),
            "value_type": "f_statistic",
            "value": float(m.group(3)),
            "error_value": None, "error_type": None,
            "n": None, "p_value": None,
            "page_number": page_number,
            "confidence_score": 0.8,
        })

    for m in re.finditer(r"[tT]\s*[=]\s*(\d+\.?\d*)", text):
        results.append({
            "raw_text": m.group(0),
            "value_type": "t_statistic",
            "value": float(m.group(1)),
            "error_value": None, "error_type": None,
            "n": None, "p_value": None,
            "page_number": page_number,
            "confidence_score": 0.7,
        })

    for m in re.finditer(r"[Cc]hi[\s\-]*[Ss]quare\s*[=]\s*(\d+\.?\d*)", text):
        results.append({
            "raw_text": m.group(0),
            "value_type": "chi_square",
            "value": float(m.group(1)),
            "error_value": None, "error_type": None,
            "n": None, "p_value": None,
            "page_number": page_number,
            "confidence_score": 0.7,
        })

    return results


def detect_figure_mentions(text: str) -> list[dict]:
    """Detect figure label mentions in text."""
    mentions: list[dict] = []
    patterns = [
        r"(?:Extended\s+Data\s+)?(?:Fig|Figure|Figs|Figures)\.?\s*(\d+[a-zA-Z]?)",
        r"(?:Supplementary|Suppl|Supplemental)\.?\s*(?:Fig|Figure)\.?\s*(\d+[a-zA-Z]?)",
    ]
    seen: set[str] = set()
    for pat in patterns:
        for m in re.finditer(pat, text, re.IGNORECASE):
            num = m.group(1).strip()
            if num not in seen:
                seen.add(num)
                mentions.append({
                    "label": m.group(0).strip(),
                    "figure_number": num,
                    "figure_id": f"Fig_{num}",
                })
    return mentions


def detect_table_mentions(text: str) -> list[dict]:
    """Detect table label mentions in text."""
    mentions: list[dict] = []
    patterns = [
        r"(?:Extended\s+Data\s+)?Table\s+(\d+[a-zA-Z]?)",
        r"(?:Supplementary|Suppl|Supplemental)\.?\s*Table\s+(\d+[a-zA-Z]?)",
    ]
    seen: set[str] = set()
    for pat in patterns:
        for m in re.finditer(pat, text, re.IGNORECASE):
            num = m.group(1).strip()
            if num not in seen:
                seen.add(num)
                mentions.append({
                    "label": m.group(0).strip(),
                    "table_number": num,
                })
    return mentions
