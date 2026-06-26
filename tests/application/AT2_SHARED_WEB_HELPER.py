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
Shared helpers for AT2.* Web UI tests.

RULES.md:
- No hardcoded URLs/ports/API keys/credentials in tests (all injected via fixtures).
- Use real servers (web + api) over HTTP, no mocks/stubs in application tests.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Any, Optional

import httpx


@dataclass
class WebSession:
    client: httpx.Client
    username: str
    web_proxy_prefix: str = ""


class WebProxyClient(httpx.Client):
    """
    HTTP client that transparently targets the authenticated Web proxy.

    Some deployments expose cookie-authenticated Web proxy routes at ``/api/*``,
    while others publish them under ``/web/api/*`` in front of the public origin.
    Tests continue to use the logical ``{web_base_url}/api/v1/...`` shape and this
    client rewrites to the active published prefix when required.
    """

    def __init__(
        self,
        *,
        logical_web_base_url: str,
        web_proxy_prefix: str = "",
        **kwargs,
    ) -> None:
        self._logical_web_base_url = str(logical_web_base_url).rstrip("/")
        self._web_proxy_prefix = str(web_proxy_prefix or "").rstrip("/")
        super().__init__(**kwargs)

    def set_web_proxy_prefix(self, prefix: str) -> None:
        self._web_proxy_prefix = str(prefix or "").rstrip("/")

    def _rewrite_web_proxy_url(self, url: httpx._types.URLTypes) -> httpx._types.URLTypes:
        url_str = str(url)
        base = self._logical_web_base_url
        if not url_str.startswith(f"{base}/api/"):
            return url

        logical_path = url_str[len(base):]
        physical_path = logical_path

        # sql-agent serves authenticated Web-tier endpoints under /api/*
        # while tests and browser assets use the logical /api/v1/* contract.
        # Rewrite the entire logical v1 surface to the published Web proxy.
        if logical_path == "/api/v1":
            physical_path = "/api"
        elif logical_path.startswith("/api/v1/"):
            physical_path = "/api/" + logical_path[len("/api/v1/"):]

        return f"{base}{self._web_proxy_prefix}{physical_path}"

    def build_request(self, method: str, url: httpx._types.URLTypes, *args, **kwargs) -> httpx.Request:
        return super().build_request(method, self._rewrite_web_proxy_url(url), *args, **kwargs)


def _detect_web_proxy_prefix(*, client: httpx.Client, web_base_url: str) -> str:
    """
    Detect whether the authenticated Web proxy is published at /api or /web/api.
    """
    web_base_url = str(web_base_url).rstrip("/")
    probe_results: list[str] = []

    for prefix in ("", "/web"):
        for auth_path in ("/api/auth/status", "/api/v1/auth/status"):
            probe_url = f"{web_base_url}{prefix}{auth_path}"
            response = client.get(probe_url)
            probe_results.append(f"{prefix or '/'}{auth_path}={response.status_code}")
            if response.status_code != 200:
                continue

            try:
                payload = response.json() or {}
            except Exception:
                payload = {}

            if payload.get("authenticated") is True or payload.get("success") is True:
                return prefix

    raise AssertionError(
        "Authenticated Web proxy auth-status probe failed: "
        + ", ".join(probe_results)
    )


def wait_for_web_proxy_ready(
    *,
    session: WebSession,
    web_base_url: str,
    timeout_seconds: float,
    poll_interval_seconds: float = 1.0,
) -> None:
    """Wait until the authenticated Web proxy reports the API as ready."""
    start = time.time()
    last_status = "not-started"
    last_body = ""
    while True:
        response = session.client.get(f"{web_base_url}/api/v1/health")
        last_status = str(response.status_code)
        last_body = response.text[:300]
        if response.status_code == 200:
            try:
                payload = response.json() or {}
            except Exception:
                payload = {}
            if not isinstance(payload, dict) or bool(payload.get("ready", True)):
                return

        if time.time() - start > timeout_seconds:
            raise AssertionError(
                "Timed out waiting for authenticated Web proxy readiness: "
                f"status={last_status}, body={last_body}"
            )
        time.sleep(poll_interval_seconds)


def login_webui_json(
    *,
    web_base_url: str,
    username: str,
    password: str,
    timeout_seconds: float,
) -> WebSession:
    """
    Login to Web UI using JSON POST /login and return an authenticated session.
    """
    client = WebProxyClient(
        logical_web_base_url=web_base_url,
        timeout=timeout_seconds,
        follow_redirects=True,
    )

    # Establish cookies
    r0 = client.get(f"{web_base_url}/login")
    if r0.status_code != 200:
        raise AssertionError(f"Login page not reachable: status={r0.status_code}, body={r0.text[:200]}")

    r = client.post(
        f"{web_base_url}/login",
        json={"username": username, "password": password},
        headers={"Content-Type": "application/json"},
    )
    if r.status_code != 200:
        raise AssertionError(f"Login failed: status={r.status_code}, body={r.text[:300]}")
    payload = r.json()
    if not payload.get("success"):
        raise AssertionError(f"Login response did not indicate success: {payload}")

    # Starlette SessionMiddleware cookie name is configured as 'session_id'
    if "session_id" not in client.cookies:
        raise AssertionError("Login did not set expected session cookie: session_id")

    web_proxy_prefix = _detect_web_proxy_prefix(client=client, web_base_url=web_base_url)
    client.set_web_proxy_prefix(web_proxy_prefix)

    session = WebSession(client=client, username=username, web_proxy_prefix=web_proxy_prefix)
    wait_for_web_proxy_ready(
        session=session,
        web_base_url=web_base_url,
        timeout_seconds=timeout_seconds,
    )
    return session


def logout_webui(*, session: WebSession, web_base_url: str) -> None:
    r = session.client.get(f"{web_base_url}/logout")
    if r.status_code not in (200, 302):
        raise AssertionError(f"Logout failed: status={r.status_code}, body={r.text[:200]}")


def wait_for_job_completed_via_web_proxy(
    *,
    session: WebSession,
    web_base_url: str,
    job_id: str,
    timeout_seconds: float,
    poll_interval_seconds: float = 2.0,
) -> dict:
    """
    Poll /api/v1/jobs/{job_id} until status is completed/failed (via Web UI proxy).
    """
    start = time.time()
    while True:
        r = session.client.get(f"{web_base_url}/api/v1/jobs/{job_id}")
        if r.status_code != 200:
            raise AssertionError(f"Job status proxy failed: status={r.status_code}, body={r.text[:200]}")
        job = r.json()
        status = (job.get("status") or "").lower()
        if status in ("completed", "failed"):
            return job
        if time.time() - start > timeout_seconds:
            raise AssertionError(f"Timed out waiting for job completion: {job_id} (last status={status})")
        time.sleep(poll_interval_seconds)


def assert_does_not_leak_secrets(text: str, *, forbidden_values: list[str]) -> None:
    """
    Ensure a response body/HTML does not contain raw secrets or sensitive literals.
    """
    hay = (text or "")
    for val in forbidden_values:
        if not val:
            continue
        if val in hay:
            raise AssertionError("Response leaked a sensitive value (exact match found)")


def assert_uses_relative_api_paths(html: str) -> None:
    """
    Ensure the Web UI does not embed direct API base URLs in client-side code.
    """
    h = (html or "").lower()
    forbidden_patterns = [
        r"https?://localhost:[0-9]+",
        r"https?://127\.0\.0\.1:[0-9]+",
    ]
    for pattern in forbidden_patterns:
        if re.search(pattern, h):
            raise AssertionError(f"Web UI appears to hardcode API base URL in HTML: pattern={pattern}")

    if "/api/v1/" in h:
        return

    # The SPA shell now externalises runtime config and loads the app bundle,
    # so the raw HTML no longer needs inline /api/* literals.
    if "/runtime-config.js" in h and "<div id=\"root\"" in h:
        return

    raise AssertionError("Web UI HTML did not contain proxy-relative API hints or SPA runtime shell markers")


def parse_json_result_payload(result_str: str) -> Any:
    try:
        return json.loads(result_str)
    except Exception as e:
        raise AssertionError(f"Formatted result was not valid JSON: {e}")


def extract_tables_from_search_result(search_result: str) -> list[str]:
    """
    Parse 'Table: <name>' lines from ContextQueryTool search output.
    """
    return re.findall(r"Table:\s+([a-z_0-9]+)", search_result or "", flags=re.IGNORECASE)
