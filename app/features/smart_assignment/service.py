from __future__ import annotations

from pathlib import Path
from typing import Any

from app.features.smart_assignment.graph import build_assignment_graph, build_final_result


def run_assignment_workflow(source_path: str | Path, model: str | None = None) -> dict[str, Any]:
    source_path = Path(source_path)
    document_text = source_path.read_text(encoding="utf-8").strip()
    return run_assignment_workflow_from_text(document_text, source_path, model=model)


def run_assignment_workflow_from_text(
    document_text: str,
    source_file: str | Path = "uploaded.md",
    model: str | None = None,
) -> dict[str, Any]:
    graph = build_assignment_graph()
    initial_state: dict[str, Any] = {
        "source_file": str(source_file),
        "document_text": document_text.strip(),
        "logs": [],
        "errors": [],
    }
    if model:
        initial_state["model"] = model
    state = graph.invoke(initial_state)
    return build_final_result(state)
