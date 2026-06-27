"""Tests for PDF number extraction."""
from __future__ import annotations
from fraud_screen.data_ingestion.pdf_number_extractor import extract_statistical_numbers, detect_figure_mentions, detect_table_mentions
def test_extract_percentage():
    text = "Cell viability was 45.2% vs 62.8%."
    results = extract_statistical_numbers(text)
    pcts = [r for r in results if r["value_type"] == "percentage"]
    assert len(pcts) >= 2
def test_extract_confidence_interval():
    text = "95% CI 1.2-3.4 with a mean difference of 2.3."
    results = extract_statistical_numbers(text)
    cis = [r for r in results if r["value_type"] == "confidence_interval"]
    assert len(cis) >= 1
def test_extract_f_statistic():
    text = "F(2, 18) = 5.67, p = 0.012."
    results = extract_statistical_numbers(text)
    fs = [r for r in results if r["value_type"] == "f_statistic"]
    pvals = [r for r in results if r["value_type"] == "p_value"]
    assert len(fs) >= 1
    assert len(pvals) >= 1
def test_extract_t_statistic():
    text = "t = 2.31, p = 0.028."
    results = extract_statistical_numbers(text)
    ts = [r for r in results if r["value_type"] == "t_statistic"]
    assert len(ts) >= 1
def test_detect_supplementary_figure():
    text = "See Supplementary Fig. 3 and Extended Data Fig. 5."
    mentions = detect_figure_mentions(text)
    assert len(mentions) >= 2
def test_detect_extended_data_table():
    text = "See Extended Data Table 1 and Supplementary Table 4."
    mentions = detect_table_mentions(text)
    assert len(mentions) >= 2
def test_page_number_in_output():
    text = "n = 10 animals per group."
    results = extract_statistical_numbers(text, page_number=3)
    for r in results:
        assert r["page_number"] == 3
def test_extract_chi_square():
    text = "chi-square = 3.45, p = 0.063."
    results = extract_statistical_numbers(text)
    cs = [r for r in results if r["value_type"] == "chi_square"]
    assert len(cs) >= 1
def test_extract_multiple_patterns():
    text = "Mean: 12.3 +/- 1.5, n = 8, p = 0.004, 95% CI 10.1-14.5."
    results = extract_statistical_numbers(text)
    types = {r["value_type"] for r in results}
    assert "mean_sd" in types
    assert "n_value" in types
    assert "p_value" in types
    assert "confidence_interval" in types
