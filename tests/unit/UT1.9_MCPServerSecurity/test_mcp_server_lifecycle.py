from __future__ import annotations

import io
import sys

import httpx
import pytest


pytestmark = [pytest.mark.unit, pytest.mark.fast, pytest.mark.mcp]


class _FakeAsyncClient:
    instances: list["_FakeAsyncClient"] = []

    def __init__(self, *args, **kwargs) -> None:
        self.args = args
        self.kwargs = kwargs
        self.close_calls = 0
        _FakeAsyncClient.instances.append(self)

    async def aclose(self) -> None:
        self.close_calls += 1


def _config() -> dict[str, object]:
    return {
        "mcp_server.api_base_url": "https://api.example.invalid",
        "mcp_server.api_key": "unit-test-api-key",
        "mcp_server.request_timeout": 1,
        "mcp_server.proxy_verify_tls": True,
    }


def _install_fake_client(monkeypatch: pytest.MonkeyPatch) -> None:
    _FakeAsyncClient.instances.clear()
    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_stdio_start_closes_proxy_client_when_input_reaches_eof(monkeypatch: pytest.MonkeyPatch) -> None:
    from src.servers.mcp.mcp_server import MCPServer

    _install_fake_client(monkeypatch)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))

    server = MCPServer(_config())
    server.start()

    assert len(_FakeAsyncClient.instances) == 1
    assert _FakeAsyncClient.instances[0].close_calls == 1
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_mcp_server_close_is_idempotent(monkeypatch: pytest.MonkeyPatch) -> None:
    from src.servers.mcp.mcp_server import MCPServer

    _install_fake_client(monkeypatch)

    server = MCPServer(_config())
    server.close()
    server.close()

    assert len(_FakeAsyncClient.instances) == 1
    assert _FakeAsyncClient.instances[0].close_calls == 1
