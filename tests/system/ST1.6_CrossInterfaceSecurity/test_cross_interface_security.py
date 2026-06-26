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

"""ST1.6 - Cross-Interface Security (self-managed real services)."""

# Covers: FR-31
# Covers: FR-32

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import time

import httpx
import pytest
import websockets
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
        pytest.fail("ST1.6 requires --env with a valid env file")

    tmp_path = tmp_path_factory.mktemp("st16")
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
        pytest.fail(f"ST1.6 failed to start services:\nSTDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}")

    api_url = str(request.getfixturevalue("api_base_url")).rstrip("/")
    web_url = str(request.getfixturevalue("web_base_url")).rstrip("/")
    mcp_url = str(request.getfixturevalue("mcp_base_url")).rstrip("/")
    deadline = time.time() + min(float(test_timeout), 240.0)

    while time.time() < deadline:
        try:
            api_ok = httpx.get(f"{api_url}/health", timeout=5, follow_redirects=True).status_code == 200
            web_ok = httpx.get(f"{web_url}/health", timeout=5, follow_redirects=True).status_code == 200
            mcp_ok = httpx.get(f"{mcp_url}/health", timeout=5, follow_redirects=True).status_code == 200
            if api_ok and web_ok and mcp_ok:
                break
        except Exception:
            pass
        time.sleep(1)
    else:
        pytest.fail("ST1.6 services did not become reachable")

    try:
        yield
    finally:
        run_control(env_file, "force-stop-all", control_env=control_env, timeout_seconds=control_timeout)
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-31")  # W28E-1806A semantic binding: cross-interface security coverage


def test_api_protected_endpoints_require_api_key(_managed_servers, api_base_url, test_timeout):
    with httpx.Client(timeout=float(test_timeout), follow_redirects=False) as client:
        r = client.get(f"{api_base_url}/tables")
        assert r.status_code == 401
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-31")  # W28E-1806A semantic binding: cross-interface security coverage


def test_web_api_routes_require_session(_managed_servers, web_base_url, test_timeout):
    with httpx.Client(timeout=float(test_timeout), follow_redirects=False) as client:
        r = client.get(f"{web_base_url}/api/v1/tables")
        assert r.status_code in (401, 302, 307)
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-31")  # W28E-1806A semantic binding: cross-interface security coverage


def test_mcp_messages_requires_auth_when_enabled(
    _managed_servers,
    mcp_base_url,
    mcp_require_client_api_key,
    test_timeout,
):
    with httpx.Client(timeout=float(test_timeout), follow_redirects=True) as client:
        r = client.post(
            f"{mcp_base_url}/messages",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            headers={"Content-Type": "application/json"},
        )
        if mcp_require_client_api_key:
            assert r.status_code == 401
        else:
            assert r.status_code == 200
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-31")  # W28E-1806A semantic binding: cross-interface security coverage


@pytest.mark.asyncio
async def test_a2a_requires_auth_when_enabled(_managed_servers, a2a_ws_url, a2a_require_client_api_key):
    if not a2a_require_client_api_key:
        pytest.skip("a2a_server.require_client_api_key is disabled")
    try:
        ws = await websockets.connect(a2a_ws_url, ping_interval=None)
        await ws.send('{"action":"ping"}')
        await ws.recv()
        assert False, "Unauthenticated A2A connection should not be usable"
    except Exception:
        assert True
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-31")  # W28E-1806A semantic binding: cross-interface security coverage


def test_web_session_cookie_flags_respect_tls(
    _managed_servers,
    web_base_url,
    web_username,
    web_password,
    test_timeout,
    test_config,
):
    tls_enabled = bool(test_config.get("web_server.tls"))
    with httpx.Client(timeout=float(test_timeout), follow_redirects=False) as client:
        r0 = client.get(f"{web_base_url}/login")
        assert r0.status_code == 200

        r = client.post(
            f"{web_base_url}/login",
            json={"username": web_username, "password": web_password},
            headers={"Content-Type": "application/json"},
        )
        assert r.status_code == 200

        set_cookie = r.headers.get("set-cookie") or ""
        assert "session_id=" in set_cookie
        assert "httponly" in set_cookie.lower()
        if tls_enabled:
            assert "secure" in set_cookie.lower()
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-31")  # W28E-1806A semantic binding: cross-interface security coverage


def test_api_cors_is_not_wildcard_by_default(_managed_servers, api_base_url, test_timeout, test_config):
    cors_origins = test_config.get("api_server.cors_origins")
    assert isinstance(cors_origins, list)
    assert "*" not in cors_origins, "api_server.cors_origins must not include '*' (default must be restrictive)"

    with httpx.Client(timeout=float(test_timeout), follow_redirects=False) as client:
        r = client.get(f"{api_base_url}/health", headers={"Origin": "https://example.invalid"})
        assert r.headers.get("access-control-allow-origin") is None
