"""Detector eligibility rules for data screening."""
from __future__ import annotations
import csv
from pathlib import Path

VECTOR_EXCLUDE_TYPES = {"coordinate_column", "index_column", "gene_id_column", "protein_id_column", "sample_id_column"}
DIGIT_EXCLUDE_TYPES = {"coordinate_column", "index_column", "rank_column", "gene_id_column", "protein_id_column"}

def filter_records_for_detector(records, detector, extractions=None):
    excl = []
    if detector in ("detect_exact_duplicate_vectors", "detect_rounded_duplicate_vectors", "detect_similar_zscore_patterns"):
        eligible, excluded = _filter_by_column_type(records, VECTOR_EXCLUDE_TYPES, extractions)
        for e in excluded:
            excl.append({"detector": detector, "candidate_records": len(records), "eligible_records": len(eligible), "excluded_records": 1, "exclusion_reason": "excluded column type: " + str(e.get("column_type", "unknown"))})
        return eligible, excl
    if detector in ("check_terminal_digit_uniformity", "check_digit_preference"):
        eligible, excluded = _filter_by_column_type(records, DIGIT_EXCLUDE_TYPES, extractions)
        for e in excluded:
            excl.append({"detector": detector, "candidate_records": len(records), "eligible_records": len(eligible), "excluded_records": 1, "exclusion_reason": "excluded column type: " + str(e.get("column_type", "unknown"))})
        return eligible, excl
    if detector == "check_benford_first_digit":
        eligible = [r for r in records if r.y_value is not None and r.y_value > 0]
        ec = len(records) - len(eligible)
        if ec > 0:
            excl.append({"detector": detector, "candidate_records": len(records), "eligible_records": len(eligible), "excluded_records": ec, "exclusion_reason": "non-positive values excluded from Benford test"})
        return eligible, excl
    return records, []

def _filter_by_column_type(records, exclude_types, extractions=None):
    if not extractions:
        return records, []
    excluded_keys = set()
    excluded_detail = []
    for ext in extractions:
        ct = ext.get("column_type", "unknown")
        if ct in exclude_types:
            key = (ext.get("figure_id", ""), ext.get("group", ""))
            excluded_keys.add(key)
            excluded_detail.append(ext)
    eligible = [x for x in records if (x.figure_id, x.group or "") not in excluded_keys]
    return eligible, excluded_detail

def write_eligibility_log(all_exclusions, paper_id, output_dir):
    if not all_exclusions:
        return
    path = output_dir / f"{paper_id}_detector_eligibility_log.csv"
    fn = ["paper_id", "detector", "candidate_records", "eligible_records", "excluded_records", "exclusion_reason"]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fn, extrasaction="ignore")
        w.writeheader()
        for ex in all_exclusions:
            row = {"paper_id": paper_id}
            row.update(ex)
            w.writerow(row)