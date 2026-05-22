"""
Active-runtime JSON loader for the department-only smart-assignment workflow.

Only the new department profile schema is loaded here. People profiles are NOT
read by the active workflow; they only exist behind the legacy ingest flag.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.features.smart_assignment.validation import validate_department_profiles


def load_json(path: str | Path) -> Any:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"JSON file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_department_profiles(path: str | Path) -> list[dict[str, Any]]:
    path = Path(path)
    data = load_json(path)
    if not isinstance(data, list):
        raise ValueError(f"{path} must contain a JSON array.")
    validate_department_profiles(data)
    return data
