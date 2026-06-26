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

from __future__ import annotations

import os
import inspect
from pathlib import Path
import subprocess
import time
from urllib.parse import urlsplit, urlunsplit

import httpx
import pytest
import websockets


def is_remote_env(*, resolved_env_file: str, api_base_url: str) -> bool:
    env_text = str(resolved_env_file)
    return str(api_base_url).rstrip("/").startswith("https://") or "env-PREPROD" in env_text


def is_externally_managed_local_env(*, resolved_env_file: str) -> bool:
    env_text = str(resolved_env_file)
    if "env-local-docker-server" in env_text or "env-sqlagent0-docker" in env_text:
        return True

    env_path = Path(env_text)
    if not env_path.is_file():
        return False

    try:
        content = env_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False

    # Docker-compose managed environments
    if "LOCAL_DOCKER_SOURCE_ENV" in content and "LOCAL_DOCKER_COMPOSE_FILE" in content:
        return True

    # env-AT layers full field analysis onto the local-docker source profile, but
    # the application fixture still owns the local stack lifecycle.
    if env_path.name == "env-AT" and "LOCAL_DOCKER_SOURCE_ENV=private/env-sqlagent0-docker" in content:
        return False

    # Externally managed when the env file enables field analysis / LLM
    # enhancement — these require a pre-started server with completed
    # context build (AGENT-LESSONS §2.12).  The managed stack's health
    # readiness check fires before enhancement finishes, so the server
    # MUST be started externally with sufficient wait time.
    if "CLOUD_DOG__DB__FIELD_ANALYSIS_ENABLED=true" in content:
        return True

    return False


def build_control_env(*, pid_subdir: str, preserve_cache_dirs: bool = False) -> dict[str, str]:
    control_env = dict(os.environ)
    if not preserve_cache_dirs:
        # Only force-disable heavy startup work when NOT preserving cache.
        # When preserve_cache_dirs=True, the env file (e.g. env-IT-granite)
        # controls these settings — it may NEED field analysis and enhancement
        # enabled to build complete context with scale interpretation metadata
        # (AGENT-LESSONS §2.12).
        control_env["CLOUD_DOG__DB__FIELD_ANALYSIS_ENABLED"] = "false"
        control_env["CLOUD_DOG__SKIP_FIELD_ANALYSIS"] = "true"
        control_env["CLOUD_DOG__DB__STARTUP_METADATA_GENERATION"] = "false"
    control_env["CLOUD_DOG__CONTEXT__AUTO_REFRESH"] = "false"
    control_env["CLOUD_DOG__CONTEXT__STARTUP_VALIDATION_REBUILD__ENABLED"] = "false"
    pid_dir = Path(pid_subdir).resolve()
    pid_dir.mkdir(parents=True, exist_ok=True)
    control_env["CLOUD_DOG_SERVER_PID_DIR"] = str(pid_dir)
    if preserve_cache_dirs:
        # When preserve_cache_dirs is True, do NOT override cache directory
        # settings. The env file (e.g. env-IT-granite) specifies its own
        # cache directories and server_control.sh will load them.  Overriding
        # here forces a fresh context build in a temp directory, losing any
        # pre-built context with LLM-generated descriptions and scale
        # interpretation metadata that the env profile depends on.
        pass
    else:
        cache_dir = pid_dir.parent / "cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        # The Web server persists its session secret under app.cachefolder; managed
        # local stacks must always provide a writable path instead of relying on any
        # image-time default such as /app/cache.
        control_env["CLOUD_DOG__APP__CACHEFOLDER"] = str(cache_dir)
        # Managed local stacks must always override both cache settings. Preserving
        # an inherited image/default context cache (for example `/app/cache`) leaves
        # the API permanently unready under env-IT because ContextBuilder writes to
        # the stale path instead of the writable per-run cache directory.
        control_env["CLOUD_DOG__CONTEXT__CACHE_DIR"] = str(cache_dir)
    return control_env


def run_server_control(
    env_file: str,
    action: str,
    *,
    control_env: dict[str, str],
    timeout_s: float = 300,
) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["./server_control.sh", "--env", env_file, action],
        capture_output=True,
        text=True,
        env=control_env,
        timeout=timeout_s,
    )


def wait_api_ready(*, api_base_url: str, timeout_s: float) -> None:
    start = time.time()
    last_health = None
    with httpx.Client(timeout=10.0) as client:
        while True:
            try:
                resp = client.get(f"{api_base_url}/health")
                if resp.status_code == 200:
                    payload = resp.json() or {}
                    last_health = payload
                    if bool(payload.get("ready")):
                        return
            except httpx.HTTPError:
                pass
            if time.time() - start > timeout_s:
                raise AssertionError(
                    f"Timed out waiting for API ready=true at {api_base_url}/health after {timeout_s:.0f}s;"
                    f" last_health={last_health}"
                )
            time.sleep(1)


def wait_mcp_ready(*, mcp_base_url: str, timeout_s: float) -> None:
    start = time.time()
    last = None
    with httpx.Client(timeout=10.0) as client:
        while True:
            try:
                resp = client.get(f"{mcp_base_url}/health", follow_redirects=True)
                last = {"status": resp.status_code, "body": (resp.text or "")[:200]}
                if resp.status_code == 200:
                    return
            except httpx.HTTPError as exc:
                last = {"error": str(exc)[:200]}
            if time.time() - start > timeout_s:
                raise AssertionError(
                    f"Timed out waiting for MCP reachability at {mcp_base_url}/health after {timeout_s:.0f}s;"
                    f" last={last}"
                )
            time.sleep(1)


def wait_a2a_ready(*, a2a_ws_url: str, a2a_client_api_key_header: str, api_key: str, timeout_s: float) -> None:
    import asyncio

    parsed = urlsplit(str(a2a_ws_url))
    normalised_path = parsed.path if parsed.path and parsed.path != "/" else "/ws"
    ws_url = urlunsplit((parsed.scheme, parsed.netloc, normalised_path, parsed.query, parsed.fragment))

    start = time.time()
    while True:
        try:
            async def _probe() -> None:
                connect_kwargs = {
                    "open_timeout": 10,
                    "close_timeout": 10,
                    "ping_interval": None,
                }
                header_payload = {a2a_client_api_key_header: api_key}
                header_param = "additional_headers" if "additional_headers" in inspect.signature(websockets.connect).parameters else "extra_headers"
                connect_kwargs[header_param] = header_payload
                async with websockets.connect(
                    ws_url,
                    **connect_kwargs,
                ):
                    return

            asyncio.run(_probe())
            return
        except Exception:
            pass

        if time.time() - start > timeout_s:
            raise AssertionError(f"Timed out waiting for A2A reachability at {ws_url} after {timeout_s:.0f}s")
        time.sleep(1)


def ensure_managed_local_stack(
    *,
    resolved_env_file: str,
    pid_subdir: str,
    startup_wait_s: float,
    waiters: list[callable],
) -> None:
    if is_externally_managed_local_env(resolved_env_file=resolved_env_file):
        for waiter in waiters:
            waiter()
        return

    control_env = build_control_env(pid_subdir=pid_subdir, preserve_cache_dirs=False)
    run_server_control(resolved_env_file, "force-stop-all", control_env=control_env)
    started = run_server_control(resolved_env_file, "start-all", control_env=control_env)
    if started.returncode != 0:
        pytest.fail(
            "Managed stack setup failed to start local stack.\n"
            f"STDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}"
        )
    for waiter in waiters:
        waiter()
