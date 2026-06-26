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

"""ST-NEW-01/ST-NEW-02 - Server lifecycle controls (stop/restart)."""

# Covers: FR-77
# Covers: FR-78
# Covers: FR-79
# Covers: FR-80

from __future__ import annotations

import os
import socket
import subprocess
from pathlib import Path

import pytest

from tests.conftest import resolve_env_file_path
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.db, pytest.mark.mcp, pytest.mark.slow]



PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _port_listening(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", int(port))) == 0


def _parse_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in raw:
            continue
        k, _, v = raw.partition("=")
        out[k.strip()] = v.strip()
    return out


def _build_isolated_env(base_env_file: str, tmp_path: Path) -> tuple[Path, int]:
    kv = _parse_env_file(Path(base_env_file))
    port = _find_free_port()
    api_url = f"http://localhost:{port}"
    cache_dir = (tmp_path / "cache").resolve()

    out = dict(kv)
    for tls_key in ("REQUESTS_CA_BUNDLE", "SSL_CERT_FILE", "CURL_CA_BUNDLE", "CLOUD_DOG__TLS__CA_BUNDLE"):
        out.pop(tls_key, None)

    out["CLOUD_DOG__APP__SERVER_NAME"] = "localhost"
    out["CLOUD_DOG__API_SERVER__ENABLED"] = "true"
    out["CLOUD_DOG__WEB_SERVER__ENABLED"] = "false"
    out["CLOUD_DOG__MCP_SERVER__ENABLED"] = "false"
    out["CLOUD_DOG__A2A_SERVER__ENABLED"] = "false"
    out["CLOUD_DOG__API_SERVER__HOST"] = "0.0.0.0"
    out["CLOUD_DOG__API_SERVER__PORT"] = str(port)
    out["CLOUD_DOG__API_SERVER__URL"] = api_url
    out["CLOUD_DOG__APP__CACHEFOLDER"] = str(cache_dir)
    out["CLOUD_DOG__CONTEXT__CACHE_DIR"] = str(cache_dir)
    out["CLOUD_DOG__DB__INCLUDE_TABLES_LIMIT"] = "1"
    out["CLOUD_DOG__SKIP_FIELD_ANALYSIS"] = "true"
    out["CLOUD_DOG__DB__FIELD_ANALYSIS_ENABLED"] = "false"
    out["CLOUD_DOG__DB__STARTUP_METADATA_GENERATION"] = "false"
    out["CLOUD_DOG__CONTEXT__AUTO_REFRESH"] = "false"

    env_path = tmp_path / "st_server_lifecycle.env"
    env_path.write_text("\n".join(f"{k}={v}" for k, v in out.items()) + "\n", encoding="utf-8")
    return env_path, port


def _run_control(env_file: Path, action: str, *, control_env: dict[str, str]) -> subprocess.CompletedProcess:
    run_env = {k: v for k, v in os.environ.items() if not k.startswith("CLOUD_DOG__")}
    run_env.update(control_env)
    return subprocess.run(
        ["./server_control.sh", "--env", str(env_file), action, "api"],
        cwd=PROJECT_ROOT,
        env=run_env,
        capture_output=True,
        text=True,
    )


def _control_env(tmp_path: Path) -> dict[str, str]:
    return {
        "CLOUD_DOG_SERVER_PID_DIR": str((tmp_path / ".pids").resolve()),
        "REAP_STRAY_SCRIPT_PROCESSES": "false",
        "INITIAL_WAIT": "1",
        "API_MAX_WAIT": "25",
        "MAX_WAIT": "25",
        "SHUTDOWN_WAIT": "15",
    }
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-77")  # W28E-1806A semantic binding: server lifecycle control coverage


def test_st_new_01_server_stop_graceful_shutdown(pytestconfig, tmp_path):
    base_env = resolve_env_file_path(pytestconfig.getoption("--env"))
    assert base_env, "CRITICAL ERROR: --env parameter is REQUIRED"

    env_file, port = _build_isolated_env(base_env, tmp_path)
    control_env = _control_env(tmp_path)

    start = _run_control(env_file, "restart", control_env=control_env)
    assert start.returncode == 0, start.stdout + "\n" + start.stderr
    assert _port_listening(port), f"API port {port} is not listening after restart"

    stop = _run_control(env_file, "stop", control_env=control_env)
    assert stop.returncode == 0, stop.stdout + "\n" + stop.stderr
    assert not _port_listening(port), f"API port {port} still listening after stop"
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-77")  # W28E-1806A semantic binding: server lifecycle control coverage


def test_st_new_02_server_restart_preserves_state(pytestconfig, tmp_path):
    base_env = resolve_env_file_path(pytestconfig.getoption("--env"))
    assert base_env, "CRITICAL ERROR: --env parameter is REQUIRED"

    env_file, _port = _build_isolated_env(base_env, tmp_path)
    control_env = _control_env(tmp_path)

    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    marker = cache_dir / "restart_state_probe.txt"
    marker.write_text("state-preserved\n", encoding="utf-8")

    first = _run_control(env_file, "restart", control_env=control_env)
    assert first.returncode == 0, first.stdout + "\n" + first.stderr
    assert marker.exists(), "State marker missing after first restart"

    second = _run_control(env_file, "restart", control_env=control_env)
    assert second.returncode == 0, second.stdout + "\n" + second.stderr
    assert marker.exists(), "State marker missing after second restart"
    assert marker.read_text(encoding="utf-8") == "state-preserved\n"

    _run_control(env_file, "force-stop", control_env=control_env)
