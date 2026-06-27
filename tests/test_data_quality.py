"""Tests for data quality, column types, and eligibility."""
from __future__ import annotations
import csv
from pathlib import Path
import tempfile

def test_column_type_classification():
    from fraud_screen.normalization.column_types import classify_column, should_exclude_from_vector_checks
    coord_types = ["chr", "start", "end", "position", "Chr", "Seqnames"]
    for h in coord_types:
        ct, cf = classify_column(h)
        assert ct == "coordinate_column"
        assert should_exclude_from_vector_checks(ct)
    pval_types = ["p_value", "pval", "adj.p", "padj", "q_value"]
    for h in pval_types:
        ct, cf = classify_column(h)
        assert "column" in ct or "p" in ct

def test_data_quality_report_generated():
    from fraud_screen.normalization.data_quality import assess_extraction_quality, write_data_quality_report
    extras = [{"file_name":"test.xlsx","sheet_name":"S1","figure_id":"Fig1","y_value":1.0,"column_type":"measurement_column","extraction_confidence":0.8,"group":"ctrl"}]
    rows = assess_extraction_quality(extras, [], "paper_001")
    assert len(rows) == 1 and rows[0]["extraction_confidence"] == 0.8
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "quality.csv"
        write_data_quality_report(rows, p)
        assert p.exists()

def test_eligibility_excludes_coordinate():
    from fraud_screen.detectors.eligibility import filter_records_for_detector
    from fraud_screen.models.schemas import DataRecord
    recs = [DataRecord(paper_id="p",figure_id="f1",group="g1",x_label="x0",y_value=1.0)]
    extras = [{"figure_id":"f1","group":"g1","column_type":"coordinate_column","sheet_name":"S1"}]
    eligible, excl = filter_records_for_detector(recs, "detect_exact_duplicate_vectors", extras)
    assert len(eligible) == 0 and len(excl) > 0

def test_eligibility_log_written():
    from fraud_screen.detectors.eligibility import write_eligibility_log
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        exclusions = [{"detector":"test","candidate_records":10,"eligible_records":8,"excluded_records":2,"exclusion_reason":"coord"}]
        write_eligibility_log(exclusions, "paper_001", p)
        lp = p / "paper_001_detector_eligibility_log.csv"
        assert lp.exists()
        with open(lp,"r") as f: rows = list(csv.DictReader(f))
        assert rows[0]["excluded_records"] == "2"

def test_benford_excludes_non_positive():
    from fraud_screen.detectors.eligibility import filter_records_for_detector
    from fraud_screen.models.schemas import DataRecord
    recs = [DataRecord(paper_id="p",figure_id="f1",group="g1",y_value=-1.0),DataRecord(paper_id="p",figure_id="f1",group="g1",y_value=5.0)]
    eligible, excl = filter_records_for_detector(recs, "check_benford_first_digit")
    assert len(eligible) == 1 and eligible[0].y_value == 5.0

def test_count_quality_metrics():
    from fraud_screen.normalization.data_quality import count_quality_metrics
    rows = [{"extraction_confidence":0.9,"manual_review_needed":"no","suspected_coordinate_columns":0,"suspected_index_columns":0},{"extraction_confidence":0.2,"manual_review_needed":"yes","suspected_coordinate_columns":5,"suspected_index_columns":2}]
    m = count_quality_metrics(rows)
    assert m["high_quality_extraction_count"] == 1
    assert m["low_quality_extraction_count"] == 1
    assert m["excluded_coordinate_column_count"] == 5