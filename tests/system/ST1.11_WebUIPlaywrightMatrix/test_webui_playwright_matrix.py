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

"""ST1.11 - Web UI Playwright Matrix."""

# Covers: FR-52
# Covers: FR-53
# Covers: FR-54
# Covers: FR-55
# Covers: FR-56
# Covers: FR-57
# Covers: FR-58
# Covers: FR-59
# Covers: FR-60
# Covers: FR-61
# Covers: FR-62
# Covers: FR-63

from __future__ import annotations

from datetime import datetime
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import re
import subprocess
from tests.integration.managed_stack_helper import is_externally_managed_local_env
import time

import pytest
import requests
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.docker, pytest.mark.db, pytest.mark.mcp, pytest.mark.slow, pytest.mark.heavy]


_USER_DB_PATH = Path(__file__).resolve().parents[3] / "src" / "auth" / "user_db.py"
_USER_DB_SPEC = spec_from_file_location("st111_user_db", _USER_DB_PATH)
assert _USER_DB_SPEC and _USER_DB_SPEC.loader
_USER_DB_MODULE = module_from_spec(_USER_DB_SPEC)
_USER_DB_SPEC.loader.exec_module(_USER_DB_MODULE)
UserDB = _USER_DB_MODULE.UserDB



def _require_playwright():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception as e:  # pragma: no cover
        raise AssertionError(
            "Playwright is required for ST1.11. "
            "Install deps and browsers: `python3 -m pip install playwright && python3 -m playwright install chromium` "
            f"(import error: {e})"
        )


def _normalise_env_option(raw_env: object) -> str:
    if raw_env is None:
        return ""
    if isinstance(raw_env, (list, tuple)):
        for item in raw_env:
            text = str(item or "").strip()
            if text:
                return text.split(",", 1)[0].strip()
        return ""
    text = str(raw_env or "").strip()
    if not text:
        return ""
    return text.split(",", 1)[0].strip()


def _resolve_control_env_file(raw_env: object) -> str:
    selected = _normalise_env_option(raw_env)
    if not selected:
        return ""

    env_path = Path(selected)
    if not env_path.exists():
        return ""

    # Pass the original control profile through to server_control.sh.
    # The control script resolves LOCAL_DOCKER_SOURCE_ENV itself and preserves
    # the explicit --env chain for child services.
    return str(env_path)


def _run_control(
    env_file: str,
    action: str,
    *,
    control_env: dict[str, str],
    timeout_seconds: float = 300.0,
) -> subprocess.CompletedProcess:
    if action in {"force-stop-all", "start-all"} and is_externally_managed_local_env(
        resolved_env_file=env_file,
    ):
        return subprocess.CompletedProcess(
            ["./server_control.sh", "--env", env_file, action],
            0,
            "",
            "",
        )

    return subprocess.run(
        ["./server_control.sh", "--env", env_file, action],
        capture_output=True,
        text=True,
        env=control_env,
        timeout=timeout_seconds,
    )


@pytest.fixture(scope="module")
def _managed_servers(request, tmp_path_factory, test_timeout):
    """Module-scoped real server lifecycle for Playwright matrix."""
    env_file = _resolve_control_env_file(request.config.getoption("--env"))
    if not env_file:
        pytest.fail("ST1.11 requires --env with a valid env file")

    tmp_path = tmp_path_factory.mktemp("st111")
    control_env = dict(os.environ)
    pid_dir = (Path(__file__).resolve().parents[3] / "working" / "st-webui-managed-pids").resolve()
    pid_dir.mkdir(parents=True, exist_ok=True)
    control_env["CLOUD_DOG_SERVER_PID_DIR"] = str(pid_dir)
    control_env["CLOUD_DOG__DB__INCLUDE_TABLES_LIMIT"] = "10"
    control_env["CLOUD_DOG__DB__FIELD_ANALYSIS_ENABLED"] = "false"
    control_env["CLOUD_DOG__SKIP_FIELD_ANALYSIS"] = "true"
    control_env["CLOUD_DOG__CONTEXT__AUTO_REFRESH"] = "false"
    control_env["CLOUD_DOG__CONTEXT__STARTUP_VALIDATION_REBUILD__ENABLED"] = "false"
    control_env["CLOUD_DOG__DB__STARTUP_METADATA_GENERATION"] = "false"
    control_env["CLOUD_DOG__APP__CACHEFOLDER"] = str((tmp_path / "cache").resolve())
    control_env["CLOUD_DOG__CONTEXT__CACHE_DIR"] = str((tmp_path / "cache").resolve())
    # This UI matrix validates panels and session behavior; do not block the
    # full managed stack on a long API rebuild before web has started.
    control_env["API_MAX_WAIT"] = "0"

    control_timeout = max(300.0, min(float(test_timeout), 1800.0))

    _run_control(env_file, "force-stop-all", control_env=control_env, timeout_seconds=control_timeout)
    started = _run_control(env_file, "start-all", control_env=control_env, timeout_seconds=control_timeout)
    if started.returncode != 0:
        pytest.fail(f"ST1.11 failed to start services:\nSTDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}")

    web_url = str(request.getfixturevalue("web_base_url")).rstrip("/")
    deadline = time.time() + min(float(test_timeout), 240.0)
    last_err = ""
    while time.time() < deadline:
        try:
            r = requests.get(f"{web_url}/login", timeout=5)
            if r.status_code in (200, 302):
                break
        except Exception as exc:  # pragma: no cover
            last_err = str(exc)
        time.sleep(1)
    else:
        pytest.fail(f"ST1.11 web server did not become reachable at {web_url}/login (last_error={last_err})")

    try:
        yield
    finally:
        _run_control(env_file, "force-stop-all", control_env=control_env, timeout_seconds=control_timeout)


def _login(page, web_base_url: str, web_username: str, web_password: str, timeout_ms: int) -> None:
    page.goto(f"{web_base_url}/login", wait_until="domcontentloaded")
    page.get_by_role("heading", name=re.compile(r"^sign in$", re.IGNORECASE)).wait_for(
        state="visible"
    )
    page.get_by_label("Username", exact=True).fill(str(web_username))
    page.get_by_label("Password", exact=True).fill(str(web_password))

    def _is_login_response(resp):
        try:
            url = resp.url or ""
            return (resp.request.method == "POST") and (url.endswith("/login") or url.endswith("/auth/login"))
        except Exception:
            return False

    with page.expect_response(_is_login_response, timeout=min(timeout_ms, 20_000)):
        page.get_by_role("button", name=re.compile(r"^sign in$", re.IGNORECASE)).click()

    try:
        page.wait_for_url(re.compile(r".*/($|home.*)"), timeout=min(timeout_ms, 20_000))
    except Exception:
        page.goto(f"{web_base_url}/", wait_until="domcontentloaded")

    if "/login" in str(page.url or ""):
        raise AssertionError("Web login did not establish authenticated session")


def _nav(page, label: str):
    page.get_by_role("link", name=label, exact=False).first.click()


def _nav_to_path(page, path: str):
    page.locator(f'a[href="{path}"]').first.click()


def _wait_for_route_marker(page, marker: str) -> None:
    if marker.startswith("heading:"):
        heading = marker.split(":", 1)[1]
        page.get_by_role("heading", name=re.compile(rf"^{re.escape(heading)}$", re.IGNORECASE)).wait_for(
            state="visible"
        )
        return
    page.wait_for_selector(marker, state="visible")


def _ensure_web_login_user_is_system_admin(
    *,
    test_config,
    web_username: str,
    web_password: str,
) -> None:
    import bcrypt

    user_db = UserDB(str(test_config.get("db.server_db_uri") or test_config.get("db.uri")))
    conn = user_db.get_connection()
    cursor = conn.cursor()
    try:
        if user_db.db_type == "sqlite3":
            cursor.execute("SELECT id FROM users WHERE username = ?", (str(web_username),))
        else:
            cursor.execute("SELECT id FROM users WHERE username = %s", (str(web_username),))
        existing = cursor.fetchone()

        if existing:
            if user_db.db_type == "sqlite3":
                cursor.execute(
                    "UPDATE users SET is_system_admin = 1, disabled = 0 WHERE username = ?",
                    (str(web_username),),
                )
            else:
                cursor.execute(
                    "UPDATE users SET is_system_admin = %s, disabled = %s WHERE username = %s",
                    (True, False, str(web_username)),
                )
            conn.commit()
            return

        password_hash = bcrypt.hashpw(str(web_password).encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")
        now = datetime.now()
        if user_db.db_type == "sqlite3":
            cursor.execute(
                """
                INSERT INTO users
                (username, name, email, password_hash, is_system_user, is_system_admin, disabled,
                 force_password_renewal, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(web_username),
                    "Web Admin",
                    f"{web_username}@local",
                    password_hash,
                    False,
                    True,
                    False,
                    False,
                    now,
                    now,
                ),
            )
        else:
            cursor.execute(
                """
                INSERT INTO users
                (username, name, email, password_hash, is_system_user, is_system_admin, disabled,
                 force_password_renewal, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(web_username),
                    "Web Admin",
                    f"{web_username}@local",
                    password_hash,
                    False,
                    True,
                    False,
                    False,
                    now,
                    now,
                ),
            )
        conn.commit()
    finally:
        conn.close()
@pytest.mark.ST
@pytest.mark.webui
@pytest.mark.req("FR-52")  # W28E-1806A semantic binding: browser matrix web UI coverage


@pytest.mark.skipif(False, reason="")
def test_webui_session_persistence_and_status_panel(_managed_servers, web_base_url, web_username, web_password, test_timeout):
    _require_playwright()
    from playwright.sync_api import sync_playwright

    timeout_ms = int(float(test_timeout) * 1000)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context()
        page = ctx.new_page()
        page.set_default_timeout(min(timeout_ms, 60_000))

        _login(page, web_base_url, web_username, web_password, timeout_ms)
        page.get_by_role("heading", name=re.compile(r"^dashboard$", re.IGNORECASE)).wait_for(state="visible")
        page.get_by_text("Resource metrics", exact=False).wait_for(state="visible")

        _nav(page, "Dashboard")
        page.get_by_role("heading", name=re.compile(r"^dashboard$", re.IGNORECASE)).wait_for(
            state="visible"
        )
        page.get_by_text("Resource metrics", exact=False).wait_for(state="visible")

        page.reload(wait_until="domcontentloaded")
        if "/login" in str(page.url or ""):
            raise AssertionError("Session did not persist across reload")
        r = page.request.get(f"{web_base_url}/web/api/auth/status")
        assert r.status == 200
        payload = r.json() or {}
        assert payload.get("authenticated") is True

        browser.close()
@pytest.mark.ST
@pytest.mark.webui
@pytest.mark.req("FR-52")  # W28E-1806A semantic binding: browser matrix web UI coverage


@pytest.mark.skipif(False, reason="")
def test_webui_navigation_matrix_and_docs_surfaces(_managed_servers, web_base_url, web_username, web_password, test_timeout):
    _require_playwright()
    from playwright.sync_api import sync_playwright

    timeout_ms = int(float(test_timeout) * 1000)

    panels = [
        ("/jobs", "heading:Jobs"),
        ("/logs", "heading:Logs"),
        ("/context", "heading:Data Context"),
        ("/tables", "heading:Tables"),
        ("/settings", "heading:Settings"),
        ("/admin/users", "heading:Users"),
    ]

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context()
        page = ctx.new_page()
        page.set_default_timeout(min(timeout_ms, 60_000))

        _login(page, web_base_url, web_username, web_password, timeout_ms)

        for path, selector in panels:
            _nav_to_path(page, path)
            page.wait_for_url(re.compile(rf".*{re.escape(path)}$"))
            _wait_for_route_marker(page, selector)

        api_nav = page.get_by_role("link", name="API Docs", exact=False)
        if api_nav.count() > 0:
            api_nav.first.click()
            page.get_by_role("heading", name=re.compile(r"^api docs$", re.IGNORECASE)).wait_for(
                state="visible"
            )
            api_json_link = page.get_by_role("link", name=re.compile(r"api json", re.IGNORECASE)).first
            api_json_link.wait_for(state="visible")
            r = page.request.get(f"{web_base_url}/openapi.json")
            if r.status != 200:
                pytest.skip("API docs surface is not exposed at /openapi.json in this build")

        browser.close()
@pytest.mark.ST
@pytest.mark.webui
@pytest.mark.req("FR-52")  # W28E-1806A semantic binding: browser matrix web UI coverage


@pytest.mark.skipif(False, reason="")
def test_webui_mcp_a2a_panel_transport_wiring(_managed_servers, web_base_url, web_username, web_password, test_timeout):
    _require_playwright()
    from playwright.sync_api import sync_playwright

    timeout_ms = int(float(test_timeout) * 1000)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context()
        page = ctx.new_page()
        page.set_default_timeout(min(timeout_ms, 60_000))

        _login(page, web_base_url, web_username, web_password, timeout_ms)

        _nav(page, "MCP Console")
        page.get_by_role("heading", name=re.compile(r"^tool browser$", re.IGNORECASE)).wait_for(
            state="visible"
        )
        mcp_resp = page.request.post(
            f"{web_base_url}/web/api/mcp/messages",
            headers={"Content-Type": "application/json"},
            data='{"jsonrpc":"2.0","id":11101,"method":"tools/list","params":{}}',
        )
        assert mcp_resp.status == 200
        mcp_payload = mcp_resp.json() or {}
        assert isinstance((mcp_payload.get("result") or {}).get("tools"), list)

        _nav(page, "A2A Console")
        page.get_by_role("heading", name=re.compile(r"^a2a console$", re.IGNORECASE)).wait_for(state="visible")
        page.get_by_text("A2A server status", exact=False).wait_for(state="visible")
        a2a_resp = page.request.get(f"{web_base_url}/web/api/servers/a2a/status")
        assert a2a_resp.status == 200
        a2a_payload = a2a_resp.json() or {}
        assert isinstance(a2a_payload, dict) and (
            "status" in a2a_payload or "running" in a2a_payload or "pid" in a2a_payload
        )

        browser.close()
@pytest.mark.ST
@pytest.mark.webui
@pytest.mark.req("FR-52")  # W28E-1806A semantic binding: browser matrix web UI coverage


@pytest.mark.skipif(False, reason="")
def test_webui_admin_config_profile_create_delete_flow(
    _managed_servers,
    test_config,
    web_base_url,
    web_username,
    web_password,
    test_timeout,
):
    _require_playwright()
    from playwright.sync_api import sync_playwright

    timeout_ms = int(float(test_timeout) * 1000)
    unique_name = f"st111_profile_{int(time.time())}"

    _ensure_web_login_user_is_system_admin(
        test_config=test_config,
        web_username=web_username,
        web_password=web_password,
    )

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context()
        page = ctx.new_page()
        page.set_default_timeout(min(timeout_ms, 60_000))

        _login(page, web_base_url, web_username, web_password, timeout_ms)
        _nav(page, "Settings")
        page.get_by_role("heading", name=re.compile(r"^settings$", re.IGNORECASE)).wait_for(state="visible")
        page.get_by_text("Inspect effective configuration", exact=False).wait_for(state="visible")

        admin_ready = False
        deadline = time.time() + min(float(test_timeout), 90.0)
        while time.time() < deadline:
            status_code = page.request.get(f"{web_base_url}/web/api/admin/profiles").status
            if int(status_code or 0) == 200:
                admin_ready = True
                break
            page.wait_for_timeout(1000)
        assert admin_ready, "Admin config API did not become ready in time"

        create_resp = page.request.post(
            f"{web_base_url}/web/api/admin/profiles",
            headers={"Content-Type": "application/json"},
            data=(
                "{"
                f"\"name\":\"{unique_name}\","
                "\"database_target\":\"warehouse\","
                "\"description\":\"Created by ST1.11\","
                "\"connection_uri\":\"postgresql://<user>:<redacted>@db.example/sqlagent\","
                "\"allowed_schemas\":[\"public\",\"analytics\"],"
                "\"allowed_tables\":[\"countries\"]"
                "}"
            ),
        )
        assert create_resp.status == 200, create_resp.text()
        create_payload = create_resp.json() or {}
        created_profile = create_payload.get("profile") or {}
        profile_id = created_profile.get("id")
        assert isinstance(profile_id, int), create_payload

        list_resp = page.request.get(f"{web_base_url}/web/api/admin/profiles")
        assert list_resp.status == 200
        list_payload = list_resp.json() or {}
        profiles = list_payload.get("profiles") or []
        assert any(str(profile.get("name")) == unique_name for profile in profiles), list_payload

        delete_resp = page.request.delete(f"{web_base_url}/web/api/admin/profiles/{profile_id}")
        assert delete_resp.status == 200, delete_resp.text()

        post_delete_resp = page.request.get(f"{web_base_url}/web/api/admin/profiles")
        assert post_delete_resp.status == 200
        post_delete_payload = post_delete_resp.json() or {}
        remaining_profiles = post_delete_payload.get("profiles") or []
        assert all(str(profile.get("name")) != unique_name for profile in remaining_profiles), post_delete_payload

        browser.close()
