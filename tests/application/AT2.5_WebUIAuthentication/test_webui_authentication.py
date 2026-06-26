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
AT2.5 - Web UI Authentication & Session (RULES-aligned)

Validates:
- Login/logout flows
- Session cookie issuance
- Access control for protected pages and API proxy endpoints
"""

# Covers: FR-57

import httpx

from tests.application.AT2_SHARED_WEB_HELPER import WebProxyClient, login_webui_json, logout_webui
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.pure, pytest.mark.slow]
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-57")  # W28E-1806A semantic binding: archived probe semantic binding



def test_login_page_accessible_without_auth(web_base_url, test_timeout):
    r = httpx.get(f"{web_base_url}/login", timeout=float(test_timeout), follow_redirects=True)
    assert r.status_code == 200
    assert "text/html" in (r.headers.get("content-type") or "").lower()
    html = r.text.lower()
    assert '<div id="root"' in html
    assert "/runtime-config.js" in html
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-57")  # W28E-1806A semantic binding: archived probe semantic binding


def test_home_redirects_to_login_when_unauthenticated(web_base_url, test_timeout):
    r = httpx.get(f"{web_base_url}/home", timeout=float(test_timeout), follow_redirects=False)
    assert r.status_code in (302, 307)
    location = r.headers.get("location") or ""
    assert location.startswith("/login")
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-57")  # W28E-1806A semantic binding: archived probe semantic binding


def test_api_proxy_requires_auth(web_base_url, test_timeout):
    client = WebProxyClient(
        logical_web_base_url=web_base_url,
        timeout=float(test_timeout),
        follow_redirects=False,
    )
    try:
        r = client.get(f"{web_base_url}/api/v1/status")
        assert r.status_code == 401

        r2 = client.get(f"{web_base_url}/api/v1/auth/status")
        assert r2.status_code == 401
    finally:
        client.close()
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-57")  # W28E-1806A semantic binding: archived probe semantic binding


def test_login_logout_cycle_sets_and_clears_session_cookie(web_base_url, web_username, web_password, test_timeout):
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    # Web session info endpoint (UI-only; used by the User Management panel)
    auth = session.client.get(f"{web_base_url}/api/v1/auth/status")
    assert auth.status_code == 200, auth.text[:200]
    auth_payload = auth.json() or {}
    assert auth_payload.get("success") is True
    assert auth_payload.get("authenticated") is True
    assert auth_payload.get("username") == web_username
    assert isinstance(auth_payload.get("is_system_admin"), bool)

    r = session.client.get(f"{web_base_url}/api/v1/status")
    assert r.status_code == 200

    logout_webui(session=session, web_base_url=web_base_url)

    r2 = session.client.get(f"{web_base_url}/api/v1/status", follow_redirects=False)
    assert r2.status_code == 401

    session.client.close()
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-57")  # W28E-1806A semantic binding: archived probe semantic binding


def test_login_rejects_invalid_credentials(web_base_url, test_timeout):
    r = httpx.post(
        f"{web_base_url}/login",
        json={"username": "invalid_user", "password": "invalid_password"},
        headers={"Content-Type": "application/json"},
        timeout=float(test_timeout),
        follow_redirects=False,
    )
    assert r.status_code == 401
