"""Tests for targeted audit mode (V1.2)."""
from __future__ import annotations
import json, csv, tempfile
from pathlib import Path

def test_target_figure_search_found():
    from fraud_screen.targeted_audit import TargetedAudit
    ta = TargetedAudit("p001", "Fig. 5c, Fig. 3a", "test", tempfile.mkdtemp())
    extras = [{"figure_id":"Fig. 5c","sheet_name":"S1","file_name":"test.xlsx","y_value":1.0}]
    rows = ta.search_target_figures(["test.xlsx"], extras)
    assert any(r["found"] == "yes" for r in rows if "5c" in r["target_figure"])

def test_target_figure_search_not_found():
    from fraud_screen.targeted_audit import TargetedAudit
    ta = TargetedAudit("p001", "Fig. 99z", "test", tempfile.mkdtemp())
    rows = ta.search_target_figures(["test.xlsx"], [])
    for r in rows: assert r["found"] == "no"

def test_deep_scan_finds_duplicates():
    from fraud_screen.targeted_audit import TargetedAudit
    from fraud_screen.models.schemas import DataRecord
    ta = TargetedAudit("p001", "", "", tempfile.mkdtemp())
    recs = [DataRecord(paper_id="p",figure_id="f1",group="A",x_label=f"x{i}",y_value=float(i)) for i in range(6)]
    recs += [DataRecord(paper_id="p",figure_id="f1",group="B",x_label=f"x{i}",y_value=float(i)) for i in range(6)]
    flags = ta._check_row_column_duplicates(recs, [])
    assert len(flags) >= 1

def test_integrity_warning_generated():
    from fraud_screen.targeted_audit import TargetedAudit
    ta = TargetedAudit("p001", "", "", tempfile.mkdtemp())
    extras = [{"figure_id":"Fig1","y_value":1.0,"group":"","x_label":"","sd":None,"sem":None,"n":None}]
    warnings = ta.check_source_data_integrity(extras)
    assert len(warnings) >= 1

def test_coverage_report_generated():
    from fraud_screen.targeted_audit import TargetedAudit
    ta = TargetedAudit("p001", "Fig.1", "", tempfile.mkdtemp())
    ta.search_target_figures(["test.xlsx"], [{"figure_id":"Fig.1"}])
    ta.generate_coverage_report(["test.xlsx"], [], [], [])
    assert "target_figures_found" in ta.coverage

def test_adcc_keywords_detected():
    from fraud_screen.targeted_audit import TargetedAudit, ADCC_KEYWORDS
    assert "binding" in ADCC_KEYWORDS
    assert "adcc" in ADCC_KEYWORDS
    assert "a549" in ADCC_KEYWORDS

def test_no_hdac6_in_defaults():
    from fraud_screen.targeted_audit import TargetedAudit
    ta = TargetedAudit("test_paper", "", "")
    assert "HDAC6" not in str(ta.paper_id)
    assert "Human HDAC6" not in str(ta.issue_desc)