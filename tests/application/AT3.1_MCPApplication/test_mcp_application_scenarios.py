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
AT3.1 - MCP Application Scenarios (RULES-aligned)

End-to-end application-level verification through MCP (SSE/HTTP JSON-RPC):
- Auth is enforced at MCP boundary
- MCP tools/resources are present and usable
- MCP operations are fully proxied to API server (no direct DB/LLM access here)
"""

import json

import httpx
import pytest
import pytest_asyncio

from tests.application.AT3_SHARED_MCP_HELPER import McpSession, mcp_jsonrpc, jsonrpc_text_content, assert_does_not_leak_value
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.llm, pytest.mark.mcp, pytest.mark.slow, pytest.mark.heavy]



@pytest_asyncio.fixture
async def mcp_session(mcp_base_url, api_key, mcp_client_api_key_header, test_timeout):
    async with httpx.AsyncClient(timeout=float(test_timeout)) as client:
        yield McpSession(
            client=client,
            base_url=mcp_base_url,
            api_key_header=mcp_client_api_key_header,
            api_key=api_key,
        )
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")


@pytest.mark.asyncio
async def test_mcp_requires_auth_for_messages(mcp_base_url, mcp_require_client_api_key, test_timeout):
    async with httpx.AsyncClient(timeout=float(test_timeout)) as client:
        r = await client.post(
            f"{mcp_base_url}/messages",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            headers={"Content-Type": "application/json"},
            follow_redirects=True,
        )
        if mcp_require_client_api_key:
            assert r.status_code == 401
        else:
            assert r.status_code == 200
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")


@pytest.mark.asyncio
async def test_mcp_tools_and_resources_available(mcp_session):
    tools = await mcp_jsonrpc(mcp_session, method="tools/list", req_id=2)
    tool_list = (tools.get("result") or {}).get("tools") or []
    assert isinstance(tool_list, list) and tool_list

    names = {t.get("name") for t in tool_list if isinstance(t, dict)}
    required = {"query_database", "get_context", "get_schema", "list_tables", "get_table_details", "clear_history"}
    assert required.issubset(names)

    resources = await mcp_jsonrpc(mcp_session, method="resources/list", req_id=3)
    res_list = (resources.get("result") or {}).get("resources") or []
    assert isinstance(res_list, list) and res_list
    uris = {r.get("uri") for r in res_list if isinstance(r, dict)}
    assert {"schema://", "context://", "tables://"}.issubset(uris)
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")


@pytest.mark.asyncio
async def test_mcp_list_tables_and_get_table_details(mcp_session):
    list_resp = await mcp_jsonrpc(mcp_session, method="tools/call", params={"name": "list_tables", "arguments": {}}, req_id=4)
    names_text = jsonrpc_text_content(list_resp)
    names = [x.strip() for x in names_text.splitlines() if x.strip()]
    assert names, "Expected MCP list_tables to return at least one table name"

    table_name = names[0]
    details_resp = await mcp_jsonrpc(
        mcp_session,
        method="tools/call",
        params={"name": "get_table_details", "arguments": {"table_name": table_name}},
        req_id=5,
    )
    details_text = jsonrpc_text_content(details_resp)
    details = json.loads(details_text)
    assert isinstance(details, dict)
    assert details.get("name") == table_name
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")


@pytest.mark.asyncio
async def test_mcp_query_database_smoke_and_no_secret_leak(mcp_session, api_key):
    resp = await mcp_jsonrpc(
        mcp_session,
        method="tools/call",
        params={"name": "query_database", "arguments": {"question": "List 3 countries", "use_history": False}},
        req_id=6,
    )
    answer = jsonrpc_text_content(resp)
    assert isinstance(answer, str) and len(answer.strip()) > 0
    assert_does_not_leak_value(answer, api_key, label="api_key")
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")


@pytest.mark.asyncio
async def test_mcp_clear_history(mcp_session):
    resp = await mcp_jsonrpc(mcp_session, method="tools/call", params={"name": "clear_history", "arguments": {}}, req_id=7)
    answer = jsonrpc_text_content(resp)
    assert "clear" in answer.lower() or "history" in answer.lower()
