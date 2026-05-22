from __future__ import annotations

import os
from pathlib import Path

from app.shared.llm_client import load_env_file


ROOT = Path(__file__).resolve().parents[3]


def env_str(name: str, default: str = "") -> str:
    load_env_file(str(ROOT / ".env"))
    return os.getenv(name, default)


def env_int(name: str, default: int) -> int:
    value = env_str(name, "")
    if not value:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def resolve_path(value: str | Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return ROOT / path


def knowledge_raw_dir() -> Path:
    return resolve_path(env_str("KNOWLEDGE_RAW_DIR", "data/input/knowledge/raw"))


def knowledge_ocr_dir() -> Path:
    return resolve_path(env_str("KNOWLEDGE_OCR_DIR", "data/cache/knowledge/ocr"))


def knowledge_markdown_dir() -> Path:
    return resolve_path(env_str("KNOWLEDGE_MARKDOWN_DIR", "data/input/knowledge/markdown"))


def knowledge_chunks_path() -> Path:
    return resolve_path(env_str("KNOWLEDGE_CHUNKS_PATH", "data/cache/knowledge/chunks.jsonl"))


def docs_collection_name() -> str:
    return env_str("QDRANT_DOCS_COLLECTION", "gov_docs")


def chunks_collection_name() -> str:
    return env_str("QDRANT_CHUNKS_COLLECTION", "gov_chunks")


def embedding_model_name() -> str:
    return env_str("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")


def embedding_dimensions() -> int:
    return env_int("OPENAI_EMBEDDING_DIMENSIONS", 1536)


def qdrant_url() -> str:
    return env_str("QDRANT_URL", "http://127.0.0.1:6333")


def qdrant_api_key() -> str:
    return env_str("QDRANT_API_KEY", "")
