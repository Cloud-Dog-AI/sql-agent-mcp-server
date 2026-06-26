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

"""ST1.13 - Audit log file creation from real API calls."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
from tests.integration.managed_stack_helper import is_externally_managed_local_env
import time

import pytest
import requests
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.docker, pytest.mark.db, pytest.mark.slow, pytest.mark.heavy]



def _headers(api_key: str) -> dict[str, str]:
    return {"X-API-Key": str(api_key), "Content-Type": "application/json"}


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


@pytest.fixture(scope="function")
def _managed_servers(request, tmp_path, test_timeout):
    env_file = _resolve_control_env_file(request.config.getoption("--env"))
    if not env_file:
        pytest.fail("ST1.13 requires --env with a valid env file")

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
    # This audit test only needs the managed stack up enough to serve query
    # traffic; do not block startup on a long background API rebuild.
    control_env["API_MAX_WAIT"] = "0"

    control_timeout = max(300.0, min(float(test_timeout), 1800.0))

    _run_control(env_file, "force-stop-all", control_env=control_env, timeout_seconds=control_timeout)
    started = _run_control(env_file, "start-all", control_env=control_env, timeout_seconds=control_timeout)
    if started.returncode != 0:
        pytest.fail(f"ST1.13 failed to start services:\nSTDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}")

    api_base_url = str(request.getfixturevalue("api_base_url")).rstrip("/")
    deadline = time.time() + min(float(test_timeout), 240.0)
    last_err = ""
    while time.time() < deadline:
        try:
            r = requests.get(f"{api_base_url}/health", timeout=5)
            if r.status_code == 200:
                break
        except Exception as exc:
            last_err = str(exc)
        time.sleep(1)
    else:
        pytest.fail(f"ST1.13 API did not become reachable at {api_base_url}/health (last_error={last_err})")

    try:
        yield
    finally:
        _run_control(env_file, "force-stop-all", control_env=control_env, timeout_seconds=control_timeout)


def _wait_for_health(api_base_url: str, timeout_seconds: float) -> dict:
    deadline = time.time() + float(timeout_seconds)
    last: dict = {}
    while time.time() < deadline:
        try:
            r = requests.get(f"{str(api_base_url).rstrip('/')}/health", timeout=5)
            if r.status_code == 200:
                last = r.json() or {}
                return last
        except Exception:
            pass
        time.sleep(1)
    return last
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


def test_audit_log_created_for_query_execution(_managed_servers, api_base_url, api_key, test_config, test_timeout):
    health_payload = _wait_for_health(api_base_url, timeout_seconds=min(float(test_timeout), 60.0))

    audit_path = Path(str(test_config.get("log.audit_log_file", "./logs/audit.log.jsonl")))
    before_size = audit_path.stat().st_size if audit_path.exists() else 0

    resp = requests.post(
        f"{str(api_base_url).rstrip('/')}/query",
        headers=_headers(api_key),
        json={"question": "List 1 country and 1 score.", "use_history": False},
        timeout=30,
    )
    assert resp.status_code in (200, 201, 503), resp.text[:300]

    deadline = time.time() + 15
    while time.time() < deadline:
        if audit_path.exists() and audit_path.stat().st_size > before_size:
            break
        time.sleep(0.5)

    assert audit_path.exists(), f"Audit file not created: {audit_path}"
    assert audit_path.stat().st_size > before_size, "Audit file did not grow after query"

    lines = [line for line in audit_path.read_text(encoding="utf-8", errors="ignore").splitlines() if line.strip()]
    records = [json.loads(line) for line in lines[-80:]]
    matches = [
        rec
        for rec in records
        if rec.get("event_type") == "tool.call"
        and ((rec.get("details") or {}).get("tool") == "query_database")
        and int((rec.get("details") or {}).get("status_code") or -1) == int(resp.status_code)
    ]
    assert matches, (
        f"No matching query_database tool.call record for HTTP {resp.status_code}. "
        f"health_ready={(health_payload or {}).get('ready')}"
    )
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


def test_audit_log_created_for_web_login_logout(_managed_servers, web_base_url, web_username, web_password, test_config):
    audit_path = Path(str(test_config.get("log.audit_log_file", "./logs/audit.log.jsonl")))
    before_size = audit_path.stat().st_size if audit_path.exists() else 0

    client = requests.Session()
    login = client.post(
        f"{str(web_base_url).rstrip('/')}/login",
        json={"username": str(web_username), "password": str(web_password)},
        timeout=30,
    )
    assert login.status_code == 200, login.text[:300]

    logout = client.get(
        f"{str(web_base_url).rstrip('/')}/logout",
        timeout=30,
        allow_redirects=False,
    )
    assert logout.status_code == 302

    deadline = time.time() + 20
    while time.time() < deadline:
        if audit_path.exists() and audit_path.stat().st_size > before_size:
            break
        time.sleep(0.5)

    assert audit_path.exists(), f"Audit file not created: {audit_path}"
    lines = [line for line in audit_path.read_text(encoding="utf-8", errors="ignore").splitlines() if line.strip()]
    records = [json.loads(line) for line in lines[-120:]]

    auth_records = [
        rec
        for rec in records
        if rec.get("event_type") in {"security.login", "security.logout"}
    ]
    assert auth_records, "Expected structured login/logout audit events"

    event_types = {rec.get("event_type") for rec in auth_records}
    assert "security.login" in event_types
    assert "security.logout" in event_types

    for record in auth_records:
        assert record.get("correlation_id")
        assert record.get("service")
        assert record.get("service_instance")
        assert record.get("actor")
        assert record.get("action")
        assert record.get("outcome")
        assert record.get("target")
        details = record.get("details") or {}
        assert "client_ip" in details
        assert "status_code" in details
