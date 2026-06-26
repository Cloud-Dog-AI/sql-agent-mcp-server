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

"""
UT1.8 - WebServer config-driven security (RULES-aligned)

Ensures the Web Server:
- Uses config-driven CORS allow-list (no hardcoded origins)
- Sets secure session cookies when TLS is enabled
"""

import asyncio
import logging
from types import SimpleNamespace

from cloud_dog_api_kit.correlation.context import set_correlation_id, set_request_id
from fastapi.testclient import TestClient
from src.servers.web.web_server import WebServer
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.mcp, pytest.mark.fast]



def _middleware_options(app, middleware_cls_name: str) -> list[dict]:
    opts = []
    for m in app.user_middleware:
        if getattr(m.cls, "__name__", "") == middleware_cls_name:
            # Starlette Middleware stores kwargs as either `.options` or `.kwargs` depending on version
            mw_opts = getattr(m, "options", None)
            if mw_opts is None:
                mw_opts = getattr(m, "kwargs", None)
            opts.append(mw_opts or {})
    return opts
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_web_server_uses_configured_cors_and_secure_cookies_when_tls_enabled(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    cfg = {
        "app.cachefolder": str(cache_dir),
        "db.server_db_uri": f"sqlite3://{tmp_path / 'server.db'}",
        "web_server.port": 18080,
        "web_server.username": "admin",
        "web_server.password": "StrongPass!234A",
        "web_server.session_timeout": 60,
        "web_server.session_max_age": 60,
        "web_server.tls": True,
        "web_server.cors_origins": ["https://example.test"],
        "api_server.api_key": "sk_test_unit_only",
        "web_server.api_base_url": "http://localhost:18083",
        "web_server.a2a_proxy_url": "ws://localhost:18082",
        "web_server.a2a_proxy_verify_tls": False,
        "web_server.mcp_proxy_url": "http://localhost:18081",
        "web_server.mcp_proxy_verify_tls": False,
        "web_server.mcp_proxy_timeout_seconds": 30,
        "a2a_server.require_client_api_key": False,
        "mcp_server.require_client_api_key": False,
        "log.enable_access_log": False,
    }

    server = WebServer(cfg)

    cors_opts = _middleware_options(server.app, "CORSMiddleware")
    assert cors_opts, "Expected CORSMiddleware to be installed"
    assert cors_opts[-1].get("allow_origins") == ["https://example.test"]

    sess_opts = _middleware_options(server.app, "SessionMiddleware")
    assert sess_opts, "Expected SessionMiddleware to be installed"
    assert sess_opts[-1].get("https_only") is True


class _CaptureAuditLogger:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def log_security(self, actor, action, target, outcome, **details) -> None:
        self.calls.append(
            {
                "actor": actor,
                "action": action,
                "target": target,
                "outcome": outcome,
                "details": details,
            }
        )


class _CaptureHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def _base_cfg(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return {
        "app.cachefolder": str(cache_dir),
        "db.server_db_uri": f"sqlite3://{tmp_path / 'server.db'}",
        "web_server.port": 18080,
        "web_server.username": "admin",
        "web_server.password": "StrongPass!234A",
        "web_server.session_timeout": 60,
        "web_server.session_max_age": 60,
        "web_server.tls": False,
        "web_server.cors_origins": ["http://example.test"],
        "api_server.api_key": "sk_test_unit_only",
        "web_server.api_base_url": "http://localhost:18083",
        "web_server.a2a_proxy_url": "ws://localhost:18082",
        "web_server.a2a_proxy_verify_tls": False,
        "web_server.mcp_proxy_url": "http://localhost:18081",
        "web_server.mcp_proxy_verify_tls": False,
        "web_server.mcp_proxy_timeout_seconds": 30,
        "a2a_server.require_client_api_key": False,
        "mcp_server.require_client_api_key": False,
        "log.enable_access_log": False,
    }
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_web_login_logout_emit_structured_audit_without_free_form_strings(tmp_path):
    cfg = _base_cfg(tmp_path)
    logger = logging.getLogger(f"ut.web.nist.{tmp_path.name}")
    logger.handlers.clear()
    logger.propagate = False
    logger.setLevel(logging.INFO)
    capture = _CaptureHandler()
    logger.addHandler(capture)

    server = WebServer(cfg, logger=logger)
    audit_capture = _CaptureAuditLogger()
    server.audit_logger = audit_capture

    client = TestClient(server.app)
    login = client.post("/login", json={"username": "admin", "password": "StrongPass!234A"})
    assert login.status_code == 200, login.text
    logout = client.get("/logout", follow_redirects=False)
    assert logout.status_code == 302

    actions = [call["action"] for call in audit_capture.calls]
    assert "login" in actions
    assert "logout" in actions
    for call in audit_capture.calls:
        assert call["outcome"] == "success"
        assert call["target"].id in {"/login", "/logout"}
        assert "client_ip" in call["details"]
        assert "status_code" in call["details"]

    messages = [record.getMessage() for record in capture.records]
    assert "web_access_event" in messages
    banned = ["LOGIN SUCCESS", "LOGIN FAILED", "LOGOUT -", "ACCESS - UserID:"]
    for message in messages:
        for marker in banned:
            assert marker not in message
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_web_proxy_forwards_request_and_correlation_headers(tmp_path, monkeypatch):
    cfg = _base_cfg(tmp_path)
    server = WebServer(cfg)
    captured: dict = {}

    async def _fake_request(method, path, *, json=None, headers=None):
        captured["method"] = method
        captured["path"] = path
        captured["json"] = json
        captured["headers"] = dict(headers or {})
        return SimpleNamespace(
            status_code=200,
            data={},
            headers={"content-type": "application/json"},
            error=None,
        )

    monkeypatch.setattr(server._api_proxy, "request", _fake_request)

    set_request_id("rid-ut-123")
    set_correlation_id("cid-ut-456")
    response = asyncio.run(server._proxy_request("/status", "GET", username="admin"))

    assert response.status_code == 200
    assert captured["method"] == "GET"
    assert captured["path"] == "/status"
    assert captured["headers"]["X-Request-Id"] == "rid-ut-123"
    assert captured["headers"]["X-Correlation-Id"] == "cid-ut-456"
    assert captured["headers"]["X-Request-Source"] == "webui"
    assert captured["headers"]["X-Request-User"] == "admin"
    assert server._api_proxy._api_key_header == "X-API-Key"
    assert server._api_proxy._api_key == "sk_test_unit_only"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_web_server_registers_non_mcp_prefixed_console_routes(tmp_path):
    cfg = _base_cfg(tmp_path)
    server = WebServer(cfg)

    routes = {getattr(route, "path", "") for route in server.app.router.routes}

    assert "/console/mcp" in routes
    assert "/console/a2a" in routes
