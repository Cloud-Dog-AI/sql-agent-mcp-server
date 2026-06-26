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
AT2.6 - Web UI Status & Activity (RULES-aligned)

Covers the Status & Activity panel backend endpoints via Web UI proxy:
- /api/v1/status
- /api/v1/activity
- /api/v1/servers/mcp/status
- /api/v1/servers/a2a/status
"""

# Covers: FR-47
# Covers: FR-58

from tests.application.AT2_SHARED_WEB_HELPER import login_webui_json
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.mcp, pytest.mark.slow]
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-47")  # W28E-1806A semantic binding: archived probe semantic binding



def test_status_and_activity_via_web_proxy(web_base_url, web_username, web_password, test_timeout):
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    status = session.client.get(f"{web_base_url}/api/v1/status")
    assert status.status_code == 200, status.text[:200]
    status_payload = status.json() or {}
    assert isinstance(status_payload, dict)

    activity = session.client.get(f"{web_base_url}/api/v1/activity")
    assert activity.status_code == 200, activity.text[:200]
    activity_payload = activity.json() or {}
    assert isinstance(activity_payload, dict)

    mcp = session.client.get(f"{web_base_url}/api/v1/servers/mcp/status")
    assert mcp.status_code == 200, mcp.text[:200]
    assert isinstance((mcp.json() or {}).get("running"), bool)

    a2a = session.client.get(f"{web_base_url}/api/v1/servers/a2a/status")
    assert a2a.status_code == 200, a2a.text[:200]
    assert isinstance((a2a.json() or {}).get("running"), bool)

    session.client.close()
