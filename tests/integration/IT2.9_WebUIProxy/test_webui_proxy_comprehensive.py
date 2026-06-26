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
IT2.9 - Web UI Proxy Comprehensive (RULES-aligned)

End-to-end verification that the Web UI acts as a strict proxy to the API server:
- Response status codes are preserved for key endpoints
- Core payload shapes match between direct API calls and proxied Web UI calls
"""

# Covers: FR-52
# Covers: FR-55
# Covers: FR-61
# Covers: FR-62
# Covers: FR-63

import os
from pathlib import Path
import subprocess
import time

import httpx

from tests.application.AT2_SHARED_WEB_HELPER import login_webui_json
from tests.integration.managed_stack_helper import (
    build_control_env,
    is_externally_managed_local_env,
    is_remote_env,
    run_server_control,
)
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.db, pytest.mark.mcp, pytest.mark.slow]


def _resolve_api_ready_timeout(*, test_timeout: float) -> float:
    override = os.getenv("CLOUD_DOG__TEST__WEBUI_PROXY__API_READY_TIMEOUT")
    if override:
        try:
            return max(1.0, float(override))
        except ValueError:
            pass
    return max(1.0, float(test_timeout))


def _wait_api_contract_ready(*, api_base_url: str, api_key: str, timeout_s: float) -> None:
    start = time.time()
    last_health = None
    headers = {"X-API-Key": api_key}
    with httpx.Client(timeout=10.0) as client:
        while True:
            try:
                health = client.get(f"{api_base_url}/health")
                if health.status_code == 200:
                    last_health = health.json() or {}

                status = client.get(f"{api_base_url}/status", headers=headers)
                context = client.get(f"{api_base_url}/context/full", headers=headers)
                openapi = client.get(f"{api_base_url}/openapi.json", headers=headers)
                if status.status_code == 200 and context.status_code == 200 and openapi.status_code == 200:
                        return
            except httpx.HTTPError:
                pass

            if time.time() - start > timeout_s:
                progress_hint = ""
                if isinstance(last_health, dict):
                    status = str(last_health.get("status") or "")
                    progress = last_health.get("progress")
                    message = str(last_health.get("message") or "")
                    progress_hint = f" last_health_status={status} progress={progress} message={message}"
                raise AssertionError(
                    f"Timed out waiting for IT2.9 API contract endpoints at {api_base_url} after {timeout_s:.0f}s;"
                    f"{progress_hint}"
                )
            time.sleep(1)


def _wait_web_ready(*, web_base_url: str, timeout_s: float) -> None:
    start = time.time()
    last_error = ""
    with httpx.Client(timeout=10.0, follow_redirects=True) as client:
        while True:
            try:
                r = client.get(f"{web_base_url}/login")
                if r.status_code in (200, 302, 307):
                    return
                last_error = f"status={r.status_code}"
            except httpx.HTTPError as exc:
                last_error = str(exc)

            if time.time() - start > timeout_s:
                raise AssertionError(
                    f"Timed out waiting for Web UI reachability at {web_base_url}/login after {timeout_s:.0f}s;"
                    f" last_error={last_error}"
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
def _managed_stack_for_it29(resolved_env_file, api_base_url, api_key, web_base_url, test_timeout):
    """Run IT2.9 against a managed local stack so tier ordering does not affect reachability."""
    api_base = str(api_base_url).rstrip("/")
    if is_remote_env(resolved_env_file=resolved_env_file, api_base_url=api_base):
        _wait_api_contract_ready(
            api_base_url=api_base_url,
            api_key=api_key,
            timeout_s=_resolve_api_ready_timeout(test_timeout=float(test_timeout)),
        )
        _wait_web_ready(web_base_url=web_base_url, timeout_s=min(float(test_timeout), 240.0))
        yield
        return

    if is_externally_managed_local_env(resolved_env_file=resolved_env_file):
        _wait_api_contract_ready(
            api_base_url=api_base_url,
            api_key=api_key,
            timeout_s=_resolve_api_ready_timeout(test_timeout=float(test_timeout)),
        )
        _wait_web_ready(web_base_url=web_base_url, timeout_s=min(float(test_timeout), 240.0))
        yield
        return

    control_env = build_control_env(pid_subdir="working/it2_9/.pids", preserve_cache_dirs=False)
    started = run_server_control(resolved_env_file, "start-all", control_env=control_env)
    if started.returncode != 0:
        pytest.fail(
            "IT2.9 setup failed to start local stack.\n"
            f"STDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}"
        )

    _wait_api_contract_ready(
        api_base_url=api_base_url,
        api_key=api_key,
        timeout_s=_resolve_api_ready_timeout(test_timeout=float(test_timeout)),
    )
    _wait_web_ready(web_base_url=web_base_url, timeout_s=min(float(test_timeout), 240.0))

    yield
@pytest.mark.IT
@pytest.mark.webui
@pytest.mark.req("FR-52")  # W28E-1806A semantic binding: archived probe semantic binding


def test_web_proxy_matches_api_for_core_endpoints(
    api_base_url,
    api_key,
    web_base_url,
    web_username,
    web_password,
    test_config,
    test_timeout,
):
    timeout = float(test_timeout)

    # Web UI proxies to this API base URL (not necessarily the same as api_server.url in the env).
    api_proxy_target = test_config.get("web_server.api_base_url") or api_base_url
    api_proxy_target = str(api_proxy_target).rstrip("/")

    # Direct API calls (ground truth)
    api = httpx.Client(timeout=timeout, follow_redirects=True)
    api_headers = {"X-API-Key": api_key}

    api_status = api.get(f"{api_proxy_target}/status", headers=api_headers)
    assert api_status.status_code == 200

    api_context = api.get(f"{api_proxy_target}/context/full", headers=api_headers)
    assert api_context.status_code == 200

    api_spec = api.get(f"{api_proxy_target}/openapi.json", headers=api_headers)
    assert api_spec.status_code == 200

    # Server status endpoints used by Web UI panels must be API-driven
    api_mcp = api.get(f"{api_proxy_target}/servers/mcp/status", headers=api_headers)
    assert api_mcp.status_code == 200
    api_a2a = api.get(f"{api_proxy_target}/servers/a2a/status", headers=api_headers)
    assert api_a2a.status_code == 200

    # Web UI proxied calls
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=timeout,
    )

    web_status = session.client.get(f"{web_base_url}/api/status")
    assert web_status.status_code == 200
    assert isinstance(web_status.json(), dict)

    web_context = session.client.get(f"{web_base_url}/api/context/full")
    assert web_context.status_code == 200
    web_ctx = web_context.json() or {}
    assert isinstance(web_ctx.get("tables"), list)

    web_spec = session.client.get(f"{web_base_url}/openapi.json")
    assert web_spec.status_code == 200
    assert isinstance(web_spec.json(), dict)

    web_mcp = session.client.get(f"{web_base_url}/api/servers/mcp/status")
    web_a2a = session.client.get(f"{web_base_url}/api/servers/a2a/status")
    assert web_mcp.status_code == 200
    assert web_a2a.status_code == 200
    assert (web_mcp.json() or {}).get("running") == (api_mcp.json() or {}).get("running")
    assert (web_a2a.json() or {}).get("running") == (api_a2a.json() or {}).get("running")

    # Status code passthrough for not-found resources
    missing_job_id = "JOB-DOESNOTEXIST"
    api_missing = api.get(f"{api_base_url}/jobs/{missing_job_id}", headers=api_headers)
    web_missing = session.client.get(f"{web_base_url}/api/jobs/{missing_job_id}")
    assert api_missing.status_code == web_missing.status_code
    assert api_missing.status_code == 404

    session.client.close()
    api.close()
