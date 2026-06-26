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
AT5.2 - Cross-Interface Query Equivalence (RULES-aligned)

Scenario:
- Submit the same query via API, MCP, and A2A (wait=false to get job_id deterministically).
- Use the Web UI proxy (authenticated) to retrieve each job status + formatted result.

This validates:
- Web UI can reflect/query jobs created by other interfaces (proxy completeness).
- Result retrieval contract is stable (format=json returns JSON text).
"""

from __future__ import annotations

import json

import httpx
import pytest
import pytest_asyncio

from tests.application.AT2_SHARED_WEB_HELPER import (
    login_webui_json,
    logout_webui,
    wait_for_job_completed_via_web_proxy,
    parse_json_result_payload,
)
from tests.application.AT3_SHARED_MCP_HELPER import McpSession, mcp_jsonrpc, jsonrpc_text_content, assert_does_not_leak_value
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
@pytest.mark.req("FR-03", "FR-07", "FR-27", "FR-53")


@pytest.mark.asyncio
async def test_query_jobs_created_via_other_interfaces_are_visible_via_webui_proxy(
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
    question = "List 3 countries"

    # API submit
    with httpx.Client(timeout=timeout_s) as client:
        r = client.post(
            f"{api_base_url}/query",
            json={"question": question, "use_history": False},
            headers={"X-API-Key": api_key},
        )
        assert r.status_code == 200
        api_job_id = r.json().get("job_id")
        assert api_job_id

    # MCP submit — transport-compatibility path (wait=false).
    # NOTE (W28C-428/SQLAG-SNAG-002): This uses the transport-level async job store,
    # NOT the LLM-facing query_database contract. LLM callers never see "wait".
    mcp_resp = await mcp_jsonrpc(
        mcp_session,
        method="tools/call",
        params={"name": "query_database", "arguments": {"question": question, "use_history": False}, "wait": False},
        req_id=601,
    )
    mcp_text = jsonrpc_text_content(mcp_resp)
    mcp_job_id = json.loads(mcp_text).get("job_id")
    assert mcp_job_id

    # A2A submit (wait=false)
    a2a_submit = await a2a_send_recv(
        a2a_session,
        {"action": "query", "question": question, "use_history": False, "wait": False},
        timeout_s=timeout_s,
    )
    assert a2a_submit.get("status") == "success"
    a2a_job_id = a2a_submit.get("job_id")
    assert a2a_job_id

    # Web UI retrieves all jobs (proxy completeness)
    web_sess = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=timeout_s,
    )
    try:
        job_ids = [api_job_id, mcp_job_id, a2a_job_id]
        parsed_rows = []
        row_keys = []
        for jid in job_ids:
            job = wait_for_job_completed_via_web_proxy(
                session=web_sess,
                web_base_url=web_base_url,
                job_id=jid,
                timeout_seconds=timeout_s,
            )
            assert str(job.get("status") or "").lower() == "completed"

            rr = web_sess.client.get(f"{web_base_url}/api/v1/jobs/{jid}/result?format=json")
            assert rr.status_code == 200
            payload = rr.json()
            assert payload.get("job_id") == jid
            assert payload.get("format") == "json"
            result_text = payload.get("result") or ""
            assert_does_not_leak_value(result_text, api_key, label="api_key")

            rows = parse_json_result_payload(result_text)
            assert isinstance(rows, list)
            assert rows, "Expected at least one row in JSON result"
            assert isinstance(rows[0], dict)

            parsed_rows.append(rows)
            row_keys.append(sorted(rows[0].keys()))

        # Invariant: same query => same columns across interfaces
        assert row_keys[0] == row_keys[1] == row_keys[2]
    finally:
        logout_webui(session=web_sess, web_base_url=web_base_url)
        web_sess.client.close()
