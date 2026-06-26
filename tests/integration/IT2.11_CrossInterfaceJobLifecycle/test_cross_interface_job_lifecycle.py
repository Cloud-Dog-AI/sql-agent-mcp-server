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
IT2.11 - Cross-Interface Job Lifecycle Equivalence (RULES-aligned)

Validate that jobs created via different ingress interfaces share the same lifecycle
capabilities and contracts when accessed via:
- API direct
- Web UI proxy
- A2A get_job action

Includes: submit, get_job, delete, rerun.
"""

from __future__ import annotations

import json
import os
import time
from typing import Dict

import httpx
import pytest
import pytest_asyncio

from tests.application.AT2_SHARED_WEB_HELPER import login_webui_json, logout_webui
from tests.application.AT3_SHARED_MCP_HELPER import McpSession, mcp_jsonrpc, jsonrpc_text_content, assert_does_not_leak_value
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
    pytest.mark.llm,
    pytest.mark.heavy,
]



def _wait_job_completed_api(*, api_base_url: str, api_key: str, job_id: str, timeout_s: float) -> Dict:
    start = time.time()
    with httpx.Client(timeout=timeout_s) as client:
        while True:
            r = client.get(f"{api_base_url}/jobs/{job_id}", headers={"X-API-Key": api_key})
            assert r.status_code == 200, r.text[:200]
            job = r.json()
            status = str(job.get("status") or "").lower()
            if status in ("completed", "failed", "stopped", "cancelled"):
                return job
            if time.time() - start > timeout_s:
                raise AssertionError(f"Timed out waiting for job completion: {job_id} (last={status})")
            time.sleep(2)


def _assert_job_provenance(job: Dict, *, expected_source: str, api_key: str) -> None:
    assert job.get("request_source") == expected_source
    assert job.get("request_auth_method") == "api_key"
    ident = str(job.get("request_auth_identity") or "")
    assert ident.startswith("***")
    assert_does_not_leak_value(json.dumps(job), api_key, label="api_key")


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
@pytest.mark.req("FR-01", "FR-19", "FR-21", "FR-22", "FR-24", "FR-27")


@pytest.mark.asyncio
async def test_job_lifecycle_submit_get_delete_rerun_across_interfaces(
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
    _wait_api_ready(api_base_url=api_base_url, timeout_s=_resolve_api_ready_timeout(test_timeout=timeout_s))

    # Submit via API direct
    with httpx.Client(timeout=timeout_s) as client:
        api_submit = client.post(
            f"{api_base_url}/query",
            json={"question": question, "use_history": False},
            headers={"X-API-Key": api_key},
        )
        assert api_submit.status_code == 200
        api_job_id = api_submit.json().get("job_id")
        assert api_job_id

    # Submit via Web proxy
    web_sess = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=timeout_s,
    )
    try:
        web_submit = web_sess.client.post(
            f"{web_base_url}/web/api/query",
            json={"question": question, "use_history": False},
        )
        assert web_submit.status_code == 200
        web_job_id = web_submit.json().get("job_id")
        assert web_job_id
    finally:
        logout_webui(session=web_sess, web_base_url=web_base_url)
        web_sess.client.close()

    # Submit via MCP — transport-compatibility path (wait=false).
    # NOTE (W28C-428/SQLAG-SNAG-002): Transport-level async, not the LLM-facing contract.
    mcp_resp = await mcp_jsonrpc(
        mcp_session,
        method="tools/call",
        params={"name": "query_database", "arguments": {"question": question, "use_history": False}, "wait": False},
        req_id=701,
    )
    mcp_job_id = json.loads(jsonrpc_text_content(mcp_resp)).get("job_id")
    assert mcp_job_id

    # Submit via A2A (wait=false)
    a2a_submit = await a2a_send_recv(
        a2a_session,
        {"action": "query", "question": question, "use_history": False, "wait": False},
        timeout_s=timeout_s,
    )
    assert a2a_submit.get("status") == "success"
    a2a_job_id = a2a_submit.get("job_id")
    assert a2a_job_id

    # Wait for completion and assert provenance (API source metadata)
    api_job = _wait_job_completed_api(api_base_url=api_base_url, api_key=api_key, job_id=api_job_id, timeout_s=timeout_s)
    web_job = _wait_job_completed_api(api_base_url=api_base_url, api_key=api_key, job_id=web_job_id, timeout_s=timeout_s)
    mcp_job = _wait_job_completed_api(api_base_url=api_base_url, api_key=api_key, job_id=mcp_job_id, timeout_s=timeout_s)
    a2a_job = _wait_job_completed_api(api_base_url=api_base_url, api_key=api_key, job_id=a2a_job_id, timeout_s=timeout_s)

    _assert_job_provenance(api_job, expected_source="api_direct", api_key=api_key)
    _assert_job_provenance(web_job, expected_source="webui", api_key=api_key)
    _assert_job_provenance(mcp_job, expected_source="mcp", api_key=api_key)
    _assert_job_provenance(a2a_job, expected_source="a2a", api_key=api_key)

    # Web proxy must be able to fetch any job by id (created via any interface)
    web_sess2 = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=timeout_s,
    )
    try:
        for jid in (api_job_id, web_job_id, mcp_job_id, a2a_job_id):
            jr = web_sess2.client.get(f"{web_base_url}/web/api/jobs/{jid}")
            assert jr.status_code == 200
            proxied_job = jr.json()
            assert proxied_job.get("job_id") == jid
            assert_does_not_leak_value(json.dumps(proxied_job), api_key, label="api_key")
    finally:
        logout_webui(session=web_sess2, web_base_url=web_base_url)
        web_sess2.client.close()

    # A2A get_job must work for any job id and return consistent shape
    for jid in (api_job_id, web_job_id, mcp_job_id, a2a_job_id):
        gj = await a2a_send_recv(a2a_session, {"action": "get_job", "job_id": jid}, timeout_s=timeout_s)
        assert gj.get("status") == "success"
        job = gj.get("job") or {}
        assert job.get("job_id") == jid
        assert_does_not_leak_value(json.dumps(job), api_key, label="api_key")

    # Delete a job via Web proxy and ensure it is gone everywhere
    web_sess3 = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=timeout_s,
    )
    try:
        del_r = web_sess3.client.delete(f"{web_base_url}/web/api/jobs/{mcp_job_id}")
        assert del_r.status_code == 200
    finally:
        logout_webui(session=web_sess3, web_base_url=web_base_url)
        web_sess3.client.close()

    with httpx.Client(timeout=timeout_s) as client:
        r404 = client.get(f"{api_base_url}/jobs/{mcp_job_id}", headers={"X-API-Key": api_key})
        assert r404.status_code == 404

    gj2 = await a2a_send_recv(a2a_session, {"action": "get_job", "job_id": mcp_job_id}, timeout_s=timeout_s)
    assert gj2.get("status") == "error"

    # Rerun a job via Web proxy and ensure rerun job is tagged as webui source
    web_sess4 = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=timeout_s,
    )
    try:
        rr = web_sess4.client.post(f"{web_base_url}/web/api/jobs/{api_job_id}/rerun")
        assert rr.status_code == 200
        payload = rr.json()
        new_job_id = payload.get("new_job_id") or payload.get("job_id")
        assert new_job_id
    finally:
        logout_webui(session=web_sess4, web_base_url=web_base_url)
        web_sess4.client.close()

    rerun_job = _wait_job_completed_api(api_base_url=api_base_url, api_key=api_key, job_id=new_job_id, timeout_s=timeout_s)
    _assert_job_provenance(rerun_job, expected_source="webui", api_key=api_key)
