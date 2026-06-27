"""Tests for synthetic data generation and demo batch."""
from __future__ import annotations
import json
import csv
import tempfile
from pathlib import Path

def test_generates_correct_number_of_papers():
    from fraud_screen.synthetic.generate_synthetic_batch import generate_paper_folder, CASE_TYPES
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        for idx in range(1, 5):
            ct = CASE_TYPES[idx % len(CASE_TYPES)]
            generate_paper_folder(root, f"syn_{idx:03d}", ct, idx * 100)
        assert len(list(root.iterdir())) == 4

def test_each_paper_has_ground_truth():
    from fraud_screen.synthetic.generate_synthetic_batch import generate_paper_folder
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        generate_paper_folder(root, "test_gt", "duplicate_vector", 42)
        gt = root / "test_gt" / "ground_truth.json"
        assert gt.exists()
        data = json.loads(gt.read_text("utf-8"))
        assert data["paper_id"] == "test_gt"

def test_duplicate_vector_case_has_csv():
    from fraud_screen.synthetic.generate_synthetic_batch import generate_paper_folder
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        generate_paper_folder(root, "dup_test", "duplicate_vector", 42)
        csv_path = root / "dup_test" / "data.csv"
        assert csv_path.exists()
        with open(csv_path, "r") as f:
            rows = list(csv.DictReader(f))
        groups = {}
        for r in rows:
            g = r["group"]; x = r["x_label"]
            if x not in groups: groups[x] = {}
            groups[x][g] = float(r["y_value"]) if r["y_value"] else 0
        for x, vals in groups.items():
            if "A" in vals and "B" in vals:
                assert abs(vals["A"] - vals["B"]) < 0.01

def test_sem_error_case_has_csv():
    from fraud_screen.synthetic.generate_synthetic_batch import generate_paper_folder
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        generate_paper_folder(root, "sem_test", "sem_error", 42)
        csv_path = root / "sem_test" / "data.csv"
        assert csv_path.exists()
        with open(csv_path, "r") as f:
            rows = list(csv.DictReader(f))
        for r in rows:
            assert r["sd"] and r["sem"] and r["n"]

def test_run_demo_batch_generates_outputs():
    from fraud_screen.synthetic.run_demo_batch import analyze_performance, write_performance_csv
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        # Create mock batch_summary.csv
        with open(out / "batch_summary.csv", "w") as f:
            f.write("paper_id,status\nsyn_paper_001,completed\n")
        po = out / "syn_paper_001"
        po.mkdir(parents=True)
        gt = json.dumps({"paper_id":"syn_paper_001","case_type":"duplicate_vector","inserted_anomalies":["exact_duplicate_vector"]})
        (po / "ground_truth.json").write_text(gt, "utf-8")
        report = json.dumps({"total_score":40,"risk_level":"moderate","flags":[{"detector":"exact_duplicate","description":"Exact duplicate vector","risk_points":40}]})
        (po / "syn_paper_001_anomaly_report.json").write_text(report, "utf-8")
        rows = analyze_performance(out)
        assert rows
        perf_path = out / "detector_performance_against_ground_truth.csv"
        write_performance_csv(rows, perf_path)
        assert perf_path.exists()

def test_clean_case_no_duplicate_flag():
    from fraud_screen.detectors.duplicate_vector import detect_exact_duplicate_vectors
    from fraud_screen.models.schemas import DataRecord
    records = [DataRecord(paper_id="p", figure_id="f1", group="A", x_label=f"x{i}", y_value=float(i)) for i in range(6)]
    records += [DataRecord(paper_id="p", figure_id="f1", group="B", x_label=f"x{i}", y_value=float(i * 10)) for i in range(6)]
    assert len(detect_exact_duplicate_vectors(records)) == 0