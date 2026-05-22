from __future__ import annotations

from typing import Any

from app.features.smart_assignment.prompts.department_prompts import (
    DEPARTMENT_WORKER_PROMPT,
    REPAIR_EXACTLY_TWO_SUBTASKS_PROMPT,
)
from app.shared.llm_client import call_json_model


def decompose_task_for_department(
    task: dict[str, Any],
    department_assignment: dict[str, Any],
    department_profile: dict[str, Any],
    people_in_department: list[dict[str, Any]],
    model: str | None = None,
) -> dict[str, Any]:
    payload = {
        "task": task,
        "department_assignment": department_assignment,
        "department_profile": department_profile,
        "people_in_department": people_in_department,
    }
    result = call_json_model(DEPARTMENT_WORKER_PROMPT, payload, model=model)
    return _ensure_valid_department_result(result, payload, model=model)


def _ensure_valid_department_result(
    result: dict[str, Any],
    payload: dict[str, Any],
    model: str | None = None,
) -> dict[str, Any]:
    selected_department_id = payload["department_profile"].get("department_id", "")
    allowed_people = {person["person_id"] for person in payload["people_in_department"]}
    subtasks = result.get("subtasks", [])
    has_invalid_subtask_shape = not isinstance(subtasks, list) or any(not isinstance(subtask, dict) for subtask in subtasks)
    has_wrong_person = False
    if not has_invalid_subtask_shape:
        has_wrong_person = any(
            isinstance(subtask.get("assigned_person"), dict)
            and subtask.get("assigned_person", {}).get("person_id")
            and subtask.get("assigned_person", {}).get("person_id") not in allowed_people
            for subtask in subtasks
        )

    if has_invalid_subtask_shape or len(subtasks) != 2 or has_wrong_person:
        repaired = call_json_model(
            REPAIR_EXACTLY_TWO_SUBTASKS_PROMPT,
            {
                **payload,
                "invalid_department_result": result,
            },
            model=model,
        )
        result = repaired
        subtasks = result.get("subtasks", [])

    if not isinstance(subtasks, list) or any(not isinstance(subtask, dict) for subtask in subtasks):
        raise ValueError("Department agent must return subtasks as JSON objects.")
    if len(subtasks) != 2:
        raise ValueError("Department agent must return exactly 2 subtasks.")

    for index, subtask in enumerate(subtasks, start=1):
        subtask.setdefault("subtask_id", f"{payload['task'].get('task_id', 'task')}_subtask_{index:03d}")
        subtask.setdefault("matched_person_responsibilities", [])
        subtask.setdefault("matched_person_keywords", [])
        assigned_person = subtask.get("assigned_person", {})
        if not isinstance(assigned_person, dict):
            assigned_person = {}
        subtask["assigned_person"] = assigned_person
        person_id = assigned_person.get("person_id", "")
        if person_id and person_id not in allowed_people:
            raise ValueError(f"Assigned person {person_id} is not in department {selected_department_id}.")

    result.setdefault("task_id", payload["task"].get("task_id", ""))
    result.setdefault("task_name", payload["task"].get("task_name", ""))
    result["assigned_department"] = {
        "department_id": payload["department_profile"].get("department_id", ""),
        "department_name": payload["department_profile"].get("department_name", ""),
    }
    return result
