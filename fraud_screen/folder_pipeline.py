"""Folder pipeline for Nature Source Data."""

def _build_file_inventory(folder_path):
    import openpyxl
    inventory = []
    for f in sorted(folder_path.rglob("*")):
        if not f.is_file():
            continue
        ext = f.suffix.lower()
        name = f.name.lower()
        role = "unknown"
        if ext == ".pdf":
            if "peer review" in name: role = "peer_review"
            elif "reporting summary" in name: role = "reporting_summary"
            elif "supplementary information" in name: role = "supplementary_information"
            else: role = "article_pdf"
        elif ext in (".xlsx", ".xls"):
            if "supplementary tables" in name or ("supplementary" in name and "table" in name):
                role = "supplementary_tables"
            elif "extended data fig" in name or "ed fig" in name:
                role = "source_data_extended_figure"
            elif "source data fig" in name:
                role = "source_data_main_figure"
            elif "source data" in name:
                role = "source_data_workbook"
            else:
                # V1.1.17 reviewed fix: in uploaded/smoke-test folders, arbitrary
                # Excel filenames are usually intended as source data, even if they
                # do not follow Nature's exact "Source Data Fig." naming convention.
                role = "source_data_workbook"
        elif ext == ".csv": role = "data_csv"
        n_sheets = 0
        sheet_names = ""
        if ext == ".xlsx":
            try:
                wb = openpyxl.load_workbook(f, read_only=True)
                sheet_names = "; ".join(wb.sheetnames)
                n_sheets = len(wb.sheetnames)
                wb.close()
            except Exception: pass
        inventory.append({"file_name": str(f.relative_to(folder_path)).replace("\\", "/"), "file_type": ext, "file_size": f.stat().st_size, "number_of_sheets": n_sheets, "sheet_names": sheet_names, "guessed_role": role})
    return inventory


def _build_source_data_inventory(folder_path, excel_files, max_sheets=20, max_rows=10000, max_cols=200):
    """Build source_data_inventory: sheet-level ingestion status per Excel workbook.

    Returns (inventory_rows, summary_dict) where inventory_rows is a list of dicts
    and summary_dict has total_files, total_sheets, processed_sheets, skipped_sheets, error_sheets.
    """
    import openpyxl
    rows = []
    processed_count = 0
    skipped_count = 0
    error_count = 0
    total_sheets = 0

    for fx in excel_files:
        try:
            wb = openpyxl.load_workbook(fx, read_only=True, data_only=True)
        except Exception as exc:
            # Can't open the file at all. Count it as one workbook-level
            # error row so smoke-test summaries do not show confusing 0/0 sheets.
            total_sheets += 1
            rows.append({
                "file_name": fx.name,
                "sheet_name": "",
                "sheet_index": "",
                "rows": "",
                "columns": "",
                "numeric_cell_count": "",
                "text_cell_count": "",
                "detected_table_count": "",
                "extracted_record_count": "",
                "status": "error",
                "skip_reason": f"read error: {exc}",
                "notes": "Unable to open workbook.",
            })
            error_count += 1
            continue

        sheet_count = 0
        for sidx, sname in enumerate(wb.sheetnames):
            if sidx >= max_sheets:
                rows.append({
                    "file_name": fx.name, "sheet_name": sname, "sheet_index": sidx + 1,
                    "rows": "", "columns": "", "numeric_cell_count": "", "text_cell_count": "",
                    "detected_table_count": "", "extracted_record_count": "",
                    "status": "skipped_too_large", "skip_reason": "file exceeds max sheet limit (20)",
                    "notes": "",
                })
                skipped_count += 1
                total_sheets += 1
                continue

            total_sheets += 1
            try:
                ws = wb[sname]
                nrows = ws.max_row or 0
                ncols = ws.max_column or 0

                if nrows < 2 or ncols < 2:
                    rows.append({
                        "file_name": fx.name, "sheet_name": sname, "sheet_index": sidx + 1,
                        "rows": nrows, "columns": ncols,
                        "numeric_cell_count": 0, "text_cell_count": 0,
                        "detected_table_count": "", "extracted_record_count": "",
                        "status": "skipped_empty_sheet", "skip_reason": "empty sheet",
                        "notes": "",
                    })
                    skipped_count += 1
                    continue

                if nrows > max_rows or ncols > max_cols:
                    rows.append({
                        "file_name": fx.name, "sheet_name": sname, "sheet_index": sidx + 1,
                        "rows": nrows, "columns": ncols,
                        "numeric_cell_count": "", "text_cell_count": "",
                        "detected_table_count": "", "extracted_record_count": "",
                        "status": "skipped_too_large", "skip_reason": f"sheet exceeds safe limits ({nrows}r x {ncols}c)",
                        "notes": "",
                    })
                    skipped_count += 1
                    continue

                # Quick scan: count numeric vs text cells
                num_count = 0
                text_count = 0
                scan_limit = min(nrows, 200)
                for r in range(1, scan_limit + 1):
                    for c in range(1, min(ncols + 1, 20)):
                        val = ws.cell(row=r, column=c).value
                        if val is None:
                            continue
                        if isinstance(val, (int, float)):
                            num_count += 1
                        elif isinstance(val, str) and val.strip():
                            text_count += 1
                    # Early stop if we have enough info
                    if num_count > 50 and text_count > 5:
                        break

                if num_count < 5 and text_count > 20:
                    rows.append({
                        "file_name": fx.name, "sheet_name": sname, "sheet_index": sidx + 1,
                        "rows": nrows, "columns": ncols,
                        "numeric_cell_count": num_count, "text_cell_count": text_count,
                        "detected_table_count": "", "extracted_record_count": "",
                        "status": "skipped_text_only", "skip_reason": "text-only sheet / notes page",
                        "notes": "",
                    })
                    skipped_count += 1
                    continue

                if num_count < 5:
                    rows.append({
                        "file_name": fx.name, "sheet_name": sname, "sheet_index": sidx + 1,
                        "rows": nrows, "columns": ncols,
                        "numeric_cell_count": num_count, "text_cell_count": text_count,
                        "detected_table_count": "", "extracted_record_count": "",
                        "status": "skipped_no_numeric_data", "skip_reason": "no numeric cells detected",
                        "notes": "",
                    })
                    skipped_count += 1
                    continue

                # Looks processable
                rows.append({
                    "file_name": fx.name, "sheet_name": sname, "sheet_index": sidx + 1,
                    "rows": nrows, "columns": ncols,
                    "numeric_cell_count": num_count, "text_cell_count": text_count,
                    "detected_table_count": "", "extracted_record_count": "",
                    "status": "processed",
                    "skip_reason": "",
                    "notes": "",
                })
                processed_count += 1

            except Exception as exc:
                rows.append({
                    "file_name": fx.name, "sheet_name": sname, "sheet_index": sidx + 1,
                    "rows": "", "columns": "",
                    "numeric_cell_count": "", "text_cell_count": "",
                    "detected_table_count": "", "extracted_record_count": "",
                    "status": "error",
                    "skip_reason": f"read error: {exc}",
                    "notes": "",
                })
                error_count += 1

        wb.close()

    summary = {
        "total_files": len(excel_files),
        "total_sheets": total_sheets,
        "processed_sheets": processed_count,
        "skipped_sheets": skipped_count,
        "error_sheets": error_count,
        "total_extracted_records": 0,  # filled in later by generate_all_reports
    }
    return rows, summary




def _build_csv_source_data_inventory(csv_files, csv_record_counts=None):
    """Build source_data_inventory rows for CSV inputs.

    CSV files are treated as one sheet-like table for compatibility summaries.
    """
    import pandas as pd

    rows = []
    processed = skipped = errors = 0
    csv_record_counts = csv_record_counts or {}

    for idx, fx in enumerate(csv_files, 1):
        try:
            df = None
            last_exc = None
            for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
                try:
                    df = pd.read_csv(fx, encoding=enc)
                    break
                except Exception as exc:
                    last_exc = exc
            if df is None:
                raise last_exc or ValueError("unable to read csv")

            nrows, ncols = df.shape
            numeric_cell_count = int(df.select_dtypes(include="number").size)
            text_cell_count = int(df.size - numeric_cell_count)
            extracted = int(csv_record_counts.get(str(fx), 0) or csv_record_counts.get(fx.name, 0) or 0)

            if nrows == 0 or ncols == 0:
                status = "skipped_empty_sheet"
                skip_reason = "empty csv"
                skipped += 1
            elif numeric_cell_count < 1:
                status = "skipped_no_numeric_data"
                skip_reason = "no numeric cells detected"
                skipped += 1
            else:
                status = "processed" if extracted > 0 else "processed_with_warnings"
                skip_reason = ""
                processed += 1

            rows.append({
                "file_name": fx.name,
                "sheet_name": "CSV",
                "sheet_index": idx,
                "rows": nrows,
                "columns": ncols,
                "numeric_cell_count": numeric_cell_count,
                "text_cell_count": text_cell_count,
                "detected_table_count": 1 if numeric_cell_count >= 1 else "",
                "extracted_record_count": extracted,
                "status": status,
                "skip_reason": skip_reason,
                "notes": "CSV input treated as one sheet-like table.",
            })
        except Exception as exc:
            rows.append({
                "file_name": fx.name,
                "sheet_name": "CSV",
                "sheet_index": idx,
                "rows": "",
                "columns": "",
                "numeric_cell_count": "",
                "text_cell_count": "",
                "detected_table_count": "",
                "extracted_record_count": "",
                "status": "error",
                "skip_reason": f"read error: {exc}",
                "notes": "Unable to read CSV input.",
            })
            errors += 1

    summary = {
        "total_files": len(csv_files),
        "total_sheets": len(rows),
        "processed_sheets": processed,
        "skipped_sheets": skipped,
        "error_sheets": errors,
        "total_extracted_records": sum(int(r.get("extracted_record_count") or 0) for r in rows if str(r.get("extracted_record_count", "")).isdigit()),
    }
    return rows, summary

def run_folder_pipeline(folder_path, paper_id, output_dir, current_run=None, target_figures_text=None, case_note=None, progress_reporter=None):
    import csv
    from fraud_screen.data_ingestion.read_nature_source_data import scan_nature_excel
    from fraud_screen.data_ingestion.read_csv import read_csv
    from fraud_screen.normalization.nature_excel_to_records import convert_nature_extractions, build_extraction_csv
    from fraud_screen.scoring.cross_file_analysis import run_cross_file_analysis
    from fraud_screen.scoring.risk_score import calculate_risk_report
    from fraud_screen.reporting.json_report import write_json_report
    from fraud_screen.reporting.html_report import write_html_report
    output_dir.mkdir(parents=True, exist_ok=True)
    if progress_reporter:
        progress_reporter.emit(stage="start", message=f"Starting folder pipeline for {paper_id}")
    logs_dir = output_dir / "extraction_logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    inventory = _build_file_inventory(folder_path)
    if progress_reporter:
        progress_reporter.emit(stage="inventory", message=f"Inventory: {len(inventory)} files found", files_done=0, files_total=len(inventory))
    inv_path = output_dir / "file_inventory.csv"
    with open(inv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["file_name","file_type","file_size","number_of_sheets","sheet_names","guessed_role"])
        for i in inventory:
            w.writerow([i[k] for k in ["file_name","file_type","file_size","number_of_sheets","sheet_names","guessed_role"]])
    excel_files = [
        folder_path / i["file_name"]
        for i in inventory
        if i["file_type"] == ".xlsx"
        and i["guessed_role"] in (
            "source_data_main_figure",
            "source_data_extended_figure",
            "source_data_workbook",
            "supplementary_tables",
        )
    ]
    csv_files = [folder_path / i["file_name"] for i in inventory if i["file_type"] == ".csv"]
    all_extractions = []
    _total_files = (len(excel_files) if excel_files else 0) + (len(csv_files) if csv_files else 0)
    for _fi, fx in enumerate(excel_files):
        try:
            if progress_reporter:
                progress_reporter.emit(
                    stage="read_workbook",
                    message=f"Reading workbook: {fx.name}",
                    current_file=fx.name,
                    files_done=_fi,
                    files_total=_total_files,
                )
            extras = scan_nature_excel(fx, progress_reporter=progress_reporter, file_index=_fi, files_total=_total_files)
            all_extractions.extend(extras)
            safe = fx.stem.replace(" ", "_")
            lp = logs_dir / f"{safe}_extraction_log.txt"
            sheets = sorted(set(e.get("sheet_name","") for e in extras))
            with open(lp, "w", encoding="utf-8") as lf:
                lf.write(f"Extraction Log: {fx.name}\n")
                lf.write("="*60 + "\n\n")
                lf.write(f"Total extractions: {len(extras)}\n")
                for s in sheets:
                    cnt = sum(1 for e in extras if e.get("sheet_name")==s)
                    lf.write(f"  Sheet {s}: {cnt} values\n")
        except Exception as exc:
            print(f"  Error: {fx.name}: {exc}")
    records = convert_nature_extractions(all_extractions, paper_id)

    # V1.1.17 reviewed fix: folder-based smoke tests and real uploads should not
    # silently ignore CSV files. CSV records are appended to the same record list
    # while Excel source-data extractions keep their existing path.
    csv_record_counts = {}
    for _ci, cf in enumerate(csv_files):
        try:
            if progress_reporter:
                progress_reporter.emit(
                    stage="read_csv",
                    message=f"Reading CSV: {cf.name}",
                    current_file=cf.name,
                    files_done=(len(excel_files) if excel_files else 0) + _ci,
                    files_total=_total_files,
                )
            csv_records = read_csv(cf)
            for rec in csv_records:
                rec.paper_id = paper_id
                if not rec.figure_id:
                    rec.figure_id = cf.stem
                if not rec.source:
                    rec.source = str(cf)
            records.extend(csv_records)
            csv_record_counts[str(cf)] = len(csv_records)
            csv_record_counts[cf.name] = len(csv_records)
        except Exception as exc:
            print(f"  Error: {cf.name}: {exc}")
            csv_record_counts[str(cf)] = 0
            csv_record_counts[cf.name] = 0

    from fraud_screen.normalization.tidy_data import tidy_records
    records = tidy_records(records)
    if progress_reporter:
        progress_reporter.emit(
            stage="extract_records",
            message=f"Extracted {len(records)} numerical records",
            records_count=len(records),
            files_done=_total_files,
            files_total=_total_files,
        )
    csv_path = output_dir / f"{paper_id}_all_extracted_records.csv"
    build_extraction_csv(records, all_extractions, csv_path)
    from fraud_screen.main import _run_detectors
    if progress_reporter:
        progress_reporter.emit(
            stage="run_detectors",
            message=f"Running anomaly detectors on {len(records)} records",
            records_count=len(records),
        )
    flags = _run_detectors(records)
    cross_flags = run_cross_file_analysis(records, paper_id)
    flags.extend(cross_flags)
    report = calculate_risk_report(paper_id, flags)
    if progress_reporter:
        progress_reporter.emit(
            stage="run_detectors",
            message=f"Detectors complete: {len(flags)} flags found",
            records_count=len(records),
            flags_count=len(flags),
        )
    json_path = output_dir / f"{paper_id}_anomaly_report.json"
    html_path = output_dir / f"{paper_id}_anomaly_report.html"
    _write_review_priority(flags, output_dir / f"{paper_id}_manual_review_priority.csv")

    # V1.1.16 reviewed fix: build source_data_inventory before any report
    # writers use inventory_summary. The Codex version used sdi_summary before
    # assignment, which caused real uploads to fail even though unit tests passed.
    excel_sdi_rows, excel_sdi_summary = _build_source_data_inventory(folder_path, excel_files)
    csv_sdi_rows, csv_sdi_summary = _build_csv_source_data_inventory(csv_files, csv_record_counts)
    sdi_rows = excel_sdi_rows + csv_sdi_rows
    sdi_summary = {
        "total_files": excel_sdi_summary.get("total_files", 0) + csv_sdi_summary.get("total_files", 0),
        "total_sheets": excel_sdi_summary.get("total_sheets", 0) + csv_sdi_summary.get("total_sheets", 0),
        "processed_sheets": excel_sdi_summary.get("processed_sheets", 0) + csv_sdi_summary.get("processed_sheets", 0),
        "skipped_sheets": excel_sdi_summary.get("skipped_sheets", 0) + csv_sdi_summary.get("skipped_sheets", 0),
        "error_sheets": excel_sdi_summary.get("error_sheets", 0) + csv_sdi_summary.get("error_sheets", 0),
        "total_extracted_records": len(records),
    }

    # Fill extracted_record_count per sheet from actual extractions so the
    # inventory is auditable rather than just a workbook scan.
    extraction_counts = {}
    for ext in all_extractions:
        key = (ext.get("file_name", ""), ext.get("sheet_name", ""))
        extraction_counts[key] = extraction_counts.get(key, 0) + 1
    for row in sdi_rows:
        key = (row.get("file_name", ""), row.get("sheet_name", ""))
        cnt = extraction_counts.get(key, 0)
        row["extracted_record_count"] = cnt
        status = str(row.get("status", ""))
        if cnt > 0 and status.startswith("skipped"):
            # V1.1.17 reviewed fix: the quick workbook inventory scan is a
            # lightweight estimate. If the real extractor succeeded, the sheet
            # must not remain marked as skipped.
            row["status"] = "processed_with_warnings"
            row["skip_reason"] = ""
            row["notes"] = "Structured records were extracted; quick inventory scan initially marked this sheet as skipped."
        elif row.get("status") == "processed" and cnt == 0:
            row["status"] = "processed_with_warnings"
            row["notes"] = "Sheet had numeric cells but no structured records were extracted."

    # Recompute inventory summary after reconciling quick scan status with actual
    # extraction counts, so JSON/HTML/smoke-test summaries match the CSV rows.
    sdi_summary["total_sheets"] = len(sdi_rows)
    sdi_summary["processed_sheets"] = sum(
        1 for r in sdi_rows if str(r.get("status", "")) in ("processed", "processed_with_warnings")
    )
    sdi_summary["skipped_sheets"] = sum(
        1 for r in sdi_rows if str(r.get("status", "")).startswith("skipped")
    )
    sdi_summary["error_sheets"] = sum(
        1 for r in sdi_rows if str(r.get("status", "")) == "error"
    )

    sdi_path = output_dir / "source_data_inventory.csv"
    with open(sdi_path, "w", newline="", encoding="utf-8-sig") as sf:
        sdi_fields = ["file_name","sheet_name","sheet_index","rows","columns",
                      "numeric_cell_count","text_cell_count","detected_table_count",
                      "extracted_record_count","status","skip_reason","notes"]
        w_sdi = csv.DictWriter(sf, fieldnames=sdi_fields, extrasaction="ignore")
        w_sdi.writeheader()
        w_sdi.writerows(sdi_rows)
    print(f"  Source data inventory: {sdi_path} ({len(sdi_rows)} sheets, "
          f"{sdi_summary['processed_sheets']} processed, "
          f"{sdi_summary['skipped_sheets']} skipped, "
          f"{sdi_summary['error_sheets']} errors)")

    # Write JSON report after inventory_summary has been computed, so JSON
    # downloads carry the same sheet-level overview as HTML/metadata.
    write_json_report(report, json_path, current_run=current_run, inventory_summary=sdi_summary)

    # Update current_run manifest with inventory path
    if current_run:
        current_run.source_data_inventory_path = str(sdi_path)
        current_run.save_manifest()

    print(f"  Total extractions: {len(all_extractions)}")
    sep = "=" * 60
    print(f"\n{sep}")
    # Generate fraud screening reports
    from fraud_screen.reporting.fraud_report import generate_all_reports
    if progress_reporter:
        progress_reporter.emit(stage="generate_reports", message=f"Generating HTML, JSON, and CSV reports", flags_count=len(flags), records_count=len(records))
    generate_all_reports(flags, records, all_extractions, inventory, paper_id, output_dir, current_run, inventory_summary=sdi_summary)

    # V1.1.19: Target Figure Review (lightweight, no deep scan)
    if target_figures_text:
        from fraud_screen.target_review import (
            parse_target_figures, match_target_figures, write_target_figure_review,
            compute_review_summary, inject_target_review_section,
        )
        tr_targets = parse_target_figures(target_figures_text)
        if tr_targets:
            sdi_path = output_dir / "source_data_inventory.csv"
            extracted_records_path = output_dir / f"{paper_id}_all_extracted_records.csv"
            anomaly_details_path = output_dir / f"{paper_id}_anomaly_data_details.csv"
            tr_results = match_target_figures(
                targets=tr_targets,
                extracted_records_path=extracted_records_path,
                source_inventory_path=sdi_path,
                anomaly_flags=flags,
                anomaly_details_path=anomaly_details_path,
            )
            write_target_figure_review(tr_results, output_dir, paper_id)
            tr_summary = compute_review_summary(tr_results)
            html_path = output_dir / f"{paper_id}_fraud_screening_report.html"
            inject_target_review_section(html_path, tr_results)
            json_path = output_dir / f"{paper_id}_anomaly_report.json"
            if json_path.exists():
                try:
                    import json as _json
                    with open(json_path, "r", encoding="utf-8") as _jf:
                        _jr = _json.load(_jf)
                    _jr["target_figure_review"] = tr_summary
                    with open(json_path, "w", encoding="utf-8") as _jf:
                        _json.dump(_jr, _jf, indent=2, ensure_ascii=False)
                except Exception as _exc:
                    print(f"  Warning: could not update JSON with target review summary: {_exc}")
            if current_run:
                current_run.target_figure_review_path = str(output_dir / "target_figure_review.csv")
                current_run.save_manifest()
            print(f"  Target Figure Review: {len(tr_targets)} targets, "
                  f"{tr_summary['matched_count']} matched, "
                  f"{tr_summary['matched_with_flags_count']} with flags, "
                  f"{tr_summary['not_found_count']} not found")


    # V1.1.21 reviewed fix: Case Review Report generation
    # Codex added case_review.py and app download paths, but did not actually
    # create case_review_summary.csv / case_review_report.md in the pipeline.
    # Generate them here after target review and core reports are available.
    if case_note or target_figures_text:
        try:
            import json as _json
            import csv as _csv
            from fraud_screen.case_review import (
                build_case_review_summary,
                write_case_review_csv,
                write_case_review_report_md,
            )
            from fraud_screen.reporting.fraud_report import _inject_case_review_html

            def _read_csv_dicts(_path):
                _path = output_dir / _path if isinstance(_path, str) else _path
                if not _path or not _path.exists():
                    return []
                with open(_path, "r", encoding="utf-8-sig", newline="") as _f:
                    return list(_csv.DictReader(_f))

            target_rows = _read_csv_dicts(output_dir / "target_figure_review.csv")
            anomaly_rows = _read_csv_dicts(output_dir / f"{paper_id}_anomaly_data_details.csv")
            manual_rows = _read_csv_dicts(output_dir / f"{paper_id}_manual_review_priority.csv")

            json_path = output_dir / f"{paper_id}_anomaly_report.json"
            json_report = {}
            if json_path.exists():
                try:
                    with open(json_path, "r", encoding="utf-8") as _jf:
                        json_report = _json.load(_jf)
                except Exception:
                    json_report = {}

            metadata = {}
            if current_run:
                metadata = current_run.to_dict()
            metadata.update({
                "paper_id": paper_id,
                "display_title": getattr(current_run, "display_title", paper_id) if current_run else paper_id,
                "uploaded_file_names": getattr(current_run, "uploaded_file_names", []) if current_run else [],
                "input_fingerprint": getattr(current_run, "input_fingerprint", "") if current_run else "",
                "session_id": getattr(current_run, "session_id", "") if current_run else "",
                "report_generated_date": getattr(current_run, "report_generated_date", "") if current_run else "",
            })

            run_params = json_report.get("run_parameters", {}) or {}
            if current_run:
                run_params = {
                    **run_params,
                    "fraud_screen_version": getattr(current_run, "fraud_screen_version", ""),
                    "input_fingerprint": getattr(current_run, "input_fingerprint", ""),
                    "config_hash": getattr(current_run, "config_hash", ""),
                    "detector_config_hash": getattr(current_run, "detector_config_hash", ""),
                    "deterministic_run": getattr(current_run, "deterministic_run", True),
                    "target_figures_text": getattr(current_run, "target_figures_text", ""),
                }

            rl = json_report.get("report_level", {}) or {
                "classification": summary.get("report_level_classification", ""),
                "label": summary.get("report_level_label", ""),
                "message": summary.get("report_level_message", ""),
            }

            case_summary = build_case_review_summary(
                metadata=metadata,
                run_parameters=run_params,
                inventory_summary=sdi_summary,
                report_level=rl,
                target_figure_review_rows=target_rows,
                anomaly_rows=anomaly_rows,
                manual_review_rows=manual_rows,
                case_note=case_note or "",
            )
            case_csv = write_case_review_csv(case_summary, output_dir)
            case_md = write_case_review_report_md(case_summary, metadata, target_rows, output_dir)

            # Add case review summary to JSON without breaking existing structure.
            if json_path.exists():
                try:
                    with open(json_path, "r", encoding="utf-8") as _jf:
                        _jr = _json.load(_jf)
                    _jr["case_review_summary"] = {
                        "case_note": case_summary.get("case_note", ""),
                        "target_count": case_summary.get("target_count", 0),
                        "matched_target_count": case_summary.get("matched_target_count", 0),
                        "matched_with_flags_count": case_summary.get("matched_with_flags_count", 0),
                        "matched_no_flags_count": case_summary.get("matched_no_flags_count", 0),
                        "not_found_target_count": case_summary.get("not_found_target_count", 0),
                        "total_anomaly_flags": case_summary.get("total_anomaly_flags", 0),
                        "p1_count": case_summary.get("p1_count", 0),
                        "p2_count": case_summary.get("p2_count", 0),
                        "p3_count": case_summary.get("p3_count", 0),
                        "coverage_limitations": case_summary.get("coverage_limitations", ""),
                        "interpretation_note": case_summary.get("interpretation_note", "Statistical anomalies are not evidence of research misconduct."),
                    }
                    with open(json_path, "w", encoding="utf-8") as _jf:
                        _json.dump(_jr, _jf, indent=2, ensure_ascii=False)
                except Exception as _exc:
                    print(f"  Warning: could not update JSON with case review summary: {_exc}")

            html_path = output_dir / f"{paper_id}_fraud_screening_report.html"
            _inject_case_review_html(html_path, case_summary)

            if current_run:
                current_run.case_review_summary_path = str(case_csv)
                current_run.case_review_report_md_path = str(case_md)
                current_run.save_manifest()
            print(f"  Case Review Report: {case_md}")
        except Exception as _exc:
            print(f"  Warning: could not generate case review report: {_exc}")

    if progress_reporter:
        progress_reporter.emit(
            stage="complete",
            message=f"Screening completed for {paper_id}",
            flags_count=len(flags),
            records_count=len(records),
        )
    print(f"  Folder Pipeline Complete - {paper_id}")
    print(sep)
    print(f"  Files: {len(excel_files) + len(csv_files)}  Extractions: {len(all_extractions)}  Records: {len(records)}  Flags: {len(flags)}  Score: {report.total_score}")
    print(sep)
    return {
        "inventory": inventory,
        "extractions": all_extractions,
        "records": records,
        "flags": flags,
        "report": report,
        "output_dir": str(output_dir),
    }


def _write_review_priority(flags, output_path):
    import csv
    priority = ["detect_constant_offsets","detect_exact_duplicate_vectors","detect_rounded_duplicate_vectors","check_sem_sd_n","cross_file_similarity","check_terminal_digit_uniformity"]
    sorted_f = sorted(flags, key=lambda f: (-(priority.index(f.detector) if f.detector in priority else 99), -f.risk_points))
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["priority_rank","risk_level","detector","figure_id","description","evidence_summary","suggested_check"])
        for r, flag in enumerate(sorted_f, 1):
            w.writerow([r, flag.risk_points, flag.detector, flag.figure_id, flag.description[:100], str(flag.evidence)[:150], flag.recommendation])
