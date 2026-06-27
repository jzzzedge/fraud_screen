#!/usr/bin/env python3
"""Benchmark: run controlled sample test sheets through folder_pipeline."""

import csv, os, sys, json
from pathlib import Path

# Allow running as: python scripts/run_controlled_benchmark.py from project root
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

def run_controlled_benchmark(input_dir: str, output_dir: str = None):
    """Run each .xlsx in input_dir through folder_pipeline and write summary CSV."""
    from fraud_screen.folder_pipeline import run_folder_pipeline
    from fraud_screen.reporting.fraud_report import classify_confidence

    input_dir = Path(input_dir)
    output_dir = Path(output_dir or input_dir / "benchmark_output")
    output_dir.mkdir(parents=True, exist_ok=True)

    results = []
    xlsx_files = sorted(input_dir.glob("*.xlsx")) + sorted(input_dir.glob("*.xls"))
    if not xlsx_files:
        print(f"No Excel files found in {input_dir}")
        return

    for fx in xlsx_files:
        paper_id = fx.stem
        out = output_dir / paper_id
        out.mkdir(parents=True, exist_ok=True)
        print(f"  Processing: {fx.name}...", end=" ")
        try:
            # Isolate each sample so one run cannot accidentally ingest other benchmark files.
            import shutil, tempfile
            with tempfile.TemporaryDirectory() as td:
                single_dir = Path(td)
                shutil.copy2(fx, single_dir / fx.name)
                run_folder_pipeline(single_dir, paper_id, out, current_run=None)
            json_path = out / f"{paper_id}_anomaly_report.json"
            flags = []
            detectors = set()
            high_priority = 0
            medium_priority = 0
            low_priority = 0
            weak_flag_count = 0
            if json_path.exists():
                with open(json_path, "r", encoding="utf-8") as f:
                    rpt = json.load(f)
                flags = rpt.get("flags", [])
                detectors = {f.get("detector", "") for f in flags}
                # Count by priority and weak evidence
                for fl in flags:
                    ev = fl.get("evidence", {}) or {}
                    if ev.get("evidence_strength") == "weak":
                        weak_flag_count += 1
                # Use confidence levels from classify_confidence
                from fraud_screen.models.schemas import AnomalyFlag
                for fl in flags:
                    af = AnomalyFlag(**fl)
                    conf_level, _ = classify_confidence(af)
                    if conf_level == "high":
                        high_priority += 1
                    elif conf_level == "medium":
                        medium_priority += 1
                    else:
                        low_priority += 1
            only_weak = (len(flags) > 0) and (weak_flag_count == len(flags))
            # False positive severity for clean control samples
            is_clean = "clean" in paper_id.lower() or "control" in paper_id.lower()
            if is_clean:
                if len(flags) == 0:
                    fp_severity = "none"
                elif only_weak:
                    fp_severity = "low"
                elif medium_priority > 0:
                    fp_severity = "medium"
                else:
                    fp_severity = "high"
            else:
                fp_severity = ""
            expected = _guess_expected_detector(paper_id)
            hit = expected and any(expected in d for d in detectors) if expected else None
            results.append({
                "file": fx.name,
                "status": "ok",
                "flags_count": len(flags),
                "detectors_triggered": ";".join(sorted(detectors)),
                "expected_detector": expected or "",
                "hit_expected": "yes" if hit else ("no" if expected else "n/a"),
                "high_priority_count": high_priority,
                "medium_priority_count": medium_priority,
                "low_priority_count": low_priority,
                "weak_flag_count": weak_flag_count,
                "only_weak_flags": "yes" if only_weak else "no",
                "false_positive_severity": fp_severity,
                "notes": "",
            })
            status = "OK" if not expected or hit else "MISS"
            print(f"{status} ({len(flags)} flags)")
        except Exception as e:
            results.append({
                "file": fx.name,
                "status": "error",
                "flags_count": 0,
                "detectors_triggered": "",
                "expected_detector": _guess_expected_detector(paper_id) or "",
                "hit_expected": "error",
                "notes": str(e)[:200],
            })
            print(f"ERROR: {e}")

    summary_path = output_dir / "controlled_benchmark_summary.csv"
    with open(summary_path, "w", newline="", encoding="utf-8-sig") as f2:
        fn = ["file","status","flags_count","detectors_triggered","expected_detector","hit_expected","high_priority_count","medium_priority_count","low_priority_count","weak_flag_count","only_weak_flags","false_positive_severity","notes"]
        w = csv.DictWriter(f2, fieldnames=fn)
        w.writeheader()
        w.writerows(results)
    total = len(results)
    ok_count = sum(1 for r in results if r["status"]=="ok" and (r["hit_expected"]=="yes" or r["expected_detector"]==""))
    fail_count = sum(1 for r in results if r["hit_expected"]=="no")
    err_count = sum(1 for r in results if r["status"]=="error")
    print(f"\nBenchmark summary: {summary_path}")
    print(f"Total: {total}, Pass: {ok_count}, Fail: {fail_count}, Error: {err_count}")

def _guess_expected_detector(paper_id: str) -> str:
    """Guess expected detector name from file name keywords."""
    pid = paper_id.lower()
    if "offset" in pid or "constant_offset" in pid:
        return "detect_constant_offsets"
    if "ratio" in pid or "constant_ratio" in pid:
        return "detect_constant_ratios"
    if "rounded" in pid or "round_dup" in pid:
        return "detect_rounded_duplicate_vectors"
    if "duplicate" in pid or "exact_dup" in pid:
        return "detect_exact_duplicate_vectors"
    if "sem" in pid or "sd_n" in pid or "inconsistency" in pid:
        return "check_sem_sd_n"
    if "digit" in pid or "terminal" in pid:
        return "check_terminal_digit_uniformity"
    if "benford" in pid:
        return "check_benford_first_digit"
    if "smooth" in pid or "trend" in pid or "monotonic" in pid:
        return "detect_overly_smooth_monotonic_trend"
    if "linear" in pid or "perfect_linear" in pid:
        return "detect_near_perfect_linear_relationship"
    if "zscore" in pid or "z_score" in pid:
        return "detect_similar_zscore_patterns"
    if "clean" in pid or "control" in pid or "negative" in pid:
        return ""  # should have zero flags
    return ""

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run controlled benchmark for detector validation")
    parser.add_argument("--input", required=True, help="Input folder containing .xlsx test files")
    parser.add_argument("--out", help="Output folder (default: input/benchmark_output)")
    args = parser.parse_args()
    run_controlled_benchmark(args.input, args.out)
