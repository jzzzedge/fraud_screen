"""Reproducibility utilities for fraud_screen.

Provides SHA-256 hash functions for result traceability.
All hashes are computed deterministically and do not alter detection results.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def file_sha256(path: str | Path) -> str:
    """Compute SHA-256 hash of a file.

    Returns the hex digest string, or "missing" if the file does not exist.
    """
    p = Path(path)
    if not p.is_file():
        return "missing"
    sha = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            sha.update(block)
    return sha.hexdigest()


def text_sha256(text: str) -> str:
    """Compute SHA-256 hash of a string."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def compute_config_hash(config_path: str | Path | None) -> str:
    """Compute SHA-256 hash of a config file.

    Returns the hex digest if the config file exists and is readable.
    Returns an empty string if config_path is None.
    Returns "missing" if the file cannot be read (not found, permission error, etc.).
    """
    if config_path is None:
        return ""
    try:
        return file_sha256(config_path)
    except (OSError, PermissionError):
        return "missing"


def compute_detector_config_hash(config: dict[str, Any] | None = None) -> str:
    """Compute SHA-256 hash of a detector config dict for traceability.

    The hash is computed from the JSON representation with sorted keys for
    deterministic output regardless of dict insertion order.

    Returns the hex digest, or "none" if config is None or empty.
    """
    if not config:
        return "none"
    try:
        raw = json.dumps(config, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()
    except (TypeError, ValueError):
        return "hash_error"
