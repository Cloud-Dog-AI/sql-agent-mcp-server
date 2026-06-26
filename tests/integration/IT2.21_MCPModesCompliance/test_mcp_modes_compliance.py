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
IT2.21 - MCP Modes and Compliance

Validates MCP transport/lifecycle coverage required by chat-client MCP mode contract:
- legacy_sse bootstrap behavior
- http_jsonrpc JSON-RPC lifecycle (initialize + notifications)
- async wait=false job reference contract
- streamable_http session lifecycle (POST /mcp + DELETE /mcp)
"""

# Covers: FR-68
# Covers: FR-69
# Covers: FR-70
# Covers: FR-71
# Covers: FR-72

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import re
import time

import httpx
import pytest
import pytest_asyncio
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
    override = os.getenv("CLOUD_DOG__TEST__MCP_MODES__API_READY_TIMEOUT")
    if override:
        try:
            return max(1.0, float(override))
        except ValueError:
            pass
    return max(1.0, float(test_timeout))


@pytest.fixture(scope="module", autouse=True)
def _managed_stack_for_it221(resolved_env_file, api_base_url, mcp_base_url, test_timeout):
    if is_remote_env(resolved_env_file=resolved_env_file, api_base_url=api_base_url):
        wait_api_ready(api_base_url=api_base_url, timeout_s=_resolve_api_ready_timeout(test_timeout=float(test_timeout)))
        wait_mcp_ready(mcp_base_url=mcp_base_url, timeout_s=min(float(test_timeout), 240.0))
        yield
        return

    ensure_managed_local_stack(
        resolved_env_file=resolved_env_file,
        pid_subdir="working/it2_21/.pids",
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
    control_env["CLOUD_DOG_SERVER_PID_DIR"] = str(Path("working/it2_21/.pids").resolve())
    run_server_control(resolved_env_file, "force-stop-all", control_env=control_env)



@pytest_asyncio.fixture
async def http_client(test_timeout):
    timeout = float(test_timeout)
    async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=timeout, read=timeout)) as client:
        yield client


async def _wait_for_api_ready(http_client: httpx.AsyncClient, api_base_url: str, timeout_seconds: float) -> bool:
    deadline = time.time() + float(timeout_seconds)
    last = None
    while time.time() < deadline:
        try:
            r = await http_client.get(f"{api_base_url}/health", follow_redirects=True)
            if r.status_code == 200:
                payload = r.json() or {}
                last = payload
                if payload.get("ready") is True:
                    return True
        except Exception as exc:
            last = {"error": str(exc)[:200]}
        await asyncio.sleep(1)
    return False
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-68")  # W28E-1806A semantic binding: archived probe semantic binding


@pytest.mark.asyncio
async def test_http_jsonrpc_initialize_and_initialized_notification(
    http_client,
    mcp_base_url,
    api_key,
    mcp_client_api_key_header,
):
    init_payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "sql-agent-tests", "version": "1.0"},
        },
    }
    r = await http_client.post(
        f"{mcp_base_url}/messages",
        json=init_payload,
        headers={mcp_client_api_key_header: api_key, "Content-Type": "application/json"},
        follow_redirects=True,
    )
    assert r.status_code == 200
    body = r.json() or {}
    result = body.get("result") or {}
    assert result.get("protocolVersion") == "2024-11-05"
    assert isinstance(result.get("capabilities"), dict)
    assert isinstance(result.get("serverInfo"), dict)

    notif_payload = {
        "jsonrpc": "2.0",
        "method": "notifications/initialized",
        "params": {},
    }
    r2 = await http_client.post(
        f"{mcp_base_url}/messages",
        json=notif_payload,
        headers={mcp_client_api_key_header: api_key, "Content-Type": "application/json"},
        follow_redirects=True,
    )
    assert r2.status_code == 200
    body2 = r2.json() or {}
    assert "error" not in body2
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-68")  # W28E-1806A semantic binding: archived probe semantic binding


@pytest.mark.asyncio
@pytest.mark.llm
@pytest.mark.heavy
async def test_http_jsonrpc_wait_false_returns_job_reference(
    http_client,
    mcp_base_url,
    api_base_url,
    api_key,
    mcp_client_api_key_header,
    test_timeout,
):
    ready = await _wait_for_api_ready(http_client, api_base_url, min(float(test_timeout), 60.0))
    if not ready:
        pytest.fail("API did not become ready within bounded wait; skipping wait=false contract check on this run")

    payload = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {
            "name": "query_database",
            "arguments": {
                "question": "List 1 country.",
                "use_history": False,
                "wait": False,
            },
        },
    }
    r = await http_client.post(
        f"{mcp_base_url}/messages",
        json=payload,
        headers={mcp_client_api_key_header: api_key, "Content-Type": "application/json"},
        follow_redirects=True,
    )
    assert r.status_code == 200
    body = r.json() or {}
    assert "error" not in body, body

    result = body.get("result") or {}
    content = result.get("content") or []
    assert isinstance(content, list) and content
    first = content[0] if isinstance(content[0], dict) else {}
    text = str(first.get("text") or "")
    parsed = json.loads(text)
    assert isinstance(parsed.get("job_id"), str) and parsed["job_id"].startswith("JOB-")
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-68")  # W28E-1806A semantic binding: archived probe semantic binding


@pytest.mark.asyncio
async def test_legacy_sse_bootstrap_exposes_messages_session(
    http_client,
    mcp_base_url,
):
    async with http_client.stream("GET", f"{mcp_base_url}/sse", follow_redirects=True) as r:
        assert r.status_code == 200
        ctype = str(r.headers.get("content-type") or "").lower()
        assert "text/event-stream" in ctype

        first_data = ""
        async for line in r.aiter_lines():
            if line and line.lower().startswith("data:"):
                first_data = line
                break

        assert first_data, "No SSE data line received"
        assert re.search(r"/messages\?session_id=[A-Fa-f0-9]+", first_data), first_data
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-68")  # W28E-1806A semantic binding: archived probe semantic binding


@pytest.mark.asyncio
async def test_streamable_http_session_lifecycle(
    http_client,
    mcp_base_url,
    api_key,
    mcp_client_api_key_header,
):
    init_payload = {
        "jsonrpc": "2.0",
        "id": 10,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "sql-agent-tests", "version": "1.0"},
        },
    }
    r = await http_client.post(
        f"{mcp_base_url}/mcp",
        json=init_payload,
        headers={mcp_client_api_key_header: api_key, "Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
        follow_redirects=True,
    )
    assert r.status_code == 200
    session_id = r.headers.get("Mcp-Session-Id")
    assert isinstance(session_id, str) and len(session_id) >= 16

    tools_list_payload = {"jsonrpc": "2.0", "id": 11, "method": "tools/list", "params": {}}
    r2 = await http_client.post(
        f"{mcp_base_url}/mcp",
        json=tools_list_payload,
        headers={
            mcp_client_api_key_header: api_key,
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Mcp-Session-Id": session_id,
        },
        follow_redirects=True,
    )
    assert r2.status_code == 200
    body2 = r2.json() or {}
    assert "error" not in body2
    assert isinstance(((body2.get("result") or {}).get("tools") or []), list)

    r3 = await http_client.delete(
        f"{mcp_base_url}/mcp",
        headers={mcp_client_api_key_header: api_key, "Mcp-Session-Id": session_id},
        follow_redirects=True,
    )
    assert r3.status_code == 204

    r4 = await http_client.post(
        f"{mcp_base_url}/mcp",
        json=tools_list_payload,
        headers={
            mcp_client_api_key_header: api_key,
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Mcp-Session-Id": session_id,
        },
        follow_redirects=True,
    )
    assert r4.status_code == 200
    body4 = r4.json() or {}
    err = body4.get("error") or {}
    assert int(err.get("code") or 0) == -32002
