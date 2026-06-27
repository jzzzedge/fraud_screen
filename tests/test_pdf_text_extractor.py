"""Tests for PDF text extraction using synthetic text strings."""
from __future__ import annotations
from fraud_screen.data_ingestion.pdf_number_extractor import extract_statistical_numbers, detect_figure_mentions, detect_table_mentions
def test_extract_p_values():
    text = "p = 0.023 and P < 0.001."
    results = extract_statistical_numbers(text)
    p_vals = [r for r in results if r["value_type"] == "p_value"]
    assert len(p_vals) >= 2
def test_extract_n_values():
    text = "n = 6 per group."
    results = extract_statistical_numbers(text)
    n_vals = [r for r in results if r["value_type"] == "n_value"]
    assert len(n_vals) >= 1
def test_extract_mean_sd():
    text = "Mean was 10.5 +/- 1.2."
    results = extract_statistical_numbers(text)
    ms = [r for r in results if r["value_type"] == "mean_sd"]
    assert len(ms) >= 1
def test_detect_figure_labels():
    text = "As shown in Fig. 1A and Figure 2b."
    mentions = detect_figure_mentions(text)
    assert len(mentions) >= 2
def test_detect_table_labels():
    text = "Data in Table 1 and Supplementary Table 2."
    mentions = detect_table_mentions(text)
    assert len(mentions) >= 2
