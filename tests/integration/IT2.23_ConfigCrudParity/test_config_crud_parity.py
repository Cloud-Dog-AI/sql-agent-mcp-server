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
IT2.23 - Config CRUD parity and admin boundary checks.

Validates:
- Profile CRUD parity between API and MCP
- A2A config change event broadcast on admin mutation
- Admin-only RBAC enforcement for config CRUD routes
- Audit logging for admin config mutations
"""

# Covers: CFG-01
# Covers: CFG-04
# Covers: CFG-05
# Covers: CFG-06
# Covers: CFG-11
# Covers: CFG-12
# Covers: CFG-13

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import subprocess
import time
import uuid

import httpx
import pytest
import pytest_asyncio
import websockets

from tests.application.AT3_SHARED_MCP_HELPER import McpSession, jsonrpc_text_content, mcp_jsonrpc
from tests.application.AT4_SHARED_A2A_HELPER import _ws_connect_headers_kw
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
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.db, pytest.mark.mcp, pytest.mark.slow]


@pytest_asyncio.fixture
async def mcp_session(mcp_base_url, api_key, mcp_client_api_key_header, test_timeout):
    async with httpx.AsyncClient(timeout=float(test_timeout)) as client:
        yield McpSession(
            client=client,
            base_url=mcp_base_url,
            api_key_header=mcp_client_api_key_header,
            api_key=api_key,
        )


def _run_server_control(env_file: str, action: str, *, control_env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["./server_control.sh", "--env", env_file, action],
        capture_output=True,
        text=True,
        env=control_env,
        timeout=300,
    )


def _wait_admin_surface(*, api_base_url: str, api_key: str, timeout_s: float) -> None:
    deadline = time.time() + float(timeout_s)
    last_health = None
    with httpx.Client(timeout=10.0, follow_redirects=True) as client:
        while time.time() < deadline:
            try:
                health = client.get(f"{api_base_url}/health")
                if health.status_code == 200:
                    last_health = health.json() or {}
                admin_users = client.get(
                    f"{api_base_url}/admin/users?include_disabled=true",
                    headers={"X-API-Key": api_key},
                )
                if health.status_code == 200 and admin_users.status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(1)
    raise AssertionError(
        f"Timed out waiting for config CRUD admin surface at {api_base_url}; last_health={last_health}"
    )


@pytest.fixture(scope="module", autouse=True)
def _managed_stack_for_it223(resolved_env_file, api_base_url, api_key, test_timeout):
    api_base = str(api_base_url).rstrip("/")
    if is_remote_env(resolved_env_file=resolved_env_file, api_base_url=api_base):
        _wait_admin_surface(api_base_url=api_base_url, api_key=api_key, timeout_s=min(float(test_timeout), 240.0))
        yield
        return

    if is_externally_managed_local_env(resolved_env_file=resolved_env_file):
        _wait_admin_surface(api_base_url=api_base_url, api_key=api_key, timeout_s=min(float(test_timeout), 240.0))
        yield
        return

    control_env = build_control_env(pid_subdir="working/it2_23/.pids", preserve_cache_dirs=False)
    control_env["CLOUD_DOG__LANGUAGES__PREBUILD"] = ""
    control_env["CLOUD_DOG__LANGUAGES__ENFORCE_BUILT"] = "false"
    control_env["API_MAX_WAIT"] = "0"
    started = run_server_control(resolved_env_file, "start-all", control_env=control_env)
    if started.returncode != 0:
        pytest.fail(
            "IT2.23 setup failed to start local stack.\n"
            f"STDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}"
        )

    try:
        _wait_admin_surface(api_base_url=api_base_url, api_key=api_key, timeout_s=min(float(test_timeout), 240.0))
    except Exception:
        run_server_control(resolved_env_file, "force-stop-all", control_env=control_env)
        raise
    try:
        yield
    finally:
        run_server_control(resolved_env_file, "force-stop-all", control_env=control_env)


async def _recv_config_event(ws, *, timeout_s: float) -> dict:
    while True:
        raw = await asyncio.wait_for(ws.recv(), timeout=timeout_s)
        payload = json.loads(raw)
        if payload.get("action") == "config_change":
            return payload


def _recent_audit_records(audit_path: Path, *, tail_lines: int = 120) -> list[dict]:
    if not audit_path.exists():
        return []
    lines = [line for line in audit_path.read_text(encoding="utf-8", errors="ignore").splitlines() if line.strip()]
    records = []
    for line in lines[-tail_lines:]:
        try:
            records.append(json.loads(line))
        except Exception:
            continue
    return records
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


@pytest.mark.asyncio
async def test_profile_crud_is_consistent_across_api_mcp_a2a_and_audit(
    api_base_url,
    api_key,
    mcp_session,
    a2a_ws_url,
    a2a_client_api_key_header,
    test_timeout,
    test_config,
):
    timeout_s = float(test_timeout)
    unique = uuid.uuid4().hex[:8]
    audit_path = Path(str(test_config.get("log.audit_log_file", "./logs/audit.log.jsonl")))
    before_size = audit_path.stat().st_size if audit_path.exists() else 0
    profile_id = 0

    async with httpx.AsyncClient(timeout=timeout_s) as client:
        try:
            async with websockets.connect(
                a2a_ws_url,
                **_ws_connect_headers_kw({a2a_client_api_key_header: api_key}),
                ping_interval=None,
            ) as ws:
                create_payload = {
                    "name": f"cfg_profile_{unique}",
                    "description": "Config CRUD profile",
                    "database_target": "warehouse",
                    "connection_uri": "postgresql://<user>:<redacted>@db.example/sqlagent",
                    "allowed_schemas": ["public"],
                    "allowed_tables": ["countries"],
                    "read_only": True,
                    "query_timeout": 45,
                    "max_result_rows": 200,
                    "llm_model_override": "qwen3:14b",
                }
                create_resp = await client.post(
                    f"{str(api_base_url).rstrip('/')}/admin/profiles",
                    headers={"X-API-Key": api_key},
                    json=create_payload,
                )
                assert create_resp.status_code == 200, create_resp.text[:300]
                created = (create_resp.json() or {}).get("profile") or {}
                profile_id = int(created.get("id") or 0)
                assert profile_id > 0
                assert created.get("connection_uri_masked")
                assert "secret" not in str(created.get("connection_uri_masked") or "")

                event = await _recv_config_event(ws, timeout_s=min(timeout_s, 20.0))
                assert (event.get("event") or {}).get("resource_type") == "profile"
                assert (event.get("event") or {}).get("action") == "create"
                assert int((event.get("event") or {}).get("resource_id") or 0) == profile_id

                mcp_list = await mcp_jsonrpc(
                    mcp_session,
                    method="tools/call",
                    params={"name": "admin_list_profiles", "arguments": {}},
                    req_id=8201,
                )
                assert "error" not in mcp_list
                mcp_payload = json.loads(jsonrpc_text_content(mcp_list) or "{}")
                profiles = mcp_payload.get("profiles") or []
                match = next((item for item in profiles if int(item.get("id") or 0) == profile_id), None)
                assert match is not None
                assert match.get("name") == create_payload["name"]

                update_resp = await client.put(
                    f"{str(api_base_url).rstrip('/')}/admin/profiles/{profile_id}",
                    headers={"X-API-Key": api_key},
                    json={"description": "Updated config CRUD profile", "max_result_rows": 250},
                )
                assert update_resp.status_code == 200, update_resp.text[:300]
                updated = (update_resp.json() or {}).get("profile") or {}
                assert updated.get("description") == "Updated config CRUD profile"
                assert int(updated.get("max_result_rows") or 0) == 250

                delete_via_mcp = await mcp_jsonrpc(
                    mcp_session,
                    method="tools/call",
                    params={"name": "admin_delete_profile", "arguments": {"profile_id": profile_id}},
                    req_id=8202,
                )
                assert "error" not in delete_via_mcp
                deleted_payload = json.loads(jsonrpc_text_content(delete_via_mcp) or "{}")
                assert deleted_payload.get("success") is True
                assert int(deleted_payload.get("profile_id") or 0) == profile_id

                deleted_get = await client.get(
                    f"{str(api_base_url).rstrip('/')}/admin/profiles/{profile_id}",
                    headers={"X-API-Key": api_key},
                )
                assert deleted_get.status_code == 404
        finally:
            if profile_id > 0:
                await client.delete(
                    f"{str(api_base_url).rstrip('/')}/admin/profiles/{profile_id}",
                    headers={"X-API-Key": api_key},
                )

    deadline = time.time() + 15.0
    while time.time() < deadline:
        if audit_path.exists() and audit_path.stat().st_size > before_size:
            break
        await asyncio.sleep(0.5)

    records = _recent_audit_records(audit_path)
    matches = [
        record
        for record in records
        if str(record.get("event_type") or "").startswith("admin.")
        and ((record.get("details") or {}).get("path") in {"/admin/profiles", f"/admin/profiles/{profile_id}"})
        and int((record.get("details") or {}).get("status_code") or -1) == 200
    ]
    assert matches, "Expected audit entries for admin profile mutations"
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


@pytest.mark.asyncio
async def test_non_admin_key_is_rejected_from_admin_config_routes(
    api_base_url,
    api_key,
    test_timeout,
):
    timeout_s = float(test_timeout)
    unique = uuid.uuid4().hex[:8]
    user_id = 0

    async with httpx.AsyncClient(timeout=timeout_s) as client:
        try:
            create_user = await client.post(
                f"{str(api_base_url).rstrip('/')}/admin/users",
                headers={"X-API-Key": api_key},
                json={
                    "username": f"cfg_user_{unique}",
                    "name": f"Config User {unique}",
                    "email": f"cfg_user_{unique}@local",
                    "password": f"CfgUser!{unique}A9",
                    "is_system_admin": False,
                    "groups": ["default"],
                },
            )
            assert create_user.status_code == 200, create_user.text[:300]
            user = (create_user.json() or {}).get("user") or {}
            user_id = int(user.get("id") or 0)
            assert user_id > 0

            create_key = await client.post(
                f"{str(api_base_url).rstrip('/')}/admin/users/{user_id}/api-keys",
                headers={"X-API-Key": api_key},
                json={"name": f"cfg-key-{unique}", "groups": ["default"]},
            )
            assert create_key.status_code == 200, create_key.text[:300]
            key_payload = (create_key.json() or {}).get("api_key") or {}
            user_api_key = str(key_payload.get("key") or "")
            assert user_api_key

            blocked = await client.get(
                f"{str(api_base_url).rstrip('/')}/admin/profiles",
                headers={"X-API-Key": user_api_key},
            )
            assert blocked.status_code == 403
        finally:
            if user_id > 0:
                await client.delete(
                    f"{str(api_base_url).rstrip('/')}/admin/users/{user_id}",
                    headers={"X-API-Key": api_key},
                )
