"""JSON report writer."""

from __future__ import annotations

import json
from pathlib import Path

from fraud_screen.models.schemas import RiskReport
from fraud_screen import __version__ as FRAUD_SCREEN_VERSION


def _build_run_parameters(current_run) -> dict:
    """Build run_parameters dict from current_run metadata."""
    if current_run is None:
        return {}
    params = {
        "fraud_screen_version": getattr(current_run, "fraud_screen_version", FRAUD_SCREEN_VERSION) or FRAUD_SCREEN_VERSION,
        "python_version": getattr(current_run, "python_version", ""),
        "platform": getattr(current_run, "platform", ""),
        "input_fingerprint": getattr(current_run, "input_fingerprint", ""),
        "config_path": getattr(current_run, "config_path", ""),
        "config_hash": getattr(current_run, "config_hash", ""),
        "aggressive_mode": getattr(current_run, "aggressive_mode", False),
        "generate_reviewer_report": getattr(current_run, "generate_reviewer_report", True),
        "target_figures_text": getattr(current_run, "target_figures_text", ""),
        "target_figures_normalized": getattr(current_run, "target_figures_normalized", []),
        "detector_config_hash": getattr(current_run, "detector_config_hash", ""),
        "deterministic_run": getattr(current_run, "deterministic_run", True),
        "random_seed": getattr(current_run, "random_seed", None),
    }
    return params


def write_json_report(report: RiskReport, output_path: str | Path, current_run = None, inventory_summary: dict | None = None) -> None:
    """Write a RiskReport to a JSON file.

    Parameters
    ----------
    report : RiskReport
    output_path : str or Path
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    data = report.model_dump(mode="json")

    # V1.1.15 reviewed fix: JSON must carry the same report-level conclusion
    # used by HTML and Streamlit, so downloads remain self-explanatory.
    try:
        from fraud_screen.reporting.fraud_report import classify_report_level

        rl_class, rl_label, rl_message = classify_report_level(report.flags)
        data["report_level"] = {
            "classification": rl_class,
            "label": rl_label,
            "message": rl_message,
        }
    except Exception:
        data["report_level"] = {
            "classification": "unknown",
            "label": "未分类",
            "message": "报告层级分类生成失败，请以 HTML 报告和人工复核为准。",
        }

    if current_run:
        data["metadata"] = {
            "session_id": getattr(current_run, "session_id", ""),
            "paper_id": getattr(current_run, "paper_id", ""),
            "run_type": getattr(current_run, "run_type", ""),
            "uploaded_file_names": getattr(current_run, "uploaded_file_names", []),
            "uploaded_file_sizes": getattr(current_run, "uploaded_file_sizes", []),
            "input_fingerprint": getattr(current_run, "input_fingerprint", ""),
            "display_title": getattr(current_run, "display_title", ""),
            "report_generated_date": getattr(current_run, "report_generated_date", ""),
        }
    # V1.1.16 reviewed fix: include source data inventory summary in JSON downloads.
    data["inventory_summary"] = inventory_summary or {}

    # V1.1.20: add run_parameters for result traceability
    data["run_parameters"] = _build_run_parameters(current_run)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
