from __future__ import annotations

import hashlib
import json
from pathlib import Path

from app.features.knowledge_qa.chunking import build_chunks
from app.features.knowledge_qa.config import (
    ROOT,
    knowledge_chunks_path,
    knowledge_markdown_dir,
    knowledge_ocr_dir,
    knowledge_raw_dir,
)
from app.features.knowledge_qa.embeddings import chunk_embedding_text, document_embedding_text, embed_text, embed_texts
from app.features.knowledge_qa.parsers import SUPPORTED_EXTENSIONS, extract_document
from app.features.knowledge_qa.schemas import ExtractedPage, KnowledgeDocument
from app.features.knowledge_qa.vector_store import delete_document, document_exists, ensure_collections, upsert_chunks, upsert_document


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _document_id(file_bytes: bytes) -> str:
    return "doc_" + _sha256(file_bytes)[:16]


def _safe_file_name(file_name: str) -> str:
    return Path(file_name or "uploaded").name


def _title_from_file(file_name: str) -> str:
    return Path(file_name).stem.replace("_", " ").strip() or "Uploaded document"


def _relative_path(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _summary_from_pages(pages: list[ExtractedPage], max_words: int = 220) -> str:
    text = " ".join(page.get("text", "") for page in pages).strip()
    words = text.split()
    summary = " ".join(words[:max_words]).strip()
    return summary or "No extractable summary."


def _write_markdown(path: Path, title: str, file_name: str, pages: list[ExtractedPage]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# {title}", "", f"Source file: {file_name}", ""]
    for page in pages:
        page_number = page.get("page")
        if page_number is not None:
            lines.extend([f"<!-- page: {page_number} -->", ""])
        lines.extend([page.get("text", "").strip(), ""])
    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def _append_chunks_jsonl(chunks: list[dict]) -> None:
    path = knowledge_chunks_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(json.dumps(chunk, ensure_ascii=False) + "\n")


def ingest_uploaded_document(
    file_name: str,
    file_bytes: bytes,
    title: str | None = None,
    replace_existing: bool = False,
) -> dict:
    safe_name = _safe_file_name(file_name)
    suffix = Path(safe_name).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file type: {suffix}")
    if not file_bytes:
        raise ValueError("Uploaded file is empty.")

    document_id = _document_id(file_bytes)
    ensure_collections()

    exists = document_exists(document_id)
    if exists and not replace_existing:
        raise ValueError("Document already exists.")
    if exists and replace_existing:
        delete_document(document_id)

    raw_dir = knowledge_raw_dir()
    raw_dir.mkdir(parents=True, exist_ok=True)
    stored_path = raw_dir / f"{document_id}{suffix}"
    stored_path.write_bytes(file_bytes)

    display_title = (title or "").strip() or _title_from_file(safe_name)
    extracted = extract_document(stored_path)
    pages = extracted["pages"]
    if not pages:
        raise ValueError("Could not extract text from uploaded document.")

    if extracted.get("raw_ocr"):
        ocr_path = knowledge_ocr_dir() / f"{document_id}.json"
        ocr_path.parent.mkdir(parents=True, exist_ok=True)
        ocr_path.write_text(json.dumps(extracted["raw_ocr"], ensure_ascii=False, indent=2), encoding="utf-8")

    markdown_path = knowledge_markdown_dir() / f"{document_id}.md"
    _write_markdown(markdown_path, display_title, safe_name, pages)

    file_path = _relative_path(stored_path)
    document: KnowledgeDocument = {
        "document_id": document_id,
        "file_name": safe_name,
        "file_path": file_path,
        "title": display_title,
        "doc_type": suffix.lstrip("."),
        "summary": _summary_from_pages(pages),
    }
    chunks = build_chunks(
        pages=pages,
        document_id=document_id,
        file_name=safe_name,
        file_path=file_path,
        title=display_title,
        doc_type=suffix.lstrip("."),
    )
    if not chunks:
        raise ValueError("Could not create searchable chunks from uploaded document.")

    document_vector = embed_text(document_embedding_text(document))
    chunk_vectors = embed_texts([chunk_embedding_text(chunk) for chunk in chunks])
    upsert_document(document, document_vector)
    upsert_chunks(chunks, chunk_vectors)
    _append_chunks_jsonl([dict(chunk) for chunk in chunks])

    return {
        "document_id": document_id,
        "file_name": safe_name,
        "summary": document["summary"],
        "chunk_count": len(chunks),
    }
