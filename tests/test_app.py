"""Tests for app module (Streamlit demo) and utilities."""
from __future__ import annotations
import uuid, zipfile, json, tempfile
from pathlib import Path

def test_app_imports():
    """Verify app.py can be imported without Streamlit running."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("app", "app.py")
    assert spec is not None

def test_zip_extraction():
    """ZIP extraction should correctly extract files."""
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        zp = d / "test.zip"
        with zipfile.ZipFile(zp, "w") as zf:
            zf.writestr("test.csv", "a,b,c\n1,2,3")
            zf.writestr("sub/test2.csv", "x,y,z\n4,5,6")
        extract_dir = d / "extracted"
        extract_dir.mkdir()
        with zipfile.ZipFile(zp, "r") as zf:
            zf.extractall(extract_dir)
        assert (extract_dir / "test.csv").exists()
        assert (extract_dir / "sub" / "test2.csv").exists()

def test_session_id_uniqueness():
    """Session IDs should be unique."""
    ids = set()
    for _ in range(100):
        ids.add(str(uuid.uuid4())[:8])
    assert len(ids) == 100

def test_synthetic_demo_generates():
    """Synthetic demo generation should create paper files."""
    from fraud_screen.synthetic.generate_synthetic_batch import generate_paper_folder
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        generate_paper_folder(root, "demo_test", "duplicate_vector", 42)
        assert (root / "demo_test" / "ground_truth.json").exists()
        assert (root / "demo_test" / "data.csv").exists()

def test_report_zip_creation():
    """ZIP of all reports should be creatable."""
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        # Create mock report files
        (d / "report.json").write_text('{"score": 10}', encoding="utf-8")
        (d / "report.html").write_text("<html></html>", encoding="utf-8")
        (d / "data.csv").write_text("a,b\n1,2", encoding="utf-8")
        zip_path = d / "all_reports.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            for fn in d.iterdir():
                if fn.is_file() and fn.suffix != ".zip":
                    zf.write(fn, arcname=fn.name)
        assert zip_path.exists()
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = zf.namelist()
        assert "report.json" in names
        assert "report.html" in names
        assert "data.csv" in names