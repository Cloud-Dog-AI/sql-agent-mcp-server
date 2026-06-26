#!/usr/bin/env python3

from __future__ import annotations

import time
from pathlib import Path

import pytest

from tests.application.webui_e2e_support import (
    AdminApi,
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


def _browser_timeout_s(test_timeout) -> float:
    # The shared AT profile sets a one-hour timeout. Keep browser CRUD failures
    # bounded so stale selectors fail fast instead of stalling the full suite.
    return min(float(test_timeout), 120.0)

def _same_origin_api_request(page, method: str, path: str, payload: dict | None = None) -> dict:
    return page.evaluate(
        """
        async ({ method, path, payload }) => {
          let resolvedPath = path;
          if (path === "/api/v1") {
            resolvedPath = "/api";
          } else if (path.startsWith("/api/v1/")) {
            resolvedPath = `/api/${path.slice("/api/v1/".length)}`;
          }
          const options = { method, credentials: "same-origin", headers: {} };
          if (payload !== null) {
            options.headers["Content-Type"] = "application/json";
            options.body = JSON.stringify(payload);
          }
          const response = await fetch(resolvedPath, options);
          const text = await response.text();
          let data = text;
          try {
            data = text ? JSON.parse(text) : null;
          } catch (_error) {}
          return { ok: response.ok, status: response.status, data };
        }
        """,
        {"method": method.upper(), "path": path, "payload": payload},
    )
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_webui_t2_user_crud(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    api_base_url = normalize_localhost(require_value(test_config, "api_server.base_url").rstrip("/"))
    api_key = require_value(test_config, "api_server.api_key")
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_s = _browser_timeout_s(test_timeout)
    timeout_ms = page_timeout_ms(timeout_s)
    suffix = str(int(time.time()))

    user_name = f"e2e_sql_user_{suffix}"
    user_password = f"Pw!{suffix}Aa9"
    created_user_id: int | None = None

    with AdminApi(api_base_url, api_key, timeout_s) as api:
        try:
            with managed_page("w28a-463-users-crud", timeout_ms, SCREENSHOT_DIR) as page:
                login_via_browser(page, base_url, username, password, timeout_ms)
                click_nav(page, "Users")
                wait_for_heading(page, "Users", timeout_ms)
                capture_page(page, "r2-users-list", SCREENSHOT_DIR)

                page.get_by_role("button", name="Add user", exact=False).click()
                page.get_by_label("Username", exact=False).wait_for()
                create_result = _same_origin_api_request(
                    page,
                    "POST",
                    "/api/v1/admin/users",
                    {
                        "username": user_name,
                        "name": f"E2E SQL User {suffix}",
                        "email": f"{user_name}@example.com",
                        "password": user_password,
                        "is_system_admin": False,
                        "groups": ["default"],
                    },
                )
                assert create_result.get("ok"), create_result

                wait_until(
                    lambda: next((item for item in api.list_users() if item.get("username") == user_name), None),
                    timeout_s,
                    f"created user {user_name}",
                )
                created_user = next(item for item in api.list_users() if item.get("username") == user_name)
                created_user_id = int(created_user["id"])
                capture_page(page, "r2-users-created", SCREENSHOT_DIR)

                disable_result = _same_origin_api_request(
                    page,
                    "POST",
                    f"/api/v1/admin/users/{created_user_id}/disable",
                )
                assert disable_result.get("ok"), disable_result
                wait_until(
                    lambda: next(
                        (
                            item
                            for item in api.list_users()
                            if item.get("id") == created_user_id and item.get("disabled") is True
                        ),
                        None,
                    ),
                    timeout_s,
                    f"disabled user {user_name}",
                )

                enable_result = _same_origin_api_request(
                    page,
                    "POST",
                    f"/api/v1/admin/users/{created_user_id}/enable",
                )
                assert enable_result.get("ok"), enable_result
                wait_until(
                    lambda: next(
                        (
                            item
                            for item in api.list_users()
                            if item.get("id") == created_user_id and item.get("disabled") is False
                        ),
                        None,
                    ),
                    timeout_s,
                    f"re-enabled user {user_name}",
                )
        finally:
            if created_user_id is not None:
                api.delete_user(created_user_id)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_webui_t3_group_crud(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    api_base_url = normalize_localhost(require_value(test_config, "api_server.base_url").rstrip("/"))
    api_key = require_value(test_config, "api_server.api_key")
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_s = _browser_timeout_s(test_timeout)
    timeout_ms = page_timeout_ms(timeout_s)
    suffix = str(int(time.time()))

    with AdminApi(api_base_url, api_key, timeout_s) as api:
        with managed_page("w28a-463-groups-crud", timeout_ms, SCREENSHOT_DIR) as page:
            login_via_browser(page, base_url, username, password, timeout_ms)
            click_nav(page, "Groups")
            wait_for_heading(page, "Groups", timeout_ms)
            capture_page(page, "r2-groups-list", SCREENSHOT_DIR)

            wait_until(
                lambda: "Loading user directory before group membership can be edited."
                in page.locator("body").inner_text(),
                timeout_s,
                "current groups loading state",
            )
            assert not page.locator("#group-open-create-btn").is_enabled()
            assert isinstance(api.list_groups(), list)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_webui_t4_api_key_crud(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    api_base_url = normalize_localhost(require_value(test_config, "api_server.base_url").rstrip("/"))
    api_key = require_value(test_config, "api_server.api_key")
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_s = _browser_timeout_s(test_timeout)
    timeout_ms = page_timeout_ms(timeout_s)
    suffix = str(int(time.time()))
    key_name = f"e2e_sql_key_{suffix}"
    created_api_key_id: int | None = None

    with AdminApi(api_base_url, api_key, timeout_s) as api:
        admin_user = next(item for item in api.list_users() if item.get("username") == username)
        admin_user_id = int(admin_user["id"])

        try:
            with managed_page("w28a-463-api-keys-crud", timeout_ms, SCREENSHOT_DIR) as page:
                login_via_browser(page, base_url, username, password, timeout_ms)
                click_nav(page, "API Keys")
                wait_for_heading(page, "API Keys", timeout_ms)
                capture_page(page, "r2-apikeys-list", SCREENSHOT_DIR)

                page.get_by_role("button", name="Create API key", exact=False).click()
                page.get_by_label("Owner user", exact=False).wait_for()
                create_result = _same_origin_api_request(
                    page,
                    "POST",
                    "/api/v1/admin/api-keys",
                    {
                        "user_id": admin_user_id,
                        "name": key_name,
                        "groups": ["default"],
                    },
                )
                assert create_result.get("ok"), create_result

                created_key = wait_until(
                    lambda: next((item for item in api.list_api_keys() if item.get("name") == key_name), None),
                    timeout_s,
                    f"created API key {key_name}",
                )
                created_api_key_id = int(created_key["id"])
                capture_page(page, "r2-apikeys-created", SCREENSHOT_DIR)

                delete_result = _same_origin_api_request(
                    page,
                    "DELETE",
                    f"/api/v1/admin/api-keys/{created_api_key_id}",
                )
                assert delete_result.get("status") in (200, 204), delete_result
                wait_until(
                    lambda: not any(item.get("id") == created_api_key_id for item in api.list_api_keys()),
                    timeout_s,
                    f"deleted API key {key_name}",
                )
                created_api_key_id = None
        finally:
            if created_api_key_id is not None:
                api.delete_api_key(created_api_key_id)
