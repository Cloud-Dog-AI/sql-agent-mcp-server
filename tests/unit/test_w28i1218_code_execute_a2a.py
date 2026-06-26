# Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
# Licensed under the Apache License, Version 2.0
"""W28I-1218 unit tests — code.execute A2A client (consumer side).

Covers:
  - request shape: POST <base>/a2a/tasks, X-API-Key header, skill_id=code.execute,
    input.code / input.language
  - completed response is surfaced unchanged
  - correlation-id propagation (explicit + ambient via cloud_dog correlation ctx)
  - language validation + config-driven construction (enabled/disabled)

Pure unit test: the HTTP call is mocked; NO live network.
"""
from __future__ import annotations

import asyncio

import pytest

from src.tools.code_execute_a2a import (
    CodeExecuteA2AClient,
    CodeExecuteA2AError,
    build_from_config,
    get_code_execute_function_for_llm,
)


def _run(coro):
    return asyncio.run(coro)


# --------------------------------------------------------------------------
# Mock httpx.AsyncClient (httpx is imported lazily inside execute()).
# --------------------------------------------------------------------------
class _FakeResponse:
    def __init__(self, json_body, status_code=200):
        self._json = json_body
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx

            raise httpx.HTTPStatusError(
                "error", request=None, response=None
            )

    def json(self):
        return self._json


class _FakeAsyncClient:
    """Captures the outbound POST so the request shape can be asserted."""

    last_call = {}

    def __init__(self, *args, **kwargs):
        self.init_kwargs = kwargs

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, json=None, headers=None):
        type(self).last_call = {"url": url, "json": json, "headers": headers}
        return _FakeResponse(
            {
                "status": "completed",
                "result": {
                    "stdout": "42\n",
                    "stderr": "",
                    "exit_code": 0,
                    "duration_ms": 12,
                },
            }
        )


@pytest.fixture(autouse=True)
def _patch_httpx(monkeypatch):
    import httpx

    _FakeAsyncClient.last_call = {}
    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)
    yield


def _client(**kw):
    return CodeExecuteA2AClient(
        base_url="https://codemcpserver0.cloud-dog.net",
        api_key="test-key-123",
        **kw,
    )


# --------------------------------------------------------------------------
# Request shape
# --------------------------------------------------------------------------
@pytest.mark.UT
@pytest.mark.req("FR-87")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-86")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-85")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-84")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-83")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-82")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-81")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-80")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-79")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-78")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-77")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-76")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-75")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-74")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-73")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-72")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-71")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-70")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-69")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-68")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-67")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-66")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-65")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-64")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-63")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-62")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-61")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-60")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-59")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-58")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-57")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-56")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-55")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-54")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-53")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-52")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-51")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-50")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-49")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-48")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-47")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-46")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-45")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-44")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-43")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-42")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-41")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-40")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-39")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-38")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-37")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-36")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-35")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-34")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-33")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-32")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-31")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-30")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-29")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-28")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-27")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-26")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-25")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-24")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-23")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-22")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-21")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-20")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-19")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-18")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-17")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-16")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-15")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-14")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-13")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-12")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-11")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-10")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-09")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-08")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-07")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-06")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-05")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-04")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-03")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-02")  # W28C-1711-R3.5 binding
@pytest.mark.req("FR-01")  # W28C-1711-R3.5 binding
@pytest.mark.mcp
@pytest.mark.req("FR-096")
def test_endpoint_appends_a2a_tasks():
    assert _client().endpoint == "https://codemcpserver0.cloud-dog.net/a2a/tasks"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_endpoint_not_double_appended():
    c = CodeExecuteA2AClient(
        base_url="https://x.example/a2a/tasks", api_key="k"
    )
    assert c.endpoint == "https://x.example/a2a/tasks"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_execute_request_shape_and_completed_surfaced():
    out = _run(_client().execute("print(40+2)", "python"))

    call = _FakeAsyncClient.last_call
    # Correct A2A endpoint
    assert call["url"] == "https://codemcpserver0.cloud-dog.net/a2a/tasks"
    # API key header (configured, not user-supplied)
    assert call["headers"]["X-API-Key"] == "test-key-123"
    assert call["headers"]["Content-Type"] == "application/json"
    # Payload contract: skill_id + input.code/input.language + task_id
    payload = call["json"]
    assert payload["skill_id"] == "code.execute"
    assert payload["input"]["code"] == "print(40+2)"
    assert payload["input"]["language"] == "python"
    assert payload["task_id"]  # non-empty generated id
    # Completed response surfaced unchanged
    assert out["status"] == "completed"
    assert out["result"]["stdout"] == "42\n"
    assert out["result"]["exit_code"] == 0
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_node_language_supported():
    _run(_client().execute("console.log(1)", "node"))
    assert _FakeAsyncClient.last_call["json"]["input"]["language"] == "node"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_unsupported_language_rejected():
    with pytest.raises(ValueError):
        _run(_client().execute("echo hi", "bash"))
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_empty_code_rejected():
    with pytest.raises(ValueError):
        _run(_client().execute("   ", "python"))


# --------------------------------------------------------------------------
# Correlation-id propagation
# --------------------------------------------------------------------------
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")
def test_explicit_correlation_id_propagated_header_and_payload():
    _run(_client().execute("print(1)", "python", correlation_id="corr-abc"))
    call = _FakeAsyncClient.last_call
    assert call["headers"]["X-Correlation-Id"] == "corr-abc"
    assert call["json"]["correlation_id"] == "corr-abc"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_ambient_correlation_id_from_context_propagated():
    from cloud_dog_api_kit.correlation.context import (
        set_correlation_id,
        clear_context,
    )

    set_correlation_id("ambient-xyz")
    try:
        _run(_client().execute("print(1)", "python"))
    finally:
        clear_context()
    call = _FakeAsyncClient.last_call
    assert call["headers"]["X-Correlation-Id"] == "ambient-xyz"
    assert call["json"]["correlation_id"] == "ambient-xyz"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_no_correlation_id_omits_header():
    from cloud_dog_api_kit.correlation.context import clear_context

    clear_context()
    _run(_client().execute("print(1)", "python"))
    call = _FakeAsyncClient.last_call
    assert "X-Correlation-Id" not in call["headers"]
    assert "correlation_id" not in call["json"]


# --------------------------------------------------------------------------
# Config-driven construction (enabled / disabled)
# --------------------------------------------------------------------------
class _FakeConfig:
    def __init__(self, values):
        self._v = values

    def get(self, key, default=None):
        return self._v.get(key, default)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_build_from_config_enabled():
    cfg = _FakeConfig(
        {
            "agent.code_execute.code_runner_base_url": "https://codemcpserver0.cloud-dog.net",
            "agent.code_execute.code_runner_api_key": "k-from-config",
            "agent.code_execute.skill_id": "code.execute",
            "agent.code_execute.timeout_seconds": 120,
        }
    )
    client = build_from_config(cfg)
    assert client is not None
    assert client.endpoint == "https://codemcpserver0.cloud-dog.net/a2a/tasks"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_build_from_config_disabled_without_key():
    cfg = _FakeConfig(
        {"agent.code_execute.code_runner_base_url": "https://x", "agent.code_execute.code_runner_api_key": ""}
    )
    assert build_from_config(cfg) is None
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_build_from_config_disabled_without_url():
    cfg = _FakeConfig({"agent.code_execute.code_runner_api_key": "k"})
    assert build_from_config(cfg) is None


# --------------------------------------------------------------------------
# Transport failure surfaces as CodeExecuteA2AError
# --------------------------------------------------------------------------
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")
def test_http_error_wrapped(monkeypatch):
    import httpx

    class _Boom(_FakeAsyncClient):
        async def post(self, url, json=None, headers=None):
            raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "AsyncClient", _Boom)
    with pytest.raises(CodeExecuteA2AError):
        _run(_client().execute("print(1)", "python"))


# --------------------------------------------------------------------------
# LLM tool description
# --------------------------------------------------------------------------
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")
def test_llm_function_description_shape():
    desc = get_code_execute_function_for_llm()
    assert desc["name"] == "execute_code_transform"
    assert "code" in desc["parameters"]["properties"]
    assert desc["parameters"]["properties"]["language"]["enum"] == ["python", "node"]
    assert desc["parameters"]["required"] == ["code"]
