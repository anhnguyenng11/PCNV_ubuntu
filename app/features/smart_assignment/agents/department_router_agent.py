"""
Department router agent.

Routes one extracted main task to either:
- exactly one department (assignment_mode = "single_department"), or
- every department loaded from `department_profile.json`
  (assignment_mode = "all_departments").

This agent never assigns people. Subtasks and person assignment do not exist
here.
"""

from __future__ import annotations

from typing import Any

from app.features.smart_assignment.prompts.router_prompts import DEPARTMENT_ROUTER_PROMPT
from app.features.smart_assignment.validation import (
    ASSIGNMENT_MODE_ALL,
    ASSIGNMENT_MODE_SINGLE,
    VALID_ASSIGNMENT_MODES,
)
from app.shared.llm_client import call_json_model


def _target_from_department(department: dict[str, Any]) -> dict[str, str]:
    return {
        "department_id": department.get("department_id", ""),
        "department_name": department.get("department_name", ""),
    }


def _coerce_all_department_assignment(
    task: dict[str, Any],
    departments: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "task_id": task.get("task_id", ""),
        "assignment_mode": ASSIGNMENT_MODE_ALL,
        "selected_department_id": "",
        "selected_department_name": "",
        "target_departments": [_target_from_department(department) for department in departments],
        "matched_department_responsibilities": [],
        "matched_department_keywords": [],
        "confidence_score": 1.0,
    }


def _coerce_single_department_assignment(
    task: dict[str, Any],
    department: dict[str, Any],
    matched_responsibilities: list[str],
    matched_keywords: list[str],
    confidence_score: float,
) -> dict[str, Any]:
    return {
        "task_id": task.get("task_id", ""),
        "assignment_mode": ASSIGNMENT_MODE_SINGLE,
        "selected_department_id": department.get("department_id", ""),
        "selected_department_name": department.get("department_name", ""),
        "target_departments": [_target_from_department(department)],
        "matched_department_responsibilities": list(matched_responsibilities or []),
        "matched_department_keywords": list(matched_keywords or []),
        "confidence_score": float(confidence_score or 0.0),
    }


def route_task_to_department(
    task: dict[str, Any],
    department_profiles: list[dict[str, Any]],
    model: str | None = None,
) -> dict[str, Any]:
    if not department_profiles:
        raise ValueError("Cannot route a task: department_profiles is empty.")

    result = call_json_model(
        DEPARTMENT_ROUTER_PROMPT,
        {"task": task, "department_profiles": department_profiles},
        model=model,
    )

    mode = result.get("assignment_mode")
    if mode not in VALID_ASSIGNMENT_MODES:
        mode = ASSIGNMENT_MODE_SINGLE

    departments_by_id = {department["department_id"]: department for department in department_profiles}

    if mode == ASSIGNMENT_MODE_ALL:
        return _coerce_all_department_assignment(task, department_profiles)

    selected_id = result.get("selected_department_id") or ""
    department = departments_by_id.get(selected_id)
    if department is None:
        target_departments = result.get("target_departments") or []
        if target_departments and isinstance(target_departments[0], dict):
            candidate_id = target_departments[0].get("department_id", "")
            department = departments_by_id.get(candidate_id)
    if department is None:
        department = department_profiles[0]

    return _coerce_single_department_assignment(
        task,
        department,
        matched_responsibilities=result.get("matched_department_responsibilities", []),
        matched_keywords=result.get("matched_department_keywords", []),
        confidence_score=result.get("confidence_score", 0.0),
    )


def expand_department_assignments(
    department_assignments: list[dict[str, Any]],
    department_profiles: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Flatten department assignments into one row per (task, department).

    Each row is the input passed to the department worker agent. all_departments
    rows are duplicated once per loaded department; single_department rows pass
    through unchanged.
    """

    departments_by_id = {department["department_id"]: department for department in department_profiles}
    expanded: list[dict[str, Any]] = []

    for assignment in department_assignments:
        mode = assignment.get("assignment_mode")
        if mode == ASSIGNMENT_MODE_ALL:
            for department in department_profiles:
                expanded.append(
                    {
                        "task_id": assignment.get("task_id", ""),
                        "assignment_mode": ASSIGNMENT_MODE_ALL,
                        "department_id": department["department_id"],
                        "department_name": department["department_name"],
                        "matched_department_responsibilities": [],
                        "matched_department_keywords": [],
                        "confidence_score": assignment.get("confidence_score", 1.0),
                    }
                )
        else:
            department_id = assignment.get("selected_department_id", "")
            department = departments_by_id.get(department_id)
            if department is None:
                raise ValueError(
                    f"Department {department_id!r} for task {assignment.get('task_id')!r} not in profiles."
                )
            expanded.append(
                {
                    "task_id": assignment.get("task_id", ""),
                    "assignment_mode": ASSIGNMENT_MODE_SINGLE,
                    "department_id": department["department_id"],
                    "department_name": department["department_name"],
                    "matched_department_responsibilities": list(
                        assignment.get("matched_department_responsibilities", [])
                    ),
                    "matched_department_keywords": list(assignment.get("matched_department_keywords", [])),
                    "confidence_score": assignment.get("confidence_score", 0.0),
                }
            )

    return expanded
