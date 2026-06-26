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
IT2.21 - MCP stdio mode compliance.

Covers the chat-client required stdio transport lifecycle:
- initialize
- notifications/initialized
- tools/list
- structured error for invalid method
"""

from __future__ import annotations

import json
import os
import select
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict

import pytest

from tests.conftest import resolve_env_file_path
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.docker, pytest.mark.db, pytest.mark.mcp, pytest.mark.slow, pytest.mark.heavy]



PROJECT_ROOT = Path(__file__).resolve().parents[3]
STDIO_RESPONSE_TIMEOUT_SECONDS = 40.0


def _parse_env_file(path: Path) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in raw:
            continue
        key, _, value = raw.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and ((value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'"))):
            value = value[1:-1]
        out[key] = value
    return out


def _read_json_line(proc: subprocess.Popen, timeout_seconds: float) -> dict:
    deadline = time.time() + float(timeout_seconds)
    while time.time() < deadline:
        if proc.poll() is not None:
            err = (proc.stderr.read() or "")[-1000:]
            pytest.fail(f"stdio MCP process exited early: {err}")

        ready, _, _ = select.select([proc.stdout], [], [], 0.2)
        if not ready:
            continue

        line = proc.stdout.readline()
        if not line:
            continue

        line = line.strip()
        if not line:
            continue

        try:
            return json.loads(line)
        except Exception:
            # Ignore non-JSON output and keep waiting for MCP frame.
            continue

    pytest.fail("Timed out waiting for stdio JSON-RPC response")
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-71")  # W28E-1806A semantic binding: stdio MCP mode coverage


def test_stdio_initialize_lifecycle_and_tools_list(request, tmp_path):
    env_file = resolve_env_file_path(request.config.getoption("--env"))
    if not env_file:
        pytest.fail("CRITICAL ERROR: --env parameter is REQUIRED.")
    env_path = Path(env_file)
    if not env_path.exists():
        pytest.fail(f"CRITICAL ERROR: env file not found: {env_path}")

    parsed = _parse_env_file(env_path)
    api_url = (
        parsed.get("CLOUD_DOG__MCP_SERVER__API_BASE_URL")
        or parsed.get("CLOUD_DOG__API_SERVER__URL")
        or f"http://localhost:{parsed.get('CLOUD_DOG__API_SERVER__PORT', '8040')}"
    )
    api_key = (
        parsed.get("CLOUD_DOG__API_SERVER__API_KEY")
        or parsed.get("CLOUD_DOG__MCP_SERVER__API_KEY")
        or "12345678"
    )

    # Keep a clean environment: do not leak existing CLOUD_DOG values from pytest process.
    child_env = {k: v for k, v in os.environ.items() if not k.startswith("CLOUD_DOG__")}

    # Remove invalid TLS/certificate env vars that are container-specific in some profiles.
    for key in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"):
        path = child_env.get(key)
        if path and not Path(path).exists():
            child_env.pop(key, None)

    child_env["CLOUD_DOG__MCP_SERVER__TRANSPORT"] = "stdio"
    child_env["CLOUD_DOG__MCP_SERVER__PROXY_VERIFY_TLS"] = "false"
    child_env["CLOUD_DOG__MCP_SERVER__API_BASE_URL"] = str(api_url)
    child_env["CLOUD_DOG__MCP_SERVER__API_KEY"] = str(api_key)
    child_env["CLOUD_DOG__API_SERVER__URL"] = str(api_url)
    child_env["CLOUD_DOG__API_SERVER__API_KEY"] = str(api_key)
    child_env["CLOUD_DOG__LOG__MCP_SERVER_LOG"] = str((tmp_path / "mcp_stdio.log").resolve())
    child_env["PYTHONUNBUFFERED"] = "1"

    proc = subprocess.Popen(
        [sys.executable, "start_mcp_server.py", "--env", str(env_path)],
        cwd=PROJECT_ROOT,
        env=child_env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )

    try:
        # Startup guard
        for _ in range(30):
            if proc.poll() is not None:
                err = (proc.stderr.read() or "")[-2000:]
                pytest.fail(f"stdio MCP startup failed: {err}")
            time.sleep(0.1)

        # initialize
        init_payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "sql-agent-tests", "version": "1.0"},
            },
        }
        proc.stdin.write(json.dumps(init_payload) + "\n")
        proc.stdin.flush()

        init_resp = _read_json_line(proc, timeout_seconds=STDIO_RESPONSE_TIMEOUT_SECONDS)
        assert int(init_resp.get("id") or 0) == 1
        result = init_resp.get("result") or {}
        assert result.get("protocolVersion") == "2024-11-05"

        # notifications/initialized
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}) + "\n")
        proc.stdin.flush()

        # tools/list
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}) + "\n")
        proc.stdin.flush()
        tools_resp = _read_json_line(proc, timeout_seconds=STDIO_RESPONSE_TIMEOUT_SECONDS)
        assert int(tools_resp.get("id") or 0) == 2
        tools = ((tools_resp.get("result") or {}).get("tools") or [])
        assert isinstance(tools, list) and len(tools) > 0

        # invalid method -> structured JSON-RPC error
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 3, "method": "totally/invalid", "params": {}}) + "\n")
        proc.stdin.flush()
        err_resp = _read_json_line(proc, timeout_seconds=STDIO_RESPONSE_TIMEOUT_SECONDS)
        assert int(err_resp.get("id") or 0) == 3
        err = err_resp.get("error") or {}
        assert isinstance(err, dict) and int(err.get("code") or 0) != 0
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
