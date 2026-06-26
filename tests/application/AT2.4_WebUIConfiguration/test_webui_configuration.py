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
AT2.4 - Web UI Configuration & API Docs (RULES-aligned)

Validates:
- /api/config is available via web proxy
- Sensitive values are masked (no raw API key leakage)
- /openapi.json and /api/docs are reachable through Web UI after login
"""

# Covers: FR-56
# Covers: FR-61

import json

from tests.application.AT2_SHARED_WEB_HELPER import assert_does_not_leak_secrets, login_webui_json
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.pure, pytest.mark.slow]
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-56")  # W28E-1806A semantic binding: archived probe semantic binding



def test_config_endpoint_masks_sensitive_values_via_web_proxy(
    web_base_url,
    web_username,
    web_password,
    api_key,
    test_timeout,
):
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    r = session.client.get(f"{web_base_url}/api/v1/config")
    assert r.status_code == 200, r.text[:200]
    payload = r.json()
    assert isinstance(payload, dict)

    # Ensure raw api key is not leaked in config payload
    assert_does_not_leak_secrets(json.dumps(payload, default=str), forbidden_values=[api_key])

    session.client.close()
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-56")  # W28E-1806A semantic binding: archived probe semantic binding


def test_openapi_and_docs_accessible_via_web_ui(web_base_url, web_username, web_password, test_timeout):
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    spec = session.client.get(f"{web_base_url}/openapi.json")
    assert spec.status_code == 200, spec.text[:200]
    spec_payload = spec.json()
    assert isinstance(spec_payload, dict)
    assert "paths" in spec_payload

    docs = session.client.get(f"{web_base_url}/api/v1/docs")
    assert docs.status_code == 200
    assert "text/html" in (docs.headers.get("content-type") or "").lower()

    session.client.close()
