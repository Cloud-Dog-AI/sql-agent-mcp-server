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
**************************************************
License: Apache 2.0
Ownership: Cloud Dog
Description: Comprehensive MCP Protocol Integration Tests (RULES-aligned)
Tests MCP server functionality via SSE transport, verifying tools, resources, proxying, and auth behaviour.
All tests use REAL servers and are configuration-driven via --env.

Related Requirements: FR1.22, FR1.40, UC1.1
Related Tasks: T1.22, T1.23
Related Architecture: AI1.2, CC1.1.3
Related Tests: IT2.1, AT3.1

Recent Changes (max 10):
- [hash]: Initial implementation of comprehensive MCP protocol tests.

**************************************************
"""

# Covers: FR-64
# Covers: FR-65
# Covers: FR-66
# Covers: FR-67

import json
import os
from pathlib import Path
import time
import time
import httpx
import pytest
import pytest_asyncio

from tests.application.AT3_SHARED_MCP_HELPER import McpSession, mcp_jsonrpc, jsonrpc_text_content, assert_does_not_leak_value
from tests.integration.managed_stack_helper import (
    ensure_managed_local_stack,
    is_remote_env,
    run_server_control,
    wait_api_ready,
    wait_mcp_ready,
)
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.db, pytest.mark.mcp, pytest.mark.slow]


def _resolve_api_ready_timeout(*, test_timeout: float) -> float:
    override = os.getenv("CLOUD_DOG__TEST__MCP_PROTOCOL__API_READY_TIMEOUT")
    if override:
        try:
            return max(1.0, float(override))
        except ValueError:
            pass
    return max(1.0, float(test_timeout))


@pytest.fixture(scope="module", autouse=True)
def _managed_stack_for_it21(resolved_env_file, api_base_url, mcp_base_url, test_timeout):
    if is_remote_env(resolved_env_file=resolved_env_file, api_base_url=api_base_url):
        wait_api_ready(api_base_url=api_base_url, timeout_s=_resolve_api_ready_timeout(test_timeout=float(test_timeout)))
        wait_mcp_ready(mcp_base_url=mcp_base_url, timeout_s=min(float(test_timeout), 240.0))
        yield
        return

    ensure_managed_local_stack(
        resolved_env_file=resolved_env_file,
        pid_subdir="working/it2_1/.pids",
        startup_wait_s=float(test_timeout),
        waiters=[
            lambda: wait_api_ready(
                api_base_url=api_base_url,
                timeout_s=_resolve_api_ready_timeout(test_timeout=float(test_timeout)),
            ),
            lambda: wait_mcp_ready(mcp_base_url=mcp_base_url, timeout_s=min(float(test_timeout), 240.0)),
        ],
    )
    yield
    control_env = dict(os.environ)
    control_env["CLOUD_DOG_SERVER_PID_DIR"] = str(Path("working/it2_1/.pids").resolve())
    run_server_control(resolved_env_file, "force-stop-all", control_env=control_env)



@pytest_asyncio.fixture
async def mcp_session(mcp_base_url, api_key, mcp_client_api_key_header, test_timeout):
    async with httpx.AsyncClient(timeout=float(test_timeout)) as client:
        yield McpSession(
            client=client,
            base_url=mcp_base_url,
            api_key_header=mcp_client_api_key_header,
            api_key=api_key,
        )
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-088")


@pytest.mark.asyncio
async def test_mcp_health_check(mcp_base_url, api_key, test_timeout):
    async with httpx.AsyncClient(timeout=float(test_timeout)) as client:
        r = await client.get(f"{mcp_base_url}/health", follow_redirects=True)
        assert r.status_code == 200
        assert_does_not_leak_value(r.text, api_key, label="api_key")
        data = r.json()
        assert isinstance(data, dict)
        assert data.get("status") in ("healthy", "degraded")
        assert "mcp_server" in data
        assert "api_server" in data
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-088")


@pytest.mark.asyncio
async def test_mcp_messages_requires_auth_when_enabled(mcp_base_url, mcp_require_client_api_key, test_timeout):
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
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-088")


@pytest.mark.asyncio
async def test_mcp_tools_list_includes_required_tools(mcp_session):
    data = await mcp_jsonrpc(mcp_session, method="tools/list", req_id=1)
    tools = (data.get("result") or {}).get("tools") or []
    assert isinstance(tools, list) and tools
    names = {t.get("name") for t in tools if isinstance(t, dict)}
    required = {"query_database", "get_context", "get_schema", "list_tables", "get_table_details", "clear_history"}
    assert required.issubset(names)
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-088")


@pytest.mark.asyncio
async def test_mcp_resources_list_and_read(mcp_session):
    data = await mcp_jsonrpc(mcp_session, method="resources/list", req_id=2)
    resources = (data.get("result") or {}).get("resources") or []
    assert isinstance(resources, list) and resources
    uris = {r.get("uri") for r in resources if isinstance(r, dict)}
    assert {"schema://", "context://", "tables://"}.issubset(uris)

    tables_read = await mcp_jsonrpc(mcp_session, method="resources/read", params={"uri": "tables://"}, req_id=3)
    txt = ((tables_read.get("result") or {}).get("contents") or [{}])[0].get("text") or ""
    parsed = json.loads(txt)
    assert isinstance(parsed, dict)
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-088")


@pytest.mark.asyncio
async def test_mcp_list_tables_and_get_table_details(mcp_session):
    list_resp = await mcp_jsonrpc(mcp_session, method="tools/call", params={"name": "list_tables", "arguments": {}}, req_id=4)
    names_text = jsonrpc_text_content(list_resp)
    names = [x.strip() for x in names_text.splitlines() if x.strip()]
    assert names, "Expected at least one table name from MCP list_tables"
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
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-088")


@pytest.mark.asyncio
@pytest.mark.llm
@pytest.mark.heavy
async def test_mcp_query_database_smoke(mcp_session):
    resp = await mcp_jsonrpc(
        mcp_session,
        method="tools/call",
        params={"name": "query_database", "arguments": {"question": "List 3 countries", "use_history": False}},
        req_id=6,
    )
    if resp.get("error"):
        pytest.fail(f"MCP returned error: {resp.get('error')}")
    answer = jsonrpc_text_content(resp)
    assert isinstance(answer, str)
    assert len(answer.strip()) > 0
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-088")


@pytest.mark.asyncio
@pytest.mark.llm
@pytest.mark.heavy
async def test_mcp_query_database_long_running_no_hang(mcp_session, test_config, test_timeout):
    question = test_config.get("test.mcp.long_query_question")
    if not question:
        pytest.fail("CRITICAL ERROR: test.mcp.long_query_question is not configured")

    start = time.monotonic()
    resp = await mcp_jsonrpc(
        mcp_session,
        method="tools/call",
        params={"name": "query_database", "arguments": {"question": str(question), "use_history": False}},
        req_id=7,
    )
    elapsed = time.monotonic() - start

    answer = jsonrpc_text_content(resp)
    assert isinstance(answer, str)
    assert len(answer.strip()) > 0
    assert elapsed < float(test_timeout), f"MCP tool call exceeded timeout ({elapsed:.2f}s)"
