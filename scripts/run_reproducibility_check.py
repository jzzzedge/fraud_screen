"""Reproducibility check: run the same input file N times and compare outputs.

Usage:
    python scripts/run_reproducibility_check.py --input-file "Source Data Extended Data Fig. 9.xlsx" --runs 2 --output-dir repro_out
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
import tempfile
import uuid
from pathlib import Path


def _ensure_imports():
    """Ensure fraud_screen package is importable."""
    root = Path(__file__).resolve().parent.parent
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))


def _read_run_results(run_dir: Path, paper_id: str) -> dict:
    """Read key results from a completed run output directory."""
    json_path = run_dir / f"{paper_id}_anomaly_report.json"
    results: dict = {
        "input_fingerprint": "",
        "risk_score": 0,
        "anomaly_flags_count": 0,
        "high_count": 0,
        "medium_count": 0,
        "low_count": 0,
        "p1_count": 0,
        "p2_count": 0,
        "p3_count": 0,
        "report_level_classification": "",
        "detectors_triggered": "",
    }
    if not json_path.exists():
        return results

    try:
        with open(json_path, "r", encoding="utf-8-sig") as f:
            rpt = json.load(f)
    except Exception:
        return results

    run_params = rpt.get("run_parameters", {}) or {}
    results["input_fingerprint"] = run_params.get("input_fingerprint", "")
    results["risk_score"] = rpt.get("total_score", 0)
    results["anomaly_flags_count"] = len(rpt.get("flags", []) or [])

    # Count severity levels and detectors from flags
    high = medium = low = 0
    detectors = set()
    for flag in rpt.get("flags", []) or []:
        sev = (flag.get("severity") or "").lower()
        if sev in ("critical", "high"):
            high += 1
        elif sev in ("medium", "moderate"):
            medium += 1
        else:
            low += 1
        det = flag.get("detector", "")
        if det:
            detectors.add(det)

    results["high_count"] = high
    results["medium_count"] = medium
    results["low_count"] = low
    results["detectors_triggered"] = ", ".join(sorted(detectors))

    # Read P1/P2/P3 from review CSV if available
    review_csv = run_dir / f"{paper_id}_manual_review_priority.csv"
    if review_csv.exists():
        try:
            with open(review_csv, "r", encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
            p1 = p2 = p3 = 0
            for row in rows:
                rp = (row.get("risk_level") or "").lower()
                try:
                    pts = float(rp)
                except ValueError:
                    pts = 0
                if pts >= 30:
                    p1 += 1
                elif pts >= 15:
                    p2 += 1
                else:
                    p3 += 1
            results["p1_count"] = p1
            results["p2_count"] = p2
            results["p3_count"] = p3
        except Exception:
            pass

    # Report level classification
    rl = rpt.get("report_level", {}) or {}
    results["report_level_classification"] = rl.get("classification", "")

    return results


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run reproducibility check: process the same input N times and compare results."
    )
    parser.add_argument("--input-file", required=True, help="Path to the input Excel/CSV file")
    parser.add_argument("--runs", type=int, default=2, help="Number of runs (default: 2)")
    parser.add_argument("--output-dir", default="repro_out", help="Output directory for reproducibility results")
    parser.add_argument("--paper-id", default=None, help="Override paper ID (default: derived from filename)")
    args = parser.parse_args()

    _ensure_imports()
    from fraud_screen.folder_pipeline import run_folder_pipeline
    from fraud_screen.current_run import CurrentRun, build_display_title, build_input_fingerprint
    from fraud_screen.reproducibility import file_sha256, compute_config_hash, compute_detector_config_hash
    from fraud_screen.config import load_config
    from fraud_screen import __version__ as FRAUD_SCREEN_VERSION
    from datetime import date
    import platform as _platform

    input_path = Path(args.input_file).resolve()
    if not input_path.is_file():
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    n_runs = max(args.runs, 2)
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    paper_id = args.paper_id or input_path.stem.replace(" ", "_")
    print(f"Reproducibility Check: {input_path.name}")
    print(f"  Runs: {n_runs}")
    print(f"  Output: {output_dir}")
    print("=" * 60)

    all_results = []

    for run_id in range(1, n_runs + 1):
        print(f"\n  Run {run_id}/{n_runs}: creating isolated environment...", end=" ")
        # Create a temp directory with a copy of the input file
        run_dir = output_dir / f"run_{run_id:03d}"
        if run_dir.exists():
            shutil.rmtree(run_dir)

        # Create a paper folder inside the run directory
        paper_folder = run_dir / paper_id
        paper_folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(input_path, paper_folder / input_path.name)

        out_dir = run_dir / "reports"
        out_dir.mkdir(parents=True, exist_ok=True)

        try:
            file_hash = file_sha256(paper_folder / input_path.name)
            try:
                cfg = load_config()
            except Exception:
                cfg = {}
            current_run = CurrentRun(
                session_id=f"repro_{run_id:03d}_{uuid.uuid4().hex[:8]}",
                paper_id=paper_id,
                run_type="reproducibility_check",
                uploaded_file_names=[input_path.name],
                uploaded_file_sizes=[(paper_folder / input_path.name).stat().st_size],
                uploaded_file_sha256=[file_hash],
                input_fingerprint=build_input_fingerprint([file_hash]),
                display_title=build_display_title(paper_id, [input_path.name]),
                report_generated_date=date.today().strftime("%Y-%m-%d"),
                output_dir=str(out_dir),
                fraud_screen_version=FRAUD_SCREEN_VERSION,
                python_version=sys.version,
                platform=_platform.platform(),
                config_path="config/default_thresholds.yaml",
                config_hash=compute_config_hash(Path("config/default_thresholds.yaml")),
                aggressive_mode=False,
                generate_reviewer_report=True,
                target_figures_text="",
                target_figures_normalized=[],
                detector_config_hash=compute_detector_config_hash(cfg),
                deterministic_run=True,
                random_seed=None,
            )
            current_run.save_manifest(out_dir / "current_run_manifest.json")
            run_folder_pipeline(paper_folder, paper_id, out_dir, current_run=current_run)
            # Ensure reproducibility manifests include the report paths produced by the pipeline.
            current_run.json_report_path = str(out_dir / f"{paper_id}_anomaly_report.json")
            current_run.html_report_path = str(out_dir / f"{paper_id}_fraud_screening_report.html")
            current_run.anomaly_csv_path = str(out_dir / f"{paper_id}_anomaly_data_details.csv")
            current_run.manual_review_csv_path = str(out_dir / f"{paper_id}_manual_review_priority.csv")
            current_run.metadata_csv_path = str(out_dir / f"{paper_id}_report_metadata.csv")
            current_run.source_data_inventory_path = str(out_dir / "source_data_inventory.csv")
            current_run.save_manifest(out_dir / "current_run_manifest.json")
            results = _read_run_results(out_dir, paper_id)
            print(f"done (flags={results['anomaly_flags_count']}, score={results['risk_score']})")
        except Exception as exc:
            print(f"FAILED: {exc}")
            results = _read_run_results(out_dir, paper_id)
            results["risk_score"] = -1

        results["run_id"] = run_id
        results["output_dir"] = str(run_dir)
        all_results.append(results)

    # === Comparison ===
    print("\n" + "=" * 60)
    print("  Comparison Results")
    print("=" * 60)

    compare_fields = [
        "input_fingerprint",
        "risk_score",
        "anomaly_flags_count",
        "high_count",
        "medium_count",
        "low_count",
        "p1_count",
        "p2_count",
        "p3_count",
        "report_level_classification",
        "detectors_triggered",
    ]

    csv_rows = []
    all_match = True

    for i, res in enumerate(all_results):
        run_id = res["run_id"]
        matches_prev = ""
        diff_notes = ""

        if i > 0:
            prev = all_results[i - 1]
            diffs = []
            for field in compare_fields:
                v_curr = str(res.get(field, ""))
                v_prev = str(prev.get(field, ""))
                if v_curr != v_prev:
                    diffs.append(f"{field}: {v_prev} -> {v_curr}")
            if diffs:
                matches_prev = False
                diff_notes = "; ".join(diffs)
                all_match = False
            else:
                matches_prev = True

        row = {
            "run_id": run_id,
            "input_fingerprint": res.get("input_fingerprint", ""),
            "risk_score": res.get("risk_score", 0),
            "anomaly_flags_count": res.get("anomaly_flags_count", 0),
            "high_count": res.get("high_count", 0),
            "medium_count": res.get("medium_count", 0),
            "low_count": res.get("low_count", 0),
            "p1_count": res.get("p1_count", 0),
            "p2_count": res.get("p2_count", 0),
            "p3_count": res.get("p3_count", 0),
            "report_level_classification": res.get("report_level_classification", ""),
            "detectors_triggered": res.get("detectors_triggered", ""),
            "matches_previous_run": matches_prev,
            "difference_notes": diff_notes,
            "output_dir": res.get("output_dir", ""),
        }
        csv_rows.append(row)

        # Print summary for this run
        match_str = "MATCH" if matches_prev == True else ("SAME (run 1)" if i == 0 else "DIFFER")
        status_icon = "✓" if matches_prev == True else ("~" if i == 0 else "✗")
        print(f"  Run {run_id}: score={res['risk_score']}, flags={res['anomaly_flags_count']}, "
              f"detectors={res['detectors_triggered'][:50]} [{status_icon} {match_str}]")
        if diff_notes:
            print(f"           Diffs: {diff_notes}")

    # === Write CSV ===
    csv_path = output_dir / "reproducibility_check.csv"
    fieldnames = [
        "run_id",
        "input_fingerprint",
        "risk_score",
        "anomaly_flags_count",
        "high_count",
        "medium_count",
        "low_count",
        "p1_count",
        "p2_count",
        "p3_count",
        "report_level_classification",
        "detectors_triggered",
        "matches_previous_run",
        "difference_notes",
        "output_dir",
    ]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(csv_rows)

    print(f"\n  Reproducibility CSV: {csv_path}")
    print(f"  Overall match: {'ALL MATCH' if all_match else 'DIFFERENCES DETECTED'}")
    print("=" * 60)


if __name__ == "__main__":
    main()
