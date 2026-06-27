"""fraud_screen V1.1.21: Case Review Report module.

Builds a structured case review summary from target figure review results,
anomaly flags, source data inventory, and run metadata.  Generates
case_review_summary.csv (key-value), case_review_report.md (structured
Markdown), and adds case_review_summary to JSON/HTML report outputs.

Statistical anomalies are not evidence of research misconduct.
The case review report is an organizational summary for manual review only.
"""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path
from typing import Any


def build_case_review_summary(
    metadata: dict,
    run_parameters: dict,
    inventory_summary: dict,
    report_level: dict,
    target_figure_review_rows: list[dict],
    anomaly_rows: list[dict],
    manual_review_rows: list[dict],
    case_note: str = "",
) -> dict:
    """Build a structured case review summary dict.

    Parameters
    ----------
    metadata : dict
        Current run metadata (session_id, paper_id, display_title, etc.)
    run_parameters : dict
        Run parameters (version, config_hash, deterministic_run, etc.)
    inventory_summary : dict
        Source data inventory summary (processed_sheets, skipped_sheets, etc.)
    report_level : dict
        Report level classification (classification, label, message).
    target_figure_review_rows : list[dict]
        Rows from target_figure_review.csv.
    anomaly_rows : list[dict]
        Rows from anomaly_data_details.csv or anomaly flag objects.
    manual_review_rows : list[dict]
        Rows from manual_review_queue.csv.
    case_note : str, optional
        Optional case review note from user input.

    Returns
    -------
    dict
        Structured case review summary (see caller for expected keys).
    """
    targets = target_figure_review_rows or []
    anomaly_flags = anomaly_rows or []

    # ---- Target figure counts ----
    target_count = len(targets)
    matched_with_flags = sum(
        1 for t in targets if t.get("match_status") == "matched_with_flags"
    )
    matched_no_flags = sum(
        1 for t in targets if t.get("match_status") == "matched_no_flags"
    )
    not_found = sum(
        1 for t in targets if t.get("match_status") == "not_found"
    )

    # ---- Anomaly flag counts ----
    total_anomaly_flags = len(anomaly_flags)
    p1_count = 0
    p2_count = 0
    p3_count = 0

    for row in anomaly_flags:
        pts = _safe_int(row.get("risk_points", row.get("risk_score", 0)))
        if pts >= 30:
            p1_count += 1
        elif pts >= 15:
            p2_count += 1
        else:
            p3_count += 1

    # Also try manual_review_rows for P counts (more authoritative)
    review_rows = manual_review_rows or []
    if review_rows:
        rev_p1 = sum(1 for r in review_rows if _get_priority(r) == "P1")
        rev_p2 = sum(1 for r in review_rows if _get_priority(r) == "P2")
        rev_p3 = sum(1 for r in review_rows if _get_priority(r) == "P3")
        if rev_p1 + rev_p2 + rev_p3 > 0:
            p1_count = rev_p1
            p2_count = rev_p2
            p3_count = rev_p3

    # ---- Inventory ----
    inv = inventory_summary or {}
    processed_sheets = inv.get("processed_sheets", 0)
    skipped_sheets = inv.get("skipped_sheets", 0)
    total_extracted_records = inv.get("total_extracted_records", 0)

    # ---- Report level ----
    rl = report_level or {}
    overall_report_level = rl.get("label", "\u672a\u5206\u7c7b")

    # ---- Key target findings ----
    key_target_findings = ""
    if target_count > 0:
        parts = []
        parts.append(f"Total targets: {target_count}")
        parts.append(
            f"Matched with flags: {matched_with_flags} (P1 review priority)"
        )
        parts.append(
            f"Matched without flags: {matched_no_flags}"
        )
        parts.append(f"Not found: {not_found}")
        key_target_findings = "; ".join(parts)

    # ---- Non-target findings summary ----
    non_target_findings_summary = (
        f"Total anomaly flags across all source data: "
        f"{total_anomaly_flags} (P1: {p1_count}, P2: {p2_count}, P3: {p3_count})"
    )

    # ---- Coverage limitations ----
    coverage_limitations_parts = []
    if skipped_sheets and int(skipped_sheets) > 0:
        coverage_limitations_parts.append(
            f"{skipped_sheets} sheet(s) were skipped (empty, text-only, or "
            f"exceeded ingestion limits)."
        )
    coverage_limitations_parts.append(
        "Some concerns may involve raw images, flow cytometry gating, "
        "experimental logs, instrument files, or reproducibility, which "
        "are outside the current numerical screening scope."
    )
    coverage_limitations = " ".join(coverage_limitations_parts)

    # ---- Manual review recommendations ----
    manual_review_recs = []
    if p1_count > 0:
        manual_review_recs.append(
            "P1: Prioritize original experimental records, instrument "
            "export files, raw image files, source data vs figure consistency."
        )
    if p2_count > 0:
        manual_review_recs.append(
            "P2: Check related sheets, adjacent columns, repeated "
            "experimental groups, statistical summaries."
        )
    if p3_count > 0:
        manual_review_recs.append(
            "P3: Treat as background observation unless supported by "
            "other evidence."
        )
    if not manual_review_recs:
        manual_review_recs.append(
            "No anomaly flags were raised. Manual review should still be "
            "conducted based on external concerns or known case context."
        )

    # ---- Reproducibility info ----
    rp = run_parameters or {}
    reproducibility_info = {
        "fraud_screen_version": rp.get("fraud_screen_version", ""),
        "input_fingerprint": rp.get("input_fingerprint", ""),
        "config_hash": rp.get("config_hash", ""),
        "detector_config_hash": rp.get("detector_config_hash", ""),
        "deterministic_run": rp.get("deterministic_run", True),
    }

    case_title = metadata.get("display_title", metadata.get("paper_id", ""))
    report_generated_date = metadata.get(
        "report_generated_date", date.today().strftime("%Y-%m-%d")
    )

    summary = {
        "case_title": case_title,
        "case_note": case_note or "",
        "overall_report_level": overall_report_level,
        "target_count": target_count,
        "matched_target_count": matched_with_flags + matched_no_flags,
        "matched_with_flags_count": matched_with_flags,
        "matched_no_flags_count": matched_no_flags,
        "not_found_target_count": not_found,
        "total_anomaly_flags": total_anomaly_flags,
        "p1_count": p1_count,
        "p2_count": p2_count,
        "p3_count": p3_count,
        "processed_sheets": processed_sheets,
        "skipped_sheets": skipped_sheets,
        "total_extracted_records": total_extracted_records,
        "key_target_findings": key_target_findings,
        "non_target_findings_summary": non_target_findings_summary,
        "coverage_limitations": coverage_limitations,
        "manual_review_recommendations": " ".join(manual_review_recs),
        "reproducibility_info": reproducibility_info,
        "report_generated_date": report_generated_date,
        "interpretation_note": (
            "Statistical anomalies are not evidence of research misconduct."
        ),
    }
    return summary


def write_case_review_csv(
    summary: dict, output_dir: str | Path
) -> Path:
    """Write case_review_summary.csv (key-value format)."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "case_review_summary.csv"

    rp = summary.get("reproducibility_info", {}) or {}

    rows = [
        ("case_title", summary.get("case_title", "")),
        ("case_note", summary.get("case_note", "")),
        ("overall_report_level", summary.get("overall_report_level", "")),
        ("target_count", summary.get("target_count", 0)),
        ("matched_target_count", summary.get("matched_target_count", 0)),
        (
            "matched_with_flags_count",
            summary.get("matched_with_flags_count", 0),
        ),
        (
            "matched_no_flags_count",
            summary.get("matched_no_flags_count", 0),
        ),
        (
            "not_found_target_count",
            summary.get("not_found_target_count", 0),
        ),
        ("total_anomaly_flags", summary.get("total_anomaly_flags", 0)),
        ("p1_count", summary.get("p1_count", 0)),
        ("p2_count", summary.get("p2_count", 0)),
        ("p3_count", summary.get("p3_count", 0)),
        ("processed_sheets", summary.get("processed_sheets", 0)),
        ("skipped_sheets", summary.get("skipped_sheets", 0)),
        (
            "total_extracted_records",
            summary.get("total_extracted_records", 0),
        ),
        (
            "fraud_screen_version",
            rp.get("fraud_screen_version", ""),
        ),
        ("input_fingerprint", rp.get("input_fingerprint", "")),
        ("config_hash", rp.get("config_hash", "")),
        (
            "detector_config_hash",
            rp.get("detector_config_hash", ""),
        ),
        (
            "deterministic_run",
            str(rp.get("deterministic_run", True)),
        ),
    ]

    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["key", "value"])
        w.writerows(rows)

    return path


def write_case_review_report_md(
    summary: dict,
    metadata: dict,
    target_figure_review_rows: list[dict],
    output_dir: str | Path,
) -> Path:
    """Write case_review_report.md (structured Markdown)."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "case_review_report.md"

    meta = metadata or {}
    rp = summary.get("reproducibility_info", {}) or {}
    targets = target_figure_review_rows or []

    lines: list[str] = []

    # Title
    lines.append("# fraud_screen Case Review Report\n")

    # 1. Case context
    lines.append("## 1. Case context\n")
    case_note = summary.get("case_note", "")
    if case_note:
        lines.append(case_note)
        lines.append("")
    else:
        lines.append("No external case note was provided.\n")

    # 2. Input and run metadata
    lines.append("## 2. Input and run metadata\n")
    lines.append(
        "- **Uploaded files**: "
        + ", ".join(meta.get("uploaded_file_names", []) or [])
    )
    lines.append(
        "- **Input fingerprint**: "
        + meta.get("input_fingerprint", "(not available)")
    )
    lines.append(
        "- **Session ID**: "
        + meta.get("session_id", "(not available)")
    )
    lines.append(
        "- **fraud_screen version**: "
        + rp.get("fraud_screen_version", "(not available)")
    )
    lines.append(
        "- **Report generated date**: "
        + summary.get("report_generated_date", "(not available)")
    )
    lines.append(
        "- **Deterministic run**: "
        + str(rp.get("deterministic_run", True))
    )
    lines.append(
        "- **Config hash**: "
        + rp.get("config_hash", "(not available)")
    )
    lines.append(
        "- **Detector config hash**: "
        + rp.get("detector_config_hash", "(not available)")
    )
    lines.append("")

    # 3. Data reading coverage
    lines.append("## 3. Data reading coverage\n")
    lines.append(
        "- **Total files**: "
        + str(meta.get("total_files", summary.get("total_files", "")))
        + " (see source_data_inventory.csv)"
    )
    lines.append(
        "- **Total sheets**: "
        + str(summary.get("processed_sheets", 0) + summary.get("skipped_sheets", 0))
    )
    lines.append(
        "- **Processed sheets**: "
        + str(summary.get("processed_sheets", 0))
    )
    lines.append(
        "- **Skipped sheets**: "
        + str(summary.get("skipped_sheets", 0))
    )
    lines.append(
        "- **Error sheets**: "
        + str(summary.get("error_sheets", 0))
    )
    lines.append(
        "- **Total extracted records**: "
        + str(summary.get("total_extracted_records", 0))
    )
    lines.append("")
    lines.append(
        "> Skipped sheets do not imply data problems; they indicate that "
        "the sheet was not included in numerical screening."
    )
    lines.append("")

    # 4. Target figure review
    lines.append("## 4. Target figure review\n")
    if targets:
        lines.append(
            "| Target original | Match status | Matched file | Matched sheet "
            "| Flags found | Highest priority | Review recommendation |"
        )
        lines.append(
            "|---|---|---|---|---|---|---|"
        )
        for t in targets:
            orig = t.get("target_original", "")
            status = t.get("match_status", "")
            mf = t.get("matched_file", "")
            ms = t.get("matched_sheet", "")
            ff = t.get("flags_found", 0)
            hp = t.get("highest_priority", "")
            rec = t.get("review_recommendation", "")
            lines.append(
                f"| {orig} | {status} | {mf} | {ms} | {ff} | {hp} | {rec} |"
            )
        lines.append("")
    else:
        lines.append("No target figures were specified.\n")

    # 5. Numerical anomaly summary
    lines.append("## 5. Numerical anomaly summary\n")
    lines.append(
        "- **Total anomaly flags**: "
        + str(summary.get("total_anomaly_flags", 0))
    )
    lines.append(
        "- **P1 (high priority)**: "
        + str(summary.get("p1_count", 0))
    )
    lines.append(
        "- **P2 (medium priority)**: "
        + str(summary.get("p2_count", 0))
    )
    lines.append(
        "- **P3 (low priority)**: "
        + str(summary.get("p3_count", 0))
    )
    lines.append("")

    # 6. Target-specific interpretation
    lines.append("## 6. Target-specific interpretation\n")

    matched_with = [
        t for t in targets if t.get("match_status") == "matched_with_flags"
    ]
    matched_no = [
        t for t in targets if t.get("match_status") == "matched_no_flags"
    ]
    not_found_targets = [
        t for t in targets if t.get("match_status") == "not_found"
    ]

    lines.append(
        "### Targets matched with current numerical flags\n"
    )
    if matched_with:
        for t in matched_with:
            lines.append(
                f"- **{t.get('target_original', '')}**: "
                f"Found in {t.get('matched_file', '?')} / "
                f"{t.get('matched_sheet', '?')}, with "
                f"{t.get('flags_found', 0)} flag(s) nearby. "
                f"Highest priority: {t.get('highest_priority', '')}. "
                f"These targets have matching source data and current "
                f"numerical flags were detected in the same file or nearby "
                f"output. Priority manual review recommended."
            )
        lines.append("")
    else:
        lines.append(
            "No targets matched with current numerical flags.\n"
        )

    lines.append(
        "### Targets matched but no current numerical flags\n"
    )
    if matched_no:
        for t in matched_no:
            lines.append(
                f"- **{t.get('target_original', '')}**: "
                f"Found in {t.get('matched_file', '?')} / "
                f"{t.get('matched_sheet', '?')}. "
                f"No current numerical flags. Current numerical detectors "
                f"did not find obvious anomalies, but this does not mean "
                f"the data are problem-free."
            )
        lines.append("")
    else:
        lines.append(
            "All matched targets have current numerical flags nearby.\n"
        )

    lines.append(
        "### Targets not found in uploaded source data\n"
    )
    if not_found_targets:
        for t in not_found_targets:
            lines.append(
                f"- **{t.get('target_original', '')}**: "
                f"Not found. Check whether the relevant source data file "
                f"was uploaded, or whether the figure label uses a "
                f"different naming convention."
            )
        lines.append("")
    else:
        lines.append(
            "All specified targets were found in the uploaded source data.\n"
        )

    # 7. Manual review recommendations
    lines.append("## 7. Manual review recommendations\n")
    lines.append(summary.get("manual_review_recommendations", ""))
    lines.append("")

    # 8. Important limitations
    lines.append("## 8. Important limitations\n")
    lines.append(
        "Statistical anomalies are not evidence of research misconduct."
    )
    lines.append("")
    lines.append(
        "No detected anomaly does not prove data authenticity."
    )
    lines.append("")
    lines.append(
        "Some concerns may involve raw images, flow cytometry gating, "
        "experimental logs, instrument files, or reproducibility, which "
        "are outside the current numerical screening scope."
    )
    lines.append("")

    # 9. Reproducibility information
    lines.append("## 9. Reproducibility information\n")
    lines.append(
        "- **fraud_screen version**: "
        + rp.get("fraud_screen_version", "(not available)")
    )
    lines.append(
        "- **Input fingerprint**: "
        + rp.get("input_fingerprint", "(not available)")
    )
    lines.append(
        "- **Config hash**: "
        + rp.get("config_hash", "(not available)")
    )
    lines.append(
        "- **Detector config hash**: "
        + rp.get("detector_config_hash", "(not available)")
    )
    lines.append(
        "- **Target figures specified**: "
        + ("Yes" if targets else "No")
    )
    lines.append(
        "- **Deterministic run**: "
        + ("Yes" if rp.get("deterministic_run") else "No")
    )
    lines.append("")

    # Footer disclaimer
    lines.append("---")
    lines.append("")
    lines.append(
        "*Generated by fraud_screen. Case Review Report is an organizational "
        "summary for manual review. It does not make research misconduct "
        "determinations.*"
    )
    lines.append("")

    text = "\n".join(lines)
    path.write_text(text, encoding="utf-8")
    return path


def _safe_int(value: Any) -> int:
    """Safely parse a value to int."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _get_priority(row: dict) -> str:
    """Get P1/P2/P3 priority from a review queue row."""
    pri = str(
        row.get("manual_review_priority", "")
        or row.get("review_priority", "")
        or row.get("priority", "")
    ).upper()
    if pri in ("P1", "P2", "P3"):
        return pri
    pts = _safe_int(
        row.get("risk_points", row.get("risk_score", row.get("risk_level", 0)))
    )
    if pts >= 30:
        return "P1"
    if pts >= 15:
        return "P2"
    return "P3"
