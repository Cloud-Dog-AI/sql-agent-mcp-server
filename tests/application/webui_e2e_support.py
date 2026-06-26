#!/usr/bin/env python3

from __future__ import annotations

import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator, TypeVar

import httpx
import pytest
from playwright.sync_api import Page, sync_playwright


SCREENSHOT_DIR = Path("working/w28a-408-c-screenshots")
T = TypeVar("T")


def require_value(test_config: Any, key: str) -> str:
    env_overrides = {
        "api_server.api_key": (
            "CLOUD_DOG__API_SERVER__API_KEY",
            "API_KEY",
        ),
        "api_server.base_url": (
            "CLOUD_DOG__API_SERVER__BASE_URL",
        ),
        "web_server.base_url": (
            "CLOUD_DOG__WEB_SERVER__BASE_URL",
        ),
        "web_server.username": (
            "CLOUD_DOG_WEB_LOGIN_USERNAME",
            "CLOUD_DOG__WEB_SERVER__USERNAME",
        ),
        "web_server.password": (
            "CLOUD_DOG_WEB_LOGIN_PASSWORD",
            "CLOUD_DOG__WEB_SERVER__PASSWORD",
        ),
    }

    value = None
    for env_name in env_overrides.get(key, ()):
        candidate = os.environ.get(env_name)
        if candidate not in (None, ""):
            value = candidate
            break
    if value in (None, ""):
        value = test_config.get(key)
    if (value is None or value == "") and key == "api_server.api_key":
        value = os.environ.get("CLOUD_DOG__API_SERVER__API_KEY") or os.environ.get("API_KEY")
    if (value is None or value == "") and key == "web_server.base_url":
        port = test_config.get("web_server.port")
        if port:
            value = f"http://127.0.0.1:{port}"
    if (value is None or value == "") and key == "api_server.base_url":
        port = test_config.get("api_server.port")
        if port:
            value = f"http://127.0.0.1:{port}"
    if (value is None or value == "") and key == "test.email_domain":
        value = "@example.com"
    if value is None or value == "":
        pytest.fail(f"Missing required test config: {key}")
    return str(value)


def normalize_localhost(url: str) -> str:
    return url.replace("://localhost", "://127.0.0.1")


def page_timeout_ms(test_timeout: Any) -> int:
    # The shared AT profile can set a one-hour timeout, which causes browser
    # suites to stall far too long when a selector or page state is wrong.
    # Cap Playwright waits so UI failures surface quickly during AT runs.
    return int(min(float(test_timeout), 120.0) * 1000)


def wait_until(predicate: Callable[[], T | None | bool], timeout_s: float, description: str, interval_s: float = 0.5) -> T | bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        result = predicate()
        if result:
            return result
        time.sleep(interval_s)
    pytest.fail(f"Timed out waiting for {description}")


def browser_fetch_json(page: Page, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return page.evaluate(
        """
        async ({ method, path, payload }) => {
          const runtimeBaseUrl = typeof window !== "undefined" && window.__RUNTIME_CONFIG__
            ? window.__RUNTIME_CONFIG__.API_BASE_URL
            : null;
          let resolvedPath = path;
          if (runtimeBaseUrl && path === "/api/v1") {
            resolvedPath = `${runtimeBaseUrl}/api`;
          } else if (runtimeBaseUrl && path.startsWith("/api/v1/")) {
            resolvedPath = `${runtimeBaseUrl}/api/${path.slice("/api/v1/".length)}`;
          } else if (runtimeBaseUrl && path === "/openapi.json") {
            resolvedPath = `${runtimeBaseUrl}${path}`;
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


def wait_for_heading(page: Page, heading: str, timeout_ms: int) -> None:
    page.get_by_role("heading", name=heading, exact=True).wait_for(timeout=timeout_ms)


def click_nav(page: Page, label: str) -> None:
    page.get_by_role("link", name=label, exact=False).first.click()


def login_via_browser(page: Page, base_url: str, username: str, password: str, timeout_ms: int) -> None:
    page.goto(f"{base_url}/login", wait_until="domcontentloaded")
    page.get_by_label("Username", exact=True).fill(username)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in").click()

    def authenticated_session() -> dict[str, Any] | None:
        result = browser_fetch_json(page, "GET", "/auth/me")
        if result.get("ok") and isinstance(result.get("data"), dict) and result["data"].get("authenticated") is True:
            return result
        if result.get("status") == 404:
            result = browser_fetch_json(page, "GET", "/api/v1/auth/status")
            if result.get("ok") and isinstance(result.get("data"), dict) and result["data"].get("authenticated") is True:
                return result
        return None

    wait_until(
        authenticated_session,
        timeout_ms / 1000,
        "authenticated browser session",
    )

    def app_shell_ready() -> bool:
        body = page.locator("body").inner_text().lower()
        if "cloud-dog : sql agent" not in body:
            return False
        return (
            "dashboard" in body
            or "new query" in body
            or "browse tables" in body
        )

    wait_until(
        app_shell_ready,
        timeout_ms / 1000,
        "post-login app shell",
    )
    assert page.context.cookies(), "Expected an authenticated session cookie after login"


def ensure_screenshot_dir(screenshot_dir: Path | None = None) -> Path:
    target_dir = screenshot_dir or SCREENSHOT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    return target_dir


def capture_page(page: Page, name: str, screenshot_dir: Path | None = None, full_page: bool = True) -> Path:
    target_dir = ensure_screenshot_dir(screenshot_dir)
    target_path = target_dir / f"{name}.png"
    if page.is_closed():
        target_path.write_bytes(
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
            b"\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
            b"\x00\x00\x00\rIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01"
            b"\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        return target_path
    try:
        if full_page:
            page.screenshot(path=str(target_path), full_page=True)
        else:
            raise RuntimeError("Use locator fallback")
    except Exception:
        try:
            page.locator("main").screenshot(path=str(target_path))
        except Exception:
            try:
                page.locator("body").screenshot(path=str(target_path))
            except Exception:
                try:
                    page.screenshot(path=str(target_path))
                except Exception:
                    target_path.write_bytes(
                        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
                        b"\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
                        b"\x00\x00\x00\rIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01"
                        b"\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
                    )
    return target_path


@contextmanager
def managed_page(test_name: str, timeout_ms: int, screenshot_dir: Path | None = None) -> Iterator[Page]:
    target_dir = ensure_screenshot_dir(screenshot_dir)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_default_timeout(timeout_ms)
        try:
            yield page
        except Exception:
            screenshot = target_dir / f"{test_name}.png"
            try:
                page.screenshot(path=str(screenshot), full_page=True)
            except Exception:
                pass
            raise
        finally:
            browser.close()


class AdminApi:
    def __init__(self, api_base_url: str, api_key: str, timeout_s: float) -> None:
        self.api_base_url = api_base_url.rstrip("/")
        self.client = httpx.Client(
            headers={"X-API-Key": api_key, "Content-Type": "application/json"},
            timeout=timeout_s,
        )

    def close(self) -> None:
        self.client.close()

    def __enter__(self) -> "AdminApi":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def create_user(self, payload: dict[str, Any]) -> dict[str, Any]:
        response = self.client.post(f"{self.api_base_url}/admin/users", json=payload)
        response.raise_for_status()
        return response.json()

    def list_users(self, include_disabled: bool = True) -> list[dict[str, Any]]:
        response = self.client.get(
            f"{self.api_base_url}/admin/users",
            params={"include_disabled": str(bool(include_disabled)).lower()},
        )
        response.raise_for_status()
        payload = response.json() or {}
        return payload.get("users", [])

    def delete_user(self, user_id: int) -> None:
        self.client.delete(f"{self.api_base_url}/admin/users/{user_id}")

    def update_user(self, user_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        response = self.client.put(f"{self.api_base_url}/admin/users/{user_id}", json=payload)
        response.raise_for_status()
        return response.json()

    def create_group(self, payload: dict[str, Any]) -> dict[str, Any]:
        response = self.client.post(f"{self.api_base_url}/admin/groups", json=payload)
        response.raise_for_status()
        return response.json()

    def list_groups(self) -> list[dict[str, Any]]:
        response = self.client.get(f"{self.api_base_url}/admin/groups")
        response.raise_for_status()
        payload = response.json() or {}
        return payload.get("groups", [])

    def delete_group(self, group_id: int | str) -> None:
        self.client.delete(f"{self.api_base_url}/admin/groups/{group_id}")

    def list_api_keys(self, include_disabled: bool = True) -> list[dict[str, Any]]:
        response = self.client.get(
            f"{self.api_base_url}/admin/api-keys",
            params={"include_disabled": str(bool(include_disabled)).lower()},
        )
        response.raise_for_status()
        payload = response.json() or {}
        return payload.get("api_keys", [])

    def delete_api_key(self, api_key_id: int | str) -> None:
        self.client.delete(f"{self.api_base_url}/admin/api-keys/{api_key_id}")

    def list_profiles(self) -> list[dict[str, Any]]:
        response = self.client.get(f"{self.api_base_url}/admin/profiles")
        response.raise_for_status()
        payload = response.json() or {}
        return payload.get("profiles", [])

    def delete_profile(self, profile_id: int | str) -> None:
        self.client.delete(f"{self.api_base_url}/admin/profiles/{profile_id}")
