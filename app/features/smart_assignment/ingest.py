from __future__ import annotations

from pathlib import Path
from typing import Any

from app.features.smart_assignment.prompts.ingest_prompts import DEPARTMENT_PROFILE_PROMPT, PEOPLE_PROFILE_PROMPT
from app.shared.ids import stable_id
from app.shared.llm_client import call_json_model


def read_pcnv_files(input_dir: str | Path) -> str:
    input_dir = Path(input_dir)
    paths = sorted(input_dir.glob("PCNV_*.md"))
    if not paths:
        raise FileNotFoundError(f"No PCNV_*.md files found in {input_dir}")

    chunks = []
    for path in paths:
        chunks.append(f"\n\n# SOURCE FILE: {path.name}\n\n")
        chunks.append(path.read_text(encoding="utf-8"))
    return "\n".join(chunks).strip()


def normalize_department_profiles(departments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized = []
    seen_names = set()
    for department in departments:
        name = str(department.get("department_name", "")).strip()
        if not name or name in seen_names:
            continue
        seen_names.add(name)
        normalized.append(
            {
                "department_id": department.get("department_id") or stable_id("dept", name),
                "department_name": name,
                "responsibilities": list(department.get("responsibilities") or []),
                "keywords": list(department.get("keywords") or []),
            }
        )
    return normalized


def normalize_people_profiles(
    people: list[dict[str, Any]],
    departments: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    department_by_name = {department["department_name"]: department for department in departments}
    normalized = []
    seen_keys = set()

    for person in people:
        person_name = str(person.get("person_name", "")).strip()
        department_name = str(person.get("department_name", "")).strip()
        if not person_name:
            continue

        key = (person_name, department_name)
        if key in seen_keys:
            continue
        seen_keys.add(key)

        department = department_by_name.get(department_name)
        department_id = person.get("department_id") or (department or {}).get("department_id", "")

        normalized.append(
            {
                "person_id": person.get("person_id") or stable_id("person", person_name, department_name),
                "department_id": department_id,
                "department_name": department_name,
                "person_name": person_name,
                "role": str(person.get("role", "")).strip(),
                "responsibilities": list(person.get("responsibilities") or []),
                "keywords": list(person.get("keywords") or []),
                "workload": person.get("workload", 0),
            }
        )
    return normalized


def generate_department_profiles(markdown_text: str, model: str | None = None) -> list[dict[str, Any]]:
    result = call_json_model(
        DEPARTMENT_PROFILE_PROMPT,
        {"pcnv_markdown_text": markdown_text},
        model=model,
    )
    return normalize_department_profiles(result.get("departments", []))


def generate_people_profiles(
    markdown_text: str,
    departments: list[dict[str, Any]],
    model: str | None = None,
) -> list[dict[str, Any]]:
    result = call_json_model(
        PEOPLE_PROFILE_PROMPT,
        {
            "pcnv_markdown_text": markdown_text,
            "department_profiles": departments,
        },
        model=model,
    )
    return normalize_people_profiles(result.get("people", []), departments)
