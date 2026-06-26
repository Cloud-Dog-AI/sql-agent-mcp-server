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
IT2.13 - Cross-Interface Result Formatting Equivalence (RULES-aligned)

Validates that jobs created via API/Web/MCP/A2A can be formatted consistently by the API
formatter endpoint `/jobs/{job_id}/result?format=...`:
- json: parseable list[dict]
- csv: parseable CSV with headers matching JSON keys
- markdown: looks like a markdown table
- table: looks like an ASCII table
- invalid format: 400 (and Web proxy passes it through)
"""

from __future__ import annotations

import csv
import io
import json
import time
from typing import Dict, List, Tuple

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



def _wait_completed(api_base_url: str, api_key: str, job_id: str, timeout_s: float) -> Dict:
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


def _wait_api_ready(*, api_base_url: str, timeout_s: float):
    start = time.time()
    with httpx.Client(timeout=10.0) as client:
        while True:
            r = client.get(f"{api_base_url}/health")
            if r.status_code == 200 and bool((r.json() or {}).get("ready")):
                return
            if time.time() - start > timeout_s:
                raise AssertionError(f"Timed out waiting for API ready=true at {api_base_url}/health")
            time.sleep(1)

def _parse_json_result(text: str) -> List[Dict]:
    data = json.loads(text)
    if not isinstance(data, list):
        raise AssertionError("format=json must return a JSON array")
    if not data or not isinstance(data[0], dict):
        raise AssertionError("format=json must return a non-empty array of objects")
    return data


def _parse_csv_result(text: str) -> Tuple[List[str], List[Dict[str, str]]]:
    f = io.StringIO(text)
    reader = csv.DictReader(f)
    rows = list(reader)
    if not reader.fieldnames:
        raise AssertionError("format=csv must include header row")
    return list(reader.fieldnames), rows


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
@pytest.mark.req("FR-03", "FR-26", "FR-88", "FR-89", "FR-90")


@pytest.mark.asyncio
async def test_result_formatting_contracts_for_jobs_created_via_all_interfaces(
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
    # RULES.md: avoid dataset-specific table names; use a generic prompt.
    question = "List 3 countries"
    _wait_api_ready(api_base_url=api_base_url, timeout_s=min(timeout_s, 180.0))

    # Create 4 jobs via different interfaces
    with httpx.Client(timeout=timeout_s) as client:
        api_submit = client.post(f"{api_base_url}/query", json={"question": question, "use_history": False}, headers={"X-API-Key": api_key})
        assert api_submit.status_code == 200
        api_job_id = api_submit.json().get("job_id")
        assert api_job_id

    web = login_webui_json(web_base_url=web_base_url, username=web_username, password=web_password, timeout_seconds=timeout_s)
    try:
        web_submit = web.client.post(
            f"{web_base_url}/web/api/query",
            json={"question": question, "use_history": False},
        )
        assert web_submit.status_code == 200
        web_job_id = web_submit.json().get("job_id")
        assert web_job_id
    finally:
        logout_webui(session=web, web_base_url=web_base_url)
        web.client.close()

    # NOTE (W28C-428/SQLAG-SNAG-002): Transport-level async, not the LLM-facing contract.
    mcp_submit = await mcp_jsonrpc(
        mcp_session,
        method="tools/call",
        params={"name": "query_database", "arguments": {"question": question, "use_history": False}, "wait": False},
        req_id=1301,
    )
    mcp_job_id = json.loads(jsonrpc_text_content(mcp_submit)).get("job_id")
    assert mcp_job_id

    a2a_submit = await a2a_send_recv(a2a_session, {"action": "query", "question": question, "use_history": False, "wait": False}, timeout_s=timeout_s)
    assert a2a_submit.get("status") == "success"
    a2a_job_id = a2a_submit.get("job_id")
    assert a2a_job_id

    # Wait all jobs and ensure completion
    for jid in (api_job_id, web_job_id, mcp_job_id, a2a_job_id):
        job = _wait_completed(api_base_url, api_key, jid, timeout_s)
        assert str(job.get("status") or "").lower() == "completed"

    # Validate formatter endpoint contracts
    with httpx.Client(timeout=timeout_s) as client:
        for jid in (api_job_id, web_job_id, mcp_job_id, a2a_job_id):
            r_json = client.get(f"{api_base_url}/jobs/{jid}/result?format=json", headers={"X-API-Key": api_key})
            assert r_json.status_code == 200
            p_json = r_json.json()
            result_json_text = str(p_json.get("result") or "")
            assert_does_not_leak_value(result_json_text, api_key, label="api_key")
            json_rows = _parse_json_result(result_json_text)
            json_keys = sorted(json_rows[0].keys())

            r_csv = client.get(f"{api_base_url}/jobs/{jid}/result?format=csv", headers={"X-API-Key": api_key})
            assert r_csv.status_code == 200
            p_csv = r_csv.json()
            csv_text = str(p_csv.get("result") or "")
            assert_does_not_leak_value(csv_text, api_key, label="api_key")
            header, csv_rows = _parse_csv_result(csv_text)
            assert header
            # Basic equivalence: CSV headers should match JSON object keys (order may differ)
            assert sorted(header) == json_keys
            assert csv_rows, "CSV should contain at least one data row"

            r_md = client.get(f"{api_base_url}/jobs/{jid}/result?format=markdown", headers={"X-API-Key": api_key})
            assert r_md.status_code == 200
            md_text = str((r_md.json() or {}).get("result") or "")
            assert "|" in md_text and "\n" in md_text

            r_tbl = client.get(f"{api_base_url}/jobs/{jid}/result?format=table", headers={"X-API-Key": api_key})
            assert r_tbl.status_code == 200
            tbl_text = str((r_tbl.json() or {}).get("result") or "")
            # Accept either ASCII or Unicode box-drawing tables (implementation may vary).
            assert "\n" in tbl_text
            assert any(ch in tbl_text for ch in ("|", "+", "│", "┌", "└", "─"))
@pytest.mark.IT
@pytest.mark.api
@pytest.mark.webui
@pytest.mark.mcp
@pytest.mark.req("FR-25", "FR-88", "FR-89", "FR-90")


def test_invalid_format_returns_400_and_web_proxy_passthrough(
    api_base_url,
    api_key,
    web_base_url,
    web_username,
    web_password,
    test_timeout,
):
    timeout_s = float(test_timeout)

    # Create a job (API direct)
    with httpx.Client(timeout=timeout_s) as client:
        submit = client.post(
            f"{api_base_url}/query",
            json={"question": "List 3 countries", "use_history": False},
            headers={"X-API-Key": api_key},
        )
        assert submit.status_code == 200
        jid = submit.json().get("job_id")
        assert jid

    _wait_completed(api_base_url, api_key, jid, timeout_s)

    with httpx.Client(timeout=timeout_s) as client:
        r = client.get(f"{api_base_url}/jobs/{jid}/result?format=not-a-format", headers={"X-API-Key": api_key})
        assert r.status_code == 400

    web = login_webui_json(web_base_url=web_base_url, username=web_username, password=web_password, timeout_seconds=timeout_s)
    try:
        r2 = web.client.get(f"{web_base_url}/web/api/jobs/{jid}/result?format=not-a-format")
        assert r2.status_code == 400
    finally:
        logout_webui(session=web, web_base_url=web_base_url)
        web.client.close()
