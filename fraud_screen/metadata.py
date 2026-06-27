"""Dynamic paper metadata generation."""
from __future__ import annotations
from datetime import date
from pathlib import Path

def build_paper_metadata(
    paper_id: str,
    uploaded_files: list | None = None,
    detected_title: str | None = None,
) -> dict:
    """Generate dynamic paper metadata for reports. Always returns complete fields."""
    uf = []
    for f in (uploaded_files or []):
        try: uf.append(str(Path(str(f)).name))
        except: uf.append(str(f))

    if detected_title and detected_title.strip():
        display_title = detected_title.strip()
    elif len(uf) == 1:
        display_title = uf[0]
    elif len(uf) > 1:
        display_title = f"{uf[0]} etc. {len(uf)} files"
    else:
        display_title = paper_id or "untitled_paper"

    return {
        "paper_id": paper_id,
        "display_title": display_title,
        "detected_title": detected_title or "",
        "uploaded_file_names": uf,
        "report_generated_date": date.today().strftime("%Y-%m-%d"),
        "report_title": "fraud_screen Numerical Anomaly Screening Report",
    }
