from __future__ import annotations

import os
import time

from app.features.knowledge_qa.config import embedding_dimensions, embedding_model_name
from app.shared.llm_client import load_env_file


def _get_openai_client():
    load_env_file()
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is not set. Add it to .env before using embeddings.")
    try:
        from openai import OpenAI
    except ModuleNotFoundError as exc:
        raise RuntimeError("Missing dependency. Run: pip install -r requirements.txt") from exc
    return OpenAI()


def _embedding_kwargs(texts: list[str]) -> dict:
    model = embedding_model_name()
    kwargs: dict = {"model": model, "input": texts}
    dimensions = embedding_dimensions()
    if dimensions and model.startswith("text-embedding-3"):
        kwargs["dimensions"] = dimensions
    return kwargs


def embed_texts(texts: list[str], batch_size: int = 64) -> list[list[float]]:
    if not texts:
        return []
    client = _get_openai_client()
    vectors: list[list[float]] = []
    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        for attempt in range(3):
            try:
                response = client.embeddings.create(**_embedding_kwargs(batch))
                ordered = sorted(response.data, key=lambda item: item.index)
                vectors.extend([item.embedding for item in ordered])
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(1.5 * (attempt + 1))
    return vectors


def embed_text(text: str) -> list[float]:
    return embed_texts([text])[0]


def chunk_embedding_text(chunk: dict) -> str:
    page = chunk.get("page")
    page_text = "" if page is None else f"Page: {page}\n"
    return (
        f"Title: {chunk.get('title', '')}\n"
        f"File: {chunk.get('file_name', '')}\n"
        f"{page_text}\n"
        f"{chunk.get('text', '')}"
    ).strip()


def document_embedding_text(document: dict) -> str:
    return (
        f"Title: {document.get('title', '')}\n"
        f"File: {document.get('file_name', '')}\n"
        f"Type: {document.get('doc_type', '')}\n"
        "Summary:\n"
        f"{document.get('summary', '')}"
    ).strip()
