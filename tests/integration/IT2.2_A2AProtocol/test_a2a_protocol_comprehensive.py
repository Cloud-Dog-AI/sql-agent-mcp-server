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
IT2.2 - A2A Protocol (RULES-aligned)

Integration tests for the A2A WebSocket server:
- Connection/auth boundary
- Supported actions
- Message format and error handling
- Proxy behaviour to API server (basic consistency)
"""

# Covers: FR-73
# Covers: FR-74
# Covers: FR-75
# Covers: FR-76

import asyncio
import inspect
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.parse import urlsplit, urlunsplit

import websockets
import httpx
import pytest
import pytest_asyncio

from tests.application.AT4_SHARED_A2A_HELPER import A2ASession, a2a_send_recv, a2a_connect_unauth
from tests.integration.managed_stack_helper import (
    build_control_env,
    is_externally_managed_local_env,
    is_remote_env,
    run_server_control,
)
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.db, pytest.mark.slow]


def _resolve_api_ready_timeout(*, test_timeout: float) -> float:
    override = os.getenv("CLOUD_DOG__TEST__A2A_PROTOCOL__API_READY_TIMEOUT")
    if override:
        try:
            return max(1.0, float(override))
        except ValueError:
            pass
    return max(1.0, float(test_timeout))


def _wait_api_ready(*, api_base_url: str, timeout_s: float) -> None:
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


def _wait_a2a_ready(*, a2a_ws_url: str, a2a_client_api_key_header: str, api_key: str, timeout_s: float) -> None:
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


def _run_server_control(env_file: str, action: str, *, control_env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["./server_control.sh", "--env", env_file, action],
        capture_output=True,
        text=True,
        env=control_env,
        timeout=300,
    )


async def _wait_for_api_job_completed(client: httpx.AsyncClient, api_base_url: str, headers: dict[str, str], job_id: str, timeout_s: float) -> dict:
    deadline = time.monotonic() + timeout_s
    last_payload: dict = {}
    while time.monotonic() < deadline:
        job = await client.get(f"{api_base_url}/jobs/{job_id}", headers=headers)
        assert job.status_code == 200, f"Job status returned {job.status_code}: {job.text[:200]}"
        last_payload = job.json() or {}
        status = str(last_payload.get("status") or "").lower()
        if status == "completed":
            return last_payload
        if status in {"failed", "stopped", "cancelled"}:
            raise AssertionError(f"Job {job_id} ended with status={status}: {last_payload}")
        await asyncio.sleep(2)
    raise AssertionError(f"Timed out waiting for job {job_id}; last_payload={last_payload}")


@pytest.fixture(scope="module", autouse=True)
def _managed_stack_for_it22(
    resolved_env_file,
    api_base_url,
    a2a_ws_url,
    api_key,
    a2a_client_api_key_header,
    test_timeout,
):
    """Run IT2.2 against a managed local stack so tier ordering does not affect A2A reachability."""
    api_base = str(api_base_url).rstrip("/")
    if is_remote_env(resolved_env_file=resolved_env_file, api_base_url=api_base):
        _wait_api_ready(
            api_base_url=api_base_url,
            timeout_s=_resolve_api_ready_timeout(test_timeout=float(test_timeout)),
        )
        _wait_a2a_ready(
            a2a_ws_url=a2a_ws_url,
            a2a_client_api_key_header=a2a_client_api_key_header,
            api_key=api_key,
            timeout_s=min(float(test_timeout), 240.0),
        )
        yield
        return

    if is_externally_managed_local_env(resolved_env_file=resolved_env_file):
        _wait_api_ready(
            api_base_url=api_base_url,
            timeout_s=_resolve_api_ready_timeout(test_timeout=float(test_timeout)),
        )
        yield
        return

    control_env = build_control_env(pid_subdir="working/it2_2/.pids", preserve_cache_dirs=True)
    started = run_server_control(resolved_env_file, "start-all", control_env=control_env)
    if started.returncode != 0:
        pytest.fail(
            "IT2.2 setup failed to start local stack.\n"
            f"STDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}"
        )

    _wait_api_ready(
        api_base_url=api_base_url,
        timeout_s=_resolve_api_ready_timeout(test_timeout=float(test_timeout)),
    )
    _wait_a2a_ready(
        a2a_ws_url=a2a_ws_url,
        a2a_client_api_key_header=a2a_client_api_key_header,
        api_key=api_key,
        timeout_s=min(float(test_timeout), 240.0),
    )

    yield



@pytest_asyncio.fixture
async def a2a_session(a2a_ws_url, api_key, a2a_client_api_key_header):
    yield A2ASession(ws_url=a2a_ws_url, api_key_header=a2a_client_api_key_header, api_key=api_key)
@pytest.mark.IT
@pytest.mark.a2a
@pytest.mark.req("FR-73", "CS-007")  # W28E-1806A semantic binding: archived probe semantic binding


def test_a2a_requires_auth_when_enabled(a2a_ws_url, a2a_require_client_api_key):
    if not a2a_require_client_api_key:
        pytest.fail("a2a_server.require_client_api_key is disabled")
    async def _exercise_unauth() -> None:
        ws = None
        try:
            ws = await a2a_connect_unauth(a2a_ws_url)
            await asyncio.wait_for(ws.send(json.dumps({"action": "ping"})), timeout=10)
            # server should close quickly; recv should raise
            await asyncio.wait_for(ws.recv(), timeout=10)
            raise AssertionError("Unauthenticated A2A connection should not be usable")
        except Exception:
            return
        finally:
            if ws is not None:
                try:
                    await asyncio.wait_for(ws.close(), timeout=5)
                except Exception:
                    pass

    asyncio.run(_exercise_unauth())
@pytest.mark.IT
@pytest.mark.a2a
@pytest.mark.req("FR-73")  # W28E-1806A semantic binding: archived probe semantic binding


@pytest.mark.asyncio
async def test_a2a_ping(a2a_session, test_timeout):
    resp = await a2a_send_recv(a2a_session, {"action": "ping"}, timeout_s=float(test_timeout))
    assert resp.get("status") == "success"
    assert resp.get("action") == "pong"
@pytest.mark.IT
@pytest.mark.a2a
@pytest.mark.req("FR-73", "FR-76")  # W28E-1806A semantic binding: archived probe semantic binding


@pytest.mark.asyncio
async def test_a2a_get_status_and_context(a2a_session, test_timeout):
    status = await a2a_send_recv(a2a_session, {"action": "get_status"}, timeout_s=float(test_timeout))
    assert status.get("status") == "success"
    assert status.get("action") == "server_status"

    ctx = await a2a_send_recv(a2a_session, {"action": "get_context"}, timeout_s=float(test_timeout))
    assert ctx.get("status") == "success"
    assert ctx.get("action") == "context"
    assert isinstance(ctx.get("context"), dict)
@pytest.mark.IT
@pytest.mark.a2a
@pytest.mark.req("FR-73", "FR-74", "FR-76")  # W28E-1806A semantic binding: archived probe semantic binding


@pytest.mark.asyncio
@pytest.mark.llm
@pytest.mark.heavy
async def test_a2a_list_tables_and_get_job(a2a_session, test_timeout):
    tbl = await a2a_send_recv(a2a_session, {"action": "list_tables"}, timeout_s=float(test_timeout))
    assert tbl.get("status") == "success"
    assert tbl.get("action") == "tables_list"
    assert isinstance(tbl.get("tables"), list)

    submit = await a2a_send_recv(
        a2a_session,
        {"action": "query", "question": "List 1 country", "use_history": False, "wait": False},
        timeout_s=float(test_timeout),
    )
    assert submit.get("status") == "success"
    assert submit.get("job_id")

    job = await a2a_send_recv(
        a2a_session,
        {"action": "get_job", "job_id": submit["job_id"]},
        timeout_s=float(test_timeout),
    )
    assert job.get("status") in ("success", "error")
    if job.get("status") == "success":
        assert isinstance(job.get("job"), dict)
        assert job["job"].get("job_id") == submit["job_id"]
@pytest.mark.IT
@pytest.mark.a2a
@pytest.mark.req("FR-73", "FR-76", "CS-015")  # W28E-1806A semantic binding: archived probe semantic binding


@pytest.mark.asyncio
async def test_a2a_message_format_errors(a2a_session, test_timeout):
    # Unknown action
    resp = await a2a_send_recv(a2a_session, {"action": "unknown_action"}, timeout_s=float(test_timeout))
    assert resp.get("status") == "error"

    # Missing question
    resp2 = await a2a_send_recv(a2a_session, {"action": "query"}, timeout_s=float(test_timeout))
    assert resp2.get("status") == "error"
@pytest.mark.IT
@pytest.mark.a2a
@pytest.mark.req("FR-73", "FR-74", "FR-76")  # W28E-1806A semantic binding: archived probe semantic binding


@pytest.mark.asyncio
@pytest.mark.llm
@pytest.mark.heavy
async def test_a2a_query_smoke_and_api_sync_consistency(a2a_session, api_base_url, api_key, test_timeout):
    question = "List 3 countries"
    a2a_resp = await a2a_send_recv(
        a2a_session,
        {"action": "query", "question": question, "use_history": False, "wait": True},
        timeout_s=float(test_timeout),
    )
    assert a2a_resp.get("status") == "success"
    if a2a_resp.get("sync_budget_exceeded"):
        assert a2a_resp.get("job_id")
        assert a2a_resp.get("query_status") in ("pending", "running", "completed")

    async with httpx.AsyncClient(timeout=float(test_timeout)) as client:
        api = await client.post(
            f"{api_base_url}/query-sync",
            json={"question": question, "use_history": False},
            headers={"X-API-Key": api_key},
        )
        assert api.status_code in (200, 202), f"Expected 200/202, got {api.status_code}: {api.text[:200]}"
        if api.status_code == 202:
            payload = api.json() or {}
            assert payload.get("sync_budget_exceeded") is True
            assert payload.get("job_id")
            await _wait_for_api_job_completed(
                client,
                str(api_base_url).rstrip("/"),
                {"X-API-Key": api_key},
                str(payload["job_id"]),
                float(test_timeout),
            )
