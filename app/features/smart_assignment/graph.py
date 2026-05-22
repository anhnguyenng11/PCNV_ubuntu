from __future__ import annotations

import os
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.features.smart_assignment.agents.department_router_agent import route_task_to_department
from app.features.smart_assignment.agents.department_worker_agent import decompose_task_for_department
from app.features.smart_assignment.agents.task_extraction_agent import extract_main_tasks
from app.features.smart_assignment.validation import (
    validate_department_assignments,
    validate_extracted_tasks,
    validate_final_assignments,
    validate_profiles,
)
from app.shared.ids import create_document_id
from app.shared.json_loader import get_people_for_department, load_department_profiles, load_people_profiles
from app.shared.logging_utils import add_event_log


class AssignmentState(TypedDict, total=False):
    document_id: str
    source_file: str
    document_text: str
    model: str
    document_summary: str
    department_profiles: list[dict[str, Any]]
    people_profiles: list[dict[str, Any]]
    extracted_tasks: list[dict[str, Any]]
    department_assignments: list[dict[str, Any]]
    final_assignments: list[dict[str, Any]]
    logs: list[dict[str, Any]]
    errors: list[str]


def load_profiles_node(state: AssignmentState) -> AssignmentState:
    add_event_log(state, "workflow_started", "Task assignment workflow started.")

    department_path = os.getenv("DEPARTMENT_PROFILE_PATH", "data/cache/profiles/department_profile.json")
    people_path = os.getenv("PEOPLE_PROFILE_PATH", "data/cache/profiles/people_profile.json")

    departments = load_department_profiles(department_path)
    people = load_people_profiles(people_path)
    validate_profiles(departments, people)

    state["department_profiles"] = departments
    state["people_profiles"] = people
    state["document_id"] = state.get("document_id") or create_document_id(
        state.get("source_file", "uploaded.md"),
        state.get("document_text", ""),
    )
    add_event_log(
        state,
        "profiles_loaded",
        "Loaded static JSON profiles.",
        {"departments": len(departments), "people": len(people)},
    )
    return state


def extract_tasks_node(state: AssignmentState) -> AssignmentState:
    add_event_log(state, "task_extraction_started", "Main task extraction agent started.")
    result = extract_main_tasks(state.get("document_text", ""), model=state.get("model"))
    tasks = result.get("tasks", [])
    validate_extracted_tasks(tasks)

    state["document_summary"] = result.get("document_summary", "")
    state["extracted_tasks"] = tasks
    add_event_log(
        state,
        "task_extraction_finished",
        "Main task extraction agent finished.",
        {"task_count": len(tasks), "tasks": [{"task_id": t["task_id"], "task_name": t["task_name"]} for t in tasks]},
    )
    return state


def route_tasks_node(state: AssignmentState) -> AssignmentState:
    add_event_log(state, "router_started", "Department router agent started assigning tasks.")
    assignments = []
    for task in state.get("extracted_tasks", []):
        assignment = route_task_to_department(task, state.get("department_profiles", []), model=state.get("model"))
        assignments.append(assignment)
        add_event_log(
            state,
            "task_routed",
            f"Task {task.get('task_id')} routed to {assignment.get('selected_department_name')}.",
            {
                "task_id": task.get("task_id"),
                "selected_department_id": assignment.get("selected_department_id"),
                "selected_department_name": assignment.get("selected_department_name"),
            },
        )

    validate_department_assignments(assignments, state.get("department_profiles", []))
    state["department_assignments"] = assignments
    add_event_log(state, "router_finished", "Department router agent finished.", {"assignment_count": len(assignments)})
    return state


def department_workers_node(state: AssignmentState) -> AssignmentState:
    departments_by_id = {department["department_id"]: department for department in state.get("department_profiles", [])}
    tasks_by_id = {task["task_id"]: task for task in state.get("extracted_tasks", [])}
    people = state.get("people_profiles", [])
    final_assignments = []
    started_departments: set[str] = set()

    for department_assignment in state.get("department_assignments", []):
        department_id = department_assignment["selected_department_id"]
        department_profile = departments_by_id[department_id]
        people_in_department = get_people_for_department(people, department_id)
        task = tasks_by_id[department_assignment["task_id"]]

        if department_id not in started_departments:
            started_departments.add(department_id)
            add_event_log(
                state,
                "department_agent_started",
                f"Department agent started for {department_profile.get('department_name')}.",
                {"department_id": department_id, "people_count": len(people_in_department)},
            )

        add_event_log(
            state,
            "department_task_received",
            f"Department agent received task {task.get('task_id')}.",
            {"task_id": task.get("task_id"), "department_id": department_id},
        )
        department_result = decompose_task_for_department(
            task,
            department_assignment,
            department_profile,
            people_in_department,
            model=state.get("model"),
        )
        final_assignments.append(
            {
                "task_id": task["task_id"],
                "task_name": task["task_name"],
                "task_description": task["task_description"],
                "priority": task.get("priority", ""),
                "assigned_department": department_result["assigned_department"],
                "subtasks": department_result["subtasks"],
            }
        )
        add_event_log(
            state,
            "department_task_decomposed",
            f"Task {task.get('task_id')} decomposed into exactly 2 subtasks.",
            {
                "task_id": task.get("task_id"),
                "subtasks": [
                    {
                        "subtask_id": subtask.get("subtask_id"),
                        "subtask_name": subtask.get("subtask_name"),
                        "person": subtask.get("assigned_person", {}).get("person_name"),
                    }
                    for subtask in department_result["subtasks"]
                ],
            },
        )

    for department_id in started_departments:
        department_profile = departments_by_id[department_id]
        add_event_log(
            state,
            "department_agent_finished",
            f"Department agent finished for {department_profile.get('department_name')}.",
            {"department_id": department_id},
        )

    state["final_assignments"] = final_assignments
    return state


def validate_final_output_node(state: AssignmentState) -> AssignmentState:
    add_event_log(state, "validation_started", "Final assignment validation started.")
    validate_final_assignments(state.get("final_assignments", []), state.get("people_profiles", []))
    add_event_log(state, "validation_finished", "Final assignment validation passed.")
    add_event_log(state, "workflow_finished", "Task assignment workflow finished.")
    return state


def build_final_result(state: AssignmentState) -> dict[str, Any]:
    return {
        "document_id": state.get("document_id", ""),
        "document_summary": state.get("document_summary", ""),
        "source_file": Path(state.get("source_file", "")).name,
        "model": state.get("model", ""),
        "extracted_tasks": state.get("extracted_tasks", []),
        "department_assignments": state.get("department_assignments", []),
        "final_assignments": state.get("final_assignments", []),
        "logs": state.get("logs", []),
    }


def build_assignment_graph():
    graph = StateGraph(AssignmentState)
    graph.add_node("load_profiles", load_profiles_node)
    graph.add_node("extract_tasks", extract_tasks_node)
    graph.add_node("route_tasks", route_tasks_node)
    graph.add_node("department_workers", department_workers_node)
    graph.add_node("validate_final_output", validate_final_output_node)

    graph.add_edge(START, "load_profiles")
    graph.add_edge("load_profiles", "extract_tasks")
    graph.add_edge("extract_tasks", "route_tasks")
    graph.add_edge("route_tasks", "department_workers")
    graph.add_edge("department_workers", "validate_final_output")
    graph.add_edge("validate_final_output", END)
    return graph.compile()
