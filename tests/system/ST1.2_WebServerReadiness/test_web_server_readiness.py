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

"""ST1.2 - Web Server Readiness (self-managed real service)."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
from tests.integration.managed_stack_helper import is_externally_managed_local_env
import time

import httpx
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.docker, pytest.mark.db, pytest.mark.slow, pytest.mark.heavy]



def _normalise_env_option(raw_env: object) -> str:
    if raw_env is None:
        return ""
    if isinstance(raw_env, (list, tuple)):
        for item in raw_env:
            text = str(item or "").strip()
            if text:
                return text.split(",", 1)[0].strip()
        return ""
    text = str(raw_env or "").strip()
    if not text:
        return ""
    return text.split(",", 1)[0].strip()


def _resolve_control_env_file(raw_env: object) -> str:
    selected = _normalise_env_option(raw_env)
    if not selected:
        return ""

    env_path = Path(selected)
    if not env_path.exists():
        return ""

    # Pass the original control profile through to server_control.sh.
    # The control script resolves LOCAL_DOCKER_SOURCE_ENV itself and preserves
    # the explicit --env chain for child services.
    return str(env_path)


def _run_control(
    env_file: str,
    action: str,
    *,
    control_env: dict[str, str],
    timeout_seconds: float = 300.0,
) -> subprocess.CompletedProcess:
    if action in {"force-stop-all", "start-all"} and is_externally_managed_local_env(
        resolved_env_file=env_file,
    ):
        return subprocess.CompletedProcess(
            ["./server_control.sh", "--env", env_file, action],
            0,
            "",
            "",
        )

    return subprocess.run(
        ["./server_control.sh", "--env", env_file, action],
        capture_output=True,
        text=True,
        env=control_env,
        timeout=timeout_seconds,
    )


@pytest.fixture(scope="module")
def _managed_servers(request, tmp_path_factory, test_timeout):
    env_file = _resolve_control_env_file(request.config.getoption("--env"))
    if not env_file:
        pytest.fail("ST1.2 requires --env with a valid env file")

    tmp_path = tmp_path_factory.mktemp("st12")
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
    # This readiness test only needs the managed stack to come up enough to
    # expose the web surface; do not block the stack on a long API rebuild.
    control_env["API_MAX_WAIT"] = "0"

    control_timeout = max(300.0, min(float(test_timeout), 1800.0))

    _run_control(env_file, "force-stop-all", control_env=control_env, timeout_seconds=control_timeout)
    started = _run_control(env_file, "start-all", control_env=control_env, timeout_seconds=control_timeout)
    if started.returncode != 0:
        pytest.fail(f"ST1.2 failed to start services:\nSTDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}")

    web_url = str(request.getfixturevalue("web_base_url")).rstrip("/")
    deadline = time.time() + min(float(test_timeout), 240.0)
    while time.time() < deadline:
        try:
            r = httpx.get(f"{web_url}/health", timeout=5, follow_redirects=True)
            if r.status_code == 200:
                break
        except Exception:
            pass
        time.sleep(1)
    else:
        pytest.fail(f"ST1.2 web server did not become reachable at {web_url}/health")

    try:
        yield
    finally:
        _run_control(env_file, "force-stop-all", control_env=control_env, timeout_seconds=control_timeout)
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


def test_web_server_health_endpoint(_managed_servers, web_base_url, test_timeout):
    r = httpx.get(f"{web_base_url}/health", timeout=float(test_timeout), follow_redirects=True)
    assert r.status_code == 200
    payload = r.json() or {}
    assert payload.get("status") == "healthy"
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


def test_web_server_enforces_auth_on_home_and_proxy(_managed_servers, web_base_url, test_timeout):
    r = httpx.get(f"{web_base_url}/home", timeout=float(test_timeout), follow_redirects=False)
    assert r.status_code in (302, 307)
    assert (r.headers.get("location") or "").startswith("/login")

    r2 = httpx.get(f"{web_base_url}/api/v1/status", timeout=float(test_timeout), follow_redirects=False)
    assert r2.status_code == 401
