from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.features.smart_assignment.validation import DEPARTMENT_REQUIRED_FIELDS, PERSON_REQUIRED_FIELDS


def load_json(path: str | Path) -> Any:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"JSON file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _require_list(value: Any, path: Path) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ValueError(f"{path} must contain a JSON array.")
    if not all(isinstance(item, dict) for item in value):
        raise ValueError(f"{path} must contain an array of JSON objects.")
    return value


def load_department_profiles(path: str | Path) -> list[dict[str, Any]]:
    path = Path(path)
    data = _require_list(load_json(path), path)
    for index, department in enumerate(data):
        missing = DEPARTMENT_REQUIRED_FIELDS - department.keys()
        if missing:
            raise ValueError(f"Department profile #{index + 1} is missing fields: {sorted(missing)}")
        if not isinstance(department["responsibilities"], list):
            raise ValueError(f"Department profile #{index + 1} responsibilities must be a list.")
        if not isinstance(department["keywords"], list):
            raise ValueError(f"Department profile #{index + 1} keywords must be a list.")
    return data


def load_people_profiles(path: str | Path) -> list[dict[str, Any]]:
    path = Path(path)
    data = _require_list(load_json(path), path)
    for index, person in enumerate(data):
        missing = PERSON_REQUIRED_FIELDS - person.keys()
        if missing:
            raise ValueError(f"People profile #{index + 1} is missing fields: {sorted(missing)}")
        if not isinstance(person["responsibilities"], list):
            raise ValueError(f"People profile #{index + 1} responsibilities must be a list.")
        if not isinstance(person["keywords"], list):
            raise ValueError(f"People profile #{index + 1} keywords must be a list.")
    return data


def get_people_for_department(people: list[dict[str, Any]], department_id: str) -> list[dict[str, Any]]:
    return [person for person in people if person.get("department_id") == department_id]
