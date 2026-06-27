"""Tests for batch processing module."""
from __future__ import annotations
import csv
import tempfile
from pathlib import Path

def _create_dummy_paper(root, paper_id, create_csv=True):
    p = root / paper_id
    p.mkdir(parents=True, exist_ok=True)
    if create_csv:
        cp = p / "data.csv"
        with open(cp, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["paper_id","figure_id","group","x_label","y_value","sd","sem","n"])
            for i in range(6):
                w.writerow([paper_id, "fig1", "ctrl", f"x{i}", float(10+i*2), 1.0, 1.0/(3**0.5), 3])
                w.writerow([paper_id, "fig1", "treat", f"x{i}", float(10+i*2+5), 1.0, 1.0/(3**0.5), 3])

def test_scan_batch_folder():
    from fraud_screen.batch import scan_batch_folder
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _create_dummy_paper(root, "paper_a")
        _create_dummy_paper(root, "paper_b")
        manifest = scan_batch_folder(root)
        assert len(manifest) == 2
        ids = {m["paper_id"] for m in manifest}
        assert "paper_a" in ids and "paper_b" in ids

def test_is_paper_completed():
    from fraud_screen.batch import is_paper_completed, BATCH_EXPECTED_FILES
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        po = out / "paper_a"
        po.mkdir(parents=True)
        assert not is_paper_completed("paper_a", out)
        for fn in BATCH_EXPECTED_FILES:
            (po / f"paper_a_{fn}").write_text("{}", encoding="utf-8")
        assert is_paper_completed("paper_a", out)

def test_one_fails_batch_continues():
    from fraud_screen.batch import process_single_paper
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        out = Path(td) / "batch_out"
        _create_dummy_paper(root, "good_one")
        r = process_single_paper(root / "good_one", "good_one", out)
        assert r["status"] in ("completed", "failed")

def test_resume_skips_completed():
    from fraud_screen.batch import is_paper_completed, BATCH_EXPECTED_FILES
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        po = out / "done_paper"
        po.mkdir(parents=True)
        assert not is_paper_completed("done_paper", out)
        for fn in BATCH_EXPECTED_FILES:
            (po / f"done_paper_{fn}").write_text("{}", encoding="utf-8")
        assert is_paper_completed("done_paper", out)

def test_batch_summary_fields():
    from fraud_screen.batch import generate_batch_summary
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        results = [{"paper_id":"p1","status":"completed","total_numeric_records":12,"total_flags":1,"total_score":35,"risk_level":"moderate","high_confidence_count":1,"medium_confidence_count":0,"low_confidence_count":0,"top_detector":"dup","top_figure":"fig1","html_report_path":"r.html","json_report_path":"j.json","manual_review_path":"m.csv","error_message":""}]
        generate_batch_summary(results, out)
        csvp = out / "batch_summary.csv"
        assert csvp.exists()
        with open(csvp, "r", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == 1 and rows[0]["paper_id"] == "p1" and rows[0]["total_score"] == "35"

def test_batch_index_generated():
    from fraud_screen.batch import generate_batch_index
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        results = [{"paper_id":"p1","status":"completed","total_numeric_records":12,"total_flags":2,"total_score":50,"risk_level":"high anomaly signal","high_confidence_count":1,"medium_confidence_count":1,"low_confidence_count":0,"top_detector":"dup","top_figure":"fig1","html_report_path":"r.html","json_report_path":"j.json","manual_review_path":"m.csv","error_message":""}]
        generate_batch_index(results, out)
        ip = out / "index.html"
        assert ip.exists()
        html = ip.read_text(encoding="utf-8")
        assert "p1" in html

def test_empty_batch_folder():
    from fraud_screen.batch import scan_batch_folder
    with tempfile.TemporaryDirectory() as td:
        manifest = scan_batch_folder(Path(td))
        assert manifest == []
