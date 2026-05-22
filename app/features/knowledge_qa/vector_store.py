from __future__ import annotations

import uuid
from typing import Any

from app.features.knowledge_qa.config import (
    chunks_collection_name,
    docs_collection_name,
    embedding_dimensions,
    qdrant_api_key,
    qdrant_url,
)
from app.features.knowledge_qa.schemas import KnowledgeChunk, KnowledgeDocument, SearchResult


def _client():
    try:
        from qdrant_client import QdrantClient
    except ModuleNotFoundError as exc:
        raise RuntimeError("Missing dependency qdrant-client. Run: pip install -r requirements.txt") from exc

    api_key = qdrant_api_key() or None
    return QdrantClient(url=qdrant_url(), api_key=api_key)


def _models():
    try:
        from qdrant_client.http import models
    except ModuleNotFoundError as exc:
        raise RuntimeError("Missing dependency qdrant-client. Run: pip install -r requirements.txt") from exc
    return models


def _point_id(value: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"foxai-knowledge:{value}"))


def _collection_exists(client: Any, collection_name: str) -> bool:
    if hasattr(client, "collection_exists"):
        return bool(client.collection_exists(collection_name))
    try:
        client.get_collection(collection_name)
        return True
    except Exception as exc:
        text = str(exc).lower()
        if "not found" in text or "404" in text:
            return False
        raise


def _ensure_collection(client: Any, collection_name: str) -> None:
    if _collection_exists(client, collection_name):
        return
    models = _models()
    client.create_collection(
        collection_name=collection_name,
        vectors_config=models.VectorParams(size=embedding_dimensions(), distance=models.Distance.COSINE),
    )


def ensure_collections() -> None:
    client = _client()
    _ensure_collection(client, docs_collection_name())
    _ensure_collection(client, chunks_collection_name())


def upsert_document(document: KnowledgeDocument, vector: list[float]) -> None:
    client = _client()
    models = _models()
    _ensure_collection(client, docs_collection_name())
    client.upsert(
        collection_name=docs_collection_name(),
        points=[
            models.PointStruct(
                id=_point_id(document["document_id"]),
                vector=vector,
                payload=dict(document),
            )
        ],
    )


def upsert_chunks(chunks: list[KnowledgeChunk], vectors: list[list[float]]) -> None:
    if len(chunks) != len(vectors):
        raise ValueError("Chunk/vector count mismatch.")
    client = _client()
    models = _models()
    _ensure_collection(client, chunks_collection_name())
    points = [
        models.PointStruct(
            id=_point_id(chunk["chunk_id"]),
            vector=vector,
            payload=dict(chunk),
        )
        for chunk, vector in zip(chunks, vectors)
    ]
    client.upsert(collection_name=chunks_collection_name(), points=points)


def _document_filter(document_id: str):
    models = _models()
    return models.Filter(
        must=[models.FieldCondition(key="document_id", match=models.MatchValue(value=document_id))]
    )


def _documents_filter(document_ids: list[str]):
    models = _models()
    if len(document_ids) == 1:
        return _document_filter(document_ids[0])
    return models.Filter(
        must=[models.FieldCondition(key="document_id", match=models.MatchAny(any=document_ids))]
    )


def delete_document(document_id: str) -> None:
    client = _client()
    models = _models()
    selector = models.FilterSelector(filter=_document_filter(document_id))
    for collection_name in (docs_collection_name(), chunks_collection_name()):
        if _collection_exists(client, collection_name):
            client.delete(collection_name=collection_name, points_selector=selector)


def document_exists(document_id: str) -> bool:
    client = _client()
    collection_name = docs_collection_name()
    if not _collection_exists(client, collection_name):
        return False
    records, _ = client.scroll(
        collection_name=collection_name,
        scroll_filter=_document_filter(document_id),
        limit=1,
        with_payload=True,
        with_vectors=False,
    )
    return bool(records)


def count_documents() -> int:
    client = _client()
    collection_name = docs_collection_name()
    if not _collection_exists(client, collection_name):
        return 0
    if hasattr(client, "count"):
        result = client.count(collection_name=collection_name, exact=True)
        if isinstance(result, dict):
            return int(result.get("count") or 0)
        return int(getattr(result, "count", 0) or 0)
    collection = client.get_collection(collection_name)
    return int(getattr(collection, "points_count", 0) or 0)


def _point_to_result(point: Any) -> SearchResult:
    return {
        "score": float(getattr(point, "score", 0.0) or 0.0),
        "payload": dict(getattr(point, "payload", {}) or {}),
    }


def _search(collection_name: str, query_vector: list[float], limit: int, query_filter: Any | None = None) -> list[SearchResult]:
    client = _client()
    if not _collection_exists(client, collection_name):
        return []
    if hasattr(client, "search"):
        points = client.search(
            collection_name=collection_name,
            query_vector=query_vector,
            query_filter=query_filter,
            limit=limit,
            with_payload=True,
        )
    else:
        response = client.query_points(
            collection_name=collection_name,
            query=query_vector,
            query_filter=query_filter,
            limit=limit,
            with_payload=True,
        )
        points = getattr(response, "points", response)
    return [_point_to_result(point) for point in points]


def search_documents(query_vector: list[float], limit: int = 10) -> list[SearchResult]:
    return _search(docs_collection_name(), query_vector, limit)


def search_chunks(query_vector: list[float], document_ids: list[str], limit: int = 8) -> list[SearchResult]:
    if not document_ids:
        return []
    return _search(chunks_collection_name(), query_vector, limit, query_filter=_documents_filter(document_ids))


def load_chunks_for_documents(document_ids: list[str], limit: int = 256) -> list[dict[str, Any]]:
    if not document_ids:
        return []
    client = _client()
    collection_name = chunks_collection_name()
    if not _collection_exists(client, collection_name):
        return []

    records: list[Any] = []
    offset = None
    query_filter = _documents_filter(document_ids)
    while len(records) < limit:
        batch_limit = min(64, limit - len(records))
        batch, offset = client.scroll(
            collection_name=collection_name,
            scroll_filter=query_filter,
            limit=batch_limit,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        records.extend(batch)
        if offset is None or not batch:
            break
    return [dict(getattr(record, "payload", {}) or {}) for record in records]
