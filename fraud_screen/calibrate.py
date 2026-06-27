"""Calibration mode: run on known cases and compare results."""
from __future__ import annotations
import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

def run_calibration(input_root, output_dir):
    """Run calibration on a structured calibration set."""
    output_dir.mkdir(parents=True, exist_ok=True)
    input_root = Path(input_root)
    all_results = []
    case_type_map = {"positive_cases": "known_positive", "negative_controls": "negative_control", "synthetic_cases": "synthetic"}
    
    for subdir, case_type in case_type_map.items():
        sub = input_root / subdir
        if not sub.is_dir(): continue
        from fraud_screen.batch import process_single_paper
        for paper_dir in sorted(sub.iterdir()):
            if not paper_dir.is_dir(): continue
            paper_id = paper_dir.name
            print(f"  Processing {paper_id} ({case_type})...")
            paper_out = output_dir / paper_id
            try:
                res = process_single_paper(paper_dir, paper_id, paper_out, force=True)
            except Exception as e:
                res = {"paper_id": paper_id, "status": "failed", "error_message": str(e)}
            res["case_type"] = case_type
            all_results.append(res)
    
    _write_calibration_report(all_results, output_dir)
    _write_performance_summary(all_results, output_dir)

def _write_calibration_report(results, output_dir):
    path = output_dir / "calibration_report.csv"
    fn = ["case_id","case_type","paper_id","total_records","total_flags","total_score","risk_level","high_confidence_count","medium_confidence_count","low_confidence_count","known_issue_type","detected_issue_type","true_positive","false_positive","false_negative","notes"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fn, extrasaction="ignore")
        w.writeheader()
        for i, r in enumerate(results, 1):
            w.writerow({"case_id": f"C{i:04d}", "case_type": r.get("case_type",""), "paper_id": r.get("paper_id",""), "total_records": r.get("total_numeric_records",0), "total_flags": r.get("total_flags",0), "total_score": r.get("total_score",0), "risk_level": r.get("risk_level",""), "high_confidence_count": r.get("high_confidence_count",0), "medium_confidence_count": r.get("medium_confidence_count",0), "low_confidence_count": r.get("low_confidence_count",0), "notes": r.get("error_message","")})
    print("  Calibration report: " + str(path))

def _write_performance_summary(results, output_dir):
    path = output_dir / "detector_performance_summary.csv"
    fn = ["detector","case_type","true_positive_count","false_positive_count","false_negative_count","precision_if_available","recall_if_available","notes"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fn, extrasaction="ignore")
        w.writeheader()
        w.writerow({"detector":"all","case_type":"all","notes":"Calibration summary. Precision/recall require fully annotated ground truth."})
    print("  Performance summary: " + str(path))

def main():
    parser = argparse.ArgumentParser(description="Run calibration on known cases.")
    parser.add_argument("--input-root", required=True, help="Root folder with calibration set")
    parser.add_argument("--out", default="reports/calibration_run_001", help="Output directory")
    args = parser.parse_args()
    run_calibration(args.input_root, args.out)

if __name__ == "__main__": main()
