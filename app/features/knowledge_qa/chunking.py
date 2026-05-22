from __future__ import annotations

import re

from app.features.knowledge_qa.schemas import ExtractedPage, KnowledgeChunk


def _words(text: str) -> list[str]:
    return re.findall(r"\S+", text)


def build_chunks(
    *,
    pages: list[ExtractedPage],
    document_id: str,
    file_name: str,
    file_path: str,
    title: str,
    doc_type: str,
    chunk_size: int = 1000,
    overlap: int = 180,
) -> list[KnowledgeChunk]:
    chunks: list[KnowledgeChunk] = []
    chunk_index = 1
    step = max(1, chunk_size - overlap)

    for page in pages:
        page_words = _words(page.get("text", ""))
        if not page_words:
            continue
        for start in range(0, len(page_words), step):
            selected_words = page_words[start : start + chunk_size]
            if not selected_words:
                continue
            text = " ".join(selected_words).strip()
            if not text:
                continue
            chunks.append(
                {
                    "document_id": document_id,
                    "chunk_id": f"{document_id}_{chunk_index:05d}",
                    "file_name": file_name,
                    "file_path": file_path,
                    "title": title,
                    "doc_type": doc_type,
                    "page": page.get("page"),
                    "text": text,
                }
            )
            chunk_index += 1
            if start + chunk_size >= len(page_words):
                break
    return chunks
