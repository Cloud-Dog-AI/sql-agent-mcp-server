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

"""ST1.4 - A2A Server Readiness (self-managed real service)."""

from __future__ import annotations

import asyncio
import inspect
import json
import os
from pathlib import Path
import subprocess
import time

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
        pytest.fail("ST1.4 requires --env with a valid env file")

    tmp_path = tmp_path_factory.mktemp("st14")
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
        pytest.fail(f"ST1.4 failed to start services:\nSTDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}")

    # Wait until websocket endpoint accepts TCP connections.
    ws_url = str(request.getfixturevalue("a2a_ws_url"))
    deadline = time.time() + min(float(test_timeout), 240.0)
    while time.time() < deadline:
        try:
            async def _probe():
                async with websockets.connect(ws_url, ping_interval=None):
                    return True
            asyncio.run(_probe())
            break
        except Exception:
            time.sleep(1)
    else:
        pytest.fail(f"ST1.4 A2A server did not become reachable at {ws_url}")

    try:
        yield
    finally:
        run_control(env_file, "force-stop-all", control_env=control_env, timeout_seconds=control_timeout)
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


@pytest.mark.asyncio
async def test_a2a_server_ping_requires_auth_when_enabled(
    _managed_servers,
    a2a_ws_url,
    a2a_require_client_api_key,
    api_key,
    a2a_client_api_key_header,
    test_timeout,
):
    if a2a_require_client_api_key:
        try:
            ws = await websockets.connect(a2a_ws_url, ping_interval=None)
            await ws.send(json.dumps({"action": "ping"}))
            await asyncio.wait_for(ws.recv(), timeout=float(test_timeout))
            assert False, "Unauthenticated A2A ping should not succeed"
        except Exception:
            assert True

    async with websockets.connect(
        a2a_ws_url,
        **_ws_connect_headers_kw({a2a_client_api_key_header: api_key}),
        ping_interval=None,
    ) as ws2:
        await ws2.send(json.dumps({"action": "ping"}))
        raw = await asyncio.wait_for(ws2.recv(), timeout=float(test_timeout))
        data = json.loads(raw)
        assert data.get("status") == "success"
        assert data.get("action") == "pong"
