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
AT5.1 - Cross-Interface Read Equivalence (RULES-aligned)

Validate that core "read" functionality exposed via each interface is consistent:
- API direct
- Web UI proxy
- MCP (tools)
- A2A (actions)

Focus on a stable common primitive: list_tables.
"""

from __future__ import annotations

import httpx
import pytest
import pytest_asyncio

from tests.application.AT2_SHARED_WEB_HELPER import login_webui_json, logout_webui
from tests.application.AT3_SHARED_MCP_HELPER import McpSession, mcp_jsonrpc, jsonrpc_text_content
from tests.application.AT4_SHARED_A2A_HELPER import A2ASession, a2a_send_recv
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.mcp, pytest.mark.slow]



def _table_names_from_api_tables_payload(payload: dict) -> list[str]:
    tables = payload.get("tables") or []
    names = []
    for t in tables:
        if isinstance(t, dict) and t.get("name"):
            names.append(str(t["name"]))
    return names


@pytest_asyncio.fixture
async def mcp_session(mcp_base_url, api_key, mcp_client_api_key_header, test_timeout):
    async with httpx.AsyncClient(timeout=float(test_timeout)) as client:
        yield McpSession(client=client, base_url=mcp_base_url, api_key_header=mcp_client_api_key_header, api_key=api_key)


@pytest_asyncio.fixture
async def a2a_session(a2a_ws_url, api_key, a2a_client_api_key_header):
    yield A2ASession(ws_url=a2a_ws_url, api_key_header=a2a_client_api_key_header, api_key=api_key)
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")


@pytest.mark.asyncio
async def test_list_tables_equivalence_across_interfaces(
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

    # API direct
    with httpx.Client(timeout=timeout_s) as client:
        r = client.get(f"{api_base_url}/tables", headers={"X-API-Key": api_key})
        assert r.status_code == 200
        api_payload = r.json()
        assert api_payload.get("success") is True
        api_tables = sorted({n.lower() for n in _table_names_from_api_tables_payload(api_payload)})
        assert api_tables

    # Web proxy
    web_sess = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=timeout_s,
    )
    try:
        r2 = web_sess.client.get(f"{web_base_url}/api/v1/tables")
        assert r2.status_code == 200
        web_payload = r2.json()
        assert web_payload.get("success") is True
        web_tables = sorted({n.lower() for n in _table_names_from_api_tables_payload(web_payload)})
        assert web_tables == api_tables
    finally:
        logout_webui(session=web_sess, web_base_url=web_base_url)
        web_sess.client.close()

    # MCP tool list_tables (newline-separated names)
    mcp_list = await mcp_jsonrpc(mcp_session, method="tools/call", params={"name": "list_tables", "arguments": {}}, req_id=501)
    mcp_text = jsonrpc_text_content(mcp_list)
    mcp_tables = sorted({x.strip().lower() for x in (mcp_text or "").splitlines() if x.strip()})
    assert mcp_tables
    assert mcp_tables == api_tables

    # A2A action list_tables
    a2a_tables_resp = await a2a_send_recv(a2a_session, {"action": "list_tables"}, timeout_s=timeout_s)
    assert a2a_tables_resp.get("status") == "success"
    a2a_tables = sorted(
        {
            str(t.get("name")).lower()
            for t in (a2a_tables_resp.get("tables") or [])
            if isinstance(t, dict) and t.get("name")
        }
    )
    assert a2a_tables == api_tables
