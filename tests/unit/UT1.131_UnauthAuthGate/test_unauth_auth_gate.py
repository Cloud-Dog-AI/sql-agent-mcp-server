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
UT1.131 — Unauthenticated auth-gate (negative-auth) regression guard.

W28A-889-B estate unauth auth-gate hardening. The missing NEGATIVE-auth test for
the unauthenticated front door (the index-retriever WebApiProxy admin-key
injection class, W28A-734-R2).

sql-agent's web tier resolves identity from the cookie session only:
  - /auth/me (the SPA principal endpoint) -> 401 when there is no session
    (web_server.py _check_auth returns None for an anonymous caller), never a
    populated/admin principal;
  - /web/api/{path} is guarded by Depends(_require_auth) -> 401 for an anonymous
    caller, so the web tier never forwards X-Request-User/X-Request-Source=webui
    (the sql-agent config-based-admin path) for an unauthenticated request.

This test fails if either gate is removed.

Related Tasks: W28A-889-B
Related Tests: live preprod proxy-path audit (W28A-889-B evidence)

Recent Changes:
- 2026-06-09: W28A-889-B — initial negative-auth regression guard.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from src.servers.web.web_server import WebServer

pytestmark = [pytest.mark.unit, pytest.mark.security, pytest.mark.fast]

PRINCIPAL_PATH = "/auth/me"
PROTECTED_DATA_PATH = "/web/api/admin/users"


def _build_client(tmp_path) -> TestClient:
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
        "web_server.tls": False,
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
    # raise_server_exceptions=False so a downstream proxy/backend error surfaces as
    # a response code rather than a test exception — we assert on the gate, and the
    # anon path never reaches the (absent) API backend anyway.
    return TestClient(server.app, raise_server_exceptions=False)
@pytest.mark.UT
@pytest.mark.req("CS-016")  # W28C-1711-R3.5 binding
@pytest.mark.req("CS-012")  # W28C-1711-R3.5 binding
@pytest.mark.req("CS-011")  # W28C-1711-R3.5 binding
@pytest.mark.req("CS-010")  # W28C-1711-R3.5 binding
@pytest.mark.req("CS-009")  # W28C-1711-R3.5 binding
@pytest.mark.req("CS-008")  # W28C-1711-R3.5 binding
@pytest.mark.req("CS-007")  # W28C-1711-R3.5 binding
@pytest.mark.req("CS-006")  # W28C-1711-R3.5 binding
@pytest.mark.req("CS-005")  # W28C-1711-R3.5 binding
@pytest.mark.req("CS-004")  # W28C-1711-R3.5 binding
@pytest.mark.req("CS-003")  # W28C-1711-R3.5 binding
@pytest.mark.req("CS-002")  # W28C-1711-R3.5 binding
@pytest.mark.req("CS-001")  # W28C-1711-R3.5 binding
@pytest.mark.mcp
@pytest.mark.req("FR-093")


def test_unauth_principal_denied_never_admin(tmp_path) -> None:
    client = _build_client(tmp_path)
    resp = client.get(PRINCIPAL_PATH)
    assert resp.status_code == 401, f"anon {PRINCIPAL_PATH} must be 401, got {resp.status_code}: {resp.text[:200]}"
    raw = resp.text
    assert '"roles"' not in raw and '"permissions"' not in raw, raw
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-093")


def test_unauth_protected_data_denied(tmp_path) -> None:
    client = _build_client(tmp_path)
    resp = client.get(PROTECTED_DATA_PATH)
    # Must be denied (401/403) — never 200 with a populated/admin payload.
    assert resp.status_code in (401, 403), (
        f"anon {PROTECTED_DATA_PATH} must be denied; got {resp.status_code}: {resp.text[:200]}"
    )
    assert '"users"' not in resp.text, f"anon must not receive a user list: {resp.text[:200]}"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-093")


def test_forged_session_cookie_does_not_bypass(tmp_path) -> None:
    client = _build_client(tmp_path)
    client.cookies.set("idam_session_id", "forged-not-a-real-session-id")
    resp = client.get(PRINCIPAL_PATH)
    assert resp.status_code == 401, f"forged cookie must not authenticate: {resp.status_code} {resp.text[:200]}"
    data_resp = client.get(PROTECTED_DATA_PATH)
    assert data_resp.status_code in (401, 403), data_resp.text
