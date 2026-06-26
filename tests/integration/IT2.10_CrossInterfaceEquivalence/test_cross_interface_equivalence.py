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
IT2.10 - Cross-Interface Equivalence (RULES-aligned)

Goal:
- Submit equivalent queries via API, Web, MCP, and A2A.
- Verify consistent contract invariants:
  - jobs are created
  - request metadata source tracking is correct (api_direct/webui/mcp/a2a)
  - auth_identity is masked (no key leakage)
  - results are retrievable and well-formed
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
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



def _wait_job_completed(*, api_base_url: str, api_key: str, job_id: str, timeout_s: float) -> Dict:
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


def _resolve_api_ready_timeout(*, test_timeout: float) -> float:
    """Resolve API-ready wait timeout with optional env override."""
    override = os.getenv("CLOUD_DOG__TEST__CROSS_INTERFACE__API_READY_TIMEOUT")
    if override:
        try:
            return max(1.0, float(override))
        except ValueError:
            pass
    return max(1.0, float(test_timeout))


def _wait_api_ready(*, api_base_url: str, timeout_s: float):
    start = time.time()
    last_health = None
    with httpx.Client(timeout=10.0) as client:
        while True:
            try:
                r = client.get(f"{api_base_url}/health")
                if r.status_code == 200:
                    last_health = r.json() or {}
                    if bool(last_health.get("ready")):
                        return
            except httpx.HTTPError:
                # Startup race: keep polling until timeout.
                pass

            if time.time() - start > timeout_s:
                progress_hint = ""
                if isinstance(last_health, dict):
                    status = str(last_health.get("status") or "")
                    progress = last_health.get("progress")
                    message = str(last_health.get("message") or "")
                    progress_hint = f" last_health_status={status} progress={progress} message={message}"
                raise AssertionError(
                    f"Timed out waiting for API ready=true at {api_base_url}/health after {timeout_s:.0f}s;"
                    f"{progress_hint}"
                )
            time.sleep(1)


def _run_server_control(env_file: str, action: str, *, control_env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["./server_control.sh", "--env", env_file, action],
        capture_output=True,
        text=True,
        env=control_env,
        timeout=300,
    )


@pytest.fixture(scope="module", autouse=True)
def _managed_stack_for_it210(resolved_env_file, api_base_url, test_timeout):
    """Start/stop the full local stack for IT2.10 to avoid external-process hangs."""
    api_base = str(api_base_url).rstrip("/")
    env_text = str(resolved_env_file)
    if api_base.startswith("https://") or "env-PREPROD" in env_text:
        _wait_api_ready(
            api_base_url=api_base_url,
            timeout_s=_resolve_api_ready_timeout(test_timeout=float(test_timeout)),
        )
        yield
        return

    control_env = dict(os.environ)
    control_env["CLOUD_DOG__DB__INCLUDE_TABLES"] = "countries,gallup_world_happiness_index,corruption_perceptions_index,press_freedom_index,wb_gini_index_of_inequality,worldwide_governance_indicators,tb_voter_engagement_score,v_dem_registered_voter_turnout,freedom_house_indices,global_state_of_democracy_indicators"
    control_env["CLOUD_DOG__DB__FIELD_ANALYSIS_ENABLED"] = "false"
    control_env["CLOUD_DOG__SKIP_FIELD_ANALYSIS"] = "true"
    control_env["CLOUD_DOG__CONTEXT__AUTO_REFRESH"] = "false"
    control_env["CLOUD_DOG__CONTEXT__STARTUP_VALIDATION_REBUILD__ENABLED"] = "false"
    control_env["CLOUD_DOG__DB__STARTUP_METADATA_GENERATION"] = "false"
    control_env["CLOUD_DOG__LANGUAGES__PREBUILD"] = ""
    control_env["CLOUD_DOG__LANGUAGES__ENFORCE_BUILT"] = "false"
    pid_dir = Path("working/it2_10/.pids").resolve()
    pid_dir.mkdir(parents=True, exist_ok=True)
    control_env["CLOUD_DOG_SERVER_PID_DIR"] = str(pid_dir)
    cache_dir = Path("working/it2_10/cache").resolve()
    if cache_dir.exists():
        shutil.rmtree(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    control_env["CLOUD_DOG__APP__CACHEFOLDER"] = str(cache_dir)
    control_env["CLOUD_DOG__CONTEXT__CACHE_DIR"] = str(cache_dir)
    server_db_path = Path("working/it2_10/it2_10_server.db").resolve()
    server_db_path.parent.mkdir(parents=True, exist_ok=True)
    if server_db_path.exists():
        server_db_path.unlink()
    control_env["CLOUD_DOG__DB__SERVER_DB"] = str(server_db_path)
    control_env["CLOUD_DOG__DB__SERVER_DB_URI"] = f"sqlite3://{server_db_path}"

    _run_server_control(resolved_env_file, "force-stop-all", control_env=control_env)
    started = _run_server_control(resolved_env_file, "start-all", control_env=control_env)
    if started.returncode != 0:
        pytest.fail(
            "IT2.10 setup failed to start local stack.\n"
            f"STDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}"
        )

    _wait_api_ready(api_base_url=api_base_url, timeout_s=_resolve_api_ready_timeout(test_timeout=float(test_timeout)))
    # Keep stack running for subsequent integration modules in the same pytest session.
    yield


def _assert_request_metadata(job: Dict, *, expected_source: str, api_key: str):
    assert job.get("request_source") == expected_source
    assert job.get("request_auth_method") == "api_key"
    auth_identity = str(job.get("request_auth_identity") or "")
    assert auth_identity.startswith("***")
    # ensure raw key isn't present anywhere
    assert_does_not_leak_value(json.dumps(job), api_key, label="api_key")


@pytest_asyncio.fixture
async def mcp_session(mcp_base_url, api_key, mcp_client_api_key_header, test_timeout):
    async with httpx.AsyncClient(timeout=float(test_timeout)) as client:
        yield McpSession(client=client, base_url=mcp_base_url, api_key_header=mcp_client_api_key_header, api_key=api_key)


@pytest_asyncio.fixture
async def a2a_session(a2a_ws_url, api_key, a2a_client_api_key_header):
    yield A2ASession(ws_url=a2a_ws_url, api_key_header=a2a_client_api_key_header, api_key=api_key)
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


@pytest.mark.asyncio
async def test_cross_interface_job_metadata_and_result_contract(
    api_base_url,
    api_key,
    web_base_url,
    web_username,
    web_password,
    test_timeout,
    mcp_session,
    a2a_session,
):
    question = "List 3 countries"
    _wait_api_ready(api_base_url=api_base_url, timeout_s=_resolve_api_ready_timeout(test_timeout=float(test_timeout)))

    # 1) API direct
    with httpx.Client(timeout=float(test_timeout)) as client:
        api_submit = client.post(
            f"{api_base_url}/query",
            json={"question": question, "use_history": False},
            headers={"X-API-Key": api_key},
        )
        assert api_submit.status_code == 200
        api_job_id = api_submit.json().get("job_id")
        assert api_job_id

    # 2) Web proxy
    web_sess = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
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

    # 3) MCP — transport-compatibility path (wait=false).
    # NOTE (W28C-428/SQLAG-SNAG-002): Transport-level async, not the LLM-facing contract.
    mcp_resp = await mcp_jsonrpc(
        mcp_session,
        method="tools/call",
        params={"name": "query_database", "arguments": {"question": question, "use_history": False}, "wait": False},
        req_id=10,
    )
    mcp_text = jsonrpc_text_content(mcp_resp)
    mcp_job_id = json.loads(mcp_text).get("job_id")
    assert mcp_job_id

    # 4) A2A (wait=false -> returns job_id)
    a2a_submit = await a2a_send_recv(
        a2a_session,
        {"action": "query", "question": question, "use_history": False, "wait": False},
        timeout_s=float(test_timeout),
    )
    assert a2a_submit.get("status") == "success"
    a2a_job_id = a2a_submit.get("job_id")
    assert a2a_job_id

    # Wait jobs and assert request metadata equivalence
    api_job = _wait_job_completed(api_base_url=api_base_url, api_key=api_key, job_id=api_job_id, timeout_s=float(test_timeout))
    web_job = _wait_job_completed(api_base_url=api_base_url, api_key=api_key, job_id=web_job_id, timeout_s=float(test_timeout))
    mcp_job = _wait_job_completed(api_base_url=api_base_url, api_key=api_key, job_id=mcp_job_id, timeout_s=float(test_timeout))
    a2a_job = _wait_job_completed(api_base_url=api_base_url, api_key=api_key, job_id=a2a_job_id, timeout_s=float(test_timeout))

    _assert_request_metadata(api_job, expected_source="api_direct", api_key=api_key)
    _assert_request_metadata(web_job, expected_source="webui", api_key=api_key)
    _assert_request_metadata(mcp_job, expected_source="mcp", api_key=api_key)
    _assert_request_metadata(a2a_job, expected_source="a2a", api_key=api_key)

    # Ensure formatted results are available and look sane
    with httpx.Client(timeout=float(test_timeout)) as client:
        for jid in (api_job_id, web_job_id, mcp_job_id, a2a_job_id):
            rr = client.get(f"{api_base_url}/jobs/{jid}/result?format=json", headers={"X-API-Key": api_key})
            assert rr.status_code == 200
            payload = rr.json()
            assert payload.get("job_id") == jid
            assert payload.get("format") == "json"
            assert isinstance(payload.get("result"), str)
            assert payload.get("sql_query") is not None
