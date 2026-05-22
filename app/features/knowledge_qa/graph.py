from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.features.knowledge_qa.embeddings import embed_text
from app.features.knowledge_qa.llm import call_knowledge_json_model
from app.features.knowledge_qa.prompts import KNOWLEDGE_ANSWER_PROMPT, KNOWLEDGE_QUERY_REWRITE_PROMPT
from app.features.knowledge_qa.vector_store import (
    ensure_collections,
    load_chunks_for_documents,
    search_chunks,
    search_documents,
)


INSUFFICIENT_KNOWLEDGE_ANSWER = "Kho tri thức chưa có đủ thông tin để trả lời câu hỏi này."
DETAIL_TERMS = (
    "chi tiết",
    "đầy đủ",
    "cụ thể",
    "nêu rõ",
    "giải thích",
    "phân tích",
    "quy trình",
    "thủ tục",
    "các bước",
    "trình tự",
    "hướng dẫn",
    "sơ đồ",
)


class KnowledgeQAState(TypedDict, total=False):
    question: str
    standalone_question: str
    history: list[dict[str, str]]
    provider: str | None
    model: str | None
    limit: int
    document_ids: list[str]
    chunks: list[dict[str, Any]]
    result: dict[str, Any]


def _fallback_answer(message: str = INSUFFICIENT_KNOWLEDGE_ANSWER) -> dict[str, Any]:
    return {"answer": message, "sources": []}


def _source_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "file_name": payload.get("file_name", ""),
        "page": payload.get("page"),
        "chunk_id": payload.get("chunk_id", ""),
    }


def _normalize_history(value: Any, limit: int = 8) -> list[dict[str, str]]:
    if not isinstance(value, list):
        return []
    turns: list[dict[str, str]] = []
    for item in value[-limit:]:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "").strip().lower()
        content = str(item.get("content") or "").strip()
        if role not in {"user", "assistant"} or not content:
            continue
        turns.append({"role": role, "content": content[:2000]})
    return turns


def _chunk_number(chunk: dict[str, Any]) -> int:
    chunk_id = str(chunk.get("chunk_id") or "")
    try:
        return int(chunk_id.rsplit("_", 1)[1])
    except (IndexError, ValueError):
        page = chunk.get("page")
        return int(page) if isinstance(page, int) else 0


def _chunk_sort_key(chunk: dict[str, Any]) -> tuple[str, int]:
    return (str(chunk.get("document_id") or ""), _chunk_number(chunk))


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            output.append(value)
    return output


def _dedupe_chunks(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for chunk in chunks:
        chunk_id = str(chunk.get("chunk_id") or "")
        if not chunk_id or chunk_id in seen:
            continue
        seen.add(chunk_id)
        output.append(chunk)
    return output


def _is_detail_question(question: str) -> bool:
    text = question.lower()
    return any(term in text for term in DETAIL_TERMS)


def rewrite_question_node(state: KnowledgeQAState) -> KnowledgeQAState:
    question = str(state.get("question") or "").strip()
    history = _normalize_history(state.get("history"))
    state["history"] = history
    state["standalone_question"] = question
    if not question or not history:
        return state

    try:
        result = call_knowledge_json_model(
            KNOWLEDGE_QUERY_REWRITE_PROMPT,
            {"question": question, "chat_history": history},
            model=state.get("model"),
            provider=state.get("provider"),
        )
    except Exception:
        return state

    standalone = str(result.get("standalone_question") or "").strip()
    if standalone:
        state["standalone_question"] = standalone
    return state


def retrieve_chunks_node(state: KnowledgeQAState) -> KnowledgeQAState:
    question = str(state.get("standalone_question") or state.get("question") or "").strip()
    if not question:
        state["chunks"] = []
        return state

    ensure_collections()
    query_vector = embed_text(question)
    document_results = search_documents(query_vector, limit=10)
    document_ids = [
        str(result["payload"].get("document_id", ""))
        for result in document_results
        if result.get("payload", {}).get("document_id")
    ]
    document_ids = _unique(document_ids)
    state["document_ids"] = document_ids
    if not document_ids:
        state["chunks"] = []
        return state

    chunk_results = search_chunks(query_vector, document_ids=document_ids, limit=int(state.get("limit") or 8))
    state["chunks"] = [result["payload"] for result in chunk_results]
    return state


def expand_chunks_node(state: KnowledgeQAState) -> KnowledgeQAState:
    base_chunks = state.get("chunks", [])
    if not base_chunks:
        return state

    retrieved_doc_ids = _unique([str(chunk.get("document_id") or "") for chunk in base_chunks])
    all_chunks = load_chunks_for_documents(retrieved_doc_ids, limit=256)
    if not all_chunks:
        state["chunks"] = _dedupe_chunks(base_chunks)
        return state

    all_chunks_by_doc: dict[str, list[dict[str, Any]]] = {}
    for chunk in all_chunks:
        all_chunks_by_doc.setdefault(str(chunk.get("document_id") or ""), []).append(chunk)
    for doc_chunks in all_chunks_by_doc.values():
        doc_chunks.sort(key=_chunk_sort_key)

    question = str(state.get("standalone_question") or state.get("question") or "")
    detail_mode = _is_detail_question(question)
    window = 4 if detail_mode else 2
    selected: list[dict[str, Any]] = []

    for document_id in retrieved_doc_ids:
        doc_chunks = all_chunks_by_doc.get(document_id, [])
        if not doc_chunks:
            continue
        if detail_mode and len(doc_chunks) <= 16:
            selected.extend(doc_chunks)
            continue
        base_numbers = {
            _chunk_number(chunk)
            for chunk in base_chunks
            if str(chunk.get("document_id") or "") == document_id
        }
        for chunk in doc_chunks:
            number = _chunk_number(chunk)
            if any(abs(number - base_number) <= window for base_number in base_numbers):
                selected.append(chunk)

    expanded = _dedupe_chunks(sorted(selected or base_chunks, key=_chunk_sort_key))
    state["chunks"] = expanded[:16]
    return state


def answer_node(state: KnowledgeQAState) -> KnowledgeQAState:
    chunks = state.get("chunks", [])
    if not chunks:
        state["result"] = _fallback_answer()
        return state

    standalone_question = str(state.get("standalone_question") or state.get("question") or "").strip()
    payload = {
        "question": standalone_question,
        "original_question": str(state.get("question") or "").strip(),
        "chunks": [
            {
                "chunk_id": chunk.get("chunk_id", ""),
                "file_name": chunk.get("file_name", ""),
                "title": chunk.get("title", ""),
                "page": chunk.get("page"),
                "text": chunk.get("text", ""),
            }
            for chunk in chunks
        ],
    }
    result = call_knowledge_json_model(
        KNOWLEDGE_ANSWER_PROMPT,
        payload,
        model=state.get("model"),
        provider=state.get("provider"),
    )
    answer = str(result.get("answer") or "").strip()
    if not answer or answer == INSUFFICIENT_KNOWLEDGE_ANSWER:
        state["result"] = _fallback_answer()
        return state

    sources = result.get("sources")
    if not isinstance(sources, list) or not sources:
        sources = [_source_from_payload(chunk) for chunk in chunks[:3]]

    allowed_chunk_ids = {chunk.get("chunk_id") for chunk in chunks}
    normalized_sources: list[dict[str, Any]] = []
    for source in sources:
        if not isinstance(source, dict):
            continue
        chunk_id = source.get("chunk_id", "")
        if chunk_id and chunk_id not in allowed_chunk_ids:
            continue
        normalized_sources.append(
            {
                "file_name": source.get("file_name", ""),
                "page": source.get("page"),
                "chunk_id": chunk_id,
            }
        )
    if not normalized_sources:
        state["result"] = _fallback_answer()
        return state

    state["result"] = {
        "answer": answer,
        "sources": normalized_sources,
        "standalone_question": standalone_question,
    }
    return state


def build_knowledge_qa_graph():
    graph = StateGraph(KnowledgeQAState)
    graph.add_node("rewrite_question", rewrite_question_node)
    graph.add_node("retrieve_chunks", retrieve_chunks_node)
    graph.add_node("expand_chunks", expand_chunks_node)
    graph.add_node("answer", answer_node)

    graph.add_edge(START, "rewrite_question")
    graph.add_edge("rewrite_question", "retrieve_chunks")
    graph.add_edge("retrieve_chunks", "expand_chunks")
    graph.add_edge("expand_chunks", "answer")
    graph.add_edge("answer", END)
    return graph.compile()


def run_knowledge_qa_graph(
    question: str,
    *,
    history: list[dict[str, str]] | None = None,
    model: str | None = None,
    provider: str | None = None,
    limit: int = 8,
) -> dict[str, Any]:
    graph = build_knowledge_qa_graph()
    state = graph.invoke(
        {
            "question": question,
            "history": history or [],
            "model": model,
            "provider": provider,
            "limit": limit,
        }
    )
    result = state.get("result")
    if isinstance(result, dict):
        return result
    return _fallback_answer()
