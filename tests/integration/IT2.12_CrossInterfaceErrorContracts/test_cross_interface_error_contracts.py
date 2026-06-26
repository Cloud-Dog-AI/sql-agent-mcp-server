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
IT2.12 - Cross-Interface Error/Contract Mapping (RULES-aligned)

Validate error behaviour across interfaces:
- API: HTTP status codes for bad inputs + 404s
- Web proxy: auth gating + status passthrough for API errors
- MCP: JSON-RPC error codes/messages for invalid params and unknown methods
- A2A: structured error responses for invalid actions/params
"""

from __future__ import annotations

import json
import os
import time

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
pytestmark = _w28a_202_existing_pytestmark + [
    pytest.mark.integration,
    pytest.mark.db,
    pytest.mark.mcp,
    pytest.mark.slow,
    pytest.mark.heavy,
]



def _resolve_api_ready_timeout(*, test_timeout: float) -> float:
    override = os.getenv("CLOUD_DOG__TEST__CROSS_INTERFACE__API_READY_TIMEOUT")
    if override:
        try:
            return max(1.0, float(override))
        except ValueError:
            pass
    return max(1.0, float(test_timeout))


def _wait_api_ready(*, api_base_url: str, timeout_s: float):
    start = time.time()
    with httpx.Client(timeout=10.0) as client:
        while True:
            try:
                r = client.get(f"{api_base_url}/health")
                if r.status_code == 200 and bool((r.json() or {}).get("ready")):
                    return
            except httpx.HTTPError:
                pass
            if time.time() - start > timeout_s:
                raise AssertionError(f"Timed out waiting for API ready=true at {api_base_url}/health after {timeout_s:.0f}s")
            time.sleep(1)


@pytest_asyncio.fixture
async def mcp_session(mcp_base_url, api_key, mcp_client_api_key_header, test_timeout):
    async with httpx.AsyncClient(timeout=float(test_timeout)) as client:
        yield McpSession(client=client, base_url=mcp_base_url, api_key_header=mcp_client_api_key_header, api_key=api_key)


@pytest_asyncio.fixture
async def a2a_session(a2a_ws_url, api_key, a2a_client_api_key_header):
    yield A2ASession(ws_url=a2a_ws_url, api_key_header=a2a_client_api_key_header, api_key=api_key)
@pytest.mark.IT
@pytest.mark.api
@pytest.mark.webui
@pytest.mark.mcp
@pytest.mark.a2a
@pytest.mark.req("FR-25", "FR-31", "CS-001", "CS-014", "CS-015")


@pytest.mark.asyncio
async def test_error_contracts_across_interfaces(
    api_base_url,
    api_key,
    web_base_url,
    web_username,
    web_password,
    test_timeout,
    mcp_session,
    a2a_session,
):
    timeout_s = float(test_timeout)
    _wait_api_ready(api_base_url=api_base_url, timeout_s=_resolve_api_ready_timeout(test_timeout=timeout_s))

    # API: empty question => 400
    with httpx.Client(timeout=timeout_s) as client:
        r = client.post(f"{api_base_url}/query", json={"question": ""}, headers={"X-API-Key": api_key})
        assert r.status_code == 400
        assert_does_not_leak_value(r.text, api_key, label="api_key")

        r404 = client.get(f"{api_base_url}/definitely-not-a-route", headers={"X-API-Key": api_key})
        assert r404.status_code == 404

    # Web proxy: unauthenticated access to /api/* must be blocked
    with httpx.Client(timeout=timeout_s, follow_redirects=False) as client:
        r_unauth = client.get(f"{web_base_url}/api/v1/tables")
        assert r_unauth.status_code in (401, 302, 307)

    # Web proxy: authenticated passthrough for 404 from API
    web_sess = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=timeout_s,
    )
    try:
        r404_web = web_sess.client.get(f"{web_base_url}/api/definitely-not-a-route")
        assert r404_web.status_code == 404
    finally:
        logout_webui(session=web_sess, web_base_url=web_base_url)
        web_sess.client.close()

    # MCP: invalid params => JSON-RPC error code -32602 (HTTP 200)
    bad = await mcp_jsonrpc(
        mcp_session,
        method="tools/call",
        params={"name": "query_database", "arguments": {}},
        req_id=1201,
    )
    assert bad.get("error", {}).get("code") == -32602
    assert_does_not_leak_value(json.dumps(bad), api_key, label="api_key")

    # MCP: unknown method => -32601
    bad2 = await mcp_jsonrpc(mcp_session, method="no_such_method", params={}, req_id=1202)
    assert bad2.get("error", {}).get("code") == -32601

    # A2A: unknown action + missing question must return structured error
    a2a_unknown = await a2a_send_recv(a2a_session, {"action": "unknown_action"}, timeout_s=timeout_s)
    assert a2a_unknown.get("status") == "error"
    assert_does_not_leak_value(json.dumps(a2a_unknown), api_key, label="api_key")

    a2a_bad = await a2a_send_recv(a2a_session, {"action": "query"}, timeout_s=timeout_s)
    assert a2a_bad.get("status") == "error"
    assert_does_not_leak_value(json.dumps(a2a_bad), api_key, label="api_key")
