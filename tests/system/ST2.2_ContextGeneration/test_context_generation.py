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
ST2.2 - Context Generation (RULES-aligned)

This is a system-level check that the running API server can provide a valid,
non-empty context and that validation is clean (PASSED, 0 errors, 0 warnings).

Important:
- MUST be config-driven via `--env` (no hardcoded env paths, no fallbacks).
- MUST be bounded (no full rebuild + deep field analysis inside the test).
"""

# Covers: FR-09
# Covers: FR-10
# Covers: FR-11
# Covers: FR-15

from __future__ import annotations

import os
import time
from typing import Any, Dict

import pytest
import requests
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.db, pytest.mark.slow]



def _headers(api_key: str) -> Dict[str, str]:
    return {"X-API-Key": str(api_key)}


def _wait_for_ready(api_base_url: str, api_key: str, *, timeout_seconds: float) -> Dict[str, Any]:
    deadline = time.time() + float(timeout_seconds)
    last = None
    while time.time() < deadline:
        try:
            r = requests.get(f"{api_base_url}/health", headers=_headers(api_key), timeout=10)
            if r.status_code == 200:
                last = r.json() or {}
                if last.get("ready"):
                    return last
        except Exception:
            pass
        time.sleep(2)
    raise AssertionError(f"API not ready within {timeout_seconds}s. Last health payload: {last}")


def _wait_for_clean_validation(api_base_url: str, api_key: str, *, timeout_seconds: float) -> Dict[str, Any]:
    deadline = time.time() + float(timeout_seconds)
    last = None
    while time.time() < deadline:
        try:
            r = requests.get(f"{api_base_url}/context/validate", headers=_headers(api_key), timeout=60)
            if r.status_code == 200:
                body = r.json() or {}
                last = body
                counts = body.get("counts") or {}
                if str(body.get("status") or "").upper() == "PASSED":
                    if int(counts.get("errors", 0) or 0) == 0 and int(counts.get("warnings", 0) or 0) == 0:
                        return body
        except Exception as exc:
            last = {"exception": str(exc)}
        time.sleep(5)
    raise AssertionError(f"Context validation did not reach clean PASSED within {timeout_seconds}s. Last payload: {last}")
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-09", "FR-104", "FR-105")  # W28E-1806A semantic binding: context generation coverage


def test_context_generation_via_api(_managed_servers, api_base_url, api_key, test_timeout):
    # Ensure server is ready before calling context endpoints
    _wait_for_ready(api_base_url, api_key, timeout_seconds=float(test_timeout))

    # Context should be available and non-empty
    r = requests.get(f"{api_base_url}/context/full", headers=_headers(api_key), timeout=60)
    assert r.status_code == 200, r.text[:200]
    ctx = r.json() or {}

    tables = ctx.get("tables") or []
    assert isinstance(tables, list) and len(tables) > 0, "Expected non-empty tables[] from /context/full"

    # Validation must be clean for system-level readiness
    body = _wait_for_clean_validation(api_base_url, api_key, timeout_seconds=float(test_timeout))
    assert str(body.get("status") or "").upper() == "PASSED", body
    counts = body.get("counts") or {}
    assert int(counts.get("errors", 0) or 0) == 0, body
    assert int(counts.get("warnings", 0) or 0) == 0, body
