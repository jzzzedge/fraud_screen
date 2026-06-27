"""Data quality assessment for batch screening."""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path

def assess_extraction_quality(extractions, records, paper_id):
    quality_rows = []
    by_file_sheet = defaultdict(list)
    for ext in extractions:
        fn = ext.get("file_name", "unknown")
        sn = ext.get("sheet_name", "unknown")
        by_file_sheet[(fn, sn)].append(ext)
    for (fn, sn), extras in sorted(by_file_sheet.items()):
        total_cells = len(extras)
        numeric_cells = sum(1 for e in extras if isinstance(e.get("y_value"), (int, float)))
        confidences = [e.get("extraction_confidence", 0) for e in extras]
        avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
        col_types = Counter(e.get("column_type", "unknown") for e in extras)
        coord = col_types.get("coordinate_column", 0)
        idx_cols = col_types.get("index_column", 0)
        pval = col_types.get("p_value_column", 0)
        err = col_types.get("error_value_column", 0)
        empty_rows = sum(1 for e in extras if e.get("y_value") is None)
        empty_cols = sum(1 for e in extras if not e.get("group", ""))
        warnings = []
        if avg_conf < 0.3:
            warnings.append("low average extraction confidence")
        if coord > 0:
            warnings.append(f"{coord} coordinate columns detected")
        if empty_rows > total_cells * 0.5:
            warnings.append("more than 50% empty cells")
        quality_rows.append({
            "paper_id": paper_id,
            "raw_file_name": fn,
            "sheet_name": sn,
            "figure_id": extras[0].get("figure_id", "") if extras else "",
            "panel_id": extras[0].get("panel_id", "") if extras else "",
            "total_cells": total_cells,
            "numeric_cells": numeric_cells,
            "extracted_records": sum(1 for r in records if fn in (r.source or "")),
            "extraction_confidence": round(avg_conf, 3),
            "suspected_coordinate_columns": coord,
            "suspected_index_columns": idx_cols,
            "suspected_p_value_columns": pval,
            "suspected_error_columns": err,
            "empty_rows": empty_rows,
            "empty_columns": empty_cols,
            "parse_warnings": "; ".join(warnings),
            "manual_review_needed": "yes" if avg_conf < 0.5 else "no",
        })
    return quality_rows

def write_data_quality_report(rows, path):
    fn = ["paper_id","raw_file_name","sheet_name","figure_id","panel_id","total_cells","numeric_cells","extracted_records","extraction_confidence","suspected_coordinate_columns","suspected_index_columns","suspected_p_value_columns","suspected_error_columns","empty_rows","empty_columns","parse_warnings","manual_review_needed"]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fn, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

def write_batch_quality_summary(rows, path):
    fn = ["paper_id","total_extractions","total_records","avg_confidence","coordinate_cols","index_cols","pvalue_cols","error_cols","needs_review"]
    by_paper = defaultdict(list)
    for r in rows:
        by_paper[r["paper_id"]].append(r)
    summary = []
    for pid, qrows in sorted(by_paper.items()):
        confs = [r["extraction_confidence"] for r in qrows if r["extraction_confidence"] > 0]
        summary.append({"paper_id": pid, "total_extractions": sum(r["total_cells"] for r in qrows), "total_records": sum(r["extracted_records"] for r in qrows), "avg_confidence": round(sum(confs)/len(confs),3) if confs else 0, "coordinate_cols": sum(r["suspected_coordinate_columns"] for r in qrows), "index_cols": sum(r["suspected_index_columns"] for r in qrows), "pvalue_cols": sum(r["suspected_p_value_columns"] for r in qrows), "error_cols": sum(r["suspected_error_columns"] for r in qrows), "needs_review": sum(1 for r in qrows if r["manual_review_needed"]=="yes")})
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fn, extrasaction="ignore")
        w.writeheader()
        w.writerows(summary)

def count_quality_metrics(quality_rows):
    high_q = sum(1 for r in quality_rows if r.get("extraction_confidence", 0) >= 0.7)
    low_q = sum(1 for r in quality_rows if r.get("extraction_confidence", 0) < 0.3)
    manual = sum(1 for r in quality_rows if r.get("manual_review_needed") == "yes")
    coord_t = sum(r.get("suspected_coordinate_columns", 0) for r in quality_rows)
    idx_t = sum(r.get("suspected_index_columns", 0) for r in quality_rows)
    return {"high_quality_extraction_count": high_q, "low_quality_extraction_count": low_q, "manual_extraction_needed_count": manual, "excluded_coordinate_column_count": coord_t, "excluded_index_column_count": idx_t}
