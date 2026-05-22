from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from app.features.knowledge_qa.llm import resolve_knowledge_provider_model
from app.shared.llm_client import (
    get_model_provider,
    is_connection_error,
    qwen_endpoint_label,
    resolve_model_name,
)


class ModelSelectionTests(unittest.TestCase):
    def test_qwen_provider_resolves_to_env_model(self) -> None:
        with patch.dict(os.environ, {"QWEN3_MODEL": "qwen3.6-35b"}, clear=False):
            self.assertEqual(get_model_provider("qwen"), "qwen")
            self.assertEqual(resolve_model_name("qwen"), "qwen3.6-35b")

    def test_knowledge_qwen_provider_uses_env_model(self) -> None:
        with patch.dict(os.environ, {"KNOWLEDGE_QWEN_MODEL": "qwen3.6-35b"}, clear=False):
            provider, model = resolve_knowledge_provider_model("qwen", None)
        self.assertEqual(provider, "qwen")
        self.assertEqual(model, "qwen3.6-35b")

    def test_qwen_model_name_still_routes_to_qwen_provider(self) -> None:
        provider, model = resolve_knowledge_provider_model(None, "qwen3.6-35b")
        self.assertEqual(provider, "qwen")
        self.assertEqual(model, "qwen3.6-35b")

    def test_qwen_endpoint_label_includes_effective_port(self) -> None:
        self.assertEqual(
            qwen_endpoint_label("http://example.test:8005/v1"),
            "http://example.test:8005/v1",
        )

    def test_qwen_connection_error_detection_checks_causes(self) -> None:
        exc = RuntimeError("outer")
        exc.__cause__ = ConnectionError("connection refused")
        self.assertTrue(is_connection_error(exc))


if __name__ == "__main__":
    unittest.main()
