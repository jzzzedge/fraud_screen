"""
Enhanced Excel reader for Nature Source Data files.

Handles non-standard layouts: multi-panel sheets, multi-row headers,
figure IDs from file names, panel IDs from sheet content.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import openpyxl


def figure_id_from_filename(filename: str) -> str:
    """Extract figure ID from a Nature Source Data filename."""
    name = Path(filename).stem
    patterns = [
        r"Source Data Extended Data Fig\.?\s*(\d+[a-zA-Z]?)",
        r"Source Data Fig\.?\s*(\d+[a-zA-Z]?)",
    ]
    for pat in patterns:
        m = re.search(pat, name, re.IGNORECASE)
        if m:
            num = m.group(1)
            is_extended = "Extended" in name or "ED" in name
            if is_extended:
                return f"Extended Data Fig. {num}"
            return f"Fig. {num}"
    return name


def scan_nature_excel(filepath: str | Path, max_sheets: int = 20,
                          max_rows: int = 10000, max_cols: int = 200,
                          progress_reporter=None, file_index: int = 0,
                          files_total: int = 0) -> list[dict]:
    """Read a Nature Source Data Excel and return structured extraction results.

    Each result dict contains: file_name, sheet_name, figure_id, panel_id,
    group, x_label, y_value, error_type, error_value, sd, sem, n, p_value,
    cell_range, raw_header, extraction_confidence.

    Safety limits (max_sheets / max_rows / max_cols) prevent runaway processing
    of large or unusually formatted files. V1.1.16.
    """
    filepath = Path(filepath)
    wb = openpyxl.load_workbook(filepath, data_only=True)
    file_figure_id = figure_id_from_filename(filepath.name)
    results: list[dict] = []

    sheet_total = min(len(wb.sheetnames), max_sheets)
    for sidx, sheet_name in enumerate(wb.sheetnames):
        if sidx >= max_sheets:
            break  # too many sheets
        try:
            ws = wb[sheet_name]
        except Exception:
            if progress_reporter:
                progress_reporter.emit(
                    stage="read_sheet",
                    message=f"Skipping unreadable sheet {sidx + 1}/{sheet_total}: {sheet_name}",
                    current_file=filepath.name,
                    current_sheet=sheet_name,
                    files_done=file_index,
                    files_total=files_total,
                    sheets_done=sidx,
                    sheets_total=sheet_total,
                    records_count=len(results),
                )
            continue  # skip unreadable sheets

        if progress_reporter:
            progress_reporter.emit(
                stage="read_sheet",
                message=f"Processing sheet {sidx + 1}/{sheet_total}: {sheet_name}",
                current_file=filepath.name,
                current_sheet=sheet_name,
                files_done=file_index,
                files_total=files_total,
                sheets_done=sidx,
                sheets_total=sheet_total,
                records_count=len(results),
            )

        if ws.max_row < 3 or ws.max_column < 2:
            if progress_reporter:
                progress_reporter.emit(
                    stage="read_sheet",
                    message=f"Skipped small/empty sheet {sidx + 1}/{sheet_total}: {sheet_name}",
                    current_file=filepath.name,
                    current_sheet=sheet_name,
                    files_done=file_index,
                    files_total=files_total,
                    sheets_done=sidx + 1,
                    sheets_total=sheet_total,
                    records_count=len(results),
                )
            continue
        if ws.max_row > max_rows or ws.max_column > max_cols:
            if progress_reporter:
                progress_reporter.emit(
                    stage="read_sheet",
                    message=f"Skipped large sheet {sidx + 1}/{sheet_total}: {sheet_name}",
                    current_file=filepath.name,
                    current_sheet=sheet_name,
                    files_done=file_index,
                    files_total=files_total,
                    sheets_done=sidx + 1,
                    sheets_total=sheet_total,
                    records_count=len(results),
                )
            continue  # skip overly large sheets

        before_count = len(results)
        try:
            _process_sheet(ws, sheet_name, filepath.name, file_figure_id, results)
            if progress_reporter:
                added = len(results) - before_count
                progress_reporter.emit(
                    stage="read_sheet",
                    message=f"Finished sheet {sidx + 1}/{sheet_total}: {sheet_name} ({added} records)",
                    current_file=filepath.name,
                    current_sheet=sheet_name,
                    files_done=file_index,
                    files_total=files_total,
                    sheets_done=sidx + 1,
                    sheets_total=sheet_total,
                    records_count=len(results),
                )
        except Exception as exc:
            if progress_reporter:
                progress_reporter.emit(
                    stage="read_sheet",
                    message=f"Sheet error {sidx + 1}/{sheet_total}: {sheet_name} ({exc})",
                    current_file=filepath.name,
                    current_sheet=sheet_name,
                    files_done=file_index,
                    files_total=files_total,
                    sheets_done=sidx + 1,
                    sheets_total=sheet_total,
                    records_count=len(results),
                )
            # Per-sheet error isolation: skip this sheet, continue with others
            continue

    wb.close()
    return results


def _parse_panel_id(text: str) -> str | None:
    """Parse a panel ID like "Fig.4c", "ED Fig.1a", "Fig.3e,f"."""
    if not text or not isinstance(text, str):
        return None
    text = text.strip()
    m = re.search(r"(?:Fig\.?\s*|ED\s+Fig\.?\s*)?(\d+)([a-zA-Z])", text)
    if m:
        letter = m.group(2).lower()
        num = m.group(1)
        is_ed = bool(re.search(r"ED|Extended", text, re.IGNORECASE))
        if is_ed:
            return f"EDFig{num}{letter}"
        return f"Fig{num}{letter}"
    return None


def _is_numeric(val) -> bool:
    if val is None:
        return False
    if isinstance(val, (int, float)):
        return not math.isnan(val)
    if isinstance(val, str):
        val = val.strip()
        try:
            float(val.replace(",", ""))
            return True
        except ValueError:
            return False
    return False


def _to_float(val) -> float | None:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        if math.isnan(val):
            return None
        return float(val)
    if isinstance(val, str):
        val = val.strip().replace(",", "")
        try:
            return float(val)
        except ValueError:
            return None
    return None




def _is_index_column_header(col_idx, ws, header_row):
    """Check if a column header matches known index/x_label keywords."""
    keywords = {"index", "time", "day", "sample", "id", "name", "gene", "x", "trial", "condition", "subject", "group", "label"}
    for r in range(1, header_row + 1):
        v = ws.cell(row=r, column=col_idx).value
        if v and isinstance(v, str):
            clean = v.strip().lower()
            if clean in keywords:
                return True
    return False

def _is_sequential_column(ws, col_idx, start_row, end_row, min_count=3):
    """Check if a column contains sequential integers like 1,2,3,4..."""
    from fraud_screen.data_ingestion.read_nature_source_data import _is_numeric
    vals = []
    for r in range(start_row, min(end_row + 1, start_row + 50)):
        v = ws.cell(row=r, column=col_idx).value
        if not _is_numeric(v):
            return False
        from fraud_screen.data_ingestion.read_nature_source_data import _to_float
        fv = _to_float(v)
        if fv is None:
            return False
        vals.append(fv)
        if len(vals) >= min_count:
            break
    if len(vals) < min_count:
        return False
    expected = list(range(int(vals[0]), int(vals[0]) + len(vals)))
    return vals == expected

def _detect_summary_stat_columns(ws, col_start, col_end, header_row):
    """Detect columns that form Mean/SD/SEM/n summary-stat blocks.

    Handles simple variants such as ``SEM_reported`` and ``sample size``.
    Derived helper columns such as ``SEM_expected`` are intentionally ignored so
    that the reported SEM can be checked against SD/sqrt(n).
    """
    col_stats = {}
    for c in range(col_start, col_end + 1):
        v = ws.cell(row=header_row, column=c).value
        if not (v and isinstance(v, str)):
            continue
        clean = re.sub(r"[^a-z0-9]+", " ", v.strip().lower()).strip()
        tokens = set(clean.split())
        if "expected" in tokens or "calc" in tokens or "calculated" in tokens:
            continue
        if clean in {"mean", "average", "avg"} or clean.startswith("mean "):
            col_stats[c] = "y_value"
        elif clean in {"sd", "std", "stdev", "standard deviation"} or clean.startswith("sd "):
            col_stats[c] = "sd"
        elif clean in {"sem", "se", "standard error"} or clean.startswith("sem ") or "sem" in tokens:
            col_stats[c] = "sem"
        elif clean == "n" or clean.startswith("n ") or "sample size" in clean or clean == "count":
            col_stats[c] = "n"
    return col_stats

def _process_sheet(ws, sheet_name: str, filename: str, file_figure_id: str, results: list[dict]) -> None:
    """Process one sheet from a Nature Source Data Excel.
    Supports simple table mode (row 1 headers, row 2 data) and traditional multi-row layout.
    """
    from fraud_screen.data_ingestion.read_nature_source_data import (
        _is_numeric, _to_float, _parse_panel_id, _infer_figure_id, _is_index_column_header,
        _is_sequential_column, _detect_summary_stat_columns
    )

    if ws.max_row < 2 or ws.max_column < 2:
        return

    # --- Detect simple table mode (row 1 = headers, row 2 = data) ---
    row1_text_count = sum(1 for c in range(1, ws.max_column + 1)
                         if ws.cell(row=1, column=c).value and isinstance(ws.cell(row=1, column=c).value, str))
    row2_num_count = sum(1 for c in range(1, ws.max_column + 1)
                        if _is_numeric(ws.cell(row=2, column=c).value))
    row3_num_count = sum(1 for c in range(1, min(ws.max_column + 1, 6))
                        if _is_numeric(ws.cell(row=3, column=c).value)) if ws.max_row >= 3 else 0

    simple_table = row1_text_count >= 2 and (row2_num_count >= 2 or (row2_num_count >= 1 and row3_num_count >= 2))

    if simple_table:
        header_row = 1
        data_start_row = 2
    else:
        header_row = 3
        data_start_row = 3
        # Try to detect data start row (same as original logic)
        for r in range(3, min(ws.max_row + 1, 10)):
            nc = sum(1 for c in range(1, min(ws.max_column + 1, 6)) if _is_numeric(ws.cell(row=r, column=c).value))
            if nc >= 2:
                data_start_row = r
                break

    # --- Detect special first columns (Index, Time, etc.) ---
    first_col_is_index = _is_index_column_header(1, ws, header_row)
    if not first_col_is_index and ws.max_row >= data_start_row:
        first_col_is_index = _is_sequential_column(ws, 1, data_start_row, ws.max_row)

    x_label_col = 1 if first_col_is_index else None

    # --- Collect headers ---
    header_rows = []
    for hr in range(header_row, data_start_row):
        row_h = []
        for c in range(1, ws.max_column + 1):
            v = ws.cell(row=hr, column=c).value
            row_h.append(str(v).strip() if v and isinstance(v, str) else "")
        header_rows.append(row_h)
    if not header_rows:
        header_rows = [[""] * ws.max_column]

    # --- Detect summary stat columns ---
    col_stats = _detect_summary_stat_columns(ws, 1, ws.max_column, header_row)
    stat_cols = set(col_stats.keys())

    # --- Determine group names for each data column ---
    group_by_col = {}
    for col_idx in range(1, ws.max_column + 1):
        if x_label_col and col_idx == x_label_col:
            continue
        parts = []
        for hr in header_rows:
            v = hr[col_idx - 1] if col_idx - 1 < len(hr) else ""
            if v:
                parts.append(v)
        group_by_col[col_idx] = " / ".join(parts) if parts else f"col_{col_idx}"

    # --- Extract data ---
    # Handle summary-stat columns: group Mean/SD/SEM/n into single extractions.
    # Only stat columns are consumed here; helper columns such as SEM_expected are
    # ignored so they do not overwrite group labels or y_value.
    if col_stats:
        for row_idx in range(data_start_row, ws.max_row + 1):
            stat_groups = {}
            for col_idx, stat_type in col_stats.items():
                v = ws.cell(row=row_idx, column=col_idx).value
                if _is_numeric(v):
                    stat_groups[stat_type] = _to_float(v)

            if not any(k in stat_groups for k in ("y_value", "sd", "sem", "n")):
                continue

            x_label = None
            if x_label_col:
                raw_x = ws.cell(row=row_idx, column=x_label_col).value
                if raw_x is not None:
                    if _is_numeric(raw_x):
                        fx = _to_float(raw_x)
                        x_label = str(int(fx)) if fx is not None and fx == int(fx) else str(fx)
                    else:
                        x_label = str(raw_x).strip()

            group_name = x_label or group_by_col.get(next(iter(col_stats.keys())), "summary_stats")
            ext = {
                "file_name": filename,
                "sheet_name": sheet_name,
                "figure_id": file_figure_id,
                "panel_id": None,
                "group": group_name,
                "x_label": x_label,
                "y_value": stat_groups.get("y_value"),
                "error_type": None,
                "error_value": None,
                "sd": stat_groups.get("sd"),
                "sem": stat_groups.get("sem"),
                "n": int(stat_groups["n"]) if "n" in stat_groups and stat_groups["n"] is not None else None,
                "p_value": None,
                "cell_range": ws.cell(row=row_idx, column=next(iter(col_stats.keys()))).coordinate,
                "extraction_confidence": 0.8,
                "notes": "",
            }
            results.append(ext)
        return

    # --- Original processing logic (no stat columns detected) ---
    # Same as before but using the detected x_label_col
    # Process each data row
    for row_idx in range(data_start_row, ws.max_row + 1):
        vals = {}
        has_any = False
        for col_idx in range(1, ws.max_column + 1):
            cv = ws.cell(row=row_idx, column=col_idx).value
            if _is_numeric(cv):
                vals[col_idx] = _to_float(cv)
                has_any = True
        if not has_any:
            continue

        x_label = None
        if x_label_col and x_label_col in vals:
            fv = vals[x_label_col]
            x_label = str(int(fv)) if fv == int(fv) else str(fv)

        for col_idx, val in vals.items():
            if x_label_col and col_idx == x_label_col:
                continue
            ext = {
                "file_name": filename,
                "sheet_name": sheet_name,
                "figure_id": file_figure_id,
                "panel_id": None,
                "group": group_by_col.get(col_idx, ""),
                "x_label": x_label,
                "y_value": val,
                "error_type": None,
                "error_value": None,
                "sd": None,
                "sem": None,
                "n": None,
                "p_value": None,
                "cell_range": ws.cell(row=row_idx, column=col_idx).coordinate,
                "extraction_confidence": 0.8,
                "notes": "",
            }
            results.append(ext)
def _infer_figure_id(file_figure_id: str, panel_id: str) -> str:
    """Try to combine file-level figure ID with panel ID."""
    m = re.match(r"(?:Fig|EDFig)(\d+)([a-z])", panel_id)
    if m:
        panel_num = m.group(1)
        letter = m.group(2)
        # Check if file_figure_id already implies this figure number
        file_m = re.search(r"(\d+)", file_figure_id)
        if file_m:
            file_num = file_m.group(1)
            if file_num == panel_num:
                return file_figure_id
            else:
                return f"{file_figure_id} panel {panel_id}"
        return panel_id
    return file_figure_id
