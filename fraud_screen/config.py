"""Config loader for fraud_screen detectors."""
from __future__ import annotations
import json
from pathlib import Path
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "default_thresholds.json"
def load_config(path=None):
    p = Path(path) if path else DEFAULT_CONFIG_PATH
    if not p.exists(): return {}
    with open(p, "r", encoding="utf-8") as f:
        c = f.read()
        if p.suffix.lower() in (".yaml", ".yml"):
            try:
                import yaml
                return yaml.safe_load(c)
            except ImportError: pass
        return json.loads(c)
def get_threshold(config, detector, key, default):
    return config.get(detector, {}).get(key, default)