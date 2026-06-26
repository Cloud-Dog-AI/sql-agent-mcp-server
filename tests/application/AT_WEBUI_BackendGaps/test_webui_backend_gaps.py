#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path

import pytest

from tests.application.webui_e2e_support import (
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

SCREENSHOT_DIR = Path("working/W28A-433-screenshots")


def _wait_for_web_job_completed(page, job_id: str, timeout_s: float) -> dict:
    def _poll() -> dict | None:
        result = browser_fetch_json(page, "GET", f"/api/v1/jobs/{job_id}")
        assert result["ok"], result
        payload = result["data"] or {}
        status = str(payload.get("status") or "").lower()
        if status == "completed":
            return payload
        if status in {"failed", "stopped", "cancelled"}:
            pytest.fail(f"Job {job_id} ended with status={status}: {payload}")
        return None

    return wait_until(_poll, timeout_s, f"job {job_id} completion", interval_s=2.0)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_webui_backend_pages_render_and_capture_screenshots(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)

    with managed_page("w28a-433-pages", timeout_ms, SCREENSHOT_DIR) as page:
        page.goto(f"{base_url}/login", wait_until="domcontentloaded")
        login_via_browser(page, base_url, username, password, timeout_ms)
        capture_page(page, "00-login", SCREENSHOT_DIR, full_page=False)
        wait_for_heading(page, "Dashboard", timeout_ms)
        body_text = page.locator("body").inner_text()
        assert "internal server error" not in body_text.lower()
        assert "traceback" not in body_text.lower()
        click_nav(page, "Jobs")
        wait_for_heading(page, "Jobs", timeout_ms)
        click_nav(page, "Data Context")
        wait_for_heading(page, "Data Context", timeout_ms)
@pytest.mark.AT
@pytest.mark.webui
@pytest.mark.req("FR-097")


def test_webui_backend_proxy_contract_and_query_flow(test_config, test_timeout):
    base_url = normalize_localhost(require_value(test_config, "web_server.base_url").rstrip("/"))
    username = require_value(test_config, "web_server.username")
    password = require_value(test_config, "web_server.password")
    timeout_ms = page_timeout_ms(test_timeout)
    timeout_s = float(test_timeout)

    with managed_page("w28a-433-contracts", timeout_ms, SCREENSHOT_DIR) as page:
        login_via_browser(page, base_url, username, password, timeout_ms)

        health = browser_fetch_json(page, "GET", "/api/v1/health")
        assert health["ok"], health
        health_data = health["data"]
        assert health_data.get("service_status") == "up"
        assert "status" in health_data
        assert "ready" in health_data
        assert "tables" in health_data
        assert "database" in health_data
        assert "llm" in health_data

        status = browser_fetch_json(page, "GET", "/api/v1/status")
        assert status["ok"], status
        status_data = status["data"]
        assert "status" in status_data
        assert "ready" in status_data
        assert "tables" in status_data
        assert "server_busy" in status_data

        for path in (
            "/api/v1/activity",
            "/api/v1/jobs?limit=10",
            "/api/v1/context/full",
            "/api/v1/config",
            "/api/v1/logs?lines=5&log_type=audit",
            "/api/v1/admin/profiles",
            "/api/v1/servers/mcp/status",
            "/api/v1/servers/a2a/status",
        ):
            result = browser_fetch_json(page, "GET", path)
            assert result["ok"], {"path": path, "result": result}

        wait_until(
            lambda: (
                result
                if (result := browser_fetch_json(page, "GET", "/api/v1/health")).get("ok")
                and isinstance(result.get("data"), dict)
                and result["data"].get("ready") is True
                else None
            ),
            timeout_s,
            "API readiness for query-sync",
            interval_s=5.0,
        )

        query_result = browser_fetch_json(
            page,
            "POST",
            "/api/v1/query-sync",
            {
                "question": "Show the first 5 rows from countries",
                "use_history": False,
            },
        )
        assert query_result["ok"], query_result
        payload = query_result["data"] or {}
        assert payload.get("success") is True or payload.get("sync_budget_exceeded") is True, payload
        job_id = payload.get("job_id")
        assert job_id, payload
        if payload.get("sync_budget_exceeded"):
            payload = _wait_for_web_job_completed(page, str(job_id), timeout_s)
        assert payload.get("answer") is not None, payload

        result_payload = browser_fetch_json(page, "GET", f"/api/v1/jobs/{job_id}/result?format=json")
        assert result_payload["ok"], result_payload
        result_data = result_payload["data"] or {}
        assert result_data.get("sql_query"), result_data
        assert (
            result_data.get("answer")
            or result_data.get("result")
            or result_data.get("data")
            or result_data.get("formatted_result")
        ), result_data
