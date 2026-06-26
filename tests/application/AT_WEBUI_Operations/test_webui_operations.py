#!/usr/bin/env python3

from __future__ import annotations

import time
from pathlib import Path

import pytest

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
SCREENSHOT_DIR = Path("working/W28A-463-after-screenshots")
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_webui_t7_data_context_metadata_renders(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)

    with managed_page("w28a-463-context", timeout_ms, SCREENSHOT_DIR) as page:
        login_via_browser(page, base_url, username, password, timeout_ms)
        click_nav(page, "Data Context")
        wait_for_heading(page, "Data Context", timeout_ms)
        assert page.locator("#panelContext").count() == 1
        capture_page(page, "r1-context", SCREENSHOT_DIR)
        wait_until(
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
            if "validation workspace" in (text := page.locator("body").inner_text().lower())
            and "system context" in text
            and (
                "no table selected" in text
                or "selected table validation" in text
                or "sample rows" in text
            )
            else None,
            timeout_s,
            "context page content",
        )
        context_text = page.locator("#panelContext").inner_text().lower()
        assert "context inventory" in context_text

        click_nav(page, "Tables")
        wait_for_heading(page, "Tables", timeout_ms)
        assert page.locator("#panelTables").count() == 1
        assert page.locator("#panelTables").inner_text().strip()
        capture_page(page, "r1-tables", SCREENSHOT_DIR)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_webui_t8_job_management_panel_renders_details(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)

    with managed_page("w28a-463-jobs", timeout_ms, SCREENSHOT_DIR) as page:
        login_via_browser(page, base_url, username, password, timeout_ms)
        click_nav(page, "Jobs")
        wait_for_heading(page, "Jobs", timeout_ms)
        assert page.get_by_text("Total Jobs", exact=False).count() >= 1
        capture_page(page, "r1-jobs", SCREENSHOT_DIR)
        wait_until(
            lambda: "loading jobs..." not in page.locator("body").inner_text().lower(),
            timeout_s,
            "jobs page content",
        )

        body_text = page.locator("body").inner_text().lower()
        assert "total jobs" in body_text
        assert "queue depth" in body_text
        assert ("job id" in body_text) or ("no jobs found" in body_text) or ("no jobs returned" in body_text)
        assert ("question" in body_text) or ("run a query to generate execution history" in body_text)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_webui_t9_configuration_values_and_profile_crud(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    api_base_url = normalize_localhost(require_value(test_config, "api_server.base_url").rstrip("/"))
    api_key = require_value(test_config, "api_server.api_key")
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    db_uri = require_value(test_config, "db.uri")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)
    suffix = str(int(time.time()))
    profile_name = f"e2e_sql_profile_{suffix}"
    created_profile_id: int | str | None = None

    with AdminApi(api_base_url, api_key, timeout_s) as api:
        try:
            with managed_page("w28a-463-config", timeout_ms, SCREENSHOT_DIR) as page:
                login_via_browser(page, base_url, username, password, timeout_ms)
                page.goto(f"{base_url}/config", wait_until="domcontentloaded")
                wait_for_heading(page, "Config", timeout_ms)
                assert page.locator("#panelConfig").count() == 1
                assert page.locator("#panelAdminConfig").count() == 1
                capture_page(page, "r5-settings", SCREENSHOT_DIR, full_page=False)

                page.locator("#acSaveBtn").click()
                page.locator("#ef-name").fill(profile_name)
                page.locator("#ef-database_target").fill(profile_name)
                page.locator("#ef-description").fill(f"E2E profile {suffix}")
                page.locator("#ef-connection_uri").fill(db_uri)
                page.get_by_role("button", name="Save").click()

                profile_card = page.locator("text=" + profile_name).first
                profile_card.wait_for(timeout=timeout_ms)
                created_profile = wait_until(
                    lambda: next((item for item in api.list_profiles() if item.get("name") == profile_name), None),
                    timeout_s,
                    f"profile {profile_name}",
                )
                created_profile_id = created_profile.get("id")

                delete_result = browser_fetch_json(page, "DELETE", f"/api/v1/admin/profiles/{created_profile_id}")
                assert delete_result["ok"], delete_result
                click_nav(page, "Jobs")
                wait_for_heading(page, "Jobs", timeout_ms)
                page.goto(f"{base_url}/config", wait_until="domcontentloaded")
                wait_for_heading(page, "Config", timeout_ms)
                wait_until(
                    lambda: not any(item.get("id") == created_profile_id for item in api.list_profiles()),
                    timeout_s,
                    f"deleted profile {created_profile_id}",
                )
                created_profile_id = None
        finally:
            if created_profile_id is not None:
                api.delete_profile(created_profile_id)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_webui_t10_logs_filter_switches_rendered_entries(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)

    with managed_page("w28a-463-logs", timeout_ms, SCREENSHOT_DIR) as page:
        login_via_browser(page, base_url, username, password, timeout_ms)
        click_nav(page, "Logs")
        wait_for_heading(page, "Logs", timeout_ms)
        assert page.locator("#panelLogs").count() == 1
        capture_page(page, "r6-logs", SCREENSHOT_DIR, full_page=False)

        page.get_by_label("Log source").wait_for(timeout=timeout_ms)
        wait_until(
            lambda: "Loading logs..." not in page.locator("#panelLogs").inner_text(),
            float(test_timeout),
            "log explorer rows",
        )
        assert page.get_by_label("Search logs").count() == 1
        assert page.get_by_role("button", name="Columns").count() == 1

        page.get_by_label("Log source").select_option("audit")
        audit_result = browser_fetch_json(page, "GET", "/api/v1/logs?lines=40&log_type=audit")
        assert audit_result["ok"], audit_result
        assert "Audit trail" in page.locator("#panelLogs").inner_text()
        assert page.locator("#panelLogs").count() == 1

        page.get_by_label("Log source").select_option("web")
        web_result = browser_fetch_json(page, "GET", "/api/v1/logs?lines=40&log_type=web")
        assert web_result["ok"], web_result
        wait_until(
            lambda: "Web server" in page.locator("#panelLogs").inner_text(),
            float(test_timeout),
            "web log source visible",
        )
        assert page.locator("#panelLogs").count() == 1
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_webui_t11_mcp_tools_diagnostics_render(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)

    with managed_page("w28a-463-mcp", timeout_ms, SCREENSHOT_DIR) as page:
        login_via_browser(page, base_url, username, password, timeout_ms)
        click_nav(page, "MCP Console")
        wait_for_heading(page, "MCP Test", timeout_ms)
        assert page.locator("#panelMcpTest").count() == 1
        capture_page(page, "r4-mcp", SCREENSHOT_DIR)
        page.get_by_role("button", name="Execute").click()
        wait_until(
            lambda: page.locator("body").inner_text()
            if "query_database @" in page.locator("body").inner_text().lower()
            else None,
            float(test_timeout),
            "MCP execution history entry",
        )
        body_text = page.locator("body").inner_text().lower()
        assert "history" in body_text
        assert "query_database @" in body_text
        assert "copy" in body_text
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_webui_t11a_a2a_console_renders_and_ping_succeeds(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)

    with managed_page("w28a-463-a2a", timeout_ms, SCREENSHOT_DIR) as page:
        login_via_browser(page, base_url, username, password, timeout_ms)
        click_nav(page, "A2A Console")
        wait_for_heading(page, "A2A Test", timeout_ms)
        assert page.locator("#panelA2aTest").count() == 1

        page.get_by_label("Topic").fill("ping")
        page.get_by_label("Payload JSON").fill("{}")
        page.get_by_role("button", name="Send").click()
        wait_until(
            lambda: page.locator("body").inner_text()
            if "ping @" in page.locator("body").inner_text().lower()
            else None,
            float(test_timeout),
            "A2A ping history entry",
        )
        capture_page(page, "r4-a2a", SCREENSHOT_DIR)
        body_text = page.locator("body").inner_text().lower()
        assert "a2a server status" in body_text
        assert "history" in body_text
        assert "ping @" in body_text
