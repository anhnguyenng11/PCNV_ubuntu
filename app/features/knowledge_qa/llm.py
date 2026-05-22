from __future__ import annotations

import json
import os
from typing import Any

from app.shared.llm_client import (
    get_model_provider,
    get_qwen_api_key,
    get_qwen_base_url,
    get_qwen_model_name,
    is_connection_error,
    load_env_file,
    parse_json_content,
    qwen_connection_error,
    resolve_model_name,
)


PROVIDER_NAMES = {"openai", "gemini", "qwen"}


def _looks_like_model(value: str) -> bool:
    value_lower = value.lower()
    return value_lower.startswith(("gemini-", "gpt-", "qwen"))


def resolve_knowledge_provider_model(
    provider: str | None,
    model: str | None,
) -> tuple[str, str]:
    model_value = (model or "").strip()
    if model_value:
        return get_model_provider(model_value), resolve_model_name(model_value)

    provider_value = (provider or "").strip()
    if provider_value:
        provider_lower = provider_value.lower()
        if provider_lower in PROVIDER_NAMES:
            selected_provider = provider_lower
        elif _looks_like_model(provider_value):
            return get_model_provider(provider_value), resolve_model_name(provider_value)
        else:
            return provider_lower, provider_value
    else:
        selected_provider = os.getenv("KNOWLEDGE_LLM_PROVIDER", "openai").lower()

    if selected_provider == "openai":
        return selected_provider, os.getenv("KNOWLEDGE_OPENAI_MODEL", "gpt-5.4-mini")
    if selected_provider == "gemini":
        return selected_provider, os.getenv("KNOWLEDGE_GEMINI_MODEL", "gemini-3-flash-preview")
    if selected_provider == "qwen":
        return selected_provider, os.getenv("KNOWLEDGE_QWEN_MODEL") or get_qwen_model_name()
    return selected_provider, provider_value


def _call_openai_json(prompt: str, payload: dict[str, Any], model: str) -> dict[str, Any]:
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is not set. Add it to .env before using Knowledge QA.")
    try:
        from langchain_openai import ChatOpenAI
    except ModuleNotFoundError as exc:
        raise RuntimeError("Missing dependency langchain-openai. Run: pip install -r requirements.txt") from exc

    llm = ChatOpenAI(
        model=model,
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
    content = response.content or "{}"
    result = parse_json_content(content)
    if not isinstance(result, dict):
        raise ValueError("Knowledge QA LLM returned a non-object JSON response.")
    return result


def _call_gemini_json(prompt: str, payload: dict[str, Any], model: str) -> dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set. Add it to .env before using Gemini for Knowledge QA.")
    try:
        from google import genai
        from google.genai import types
    except ModuleNotFoundError as exc:
        raise RuntimeError("Missing dependency google-genai. Run: pip install -r requirements.txt") from exc

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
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
    if not isinstance(result, dict):
        raise ValueError("Knowledge QA LLM returned a non-object JSON response.")
    return result


def _call_qwen_json(prompt: str, payload: dict[str, Any], model: str) -> dict[str, Any]:
    api_key = get_qwen_api_key()
    base_url = get_qwen_base_url()
    if not api_key:
        raise RuntimeError("QWEN3_API_KEY is not set. Add it to .env before using Qwen for Knowledge QA.")
    if not base_url:
        raise RuntimeError("QWEN3_BASE_URL is not set. Add it to .env before using Qwen for Knowledge QA.")
    try:
        from langchain_openai import ChatOpenAI
    except ModuleNotFoundError as exc:
        raise RuntimeError("Missing dependency langchain-openai. Run: pip install -r requirements.txt") from exc

    llm = ChatOpenAI(
        model=model,
        api_key=api_key,
        base_url=base_url,
        temperature=0,
        model_kwargs={"response_format": {"type": "json_object"}},
    )
    response = llm.invoke(
        [
            ("system", prompt),
            ("human", json.dumps(payload, ensure_ascii=False, indent=2)),
        ]
    )
    content = response.content or "{}"
    result = parse_json_content(content)
    if not isinstance(result, dict):
        raise ValueError("Knowledge QA LLM returned a non-object JSON response.")
    return result


def call_knowledge_json_model(
    prompt: str,
    payload: dict[str, Any],
    model: str | None = None,
    provider: str | None = None,
) -> dict[str, Any]:
    load_env_file()
    selected_provider, selected_model = resolve_knowledge_provider_model(provider, model)
    if selected_provider == "gemini":
        return _call_gemini_json(prompt, payload, selected_model)
    if selected_provider == "qwen":
        return _call_qwen_json(prompt, payload, selected_model)
    if selected_provider != "openai":
        raise RuntimeError(f"Knowledge QA provider is not implemented: {selected_provider}")
    return _call_openai_json(prompt, payload, selected_model)
