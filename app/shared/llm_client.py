from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

def load_env_file(path: str = ".env") -> None:
    env_path = Path(path)
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def get_model_name() -> str:
    return os.getenv("OPENAI_MODEL", "gpt-5.4-mini")


def get_gemini_model_name() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-3-flash-preview")


def get_qwen_model_name() -> str:
    return os.getenv("QWEN3_MODEL") or os.getenv("QWEN_MODEL", "qwen3-32b")


def get_qwen_base_url() -> str:
    return os.getenv("QWEN3_BASE_URL") or os.getenv("QWEN_BASE_URL", "")


def get_qwen_api_key() -> str:
    return os.getenv("QWEN3_API_KEY") or os.getenv("QWEN_API_KEY", "")


def qwen_endpoint_label(base_url: str) -> str:
    parsed = urlparse(base_url)
    if not parsed.hostname:
        return base_url or "<empty>"
    port = parsed.port
    if port is None:
        port = 443 if parsed.scheme == "https" else 80
    path = parsed.path or "/"
    return f"{parsed.scheme or 'http'}://{parsed.hostname}:{port}{path}"


def is_connection_error(exc: BaseException) -> bool:
    current: BaseException | None = exc
    seen: set[int] = set()
    while current and id(current) not in seen:
        seen.add(id(current))
        name = type(current).__name__.lower()
        message = str(current).lower()
        if (
            "connectionerror" in name
            or "connecterror" in name
            or "connection refused" in message
            or "connection error" in message
        ):
            return True
        current = current.__cause__ or current.__context__
    return False


def qwen_connection_error(base_url: str) -> RuntimeError:
    return RuntimeError(
        "Cannot connect to Qwen3 endpoint "
        f"{qwen_endpoint_label(base_url)}. "
        "Check QWEN3_BASE_URL in .env, make sure the OpenAI-compatible Qwen server is running, "
        "and verify the host/port is reachable from this machine."
    )


def get_model_provider(model_or_provider: str) -> str:
    model_lower = model_or_provider.strip().lower()
    if model_lower in {"openai", "gemini", "qwen"}:
        return model_lower
    if model_lower.startswith("gemini-"):
        return "gemini"
    if model_lower.startswith("qwen"):
        return "qwen"
    return "openai"


def resolve_model_name(model_or_provider: str | None = None) -> str:
    if not model_or_provider:
        return get_model_name()

    model_name = model_or_provider.strip()
    provider = get_model_provider(model_or_provider)
    if model_name.lower() == "openai":
        return get_model_name()
    if model_name.lower() == "gemini":
        return get_gemini_model_name()
    if model_name.lower() == "qwen":
        return get_qwen_model_name()
    return model_name


def get_llm(model: str | None = None):
    load_env_file()
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is not set. Add it to .env before running the workflow.")

    try:
        from langchain_openai import ChatOpenAI
    except ModuleNotFoundError as exc:
        raise RuntimeError("Missing dependency. Run: pip install -r requirements.txt") from exc

    return ChatOpenAI(
        model=model or get_model_name(),
        temperature=0,
        model_kwargs={"response_format": {"type": "json_object"}},
    )


def call_gemini_json_model(prompt: str, payload: dict[str, Any], model: str) -> dict[str, Any]:
    load_env_file()
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set. Add it to .env before running Gemini.")

    try:
        from google import genai
        from google.genai import types
    except ModuleNotFoundError as exc:
        raise RuntimeError("Missing dependency. Run: pip install -r requirements.txt") from exc

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model or get_gemini_model_name(),
        contents=(
            f"{prompt}\n\n"
            "Return only one valid JSON object.\n\n"
            f"{json.dumps(payload, ensure_ascii=False, indent=2)}"
        ),
        config=types.GenerateContentConfig(
            temperature=0,
            response_mime_type="application/json",
        ),
    )
    result = parse_json_content(response.text)
    return coerce_json_object(result, payload)


def call_qwen_json_model(prompt: str, payload: dict[str, Any], model: str) -> dict[str, Any]:
    load_env_file()
    api_key = get_qwen_api_key()
    base_url = get_qwen_base_url()
    if not api_key:
        raise RuntimeError("QWEN3_API_KEY is not set. Add it to .env before running Qwen.")
    if not base_url:
        raise RuntimeError("QWEN3_BASE_URL is not set. Add it to .env before running Qwen.")

    try:
        from langchain_openai import ChatOpenAI
    except ModuleNotFoundError as exc:
        raise RuntimeError("Missing dependency. Run: pip install -r requirements.txt") from exc

    llm = ChatOpenAI(
        model=model or get_qwen_model_name(),
        api_key=api_key,
        base_url=base_url,
        temperature=0,
        model_kwargs={"response_format": {"type": "json_object"}},
    )
    try:
        response = llm.invoke(
            [
                ("system", prompt),
                ("human", json.dumps(payload, ensure_ascii=False, indent=2)),
            ]
        )
    except Exception as exc:
        if is_connection_error(exc):
            raise qwen_connection_error(base_url) from exc
        raise
    result = parse_json_content(response.content)
    return coerce_json_object(result, payload)


def parse_json_content(content: Any) -> Any:
    if isinstance(content, dict):
        return content

    if isinstance(content, list):
        text = "".join(str(item.get("text", item)) if isinstance(item, dict) else str(item) for item in content)
    else:
        text = str(content)

    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start : end + 1])
        raise


def coerce_json_object(result: Any, payload: dict[str, Any]) -> dict[str, Any]:
    if isinstance(result, dict):
        return result

    if isinstance(result, list):
        if "document_text" in payload:
            return {"document_summary": "", "tasks": result}
        if "people_in_department" in payload:
            return {"subtasks": result}
        if "department_profiles" in payload and len(result) == 1 and isinstance(result[0], dict):
            return result[0]

    raise ValueError(f"Model returned {type(result).__name__}, expected JSON object.")


def call_json_model(prompt: str, payload: dict[str, Any], model: str | None = None) -> dict[str, Any]:
    provider = get_model_provider(model or "openai")
    selected_model = resolve_model_name(model)
    if provider == "gemini":
        return call_gemini_json_model(prompt, payload, selected_model)
    if provider == "qwen":
        return call_qwen_json_model(prompt, payload, selected_model)

    llm = get_llm(selected_model)
    response = llm.invoke(
        [
            ("system", prompt),
            ("human", json.dumps(payload, ensure_ascii=False, indent=2)),
        ]
    )
    result = parse_json_content(response.content)
    return coerce_json_object(result, payload)
