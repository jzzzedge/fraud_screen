"""Performance log for tracking screening execution."""

from __future__ import annotations

import csv
import time
from pathlib import Path


class PerformanceLog:
    def __init__(self):
        self.entries = []

    def log(self, stage="", file_name="", sheet_name="", detector="",
            records=0, comparisons=0, status="", warning="", start_time=None):
        now = time.time()
        elapsed = round(now - (start_time or now), 3)
        self.entries.append({
            "stage": stage,
            "file_name": file_name,
            "sheet_name": sheet_name,
            "detector": detector,
            "start_time": time.strftime("%H:%M:%S", time.localtime(start_time or now)),
            "end_time": time.strftime("%H:%M:%S", time.localtime(now)),
            "elapsed_seconds": elapsed,
            "records_processed": records,
            "comparisons_run": comparisons,
            "status": status,
            "warning": warning,
        })

    def write(self, path: Path):
        fn = ["stage","file_name","sheet_name","detector","start_time","end_time",
              "elapsed_seconds","records_processed","comparisons_run","status","warning"]
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=fn, extrasaction="ignore")
            w.writeheader()
            w.writerows(self.entries)