from __future__ import annotations

from typing import Any

from app.features.smart_assignment.prompts.router_prompts import DEPARTMENT_ROUTER_PROMPT
from app.shared.llm_client import call_json_model


def route_task_to_department(
    task: dict[str, Any],
    department_profiles: list[dict[str, Any]],
    model: str | None = None,
) -> dict[str, Any]:
    result = call_json_model(
        DEPARTMENT_ROUTER_PROMPT,
        {
            "task": task,
            "department_profiles": department_profiles,
        },
        model=model,
    )

    result.setdefault("task_id", task.get("task_id", ""))
    result.setdefault("matched_responsibilities", [])
    result.setdefault("matched_keywords", [])
    result.setdefault("confidence_score", 0.0)
    return result
