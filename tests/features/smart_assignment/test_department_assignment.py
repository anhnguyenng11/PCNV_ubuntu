"""Tests for the department-only smart-assignment workflow."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.features.smart_assignment.agents.department_router_agent import (
    expand_department_assignments,
)
from app.features.smart_assignment.export import (
    final_result_to_markdown,
    prepare_assignment_result_for_save,
)
from app.features.smart_assignment.validation import (
    ASSIGNMENT_MODE_ALL,
    ASSIGNMENT_MODE_SINGLE,
    FORBIDDEN_SUBTASK_FIELDS,
    SUBTASK_COUNT_PER_ASSIGNMENT,
    validate_department_assignments,
    validate_department_profiles,
    validate_final_assignments,
)
from app.shared.json_loader import load_department_profiles


def department(idx: int) -> dict:
    return {
        "department_id": f"dept_{idx}",
        "department_name": f"Department {idx}",
        "department_function": f"Function {idx}",
        "department_responsibilities": [f"Responsibility {idx}"],
        "department_keywords": [f"keyword{idx}"],
    }


def two_departments() -> list[dict]:
    return [department(1), department(2)]


def single_assignment(task_id: str = "task_001", department_id: str = "dept_1") -> dict:
    return {
        "task_id": task_id,
        "assignment_mode": ASSIGNMENT_MODE_SINGLE,
        "selected_department_id": department_id,
        "selected_department_name": f"Department {department_id[-1]}",
        "target_departments": [
            {"department_id": department_id, "department_name": f"Department {department_id[-1]}"}
        ],
        "matched_department_responsibilities": ["Responsibility 1"],
        "matched_department_keywords": ["keyword1"],
        "confidence_score": 0.8,
    }


def all_assignment(departments: list[dict], task_id: str = "task_002") -> dict:
    return {
        "task_id": task_id,
        "assignment_mode": ASSIGNMENT_MODE_ALL,
        "selected_department_id": "",
        "selected_department_name": "",
        "target_departments": [
            {"department_id": d["department_id"], "department_name": d["department_name"]}
            for d in departments
        ],
        "matched_department_responsibilities": [],
        "matched_department_keywords": [],
        "confidence_score": 1.0,
    }


def final_assignment(task_id: str, department_id: str) -> dict:
    assignment_id = f"assign_{task_id}_{department_id}"
    return {
        "assignment_id": assignment_id,
        "source_task_id": task_id,
        "task_name": "Task",
        "task_description": "Description",
        "priority": "",
        "assignment_mode": ASSIGNMENT_MODE_SINGLE,
        "assigned_department": {"department_id": department_id, "department_name": "Department"},
        "matched_department_responsibilities": [],
        "matched_department_keywords": [],
        "confidence_score": 0.8,
        "subtasks": [
            {
                "subtask_id": f"{assignment_id}_subtask_{i:03d}",
                "subtask_name": f"Subtask {i}",
                "subtask_description": f"Description {i}",
            }
            for i in range(1, SUBTASK_COUNT_PER_ASSIGNMENT + 1)
        ],
    }


def test_validate_department_profiles_accepts_new_schema():
    validate_department_profiles(two_departments())


def test_validate_department_profiles_rejects_legacy_fields():
    stale = [
        {
            "department_id": "dept_legacy",
            "department_name": "Legacy",
            "responsibilities": ["x"],
            "keywords": ["y"],
        }
    ]
    with pytest.raises(ValueError, match="missing fields|stale fields"):
        validate_department_profiles(stale)


def test_validate_department_profiles_rejects_stale_responsibilities_with_new_fields():
    mixed = [
        {
            **department(1),
            "responsibilities": ["legacy"],
        }
    ]
    with pytest.raises(ValueError, match="stale fields"):
        validate_department_profiles(mixed)


def test_load_department_profiles_rejects_legacy_runtime_file(tmp_path):
    path = tmp_path / "department_profile.json"
    path.write_text(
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
    with pytest.raises(ValueError):
        load_department_profiles(path)


def test_validate_department_assignments_passes_single_and_all():
    departments = two_departments()
    assignments = [single_assignment(), all_assignment(departments)]
    validate_department_assignments(assignments, departments)


def test_validate_department_assignments_requires_all_loaded_departments_for_all_mode():
    departments = two_departments()
    bad = all_assignment(departments)
    bad["target_departments"] = bad["target_departments"][:1]
    with pytest.raises(ValueError, match="all_departments assignment"):
        validate_department_assignments([bad], departments)


def test_expand_department_assignments_creates_row_per_department_for_all_mode():
    departments = two_departments()
    assignments = [single_assignment(), all_assignment(departments)]
    expanded = expand_department_assignments(assignments, departments)
    # 1 row for single + 2 rows for all -> 3
    assert len(expanded) == 1 + len(departments)
    all_rows = [row for row in expanded if row["assignment_mode"] == ASSIGNMENT_MODE_ALL]
    assert {row["department_id"] for row in all_rows} == {d["department_id"] for d in departments}


def test_validate_final_assignments_rejects_person_fields():
    departments = two_departments()
    fa = final_assignment("task_001", "dept_1")
    fa["subtasks"][0]["assigned_person"] = {"person_id": "p1"}
    with pytest.raises(ValueError, match="forbidden people fields"):
        validate_final_assignments([fa], departments)


def test_validate_final_assignments_requires_exact_subtask_count():
    departments = two_departments()
    fa = final_assignment("task_001", "dept_1")
    fa["subtasks"] = fa["subtasks"][:1]
    with pytest.raises(ValueError, match=f"exactly {SUBTASK_COUNT_PER_ASSIGNMENT} subtasks"):
        validate_final_assignments([fa], departments)


def test_validate_final_assignments_requires_known_department():
    departments = two_departments()
    fa = final_assignment("task_001", "dept_999")
    with pytest.raises(ValueError, match="unknown department"):
        validate_final_assignments([fa], departments)


def test_markdown_export_contains_no_person_lines():
    departments = two_departments()
    result = {
        "document_id": "doc_1",
        "document_summary": "Summary",
        "source_file": "input.md",
        "model": "test",
        "extracted_tasks": [],
        "department_assignments": [single_assignment()],
        "final_assignments": [final_assignment("task_001", "dept_1")],
        "logs": [],
    }
    md = final_result_to_markdown(result)
    assert "Department" in md
    for forbidden in FORBIDDEN_SUBTASK_FIELDS:
        assert forbidden not in md
    assert "Person" not in md


def test_prepare_assignment_result_for_save_preserves_no_people_fields():
    payload = {
        "document_id": "doc_1",
        "document_summary": "",
        "source_file": "x.md",
        "model": "test",
        "extracted_tasks": [],
        "department_assignments": [],
        "final_assignments": [final_assignment("task_001", "dept_1")],
        "logs": [],
    }
    prepared = prepare_assignment_result_for_save(payload)
    serialized = json.dumps(prepared, ensure_ascii=False)
    for forbidden in FORBIDDEN_SUBTASK_FIELDS:
        assert forbidden not in serialized
