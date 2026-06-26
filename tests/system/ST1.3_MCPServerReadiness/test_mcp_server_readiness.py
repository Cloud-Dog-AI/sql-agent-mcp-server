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

"""ST1.3 - MCP Server Readiness (self-managed real service)."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import time

import httpx
import pytest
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
        pytest.fail("ST1.3 requires --env with a valid env file")

    tmp_path = tmp_path_factory.mktemp("st13")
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
        pytest.fail(f"ST1.3 failed to start services:\nSTDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}")

    mcp_url = str(request.getfixturevalue("mcp_base_url")).rstrip("/")
    deadline = time.time() + min(float(test_timeout), 240.0)
    while time.time() < deadline:
        try:
            r = httpx.get(f"{mcp_url}/health", timeout=5, follow_redirects=True)
            if r.status_code == 200:
                break
        except Exception:
            pass
        time.sleep(1)
    else:
        pytest.fail(f"ST1.3 MCP server did not become reachable at {mcp_url}/health")

    try:
        yield
    finally:
        run_control(env_file, "force-stop-all", control_env=control_env, timeout_seconds=control_timeout)
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


def test_mcp_server_health_endpoint(_managed_servers, mcp_base_url, test_timeout):
    r = httpx.get(f"{mcp_base_url}/health", timeout=float(test_timeout), follow_redirects=True)
    assert r.status_code == 200
    payload = r.json() or {}
    assert payload.get("status") in ("healthy", "degraded")
    assert "mcp_server" in payload
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


def test_mcp_server_messages_auth_and_tools_list(
    _managed_servers,
    mcp_base_url,
    api_key,
    mcp_client_api_key_header,
    mcp_require_client_api_key,
    test_timeout,
):
    r = httpx.post(
        f"{mcp_base_url}/messages",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        timeout=float(test_timeout),
        follow_redirects=True,
    )
    if mcp_require_client_api_key:
        assert r.status_code == 401
    else:
        assert r.status_code == 200

    r2 = httpx.post(
        f"{mcp_base_url}/messages",
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        headers={mcp_client_api_key_header: api_key, "Content-Type": "application/json"},
        timeout=float(test_timeout),
        follow_redirects=True,
    )
    assert r2.status_code == 200
    payload = r2.json() or {}
    assert "result" in payload
    assert "tools" in (payload.get("result") or {})
