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

"""ST1.9 - A2A Streaming / Load / Soak (self-managed real services)."""

from __future__ import annotations

import asyncio
import inspect
import json
import os
from pathlib import Path
import subprocess
import time
from dataclasses import dataclass
from typing import Any, Dict, List

import httpx
import pytest
import websockets
from tests.system.managed_stack import control_timeout_seconds, resolve_control_env_file, run_control
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.docker, pytest.mark.db, pytest.mark.slow, pytest.mark.heavy]



def _ws_connect_headers_kw(headers: dict[str, str]) -> dict[str, dict[str, str]]:
    """Return websocket header kwargs compatible across websockets versions."""
    try:
        sig = inspect.signature(websockets.connect)
        if "additional_headers" in sig.parameters:
            return {"additional_headers": headers}
    except Exception:
        pass
    return {"extra_headers": headers}

@pytest.fixture(scope="module")
def _managed_servers(request, tmp_path_factory, test_timeout):
    env_file = resolve_control_env_file(request.config.getoption("--env"))
    if not env_file:
        pytest.fail("ST1.9 requires --env with a valid env file")

    tmp_path = tmp_path_factory.mktemp("st19")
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
        pytest.fail(f"ST1.9 failed to start services:\nSTDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}")

    a2a_url = str(request.getfixturevalue("a2a_ws_url"))
    api_url = str(request.getfixturevalue("api_base_url")).rstrip("/")
    deadline = time.time() + min(float(test_timeout), 240.0)
    while time.time() < deadline:
        try:
            api_ok = httpx.get(f"{api_url}/health", timeout=5, follow_redirects=True).status_code == 200
            if api_ok:
                async def _probe() -> None:
                    async with websockets.connect(a2a_url, ping_interval=None):
                        return None

                asyncio.run(_probe())
                break
        except Exception:
            pass
        time.sleep(1)
    else:
        pytest.fail("ST1.9 services did not become reachable")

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
    churn_connections = test_config.get("test.a2a.churn_connections")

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
            ("test.a2a.churn_connections", churn_connections),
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
        churn_connections=int(churn_connections),
    )


async def _send_recv_once(
    *,
    ws_url: str,
    api_key_header: str,
    api_key: str,
    message: Dict[str, Any],
    timeout_s: float,
) -> Dict[str, Any]:
    async with websockets.connect(
        ws_url,
        **_ws_connect_headers_kw({api_key_header: api_key}),
        ping_interval=None,
    ) as ws:
        await ws.send(json.dumps(message))
        raw = await asyncio.wait_for(ws.recv(), timeout=float(timeout_s))
        return json.loads(raw)
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


@pytest.mark.asyncio
async def test_01_a2a_connection_churn(_managed_servers, a2a_ws_url, api_key, a2a_client_api_key_header, limits: _Limits):
    durations: List[float] = []
    for _ in range(max(1, limits.churn_connections)):
        t0 = time.time()
        resp = await _send_recv_once(
            ws_url=a2a_ws_url,
            api_key_header=a2a_client_api_key_header,
            api_key=api_key,
            message={"action": "ping"},
            timeout_s=float(limits.op_timeout_s),
        )
        assert resp.get("status") == "success"
        assert resp.get("action") == "pong"
        durations.append(time.time() - t0)

    avg = sum(durations) / max(1, len(durations))
    p95 = _p95(durations)
    assert avg <= limits.max_avg_s, f"A2A churn avg too slow: avg={avg:.2f}s > {limits.max_avg_s:.2f}s"
    assert p95 <= limits.max_p95_s, f"A2A churn p95 too slow: p95={p95:.2f}s > {limits.max_p95_s:.2f}s"
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


@pytest.mark.asyncio
async def test_02_a2a_bounded_load_ping(_managed_servers, a2a_ws_url, api_key, a2a_client_api_key_header, limits: _Limits):
    sem = asyncio.Semaphore(max(1, limits.concurrency))
    durations: List[float] = []

    async def one(i: int) -> Dict[str, Any]:
        async with sem:
            t0 = time.time()
            resp = await _send_recv_once(
                ws_url=a2a_ws_url,
                api_key_header=a2a_client_api_key_header,
                api_key=api_key,
                message={"action": "ping"},
                timeout_s=float(limits.op_timeout_s),
            )
            durations.append(time.time() - t0)
            return resp

    results = await asyncio.gather(*[asyncio.create_task(one(i)) for i in range(max(1, limits.iterations))])
    assert all(r.get("status") == "success" and r.get("action") == "pong" for r in results)

    avg = sum(durations) / max(1, len(durations))
    p95 = _p95(durations)
    assert avg <= limits.max_avg_s, f"A2A load avg too slow: avg={avg:.2f}s > {limits.max_avg_s:.2f}s"
    assert p95 <= limits.max_p95_s, f"A2A load p95 too slow: p95={p95:.2f}s > {limits.max_p95_s:.2f}s"
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


@pytest.mark.asyncio
async def test_03_a2a_websocket_soak_keepalive(_managed_servers, a2a_ws_url, api_key, a2a_client_api_key_header, limits: _Limits):
    async with websockets.connect(
        a2a_ws_url,
        **_ws_connect_headers_kw({a2a_client_api_key_header: api_key}),
        ping_interval=None,
    ) as ws:
        deadline = time.time() + limits.soak_seconds
        while time.time() < deadline:
            await ws.send(json.dumps({"action": "ping"}))
            raw = await asyncio.wait_for(ws.recv(), timeout=float(limits.op_timeout_s))
            resp = json.loads(raw)
            assert resp.get("status") == "success"
            assert resp.get("action") == "pong"
            await asyncio.sleep(limits.soak_interval_s)
