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
AT6.1 - Cross-Interface Admin/Security Boundaries (RULES-aligned)

Validates:
- Non-admin API keys cannot access admin-only API endpoints
- MCP/A2A do not expose arbitrary API path proxying (no privilege escalation)
- Non-admin user can still use allowed functionality via MCP/A2A
"""

from __future__ import annotations

import json
import uuid

import httpx
import pytest
import pytest_asyncio

from tests.application.AT2_SHARED_WEB_HELPER import login_webui_json, logout_webui
from tests.application.AT3_SHARED_MCP_HELPER import McpSession, mcp_jsonrpc, assert_does_not_leak_value
from tests.application.AT4_SHARED_A2A_HELPER import A2ASession, a2a_send_recv
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.mcp, pytest.mark.slow]



@pytest_asyncio.fixture
async def mcp_session(mcp_base_url, api_key, mcp_client_api_key_header, test_timeout):
    async with httpx.AsyncClient(timeout=float(test_timeout)) as client:
        yield McpSession(client=client, base_url=mcp_base_url, api_key_header=mcp_client_api_key_header, api_key=api_key)


@pytest_asyncio.fixture
async def a2a_session(a2a_ws_url, api_key, a2a_client_api_key_header):
    yield A2ASession(ws_url=a2a_ws_url, api_key_header=a2a_client_api_key_header, api_key=api_key)
@pytest.mark.AT
@pytest.mark.api
@pytest.mark.webui
@pytest.mark.mcp
@pytest.mark.a2a
@pytest.mark.req("FR-31", "FR-32", "FR-57", "CS-009", "CS-010", "CS-011")


@pytest.mark.asyncio
async def test_non_admin_key_cannot_access_admin_endpoints_and_cannot_escalate_via_proxies(
    api_base_url,
    api_key,
    web_base_url,
    web_username,
    web_password,
    test_timeout,
    mcp_base_url,
    mcp_client_api_key_header,
    a2a_ws_url,
    a2a_client_api_key_header,
):
    timeout_s = float(test_timeout)

    # Create a non-admin user + user-scoped API key via Web UI admin proxy (real user/admin flow)
    admin = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=timeout_s,
    )
    try:
        unique = uuid.uuid4().hex[:8]
        new_username = f"sec_user_{unique}"
        new_password = f"TestUser!{unique}A9"

        r_create = admin.client.post(
            f"{web_base_url}/api/v1/admin/users",
            json={
                "username": new_username,
                "name": f"Security Test User {unique}",
                "email": f"{new_username}@local",
                "password": new_password,
                "is_system_admin": False,
                "groups": ["default"],
            },
            headers={"Content-Type": "application/json"},
        )
        assert r_create.status_code == 200, r_create.text[:300]
        created = r_create.json() or {}
        assert created.get("success") is True
        user = created.get("user") or {}
        user_id = user.get("id")
        assert isinstance(user_id, int)

        r_key = admin.client.post(
            f"{web_base_url}/api/v1/admin/users/{user_id}/api-keys",
            json={"name": "security-test", "groups": ["default"]},
            headers={"Content-Type": "application/json"},
        )
        assert r_key.status_code == 200, r_key.text[:300]
        key_payload = r_key.json() or {}
        assert key_payload.get("success") is True
        key_obj = key_payload.get("api_key") or {}
        user_api_key = str(key_obj.get("key") or "")
        assert user_api_key and len(user_api_key) >= 16
    finally:
        logout_webui(session=admin, web_base_url=web_base_url)
        admin.client.close()

    # Non-admin API key must be blocked from admin endpoints (API direct)
    with httpx.Client(timeout=timeout_s) as client:
        r_admin_users = client.get(f"{api_base_url}/admin/users", headers={"X-API-Key": user_api_key})
        assert r_admin_users.status_code == 403
        assert_does_not_leak_value(r_admin_users.text, api_key, label="system_api_key")
        assert_does_not_leak_value(r_admin_users.text, user_api_key, label="user_api_key")

        r_clear = client.post(f"{api_base_url}/logs/clear?type=api", headers={"X-API-Key": user_api_key})
        assert r_clear.status_code == 403

    # MCP: user key should allow normal tools but cannot access admin (no such tool)
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        non_admin_mcp = McpSession(
            client=client,
            base_url=mcp_base_url,
            api_key_header=mcp_client_api_key_header,
            api_key=user_api_key,
        )

        tools = await mcp_jsonrpc(non_admin_mcp, method="tools/list", req_id=6101)
        assert "error" not in tools

        # Unknown tool name must fail (proves no arbitrary proxying)
        bad = await mcp_jsonrpc(
            non_admin_mcp,
            method="tools/call",
            params={"name": "admin_list_users", "arguments": {}},
            req_id=6102,
        )
        assert bad.get("error", {}).get("code") in (-32601, -32602)

    # A2A: user key should allow normal actions but cannot access admin (unknown action)
    non_admin_a2a = A2ASession(
        ws_url=a2a_ws_url,
        api_key_header=a2a_client_api_key_header,
        api_key=user_api_key,
    )
    ok = await a2a_send_recv(non_admin_a2a, {"action": "list_tables"}, timeout_s=timeout_s)
    assert ok.get("status") == "success"

    bad2 = await a2a_send_recv(non_admin_a2a, {"action": "admin_list_users"}, timeout_s=timeout_s)
    assert bad2.get("status") == "error"
