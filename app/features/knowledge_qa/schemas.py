from __future__ import annotations

from typing import Any, TypedDict


class ExtractedPage(TypedDict):
    page: int | None
    text: str


class ExtractedDocument(TypedDict):
    pages: list[ExtractedPage]
    text_source: str
    raw_ocr: dict[str, Any] | None


class KnowledgeDocument(TypedDict):
    document_id: str
    file_name: str
    file_path: str
    title: str
    doc_type: str
    summary: str


class KnowledgeChunk(TypedDict):
    document_id: str
    chunk_id: str
    file_name: str
    file_path: str
    title: str
    doc_type: str
    page: int | None
    text: str


class SearchResult(TypedDict):
    score: float
    payload: dict[str, Any]
