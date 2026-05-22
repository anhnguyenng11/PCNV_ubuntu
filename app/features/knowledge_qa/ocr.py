from __future__ import annotations

import base64
import json
import mimetypes
import os
from pathlib import Path
from typing import Any

from app.shared.llm_client import load_env_file


def _get_mistral_client():
    load_env_file()
    api_key = os.getenv("MISTRAL_API_KEY")
    if not api_key:
        raise RuntimeError("MISTRAL_API_KEY is not set. Add it to .env before using Mistral OCR.")
    try:
        from mistralai.client import Mistral
    except ModuleNotFoundError:
        try:
            from mistralai import Mistral
        except ModuleNotFoundError as exc:
            raise RuntimeError("Missing dependency. Run: pip install -r requirements.txt") from exc
    return Mistral(api_key=api_key)


def _to_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if hasattr(value, "dict"):
        return value.dict()
    return json.loads(json.dumps(value, default=lambda obj: getattr(obj, "__dict__", str(obj))))


def _document_payload(path: Path) -> dict[str, str]:
    mime_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    data_url = f"data:{mime_type};base64,{encoded}"
    image_suffixes = {".png", ".jpg", ".jpeg", ".webp", ".avif", ".bmp", ".tif", ".tiff"}
    if path.suffix.lower() in image_suffixes:
        return {"type": "image_url", "image_url": data_url}
    return {"type": "document_url", "document_url": data_url}


def run_mistral_ocr(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    client = _get_mistral_client()
    model = os.getenv("MISTRAL_OCR_MODEL", "mistral-ocr-latest")
    response = client.ocr.process(
        model=model,
        document=_document_payload(path),
        include_image_base64=False,
    )
    return _to_dict(response)


def pages_from_ocr_response(response: dict[str, Any]) -> list[dict[str, Any]]:
    pages: list[dict[str, Any]] = []
    for index, page in enumerate(response.get("pages", []) or [], start=1):
        if not isinstance(page, dict):
            continue
        page_index = page.get("index")
        page_number = int(page_index) + 1 if isinstance(page_index, int) else index
        text = str(page.get("markdown") or "").strip()
        if text:
            pages.append({"page": page_number, "text": text})
    return pages
