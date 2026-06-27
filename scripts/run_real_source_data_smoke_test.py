#!/usr/bin/env python3
"""Real Source Data batch smoke test: test ingestion compatibility of real files.

For each .xlsx / .xls / .csv in --input-dir, runs the existing folder_pipeline
and reports whether files/sheets can be ingested, what was skipped, and why.

Outputs:
  real_source_data_compatibility_summary.csv
  real_source_data_compatibility_notes.md
"""

import csv, json, shutil, sys, tempfile, traceback
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fraud_screen.folder_pipeline import run_folder_pipeline


def run_real_source_data_smoke_test(input_dir: Path, output_dir: Path) -> list[dict]:
    """Process each file in input_dir and return summary rows.

    Each file is run in an isolated temp directory so one file's output
    cannot interfere with another's.
    """
    input_dir = Path(input_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    SUPPORTED = (".xlsx", ".xls", ".csv")
    files = sorted(
        f for f in input_dir.iterdir()
        if f.is_file() and f.suffix.lower() in SUPPORTED
    )
    if not files:
        print(f"No supported files ({', '.join(SUPPORTED)}) found in {input_dir}")
        return []

    results = []

    for fx in files:
        pid = fx.stem
        out = output_dir / pid
        out.mkdir(parents=True, exist_ok=True)

        print(f"  [{fx.suffix}] {fx.name}...", end=" ", flush=True)

        row = {
            "file_name": fx.name,
            "file_type": fx.suffix.lower(),
            "status": "success",
            "error_message": "",
            "total_sheets": "",
            "processed_sheets": "",
            "skipped_sheets": "",
            "error_sheets": "",
            "total_extracted_records": "",
            "numeric_cell_count_total": "",
            "html_report_generated": "no",
            "json_report_generated": "no",
            "source_data_inventory_generated": "no",
            "report_metadata_generated": "no",
            "main_skip_reasons": "",
            "needs_ingestion_review": "False",
            "notes": "",
        }

        try:
            if fx.suffix.lower() in (".xlsx", ".xls"):
                with tempfile.TemporaryDirectory() as td:
                    single = Path(td)
                    shutil.copy2(fx, single / fx.name)
                    run_folder_pipeline(single, pid, out, current_run=None)
            elif fx.suffix.lower() == ".csv":
                with tempfile.TemporaryDirectory() as td:
                    single = Path(td)
                    shutil.copy2(fx, single / fx.name)
                    run_folder_pipeline(single, pid, out, current_run=None)
        except Exception:
            row["status"] = "failed"
            row["error_message"] = traceback.format_exc(limit=-3)[:500]
            results.append(row)
            print("FAILED")
            continue

        # --- Collect results from output directory ---
        try:
            sdi_path = out / "source_data_inventory.csv"
            if sdi_path.exists():
                row["source_data_inventory_generated"] = "yes"
                with open(sdi_path, "r", encoding="utf-8-sig") as sf:
                    reader = csv.DictReader(sf)
                    sdi_rows = list(reader)
                sheets_total = len(sdi_rows)
                processed = sum(1 for r in sdi_rows if r.get("status", "") == "processed")
                skipped = sum(1 for r in sdi_rows if r.get("status", "").startswith("skipped"))
                errors = sum(1 for r in sdi_rows if r.get("status", "") == "error")
                row["total_sheets"] = sheets_total
                row["processed_sheets"] = processed
                row["skipped_sheets"] = skipped
                row["error_sheets"] = errors

                # Collect numeric cell counts
                num_total = 0
                for r in sdi_rows:
                    nc = r.get("numeric_cell_count", "")
                    try:
                        num_total += int(nc) if nc else 0
                    except ValueError:
                        pass
                row["numeric_cell_count_total"] = num_total

                # Collect main skip reasons
                skip_reasons = {}
                for r in sdi_rows:
                    sr = r.get("skip_reason", "").strip()
                    if sr:
                        skip_reasons[sr] = skip_reasons.get(sr, 0) + 1
                if skip_reasons:
                    row["main_skip_reasons"] = "; ".join(
                        f"{k} ({v})" for k, v in sorted(skip_reasons.items(),
                        key=lambda x: -x[1])
                    )
            else:
                row["total_sheets"] = 0
                row["processed_sheets"] = 0
                row["skipped_sheets"] = 0
                row["error_sheets"] = 0
                row["numeric_cell_count_total"] = 0

            # JSON report
            json_path = out / f"{pid}_anomaly_report.json"
            if json_path.exists():
                row["json_report_generated"] = "yes"
                with open(json_path, "r", encoding="utf-8") as jf:
                    rpt = json.load(jf)
                inv_sum = rpt.get("inventory_summary", {}) or {}
                # Override with more accurate counts from JSON if available
                if inv_sum.get("total_extracted_records", 0) > 0:
                    row["total_extracted_records"] = inv_sum.get("total_extracted_records", "")
                elif inv_sum.get("processed_sheets", 0) > 0:
                    row["total_extracted_records"] = ""
                else:
                    row["total_extracted_records"] = ""

            # HTML report
            html_path = out / f"{pid}_fraud_screening_report.html"
            if html_path.exists():
                row["html_report_generated"] = "yes"

            # Report metadata
            meta_path = out / f"{pid}_report_metadata.csv"
            if meta_path.exists():
                row["report_metadata_generated"] = "yes"

            # Determine needs_ingestion_review
            needs_review = (
                row["status"] == "failed"
                or (row["total_extracted_records"] == "" or (
                    isinstance(row["total_extracted_records"], (int, str))
                    and str(row["total_extracted_records"]).strip() == "0"
                ))
                or (row["processed_sheets"] == 0 and row["total_sheets"] > 0)
                or (row["error_sheets"] > 0)
                or (row["skipped_sheets"] == row["total_sheets"] and row["total_sheets"] > 0)
            )
            row["needs_ingestion_review"] = "True" if needs_review else "False"

            # Upgrade status if warnings
            if row["status"] == "success":
                if (row["skipped_sheets"] and int(row["skipped_sheets"]) > 0):
                    row["status"] = "success_with_warnings"

            print(f"{row['status']} ({row['processed_sheets']}/{row['total_sheets']} sheets)")
        except Exception as exc:
            row["status"] = "failed"
            row["error_message"] = f"Post-processing error: {exc}"
            print(f"POST-ERROR: {exc}")

        results.append(row)

    return results


def write_summary_csv(results: list[dict], path: Path) -> None:
    """Write the compatibility summary CSV."""
    fields = [
        "file_name", "file_type", "status", "error_message",
        "total_sheets", "processed_sheets", "skipped_sheets", "error_sheets",
        "total_extracted_records", "numeric_cell_count_total",
        "html_report_generated", "json_report_generated",
        "source_data_inventory_generated", "report_metadata_generated",
        "main_skip_reasons", "needs_ingestion_review", "notes",
    ]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(results)
    print(f"\nSummary CSV: {path}")


def write_notes_md(results: list[dict], path: Path) -> None:
    """Write the compatibility notes Markdown file."""
    total = len(results)
    success = sum(1 for r in results if r["status"] == "success")
    warn = sum(1 for r in results if r["status"] == "success_with_warnings")
    failed = sum(1 for r in results if r["status"] == "failed")
    needs_review = sum(1 for r in results if r.get("needs_ingestion_review") == "True")

    lines = []
    lines.append("# Real Source Data Compatibility Smoke Test")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(f"- Total files tested: {total}")
    lines.append(f"- Success: {success}")
    lines.append(f"- Success with warnings: {warn}")
    lines.append(f"- Failed: {failed}")
    lines.append(f"- Files needing ingestion review: {needs_review}")
    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append("This smoke test checks whether real Source Data files can be ingested and summarized.")
    lines.append("It does not validate research integrity conclusions.")
    lines.append("A skipped sheet does not imply data problems; it only means the sheet was not included in numerical screening.")
    lines.append("")
    lines.append("## Files needing review")
    lines.append("")

    review_files = [r for r in results if r.get("needs_ingestion_review") == "True"]
    if review_files:
        for r in review_files:
            reasons = []
            if r["status"] == "failed":
                reasons.append("pipeline error")
            tot = r.get("total_extracted_records", "")
            if not tot or (isinstance(tot, str) and tot.strip() in ("", "0")):
                reasons.append("zero extracted records")
            if r.get("processed_sheets") == 0 and r.get("total_sheets", 0) > 0:
                reasons.append("zero processed sheets")
            if r.get("error_sheets", 0) > 0:
                reasons.append(f"{r['error_sheets']} sheet errors")
            if r.get("skipped_sheets") == r.get("total_sheets") and r.get("total_sheets", 0) > 0:
                reasons.append("all sheets skipped")

            lines.append(f"- **{r['file_name']}** — {'; '.join(reasons)}")
            if r.get("main_skip_reasons"):
                lines.append(f"  - Skip reasons: {r['main_skip_reasons']}")
            if r.get("error_message"):
                lines.append(f"  - Error: {r['error_message'][:200]}")
    else:
        lines.append("(none)")

    lines.append("")

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"Notes MD: {path}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(
        description="Real Source Data batch smoke test for ingestion compatibility."
    )
    parser.add_argument(
        "--input-dir", required=True,
        help="Directory containing real .xlsx / .xls / .csv files to test."
    )
    parser.add_argument(
        "--output-dir", required=True,
        help="Output directory for per-file results and summary CSV/notes."
    )
    args = parser.parse_args()

    results = run_real_source_data_smoke_test(args.input_dir, args.output_dir)
    if not results:
        sys.exit(0)

    out_dir = Path(args.output_dir)
    write_summary_csv(results, out_dir / "real_source_data_compatibility_summary.csv")
    write_notes_md(results, out_dir / "real_source_data_compatibility_notes.md")

    total = len(results)
    success = sum(1 for r in results if r["status"] == "success")
    warn = sum(1 for r in results if r["status"] == "success_with_warnings")
    failed = sum(1 for r in results if r["status"] == "failed")
    print(f"\n=== Smoke test complete ===")
    print(f"Files: {total}, Success: {success}, Warnings: {warn}, Failed: {failed}")
