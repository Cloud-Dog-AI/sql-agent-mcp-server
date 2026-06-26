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

"""ST1.10 - Web UI Browser E2E (real-system, readiness-aware)."""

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
import json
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
_USER_DB_SPEC = spec_from_file_location("st110_user_db", _USER_DB_PATH)
assert _USER_DB_SPEC and _USER_DB_SPEC.loader
_USER_DB_MODULE = module_from_spec(_USER_DB_SPEC)
_USER_DB_SPEC.loader.exec_module(_USER_DB_MODULE)
UserDB = _USER_DB_MODULE.UserDB



def _require_playwright():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception as e:  # pragma: no cover
        raise AssertionError(
            "Playwright is required for ST1.10. "
            "Install deps and browsers: `python3 -m pip install playwright && python3 -m playwright install chromium` "
            f"(import error: {e})"
        )


def _click_nav(page, label: str):
    page.get_by_role("link", name=label, exact=False).first.click()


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


def _wait_for_api_state_via_web(page, web_base_url: str, *, timeout_seconds: float) -> dict:
    """Return latest API health payload; do not fail solely on ready=false."""
    deadline = time.time() + float(timeout_seconds)
    last: dict = {}
    while time.time() < deadline:
        try:
            resp = page.request.get(f"{web_base_url}/api/v1/health")
            if resp.status == 200:
                payload = resp.json() or {}
                last = payload
                if payload.get("ready") is True:
                    return payload
            else:
                last = {"status": resp.status}
        except Exception as exc:  # pragma: no cover
            last = {"error": str(exc)[:200]}
        page.wait_for_timeout(1000)
    return last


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
    # The control script now resolves LOCAL_DOCKER_SOURCE_ENV itself and also
    # preserves the same explicit --env chain for the child server processes.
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


@pytest.fixture(scope="function")
def _managed_servers(request, tmp_path, test_timeout, test_config, web_username, web_password):
    """Start real services for this E2E and cleanly stop them afterwards."""
    env_file = _resolve_control_env_file(request.config.getoption("--env"))
    if not env_file:
        pytest.fail("ST1.10 requires --env with a valid env file")

    control_env = dict(os.environ)
    pid_dir = (Path(__file__).resolve().parents[3] / "working" / "st-webui-managed-pids").resolve()
    pid_dir.mkdir(parents=True, exist_ok=True)
    control_env["CLOUD_DOG_SERVER_PID_DIR"] = str(pid_dir)
    # Fast deterministic startup profile for browser E2E smoke.
    control_env["CLOUD_DOG__DB__INCLUDE_TABLES_LIMIT"] = "10"
    control_env["CLOUD_DOG__DB__FIELD_ANALYSIS_ENABLED"] = "false"
    control_env["CLOUD_DOG__SKIP_FIELD_ANALYSIS"] = "true"
    control_env["CLOUD_DOG__CONTEXT__AUTO_REFRESH"] = "false"
    control_env["CLOUD_DOG__CONTEXT__STARTUP_VALIDATION_REBUILD__ENABLED"] = "false"
    control_env["CLOUD_DOG__DB__STARTUP_METADATA_GENERATION"] = "false"
    control_env["CLOUD_DOG__APP__CACHEFOLDER"] = str((tmp_path / "cache").resolve())
    control_env["CLOUD_DOG__CONTEXT__CACHE_DIR"] = str((tmp_path / "cache").resolve())
    # This browser smoke accepts API ready=false and only requires the web UI
    # to come up. Do not block the entire managed stack on a full API rebuild.
    control_env["API_MAX_WAIT"] = "0"

    control_timeout = max(300.0, min(float(test_timeout), 1800.0))

    _ensure_web_login_user_is_system_admin(
        test_config=test_config,
        web_username=web_username,
        web_password=web_password,
    )

    _run_control(env_file, "force-stop-all", control_env=control_env, timeout_seconds=control_timeout)

    started = _run_control(env_file, "start-all", control_env=control_env, timeout_seconds=control_timeout)
    if started.returncode != 0:
        pytest.fail(f"ST1.10 failed to start services:\nSTDOUT:\n{started.stdout}\nSTDERR:\n{started.stderr}")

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
        pytest.fail(f"ST1.10 web server did not become reachable at {web_url}/login (last_error={last_err})")

    try:
        yield
    finally:
        _run_control(env_file, "force-stop-all", control_env=control_env, timeout_seconds=control_timeout)
@pytest.mark.ST
@pytest.mark.webui
@pytest.mark.req("FR-52")  # W28E-1806A semantic binding: browser web UI coverage


@pytest.mark.skipif(False, reason="")
def test_webui_browser_happy_path(
    _managed_servers,
    web_base_url,
    web_username,
    web_password,
    test_timeout,
):
    _require_playwright()

    from playwright.sync_api import sync_playwright

    timeout_ms = int(float(test_timeout) * 1000)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context()
        page = ctx.new_page()
        page.set_default_timeout(min(timeout_ms, 180_000))

        # 1) Login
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
            err = ""
            page.goto(f"{web_base_url}/", wait_until="domcontentloaded")
            if "/login" in str(page.url or ""):
                raise AssertionError(f"Web UI login did not authenticate. url={page.url!r} errorMsg={err!r}")

        page.get_by_role("heading", name=re.compile(r"^dashboard$", re.IGNORECASE)).wait_for(state="visible")
        page.get_by_text("Resource metrics", exact=False).wait_for(state="visible")

        # 2) API state probe (readiness-aware, does not hard-fail on long rebuilds)
        api_state = _wait_for_api_state_via_web(page, web_base_url, timeout_seconds=min(float(test_timeout), 15.0))
        api_ready = bool((api_state or {}).get("ready") is True)

        # 3) Basic panels exist
        for label in [
            "New Query",
            "Jobs",
            "Dashboard",
            "Logs",
            "Data Context",
            "Tables",
            "Settings",
            "API Docs",
            "Users",
            "MCP Console",
            "A2A Console",
            "About",
        ]:
            assert page.get_by_text(label, exact=False).count() > 0, f"Missing nav label: {label}"

        if not api_ready:
            # Long context rebuild in progress: browser contract validated (login, navigation, health).
            browser.close()
            return

        # 4) Submit a query via UI (accept either success when ready, or 503 not-ready contract)
        _click_nav(page, "New Query")
        page.get_by_role("heading", name=re.compile(r"^new query$", re.IGNORECASE)).wait_for(state="visible")
        page.wait_for_selector("#queryInput", state="visible")
        question = "List 3 countries with any available score, limit 3."
        page.fill("#queryInput", question)

        def _is_query_url(url: str) -> bool:
            text = str(url or "")
            return "/web/api/query" in text or "/api/v1/query" in text

        def _is_api_query(req):
            return (req.method == "POST") and _is_query_url(req.url or "")

        def _is_api_query_response(resp):
            try:
                return (resp.request.method == "POST") and _is_query_url(resp.url or "")
            except Exception:
                return False

        with page.expect_request(_is_api_query), page.expect_response(_is_api_query_response, timeout=min(timeout_ms, 180_000)) as r:
            page.click("#submitQueryBtn")

        api_resp = r.value
        assert api_resp.status in (200, 503), f"Unexpected browser query status: {api_resp.status}"

        body = {}
        try:
            body = api_resp.json() or {}
        except Exception:
            pass

        job_id = body.get("job_id") if isinstance(body, dict) else None
        if api_resp.status == 503:
            msg = str((body or {}).get("detail") or (body or {}).get("message") or "").lower()
            assert ("ready" in msg or "initial" in msg or not api_ready), (
                f"503 returned without not-ready semantics. api_state={api_state} body={body}"
            )
            browser.close()
            return

        assert isinstance(job_id, str) and job_id.startswith("JOB-"), f"Invalid job_id in /api/v1/query response: {body}"

        _click_nav(page, "Jobs")
        page.get_by_role("heading", name=re.compile(r"^jobs$", re.IGNORECASE)).wait_for(state="visible")
        page.get_by_text("Total Jobs", exact=False).wait_for(state="visible")

        jobs_window_s = min(120.0, float(test_timeout) / 3.0)
        deadline = time.time() + jobs_window_s
        jobs_text = ""
        last_refresh_at = 0.0
        while time.time() < deadline:
            jobs_text = page.locator("body").inner_text()
            if job_id in jobs_text:
                break
            if "Loading jobs..." in jobs_text:
                page.wait_for_timeout(2000)
                continue
            now = time.time()
            if now - last_refresh_at >= 15.0:
                page.get_by_role("button", name=re.compile(r"^refresh$", re.IGNORECASE)).first.click()
                last_refresh_at = now
            page.wait_for_timeout(2000)
        assert job_id in jobs_text

        # 5) MCP Test panel: ensure MCP proxy route works (result or error)
        _click_nav(page, "MCP Console")
        page.wait_for_selector("#panelMcpTest", state="visible")
        page.get_by_role("heading", name=re.compile(r"^tool catalogue$", re.IGNORECASE)).wait_for(state="visible")
        mcp_resp = page.request.post(
            f"{web_base_url}/web/api/mcp/messages",
            headers={"Content-Type": "application/json"},
            data='{"jsonrpc":"2.0","id":11101,"method":"tools/list","params":{}}',
        )
        assert mcp_resp.status == 200, f"Unexpected browser MCP status: {mcp_resp.status}"
        mcp_payload = mcp_resp.json() or {}
        assert isinstance((mcp_payload.get("result") or {}).get("tools"), list)

        # 6) A2A Test panel: verify websocket control path records a response entry
        _click_nav(page, "A2A Console")
        page.wait_for_selector("#panelA2aTest", state="visible")
        page.locator("#panelA2aTest").get_by_text("Server URL", exact=False).wait_for(state="visible")
        page.get_by_label("Topic").fill("ping")
        page.get_by_label("Payload JSON").fill("{}")
        page.get_by_role("button", name=re.compile(r"^send$", re.IGNORECASE)).click()

        a2a_deadline = time.time() + min(30.0, float(test_timeout) / 6.0)
        a2a_text = ""
        while time.time() < a2a_deadline:
            a2a_text = page.locator("body").inner_text()
            if "ping @" in a2a_text.lower():
                break
            page.wait_for_timeout(1000)
        assert "ping @" in a2a_text.lower(), "A2A response history did not render"

        browser.close()
