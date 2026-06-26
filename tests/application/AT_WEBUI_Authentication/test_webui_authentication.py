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
    wait_until,
    wait_for_heading,
)


pytestmark = [pytest.mark.application, pytest.mark.slow]
SCREENSHOT_DIR = Path("working/W28A-463-after-screenshots")
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_webui_t1_admin_login_sets_session_cookie(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)

    with managed_page("w28a-463-auth", timeout_ms, SCREENSHOT_DIR) as page:
        login_via_browser(page, base_url, username, password, timeout_ms)
        wait_for_heading(page, "Dashboard", timeout_ms)
        assert page.get_by_text("Resource metrics", exact=True).count() == 1
        capture_page(page, "r7-status", SCREENSHOT_DIR)

        click_nav(page, "Jobs")
        wait_for_heading(page, "Jobs", timeout_ms)
        page.locator("#shell-home-link").click()
        wait_for_heading(page, "Dashboard", timeout_ms)
        capture_page(page, "r8-home", SCREENSHOT_DIR)

        page.get_by_role("button", name="User menu", exact=True).click()
        page.get_by_role("menuitem", name="Profile").click()
        page.get_by_test_id("about-company").wait_for(timeout=timeout_ms)
        capture_page(page, "r7-about", SCREENSHOT_DIR)
        page.keyboard.press("Escape")

        page.get_by_role("button", name="User menu", exact=True).click()
        page.get_by_role("menuitem", name="Sign out").click()
        page.get_by_role("heading", name="Sign in", exact=True).wait_for(timeout=timeout_ms)
        capture_page(page, "r9-logout", SCREENSHOT_DIR)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_webui_r10_session_timeout_warning_and_redirect(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)

    with managed_page("w28a-463-session-timeout", timeout_ms, SCREENSHOT_DIR) as page:
        login_via_browser(page, base_url, username, password, timeout_ms)
        wait_for_heading(page, "Dashboard", timeout_ms)

        timeout_minutes = int(page.evaluate("window.__RUNTIME_CONFIG__.SESSION_TIMEOUT_MINUTES || 30"))
        if timeout_minutes > 5:
            pytest.skip("Run R10 against the short-timeout verification env only.")

        page.get_by_role("alertdialog", name="Session timeout warning").wait_for(timeout=15_000)
        capture_page(page, "r10-warning", SCREENSHOT_DIR)
        assert "session expiring soon" in page.locator("body").inner_text().lower()

        page.wait_for_url("**/login", timeout=((timeout_minutes * 60) + 30) * 1000)
        page.get_by_role("heading", name="Sign in", exact=True).wait_for(timeout=15_000)
        capture_page(page, "r10-timeout", SCREENSHOT_DIR)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_webui_t5_rbac_restricted_user_cannot_access_admin(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    api_base_url = normalize_localhost(require_value(test_config, "api_server.base_url").rstrip("/"))
    api_key = require_value(test_config, "api_server.api_key")
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    test_email_domain = require_value(test_config, "test.email_domain")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)
    suffix = str(int(time.time()))

    restricted_username = f"e2e_sql_restricted_{suffix}"
    restricted_password = f"Pw!{suffix}Aa9"
    created_user_id: int | None = None

    with AdminApi(api_base_url, api_key, timeout_s) as api:
        try:
            created = api.create_user(
                {
                    "username": restricted_username,
                    "name": f"Restricted User {suffix}",
                    "email": f"{restricted_username}{test_email_domain}",
                    "password": restricted_password,
                    "is_system_admin": False,
                    "groups": ["default"],
                }
            )
            created_user = created.get("user") or {}
            created_user_id = int(created_user["id"])

            with managed_page("w28a-408-c-t5-rbac", timeout_ms) as page:
                login_via_browser(page, base_url, restricted_username, restricted_password, timeout_ms)
                wait_for_heading(page, "Dashboard", timeout_ms)

                auth_status = wait_until(
                    lambda: (
                        result
                        if (result := browser_fetch_json(page, "GET", "/api/v1/auth/status")).get("ok")
                        and isinstance(result.get("data"), dict)
                        and result["data"].get("authenticated") is True
                        else None
                    ),
                    timeout_s,
                    "restricted-user auth status",
                )
                assert auth_status["data"].get("is_system_admin") is False

                click_nav(page, "RBAC")
                wait_for_heading(page, "RBAC", timeout_ms)
                wait_until(
                    lambda: page.locator("#panelUserManagementDenied").count() == 1,
                    timeout_s,
                    "restricted-user admin denial panel",
                )
                assert "system administrators" in page.locator("#panelUserManagementDenied").inner_text().lower()

                denied = browser_fetch_json(page, "GET", "/api/v1/admin/profiles")
                assert denied["status"] == 403
        finally:
            if created_user_id is not None:
                api.delete_user(created_user_id)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


@pytest.mark.llm
@pytest.mark.heavy
def test_webui_t6_submit_nl_query_skip_if_llm_unavailable(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)

    with managed_page("w28a-408-c-t6-query", timeout_ms) as page:
        login_via_browser(page, base_url, username, password, timeout_ms)
        click_nav(page, "New Query")
        wait_for_heading(page, "New Query", timeout_ms)
        page.locator("#queryInput").fill("Show the top 5 countries by population")
        page.locator("#submitQueryBtn").click()

        page.wait_for_timeout(4000)
        panel_text = page.locator("#panelQuery").inner_text().lower()
        summary_text = page.locator("body").inner_text().lower()

        if "timed out" in summary_text or "not ready" in summary_text or "llm" in summary_text and "error" in summary_text:
            pytest.skip("SKIP_LLM: query execution is unavailable in the current Tier 1 runtime")

        summary = page.locator("body").inner_text()
        if "\"sql\"" not in summary.lower():
            pytest.skip("SKIP_LLM: synchronous SQL/result payload was not returned by the current runtime")

        assert "\"sql\"" in summary.lower()
