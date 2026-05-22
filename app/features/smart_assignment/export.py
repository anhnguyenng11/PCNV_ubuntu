"""
Export helpers for the active department-only workflow.

Final result is written as JSON and as a Markdown report that lists the
assigned department and its subtasks. The Markdown report contains no person
names, roles, or other people fields.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any


def export_json(result: dict[str, Any], output_path: str | Path) -> None:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


def final_result_to_markdown(result: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append("# Task Assignment Result")
    lines.append("")
    lines.append(f"Document ID: `{result.get('document_id', '')}`")
    lines.append(f"Source file: `{result.get('source_file', '')}`")
    lines.append("")
    lines.append("## Document Summary")
    lines.append("")
    lines.append(result.get("document_summary", ""))
    lines.append("")
    lines.append("## Assignments")
    lines.append("")

    final_assignments = result.get("final_assignments", [])
    if not final_assignments:
        lines.append("No task assignments were generated.")
        lines.append("")
        return "\n".join(lines)

    for assignment in final_assignments:
        department = assignment.get("assigned_department", {})
        lines.append(
            f"### {assignment.get('assignment_id', '')}: {assignment.get('task_name', '')}"
        )
        lines.append("")
        lines.append(assignment.get("task_description", ""))
        lines.append("")
        if assignment.get("priority"):
            lines.append(f"- Priority: {assignment.get('priority', '')}")
        lines.append(f"- Department: {department.get('department_name', '')}")
        if assignment.get("assignment_mode"):
            lines.append(f"- Assignment mode: {assignment.get('assignment_mode', '')}")
        lines.append("")
        lines.append("#### Subtasks")
        lines.append("")

        for index, subtask in enumerate(assignment.get("subtasks", []), start=1):
            lines.append(f"{index}. {subtask.get('subtask_name', '')}")
            description = subtask.get("subtask_description", "")
            if description:
                lines.append(f"   - {description}")
        lines.append("")

    return "\n".join(lines)


def export_markdown(result: dict[str, Any], output_path: str | Path) -> None:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(final_result_to_markdown(result), encoding="utf-8")


def prepare_assignment_result_for_save(result: dict[str, Any]) -> dict[str, Any]:
    is_manual_source = bool(result.get("is_manual_source"))
    prepared = {
        "document_id": result.get("document_id", ""),
        "document_summary": result.get("document_summary", ""),
        "source_file": result.get("source_file", ""),
        "model": "Manual" if is_manual_source else result.get("model", ""),
        "extracted_tasks": result.get("extracted_tasks", []),
        "department_assignments": result.get("department_assignments", []),
        "final_assignments": result.get("final_assignments", []),
        "logs": result.get("logs", []),
    }
    if result.get("output_name"):
        prepared["output_name"] = result.get("output_name", "")
    if is_manual_source:
        prepared["is_manual_source"] = True
    return prepared


def output_stem_for_source_file(source_file: str) -> str:
    source_name = Path(str(source_file or "assignment")).name
    stem = Path(source_name).stem or source_name
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", stem).strip(" ._")
    return stem or "assignment"


def sanitize_output_part(value: str, fallback: str) -> str:
    value = str(value or "").strip()
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", value).strip(" ._")
    value = re.sub(r"_+", "_", value)
    return value or fallback


def output_stem_for_result(result: dict[str, Any]) -> str:
    if result.get("is_manual_source") and not str(result.get("output_name", "")).strip():
        raise ValueError("Vui lòng nhập tên file xuất.")

    source_stem = output_stem_for_source_file(str(result.get("source_file", "")))
    document_id = sanitize_output_part(str(result.get("document_id", "")), "")
    if not document_id:
        return source_stem
    return f"{source_stem}_{document_id}"


def save_assignment_result(result: dict[str, Any], output_dir: str | Path = "data/output") -> dict[str, str]:
    result_to_save = prepare_assignment_result_for_save(result)
    if not result_to_save["final_assignments"]:
        raise ValueError("Không có kết quả phân công để lưu.")

    output_dir = Path(output_dir)
    output_stem = output_stem_for_result(result_to_save)
    json_path = output_dir / f"{output_stem}.json"
    markdown_path = output_dir / f"{output_stem}.md"
    export_json(result_to_save, json_path)
    export_markdown(result_to_save, markdown_path)
    return {
        "json_path": str(json_path),
        "markdown_path": str(markdown_path),
    }
