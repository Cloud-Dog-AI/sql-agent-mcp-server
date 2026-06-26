#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from cloud_dog_llm.domain.errors import InvalidRequestError, ProviderUnavailableError, TimeoutError
from cloud_dog_llm.domain.enums import EventType
from cloud_dog_llm.domain.models import LLMEvent, LLMResponse

from src.config.config_manager import ConfigManager
from src.llm.llm_service import LLMConnectionError, LLMService, LLMServiceError, LLMTimeoutError, call_llm


pytestmark = [pytest.mark.unit, pytest.mark.db, pytest.mark.llm, pytest.mark.fast, pytest.mark.heavy]


_LLM_ENV_KEYS = [
    "CLOUD_DOG__LLM__MODEL",
    "CLOUD_DOG__LLM__BASE_URL",
    "CLOUD_DOG__LLM__TEMPERATURE",
    "CLOUD_DOG__LLM__TOP_P",
    "CLOUD_DOG__LLM__TOP_K",
    "CLOUD_DOG__LLM__REPEAT_PENALTY",
    "CLOUD_DOG__LLM__SEED",
    "CLOUD_DOG__LLM__MIROSTAT",
    "CLOUD_DOG__LLM__MIROSTAT_TAU",
    "CLOUD_DOG__LLM__MIROSTAT_ETA",
    "CLOUD_DOG__LLM__CONTEXT_WINDOW",
    "CLOUD_DOG__LLM__NUM_CTX",
    "CLOUD_DOG__LLM__MAX_TOKENS",
    "CLOUD_DOG__LLM__NUM_PREDICT",
    "CLOUD_DOG__LLM__IGNORE_TLS",
    "CLOUD_DOG__LLM__THINK",
]


@pytest.fixture(autouse=True)
def _isolate_llm_env(monkeypatch):
    for key in _LLM_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def mock_config():
    return {
        "llm": {
            "provider": "ollama",
            "model": "test-model",
            "base_url": "http://localhost:11434",
            "temperature": 0.0,
            "top_p": 0.9,
            "top_k": 40,
            "repeat_penalty": 1.1,
            "seed": 42,
            "think": False,
            "context_window": 32768,
            "max_tokens": 32768,
            "ignore_tls": False,
        },
        "cache": {"query_responses_folder": tempfile.mkdtemp()},
    }


@pytest.fixture
def llm_service(mock_config):
    service = LLMService(mock_config)
    service._model_load_attempted = True
    service._model_loaded = True
    return service


class _FakeClient:
    def __init__(self, *, response: LLMResponse | None = None, events: list[LLMEvent] | None = None, error=None):
        self.response = response
        self.events = events or []
        self.error = error
        self.last_request = None
        self.last_session = None

    async def chat(self, request, session):
        self.last_request = request
        self.last_session = session
        if self.error is not None:
            raise self.error
        return self.response

    def chat_stream(self, request, session):
        self.last_request = request
        self.last_session = session

        async def _gen():
            if self.error is not None:
                raise self.error
            for event in self.events:
                yield event

        return _gen()


def _runtime_tuple(fake_client, provider="ollama", model="test-model"):
    return fake_client, provider, model
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_llm_service_init(mock_config):
    service = LLMService(mock_config)
    assert service.provider == "ollama"
    assert service.model == "test-model"
    assert service.base_url == "http://localhost:11434"
    assert service.temperature == 0.0
    assert service.context_window == 32768
    assert service.max_tokens == 32768
    assert service.ignore_tls is False
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_llm_service_missing_model():
    config = {
        "llm": {"provider": "ollama", "base_url": "http://localhost:11434"},
        "cache": {"query_responses_folder": tempfile.mkdtemp()},
    }
    with pytest.raises(ValueError, match="model not configured"):
        LLMService(config)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_llm_service_missing_base_url():
    config = {
        "llm": {"provider": "ollama", "model": "test-model"},
        "cache": {"query_responses_folder": tempfile.mkdtemp()},
    }
    with pytest.raises(ValueError, match="base_url not configured"):
        LLMService(config)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_call_llm_success_logs_and_builds_request(llm_service):
    fake = _FakeClient(
        response=LLMResponse(
            request_id="req-1",
            provider_id="ollama",
            model_id="test-model",
            content="This is a test response",
        )
    )

    with patch("src.llm.llm_service.create_runtime_client", return_value=_runtime_tuple(fake)):
        result = llm_service.call_llm(
            prompt="Test prompt",
            system_prompt="You are a helpful assistant",
            timeout=60,
        )

    assert result == "This is a test response"
    assert fake.last_request.model == "test-model"
    assert [m.role for m in fake.last_request.messages] == ["system", "user"]
    assert fake.last_request.messages[0].content == "You are a helpful assistant"
    assert fake.last_request.messages[1].content == "Test prompt"
    assert fake.last_request.params["num_ctx"] == 32768
    assert fake.last_request.params["num_predict"] == 32768
    assert fake.last_request.params["top_p"] == 0.9
    assert fake.last_request.params["top_k"] == 40
    assert fake.last_request.params["repeat_penalty"] == 1.1
    assert fake.last_request.params["seed"] == 42
    assert fake.last_request.params["think"] is False

    log_files = list(Path(llm_service.query_responses_folder).glob("LLM-*.json"))
    assert log_files
    with open(log_files[0], "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    assert payload["request"]["prompt"] == "Test prompt"
    assert payload["request"]["system_prompt"] == "You are a helpful assistant"
    assert payload["response"]["text"] == "This is a test response"
    assert payload["status"] == "success"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_call_llm_provider_errors_are_mapped(llm_service):
    with patch(
        "src.llm.llm_service.create_runtime_client",
        return_value=_runtime_tuple(_FakeClient(error=TimeoutError("timed out"))),
    ):
        with pytest.raises(LLMTimeoutError, match="timed out"):
            llm_service.call_llm(prompt="Test", timeout=60)

    with patch(
        "src.llm.llm_service.create_runtime_client",
        return_value=_runtime_tuple(_FakeClient(error=ProviderUnavailableError("down"))),
    ):
        with pytest.raises(LLMConnectionError, match="down"):
            llm_service.call_llm(prompt="Test", timeout=60)

    with patch(
        "src.llm.llm_service.create_runtime_client",
        return_value=_runtime_tuple(_FakeClient(error=InvalidRequestError("bad request"))),
    ):
        with pytest.raises(LLMServiceError, match="bad request"):
            llm_service.call_llm(prompt="Test", timeout=60)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_query_logging_error(llm_service):
    with patch(
        "src.llm.llm_service.create_runtime_client",
        return_value=_runtime_tuple(_FakeClient(error=ProviderUnavailableError("Connection refused"))),
    ):
        with pytest.raises(LLMConnectionError):
            llm_service.call_llm(prompt="Test prompt", timeout=60)

    log_files = list(Path(llm_service.query_responses_folder).glob("LLM-*.json"))
    assert log_files
    with open(log_files[0], "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    assert payload["status"] == "error"
    assert "Connection refused" in payload["error"]
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_per_call_overrides_are_forwarded(llm_service):
    fake = _FakeClient(
        response=LLMResponse(request_id="req-2", provider_id="ollama", model_id="other", content="ok")
    )

    with patch("src.llm.llm_service.create_runtime_client", return_value=_runtime_tuple(fake, "ollama", "other")):
        llm_service.format = "json"
        llm_service.call_llm(
            prompt="Test",
            timeout=60,
            temperature=0.7,
            num_predict=128,
            num_ctx=2048,
            top_p=0.5,
            model="different-model",
            think=True,
            format="text",
        )

    assert fake.last_request.model == "other"
    assert fake.last_request.temperature == 0.7
    assert fake.last_request.params["num_predict"] == 128
    assert fake.last_request.params["num_ctx"] == 2048
    assert fake.last_request.params["top_p"] == 0.5
    assert fake.last_request.params["think"] is True
    assert fake.last_request.params["format"] == "text"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


@patch("src.llm.llm_service.LLMService._ensure_model_loaded", return_value=True)
def test_convenience_function(_mock_loaded, mock_config):
    fake = _FakeClient(
        response=LLMResponse(
            request_id="req-3",
            provider_id="ollama",
            model_id="test-model",
            content="Test response",
        )
    )

    with patch("src.llm.llm_service.create_runtime_client", return_value=_runtime_tuple(fake)):
        result = call_llm(
            prompt="Test prompt",
            config=mock_config,
            system_prompt="System prompt",
            timeout=60,
        )

    assert result == "Test response"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_env_variable_override(tmp_path, monkeypatch):
    query_responses_dir = tmp_path / "query_responses"
    defaults_yaml = tmp_path / "defaults.yaml"
    config_yaml = tmp_path / "config.yaml"
    env_file = tmp_path / "override.env"
    defaults_yaml.write_text(
        "\n".join(
            [
                "llm:",
                "  provider: ollama",
                "  model: default-model",
                "  base_url: http://default-url:11434",
                "  temperature: 0.0",
                "cache:",
                f"  query_responses_folder: {query_responses_dir}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    config_yaml.write_text("{}\n", encoding="utf-8")
    env_file.write_text(
        "\n".join(
            [
                "CLOUD_DOG__LLM__MODEL=env-model",
                "CLOUD_DOG__LLM__BASE_URL=http://env-url:11434",
                "CLOUD_DOG__LLM__TEMPERATURE=0.5",
                "",
            ]
        ),
        encoding="utf-8",
    )

    monkeypatch.chdir(tmp_path)
    config = ConfigManager(config_file=str(config_yaml), env_file=str(env_file))
    service = LLMService(config)
    assert service.model == "env-model"
    assert service.base_url == "http://env-url:11434"
    assert service.temperature == 0.5
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_streaming_returns_chunks_and_logs(llm_service):
    events = [
        LLMEvent(type=EventType.RESPONSE_STARTED, request_id="req-4", provider_id="ollama", model_id="test-model"),
        LLMEvent(type=EventType.DELTA_TEXT, request_id="req-4", provider_id="ollama", model_id="test-model", text="hello"),
        LLMEvent(type=EventType.DELTA_TEXT, request_id="req-4", provider_id="ollama", model_id="test-model", text=" world"),
        LLMEvent(type=EventType.RESPONSE_COMPLETED, request_id="req-4", provider_id="ollama", model_id="test-model"),
    ]
    fake = _FakeClient(events=events)

    with patch("src.llm.llm_service.create_runtime_client", return_value=_runtime_tuple(fake)):
        chunks = list(
            llm_service.call_llm(
                prompt="Stream prompt",
                system_prompt="System stream",
                timeout=60,
                stream=True,
                format="json",
            )
        )

    assert "".join(chunks) == "hello world"
    assert fake.last_request.params["format"] == "json"

    log_files = sorted(Path(llm_service.query_responses_folder).glob("LLM-*.json"))
    assert log_files
    with open(log_files[-1], "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    assert payload["request"]["prompt"] == "Stream prompt"
    assert payload["request"]["system_prompt"] == "System stream"
    assert payload["response"]["text"] == "hello world"
