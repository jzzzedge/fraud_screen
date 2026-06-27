import streamlit as st
import uuid, json, csv, zipfile, os, shutil
from pathlib import Path
from fraud_screen.current_run import create_current_run_from_uploads, CurrentRun
from fraud_screen.safe_mode import SAFE_MODE_LIMITS, LIGHT_DETECTORS, DISABLED_IN_SAFE_MODE, check_limits
from fraud_screen.reporting.summary_loader import load_current_run_summary
from fraud_screen.progress import ProgressReporter
import time
import sys, platform
from fraud_screen import __version__ as FRAUD_SCREEN_VERSION
from fraud_screen.config import load_config
from fraud_screen.reproducibility import compute_config_hash, compute_detector_config_hash

st.set_page_config(page_title="fraud_screen: Research Source Data Numerical Anomaly Screening Demo", layout="wide")

DISCLAIMER = "Statistical anomalies do not prove research misconduct. This tool is for initial screening and human review priority sorting only."
DISCLAIMER_CN = "统计异常不等于学术不端证据。本工具仅用于科研诚信初筛和人工复核优先级排序。"

def safe_read_csv_rows(path):
    for enc in ["utf-8-sig", "utf-8", "gb18030", "gbk"]:
        try:
            with open(path, "r", encoding=enc) as f:
                return list(csv.reader(f))
        except (UnicodeDecodeError, UnicodeError): continue
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        return list(csv.reader(f))

def safe_read_csv_dict(path):
    for enc in ["utf-8-sig", "utf-8", "gb18030", "gbk"]:
        try:
            with open(path, "r", encoding=enc) as f:
                return list(csv.DictReader(f))
        except (UnicodeDecodeError, UnicodeError): continue
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        return list(csv.DictReader(f))

def write_current_zip(output_dir: Path, zip_path: Path) -> None:
    """Create a ZIP package containing only files from the current output directory."""
    output_dir = Path(output_dir)
    zip_path = Path(zip_path)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zz:
        for fn in sorted(output_dir.iterdir()):
            if fn.is_file() and fn.resolve() != zip_path.resolve():
                zz.write(fn, arcname=fn.name)

def build_report_paths(report_dir: Path, paper_id: str) -> dict:
    report_dir = Path(report_dir)
    return {
        "html": str(report_dir / f"{paper_id}_fraud_screening_report.html"),
        "json": str(report_dir / f"{paper_id}_anomaly_report.json"),
        "details_csv": str(report_dir / f"{paper_id}_anomaly_data_details.csv"),
        "review_csv": str(report_dir / f"{paper_id}_manual_review_queue.csv"),
        "quality_csv": str(report_dir / f"{paper_id}_data_quality_report.csv"),
        "metadata_csv": str(report_dir / f"{paper_id}_report_metadata.csv"),
        "manifest": str(report_dir / "current_run_manifest.json"),
        "source_data_inventory": str(report_dir / "source_data_inventory.csv"),
        "zip": str(report_dir / f"{paper_id}_all_reports.zip"),
        "performance_log": str(report_dir / f"{paper_id}_performance_log.csv"),
        "skipped_data": str(report_dir / f"{paper_id}_skipped_data_report.csv"),
        "target_figure_review": str(report_dir / "target_figure_review.csv"),
        "case_review_csv": str(report_dir / "case_review_summary.csv"),
        "case_review_md": str(report_dir / "case_review_report.md"),
    }

if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid.uuid4())[:8]
    sid = st.session_state.session_id
    st.session_state.upload_dir = Path(f"demo_uploads/{sid}")
    st.session_state.report_dir = Path(f"demo_reports/{sid}")
    st.session_state.upload_dir.mkdir(parents=True, exist_ok=True)
    st.session_state.report_dir.mkdir(parents=True, exist_ok=True)

for _key, _default in {
    "processing": False,
    "results": None,
    "cancel_requested": False,
    "run_start_time": None,
    "elapsed_seconds": 0.0,
    "current_run": None,
    "current_report_paths": {},
    "current_run_manifest": {},
    "processing_payload": None,
}.items():
    if _key not in st.session_state:
        st.session_state[_key] = _default

# ----- TITLE -----
st.title("fraud_screen")
st.markdown("**Research Source Data Numerical Anomaly Screening Demo**")
st.markdown("Upload paper Source Data files, screen numerical patterns, review target figures, and generate structured manual review reports.")
st.info("This demo helps organize numerical anomaly screening for scientific Source Data. It supports Excel / CSV uploads, produces risk summaries, target figure review, case review reports, and reproducibility metadata.")
st.caption("**Important:** Statistical anomalies are not evidence of research misconduct. Results are intended for screening and manual review prioritization only.")

# ----- SIDEBAR -----
with st.sidebar:
    st.header("Settings")
    paper_id = st.text_input("Paper ID", value="demo_paper")
    aggressive = st.toggle("Aggressive screening mode", value=False)
    gen_reviewer = st.toggle("Generate reviewer report", value=True)
    config_path = st.text_input("Config path", value="config/default_thresholds.yaml")
    case_note = st.text_area(
        "Case review note / known concerns",
        placeholder="Example: Retraction notice mentions concerns involving Fig. 5c, Fig. 5d/e, Fig. 3c, and Extended Data Fig. 5c. This note is used only to organize target review output and does not affect detection.",
        help="Optional: describe known case concerns. Does not affect detection algorithms or risk scores.",
    )
    st.caption("案例复核报告只用于组织人工复核线索，不构成学术不端判断。")
    target_figures_text = st.text_area(
        "Target figures / panels for review",
        placeholder="Fig. 5c, Fig. 5d, Fig. 3c, Extended Data Fig. 5c",
        help="Optional: comma/newline/semicolon-separated target figures for lightweight review.",
    )
    st.divider()
    st.caption("建议上传论文 Source Data Excel、Supplementary Tables 或 CSV。真实论文文件格式可能不统一，系统会生成 source_data_inventory.csv 说明每个 sheet 的读取状态。")
if st.button("Cancel screening"):
    st.session_state.cancel_requested = True
    st.warning("Cancel requested. Current phase will complete before stopping.")

# ----- UPLOAD -----
col1, col2 = st.columns([2, 1])
with col1:
    uploaded = st.file_uploader("Upload paper files (PDF / XLSX / CSV / ZIP)", type=["pdf","xlsx","xls","csv","zip"], accept_multiple_files=True, key="fu")
with col2:
    demo_run = st.button("Run built-in demo", type="secondary", use_container_width=True)
    st.caption("Uses synthetic data for demonstration. Does not correspond to any real paper.")
    run_btn = st.button("Start screening", type="primary", use_container_width=True)

# ----- DEMO -----
if demo_run:
    with st.spinner("Generating synthetic demo paper..."):
        from fraud_screen.synthetic.generate_synthetic_batch import generate_paper_folder
        sd = st.session_state.upload_dir / "synth_demo"
        if sd.exists(): shutil.rmtree(sd)
        generate_paper_folder(st.session_state.upload_dir, "synth_demo", "duplicate_vector", 42)
        st.session_state.processing_payload = {
            "paper_id": "synth_demo",
            "input_dir": str(sd),
            "output_dir": str(st.session_state.report_dir / "synth_demo"),
            "run_type": "built_in_demo",
            "target_figures_text": target_figures_text,
            "case_note": case_note,
        }
        st.session_state.current_run = None
        st.session_state.processing = True
    st.session_state.run_start_time = time.time()
    st.rerun()

# ----- UPLOAD HANDLER -----
if uploaded and run_btn:
    current_run = create_current_run_from_uploads(
        paper_id=paper_id,
        uploaded_files=uploaded,
        run_type="user_upload",
        base_output_dir="demo_reports",
    )
    # V1.1.20: set reproducibility metadata
    current_run.fraud_screen_version = FRAUD_SCREEN_VERSION
    current_run.python_version = sys.version
    current_run.platform = sys.platform
    current_run.config_path = config_path
    current_run.aggressive_mode = aggressive
    current_run.generate_reviewer_report = gen_reviewer
    current_run.target_figures_text = target_figures_text
    current_run.case_note = case_note
    current_run.deterministic_run = True
    current_run.random_seed = None
    cfg = load_config(config_path) if config_path else load_config()
    current_run.config_hash = compute_config_hash(config_path)
    current_run.detector_config_hash = compute_detector_config_hash(cfg)
    if target_figures_text:
        from fraud_screen.target_review import parse_target_figures
        try:
            parsed = parse_target_figures(target_figures_text) or []
            current_run.target_figures_normalized = [t.get("figure_id", "") for t in parsed]
        except Exception:
            current_run.target_figures_normalized = []
    uploads_dir = Path(current_run.output_dir) / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    for uf in uploaded:
        out_path = uploads_dir / uf.name
        out_path.write_bytes(uf.getvalue())
        if uf.name.lower().endswith(".zip"):
            try:
                with zipfile.ZipFile(out_path, "r") as z:
                    z.extractall(uploads_dir)
            except Exception:
                pass
    st.session_state.current_run = current_run
    st.session_state.processing_payload = {
        "paper_id": paper_id,
        "input_dir": str(uploads_dir),
        "output_dir": current_run.output_dir,
        "run_type": "user_upload",
        "target_figures_text": target_figures_text,
        "case_note": case_note,
    }
    st.session_state.run_start_time = time.time()
    st.session_state.processing = True
    st.rerun()

# ----- PROCESSING -----
if st.session_state.processing:
    if st.session_state.cancel_requested:
        st.warning("Screening canceled by user. Partial results may be available.")
        st.session_state.processing = False
        st.session_state.cancel_requested = False
        st.rerun()
    _elapsed = time.time() - st.session_state.run_start_time if st.session_state.run_start_time else 0
    if _elapsed > SAFE_MODE_LIMITS["max_runtime_seconds"]:
        st.warning("Reached runtime limit. Returning partial results.")
        st.session_state.processing = False
        st.session_state.results = {"paper_id": pv, "report_dir": str(rd_)}
        st.rerun()
    payload = st.session_state.processing_payload or {}
    pv = payload.get("paper_id", paper_id)
    pvd = Path(payload.get("input_dir", st.session_state.upload_dir / pv))
    rd_ = Path(payload.get("output_dir", st.session_state.report_dir / pv))
    current_run = st.session_state.current_run
    if not pvd.exists():
        st.error("No files found. Please upload paper files or click Run built-in demo.")
        st.session_state.processing = False
    else:
        rd_.mkdir(parents=True, exist_ok=True)
        # Processing progress UI
        progress_bar = st.progress(0, text="Starting screening...")
        stage_placeholder = st.empty()
        metrics_placeholder = st.empty()
        activity_placeholder = st.empty()
        warning_placeholder = st.empty()
        completion_placeholder = st.empty()
        activity_log = []
        _STAGE_PROGRESS = {
            "start": 0.05,
            "inventory": 0.15,
            "read_workbook": 0.30,
            "read_sheet": 0.35,
            "read_csv": 0.45,
            "extract_records": 0.60,
            "run_detectors": 0.75,
            "generate_reports": 0.88,
            "generate_zip": 0.95,
            "complete": 1.0,
        }
        def on_progress(event):
            activity_log.append(event)
            recent = activity_log[-30:]
            pct = _STAGE_PROGRESS.get(event.stage, 0.0)
            if event.stage == "read_sheet" and event.sheets_total:
                pct = 0.30 + min(max(event.sheets_done / event.sheets_total, 0), 1) * 0.25
            elif event.stage in ("read_workbook", "read_csv") and event.files_total:
                pct = max(pct, 0.25 + min(max(event.files_done / event.files_total, 0), 1) * 0.20)
            progress_bar.progress(min(max(pct, 0.0), 1.0), text=f"{event.stage}: {event.message}")
            stage_placeholder.info(f"**{event.stage}** - {event.message}")
            cf = event.current_file or "-"
            cs = event.current_sheet or "-"
            rc = event.records_count or 0
            fc = event.flags_count or 0
            el = event.elapsed_seconds
            file_progress = f"{event.files_done}/{event.files_total}" if event.files_total else "-"
            sheet_progress = f"{event.sheets_done}/{event.sheets_total}" if event.sheets_total else "-"
            metrics_placeholder.markdown(
                f"**Current file:** {cf} | **Current sheet:** {cs} | "
                f"**Files:** {file_progress} | **Sheets:** {sheet_progress} | "
                f"**Records extracted:** {rc} | **Flags found:** {fc} | "
                f"**Elapsed time:** {el:.1f}s"
            )
            log_lines = "\n".join(
                f"[{e.elapsed_seconds:>5.1f}s] {e.stage} - {e.message}"
                for e in recent
            )
            activity_placeholder.code(f"Processing activity:\n{log_lines}")
            if el > 90:
                warning_placeholder.info(
                    "This run is taking longer than usual. "
                    "You can wait for completion or cancel and try fewer files."
                )
            elif el > 30:
                warning_placeholder.info(
                    "Still working. Large workbooks or many sheets may take longer. "
                    "The app is continuing to process your files."
                )
            if event.stage == "complete":
                completion_placeholder.success("Screening completed.\nReports are ready for download.")
                warning_placeholder.empty()
        reporter = ProgressReporter(callback=on_progress)
        reporter.emit(stage="start", message="Preparing screening run")
        try:
            from fraud_screen.folder_pipeline import run_folder_pipeline
            target_figures_text = payload.get("target_figures_text", "")
            case_note = payload.get("case_note", "")
            run_folder_pipeline(pvd, pv, rd_, current_run=current_run, target_figures_text=target_figures_text, case_note=case_note, progress_reporter=reporter)
            if gen_reviewer:
                from fraud_screen.reviewer import run_reviewer_pipeline
                jp = rd_ / f"{pv}_anomaly_report.json"
                fl = []
                if jp.exists():
                    with open(jp, "r", encoding="utf-8-sig") as f:
                        rpt = json.load(f); fl = rpt.get("flags", [])
                run_reviewer_pipeline(fl, pv, [], rd_)
            if not any(e.stage == "complete" for e in activity_log):
                reporter.emit(stage="complete", message="Screening completed")
            paths = build_report_paths(rd_, pv)
            if current_run:
                current_run.html_report_path = paths["html"]
                current_run.json_report_path = paths["json"]
                current_run.csv_report_path = paths["details_csv"]
                current_run.anomaly_csv_path = paths["details_csv"]
                current_run.manual_review_csv_path = paths["review_csv"]
                current_run.data_quality_csv_path = paths["quality_csv"]
                current_run.metadata_csv_path = paths["metadata_csv"]
                current_run.source_data_inventory_path = paths.get("source_data_inventory", "")
                current_run.target_figure_review_path = paths.get("target_figure_review", "")
                current_run.case_review_summary_path = paths.get("case_review_csv", "")
                current_run.case_review_report_md_path = paths.get("case_review_md", "")
                current_run.zip_report_path = paths["zip"]
                current_run.save_manifest()
                reporter.emit(stage="generate_zip", message="Generating ZIP package")
                write_current_zip(rd_, Path(paths["zip"]))
                current_run.save_manifest()
            elif payload.get("run_type") == "built_in_demo":
                reporter.emit(stage="generate_zip", message="Generating ZIP package")
                write_current_zip(rd_, Path(paths["zip"]))
            st.session_state.results = {"paper_id": pv, "report_dir": str(rd_)}
            st.session_state.current_report_paths = paths
            if current_run:
                st.session_state.current_run_manifest = current_run.to_dict()
            else:
                st.session_state.current_run_manifest = {"paper_id": pv, "run_type": payload.get("run_type", "built_in_demo"), "output_dir": str(rd_), **paths}
        except Exception as e:
            import traceback
            last_stage = reporter.last_event.stage if reporter.last_event else "-"
            progress_bar.progress(1.0, text="Screening stopped due to an error")
            stage_placeholder.error(f"Screening stopped due to an error.\n\n**Last completed stage:** {last_stage}\n\n**Error message:** {e}")
            with st.expander("Technical details"):
                st.code(traceback.format_exc())
            warning_placeholder.empty()
            completion_placeholder.empty()
            if activity_log:
                log_lines = "\n".join(
                    f"[{e.elapsed_seconds:>5.1f}s] {e.stage} - {e.message}"
                    for e in activity_log[-30:]
                )
                activity_placeholder.code(f"Processing activity:\n{log_lines}")
        st.session_state.processing = False; st.rerun()

# ----- RESULTS -----
if st.session_state.results:
    rd_ = Path(st.session_state.results["report_dir"])
    pv = st.session_state.results["paper_id"]

    # V1.1.18: load summary from generated report files
    s = load_current_run_summary(rd_, pv)

    cr = st.session_state.current_run
    display_title = cr.display_title if cr and cr.display_title else pv

    st.divider()
    st.header(f"Results for {display_title}")

    if s["summary_load_error"]:
        st.warning("页面汇总读取失败，但报告文件已生成，请下载 JSON/CSV 查看。")
    else:
        c1,c2,c3,c4 = st.columns(4)
        with c1:
            st.metric("Risk Score", s["risk_score"])
            st.caption(f"Level: {s['risk_level']}")
        with c2:
            st.metric("Anomaly Flags", s["anomaly_flags_count"])
        with c3:
            st.metric("High / Med / Low", f"{s['high_count']}/{s['medium_count']}/{s['low_count']}")
        with c4:
            st.metric("P1 / P2 / P3", f"{s['p1_count']}/{s['p2_count']}/{s['p3_count']}")

    # Report level conclusion
    rl_class = s.get("report_level_classification", "")
    rl_label = s.get("report_level_label", "")
    if rl_class:
        info_func_map = {"no_flags": st.info, "only_weak_low_priority": st.success, "has_medium_priority": st.warning, "has_high_priority": st.error}
        info_fn = info_func_map.get(rl_class, st.info)
        info_fn(f"**整体判断：{rl_label}**")
    elif s["anomaly_flags_count"] == 0 and not s["summary_load_error"]:
        st.info("No anomalies detected under current rules. This does not confirm the paper is free of issues.")

    # Skipped sheets warning
    if s.get("skipped_sheets", 0) > 0:
        st.info(f"部分工作表未进入数值筛查（{s.get('skipped_sheets', 0)} 个），详情请查看 source_data_inventory.csv。")
    with st.expander("Risk level explanation"):
        st.markdown("Level 0 (no obvious anomaly): score < 10")
        st.markdown("Level 1 (low anomaly signal): 10 <= score < 30")
        st.markdown("Level 2 (moderate anomaly signal): 30 <= score < 50")
        st.markdown("Level 3 (high anomaly signal): 50 <= score < 70")
        st.markdown("Level 4 (very high anomaly signal): score >= 70")
    st.caption("Risk level represents human review priority, not probability of misconduct.")

    # Top 20 review items (from JSON if available)
    jp = rd_ / f"{pv}_anomaly_report.json"
    json_flags = []
    if jp.exists():
        try:
            with open(jp, "r", encoding="utf-8-sig") as f:
                rpt = json.load(f)
            json_flags = rpt.get("flags", [])
        except Exception:
            json_flags = []
    if json_flags:
        st.subheader("Top 20 Manual Review Items")
        st.caption("P1 = Priority review | P2 = Recommended check | P3 = Appendix clue")
        rows = []
        for fl in sorted(json_flags, key=lambda x: -x.get("risk_points",0))[:20]:
            pt = fl.get("risk_points",0)
            prio = "P1" if pt>=30 else "P2" if pt>=15 else "P3"
            ev = fl.get("evidence",{}); es = json.dumps(ev,ensure_ascii=False)[:120] if isinstance(ev,dict) else str(ev)[:120]
            rows.append({"P":prio,"C":fl.get("severity",""),"Detector":fl.get("detector",""),"Pts":pt,"Figure":fl.get("figure_id",""),"Evidence":es,"Action":fl.get("recommendation","")})
        st.dataframe(rows, use_container_width=True)

    # Downloads
    st.subheader("Download Reports")
    paths = st.session_state.current_report_paths or build_report_paths(rd_, pv)
    if not paths:
        st.warning("本次运行报告尚未生成，请先点击 Start screening。")

    def rb(p_):
        if not p_: return None
        pp = Path(p_); return pp.read_bytes() if pp.exists() else None
    def btn(lbl, p_, mime, k):
        d = rb(p_); fn_ = os.path.basename(str(p_)) if p_ else "not_generated"
        if d: st.download_button(lbl, d, fn_, mime, key=k)
        else: st.button(lbl+" (not generated)", disabled=True, key=k)
    a,b,c = st.columns(3)
    d,e,f = st.columns(3)
    with a: btn("DL HTML", paths.get("html"), "text/html", "k1")
    with b: btn("DL JSON", paths.get("json"), "application/json", "k2")
    with c: btn("DL Anomaly CSV", paths.get("details_csv"), "text/csv", "k3")
    with d: btn("DL Review Queue", paths.get("review_csv"), "text/csv", "k4")
    with e: btn("DL Quality Report", paths.get("quality_csv"), "text/csv", "k5")
    with f: btn("DL All Reports ZIP", paths.get("zip"), "application/zip", "k6")
    g,h,i = st.columns(3)
    with g: btn("DL Manifest", paths.get("manifest"), "application/json", "k7")
    with h: btn("DL Report Metadata", paths.get("metadata_csv"), "text/csv", "k8")
    with i: btn("DL Performance Log", paths.get("performance_log"), "text/csv", "k9")
    j,k,l = st.columns(3)
    with j: btn("DL Target Review", paths.get("target_figure_review"), "text/csv", "k10")
    m,n,o = st.columns(3)
    with m: btn("DL Case Review CSV", paths.get("case_review_csv"), "text/csv", "k11")
    with n: btn("DL Case Review MD", paths.get("case_review_md"), "text/markdown", "k12")

    with st.expander("当前下载文件信息"):
        manifest = st.session_state.current_run_manifest or {}
        debug_info = {
            "session_id": manifest.get("session_id", ""),
            "input_fingerprint": manifest.get("input_fingerprint", ""),
            "display_title": manifest.get("display_title", ""),
            "report_generated_date": manifest.get("report_generated_date", ""),
            "html_report_path": paths.get("html", ""),
            "json_report_path": paths.get("json", ""),
            "zip_report_path": paths.get("zip", ""),
            "manifest_path": paths.get("manifest", ""),
        }
        # V1.1.18: debug info
        debug_info["summary_source"] = s.get("summary_source", "")
        debug_info["summary_load_error"] = s.get("summary_load_error", True)
        debug_info["anomaly_csv_rows"] = s.get("anomaly_csv_rows", 0)
        debug_info["manual_review_csv_rows"] = s.get("manual_review_csv_rows", 0)
        debug_info["json_report_path"] = s.get("json_report_path", "")
        debug_info["anomaly_csv_path"] = s.get("anomaly_csv_path", "")
        debug_info["manual_review_csv_path"] = s.get("manual_review_csv_path", "")
        # V1.1.20: run parameters and consistency checks
        debug_info["fraud_screen_version"] = manifest.get("fraud_screen_version", "")
        debug_info["config_hash"] = manifest.get("config_hash", "")
        debug_info["aggressive_mode"] = manifest.get("aggressive_mode", False)
        debug_info["generate_reviewer_report"] = manifest.get("generate_reviewer_report", True)
        debug_info["target_figures_text"] = manifest.get("target_figures_text", "")
        debug_info["detector_config_hash"] = manifest.get("detector_config_hash", "")
        debug_info["json_flags_count"] = s.get("json_flags_count", -1)
        debug_info["summary_consistency_warning"] = s.get("summary_consistency_warning", "")
        st.write(debug_info)

    st.divider()
    st.caption(DISCLAIMER_CN)

# ----- BOTTOM -----
st.divider()
st.caption("fraud_screen V1.2.0-beta")
st.divider()
st.header("Usage Notes")
x,y = st.columns(2)
with x:
    st.markdown("How to use:")
    st.markdown("1. Upload Source Data Excel and PDF files")
    st.markdown("2. Set Paper ID and detection parameters")
    st.markdown("3. Click Start screening")
    st.markdown("4. View results and download reports")
with y:
    st.markdown("Privacy and disclaimer:")
    st.markdown("- " + DISCLAIMER_CN)
    st.markdown("- Files are stored in temporary local directories only")
    st.markdown("- Do not upload unpublished, confidential, or personally identifiable data to public deployments")
    st.markdown("- Report output cannot serve as final evidence of research misconduct")
