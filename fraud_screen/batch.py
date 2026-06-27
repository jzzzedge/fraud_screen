"""Batch processing module for fraud_screen.

Handles scanning a root folder of paper subdirectories,
processing each one with error isolation, resume/force modes,
and generating aggregate batch reports.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

BATCH_ID = "batch_auto"
BATCH_EXPECTED_FILES = ["anomaly_report.json", "fraud_screening_report.html"]


def scan_batch_folder(root: Path) -> list[dict]:
    """Scan root folder and return a manifest of paper subdirectories.
    Each non-hidden subdirectory is treated as a paper."""
    manifest: list[dict] = []
    for child in sorted(root.iterdir()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        paper_id = child.name
        excel_ct = sum(1 for f in child.rglob("*.xlsx") if f.is_file())
        pdf_ct = sum(1 for f in child.rglob("*.pdf") if f.is_file())
        csv_ct = sum(1 for f in child.rglob("*.csv") if f.is_file())
        has_sd = any("source data" in f.name.lower() for f in child.rglob("*.xlsx"))
        has_st = any("supplementary" in f.name.lower() for f in child.rglob("*.xlsx"))
        manifest.append({
            "paper_id": paper_id,
            "paper_folder": str(child),
            "file_count": excel_ct + pdf_ct + csv_ct,
            "excel_count": excel_ct,
            "pdf_count": pdf_ct,
            "csv_count": csv_ct,
            "has_source_data": "yes" if has_sd else "no",
            "has_supplementary_tables": "yes" if has_st else "no",
        })
    return manifest


def is_paper_completed(paper_id: str, output_dir: Path) -> bool:
    """Check if a paper has already been processed successfully."""
    paper_out = output_dir / paper_id
    if not paper_out.is_dir():
        return False
    for fname in BATCH_EXPECTED_FILES:
        found = list(paper_out.glob(f"*{fname}")) or list(paper_out.glob(f"{paper_id}_{fname}"))
        if not found:
            return False
    return True


def process_single_paper(
    paper_folder: Path,
    paper_id: str,
    output_dir: Path,
    force: bool = False,
) -> dict:
    """Process one paper folder with error isolation."""
    paper_out = output_dir / paper_id
    paper_out.mkdir(parents=True, exist_ok=True)
    errors_dir = output_dir / "errors"
    errors_dir.mkdir(parents=True, exist_ok=True)

    start_time = datetime.now()
    result = {
        "paper_id": paper_id,
        "paper_folder": str(paper_folder),
        "status": "failed",
        "total_numeric_records": 0,
        "total_flags": 0,
        "total_score": 0,
        "risk_level": "",
        "high_confidence_count": 0,
        "medium_confidence_count": 0,
        "low_confidence_count": 0,
        "top_detector": "",
        "top_figure": "",
        "top_sheet": "",
        "html_report_path": "",
        "json_report_path": "",
        "manual_review_path": "",
        "start_time": start_time.isoformat(),
        "end_time": "",
        "error_message": "",
    }

    try:
        from fraud_screen.folder_pipeline import run_folder_pipeline
        run_folder_pipeline(paper_folder, paper_id, paper_out)

        # Read results from generated JSON
        json_path = paper_out / f"{paper_id}_anomaly_report.json"
        if json_path.exists():
            with open(json_path, "r", encoding="utf-8-sig") as f:
                report = json.load(f)
            result["status"] = "completed"
            result["total_flags"] = len(report.get("flags", []))
            result["total_score"] = report.get("total_score", 0)
            result["risk_level"] = report.get("risk_level", "")
            # Read fraud inventory for confidence counts
            inv_path = paper_out / f"{paper_id}_suspected_fabricated_data_inventory.csv"
            if inv_path.exists():
                with open(inv_path, "r", encoding="utf-8-sig") as f:
                    reader = csv.reader(f)
                    for row in reader:
                        if "高优先级" in row[0] if len(row) > 1 else "":
                            try: result["high_confidence_count"] = int(row[1])
                            except: pass
                        elif "中优先级" in row[0] or "中优先级" in row[0]:
                            try: result["medium_confidence_count"] = int(row[1])
                            except: pass
                        elif "低置信" in row[0]:
                            try: result["low_confidence_count"] = int(row[1])
                            except: pass

            # Extract top detector and figure from flags
            flags = report.get("flags", [])
            if flags:
                top = max(flags, key=lambda f: f.get("risk_points", 0))
                result["top_detector"] = top.get("detector", "")
                result["top_figure"] = top.get("figure_id", "")

            result["html_report_path"] = str(paper_out / f"{paper_id}_fraud_screening_report.html")
            result["json_report_path"] = str(json_path)
            result["manual_review_path"] = str(paper_out / f"{paper_id}_manual_review_priority.csv")

            # Count total records from extraction CSV
            csv_path = paper_out / f"{paper_id}_all_extracted_records.csv"
            if csv_path.exists():
                with open(csv_path, "r", encoding="utf-8-sig") as f:
                    result["total_numeric_records"] = sum(1 for _ in f) - 1  # minus header

        result["end_time"] = datetime.now().isoformat()

    except Exception as exc:
        tb = traceback.format_exc()
        result["status"] = "failed"
        result["end_time"] = datetime.now().isoformat()
        result["error_message"] = str(exc)[:500]
        # Write error file
        error_path = errors_dir / f"{paper_id}_error.txt"
        with open(error_path, "w", encoding="utf-8-sig") as ef:
            ef.write(f"paper_id: {paper_id}\n")
            ef.write(f"error_type: {type(exc).__name__}\n")
            ef.write(f"error_message: {exc}\n")
            ef.write(f"traceback:\n{tb}\n")
            ef.write("suggested_fix: Check file formats, paths, and permissions.\n")

    return result


def generate_batch_summary(results: list[dict], output_dir: Path) -> None:
    """Generate batch summary CSV from all paper results."""
    path = output_dir / "batch_summary.csv"
    fieldnames = [
        "paper_id", "status", "total_numeric_records", "total_flags",
        "total_score", "risk_level", "high_confidence_count",
        "medium_confidence_count", "low_confidence_count",
        "top_detector", "top_figure", "html_report_path",
        "json_report_path", "manual_review_path", "error_message",
    ]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for r in results:
            writer.writerow(r)
    print(f"  Batch summary: {path}")


def generate_batch_index(results: list[dict], output_dir: Path) -> None:
    """Generate batch HTML index report."""
    completed = [r for r in results if r["status"] == "completed"]
    failed = [r for r in results if r["status"] == "failed"]
    level_counts = {"no obvious anomaly detected": 0, "low anomaly signal": 0,
                    "moderate anomaly signal": 0, "high anomaly signal": 0,
                    "very high anomaly signal": 0, "": 0}
    for r in completed:
        lvl = r.get("risk_level", "")
        level_counts[lvl] = level_counts.get(lvl, 0) + 1

    top20_score = sorted(completed, key=lambda r: -r["total_score"])[:20]
    top20_high = sorted(completed, key=lambda r: -r["high_confidence_count"])[:20]

    html = []
    html.append("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='UTF-8'>")
    html.append("<title>Batch Fraud Screening Report</title>")
    html.append("<style>body{font-family:sans-serif;max-width:1200px;margin:2rem auto;padding:1rem}")
    html.append("h1{border-bottom:3px solid #b71c1c}.summary{display:flex;flex-wrap:wrap;gap:1rem;margin:1.5rem 0}")
    html.append(".box{background:#f5f5f5;padding:1rem;border-radius:8px;flex:1;min-width:120px}")
    html.append(".box h3{margin:0;font-size:0.85rem;color:#555}.box .val{font-size:1.6rem;font-weight:bold}")
    html.append("table{width:100%;border-collapse:collapse;margin:1rem 0}")
    html.append("th,td{text-align:left;padding:0.5rem;border-bottom:1px solid #ddd}")
    html.append("th{background:#f0f0f0}.failed{color:#c62828}.risk-4{color:#b71c1c}.risk-3{color:#c62828}")
    html.append(".disclaimer{background:#fff3e0;border-left:4px solid #ff9800;padding:1rem;margin:2rem 0}")
    html.append(".severity-high{background:#ffebee}.severity-medium{background:#fff3e0}")
    html.append("</style></head><body>")

    html.append(f"<h1>\\u6279\\u91cf\\u7b5b\\u67e5\\u62a5\\u544a</h1>")
    html.append(f"<p>\\u751f\\u6210\\u65f6\\u95f4: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>")

    html.append("<div class='summary'>")
    html.append(f"<div class='box'><h3>\\u603b\\u8bba\\u6587\\u6570</h3><div class='val'>{len(results)}</div></div>")
    html.append(f"<div class='box'><h3>\\u6210\\u529f\\u5904\\u7406</h3><div class='val'>{len(completed)}</div></div>")
    html.append(f"<div class='box'><h3>\\u5904\\u7406\\u5931\\u8d25</h3><div class='val failed'>{len(failed)}</div></div>")
    html.append("</div>")

    html.append("<h2>\\u98ce\\u9669\\u7b49\\u7ea7\\u5206\\u5e03</h2><table><tr><th>\\u7b49\\u7ea7</th><th>\\u6570\\u91cf</th></tr>")
    for lvl, cnt in level_counts.items():
        label = lvl if lvl else "unknown"
        html.append(f"<tr><td>{label}</td><td>{cnt}</td></tr>")
    html.append("</table>")

    html.append("<h2>\\u9ad8\\u7f6e\\u4fe1\\u5ea6\\u6807\\u8bb0\\u6700\\u591a\\u7684\\u8bba\\u6587 (Top 20)</h2>")
    html.append("<table><tr><th>\\u6392\\u540d</th><th>\\u8bba\\u6587</th><th>\\u9ad8\\u7f6e\\u4fe1\\u5ea6</th><th>\\u603b\\u5206</th><th>\\u62a5\\u544a</th></tr>")
    for rank, r in enumerate(top20_high, 1):
        hrep = r.get("html_report_path", "")
        link = f"<a href='{r['paper_id']}/{r['paper_id']}_fraud_screening_report.html'>HTML</a>" if hrep else ""
        html.append(f"<tr class='severity-{'high' if r['high_confidence_count'] > 0 else 'medium'}'><td>{rank}</td><td>{r['paper_id']}</td><td>{r['high_confidence_count']}</td><td>{r['total_score']}</td><td>{link}</td></tr>")
    html.append("</table>")

    html.append("<h2>\\u603b\\u5206\\u6700\\u9ad8\\u7684\\u8bba\\u6587 (Top 20)</h2>")
    html.append("<table><tr><th>\\u6392\\u540d</th><th>\\u8bba\\u6587</th><th>\\u603b\\u5206</th><th>\\u98ce\\u9669\\u7b49\\u7ea7</th><th>\\u5f02\\u5e38\\u6570</th><th>\\u62a5\\u544a</th></tr>")
    for rank, r in enumerate(top20_score, 1):
        link = f"<a href='{r['paper_id']}/{r['paper_id']}_fraud_screening_report.html'>HTML</a>"
        html.append(f"<tr><td>{rank}</td><td>{r['paper_id']}</td><td>{r['total_score']}</td><td>{r['risk_level']}</td><td>{r['total_flags']}</td><td>{link}</td></tr>")
    html.append("</table>")

    if failed:
        html.append("<h2>\\u5904\\u7406\\u5931\\u8d25\\u7684\\u8bba\\u6587</h2>")
        html.append("<table><tr><th>\\u8bba\\u6587</th><th>\\u9519\\u8bef\\u4fe1\\u606f</th></tr>")
        for r in failed:
            html.append(f"<tr class='severity-high'><td>{r['paper_id']}</td><td>{r['error_message'][:100]}</td></tr>")
        html.append("</table>")

    html.append("<div class='disclaimer'><strong>\\u91cd\\u8981\\u58f0\\u660e\\uff1a</strong>\\u7edf\\u8ba1\\u5f02\\u5e38\\u4e0d\\u7b49\\u4e8e\\u5b66\\u672f\\u4e0d\\u7aef\\u8bc1\\u636e\\u3002\\u672c\\u62a5\\u544a\\u4ec5\\u7528\\u4e8e\\u79d1\\u7814\\u8bda\\u4fe1\\u521d\\u7b5b\\u548c\\u4eba\\u5de5\\u590d\\u6838\\u4f18\\u5148\\u7ea7\\u6392\\u5e8f\\u3002</div>")
    html.append("</body></html>")

    idx_path = output_dir / "index.html"
    with open(idx_path, "w", encoding="utf-8-sig") as f:
        f.write("\\n".join(html))
    print(f"  Batch index: {idx_path}")


def main() -> None:
    """Batch processing CLI entry point."""
    parser = argparse.ArgumentParser(
        description="fraud_screen batch: Process multiple paper folders."
    )
    parser.add_argument("--input-root", required=True, help="Root folder containing paper subdirectories")
    parser.add_argument("--out", default="reports/batch_run", help="Output directory for batch reports")
    parser.add_argument("--batch-id", default="batch_auto", help="Batch identifier")
    parser.add_argument("--resume", default="true", choices=["true", "false"], help="Skip already-processed papers")
    parser.add_argument("--force", default="false", choices=["true", "false"], help="Reprocess all papers")
    parser.add_argument("--config", default="", help="Path to config JSON")
    parser.add_argument("--only-papers", default="", help="Comma-separated paper IDs")
    parser.add_argument("--skip-papers", default="", help="Comma-separated paper IDs to skip")
    parser.add_argument("--max-papers", type=int, default=0, help="Max papers to process")
    parser.add_argument("--workers", type=int, default=1, help="Parallel workers")
    args = parser.parse_args()

    root = Path(args.input_root).resolve()
    if not root.is_dir():
        print(f"Error: input root not found: {root}", file=sys.stderr)
        sys.exit(1)

    output_dir = Path(args.out).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    batch_id = args.batch_id
    resume = args.resume.lower() == "true"
    force = args.force.lower() == "true"

    # Scan manifest
    print(f"\\n{'='*60}")
    print(f"  Batch screening: {batch_id}")
    print(f"  Input root:     {root}")
    print(f"  Output dir:     {output_dir}")
    print(f"  Resume:         {resume}  Force: {force}")
    print(f"{'='*60}\\n")

    manifest = scan_batch_folder(root)
    print(f"Found {len(manifest)} paper folders:")
    for m in manifest:
        print(f"  {m['paper_id']}: {m['file_count']} files ({m['excel_count']} Excel, {m['pdf_count']} PDF)")

    # Write manifest
    manifest_path = output_dir / "batch_manifest.csv"
    if not manifest_path.parent.exists():
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with open(manifest_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "batch_id", "paper_id", "paper_folder", "file_count",
            "excel_count", "pdf_count", "csv_count",
            "has_source_data", "has_supplementary_tables",
            "status", "start_time", "end_time", "error_message",
        ])
        writer.writeheader()
        for m in manifest:
            m["batch_id"] = batch_id
            m["status"] = "pending"
            m["start_time"] = ""
            m["end_time"] = ""
            m["error_message"] = ""
            writer.writerow(m)
    print(f"  Manifest: {manifest_path}")


    only_lst = [x.strip() for x in args.only_papers.split(",")] if args.only_papers else []
    skip_lst = [x.strip() for x in args.skip_papers.split(",")] if args.skip_papers else []
    filtered_m = []
    for m in manifest:
        pid = m["paper_id"]
        if only_lst and pid not in only_lst: continue
        if pid in skip_lst: continue
        filtered_m.append(m)
    if args.max_papers > 0:
        filtered_m = filtered_m[:args.max_papers]
    filtered_count = len(manifest) - len(filtered_m)
    if filtered_count:
        print(f"Filtered: {len(filtered_m)} to process, {filtered_count} skipped")
    results: list[dict] = []
    for m in filtered_m:
        paper_id = m["paper_id"]
        paper_folder = Path(m["paper_folder"])

        if resume and not force and is_paper_completed(paper_id, output_dir):
            print(f"  SKIP {paper_id}: already processed (use --force true to reprocess)")
            # Still try to read previous results
            result = {
                "paper_id": paper_id,
                "status": "skipped",
                "total_numeric_records": 0,
                "total_flags": 0,
                "total_score": 0,
                "risk_level": "",
                "high_confidence_count": 0,
                "medium_confidence_count": 0,
                "low_confidence_count": 0,
                "top_detector": "",
                "top_figure": "",
                "html_report_path": str(output_dir / paper_id / f"{paper_id}_fraud_screening_report.html"),
                "json_report_path": str(output_dir / paper_id / f"{paper_id}_anomaly_report.json"),
                "manual_review_path": str(output_dir / paper_id / f"{paper_id}_manual_review_priority.csv"),
                "error_message": "",
            }
            # Try to load previous results for skipped papers
            jp = output_dir / paper_id / f"{paper_id}_anomaly_report.json"
            if jp.exists():
                try:
                    with open(jp, "r", encoding="utf-8-sig") as f:
                        rpt = json.load(f)
                    result["total_flags"] = len(rpt.get("flags", []))
                    result["total_score"] = rpt.get("total_score", 0)
                    result["risk_level"] = rpt.get("risk_level", "")
                except: pass
            results.append(result)
            continue

        print(f"  Processing {paper_id}...", end=" ")
        result = process_single_paper(paper_folder, paper_id, output_dir, force=force)
        results.append(result)
        status_icon = "\\u2714" if result["status"] == "completed" else "\\u2716"
        print(f"{status_icon} flags={result['total_flags']} score={result['total_score']}")

    # Generate batch outputs
    generate_batch_summary(results, output_dir)
    generate_batch_index(results, output_dir)

    # Print final summary
    completed = [r for r in results if r["status"] == "completed"]
    failed = [r for r in results if r["status"] == "failed"]
    skipped = [r for r in results if r["status"] == "skipped"]
    print(f"\\n{'='*60}")
    print(f"  Batch {batch_id} complete")
    print(f"  Total: {len(results)}  Completed: {len(completed)}  "
          f"Skipped: {len(skipped)}  Failed: {len(failed)}")
    print(f"  Output: {output_dir}")
    print(f"{'='*60}\\n")


if __name__ == "__main__":
    main()
