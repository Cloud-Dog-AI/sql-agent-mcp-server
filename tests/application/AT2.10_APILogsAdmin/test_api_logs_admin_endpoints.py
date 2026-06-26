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

"""AT-NEW-02/AT-NEW-03 - API log download and clear contract."""

from __future__ import annotations

# Covers: FR-59

import time
from pathlib import Path

import requests
import pytest

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.pure, pytest.mark.slow]



def _headers(api_key: str) -> dict[str, str]:
    return {"X-API-Key": str(api_key)}
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-59")  # W28E-1806A semantic binding: admin log API coverage


def test_api_logs_download_endpoint_returns_lines(api_base_url, api_key, test_timeout):
    timeout = float(test_timeout)

    resp = requests.get(
        f"{str(api_base_url).rstrip('/')}/logs",
        params={"type": "api", "lines": 50},
        headers=_headers(api_key),
        timeout=timeout,
    )
    assert resp.status_code == 200, resp.text[:200]
    payload = resp.json() or {}
    assert payload.get("success") is True
    assert isinstance(payload.get("logs"), list)
    assert isinstance(payload.get("log_file"), str) and payload["log_file"]
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-59")  # W28E-1806A semantic binding: admin log API coverage


def test_api_logs_clear_endpoint_truncates_log_file(api_base_url, api_key, test_timeout):
    timeout = float(test_timeout)
    base = str(api_base_url).rstrip("/")

    before = requests.get(
        f"{base}/logs",
        params={"type": "api", "lines": 5},
        headers=_headers(api_key),
        timeout=timeout,
    )
    assert before.status_code == 200, before.text[:200]
    payload = before.json() or {}
    assert payload.get("success") is True
    log_file = Path(str(payload.get("log_file") or ""))
    assert log_file.exists(), f"Log file not found: {log_file}"

    # Seed the file with a marker to guarantee non-empty clear behaviour.
    with log_file.open("a", encoding="utf-8") as f:
        f.write("AT2.10 log-clear marker\n")

    clear_resp = requests.post(
        f"{base}/logs/clear",
        params={"type": "api"},
        headers=_headers(api_key),
        timeout=timeout,
    )
    assert clear_resp.status_code == 200, clear_resp.text[:200]
    clear_payload = clear_resp.json() or {}
    assert clear_payload.get("success") is True, clear_payload

    # Wait briefly for flush/truncate visibility.
    deadline = time.time() + 5
    while time.time() < deadline:
        if log_file.exists() and log_file.stat().st_size == 0:
            break
        time.sleep(0.2)

    assert log_file.stat().st_size == 0, f"Log file was not truncated: {log_file}"
import pytest
