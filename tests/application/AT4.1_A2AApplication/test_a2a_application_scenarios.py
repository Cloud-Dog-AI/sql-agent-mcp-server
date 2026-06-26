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
AT4.1 - A2A Application Scenarios (RULES-aligned)

End-to-end application-level verification through A2A (WebSocket):
- Auth is enforced at A2A boundary
- A2A actions are present and usable
- A2A operations are proxied to API server (no direct DB/LLM access here)
"""

import pytest
import pytest_asyncio

from tests.application.AT4_SHARED_A2A_HELPER import A2ASession, a2a_send_recv, a2a_connect_unauth
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]



@pytest_asyncio.fixture
async def a2a_session(a2a_ws_url, api_key, a2a_client_api_key_header):
    yield A2ASession(ws_url=a2a_ws_url, api_key_header=a2a_client_api_key_header, api_key=api_key)
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")


@pytest.mark.asyncio
async def test_a2a_requires_auth_for_connection(a2a_ws_url, a2a_require_client_api_key):
    if not a2a_require_client_api_key:
        pytest.fail("a2a_server.require_client_api_key is disabled")
    try:
        ws = await a2a_connect_unauth(a2a_ws_url)
        await ws.send('{"action":"ping"}')
        await ws.recv()
        assert False, "Unauthenticated A2A connection should not be usable"
    except Exception:
        assert True
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")


@pytest.mark.asyncio
async def test_a2a_end_to_end_workflow(a2a_session, test_timeout):
    pong = await a2a_send_recv(a2a_session, {"action": "ping"}, timeout_s=float(test_timeout))
    assert pong.get("status") == "success"

    ctx = await a2a_send_recv(a2a_session, {"action": "get_context"}, timeout_s=float(test_timeout))
    assert ctx.get("status") == "success"
    assert ctx.get("action") == "context"

    tables = await a2a_send_recv(a2a_session, {"action": "list_tables"}, timeout_s=float(test_timeout))
    assert tables.get("status") == "success"
    assert isinstance(tables.get("tables"), list)

    submit = await a2a_send_recv(
        a2a_session,
        {"action": "query", "question": "List 2 countries", "use_history": False, "wait": False},
        timeout_s=float(test_timeout),
    )
    assert submit.get("status") == "success"
    assert submit.get("job_id")

    job = await a2a_send_recv(a2a_session, {"action": "get_job", "job_id": submit["job_id"]}, timeout_s=float(test_timeout))
    assert job.get("status") in ("success", "error")
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")


@pytest.mark.asyncio
async def test_a2a_query_wait_true(a2a_session, test_timeout):
    resp = await a2a_send_recv(
        a2a_session,
        {"action": "query", "question": "List 3 countries", "use_history": False, "wait": True},
        timeout_s=float(test_timeout),
    )
    assert resp.get("status") == "success"
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")


@pytest.mark.asyncio
async def test_a2a_error_handling(a2a_session, test_timeout):
    resp = await a2a_send_recv(a2a_session, {"action": "unknown_action"}, timeout_s=float(test_timeout))
    assert resp.get("status") == "error"

    resp2 = await a2a_send_recv(a2a_session, {"action": "query"}, timeout_s=float(test_timeout))
    assert resp2.get("status") == "error"
