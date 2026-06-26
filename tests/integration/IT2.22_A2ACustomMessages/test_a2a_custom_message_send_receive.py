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

"""IT-NEW-01 - A2A custom message send/receive."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import pytest_asyncio

from tests.application.AT4_SHARED_A2A_HELPER import A2ASession, a2a_send_recv
from tests.integration.managed_stack_helper import (
    ensure_managed_local_stack,
    is_remote_env,
    run_server_control,
    wait_a2a_ready,
    wait_api_ready,
)
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.pure, pytest.mark.slow]


def _resolve_api_ready_timeout(*, test_timeout: float) -> float:
    override = os.getenv("CLOUD_DOG__TEST__A2A_CUSTOM__API_READY_TIMEOUT")
    if override:
        try:
            return max(1.0, float(override))
        except ValueError:
            pass
    return max(1.0, float(test_timeout))


@pytest.fixture(scope="module", autouse=True)
def _managed_stack_for_it222(
    resolved_env_file,
    api_base_url,
    a2a_ws_url,
    api_key,
    a2a_client_api_key_header,
    test_timeout,
):
    if is_remote_env(resolved_env_file=resolved_env_file, api_base_url=api_base_url):
        wait_api_ready(api_base_url=api_base_url, timeout_s=_resolve_api_ready_timeout(test_timeout=float(test_timeout)))
        wait_a2a_ready(
            a2a_ws_url=a2a_ws_url,
            a2a_client_api_key_header=a2a_client_api_key_header,
            api_key=api_key,
            timeout_s=min(float(test_timeout), 240.0),
        )
        yield
        return

    ensure_managed_local_stack(
        resolved_env_file=resolved_env_file,
        pid_subdir="working/it2_22/.pids",
        startup_wait_s=float(test_timeout),
        waiters=[
            lambda: wait_api_ready(
                api_base_url=api_base_url,
                timeout_s=_resolve_api_ready_timeout(test_timeout=float(test_timeout)),
            ),
            lambda: wait_a2a_ready(
                a2a_ws_url=a2a_ws_url,
                a2a_client_api_key_header=a2a_client_api_key_header,
                api_key=api_key,
                timeout_s=min(float(test_timeout), 240.0),
            ),
        ],
    )
    yield
    control_env = dict(os.environ)
    control_env["CLOUD_DOG_SERVER_PID_DIR"] = str(Path("working/it2_22/.pids").resolve())
    run_server_control(resolved_env_file, "force-stop-all", control_env=control_env)



@pytest_asyncio.fixture
async def a2a_session(a2a_ws_url, api_key, a2a_client_api_key_header):
    yield A2ASession(ws_url=a2a_ws_url, api_key_header=a2a_client_api_key_header, api_key=api_key)
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


@pytest.mark.asyncio
async def test_a2a_custom_message_roundtrip(a2a_session, test_timeout):
    payload = {
        "action": "custom_message",
        "message_type": "status_probe",
        "message": {"text": "hello", "sequence": 1},
        "client_message_id": "cm-001",
    }

    resp = await a2a_send_recv(a2a_session, payload, timeout_s=float(test_timeout))

    assert resp.get("status") == "success"
    assert resp.get("action") == "custom_message"
    assert resp.get("message_type") == "status_probe"
    assert resp.get("client_message_id") == "cm-001"
    assert isinstance(resp.get("message"), dict)
    assert (resp.get("message") or {}).get("text") == "hello"
    assert "timestamp" in resp
