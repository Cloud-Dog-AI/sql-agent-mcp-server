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
AT1.27 - sqlagent0 Regression Smoke (deployed HTTPS)

Goal:
- Confirm deployed service is ready, context validation is clean, and core query flow works
  with acceptable performance.

Scope:
- Small subset of high-signal checks (NOT a full retest of all AT suites).

RULES.md alignment:
- Requires --env (fails hard if missing).
- API-only (no direct DB access).
- No hardcoded URLs/keys/timeouts (all via --env).
- Uses TLS verification by default (no verify=False).
"""

from __future__ import annotations

import time
from typing import Any, Dict
from urllib.parse import urlparse

import pytest
import requests
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.slow]



def _headers(api_key: str) -> Dict[str, str]:
    return {"X-API-Key": str(api_key)}


def _skip_if_not_deployed_https(api_base_url: str) -> None:
    parsed = urlparse(str(api_base_url))
    host = str(parsed.hostname or "").strip().lower()
    if parsed.scheme != "https" or host in {"", "localhost", "127.0.0.1"}:
        pytest.skip(
            "AT1.27 is a deployed HTTPS regression smoke and is not applicable to local/non-HTTPS W28A-924 runs"
        )


def _wait_for_job_completed(*, api_base_url: str, api_key: str, job_id: str, timeout_s: float) -> Dict[str, Any]:
    deadline = time.time() + float(timeout_s)
    last = None
    while time.time() < deadline:
        r = requests.get(f"{api_base_url}/jobs/{job_id}", headers=_headers(api_key), timeout=float(timeout_s))
        assert r.status_code == 200, r.text[:200]
        last = r.json() or {}
        status = str(last.get("status") or "").lower()
        if status == "completed":
            return last
        if status in ("failed", "stopped"):
            raise AssertionError(f"Job did not complete successfully (status={status} error={last.get('error')})")
        time.sleep(2)
    raise TimeoutError(f"Job {job_id} did not complete within {timeout_s}s (last={last})")


def _fetch_rows(*, api_base_url: str, api_key: str, job_id: str, timeout_s: float) -> list[Any]:
    # Prefer formatted JSON rows (named columns) when available.
    r = requests.get(
        f"{api_base_url}/jobs/{job_id}/result?format=json",
        headers=_headers(api_key),
        timeout=float(timeout_s),
    )
    if r.status_code == 200:
        payload = r.json() or {}
        result_str = payload.get("result")
        if isinstance(result_str, str):
            try:
                import json

                parsed = json.loads(result_str)
                if isinstance(parsed, list):
                    return parsed
            except Exception:
                pass
    # Fallback: job payload may include `data`
    job = requests.get(f"{api_base_url}/jobs/{job_id}", headers=_headers(api_key), timeout=float(timeout_s)).json() or {}
    data = job.get("data")
    return data if isinstance(data, list) else []


def _assert_job_in_logs(*, api_base_url: str, api_key: str, job_id: str, log_lines: int, timeout_s: float):
    r = requests.get(
        f"{api_base_url}/logs",
        headers=_headers(api_key),
        params={"type": "api", "lines": int(log_lines)},
        timeout=float(timeout_s),
    )
    assert r.status_code == 200, r.text[:200]
    logs = (r.json() or {}).get("logs") or []
    assert any(job_id in str(line) for line in logs), "Job id not found in recent API logs"
    # Fail if ERROR/CRITICAL lines mention this job id
    bad = [line for line in logs if (job_id in str(line)) and ("ERROR" in str(line) or "CRITICAL" in str(line))]
    assert not bad, f"Found ERROR/CRITICAL log lines for job: {bad[-3:]}"


def _wait_for_ready(*, api_base_url: str, api_key: str, timeout_s: float, poll_interval: float = 2.0) -> Dict[str, Any]:
    deadline = time.time() + float(timeout_s)
    last = None
    while time.time() < deadline:
        h = requests.get(f"{api_base_url}/health", headers=_headers(api_key), timeout=float(timeout_s))
        if h.status_code == 200:
            last = h.json() or {}
            if last.get("ready") is True:
                return last
        time.sleep(float(poll_interval))
    raise AssertionError(last or {"error": "health timeout"})
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")


def test_01_service_ready_and_validation_clean(api_base_url, api_key, test_timeout):
    _skip_if_not_deployed_https(api_base_url)
    # /health should be clean and ready
    health = _wait_for_ready(api_base_url=api_base_url, api_key=api_key, timeout_s=float(test_timeout))
    assert bool(health.get("ready")) is True, health
    assert str(health.get("status") or "").lower() in ("healthy", "ok"), health
    assert int(health.get("tables") or 0) > 0, health

    # /context/validate should be PASSED with zero errors/warnings (allow for async i18n prebuild)
    deadline = time.time() + float(test_timeout)
    last = None
    while time.time() < deadline:
        v = requests.get(f"{api_base_url}/context/validate", headers=_headers(api_key), timeout=float(test_timeout))
        assert v.status_code == 200, v.text[:200]
        validation = v.json() or {}
        last = validation
        if str(validation.get("status") or "").upper() == "PASSED":
            counts = validation.get("counts") or {}
            if int(counts.get("errors", 0) or 0) == 0 and int(counts.get("warnings", 0) or 0) == 0:
                return
        time.sleep(5)
    raise AssertionError(last)


@pytest.mark.parametrize(
    "question,min_rows",
    [
        ("Show the top 10 countries by happiness score (latest year), ordered descending. Return country and numeric score.", 3),
        (
            "Compare Germany and France on three metrics: World Happiness score, healthy life expectancy, and Corruption Perceptions Index (CPI). "
            "Use the latest available reporting year and return one row per country.",
            2,
        ),
    ],
)
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")
def test_02_query_regression_smoke(api_base_url, api_key, test_timeout, log_lines, question, min_rows):
    _skip_if_not_deployed_https(api_base_url)
    start = time.time()
    r = requests.post(
        f"{api_base_url}/query",
        headers={**_headers(api_key), "Content-Type": "application/json"},
        json={"question": question, "use_history": False},
        timeout=float(test_timeout),
    )
    assert r.status_code == 200, r.text[:200]
    payload = r.json() or {}
    assert "error" not in payload, payload
    job_id = payload.get("job_id")
    assert job_id, payload

    job = _wait_for_job_completed(api_base_url=api_base_url, api_key=api_key, job_id=str(job_id), timeout_s=float(test_timeout))
    elapsed = time.time() - start

    # Performance gate (env-driven). If this fails, it indicates a real regression.
    assert elapsed <= float(test_timeout), f"Job exceeded timeout budget: {elapsed:.1f}s > {float(test_timeout):.1f}s"

    assert str(job.get("status") or "").lower() == "completed", job

    rows = _fetch_rows(api_base_url=api_base_url, api_key=api_key, job_id=str(job_id), timeout_s=float(test_timeout))
    assert isinstance(rows, list), type(rows)
    assert len(rows) >= int(min_rows), f"Expected >= {min_rows} rows, got {len(rows)}"

    # Log surface check: job should appear and not have ERROR/CRITICAL
    _assert_job_in_logs(api_base_url=api_base_url, api_key=api_key, job_id=str(job_id), log_lines=int(log_lines), timeout_s=float(test_timeout))
