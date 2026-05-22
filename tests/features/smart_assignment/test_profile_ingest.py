"""Tests for the active profile-ingest pipeline (department schema)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.features.smart_assignment.ingest import (
    build_runtime_department_profile,
    normalize_department_profile,
)


def _department(name: str, function: str = "func", responsibilities=None, keywords=None) -> dict:
    return {
        "department_name": name,
        "department_function": function,
        "department_responsibilities": list(responsibilities or [f"resp-{name}"]),
        "department_keywords": list(keywords or [f"kw-{name}"]),
    }


def test_normalize_department_profile_keeps_new_fields():
    normalized = normalize_department_profile(_department("Bộ phận ATTT"))
    assert set(normalized.keys()) == {
        "department_id",
        "department_name",
        "department_function",
        "department_responsibilities",
        "department_keywords",
    }
    assert normalized["department_name"] == "Bộ phận ATTT"


def test_normalize_department_profile_returns_empty_when_name_missing():
    normalized = normalize_department_profile({"department_function": "x"})
    assert normalized == {}


def test_build_runtime_department_profile_merges_extracted_files(tmp_path):
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text(json.dumps([_department("Dept A")]), encoding="utf-8")
    b.write_text(
        json.dumps([_department("Dept A"), _department("Dept B")]),
        encoding="utf-8",
    )
    output = tmp_path / "department_profile.json"
    build_runtime_department_profile([a, b], output)

    data = json.loads(output.read_text(encoding="utf-8"))
    names = [d["department_name"] for d in data]
    assert names == ["Dept A", "Dept B"]
    for department in data:
        assert "responsibilities" not in department
        assert "keywords" not in department
        assert "people" not in department


def test_build_runtime_department_profile_rejects_legacy_extracted(tmp_path):
    legacy = tmp_path / "legacy.json"
    legacy.write_text(
        json.dumps(
            [
                {
                    "department_id": "dept_legacy",
                    "department_name": "Legacy",
                    "responsibilities": ["x"],
                    "keywords": ["y"],
                }
            ]
        ),
        encoding="utf-8",
    )
    output = tmp_path / "department_profile.json"
    with pytest.raises(ValueError):
        build_runtime_department_profile([legacy], output)
