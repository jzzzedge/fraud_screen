"""Tests for safe demo mode and performance log (V1.1.2 hotfix)."""
from __future__ import annotations
import tempfile, csv
from pathlib import Path

def test_safe_mode_limits_exist():
    from fraud_screen.safe_mode import SAFE_MODE_LIMITS, LIGHT_DETECTORS, DISABLED_IN_SAFE_MODE
    assert SAFE_MODE_LIMITS["max_runtime_seconds"] == 120
    assert "detect_exact_duplicate_vectors" in LIGHT_DETECTORS
    assert "cross_file_similarity" in DISABLED_IN_SAFE_MODE

def test_check_limits_no_warnings():
    from fraud_screen.safe_mode import check_limits
    w = check_limits(file_count=5, numeric_cells=100)
    assert len(w) == 0

def test_check_limits_file_count():
    from fraud_screen.safe_mode import check_limits
    w = check_limits(file_count=50)
    assert len(w) >= 1
    assert "file_count" in w[0]

def test_check_limits_numeric_cells():
    from fraud_screen.safe_mode import check_limits
    w = check_limits(numeric_cells=100000, total_numeric_cells=100000)
    assert any("100000" in x for x in w)

def test_performance_log_entries():
    from fraud_screen.performance_log import PerformanceLog
    pl = PerformanceLog()
    pl.log(stage="init", records=0, status="ok")
    pl.log(stage="detect", detector="dup", records=100, status="ok")
    assert len(pl.entries) == 2

def test_performance_log_write():
    from fraud_screen.performance_log import PerformanceLog
    pl = PerformanceLog()
    pl.log(stage="test", records=5, status="ok")
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "perf.csv"
        pl.write(p)
        assert p.exists()
        with open(p, "r") as f:
            r = list(csv.DictReader(f))
        assert len(r) == 1
        assert r[0]["records_processed"] == "5"

def test_light_detectors_listed():
    from fraud_screen.safe_mode import LIGHT_DETECTORS
    assert len(LIGHT_DETECTORS) >= 6

def test_disabled_in_safe_mode():
    from fraud_screen.safe_mode import DISABLED_IN_SAFE_MODE
    assert "cross_file_similarity" in DISABLED_IN_SAFE_MODE
    assert "targeted_audit" in DISABLED_IN_SAFE_MODE