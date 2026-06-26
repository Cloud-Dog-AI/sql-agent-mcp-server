#!/usr/bin/env python3

from __future__ import annotations

import time
from pathlib import Path

import pytest
from playwright.sync_api import Page

from tests.application.webui_e2e_support import (
    AdminApi,
    browser_fetch_json,
    capture_page,
    click_nav,
    login_via_browser,
    managed_page,
    normalize_localhost,
    page_timeout_ms,
    require_value,
    wait_for_heading,
    wait_until,
)


pytestmark = [pytest.mark.application, pytest.mark.slow]


LOCAL_SCREENSHOT_DIR = Path("working/W28A-453-local-screenshots")
SMOKE_QUERY = "Which 5 countries have the highest corruption perception scores in the latest available year?"
COMPLEX_QUERY = "Count rows in the countries table grouped by region."


def _attach_console_watch(page: Page) -> list[str]:
    issues: list[str] = []

    def on_console(message) -> None:
        text = f"{message.type}: {message.text}"
        lowered = text.lower()
        if "failed to load resource" in lowered and "401" in lowered:
            return
        if (
            message.type == "error"
            or "request failed" in lowered
            or "failed to load resource" in lowered
            or " 404 " in f" {lowered} "
            or " 406 " in f" {lowered} "
            or " 500 " in f" {lowered} "
        ):
            issues.append(text)

    def on_page_error(exc) -> None:
        issues.append(f"pageerror: {exc}")

    page.on("console", on_console)
    page.on("pageerror", on_page_error)
    return issues


def _assert_no_console_failures(issues: list[str], ignored_substrings: tuple[str, ...] = ()) -> None:
    filtered = [issue for issue in issues if not any(fragment in issue for fragment in ignored_substrings)]
    assert not filtered, "Browser console/page errors detected:\n" + "\n".join(filtered)


def _login(page: Page, base_url: str, username: str, password: str, timeout_ms: int, screenshot_prefix: str) -> list[str]:
    issues = _attach_console_watch(page)
    page.goto(f"{base_url}/login", wait_until="domcontentloaded")
    capture_page(page, f"{screenshot_prefix}_01_login", LOCAL_SCREENSHOT_DIR)
    page.get_by_label("Username", exact=True).wait_for(timeout=timeout_ms)
    page.get_by_label("Username", exact=True).fill(username)
    page.get_by_label("Password", exact=True).fill(password)
    capture_page(page, f"{screenshot_prefix}_02_credentials", LOCAL_SCREENSHOT_DIR)
    login_via_browser(page, base_url, username, password, timeout_ms)
    capture_page(page, f"{screenshot_prefix}_03_after_login", LOCAL_SCREENSHOT_DIR)
    return issues


def _run_wait_query(page: Page, base_url: str, question: str, timeout_s: float, screenshot_prefix: str) -> str:
    page.goto(f"{base_url}/query", wait_until="domcontentloaded")
    wait_for_heading(page, "New Query", int(timeout_s * 1000))
    page.locator("#queryInput").fill(question)
    page.locator('input[type="checkbox"]').set_checked(True)
    capture_page(page, f"{screenshot_prefix}_query_filled", LOCAL_SCREENSHOT_DIR)
    page.locator("#submitQueryBtn").click()

    def query_result_text() -> str | None:
        text = page.locator("body").inner_text()
        lowered = text.lower()
        if (
            "execution summary" in lowered
            and "loading a submitted query result" not in lowered
            and "job id" in lowered
            and "status" in lowered
            and ("select" in lowered or "json-structured flow" in lowered or "[query result]" in lowered)
        ):
            return text
        return None

    result_text = wait_until(query_result_text, timeout_s, f"query result for {question!r}")
    capture_page(page, f"{screenshot_prefix}_query_result", LOCAL_SCREENSHOT_DIR)
    return str(result_text)


def _wait_for_proxy_health(page: Page, timeout_s: float, require_ready: bool = False) -> dict:
    def health_payload() -> dict | None:
        result = browser_fetch_json(page, "GET", "/api/v1/health")
        if not result.get("ok") or not isinstance(result.get("data"), dict):
            return None
        payload = result["data"]
        if payload.get("status") in {None, "unknown"}:
            return None
        if require_ready and payload.get("ready") is not True:
            return None
        return payload

    return wait_until(health_payload, timeout_s, "proxy health")
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_s1_admin_login_dashboard_ready_local(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)

    with managed_page("w28a-453-s1-login", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
        issues = _login(page, base_url, username, password, timeout_ms, "s1")
        payload = _wait_for_proxy_health(page, timeout_s, require_ready=True)
        wait_until(
            lambda: text
            if "resource metrics" in (text := page.locator("body").inner_text().lower())
            and "recent audit activity" in text
            and "context tables" in text
            else None,
            timeout_s,
            "dashboard widgets",
        )
        dashboard_text = page.locator("body").inner_text().lower()
        assert "dashboard" in dashboard_text
        assert "resource metrics" in dashboard_text
        assert "recent audit activity" in dashboard_text
        assert int(payload.get("tables") or 0) > 0
        capture_page(page, "s1_04_dashboard", LOCAL_SCREENSHOT_DIR)
        _assert_no_console_failures(issues)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_s2_dashboard_verification_local(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)

    with managed_page("w28a-453-s2-dashboard", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
        issues = _login(page, base_url, username, password, timeout_ms, "s2")
        _wait_for_proxy_health(page, float(test_timeout), require_ready=True)
        wait_until(
            lambda: text
            if "context tables" in (text := page.locator("body").inner_text().lower())
            and "resource metrics" in text
            and "recent audit activity" in text
            else None,
            float(test_timeout),
            "dashboard data loaded",
        )
        body = page.locator("body").inner_text().lower()
        assert "api" in body
        assert "connected dbs" in body
        assert "context tables" in body
        assert "resource metrics" in body
        assert "recent audit activity" in body
        assert "new query" in body
        capture_page(page, "s2_04_dashboard_widgets", LOCAL_SCREENSHOT_DIR)
        _assert_no_console_failures(issues)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_s3_submit_query_local(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)

    with managed_page("w28a-453-s3-query", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
        issues = _login(page, base_url, username, password, timeout_ms, "s3")
        _wait_for_proxy_health(page, timeout_s, require_ready=True)
        result_text = _run_wait_query(page, base_url, SMOKE_QUERY, timeout_s, "s3")
        assert "SELECT" in result_text
        assert "[Query Result]" in result_text
        _assert_no_console_failures(issues)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_s4_view_context_local(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)

    with managed_page("w28a-453-s4-context", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
        issues = _login(page, base_url, username, password, timeout_ms, "s4")
        click_nav(page, "Data Context")
        wait_for_heading(page, "Data Context", timeout_ms)
        capture_page(page, "s4_04_context_before_load", LOCAL_SCREENSHOT_DIR)
        context_payload = wait_until(
            lambda: result["data"]
            if (result := browser_fetch_json(page, "GET", "/api/v1/context/full")).get("ok")
            and isinstance(result.get("data"), dict)
            and len((result["data"].get("tables") or [])) > 0
            else None,
            timeout_s,
            "context payload",
        )
        wait_until(
            lambda: text
            if "context inventory" in (text := page.locator("body").inner_text().lower())
            and "validation workspace" in text
            and "system context" in text
            and (
                "no table selected" in text
                or "selected table validation" in text
                or "sample rows" in text
            )
            and len((context_payload.get("tables") or [])) > 0
            else None,
            timeout_s,
            "context page data",
        )
        capture_page(page, "s4_05_context_loaded", LOCAL_SCREENSHOT_DIR)
        _assert_no_console_failures(
            issues,
            ("the server responded with a status of 404 (Not Found)",),
        )
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_s5_view_tables_local(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)

    with managed_page("w28a-453-s5-tables", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
        issues = _login(page, base_url, username, password, timeout_ms, "s5")
        click_nav(page, "Tables")
        wait_for_heading(page, "Tables", timeout_ms)
        capture_page(page, "s5_04_tables_before_load", LOCAL_SCREENSHOT_DIR)
        tables_payload = wait_until(
            lambda: result["data"]
            if (result := browser_fetch_json(page, "GET", "/api/v1/tables")).get("ok")
            and isinstance(result.get("data"), dict)
            and len((result["data"].get("tables") or [])) > 0
            else None,
            timeout_s,
            "tables payload",
        )
        wait_until(
            lambda: text
            if "table inventory" in (text := page.locator("body").inner_text().lower())
            and "columns" in text
            and "rows" in text
            and len((tables_payload.get("tables") or [])) > 10
            else None,
            timeout_s,
            "table inventory with metadata",
        )
        capture_page(page, "s5_05_tables_loaded", LOCAL_SCREENSHOT_DIR)
        _assert_no_console_failures(issues)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_s6_jobs_local(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)
    question = "Show all tables"

    with managed_page("w28a-453-s6-jobs", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
        issues = _login(page, base_url, username, password, timeout_ms, "s6")
        _wait_for_proxy_health(page, timeout_s, require_ready=True)
        page.goto(f"{base_url}/query", wait_until="domcontentloaded")
        wait_for_heading(page, "New Query", timeout_ms)
        page.locator("#queryInput").fill(question)
        capture_page(page, "s6_04_query_filled", LOCAL_SCREENSHOT_DIR)
        page.locator("#submitQueryBtn").click()
        wait_until(
            lambda: text
            if "job-" in (text := page.locator("body").inner_text().lower())
            else None,
            timeout_s,
            "job reference after async query",
        )
        click_nav(page, "Jobs")
        wait_for_heading(page, "Jobs", timeout_ms)
        wait_until(
            lambda: text
            if question.lower() in (text := page.locator("body").inner_text().lower())
            and "total jobs" in text
            and "queue depth" in text
            else None,
            timeout_s,
            "jobs list showing submitted query",
        )
        capture_page(page, "s6_05_jobs_loaded", LOCAL_SCREENSHOT_DIR)
        _assert_no_console_failures(issues)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_s7_status_activity_local(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)

    with managed_page("w28a-453-s7-status", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
        issues = _login(page, base_url, username, password, timeout_ms, "s7")
        wait_for_heading(page, "Dashboard", timeout_ms)
        _wait_for_proxy_health(page, float(test_timeout), require_ready=False)
        body = page.locator("body").inner_text()
        assert "Dashboard" in body
        assert "Resource metrics" in body
        assert "Recent audit activity" in body
        assert "MCP" in body
        assert "A2A" in body
        capture_page(page, "s7_04_status_activity", LOCAL_SCREENSHOT_DIR)
        _assert_no_console_failures(issues)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_s8_logs_local(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)

    with managed_page("w28a-453-s8-logs", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
        issues = _login(page, base_url, username, password, timeout_ms, "s8")
        click_nav(page, "Logs")
        wait_for_heading(page, "Logs", timeout_ms)
        capture_page(page, "s8_04_logs_api", LOCAL_SCREENSHOT_DIR)
        wait_until(
            lambda: text
            if "loading logs..." not in (text := page.locator("#panelLogs").inner_text().lower())
            and "log source" in text
            and "search logs" in text
            and "columns" in text
            else None,
            timeout_s,
            "logs panel content",
        )
        assert page.locator("#panelLogs").inner_text().strip()
        assert page.get_by_label("Log source").count() == 1
        assert page.get_by_label("Search logs").count() == 1
        for log_type in ("audit", "web"):
            page.get_by_label("Log source").select_option(log_type)
            wait_until(
                lambda: text
                if "loading logs..." not in (text := page.locator("#panelLogs").inner_text().lower())
                and (
                    ("audit trail" in text and log_type == "audit")
                    or ("web server" in text and log_type == "web")
                )
                else None,
                timeout_s,
                f"{log_type} log content",
            )
            capture_page(page, f"s8_05_{log_type}_logs", LOCAL_SCREENSHOT_DIR)
        _assert_no_console_failures(issues)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_s9_config_local(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)
    llm_model = str(test_config.get("llm.model") or "").lower()
    llm_base_url = str(test_config.get("llm.base_url") or "").lower()
    db_uri = str(test_config.get("db.uri") or "").lower()

    with managed_page("w28a-453-s9-config", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
        issues = _login(page, base_url, username, password, timeout_ms, "s9")
        page.goto(f"{base_url}/config", wait_until="domcontentloaded")
        wait_for_heading(page, "Config", timeout_ms)
        capture_page(page, "s9_04_config_before_load", LOCAL_SCREENSHOT_DIR)
        config_payload = wait_until(
            lambda: result["data"]
            if (result := browser_fetch_json(page, "GET", "/api/v1/config")).get("ok")
            and isinstance(result.get("data"), dict)
            else None,
            timeout_s,
            "config payload",
        )
        wait_until(
            lambda: text
            if "masked config payload" in (text := page.locator("body").inner_text().lower())
            and (not llm_model or llm_model in str(config_payload).lower())
            and (not llm_base_url or llm_base_url in str(config_payload).lower())
            and (not db_uri or db_uri in str(config_payload).lower())
            else None,
            timeout_s,
            "config values",
        )
        capture_page(page, "s9_05_config_loaded", LOCAL_SCREENSHOT_DIR)
        _assert_no_console_failures(issues)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_s10_user_crud_local(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)
    suffix = str(time.time_ns())
    user_name = f"forensic-sql-user-{suffix}"
    updated_name = f"Forensic SQL Updated {suffix}"

    with managed_page("w28a-453-s10-users", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
        issues = _login(page, base_url, username, password, timeout_ms, "s10")
        click_nav(page, "Users")
        wait_for_heading(page, "Users", timeout_ms)
        capture_page(page, "s10_04_users_before", LOCAL_SCREENSHOT_DIR)

        page.locator("#user-open-create-btn").click()
        page.locator("#ef-username").fill(user_name)
        page.locator("#ef-name").fill(f"Forensic SQL User {suffix}")
        page.locator("#ef-email").fill(f"{user_name}@example.com")
        page.locator("#ef-password").fill(f"Pw!{suffix}Aa9")
        capture_page(page, "s10_05_users_create_form", LOCAL_SCREENSHOT_DIR)
        page.get_by_role("button", name="Save").click()
        created_user = wait_until(
            lambda: next(
                (
                    item
                    for item in (browser_fetch_json(page, "GET", "/api/v1/admin/users?include_disabled=true").get("data", {}) or {}).get("users", [])
                    if item.get("username") == user_name
                ),
                None,
            ),
            timeout_s,
            "created user payload",
        )
        created_user_id = int(created_user["id"])
        wait_until(lambda: user_name in page.locator("#panelUsers").inner_text(), timeout_s, "created user in list")
        capture_page(page, "s10_06_users_created", LOCAL_SCREENSHOT_DIR)

        page.locator(f"#user-edit-{created_user_id}").click()
        page.locator("#ef-name").fill(updated_name)
        page.locator("#ef-isSystemAdmin").select_option("true")
        capture_page(page, "s10_07_users_edit_form", LOCAL_SCREENSHOT_DIR)
        page.get_by_role("button", name="Save").click()
        wait_until(
            lambda: next(
                (
                    item
                    for item in (browser_fetch_json(page, "GET", "/api/v1/admin/users?include_disabled=true").get("data", {}) or {}).get("users", [])
                    if item.get("id") == created_user_id and item.get("name") == updated_name and item.get("is_system_admin") is True
                ),
                None,
            ),
            timeout_s,
            "updated user payload",
        )
        wait_until(lambda: updated_name in page.locator("#panelUsers").inner_text(), timeout_s, "updated user in list")
        capture_page(page, "s10_08_users_updated", LOCAL_SCREENSHOT_DIR)

        page.once("dialog", lambda dialog: dialog.accept())
        page.locator(f"#user-delete-{created_user_id}").click()
        wait_until(
            lambda: next(
                (
                    item
                    for item in (browser_fetch_json(page, "GET", "/api/v1/admin/users?include_disabled=true").get("data", {}) or {}).get("users", [])
                    if item.get("id") == created_user_id
                ),
                None,
            )
            is None,
            timeout_s,
            "deleted user removed from API",
        )
        wait_until(lambda: user_name not in page.locator("#panelUsers").inner_text(), timeout_s, "deleted user removed")
        capture_page(page, "s10_09_users_deleted", LOCAL_SCREENSHOT_DIR)
        _assert_no_console_failures(issues)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_s11_group_crud_local(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)
    suffix = str(int(time.time()))
    group_name = f"forensic-sql-group-{suffix}"

    with managed_page("w28a-453-s11-groups", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
        issues = _login(page, base_url, username, password, timeout_ms, "s11")
        click_nav(page, "Groups")
        wait_for_heading(page, "Groups", timeout_ms)
        capture_page(page, "s11_04_groups_before", LOCAL_SCREENSHOT_DIR)
        page.locator("#group-open-create-btn").click()
        page.locator("#ef-name").fill(group_name)
        page.locator("#ef-description").fill(f"Forensic group {suffix}")
        capture_page(page, "s11_05_groups_create_form", LOCAL_SCREENSHOT_DIR)
        page.get_by_role("button", name="Save").click()
        created_group = wait_until(
            lambda: next(
                (
                    item
                    for item in (browser_fetch_json(page, "GET", "/api/v1/admin/groups").get("data", {}) or {}).get("groups", [])
                    if item.get("name") == group_name
                ),
                None,
            ),
            timeout_s,
            "created group payload",
        )
        created_group_id = int(created_group["id"])
        wait_until(lambda: group_name in page.locator("#panelGroups").inner_text(), timeout_s, "created group in list")
        capture_page(page, "s11_06_groups_created", LOCAL_SCREENSHOT_DIR)
        page.once("dialog", lambda dialog: dialog.accept())
        page.locator(f"#group-delete-{created_group_id}").click()
        wait_until(
            lambda: next(
                (
                    item
                    for item in (browser_fetch_json(page, "GET", "/api/v1/admin/groups").get("data", {}) or {}).get("groups", [])
                    if item.get("id") == created_group_id
                ),
                None,
            )
            is None,
            timeout_s,
            "deleted group removed from API",
        )
        wait_until(lambda: group_name not in page.locator("#panelGroups").inner_text(), timeout_s, "deleted group removed")
        capture_page(page, "s11_07_groups_deleted", LOCAL_SCREENSHOT_DIR)
        _assert_no_console_failures(issues)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_s12_api_key_crud_local(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)
    suffix = str(int(time.time()))
    key_name = f"forensic-sql-key-{suffix}"

    with managed_page("w28a-453-s12-api-keys", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
        issues = _login(page, base_url, username, password, timeout_ms, "s12")
        click_nav(page, "API Keys")
        wait_for_heading(page, "API Keys", timeout_ms)
        capture_page(page, "s12_04_api_keys_before", LOCAL_SCREENSHOT_DIR)
        admin_user = wait_until(
            lambda: next(
                (
                    item
                    for item in (browser_fetch_json(page, "GET", "/api/v1/admin/users?include_disabled=false").get("data", {}) or {}).get("users", [])
                    if item.get("username") == username
                ),
                None,
            ),
            timeout_s,
            "admin user payload",
        )
        page.locator("#api-key-create-btn").click()
        page.locator("#ef-name").fill(key_name)
        page.locator("#ef-userId").select_option(f'{admin_user["id"]}:{username}')
        page.locator("#ef-groupsCsv").fill("default")
        capture_page(page, "s12_05_api_keys_create_form", LOCAL_SCREENSHOT_DIR)
        page.get_by_role("button", name="Save").click()
        wait_until(
            lambda: (page.locator("#generated-api-key").text_content() or "").strip() or None,
            timeout_s,
            "generated API key",
        )
        created_key = wait_until(
            lambda: next(
                (
                    item
                    for item in (browser_fetch_json(page, "GET", "/api/v1/admin/api-keys?include_disabled=true").get("data", {}) or {}).get("api_keys", [])
                    if item.get("name") == key_name
                ),
                None,
            ),
            timeout_s,
            "created API key payload",
        )
        created_key_id = int(created_key["id"])
        wait_until(lambda: key_name in page.locator("#panelApiKeys").inner_text(), timeout_s, "created API key in list")
        capture_page(page, "s12_06_api_keys_created", LOCAL_SCREENSHOT_DIR)
        page.once("dialog", lambda dialog: dialog.accept())
        page.locator(f"#api-key-revoke-{created_key_id}").click()
        wait_until(lambda: key_name not in page.locator("#panelApiKeys").inner_text(), timeout_s, "revoked API key removed")
        capture_page(page, "s12_07_api_keys_revoked", LOCAL_SCREENSHOT_DIR)
        _assert_no_console_failures(issues)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_s12b_query_rbac_lifecycle_local(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    api_base_url = normalize_localhost(require_value(test_config, "api_server.base_url").rstrip("/"))
    api_key = require_value(test_config, "api_server.api_key")
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)
    suffix = f"{time.time_ns():x}"[-8:]
    member_username = f"forensic_rbac_{suffix}"
    member_password = f"Pw!{suffix}Cc9"
    group_name = f"forensic_rbac_{suffix}"
    created_user_id: int | None = None
    created_group_id: int | None = None
    default_group_id: int | None = None

    with AdminApi(api_base_url, api_key, timeout_s) as api:
        try:
            for existing_user in api.list_users():
                if existing_user.get("username") == member_username:
                    api.delete_user(int(existing_user["id"]))
            for existing_group in api.list_groups():
                if existing_group.get("name") == group_name:
                    api.delete_group(int(existing_group["id"]))

            with managed_page("w28a-477-s12b-admin-setup", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
                issues = _login(page, base_url, username, password, timeout_ms, "s12b_admin_setup")
                click_nav(page, "Users")
                wait_for_heading(page, "Users", timeout_ms)
                page.locator("#user-open-create-btn").click()
                page.locator("#ef-username").fill(member_username)
                page.locator("#ef-name").fill(f"Forensic SQL RBAC {suffix}")
                page.locator("#ef-email").fill(f"{member_username}@example.com")
                page.locator("#ef-password").fill(member_password)
                page.locator("#ef-isSystemAdmin").select_option("false")
                page.locator("#ef-groupsCsv").fill("default")
                capture_page(page, "s12b_01_user_form", LOCAL_SCREENSHOT_DIR)
                page.get_by_role("button", name="Save").click()
                created_user = wait_until(
                    lambda: next((item for item in api.list_users() if item.get("username") == member_username), None),
                    timeout_s,
                    f"created user {member_username}",
                )
                created_user_id = int(created_user["id"])
                capture_page(page, "s12b_02_user_created", LOCAL_SCREENSHOT_DIR)

                click_nav(page, "Groups")
                wait_for_heading(page, "Groups", timeout_ms)
                default_group = wait_until(
                    lambda: next((item for item in api.list_groups() if item.get("name") == "default"), None),
                    timeout_s,
                    "default group payload",
                )
                default_group_id = int(default_group["id"])
                default_members = [
                    member.get("username")
                    for member in (default_group.get("members") or [])
                    if int(member.get("id")) != created_user_id
                ]
                default_admins = [
                    member.get("username")
                    for member in (default_group.get("admin_members") or [])
                    if int(member.get("id")) != created_user_id
                ]
                page.locator(f"#group-edit-{default_group_id}").click()
                page.locator("#ef-memberUsernames").fill(", ".join(default_members))
                page.locator("#ef-adminUsernames").fill(", ".join(default_admins))
                capture_page(page, "s12b_03_default_group_remove_user", LOCAL_SCREENSHOT_DIR)
                page.get_by_role("button", name="Save").click()
                wait_until(
                    lambda: next(
                        (
                            item
                            for item in api.list_groups()
                            if item.get("id") == default_group_id
                            and not any(int(member.get("id")) == created_user_id for member in (item.get("members") or []))
                        ),
                        None,
                    ),
                    timeout_s,
                    "user removed from default group",
                )

                page.locator("#group-open-create-btn").click()
                page.locator("#ef-name").fill(group_name)
                page.locator("#ef-description").fill(f"W28A-477 RBAC {suffix}")
                page.locator("#ef-memberUsernames").fill("")
                page.locator("#ef-adminUsernames").fill("")
                capture_page(page, "s12b_04_group_form", LOCAL_SCREENSHOT_DIR)
                page.get_by_role("button", name="Save").click()
                created_group = wait_until(
                    lambda: next((item for item in api.list_groups() if item.get("name") == group_name), None),
                    timeout_s,
                    f"created group {group_name}",
                )
                created_group_id = int(created_group["id"])
                capture_page(page, "s12b_05_group_created", LOCAL_SCREENSHOT_DIR)
                _assert_no_console_failures(
                    issues,
                    ("status of 403 (Forbidden)", "server responded with a status of 403"),
                )

            with managed_page("w28a-477-s12b-user-denied-before", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
                issues = _login(page, base_url, member_username, member_password, timeout_ms, "s12b_user_denied_before")
                page.goto(f"{base_url}/query", wait_until="domcontentloaded")
                wait_for_heading(page, "New Query", timeout_ms)
                page.locator("#queryInput").fill("Show all tables")
                page.locator('input[type=\"checkbox\"]').set_checked(True)
                capture_page(page, "s12b_06_query_denied_before_submit", LOCAL_SCREENSHOT_DIR)
                page.locator("#submitQueryBtn").click()
                wait_until(
                    lambda: text
                    if "permission denied: query.execute" in (text := page.locator("body").inner_text().lower())
                    else None,
                    timeout_s,
                    "permission denied before group grant",
                )
                capture_page(page, "s12b_07_query_denied_before_result", LOCAL_SCREENSHOT_DIR)
                _assert_no_console_failures(
                    issues,
                    ("status of 403 (Forbidden)", "server responded with a status of 403"),
                )

            with managed_page("w28a-477-s12b-admin-grant", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
                issues = _login(page, base_url, username, password, timeout_ms, "s12b_admin_grant")
                click_nav(page, "Groups")
                wait_for_heading(page, "Groups", timeout_ms)
                page.locator(f"#group-edit-{created_group_id}").click()
                page.locator("#ef-memberUsernames").fill(member_username)
                page.locator("#ef-adminUsernames").fill("")
                capture_page(page, "s12b_08_group_grant_form", LOCAL_SCREENSHOT_DIR)
                page.get_by_role("button", name="Save").click()
                wait_until(
                    lambda: next(
                        (
                            item
                            for item in api.list_groups()
                            if item.get("id") == created_group_id
                            and any(int(member.get("id")) == created_user_id for member in (item.get("members") or []))
                        ),
                        None,
                    ),
                    timeout_s,
                    "user added to rbac group",
                )
                capture_page(page, "s12b_09_group_granted", LOCAL_SCREENSHOT_DIR)
                _assert_no_console_failures(
                    issues,
                    ("status of 403 (Forbidden)", "server responded with a status of 403"),
                )

            with managed_page("w28a-477-s12b-user-allowed", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
                issues = _login(page, base_url, member_username, member_password, timeout_ms, "s12b_user_allowed")
                page.goto(f"{base_url}/query", wait_until="domcontentloaded")
                wait_for_heading(page, "New Query", timeout_ms)
                page.locator("#queryInput").fill("Show all tables")
                page.locator('input[type=\"checkbox\"]').set_checked(True)
                capture_page(page, "s12b_10_query_allowed_submit", LOCAL_SCREENSHOT_DIR)
                page.locator("#submitQueryBtn").click()
                wait_until(
                    lambda: text
                    if "show tables" in (text := page.locator("body").inner_text().lower())
                    and "[query result]" in text
                    and "countries" in text
                    else None,
                    timeout_s,
                    "successful query after group grant",
                )
                capture_page(page, "s12b_11_query_allowed_result", LOCAL_SCREENSHOT_DIR)
                _assert_no_console_failures(
                    issues,
                    ("status of 403 (Forbidden)", "server responded with a status of 403"),
                )

            with managed_page("w28a-477-s12b-admin-revoke", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
                issues = _login(page, base_url, username, password, timeout_ms, "s12b_admin_revoke")
                click_nav(page, "Groups")
                wait_for_heading(page, "Groups", timeout_ms)
                page.locator(f"#group-edit-{created_group_id}").click()
                page.locator("#ef-memberUsernames").fill("")
                page.locator("#ef-adminUsernames").fill("")
                capture_page(page, "s12b_12_group_revoke_form", LOCAL_SCREENSHOT_DIR)
                page.get_by_role("button", name="Save").click()
                wait_until(
                    lambda: next(
                        (
                            item
                            for item in api.list_groups()
                            if item.get("id") == created_group_id
                            and not any(int(member.get("id")) == created_user_id for member in (item.get("members") or []))
                        ),
                        None,
                    ),
                    timeout_s,
                    "user removed from rbac group",
                )
                capture_page(page, "s12b_13_group_revoked", LOCAL_SCREENSHOT_DIR)
                _assert_no_console_failures(issues)

            with managed_page("w28a-477-s12b-user-denied-after", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
                issues = _login(page, base_url, member_username, member_password, timeout_ms, "s12b_user_denied_after")
                page.goto(f"{base_url}/query", wait_until="domcontentloaded")
                wait_for_heading(page, "New Query", timeout_ms)
                page.locator("#queryInput").fill("Show all tables")
                page.locator('input[type=\"checkbox\"]').set_checked(True)
                capture_page(page, "s12b_14_query_denied_after_submit", LOCAL_SCREENSHOT_DIR)
                page.locator("#submitQueryBtn").click()
                wait_until(
                    lambda: text
                    if "permission denied: query.execute" in (text := page.locator("body").inner_text().lower())
                    else None,
                    timeout_s,
                    "permission denied after group revoke",
                )
                capture_page(page, "s12b_15_query_denied_after_result", LOCAL_SCREENSHOT_DIR)
                _assert_no_console_failures(
                    issues,
                    ("status of 403 (Forbidden)", "server responded with a status of 403"),
                )
        finally:
            if created_group_id is not None:
                api.delete_group(created_group_id)
            if created_user_id is not None:
                api.delete_user(created_user_id)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_s13_mcp_test_local(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)

    with managed_page("w28a-453-s13-mcp", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
        issues = _login(page, base_url, username, password, timeout_ms, "s13")
        click_nav(page, "MCP Console")
        wait_for_heading(page, "MCP Test", timeout_ms)
        capture_page(page, "s13_04_mcp_before", LOCAL_SCREENSHOT_DIR)
        page.get_by_label("Select tool").select_option("list_tables")
        page.get_by_role("button", name="Execute").click()
        wait_until(
            lambda: text
            if "history" in (text := page.locator("body").inner_text().lower()) and "list_tables" in text
            else None,
            timeout_s,
            "MCP tool execution result",
        )
        capture_page(page, "s13_05_mcp_result", LOCAL_SCREENSHOT_DIR)
        _assert_no_console_failures(issues)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_s14_a2a_test_local(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)

    with managed_page("w28a-453-s14-a2a", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
        issues = _login(page, base_url, username, password, timeout_ms, "s14")
        click_nav(page, "A2A Console")
        wait_for_heading(page, "A2A Test", timeout_ms)
        wait_until(
            lambda: text
            if "a2a server status" in (text := page.locator("body").inner_text().lower())
            and "server url" in text
            and "loading a2a status" not in text
            else None,
            timeout_s,
            "A2A status data",
        )
        body = page.locator("body").inner_text().lower()
        assert "a2a server status" in body
        assert "server url" in body
        capture_page(page, "s14_04_a2a", LOCAL_SCREENSHOT_DIR)
        _assert_no_console_failures(
            issues,
            ("the server responded with a status of 404 (Not Found)",),
        )
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_s15_submit_complex_query_local(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)

    with managed_page("w28a-453-s15-complex-query", timeout_ms, LOCAL_SCREENSHOT_DIR) as page:
        issues = _login(page, base_url, username, password, timeout_ms, "s15")
        _wait_for_proxy_health(page, timeout_s, require_ready=True)
        result_text = _run_wait_query(page, base_url, COMPLEX_QUERY, timeout_s, "s15")
        lowered = result_text.lower()
        assert ("count(" in lowered) or ("group by" in lowered) or ('"count":' in lowered)
        assert "completed" in lowered
        capture_page(page, "s15_04_complex_query_result", LOCAL_SCREENSHOT_DIR)
        _assert_no_console_failures(issues)
