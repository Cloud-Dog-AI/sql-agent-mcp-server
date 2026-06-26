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
AT6.2 - Cross-Interface Secret Handling (RULES-aligned)

Validates:
- Admin API can return a plain API key ONLY on creation (one-time secret)
- Listing API keys never returns the plain key
- Plain keys are not leaked in logs endpoints
"""

from __future__ import annotations

import json
import uuid

import httpx

from tests.application.AT2_SHARED_WEB_HELPER import login_webui_json, logout_webui
from tests.application.AT3_SHARED_MCP_HELPER import assert_does_not_leak_value
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.mcp, pytest.mark.slow]
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")



def test_plain_api_key_returned_once_and_not_leaked_in_list_or_logs(
    web_base_url,
    web_username,
    web_password,
    log_lines,
    test_timeout,
    api_key,  # system API key (used to ensure we don't accidentally leak it either)
):
    timeout_s = float(test_timeout)

    admin = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=timeout_s,
    )
    try:
        unique = uuid.uuid4().hex[:8]
        username = f"secret_user_{unique}"
        password = f"TestUser!{unique}A9"

        # Create user
        r_user = admin.client.post(
            f"{web_base_url}/api/v1/admin/users",
            json={
                "username": username,
                "name": f"Secret Test User {unique}",
                "email": f"{username}@local",
                "password": password,
                "is_system_admin": False,
                "groups": ["default"],
            },
            headers={"Content-Type": "application/json"},
        )
        assert r_user.status_code == 200, r_user.text[:300]
        payload = r_user.json() or {}
        assert payload.get("success") is True
        user_id = (payload.get("user") or {}).get("id")
        assert isinstance(user_id, int)

        # Create API key (plain returned once)
        r_key = admin.client.post(
            f"{web_base_url}/api/v1/admin/users/{user_id}/api-keys",
            json={"name": "secret-test", "groups": ["default"]},
            headers={"Content-Type": "application/json"},
        )
        assert r_key.status_code == 200, r_key.text[:300]
        key_payload = r_key.json() or {}
        assert key_payload.get("success") is True
        api_key_obj = key_payload.get("api_key") or {}
        plain_key = str(api_key_obj.get("key") or "")
        assert plain_key and len(plain_key) >= 16
        assert_does_not_leak_value(r_key.text, api_key, label="system_api_key")

        # Listing keys must not include the plain key
        r_list = admin.client.get(f"{web_base_url}/api/v1/admin/users/{user_id}/api-keys")
        assert r_list.status_code == 200, r_list.text[:300]
        list_payload = r_list.json() or {}
        assert list_payload.get("success") is True
        assert isinstance(list_payload.get("api_keys"), list)
        assert_does_not_leak_value(r_list.text, plain_key, label="plain_user_api_key")

        # Logs must not include the plain key
        r_logs = admin.client.get(f"{web_base_url}/api/v1/logs?lines={int(log_lines)}&type=api")
        assert r_logs.status_code == 200, r_logs.text[:200]
        logs_payload = r_logs.json() or {}
        assert logs_payload.get("success") is True
        logs = logs_payload.get("logs") or []
        assert isinstance(logs, list)
        assert_does_not_leak_value(json.dumps(logs), plain_key, label="plain_user_api_key_in_logs")
    finally:
        logout_webui(session=admin, web_base_url=web_base_url)
        admin.client.close()
