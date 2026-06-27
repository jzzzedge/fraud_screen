"""Tests for current_run input binding (V1.1.10)."""
from __future__ import annotations
import hashlib
from pathlib import Path

class FakeUpload:
    def __init__(self, name, content=b"test"):
        self.name = name
        self._content = content
    def getvalue(self): return self._content

def test_current_run_excel_upload():
    from fraud_screen.current_run import create_current_run_from_uploads
    uf = [FakeUpload("41586_2023_5771_MOESM7_ESM.xlsx")]
    cr = create_current_run_from_uploads("demo", uf, "user_upload")
    assert cr.display_title == "41586_2023_5771_MOESM7_ESM.xlsx"
    assert cr.run_type == "user_upload"
    assert cr.input_fingerprint
    assert cr.session_id

def test_two_different_uploads_have_different_fingerprints():
    from fraud_screen.current_run import create_current_run_from_uploads
    uf1 = [FakeUpload("a.xlsx", b"content_a")]
    uf2 = [FakeUpload("b.xlsx", b"content_b")]
    cr1 = create_current_run_from_uploads("p1", uf1, "user")
    cr2 = create_current_run_from_uploads("p1", uf2, "user")
    assert cr1.input_fingerprint != cr2.input_fingerprint
    assert cr1.session_id != cr2.session_id
    assert cr1.output_dir != cr2.output_dir

def test_build_display_title():
    from fraud_screen.current_run import build_display_title
    assert build_display_title("p1", ["test.xlsx"]) == "test.xlsx"
    assert build_display_title("p1", ["a.xlsx", "b.xlsx"]) == "a.xlsx etc. 2 files"
    assert build_display_title("p1", [], "Real Title") == "Real Title"
    assert build_display_title("p1", []) == "p1"

def test_build_input_fingerprint():
    from fraud_screen.current_run import build_input_fingerprint, sha256_bytes
    h1 = sha256_bytes(b"hello")
    h2 = sha256_bytes(b"world")
    fp1 = build_input_fingerprint([h1, h2])
    fp2 = build_input_fingerprint([h2, h1])
    assert fp1 == fp2  # order-independent
    assert len(fp1) == 64

def test_manifest_created():
    from fraud_screen.current_run import create_current_run_from_uploads
    import tempfile, json
    with tempfile.TemporaryDirectory() as td:
        uf = [FakeUpload("test.xlsx", b"data")]
        cr = create_current_run_from_uploads("p1", uf, "test", base_output_dir=td)
        m_path = Path(cr.output_dir) / "current_run_manifest.json"
        assert m_path.exists()
        m = json.loads(m_path.read_text("utf-8"))
        assert m["session_id"] == cr.session_id
        assert m["input_fingerprint"] == cr.input_fingerprint
        assert m["display_title"] == "test.xlsx"

def test_demo_and_upload_isolated():
    from fraud_screen.current_run import create_current_run_from_uploads
    demo = create_current_run_from_uploads("p1", [FakeUpload("synth.csv")], "built_in_demo")
    upload = create_current_run_from_uploads("p1", [FakeUpload("real.xlsx")], "user_upload")
    assert demo.run_type == "built_in_demo"
    assert upload.run_type == "user_upload"
    assert demo.output_dir != upload.output_dir

def test_no_glob_latest_warning():
    app = Path("app.py").read_text("utf-8")
    assert "latest_report" not in app
    assert 'glob("' not in app or 'glob("*.html")' not in app