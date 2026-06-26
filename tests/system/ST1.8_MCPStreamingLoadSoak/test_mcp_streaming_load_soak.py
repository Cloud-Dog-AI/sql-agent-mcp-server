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
ST1.8 - MCP Streaming / Load / Soak (self-managed real services)

Purpose:
- Cover remaining MCP gaps: streaming/SSE establishment, connection churn, and bounded load/latency.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
import re
import subprocess
import time
from dataclasses import dataclass
from typing import Any, Dict, List

import httpx
import pytest
import pytest_asyncio

from tests.application.AT3_SHARED_MCP_HELPER import McpSession, mcp_jsonrpc
from tests.system.managed_stack import control_timeout_seconds, resolve_control_env_file, run_control
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.docker, pytest.mark.db, pytest.mark.mcp, pytest.mark.slow, pytest.mark.heavy]


@pytest.fixture(scope="module")
def _managed_servers(request, tmp_path_factory, test_timeout):
    env_file = resolve_control_env_file(request.config.getoption("--env"))
    if not env_file:
        pytest.fail("ST1.8 requires --env with a valid env file")

    tmp_path = tmp_path_factory.mktemp("st18")
    control_env = dict(os.environ)
    control_env["CLOUD_DOG_SERVER_PID_DIR"] = str((tmp_path / ".pids").resolve())
    control_env["CLOUD_DOG__DB__INCLUDE_TABLES_LIMIT"] = "10"
    control_env["CLOUD_DOG__DB__FIELD_ANALYSIS_ENABLED"] = "false"
    control_env["CLOUD_DOG__SKIP_FIELD_ANALYSIS"] = "true"
    control_env["CLOUD_DOG__CONTEXT__AUTO_REFRESH"] = "false"
    control_env["CLOUD_DOG__CONTEXT__STARTUP_VALIDATION_REBUILD__ENABLED"] = "false"
    control_env["CLOUD_DOG__DB__STARTUP_METADATA_GENERATION"] = "false"
    control_env["CLOUD_DOG__APP__CACHEFOLDER"] = str((tmp_path / "cache").resolve())
    control_env["CLOUD_DOG__CONTEXT__CACHE_DIR"] = str((tmp_path / "cache").resolve())
    control_env["API_MAX_WAIT"] = "0"

    control_timeout = control_timeout_seconds(float(test_timeout))

    run_control(env_file, "force-stop-all", control_env=control_env, timeout_seconds=control_timeout)
    started = run_control(env_file, "start-all", control_env=control_env, timeout_seconds=control_timeout)
    if started.returncode != 0:
        pytest.fail(f"ST1.8 failed to start services:\nSTDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}")

    mcp_url = str(request.getfixturevalue("mcp_base_url")).rstrip("/")
    api_url = str(request.getfixturevalue("api_base_url")).rstrip("/")
    deadline = time.time() + min(float(test_timeout), 240.0)
    while time.time() < deadline:
        try:
            mcp_ok = httpx.get(f"{mcp_url}/health", timeout=5, follow_redirects=True).status_code == 200
            api_ok = httpx.get(f"{api_url}/health", timeout=5, follow_redirects=True).status_code == 200
            if mcp_ok and api_ok:
                break
        except Exception:
            pass
        time.sleep(1)
    else:
        pytest.fail("ST1.8 services did not become reachable")

    try:
        yield
    finally:
        run_control(env_file, "force-stop-all", control_env=control_env, timeout_seconds=control_timeout)


@dataclass
class _Limits:
    op_timeout_s: float
    max_avg_s: float
    max_p95_s: float
    concurrency: int
    iterations: int
    soak_seconds: float
    soak_interval_s: float
    sse_first_event_timeout_s: float
    churn_connections: int


def _p95(values: List[float]) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = max(0, min(len(s) - 1, int((0.95 * len(s)) - 1)))
    return float(s[k])


@pytest.fixture
def limits(test_config) -> _Limits:
    op_timeout_s = test_config.get("test.performance.operation_timeout_seconds")
    max_avg_s = test_config.get("test.performance.max_avg_latency_seconds")
    max_p95_s = test_config.get("test.performance.max_p95_latency_seconds")
    concurrency = test_config.get("test.load.concurrency")
    iterations = test_config.get("test.load.iterations")
    soak_seconds = test_config.get("test.soak.seconds")
    soak_interval_s = test_config.get("test.soak.interval_seconds")
    sse_first_event_timeout_s = test_config.get("test.mcp.sse_first_event_timeout_seconds")
    churn_connections = test_config.get("test.mcp.churn_connections")

    missing = [
        k
        for k, v in [
            ("test.performance.operation_timeout_seconds", op_timeout_s),
            ("test.performance.max_avg_latency_seconds", max_avg_s),
            ("test.performance.max_p95_latency_seconds", max_p95_s),
            ("test.load.concurrency", concurrency),
            ("test.load.iterations", iterations),
            ("test.soak.seconds", soak_seconds),
            ("test.soak.interval_seconds", soak_interval_s),
            ("test.mcp.sse_first_event_timeout_seconds", sse_first_event_timeout_s),
            ("test.mcp.churn_connections", churn_connections),
        ]
        if v is None
    ]
    assert not missing, f"Missing required test config keys: {missing}"

    return _Limits(
        op_timeout_s=float(op_timeout_s),
        max_avg_s=float(max_avg_s),
        max_p95_s=float(max_p95_s),
        concurrency=int(concurrency),
        iterations=int(iterations),
        soak_seconds=float(soak_seconds),
        soak_interval_s=float(soak_interval_s),
        sse_first_event_timeout_s=float(sse_first_event_timeout_s),
        churn_connections=int(churn_connections),
    )


@pytest_asyncio.fixture
async def mcp_client(_managed_servers, mcp_base_url, api_key, mcp_client_api_key_header, limits: _Limits):
    timeout = httpx.Timeout(limits.op_timeout_s, connect=limits.op_timeout_s, read=limits.op_timeout_s)
    async with httpx.AsyncClient(timeout=timeout) as client:
        yield McpSession(client=client, base_url=mcp_base_url, api_key_header=mcp_client_api_key_header, api_key=api_key)


async def _open_sse_and_get_session_endpoint(
    *,
    mcp_base_url: str,
    api_key: str,
    api_key_header: str,
    require_auth: bool,
    timeout_s: float,
) -> str:
    headers = {}
    if require_auth:
        headers[api_key_header] = api_key

    timeout = httpx.Timeout(timeout_s, connect=timeout_s, read=timeout_s)
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream("GET", f"{mcp_base_url}/sse", headers=headers, follow_redirects=True) as r:
            assert r.status_code == 200, r.text[:200]
            ctype = r.headers.get("content-type") or ""
            assert "text/event-stream" in ctype.lower()

            async def _read_until_data_line() -> str:
                async for line in r.aiter_lines():
                    if not line:
                        continue
                    if line.lower().startswith("data:"):
                        return line
                raise AssertionError("SSE stream ended before data line was received")

            data_line = await asyncio.wait_for(_read_until_data_line(), timeout=timeout_s)
            m = re.search(r"/messages\?session_id=([A-Fa-f0-9]+)", data_line)
            assert m, f"Expected session_id in SSE data line, got: {data_line}"
            return str(m.group(0)).strip()
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


@pytest.mark.asyncio
async def test_01_mcp_sse_auth_boundary(
    _managed_servers,
    mcp_base_url,
    api_key,
    mcp_client_api_key_header,
    mcp_require_client_api_key,
    limits: _Limits,
):
    timeout = httpx.Timeout(limits.op_timeout_s, connect=limits.op_timeout_s, read=limits.op_timeout_s)
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream("GET", f"{mcp_base_url}/sse", follow_redirects=True) as r:
            assert r.status_code == 200
            ctype = r.headers.get("content-type") or ""
            assert "text/event-stream" in ctype.lower()

            async def _first_line():
                async for line in r.aiter_lines():
                    if line:
                        return line
                return ""

            first = await asyncio.wait_for(_first_line(), timeout=float(limits.sse_first_event_timeout_s))
            assert api_key not in first

        async with client.stream("GET", f"{mcp_base_url}/sse", headers={mcp_client_api_key_header: api_key}, follow_redirects=True) as r2:
            assert r2.status_code == 200
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


@pytest.mark.asyncio
async def test_02_mcp_sse_emits_session_endpoint_quickly(
    _managed_servers,
    mcp_base_url,
    api_key,
    mcp_client_api_key_header,
    mcp_require_client_api_key,
    limits: _Limits,
):
    endpoint = await _open_sse_and_get_session_endpoint(
        mcp_base_url=mcp_base_url,
        api_key=api_key,
        api_key_header=mcp_client_api_key_header,
        require_auth=bool(mcp_require_client_api_key),
        timeout_s=float(limits.sse_first_event_timeout_s),
    )
    assert endpoint.startswith("/messages?session_id=")
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


@pytest.mark.asyncio
async def test_03_mcp_sse_connection_churn(
    _managed_servers,
    mcp_base_url,
    api_key,
    mcp_client_api_key_header,
    mcp_require_client_api_key,
    limits: _Limits,
):
    durations: List[float] = []
    for _ in range(max(1, limits.churn_connections)):
        t0 = time.time()
        _ = await _open_sse_and_get_session_endpoint(
            mcp_base_url=mcp_base_url,
            api_key=api_key,
            api_key_header=mcp_client_api_key_header,
            require_auth=bool(mcp_require_client_api_key),
            timeout_s=float(limits.op_timeout_s),
        )
        durations.append(time.time() - t0)

    avg = sum(durations) / max(1, len(durations))
    p95 = _p95(durations)
    assert avg <= limits.max_avg_s, f"MCP SSE churn avg too slow: avg={avg:.2f}s > {limits.max_avg_s:.2f}s"
    assert p95 <= limits.max_p95_s, f"MCP SSE churn p95 too slow: p95={p95:.2f}s > {limits.max_p95_s:.2f}s"
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


@pytest.mark.asyncio
async def test_04_mcp_messages_bounded_load(mcp_client: McpSession, limits: _Limits):
    sem = asyncio.Semaphore(max(1, limits.concurrency))
    durations: List[float] = []

    async def one_call(req_id: int) -> Dict[str, Any]:
        async with sem:
            t0 = time.time()
            resp = await mcp_jsonrpc(mcp_client, method="tools/list", req_id=req_id)
            durations.append(time.time() - t0)
            return resp

    tasks = [asyncio.create_task(one_call(i + 1)) for i in range(max(1, limits.iterations))]
    results = await asyncio.gather(*tasks)
    assert all(isinstance(r, dict) and ("result" in r or "error" in r) for r in results)
    assert all("error" not in r for r in results), f"Unexpected MCP JSON-RPC errors: {[r.get('error') for r in results if 'error' in r]}"

    avg = sum(durations) / max(1, len(durations))
    p95 = _p95(durations)
    assert avg <= limits.max_avg_s, f"MCP messages avg too slow: avg={avg:.2f}s > {limits.max_avg_s:.2f}s"
    assert p95 <= limits.max_p95_s, f"MCP messages p95 too slow: p95={p95:.2f}s > {limits.max_p95_s:.2f}s"
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


@pytest.mark.asyncio
async def test_05_mcp_sse_soak_with_periodic_messages(
    _managed_servers,
    mcp_base_url,
    api_key,
    mcp_client_api_key_header,
    mcp_require_client_api_key,
    limits: _Limits,
):
    headers = {}
    if mcp_require_client_api_key:
        headers[mcp_client_api_key_header] = api_key

    timeout = httpx.Timeout(
        limits.soak_seconds + limits.op_timeout_s,
        connect=limits.op_timeout_s,
        read=limits.soak_seconds + limits.op_timeout_s,
    )
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream("GET", f"{mcp_base_url}/sse", headers=headers, follow_redirects=True) as r:
            assert r.status_code == 200
            ctype = r.headers.get("content-type") or ""
            assert "text/event-stream" in ctype.lower()

            session_path = None
            async for line in r.aiter_lines():
                if line.lower().startswith("data:"):
                    m = re.search(r"/messages\?session_id=([A-Fa-f0-9]+)", line)
                    if m:
                        session_path = m.group(0)
                        break
            assert session_path, "Did not obtain MCP session_id from SSE stream"

            deadline = time.time() + limits.soak_seconds
            req_id = 1000
            while time.time() < deadline:
                req_id += 1
                payload = {"jsonrpc": "2.0", "id": req_id, "method": "tools/list", "params": {}}
                resp = await client.post(
                    f"{mcp_base_url}{session_path}",
                    json=payload,
                    headers={**headers, "Content-Type": "application/json"},
                    follow_redirects=True,
                )
                assert resp.status_code == 200
                data = resp.json() or {}
                assert "error" not in data, data
                await asyncio.sleep(limits.soak_interval_s)
