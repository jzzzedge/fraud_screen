"""Main CLI entry point for fraud_screen."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

from fraud_screen.data_ingestion.read_csv import read_csv
from fraud_screen.data_ingestion.read_excel import read_excel
from fraud_screen.data_ingestion.read_pdf import read_pdf_file
from fraud_screen.models.schemas import AnomalyFlag
from fraud_screen.normalization.pdf_to_records import (
    convert_pdf_extractions_to_records,
)
from fraud_screen.normalization.tidy_data import tidy_records
import json
import os
from collections import defaultdict
from fraud_screen.data_ingestion.read_nature_source_data import scan_nature_excel
from fraud_screen.normalization.nature_excel_to_records import (
    convert_nature_extractions, infer_figure_id_from_filename, build_extraction_csv,
)
from fraud_screen.scoring.cross_file_analysis import run_cross_file_analysis
from tqdm import tqdm
from fraud_screen.folder_pipeline import run_folder_pipeline, _build_file_inventory, _write_review_priority

from fraud_screen.reporting.html_report import write_html_report
from fraud_screen.reporting.json_report import write_json_report
from fraud_screen.scoring.risk_score import calculate_risk_report


def _write_extraction_log(pdf_extraction, paper_id, output_dir, records, flags):
    """Write a PDF extraction log file."""
    meta = pdf_extraction.get("metadata", {})
    log_path = output_dir / f"pdf_extraction_log_{paper_id}.txt"
    with open(log_path, "w", encoding="utf-8") as f:
        f.write(f"PDF Extraction Log for {paper_id}\n")
        sep = "=" * 60
        f.write(f"{sep}\n\n")
        f.write(f"Filename: {meta.get('filename', 'unknown')}\n")
        f.write(f"Total pages: {meta.get('n_pages', 0)}\n")
        f.write(f"Pages with extractable text: {meta.get('n_pages_with_text', 0)}\n")
        f.write(f"Pages with tables: {meta.get('n_tables_extracted', 0)}\n")
        f.write(f"Pages scanned/image-based: {meta.get('n_pages_scanned', 0)}\n")
        f.write(f"Statistical numbers extracted: {meta.get('n_statistical_numbers', 0)}\n")
        f.write(f"DataRecord objects created: {len(records)}\n")
        f.write(f"Anomaly flags: {len(flags)}\n\n")
        f.write("Extraction Warnings:\n")
        for w in pdf_extraction.get("extraction_warnings", []):
            f.write(f"  - {w}\n")
        if not pdf_extraction.get("extraction_warnings"):
            f.write("  (none)\n")
        f.write("\nFigure Mentions:\n")
        fig_count = 0
        for page in pdf_extraction.get("pages", []):
            for fm in page.get("figure_mentions", []):
                f.write(f"  Page {page['page_number']}: {fm['label']}\n")
                fig_count += 1
        if fig_count == 0:
            f.write("  (none detected)\n")
        f.write("\nTable Mentions:\n")
        tab_count = 0
        for page in pdf_extraction.get("pages", []):
            for tm in page.get("table_mentions", []):
                f.write(f"  Page {page['page_number']}: {tm['label']}\n")
                tab_count += 1
        if tab_count == 0:
            f.write("  (none detected)\n")
        f.write("\nItems Requiring Manual Extraction:\n")
        manual_items = 0
        for page in pdf_extraction.get("pages", []):
            if not page.get("has_text"):
                f.write(f"  Page {page['page_number']}: entire page (scanned/image)\n")
                manual_items += 1
            for fm in page.get("figure_mentions", []):
                f.write(f"  Page {page['page_number']}: figure {fm['figure_id']} (values not auto-extracted)\n")
                manual_items += 1
        if manual_items == 0:
            f.write("  (none identified)\n")
        f.write(f"\n{sep}\n")
        f.write("End of extraction log.\n")
    print(f"  PDF extraction log: {log_path}")


def _write_manual_extraction_template(paper_id, pdf_extraction, output_dir):
    """Create a CSV template for manual figure data entry."""
    csv_path = output_dir / f"manual_extraction_template_{paper_id}.csv"
    fieldnames = [
        "paper_id", "figure_id", "panel_id", "group", "x_label",
        "y_value", "error_type", "error_value", "sd", "sem", "n", "source", "notes",
    ]
    import csv as csvmod
    seen_figs = set()
    rows_to_write = []
    for page in pdf_extraction.get("pages", []):
        for fm in page.get("figure_mentions", []):
            fid = fm.get("figure_id", "")
            if fid and fid not in seen_figs:
                seen_figs.add(fid)
                rows_to_write.append({
                    "paper_id": paper_id,
                    "figure_id": fid,
                    "source": "manual_extraction_needed",
                    "notes": f"Values for {fm['label']} on page {page['page_number']} require manual entry",
                })
    if not seen_figs:
        rows_to_write.append({"paper_id": paper_id, "source": "manual_extraction_needed"})
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csvmod.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows_to_write)
    print(f"  Manual extraction template: {csv_path}")


def _run_detectors(records):
    """Run all anomaly detectors and return list of AnomalyFlag."""
    from fraud_screen.detectors.summary_stats import (
        check_sem_sd_n, check_repeated_error_values, check_impossible_or_suspicious_sem,
    )
    from fraud_screen.detectors.constant_relation import (
        detect_constant_offsets, detect_constant_ratios, detect_near_perfect_linear_relationship,
    )
    from fraud_screen.detectors.duplicate_vector import (
        detect_exact_duplicate_vectors, detect_rounded_duplicate_vectors,
        detect_similar_zscore_patterns,
    )
    from fraud_screen.detectors.digit_forensics import (
        check_terminal_digit_uniformity, check_digit_preference, check_benford_first_digit,
    )
    from fraud_screen.detectors.smoothness import (
        detect_overly_smooth_monotonic_trend, detect_low_residual_variance,
        detect_repeated_error_bars,
    )
    flags = []
    flags.extend(check_sem_sd_n(records))
    flags.extend(check_repeated_error_values(records))
    flags.extend(check_impossible_or_suspicious_sem(records))
    flags.extend(detect_constant_offsets(records))
    flags.extend(detect_constant_ratios(records))
    flags.extend(detect_near_perfect_linear_relationship(records))
    flags.extend(detect_exact_duplicate_vectors(records))
    flags.extend(detect_rounded_duplicate_vectors(records))
    flags.extend(detect_similar_zscore_patterns(records))
    flags.extend(check_terminal_digit_uniformity(records))
    flags.extend(check_digit_preference(records))
    flags.extend(check_benford_first_digit(records))
    flags.extend(detect_overly_smooth_monotonic_trend(records))
    flags.extend(detect_low_residual_variance(records))
    flags.extend(detect_repeated_error_bars(records))
    return flags


def _run_pdf_pipeline(input_path, paper_id, output_dir):
    """Run the fraud_screen pipeline on a PDF file."""
    print(f"\n  Processing PDF: {input_path.name}")
    pdf_extraction = read_pdf_file(input_path)
    records = convert_pdf_extractions_to_records(pdf_extraction, paper_id)
    records = tidy_records(records)
    flags = _run_detectors(records)
    report = calculate_risk_report(paper_id, flags)
    json_path = output_dir / f"{paper_id}_report.json"
    html_path = output_dir / f"{paper_id}_report.html"
    write_json_report(report, json_path)
    write_html_report(report, html_path)
    _write_extraction_log(pdf_extraction, paper_id, output_dir, records, flags)
    _write_manual_extraction_template(paper_id, pdf_extraction, output_dir)
    meta = pdf_extraction.get("metadata", {})
    sep = "=" * 60
    print(f"\n{sep}")
    print(f"  Fraud Screen Report (PDF) \u2014 {paper_id}")
    print(sep)
    print(f"  Pages: {meta.get('n_pages', 0)} "
          f"(text={meta.get('n_pages_with_text', 0)}, "
          f"scanned={meta.get('n_pages_scanned', 0)})")
    print(f"  Tables extracted: {meta.get('n_tables_extracted', 0)}")
    print(f"  Figure mentions: {meta.get('n_figure_mentions', 0)}")
    print(f"  Table mentions: {meta.get('n_table_mentions', 0)}")
    print(f"  Statistical numbers: {meta.get('n_statistical_numbers', 0)}")
    print(f"  Records created: {len(records)}")
    print(f"  Total Risk Score: {report.total_score}")
    print(f"  Risk Level:       {report.risk_level}")
    print(f"  Flags Found:      {len(report.flags)}")
    print(sep)
    print(f"  JSON report: {json_path}")
    print(f"  HTML report: {html_path}")
    print(f"{sep}\n")


def run_pipeline(
    input_path: str | Path,
    paper_id: str,
    output_dir: str | Path,
) -> None:
    """Run the full fraud_screen pipeline.

    Supports CSV, Excel, PDF, and folder input.
    """
    output_dir = Path(output_dir)
    input_path = Path(input_path)


    input_path = Path(input_path)

    # Folder input
    if input_path.is_dir():
        run_folder_pipeline(input_path, paper_id, output_dir)
        return

    suffix = input_path.suffix.lower()
    if suffix == ".csv":
        records = read_csv(input_path)
    elif suffix in (".xlsx", ".xls"):
        records = read_excel(input_path)
    elif suffix == ".pdf":
        _run_pdf_pipeline(input_path, paper_id, output_dir)
        return
    else:
        msg = f"Unsupported file type: {suffix}"
        raise ValueError(msg)

    for rec in records:
        rec.paper_id = paper_id

    records = tidy_records(records)

    flags = _run_detectors(records)

    report = calculate_risk_report(paper_id, flags)

    json_path = output_dir / f"{paper_id}_report.json"
    html_path = output_dir / f"{paper_id}_report.html"
    write_json_report(report, json_path)
    write_html_report(report, html_path)

    sep = "=" * 60
    print(f"\n{sep}")
    print(f"  Fraud Screen Report \u2014 {paper_id}")
    print(sep)
    print(f"  Total Risk Score: {report.total_score}")
    print(f"  Risk Level:       {report.risk_level}")
    print(f"  Flags Found:      {len(report.flags)}")
    print(sep)
    print(f"  JSON report: {json_path}")
    print(f"  HTML report: {html_path}")
    print(f"{sep}\n")


def main() -> None:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(
        description="fraud_screen: Screen for suspicious numerical patterns in scientific data."
    )
    parser.add_argument("--input", required=True, help="Path to input CSV, Excel, PDF, or folder")
    parser.add_argument("--paper-id", required=True, help="Paper identifier")
    parser.add_argument("--out", default="reports", help="Output directory for reports")
    args = parser.parse_args()

    run_pipeline(args.input, args.paper_id, args.out)


if __name__ == "__main__":
    main()
