"""CurrentRun: binds each screening run to its exact uploaded files."""
from __future__ import annotations
import hashlib, uuid
from dataclasses import dataclass, field, asdict
from datetime import date
from pathlib import Path

@dataclass
class CurrentRun:
    session_id: str
    paper_id: str
    run_type: str
    uploaded_file_names: list[str] = field(default_factory=list)
    uploaded_file_sizes: list[int] = field(default_factory=list)
    uploaded_file_sha256: list[str] = field(default_factory=list)
    input_fingerprint: str = ""
    display_title: str = ""
    report_generated_date: str = ""
    output_dir: str = ""
    html_report_path: str = ""
    json_report_path: str = ""
    csv_report_path: str = ""
    anomaly_csv_path: str = ""
    manual_review_csv_path: str = ""
    data_quality_csv_path: str = ""
    metadata_csv_path: str = ""
    zip_report_path: str = ""
    source_data_inventory_path: str = ""
    manifest_path: str = ""
    target_figure_review_path: str = ""
    # V1.1.21: Case review paths
    case_review_summary_path: str = ""
    case_review_report_md_path: str = ""

    # V1.1.20: Reproducibility and run parameter lock
    fraud_screen_version: str = ""
    python_version: str = ""
    platform: str = ""
    config_path: str = ""
    config_hash: str = ""
    aggressive_mode: bool = False
    generate_reviewer_report: bool = True
    target_figures_text: str = ""
    target_figures_normalized: list[str] = field(default_factory=list)
    case_note: str = ""
    detector_config_hash: str = ""
    deterministic_run: bool = True
    random_seed: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    def save_manifest(self, path: Path = None):
        p = Path(path) if path is not None else Path(self.output_dir)
        p = p / "current_run_manifest.json" if p.suffix.lower() != ".json" else p
        p.parent.mkdir(parents=True, exist_ok=True)
        self.manifest_path = str(p)
        import json
        with open(p, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2, ensure_ascii=False)
        return p

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def build_input_fingerprint(file_hashes: list[str]) -> str:
    joined = "|".join(sorted(file_hashes))
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()

def build_display_title(paper_id: str, uploaded_file_names: list[str], detected_title: str | None = None) -> str:
    if detected_title and detected_title.strip():
        return detected_title.strip()
    if len(uploaded_file_names) == 1:
        return uploaded_file_names[0]
    if len(uploaded_file_names) > 1:
        return f"{uploaded_file_names[0]} etc. {len(uploaded_file_names)} files"
    return paper_id or "untitled_paper"

def create_current_run_from_uploads(paper_id: str, uploaded_files: list, run_type: str, base_output_dir: str = "demo_reports") -> CurrentRun:
    session_id = uuid.uuid4().hex
    output_dir = Path(base_output_dir) / session_id
    output_dir.mkdir(parents=True, exist_ok=True)
    names, sizes, hashes = [], [], []
    for f in uploaded_files or []:
        names.append(f.name)
        data = f.getvalue()
        sizes.append(len(data))
        hashes.append(sha256_bytes(data))
    fingerprint = build_input_fingerprint(hashes)
    display_title = build_display_title(paper_id, names)
    today_str = date.today().strftime("%Y-%m-%d")
    cr = CurrentRun(
        session_id=session_id, paper_id=paper_id, run_type=run_type,
        uploaded_file_names=names, uploaded_file_sizes=sizes,
        uploaded_file_sha256=hashes, input_fingerprint=fingerprint,
        display_title=display_title, report_generated_date=today_str,
        output_dir=str(output_dir),
    )
    cr.save_manifest()
    return cr
