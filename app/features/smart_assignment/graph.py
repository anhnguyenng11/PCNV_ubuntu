"""
LangGraph workflow for the active department-only smart-assignment workflow.

Nodes:
    load_department_profiles
    extract_main_tasks
    route_tasks_to_departments
    expand_department_assignments
    create_department_subtasks
    validate_final_output
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.features.smart_assignment.agents.department_router_agent import (
    expand_department_assignments,
    route_task_to_department,
)
from app.features.smart_assignment.agents.department_worker_agent import create_subtasks_for_department
from app.features.smart_assignment.agents.task_extraction_agent import extract_main_tasks
from app.features.smart_assignment.validation import (
    ASSIGNMENT_MODE_ALL,
    validate_department_assignments,
    validate_extracted_tasks,
    validate_final_assignments,
    validate_department_profiles,
)
from app.shared.ids import create_document_id
from app.shared.json_loader import load_department_profiles
from app.shared.logging_utils import add_event_log


class AssignmentState(TypedDict, total=False):
    document_id: str
    source_file: str
    document_text: str
    model: str
    document_summary: str
    department_profiles: list[dict[str, Any]]
    extracted_tasks: list[dict[str, Any]]
    department_assignments: list[dict[str, Any]]
    expanded_assignments: list[dict[str, Any]]
    final_assignments: list[dict[str, Any]]
    logs: list[dict[str, Any]]
    errors: list[str]


def load_department_profiles_node(state: AssignmentState) -> AssignmentState:
    add_event_log(state, "workflow_started", "Department-only assignment workflow started.")

    department_path = os.getenv(
        "DEPARTMENT_PROFILE_PATH",
        "data/cache/profiles/department_profile.json",
    )
    departments = load_department_profiles(department_path)
    validate_department_profiles(departments)

    state["department_profiles"] = departments
    state["document_id"] = state.get("document_id") or create_document_id(
        state.get("source_file", "uploaded.md"),
        state.get("document_text", ""),
    )
    add_event_log(
        state,
        "profiles_loaded",
        "Loaded department profiles.",
        {"departments": len(departments)},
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
        {
            "task_count": len(tasks),
            "tasks": [{"task_id": t["task_id"], "task_name": t["task_name"]} for t in tasks],
        },
    )
    return state


def route_tasks_node(state: AssignmentState) -> AssignmentState:
    add_event_log(state, "router_started", "Department router agent started.")
    assignments: list[dict[str, Any]] = []
    department_profiles = state.get("department_profiles", [])
    for task in state.get("extracted_tasks", []):
        assignment = route_task_to_department(task, department_profiles, model=state.get("model"))
        assignments.append(assignment)
        add_event_log(
            state,
            "task_routed",
            f"Task {task.get('task_id')} routed (mode={assignment.get('assignment_mode')}).",
            {
                "task_id": task.get("task_id"),
                "assignment_mode": assignment.get("assignment_mode"),
                "selected_department_id": assignment.get("selected_department_id"),
                "selected_department_name": assignment.get("selected_department_name"),
                "target_department_count": len(assignment.get("target_departments", [])),
            },
        )
    validate_department_assignments(assignments, department_profiles)
    state["department_assignments"] = assignments
    add_event_log(
        state,
        "router_finished",
        "Department router agent finished.",
        {"assignment_count": len(assignments)},
    )
    return state


def expand_assignments_node(state: AssignmentState) -> AssignmentState:
    add_event_log(state, "expansion_started", "Expanding all-department assignments.")
    expanded = expand_department_assignments(
        state.get("department_assignments", []),
        state.get("department_profiles", []),
    )
    state["expanded_assignments"] = expanded
    all_department_rows = sum(1 for row in expanded if row.get("assignment_mode") == ASSIGNMENT_MODE_ALL)
    add_event_log(
        state,
        "expansion_finished",
        "Assignment expansion finished.",
        {
            "total_rows": len(expanded),
            "all_department_rows": all_department_rows,
        },
    )
    return state


def create_department_subtasks_node(state: AssignmentState) -> AssignmentState:
    departments_by_id = {department["department_id"]: department for department in state.get("department_profiles", [])}
    tasks_by_id = {task["task_id"]: task for task in state.get("extracted_tasks", [])}

    final_assignments: list[dict[str, Any]] = []
    started_departments: set[str] = set()

    for row in state.get("expanded_assignments", []):
        department_id = row["department_id"]
        department_profile = departments_by_id[department_id]
        task = tasks_by_id[row["task_id"]]

        if department_id not in started_departments:
            started_departments.add(department_id)
            add_event_log(
                state,
                "department_agent_started",
                f"Department agent started for {department_profile.get('department_name')}.",
                {"department_id": department_id},
            )

        add_event_log(
            state,
            "department_task_received",
            f"Department agent received task {task.get('task_id')}.",
            {
                "task_id": task.get("task_id"),
                "department_id": department_id,
                "assignment_mode": row.get("assignment_mode"),
            },
        )
        final_assignment = create_subtasks_for_department(
            task,
            row,
            department_profile,
            model=state.get("model"),
        )
        final_assignments.append(final_assignment)
        add_event_log(
            state,
            "department_task_decomposed",
            f"Task {task.get('task_id')} decomposed for {department_profile.get('department_name')}.",
            {
                "assignment_id": final_assignment.get("assignment_id"),
                "subtask_count": len(final_assignment.get("subtasks", [])),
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
    validate_final_assignments(state.get("final_assignments", []), state.get("department_profiles", []))

    departments = state.get("department_profiles", [])
    department_count = len(departments)
    expanded = state.get("expanded_assignments", [])
    for assignment in state.get("department_assignments", []):
        if assignment.get("assignment_mode") == ASSIGNMENT_MODE_ALL:
            count = sum(
                1
                for row in expanded
                if row.get("task_id") == assignment.get("task_id")
                and row.get("assignment_mode") == ASSIGNMENT_MODE_ALL
            )
            if count != department_count:
                raise ValueError(
                    f"all_departments task {assignment.get('task_id')} expanded to {count} rows; expected {department_count}."
                )

    add_event_log(state, "validation_finished", "Final assignment validation passed.")
    add_event_log(state, "workflow_finished", "Department-only assignment workflow finished.")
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
    graph.add_node("load_department_profiles", load_department_profiles_node)
    graph.add_node("extract_main_tasks", extract_tasks_node)
    graph.add_node("route_tasks_to_departments", route_tasks_node)
    graph.add_node("expand_department_assignments", expand_assignments_node)
    graph.add_node("create_department_subtasks", create_department_subtasks_node)
    graph.add_node("validate_final_output", validate_final_output_node)

    graph.add_edge(START, "load_department_profiles")
    graph.add_edge("load_department_profiles", "extract_main_tasks")
    graph.add_edge("extract_main_tasks", "route_tasks_to_departments")
    graph.add_edge("route_tasks_to_departments", "expand_department_assignments")
    graph.add_edge("expand_department_assignments", "create_department_subtasks")
    graph.add_edge("create_department_subtasks", "validate_final_output")
    graph.add_edge("validate_final_output", END)
    return graph.compile()
