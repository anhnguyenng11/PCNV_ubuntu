"""
Legacy validation rules for the people-assignment workflow.

These functions validate the OLD department schema (with `responsibilities` /
`keywords`) and the OLD people profile schema. They are NOT used by the active
department-only workflow.
"""

from __future__ import annotations

from typing import Any


LEGACY_DEPARTMENT_REQUIRED_FIELDS = {"department_id", "department_name", "responsibilities", "keywords"}
LEGACY_PERSON_REQUIRED_FIELDS = {
    "person_id",
    "department_id",
    "department_name",
    "person_name",
    "role",
    "responsibilities",
    "keywords",
    "workload",
}


def validate_legacy_profiles(departments: list[dict[str, Any]], people: list[dict[str, Any]]) -> None:
    department_ids = set()
    for index, department in enumerate(departments, start=1):
        missing = LEGACY_DEPARTMENT_REQUIRED_FIELDS - department.keys()
        if missing:
            raise ValueError(f"Department #{index} missing fields: {sorted(missing)}")
        if not department["department_id"] or not department["department_name"]:
            raise ValueError(f"Department #{index} has empty id or name.")
        if not isinstance(department["responsibilities"], list):
            raise ValueError(f"Department #{index} responsibilities must be a list.")
        if not isinstance(department["keywords"], list):
            raise ValueError(f"Department #{index} keywords must be a list.")
        department_ids.add(department["department_id"])

    for index, person in enumerate(people, start=1):
        missing = LEGACY_PERSON_REQUIRED_FIELDS - person.keys()
        if missing:
            raise ValueError(f"Person #{index} missing fields: {sorted(missing)}")
        if not person["person_id"] or not person["person_name"]:
            raise ValueError(f"Person #{index} has empty id or name.")
        if person["department_id"] not in department_ids:
            raise ValueError(f"Person #{index} has unknown department_id: {person['department_id']}")
        if not isinstance(person["responsibilities"], list):
            raise ValueError(f"Person #{index} responsibilities must be a list.")
        if not isinstance(person["keywords"], list):
            raise ValueError(f"Person #{index} keywords must be a list.")


def validate_legacy_final_assignments(
    final_assignments: list[dict[str, Any]],
    people: list[dict[str, Any]],
) -> None:
    people_by_id = {person["person_id"]: person for person in people}

    for assignment in final_assignments:
        if not isinstance(assignment, dict):
            raise ValueError("Final assignment must be a JSON object.")
        selected_department_id = assignment["assigned_department"]["department_id"]
        subtasks = assignment.get("subtasks", [])
        if not isinstance(subtasks, list):
            raise ValueError(f"Task {assignment.get('task_id')} subtasks must be a list.")
        if len(subtasks) != 2:
            raise ValueError(f"Task {assignment.get('task_id')} must have exactly 2 subtasks.")

        for subtask in subtasks:
            if not isinstance(subtask, dict):
                raise ValueError(f"Task {assignment.get('task_id')} has a subtask that is not a JSON object.")
            assigned_person = subtask.get("assigned_person", {})
            if not isinstance(assigned_person, dict):
                raise ValueError(f"Task {assignment.get('task_id')} has invalid assigned_person format.")
            person_id = assigned_person.get("person_id", "")
            if not person_id:
                continue
            person = people_by_id.get(person_id)
            if not person:
                raise ValueError(f"Unknown assigned person_id: {person_id}")
            if person["department_id"] != selected_department_id:
                raise ValueError(
                    f"Person {person_id} belongs to {person['department_id']} but task is assigned to {selected_department_id}."
                )
