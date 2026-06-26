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
AT2.7 - Web UI Logs (RULES-aligned)

Validates Web UI log viewing uses API proxy securely:
- /api/v1/logs (type-aware)
"""

# Covers: FR-48
# Covers: FR-49
# Covers: FR-50
# Covers: FR-59

from tests.application.AT2_SHARED_WEB_HELPER import login_webui_json
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.mcp, pytest.mark.slow]
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-48")  # W28E-1806A semantic binding: archived probe semantic binding



def test_logs_endpoint_supports_multiple_log_types_via_web_proxy(web_base_url, web_username, web_password, test_timeout):
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    for log_type in ["api", "web", "mcp", "a2a"]:
        r = session.client.get(f"{web_base_url}/api/v1/logs?lines=20&log_type={log_type}")
        assert r.status_code == 200, r.text[:200]
        payload = r.json() or {}
        assert payload.get("success") is True, f"{log_type} logs failed: {payload}"
        assert isinstance(payload.get("logs"), list)

    session.client.close()
