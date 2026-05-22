from __future__ import annotations

from typing import Any

from app.features.smart_assignment.prompts.task_extraction_prompts import MAIN_TASK_EXTRACTION_PROMPT
from app.shared.llm_client import call_json_model


def extract_main_tasks(document_text: str, model: str | None = None) -> dict[str, Any]:
    if not document_text.strip():
        return {"document_summary": "The uploaded Markdown document is empty.", "tasks": []}

    result = call_json_model(
        MAIN_TASK_EXTRACTION_PROMPT,
        {"document_text": document_text},
        model=model,
    )

    tasks = result.get("tasks", [])
    if not isinstance(tasks, list):
        raise ValueError("Task extraction returned invalid tasks format.")
    if any(not isinstance(task, dict) for task in tasks):
        raise ValueError("Task extraction returned a task that is not a JSON object.")
    for index, task in enumerate(tasks, start=1):
        task.setdefault("task_id", f"task_{index:03d}")
        task.setdefault("task_name", task.get("task_title") or task.get("title") or task.get("name") or "")
        task.setdefault("task_description", task.get("description") or task.get("details") or "")
        task.setdefault("evidence_from_document", task.get("evidence") or task.get("source_text") or "")
        task.setdefault("priority", "")
        task.setdefault("keywords", [])

    return {
        "document_summary": result.get("document_summary", ""),
        "tasks": tasks,
    }
