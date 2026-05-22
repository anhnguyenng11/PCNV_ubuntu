"""
Department worker agent for the active department-only workflow.

Given one main task and one department, produce a final assignment object with
exactly two department-level subtasks. No people are assigned anywhere.
"""

from __future__ import annotations

from typing import Any

from app.features.smart_assignment.prompts.department_prompts import (
    DEPARTMENT_SUBTASK_COUNT,
    DEPARTMENT_WORKER_PROMPT,
    REPAIR_DEPARTMENT_SUBTASKS_PROMPT,
)
from app.features.smart_assignment.validation import FORBIDDEN_SUBTASK_FIELDS
from app.shared.llm_client import call_json_model


def _assignment_id(task_id: str, department_id: str) -> str:
    return f"assign_{task_id}_{department_id}"


def _expected_subtask_ids(assignment_id: str) -> list[str]:
    return [f"{assignment_id}_subtask_{i:03d}" for i in range(1, DEPARTMENT_SUBTASK_COUNT + 1)]


def _clean_subtask(subtask: dict[str, Any], subtask_id: str) -> dict[str, Any]:
    cleaned: dict[str, Any] = {
        "subtask_id": subtask_id,
        "subtask_name": str(subtask.get("subtask_name", "")).strip(),
        "subtask_description": str(subtask.get("subtask_description", subtask.get("description", ""))).strip(),
    }
    for forbidden in FORBIDDEN_SUBTASK_FIELDS:
        if forbidden in cleaned:
            cleaned.pop(forbidden, None)
    return cleaned


def _coerce_subtasks(
    result: dict[str, Any],
    expected_subtask_ids: list[str],
) -> list[dict[str, Any]]:
    raw_subtasks = result.get("subtasks", [])
    if not isinstance(raw_subtasks, list):
        return []
    coerced: list[dict[str, Any]] = []
    for subtask, subtask_id in zip(raw_subtasks, expected_subtask_ids):
        if not isinstance(subtask, dict):
            continue
        coerced.append(_clean_subtask(subtask, subtask_id))
    return coerced


def create_subtasks_for_department(
    task: dict[str, Any],
    expanded_department_assignment: dict[str, Any],
    department_profile: dict[str, Any],
    model: str | None = None,
) -> dict[str, Any]:
    task_id = task.get("task_id", "")
    department_id = department_profile.get("department_id", "")
    assignment_id = _assignment_id(task_id, department_id)
    expected_subtask_ids = _expected_subtask_ids(assignment_id)

    payload = {
        "task": task,
        "department_assignment": expanded_department_assignment,
        "department_profile": department_profile,
        "expected_subtask_ids": expected_subtask_ids,
        "required_subtask_count": DEPARTMENT_SUBTASK_COUNT,
    }
    result = call_json_model(DEPARTMENT_WORKER_PROMPT, payload, model=model)
    subtasks = _coerce_subtasks(result, expected_subtask_ids)

    if len(subtasks) != DEPARTMENT_SUBTASK_COUNT:
        repaired = call_json_model(
            REPAIR_DEPARTMENT_SUBTASKS_PROMPT,
            {**payload, "invalid_department_result": result},
            model=model,
        )
        subtasks = _coerce_subtasks(repaired, expected_subtask_ids)

    if len(subtasks) != DEPARTMENT_SUBTASK_COUNT:
        raise ValueError(
            f"Department worker must return exactly {DEPARTMENT_SUBTASK_COUNT} subtasks for "
            f"task {task_id} / department {department_id}."
        )

    return {
        "assignment_id": assignment_id,
        "source_task_id": task_id,
        "task_name": task.get("task_name", ""),
        "task_description": task.get("task_description", ""),
        "priority": task.get("priority", ""),
        "assignment_mode": expanded_department_assignment.get("assignment_mode", ""),
        "assigned_department": {
            "department_id": department_id,
            "department_name": department_profile.get("department_name", ""),
        },
        "matched_department_responsibilities": list(
            expanded_department_assignment.get("matched_department_responsibilities", [])
        ),
        "matched_department_keywords": list(
            expanded_department_assignment.get("matched_department_keywords", [])
        ),
        "confidence_score": expanded_department_assignment.get("confidence_score", 0.0),
        "subtasks": subtasks,
    }
