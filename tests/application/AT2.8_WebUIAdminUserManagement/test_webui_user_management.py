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
AT2.8 - Web UI Admin + User Roles (RULES-aligned)

Validates:
- Admin-only Web UI proxy endpoints are enforced at Web UI layer
- Admin can manage users via Web UI -> API proxy
- Non-admin user can use normal features but cannot access admin routes
"""

import re
import uuid

import httpx

from tests.application.AT2_SHARED_WEB_HELPER import login_webui_json, logout_webui
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")



def test_admin_can_create_user_and_user_cannot_access_admin_routes(
    web_base_url,
    web_username,
    web_password,
    test_timeout,
):
    admin = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    # Admin can list users
    r_list = admin.client.get(f"{web_base_url}/api/v1/admin/users?include_disabled=false")
    assert r_list.status_code == 200, r_list.text[:200]
    users_payload = r_list.json() or {}
    assert users_payload.get("success") is True
    assert isinstance(users_payload.get("users"), list)

    # Create a new non-admin user
    unique = uuid.uuid4().hex[:8]
    new_username = f"webui_user_{unique}"
    new_password = f"TestUser!{unique}A9"  # strong: upper/lower/number/special, length >= 12

    r_create = admin.client.post(
        f"{web_base_url}/api/v1/admin/users",
        json={
            "username": new_username,
            "name": f"Web UI Test User {unique}",
            "email": f"{new_username}@local",
            "password": new_password,
            "is_system_admin": False,
            "groups": ["default"],
        },
        headers={"Content-Type": "application/json"},
    )
    assert r_create.status_code == 200, r_create.text[:300]
    created = r_create.json() or {}
    assert created.get("success") is True
    created_user = created.get("user") or {}
    assert created_user.get("username") == new_username
    assert created_user.get("is_system_admin") is False
    user_id = created_user.get("id")
    assert isinstance(user_id, int)

    # Admin can create an API key for the user (plain key returned once)
    r_key = admin.client.post(
        f"{web_base_url}/api/v1/admin/users/{user_id}/api-keys",
        json={"name": "webui-test", "groups": ["default"]},
        headers={"Content-Type": "application/json"},
    )
    assert r_key.status_code == 200, r_key.text[:300]
    key_payload = r_key.json() or {}
    assert key_payload.get("success") is True
    api_key_obj = key_payload.get("api_key") or {}
    assert isinstance(api_key_obj.get("key"), str) and api_key_obj["key"].startswith("sk_live_")

    # Login as non-admin user
    logout_webui(session=admin, web_base_url=web_base_url)
    admin.client.close()

    user = login_webui_json(
        web_base_url=web_base_url,
        username=new_username,
        password=new_password,
        timeout_seconds=float(test_timeout),
    )

    # Normal access works
    ok = user.client.get(f"{web_base_url}/api/v1/status")
    assert ok.status_code == 200

    # Admin-only routes are blocked at Web UI layer
    forbidden = [
        ("GET", f"{web_base_url}/api/v1/admin/users"),
        ("GET", f"{web_base_url}/api/v1/admin/metadata/text"),
        ("GET", f"{web_base_url}/api/v1/admin/metadata/records/any_table"),
        ("POST", f"{web_base_url}/api/v1/logs/clear"),
        ("POST", f"{web_base_url}/api/v1/context/update?full_update=false"),
        ("POST", f"{web_base_url}/api/v1/context/i18n/build"),
        ("POST", f"{web_base_url}/api/v1/context/i18n/remove"),
    ]
    for method, url in forbidden:
        if method == "GET":
            resp = user.client.get(url, follow_redirects=False)
        else:
            resp = user.client.post(url, json={}, headers={"Content-Type": "application/json"}, follow_redirects=False)
        assert resp.status_code == 403, f"Expected 403 for {method} {url}, got {resp.status_code}: {resp.text[:200]}"

    user.client.close()
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_user_management_panel_js_is_real_and_not_stubbed(web_base_url, test_timeout):
    """
    The SPA should load a real bundled JS asset instead of the retired legacy user-management.js file.
    Ensure the delivered bundle does not contain placeholder/TODO stub code and that it targets
    the real Web UI proxy routes.
    """
    html = httpx.get(f"{web_base_url}/login", timeout=float(test_timeout), follow_redirects=True)
    assert html.status_code == 200
    match = re.search(r'src="(?P<asset>/assets/index-[^"]+\.js)"', html.text or "")
    assert match, "Could not locate the SPA JavaScript asset in the login page HTML"

    asset_path = match.group("asset")
    r = httpx.get(f"{web_base_url}{asset_path}", timeout=float(test_timeout), follow_redirects=True)
    assert r.status_code == 200
    js = r.text or ""

    # Must not reference removed test-only placeholders
    assert "/api/v1/tests/auth" not in js
    assert "user management not yet implemented" not in js.lower()
    assert "admin user management not yet implemented" not in js.lower()
    assert "todo:" not in js.lower()
    # Allow HTML input placeholders; disallow "placeholder" as in stub/placeholder code comments
    assert "this is a placeholder" not in js.lower()

    # Must use real routes
    assert "/auth/me" in js
    assert "/auth/login" in js
    assert "/api/v1/auth/status" in js
    assert "/api/v1/admin/users" in js
    assert "/api/v1/admin/groups" in js
    assert "/api/v1/admin/api-keys" in js
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_admin_metadata_text_roundtrip_via_web_proxy(web_base_url, web_username, web_password, test_timeout):
    """
    R5.5.1: Web UI admin workflow to view/edit metadata text must operate via API proxy.
    This test performs a safe round-trip write (same content) to avoid changing semantics.
    """
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    r_get = session.client.get(f"{web_base_url}/api/v1/admin/metadata/text")
    assert r_get.status_code == 200, r_get.text[:200]
    payload = r_get.json() or {}
    assert payload.get("success") is True
    original_text = str(payload.get("metadata_text") or "")

    r_put = session.client.put(
        f"{web_base_url}/api/v1/admin/metadata/text",
        json={"metadata_text": original_text},
        headers={"Content-Type": "application/json"},
    )
    assert r_put.status_code == 200, r_put.text[:200]
    put_payload = r_put.json() or {}
    assert put_payload.get("success") is True

    session.client.close()
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_admin_metadata_record_roundtrip_via_web_proxy(web_base_url, web_username, web_password, test_timeout):
    """
    R5.5.2: Web UI admin workflow to view/edit per-table metadata records must operate via API proxy.
    Uses rebuild=false and round-trips the existing record to avoid altering context.
    """
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    # Pick an enabled table and find one with an existing metadata record (record != None)
    ctx = session.client.get(f"{web_base_url}/api/v1/context/full").json() or {}
    tables = [t for t in (ctx.get("tables") or []) if isinstance(t, dict) and t.get("enabled", True) and t.get("name")]
    assert tables, "No enabled tables found"

    table_name = None
    record = None
    for t in tables[: min(25, len(tables))]:
        name = str(t.get("name") or "")
        r = session.client.get(f"{web_base_url}/api/v1/admin/metadata/records/{name}")
        if r.status_code != 200:
            continue
        p = r.json() or {}
        if p.get("success") is True and p.get("record") is not None:
            table_name = name
            record = p.get("record") or {}
            break

    assert table_name and record is not None, "Could not find an existing metadata record to round-trip"

    # Upsert using the allowed fields only, rebuild=false
    allowed = ["title", "description", "source", "creator", "url", "notes"]
    body = {k: (record.get(k) if isinstance(record, dict) else "") for k in allowed}

    r_put = session.client.put(
        f"{web_base_url}/api/v1/admin/metadata/records/{table_name}?rebuild=false",
        json=body,
        headers={"Content-Type": "application/json"},
    )
    assert r_put.status_code == 200, r_put.text[:200]
    put_payload = r_put.json() or {}
    assert put_payload.get("success") is True

    session.client.close()
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_admin_can_clear_logs_via_web_proxy(web_base_url, web_username, web_password, test_timeout):
    """
    Web UI Logs panel includes an admin-only clear operation (proxied to POST /logs/clear).
    """
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    # Read logs first (type-aware)
    r0 = session.client.get(f"{web_base_url}/api/v1/logs?lines=10&log_type=api")
    assert r0.status_code == 200, r0.text[:200]
    p0 = r0.json() or {}
    assert p0.get("success") is True

    # Clear logs (defaults to API logs on the API server)
    r1 = session.client.post(f"{web_base_url}/api/v1/logs/clear")
    assert r1.status_code == 200, r1.text[:200]
    p1 = r1.json() or {}
    assert p1.get("success") is True

    # Logs endpoint remains functional after clear
    r2 = session.client.get(f"{web_base_url}/api/v1/logs?lines=10&log_type=api")
    assert r2.status_code == 200, r2.text[:200]
    p2 = r2.json() or {}
    assert p2.get("success") is True

    session.client.close()
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_admin_can_rebuild_system_context_via_web_proxy(web_base_url, web_username, web_password, test_timeout):
    """
    Web UI Data Context panel exposes an admin-only rebuild of system_context.md (proxied).
    """
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    r = session.client.post(f"{web_base_url}/api/v1/context/rebuild_system_context")
    assert r.status_code == 200, r.text[:200]
    payload = r.json() or {}
    assert payload.get("success") is True
    assert isinstance(payload.get("validation"), dict)

    session.client.close()
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_admin_i18n_build_and_remove_via_web_proxy(web_base_url, web_username, web_password, test_timeout):
    """
    Web UI Data Context panel exposes admin-only i18n build/remove operations (proxied).
    This environment may not have languages.supported configured; validate the real API behaviour and passthrough.
    """
    session = login_webui_json(
        web_base_url=web_base_url,
        username=web_username,
        password=web_password,
        timeout_seconds=float(test_timeout),
    )

    # Build: use missing language to exercise fast validation path (avoids long LLM work).
    build = session.client.post(
        f"{web_base_url}/api/v1/context/i18n/build",
        json={},
        headers={"Content-Type": "application/json"},
    )
    assert build.status_code == 200, build.text[:200]
    build_payload = build.json() or {}
    assert build_payload.get("success") is False
    assert "language" in str(build_payload.get("error") or "").lower()

    # Remove is idempotent (should succeed even if nothing to remove)
    remove = session.client.post(
        f"{web_base_url}/api/v1/context/i18n/remove",
        json={"language": "xx"},
        headers={"Content-Type": "application/json"},
    )
    assert remove.status_code == 200, remove.text[:200]
    remove_payload = remove.json() or {}
    assert remove_payload.get("success") is True
    assert remove_payload.get("language") == "xx"

    session.client.close()
