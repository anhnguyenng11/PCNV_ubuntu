from __future__ import annotations

import hashlib
from pathlib import Path
import re


def stable_id(prefix: str, *parts: object, length: int = 12) -> str:
    text = "|".join(str(part or "").strip().lower() for part in parts)
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:length]
    return f"{prefix}_{digest}"


def slugify(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip().lower())
    value = re.sub(r"_+", "_", value).strip("_")
    return value or "item"


def create_document_id(source_file: str, text: str) -> str:
    stem = slugify(Path(source_file).stem)
    return stable_id(f"doc_{stem}", text, length=8)
