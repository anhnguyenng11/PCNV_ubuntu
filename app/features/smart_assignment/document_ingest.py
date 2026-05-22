from __future__ import annotations

import hashlib
import os
from pathlib import Path

from app.features.knowledge_qa.config import ROOT, env_str, resolve_path
from app.features.knowledge_qa.parsers import extract_document
from app.features.knowledge_qa.schemas import ExtractedPage


SUPPORTED_UPLOAD_EXTENSIONS = {".pdf", ".docx"}


def smart_assignment_raw_dir() -> Path:
    return resolve_path(env_str("SMART_ASSIGNMENT_RAW_DIR", "data/input/smart_assignment/raw"))


def smart_assignment_markdown_dir() -> Path:
    return resolve_path(env_str("SMART_ASSIGNMENT_MARKDOWN_DIR", "data/input/smart_assignment/markdown"))


def _safe_stem(file_name: str) -> str:
    stem = Path(file_name or "uploaded").stem
    cleaned = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in stem).strip("._-")
    return cleaned or "uploaded"


def _document_id(file_bytes: bytes) -> str:
    return hashlib.sha256(file_bytes).hexdigest()[:16]


def _pages_to_markdown(pages: list[ExtractedPage]) -> str:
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


def ingest_assignment_upload(file_name: str, file_bytes: bytes) -> dict:
    suffix = Path(file_name or "").suffix.lower()
    if suffix not in SUPPORTED_UPLOAD_EXTENSIONS:
        raise ValueError("Chỉ chấp nhận file .pdf hoặc .docx.")
    if not file_bytes:
        raise ValueError("File tải lên rỗng.")

    raw_dir = smart_assignment_raw_dir()
    markdown_dir = smart_assignment_markdown_dir()
    raw_dir.mkdir(parents=True, exist_ok=True)
    markdown_dir.mkdir(parents=True, exist_ok=True)

    stem = _safe_stem(file_name)
    doc_id = _document_id(file_bytes)
    base_name = f"{stem}_{doc_id}"

    raw_path = raw_dir / f"{base_name}{suffix}"
    raw_path.write_bytes(file_bytes)

    extracted = extract_document(raw_path)
    markdown_text = _pages_to_markdown(extracted["pages"])
    if not markdown_text:
        raise ValueError("Không trích xuất được nội dung từ tài liệu.")

    markdown_path = markdown_dir / f"{base_name}.md"
    markdown_path.write_text(markdown_text + "\n", encoding="utf-8")

    return {
        "raw_path": str(raw_path),
        "markdown_path": str(markdown_path),
        "markdown_text": markdown_text,
        "source_file": Path(file_name).name,
        "markdown_file_name": markdown_path.name,
        "text_source": extracted.get("text_source"),
    }
