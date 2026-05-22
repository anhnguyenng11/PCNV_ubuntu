"""
Active profile-ingest pipeline for the department-only workflow.

Flow:
    PDF files in `data/cache/profile/raw`
    -> Mistral OCR
    -> Markdown files in `data/cache/profile/markdown`
    -> one combined `data/cache/profile/extracted/department_profile.json`
    -> runtime `data/cache/profiles/department_profile.json`

Notes:
- Every department_id is derived from the department name with
  `stable_id("dept", name)` so IDs are stable across files. LLM-supplied ids
  are ignored, because different PCNV files routinely return "dept_1".
- One PDF describes one department, but all departments are merged into a
  single combined JSON; we never write one JSON per PDF.

The active pipeline never generates `people_profile.json`. Legacy people-profile
generation lives in `legacy_people_assignment` and only runs behind an explicit
CLI flag in `scripts/ingest_profiles.py`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.features.knowledge_qa.ocr import pages_from_ocr_response, run_mistral_ocr
from app.features.smart_assignment.prompts.ingest_prompts import DEPARTMENT_PROFILE_PROMPT
from app.features.smart_assignment.validation import (
    DEPARTMENT_REQUIRED_FIELDS,
    STALE_DEPARTMENT_FIELDS,
    validate_department_profiles,
)
from app.shared.ids import stable_id
from app.shared.llm_client import call_json_model


PROFILE_RAW_DIR = "data/cache/profile/raw"
PROFILE_MARKDOWN_DIR = "data/cache/profile/markdown"
PROFILE_EXTRACTED_DIR = "data/cache/profile/extracted"
EXTRACTED_DEPARTMENT_PROFILE_FILENAME = "department_profile.json"
RUNTIME_DEPARTMENT_PROFILE_PATH = "data/cache/profiles/department_profile.json"


def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _pages_to_markdown(pages: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for page in pages:
        text = (page.get("text") or "").strip()
        if not text:
            continue
        page_number = page.get("page")
        if page_number is not None:
            parts.append(f"<!-- page: {page_number} -->")
        parts.append(text)
    return "\n\n".join(parts).strip()


def ocr_profile_pdfs_to_markdown(
    raw_dir: Path,
    markdown_dir: Path,
    force_ocr: bool = False,
) -> list[Path]:
    """Convert every PDF under `raw_dir` to a Markdown file under `markdown_dir`."""

    raw_dir = Path(raw_dir)
    markdown_dir = Path(markdown_dir)
    if not raw_dir.exists():
        raise FileNotFoundError(f"Profile raw directory not found: {raw_dir}")

    markdown_dir.mkdir(parents=True, exist_ok=True)
    pdf_paths = sorted(raw_dir.glob("*.pdf"))
    if not pdf_paths:
        raise FileNotFoundError(f"No PDF files found in {raw_dir}.")

    markdown_paths: list[Path] = []
    for pdf_path in pdf_paths:
        markdown_path = markdown_dir / f"{pdf_path.stem}.md"
        if markdown_path.exists() and not force_ocr:
            print(f"[skip-ocr] {pdf_path.name} -> {markdown_path}")
            markdown_paths.append(markdown_path)
            continue
        print(f"[ocr] {pdf_path.name} -> {markdown_path}")
        raw_ocr = run_mistral_ocr(pdf_path)
        pages = pages_from_ocr_response(raw_ocr)
        if not pages:
            raise ValueError(f"Mistral OCR returned no text for {pdf_path}.")
        markdown_text = _pages_to_markdown(pages)
        if not markdown_text:
            raise ValueError(f"Empty Markdown after OCR for {pdf_path}.")
        markdown_path.write_text(markdown_text + "\n", encoding="utf-8")
        markdown_paths.append(markdown_path)
    return markdown_paths


def normalize_department_profile(department: dict[str, Any]) -> dict[str, Any]:
    name = str(department.get("department_name", "")).strip()
    if not name:
        return {}
    # Always derive dept_<hash> from the name so IDs are stable across PDFs.
    return {
        "department_id": stable_id("dept", name),
        "department_name": name,
        "department_function": str(department.get("department_function", "")).strip(),
        "department_responsibilities": [
            str(item).strip() for item in (department.get("department_responsibilities") or []) if str(item).strip()
        ],
        "department_keywords": [
            str(item).strip() for item in (department.get("department_keywords") or []) if str(item).strip()
        ],
    }


def _assert_no_stale_fields(departments: list[dict[str, Any]], source: str) -> None:
    for index, department in enumerate(departments, start=1):
        leaked = STALE_DEPARTMENT_FIELDS & department.keys()
        if leaked:
            raise ValueError(
                f"Stale fields {sorted(leaked)} found in extracted profile #{index} from {source}."
            )
        missing = DEPARTMENT_REQUIRED_FIELDS - department.keys()
        if missing:
            raise ValueError(
                f"Extracted profile #{index} from {source} is missing fields: {sorted(missing)}."
            )


def _extract_departments_from_one_markdown(
    markdown_path: Path,
    model: str | None,
) -> list[dict[str, Any]]:
    markdown_text = markdown_path.read_text(encoding="utf-8")
    result = call_json_model(
        DEPARTMENT_PROFILE_PROMPT,
        {"pcnv_markdown_text": markdown_text},
        model=model,
    )
    departments = result.get("departments", [])
    if not isinstance(departments, list):
        raise ValueError(f"LLM did not return a list of departments for {markdown_path}.")
    normalized = [normalize_department_profile(d) for d in departments]
    normalized = [d for d in normalized if d]
    _assert_no_stale_fields(normalized, source=markdown_path.name)
    return normalized


def extract_department_profiles_from_markdown(
    markdown_paths: list[Path],
    extracted_dir: Path,
    model: str | None = None,
    force_extract: bool = False,
) -> Path:
    """Extract every department from the given Markdown files into ONE combined JSON.

    The combined JSON is written to
    `<extracted_dir>/department_profile.json`. There is no per-PDF JSON file.
    """

    extracted_dir = Path(extracted_dir)
    extracted_dir.mkdir(parents=True, exist_ok=True)
    combined_path = extracted_dir / EXTRACTED_DEPARTMENT_PROFILE_FILENAME

    if combined_path.exists() and not force_extract:
        print(f"[skip-extract] {combined_path}")
        return combined_path

    merged: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_names: set[str] = set()

    for markdown_path in markdown_paths:
        print(f"[extract] {markdown_path.name}")
        for department in _extract_departments_from_one_markdown(markdown_path, model):
            if department["department_id"] in seen_ids:
                continue
            if department["department_name"] in seen_names:
                continue
            seen_ids.add(department["department_id"])
            seen_names.add(department["department_name"])
            merged.append(department)

    _save_json(combined_path, merged)
    print(f"[extract] wrote {len(merged)} departments -> {combined_path}")
    return combined_path


def build_runtime_department_profile(
    extracted_json_path: Path,
    output_path: Path,
) -> Path:
    """Validate the combined extracted JSON and copy it to the runtime path."""

    extracted_json_path = Path(extracted_json_path)
    output_path = Path(output_path)

    data = json.loads(extracted_json_path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{extracted_json_path} must contain a JSON array.")
    merged: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_names: set[str] = set()
    for department in data:
        if isinstance(department, dict):
            stale = STALE_DEPARTMENT_FIELDS & department.keys()
            if stale:
                raise ValueError(
                    f"Stale fields {sorted(stale)} found in {extracted_json_path}. "
                    "Re-run extraction with --force-extract."
                )
        normalized = normalize_department_profile(department)
        if not normalized:
            continue
        if normalized["department_id"] in seen_ids:
            continue
        if normalized["department_name"] in seen_names:
            continue
        seen_ids.add(normalized["department_id"])
        seen_names.add(normalized["department_name"])
        merged.append(normalized)

    validate_department_profiles(merged)
    _save_json(output_path, merged)
    print(f"[runtime] wrote {len(merged)} departments -> {output_path}")
    return output_path
