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
IT2.15 - API Readiness Contract (RULES-aligned)

Goal:
- Ensure /query (and /query-sync) return HTTP 503 when the server is not ready,
  instead of HTTP 200 with job_id=null / success=false.

Constraints:
- Use real running servers.
- Use server_control.sh for restarts.
- Config driven via --env (no hardcoded URLs/keys).
"""

from __future__ import annotations

import os
import socket
import subprocess
import time
from pathlib import Path

import pytest
import requests

from tests.conftest import resolve_env_file_path
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.db, pytest.mark.llm, pytest.mark.mcp, pytest.mark.slow, pytest.mark.heavy]



def _wait_until(deadline_s: float, interval_s: float = 0.5):
    start = time.time()
    while True:
        yield time.time() - start
        if time.time() - start >= deadline_s:
            break
        time.sleep(interval_s)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _parse_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in raw:
            continue
        k, _, v = raw.partition("=")
        out[k.strip()] = v.strip()
    return out


def _tail_file(path: Path, max_lines: int = 80) -> str:
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        return "\n".join(lines[-max_lines:])
    except Exception:
        return ""


def _build_isolated_api_env(base_env_file: str, tmp_path: Path) -> tuple[Path, str, str, Path]:
    """
    Build a dedicated env profile for IT2.15 so restart/stop ownership is fully under test control.

    This isolates API port/PID/log ownership for the test, while inheriting DB/LLM settings
    from the selected --env profile so startup behavior is realistic.
    """
    base_path = Path(base_env_file)
    kv = _parse_env_file(base_path)

    api_key = str(
        kv.get("CLOUD_DOG__API_SERVER__API_KEY")
        or kv.get("CLOUD_DOG__MCP_SERVER__API_KEY")
        or "12345678"
    )

    port = _find_free_port()
    api_url = f"http://localhost:{port}"
    log_path = (tmp_path / "it215_api.log").resolve()
    cache_dir = (tmp_path / "cache").resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)

    out = dict(kv)
    for tls_key in ("REQUESTS_CA_BUNDLE", "SSL_CERT_FILE", "CURL_CA_BUNDLE", "CLOUD_DOG__TLS__CA_BUNDLE"):
        out.pop(tls_key, None)

    # Preserve the full control profile, including LOCAL_DOCKER_SOURCE_ENV and
    # any upstream DB/LLM/Web credentials, then override only the API-specific
    # settings needed for this isolated readiness probe.
    out["CLOUD_DOG__APP__SERVER_NAME"] = "localhost"
    out["CLOUD_DOG__API_SERVER__ENABLED"] = "true"
    out["CLOUD_DOG__API_SERVER__HOST"] = "0.0.0.0"
    out["CLOUD_DOG__API_SERVER__PORT"] = str(port)
    out["CLOUD_DOG__API_SERVER__URL"] = api_url
    out["CLOUD_DOG__API_SERVER__API_KEY"] = api_key
    out["CLOUD_DOG__WEB_SERVER__ENABLED"] = "false"
    out["CLOUD_DOG__MCP_SERVER__ENABLED"] = "false"
    out["CLOUD_DOG__A2A_SERVER__ENABLED"] = "false"
    out["CLOUD_DOG__LOG__API_SERVER_LOG"] = str(log_path)
    out["CLOUD_DOG__APP__CACHEFOLDER"] = str(cache_dir)
    out["CLOUD_DOG__CONTEXT__CACHE_DIR"] = str(cache_dir)
    out["CLOUD_DOG__CONTEXT__SKIP_ON_STARTUP"] = "false"
    out["CLOUD_DOG__CONTEXT__FORCE_REGENERATE"] = "false"

    env_path = tmp_path / "it215.env"
    env_path.write_text("\n".join(f"{k}={v}" for k, v in out.items()) + "\n", encoding="utf-8")
    return env_path, api_url, api_key, log_path


def _restart_api_with_recovery(project_root: Path, env_file: str, control_env: dict[str, str]) -> None:
    cmd = ["./server_control.sh", "--env", env_file, "restart", "api"]
    run_env = {k: v for k, v in os.environ.items() if not k.startswith("CLOUD_DOG__")}
    run_env.update(control_env)

    r = subprocess.run(cmd, cwd=project_root, capture_output=True, text=True, env=run_env)
    if r.returncode == 0:
        return

    merged = f"{r.stdout}\n{r.stderr}".lower()
    recoverable = ("port", "occupied", "force-stop api", "pid invalid")
    if any(marker in merged for marker in recoverable):
        force = subprocess.run(
            ["./server_control.sh", "--env", env_file, "force-stop", "api"],
            cwd=project_root,
            capture_output=True,
            text=True,
            env=run_env,
        )
        if force.returncode != 0:
            print(force.stdout)
            print(force.stderr)
            pytest.fail("Failed force-stop recovery for API restart")

        retry = subprocess.run(cmd, cwd=project_root, capture_output=True, text=True, env=run_env)
        if retry.returncode == 0:
            return
        print(retry.stdout)
        print(retry.stderr)
        pytest.fail("Failed to restart API server via server_control.sh after force-stop recovery")

    print(r.stdout)
    print(r.stderr)
    pytest.fail("Failed to restart API server via server_control.sh")


def _stop_api(project_root: Path, env_file: str, control_env: dict[str, str]) -> None:
    run_env = {k: v for k, v in os.environ.items() if not k.startswith("CLOUD_DOG__")}
    run_env.update(control_env)
    subprocess.run(
        ["./server_control.sh", "--env", env_file, "force-stop", "api"],
        cwd=project_root,
        env=run_env,
        capture_output=True,
        text=True,
    )
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_query_returns_503_until_ready(pytestconfig, test_config, api_key, test_timeout, tmp_path):
    base_env = resolve_env_file_path(pytestconfig.getoption("--env"))
    assert base_env, "CRITICAL ERROR: --env parameter is REQUIRED"

    isolated_env, api_local, isolated_api_key, api_log_path = _build_isolated_api_env(base_env, tmp_path)
    project_root = Path(__file__).resolve().parents[3]

    # Isolate PID files so this test never interferes with external/runtime-managed servers.
    control_env = {
        "CLOUD_DOG_SERVER_PID_DIR": str((tmp_path / ".pids").resolve()),
        "INITIAL_WAIT": "1",
        "API_MAX_WAIT": "45",
        "MAX_WAIT": "45",
    }

    try:
        _restart_api_with_recovery(project_root, str(isolated_env), control_env)

        saw_503 = False
        accepted_while_ready = False
        last_status = None
        last_body = None

        headers = {"X-API-Key": str(isolated_api_key), "Content-Type": "application/json"}
        payload = {"question": "Return 1 row from any table.", "use_history": False}

        probe_window_s = min(45.0, max(20.0, float(test_timeout) / 8.0))
        for _elapsed in _wait_until(deadline_s=probe_window_s, interval_s=0.5):
            health_ready = None
            try:
                h = requests.get(
                    f"{api_local}/health",
                    headers={"X-API-Key": str(isolated_api_key)},
                    timeout=5,
                )
                if h.status_code == 200:
                    health_ready = bool((h.json() or {}).get("ready"))
            except Exception:
                health_ready = None

            try:
                resp = requests.post(f"{api_local}/query", headers=headers, json=payload, timeout=6)
                last_status = resp.status_code
                last_body = (resp.text or "")[:300]
                if resp.status_code == 503:
                    saw_503 = True
                    break

                if resp.status_code in (200, 201):
                    if health_ready is not True:
                        pytest.fail("/query accepted before /health reported ready=true")
                    body = resp.json() or {}
                    assert isinstance(body.get("job_id"), str) and body["job_id"].startswith("JOB-")
                    accepted_while_ready = True
                    break

                pytest.fail(f"Unexpected /query status during readiness gate check: {resp.status_code} body={last_body}")
            except requests.RequestException as e:
                last_status = None
                last_body = str(e)[:300]

        assert (saw_503 or accepted_while_ready), (
            "Neither observed startup 503 nor verified immediate-ready acceptance "
            f"(last_status={last_status}, last={last_body})\n"
            f"API log tail:\n{_tail_file(api_log_path)}"
        )
    finally:
        _stop_api(project_root, str(isolated_env), control_env)
