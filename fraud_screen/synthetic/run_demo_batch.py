"""Demo batch runner: generate synthetic data, run batch, analyze results."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from fraud_screen.synthetic.generate_synthetic_batch import (
    generate_paper_folder, CASE_TYPES,
)


def _load_ground_truth(folder: Path) -> dict | None:
    gt = folder / "ground_truth.json"
    if gt.exists():
        with open(gt, "r", encoding="utf-8") as f:
            return json.load(f)
    return None


def _detector_key(description: str) -> str:
    """Map a flag description or detector name to a canonical key."""
    d = description.lower()
    if "exact duplicate" in d: return "exact_duplicate_vector"
    if "rounded duplicate" in d: return "rounded_duplicate"
    if "constant offset" in d: return "constant_offset"
    if "constant ratio" in d: return "constant_ratio"
    if "inconsistent sem" in d or "sem_sd_n" in d: return "sem_sd_n_inconsistent"
    if "terminal digit" in d or "digit preference" in d: return "terminal_digit_anomaly"
    if "smooth" in d and "trend" in d: return "smooth_trend"
    if "low residual" in d: return "low_residual_variance"
    if "z-score" in d: return "zscore_pattern"
    if "near-perfect linear" in d: return "near_perfect_linear"
    if "linear relationship" in d: return "near_perfect_linear"
    if "benford" in d: return "benford_anomaly"
    if "impossible" in d or "suspicious sem" in d: return "sem_impossible"
    if "repeated error" in d: return "repeated_error"
    return "other"


def analyze_performance(batch_dir: Path) -> list[dict]:
    """Compare detected flags against ground truth for each paper."""
    rows: list[dict] = []
    summary_path = batch_dir / "batch_summary.csv"

    if not summary_path.exists():
        print(f"  Warning: no batch_summary.csv found in {batch_dir}")
        return rows

    # For each paper in the batch output
    for paper_dir in sorted(batch_dir.iterdir()):
        if not paper_dir.is_dir():
            continue
        gt = _load_ground_truth(paper_dir)
        if gt is None:
            continue

        paper_id = gt["paper_id"]
        case_type = gt["case_type"]
        inserted = gt.get("inserted_anomalies", [])

        # Load anomaly report
        report_path = paper_dir / f"{paper_id}_anomaly_report.json"
        detected_flags = []
        if report_path.exists():
            with open(report_path, "r", encoding="utf-8") as f:
                report = json.load(f)
            detected_flags = report.get("flags", [])

        detected_detectors = set()
        for flag in detected_flags:
            desc = flag.get("description", "")
            det = flag.get("detector", "")
            key = _detector_key(desc) or _detector_key(det)
            detected_detectors.add(key)

        # Compare
        for anomaly in inserted:
            det_key = anomaly
            if anomaly == "exact_duplicate_vector":
                det_key = "exact_duplicate_vector"
                detected = any(
                    "exact duplicate" in (f.get("description","") or f.get("detector",""))
                    for f in detected_flags
                )
            elif anomaly == "constant_offset":
                detected = any(
                    "constant offset" in (f.get("description","") or f.get("detector",""))
                    for f in detected_flags
                )
            elif anomaly == "constant_ratio":
                detected = any(
                    "constant ratio" in (f.get("description","") or f.get("detector",""))
                    for f in detected_flags
                )
            elif anomaly == "sem_sd_n_inconsistent":
                detected = any(
                    "inconsistent sem" in f.get("description","").lower()
                    for f in detected_flags
                )
            elif anomaly == "terminal_digit_anomaly":
                detected = any(
                    "terminal digit" in f.get("description","").lower()
                    for f in detected_flags
                )
            elif anomaly == "smooth_trend":
                detected = any(
                    "smooth" in f.get("description","").lower()
                    for f in detected_flags
                )
            else:
                detected = det_key in detected_detectors

            rows.append({
                "paper_id": paper_id,
                "case_type": case_type,
                "inserted_anomaly_type": anomaly,
                "detected": "yes" if detected else "no",
                "expected_detector": anomaly,
                "detected_detector": "|".join(sorted(detected_detectors)),
                "true_positive": "yes" if detected else "no",
                "false_negative": "no" if detected else "yes",
                "false_positive": "no",
                "notes": "",
            })

        # Check for false positives (detected but not inserted)
        for det in detected_detectors:
            if det not in inserted and det not in ("other",):
                rows.append({
                    "paper_id": paper_id,
                    "case_type": case_type,
                    "inserted_anomaly_type": "none",
                    "detected": "yes",
                    "expected_detector": "none",
                    "detected_detector": det,
                    "true_positive": "no",
                    "false_negative": "no",
                    "false_positive": "yes",
                    "notes": f"Unexpected detection: {det}",
                })

    return rows


def write_performance_csv(rows: list[dict], path: Path):
    """Write detector performance against ground truth."""
    fn = [
        "paper_id", "case_type", "inserted_anomaly_type",
        "expected_detector", "detected", "detected_detector",
        "true_positive", "false_negative", "false_positive", "notes",
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fn, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main():
    parser = argparse.ArgumentParser(
        description="Run full demo batch: generate data, process, analyze.")
    parser.add_argument("--out", default="reports/demo_batch_001",
                        help="Output directory")
    parser.add_argument("--num-papers", type=int, default=20,
                        help="Number of synthetic papers")
    parser.add_argument("--seed", type=int, default=42,
                        help="Random seed")
    args = parser.parse_args()

    output_dir = Path(args.out)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. Generate synthetic data
    data_dir = output_dir / "synthetic_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    print(f"Generating {args.num_papers} synthetic papers...")

    from fraud_screen.synthetic.generate_synthetic_batch import generate_paper_folder, CASE_TYPES
    for idx in range(1, args.num_papers + 1):
        paper_id = f"synthetic_paper_{idx:03d}"
        case_type = CASE_TYPES[idx % len(CASE_TYPES)]
        seed = args.seed + idx * 100
        generate_paper_folder(data_dir, paper_id, case_type, seed)
    print(f"  Generated {args.num_papers} papers in {data_dir}")

    # 2. Run batch pipeline
    import subprocess
    batch_out = output_dir / "batch_results"
    print(f"Running batch pipeline...")

    result = subprocess.run(
        [
            sys.executable, "-m", "fraud_screen.batch",
            "--input-root", str(data_dir),
            "--out", str(batch_out),
            "--batch-id", "demo_batch",
            "--force", "true",
        ],
        capture_output=True, text=True,
        timeout=600,
    )
    print(result.stdout[-1000:] if len(result.stdout) > 1000 else result.stdout)
    if result.stderr:
        # Suppress numpy warnings from stderr
        clean_stderr = "\\n".join(
            l for l in result.stderr.split("\\n")
            if "RuntimeWarning" not in l and "divide" not in l
        )
        if clean_stderr.strip():
            print(clean_stderr[:500])

    # 3. Analyze performance against ground truth
    print(f"Analyzing detector performance...")
    perf_rows = analyze_performance(batch_out)
    perf_path = output_dir / "detector_performance_against_ground_truth.csv"
    write_performance_csv(perf_rows, perf_path)

    # 4. Compute summary statistics
    tp = sum(1 for r in perf_rows if r["true_positive"] == "yes")
    fn = sum(1 for r in perf_rows if r["false_negative"] == "yes")
    fp = sum(1 for r in perf_rows if r["false_positive"] == "yes")
    total_anomalies = fn + tp
    recall = tp / total_anomalies if total_anomalies > 0 else 0.0

    print(f"\\n{'='*60}")
    print(f"  Demo Batch Complete")
    print(f"{'='*60}")
    print(f"  Papers generated:  {args.num_papers}")
    print(f"  Total anomalies:   {total_anomalies}")
    print(f"  True positives:    {tp}")
    print(f"  False negatives:   {fn} (recall: {recall:.1%})")
    print(f"  False positives:   {fp}")
    print(f"{'='*60}")
    print(f"  Performance CSV: {perf_path}")
    print(f"  Batch summary:   {batch_out / 'batch_summary.csv'}")
    print(f"  Batch index:     {batch_out / 'index.html'}")
    print(f"{'='*60}\\n")


if __name__ == "__main__":
    main()
