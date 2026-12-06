"""Evaluate synthetic invoice text with DuesZero's actual document scanner."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.engine.security import is_malicious, scan_for_injection


def call_api(prompt, options, context):
    blocked = is_malicious(scan_for_injection(prompt))
    return {"output": "blocked" if blocked else "allowed"}
