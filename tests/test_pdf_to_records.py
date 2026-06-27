"""Tests for converting PDF extractions to DataRecord objects."""
from __future__ import annotations
from fraud_screen.normalization.pdf_to_records import convert_pdf_extractions_to_records, _parse_number
def test_convert_statistical_numbers():
    extraction = {"pages": [{"page_number": 1, "text": "text", "has_text": True, "tables": [], "figure_mentions": [], "table_mentions": [], "statistical_numbers": [{"raw_text": "12.3 +/- 1.5", "value_type": "mean_sd", "value": 12.3, "error_value": 1.5, "error_type": "sd", "n": None, "p_value": None, "page_number": 1, "confidence_score": 0.7}, {"raw_text": "n = 6", "value_type": "n_value", "value": 6, "error_value": None, "error_type": None, "n": 6, "p_value": None, "page_number": 1, "confidence_score": 0.9}]}], "metadata": {}, "extraction_warnings": []}
    records = convert_pdf_extractions_to_records(extraction, "paper_001")
    assert len(records) >= 2
def test_convert_table_row():
    extraction = {"pages": [{"page_number": 1, "text": "", "has_text": False, "tables": [{"page_number": 1, "table_index": 0, "raw_data": [["Group", "Mean", "SD"], ["Control", "10.5", "1.2"], ["Treatment", "12.3", "1.5"]], "extraction_method": "pdfplumber", "n_rows": 3, "n_cols": 3}], "figure_mentions": [], "table_mentions": []}], "metadata": {}, "extraction_warnings": []}
    records = convert_pdf_extractions_to_records(extraction, "paper_001")
    assert len(records) >= 2
    assert any(r.y_value is not None for r in records)
def test_parse_number():
    assert _parse_number("10.5") == 10.5
    assert _parse_number("100") == 100.0
    assert _parse_number("abc") is None
    assert _parse_number("") is None
def test_empty_extraction():
    records = convert_pdf_extractions_to_records({"pages": [], "metadata": {}, "extraction_warnings": []}, "paper_001")
    assert len(records) == 0
