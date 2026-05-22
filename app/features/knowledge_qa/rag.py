from __future__ import annotations

from typing import Any

from app.features.knowledge_qa.graph import run_knowledge_qa_graph


def answer_knowledge_question(
    question: str,
    model: str | None = None,
    provider: str | None = None,
    history: list[dict[str, str]] | None = None,
    limit: int = 8,
) -> dict[str, Any]:
    question = str(question or "").strip()
    if not question:
        raise ValueError("Question is required.")
    return run_knowledge_qa_graph(
        question,
        history=history,
        model=model,
        provider=provider,
        limit=limit,
    )
