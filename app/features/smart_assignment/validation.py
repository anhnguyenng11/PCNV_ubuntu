"""
Validation rules for the active department-only smart-assignment workflow.

The active runtime uses the new department profile schema:
    department_id, department_name, department_function,
    department_responsibilities, department_keywords

Old fields (`responsibilities`, `keywords`) and any people-profile fields are
rejected. People-related fields inside final assignments and subtasks are also
rejected so a stale workflow can never leak into the active output.
"""

from __future__ import annotations

from typing import Any


DEPARTMENT_REQUIRED_FIELDS = {
    "department_id",
    "department_name",
    "department_function",
    "department_responsibilities",
    "department_keywords",
}

STALE_DEPARTMENT_FIELDS = {
    "responsibilities",
    "keywords",
    "people",
    "person_id",
    "person_name",
    "assigned_person",
}

TASK_REQUIRED_FIELDS = {"task_id", "task_name", "task_description", "keywords", "evidence_from_document"}

ASSIGNMENT_MODE_SINGLE = "single_department"
ASSIGNMENT_MODE_ALL = "all_departments"
VALID_ASSIGNMENT_MODES = {ASSIGNMENT_MODE_SINGLE, ASSIGNMENT_MODE_ALL}

SUBTASK_COUNT_PER_ASSIGNMENT = 2

FORBIDDEN_SUBTASK_FIELDS = {
    "assigned_person",
    "matched_person_responsibilities",
    "matched_person_keywords",
    "person_id",
    "person_name",
    "role",
}


def validate_department_profiles(departments: list[dict[str, Any]]) -> None:
    if not isinstance(departments, list):
        raise ValueError("department_profile.json must contain a JSON array.")
    if not departments:
        raise ValueError("department_profile.json is empty. Run profile ingest first.")

    seen_ids: set[str] = set()
    for index, department in enumerate(departments, start=1):
        if not isinstance(department, dict):
            raise ValueError(f"Department #{index} must be a JSON object.")
        missing = DEPARTMENT_REQUIRED_FIELDS - department.keys()
        if missing:
            raise ValueError(
                f"Department #{index} is missing fields: {sorted(missing)}. "
                "The active schema requires department_function, department_responsibilities, "
                "and department_keywords. Re-run profile ingest if profiles are stale."
            )
        stale = STALE_DEPARTMENT_FIELDS & department.keys()
        if stale:
            raise ValueError(
                f"Department #{index} contains stale fields: {sorted(stale)}. "
                "Re-run profile ingest to regenerate the new department schema."
            )
        if not department["department_id"] or not department["department_name"]:
            raise ValueError(f"Department #{index} has empty id or name.")
        if not isinstance(department["department_function"], str):
            raise ValueError(f"Department #{index} department_function must be a string.")
        if not isinstance(department["department_responsibilities"], list):
            raise ValueError(f"Department #{index} department_responsibilities must be a list.")
        if not isinstance(department["department_keywords"], list):
            raise ValueError(f"Department #{index} department_keywords must be a list.")
        if department["department_id"] in seen_ids:
            raise ValueError(f"Duplicate department_id: {department['department_id']}.")
        seen_ids.add(department["department_id"])


def validate_extracted_tasks(tasks: list[dict[str, Any]]) -> None:
    for index, task in enumerate(tasks, start=1):
        missing = TASK_REQUIRED_FIELDS - task.keys()
        if missing:
            raise ValueError(f"Task #{index} missing fields: {sorted(missing)}")
        if not task["task_id"] or not task["task_name"]:
            raise ValueError(f"Task #{index} has empty id or name.")
        if not isinstance(task["keywords"], list):
            raise ValueError(f"Task #{index} keywords must be a list.")


def validate_department_assignments(
    assignments: list[dict[str, Any]],
    departments: list[dict[str, Any]],
) -> None:
    department_ids = {department["department_id"] for department in departments}
    total_departments = len(departments)
    for assignment in assignments:
        mode = assignment.get("assignment_mode")
        if mode not in VALID_ASSIGNMENT_MODES:
            raise ValueError(
                f"Assignment for task {assignment.get('task_id')} has invalid assignment_mode: {mode!r}."
            )
        target_departments = assignment.get("target_departments", [])
        if not isinstance(target_departments, list) or not target_departments:
            raise ValueError(
                f"Assignment for task {assignment.get('task_id')} must include a non-empty target_departments list."
            )

        for target in target_departments:
            if not isinstance(target, dict):
                raise ValueError(
                    f"target_departments for task {assignment.get('task_id')} must contain JSON objects."
                )
            if target.get("department_id") not in department_ids:
                raise ValueError(
                    f"Unknown department_id in target_departments: {target.get('department_id')!r}."
                )

        if mode == ASSIGNMENT_MODE_SINGLE:
            if len(target_departments) != 1:
                raise ValueError(
                    f"single_department assignment for task {assignment.get('task_id')} must list exactly 1 department."
                )
            selected = assignment.get("selected_department_id")
            if selected != target_departments[0].get("department_id"):
                raise ValueError(
                    f"selected_department_id mismatch for task {assignment.get('task_id')}."
                )
        else:
            if len(target_departments) != total_departments:
                raise ValueError(
                    f"all_departments assignment for task {assignment.get('task_id')} must include "
                    f"all {total_departments} loaded departments, got {len(target_departments)}."
                )


def validate_final_assignments(
    final_assignments: list[dict[str, Any]],
    departments: list[dict[str, Any]],
) -> None:
    department_ids = {department["department_id"] for department in departments}

    for assignment in final_assignments:
        if not isinstance(assignment, dict):
            raise ValueError("Final assignment must be a JSON object.")

        assigned_department = assignment.get("assigned_department", {})
        if not isinstance(assigned_department, dict):
            raise ValueError(
                f"Assignment {assignment.get('assignment_id')} assigned_department must be an object."
            )
        department_id = assigned_department.get("department_id", "")
        if department_id not in department_ids:
            raise ValueError(
                f"Assignment {assignment.get('assignment_id')} targets unknown department: {department_id!r}."
            )

        for forbidden in FORBIDDEN_SUBTASK_FIELDS:
            if forbidden in assignment:
                raise ValueError(
                    f"Assignment {assignment.get('assignment_id')} contains forbidden people field: {forbidden!r}."
                )

        subtasks = assignment.get("subtasks", [])
        if not isinstance(subtasks, list):
            raise ValueError(f"Assignment {assignment.get('assignment_id')} subtasks must be a list.")
        if len(subtasks) != SUBTASK_COUNT_PER_ASSIGNMENT:
            raise ValueError(
                f"Assignment {assignment.get('assignment_id')} must have exactly "
                f"{SUBTASK_COUNT_PER_ASSIGNMENT} subtasks."
            )

        for subtask in subtasks:
            if not isinstance(subtask, dict):
                raise ValueError(
                    f"Assignment {assignment.get('assignment_id')} has a subtask that is not a JSON object."
                )
            leaked = FORBIDDEN_SUBTASK_FIELDS & subtask.keys()
            if leaked:
                raise ValueError(
                    f"Subtask {subtask.get('subtask_id')} contains forbidden people fields: {sorted(leaked)}."
                )
