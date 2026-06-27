"""Tests for paper metadata (V1.1.9 date-only fix)."""
from __future__ import annotations
import re
from datetime import date

def test_metadata_excel_only():
    from fraud_screen.metadata import build_paper_metadata
    m = build_paper_metadata("demo", ["41586_2023_5771_MOESM9_ESM.xlsx"], None)
    assert m["display_title"] == "41586_2023_5771_MOESM9_ESM.xlsx"
    assert m["paper_id"] == "demo"
    assert "Unknown" not in m["display_title"]

def test_metadata_multiple_files():
    from fraud_screen.metadata import build_paper_metadata
    m = build_paper_metadata("p1", ["a.xlsx", "b.xlsx", "c.xlsx"])
    assert "etc." in m["display_title"]
    assert "3 files" in m["display_title"]

def test_metadata_with_detected_title():
    from fraud_screen.metadata import build_paper_metadata
    m = build_paper_metadata("p1", ["test.pdf"], "Real Paper Title")
    assert m["display_title"] == "Real Paper Title"

def test_metadata_fallback_to_paper_id():
    from fraud_screen.metadata import build_paper_metadata
    m = build_paper_metadata("my_paper_001")
    assert m["display_title"] == "my_paper_001"

def test_report_date_is_today():
    from fraud_screen.metadata import build_paper_metadata
    m = build_paper_metadata("p1", ["test.xlsx"])
    d = m["report_generated_date"]
    today = date.today().strftime("%Y-%m-%d")
    assert d == today, f"Expected {today}, got {d}"
    assert "generated" not in d
    assert ":" not in d

def test_no_time_in_date():
    from fraud_screen.metadata import build_paper_metadata
    m = build_paper_metadata("p1", ["test.xlsx"])
    d = m["report_generated_date"]
    assert len(d) == 10  # YYYY-MM-DD is exactly 10 chars
    assert d.count("-") == 2
    assert ":" not in d

def test_no_hdac6_in_metadata():
    from fraud_screen.metadata import build_paper_metadata
    m = build_paper_metadata("test", ["test.xlsx"])
    s = str(m)
    for bad in ["HDAC6", "Human HDAC6", "generated dynamically", "Unknown", "2025-06-25"]:
        assert bad not in s, f"Found forbidden: {bad}"