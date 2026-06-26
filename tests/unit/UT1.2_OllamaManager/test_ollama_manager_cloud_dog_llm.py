#!/usr/bin/env python3
# Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from src.llm.ollama_manager import OllamaManager
import pytest
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_check_connection_uses_adapter_health(monkeypatch):
    manager = OllamaManager(base_url="http://ollama.local")
    fake_adapter = SimpleNamespace(health=MagicMock(return_value="HEALTH_CORO"))

    monkeypatch.setattr(manager, "_adapter", lambda **kwargs: fake_adapter)
    monkeypatch.setattr("src.llm.ollama_manager.run_coro_sync", lambda coro: coro == "HEALTH_CORO")

    assert manager.check_connection() is True
    fake_adapter.health.assert_called_once_with()
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_list_models_reads_tags_response(monkeypatch):
    manager = OllamaManager(base_url="http://ollama.local")
    monkeypatch.setattr(
        manager,
        "_request_json",
        lambda endpoint, **kwargs: {"models": [{"name": "qwen3:14b"}, {"name": "llama3:8b"}]}
        if endpoint == "/api/tags"
        else None,
    )

    assert manager.list_models() == ["qwen3:14b", "llama3:8b"]
    assert manager.model_exists("qwen3:14b") is True
    assert manager.model_exists("missing:model") is False
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_pull_model_stream_path_uses_stream_json_lines(monkeypatch):
    manager = OllamaManager(base_url="http://ollama.local")
    stream_mock = MagicMock(return_value=True)
    monkeypatch.setattr(manager, "_stream_json_lines", stream_mock)

    assert manager.pull_model("qwen3:14b", stream=True, max_wait=123) is True
    stream_mock.assert_called_once_with(
        "/api/pull",
        json_data={"name": "qwen3:14b", "stream": True},
        timeout=123.0,
    )
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_test_model_inference_uses_adapter_invoke(monkeypatch):
    manager = OllamaManager(base_url="http://ollama.local")
    captured = {}

    class FakeAdapter:
        def invoke(self, request):
            captured["request"] = request
            return "INVOKE_CORO"

    monkeypatch.setattr(manager, "_adapter", lambda **kwargs: FakeAdapter())
    monkeypatch.setattr(
        "src.llm.ollama_manager.run_coro_sync",
        lambda coro: SimpleNamespace(content="OK")
        if coro == "INVOKE_CORO"
        else None,
    )

    assert manager.test_model_inference("qwen3:14b", test_prompt="Say OK", timeout=45) is True
    request = captured["request"]
    assert request.model == "qwen3:14b"
    assert request.messages[0].content == "Say OK"
    assert request.params["think"] is False
