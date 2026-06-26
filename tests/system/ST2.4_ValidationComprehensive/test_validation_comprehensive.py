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
ST2.4 - Validation Endpoints (RULES-aligned)

Comprehensive smoke coverage of validation endpoints using the running API server.

Rules:
- MUST be config-driven via `--env` (fixtures).
- MUST NOT read context.json directly from disk.
"""

from __future__ import annotations

import time
from typing import Any, Dict, Tuple

import pytest
import requests
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.db, pytest.mark.slow]



def _headers(api_key: str) -> Dict[str, str]:
    return {"X-API-Key": str(api_key)}


def _wait_for_ready(api_base_url: str, *, timeout_seconds: float) -> Dict[str, Any]:
    deadline = time.time() + float(timeout_seconds)
    last = None
    while time.time() < deadline:
        try:
            r = requests.get(f"{api_base_url}/health", timeout=10)
            if r.status_code == 200:
                last = r.json() or {}
                if last.get("ready"):
                    return last
        except Exception:
            pass
        time.sleep(2)
    raise AssertionError(f"API not ready within {timeout_seconds}s. Last /health payload: {last}")


def _pick_table_and_field(api_base_url: str, api_key: str) -> Tuple[str, str]:
    r = requests.get(f"{api_base_url}/context/full", headers=_headers(api_key), timeout=60)
    assert r.status_code == 200, r.text[:200]
    ctx = r.json() or {}
    tables = ctx.get("tables") or []
    assert isinstance(tables, list) and tables, "Expected non-empty tables[] from /context/full"

    table_name = None
    field_name = None
    for t in tables:
        if not isinstance(t, dict) or not t.get("enabled", True):
            continue
        name = t.get("name")
        schema = t.get("schema") or {}
        cols = schema.get("columns") or {}
        if isinstance(name, str) and isinstance(cols, dict) and cols:
            table_name = name
            field_name = str(list(cols.keys())[0])
            break

    if not table_name:
        # Fallback: at least pick a table name
        for t in tables:
            if isinstance(t, dict) and isinstance(t.get("name"), str):
                table_name = t["name"]
                break

    if not table_name:
        raise AssertionError("Could not select a table from /context/full")
    if not field_name:
        field_name = "year"  # best-effort; endpoint should still respond meaningfully
    return table_name, field_name
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


def test_full_validation_structure(_managed_servers, api_base_url, api_key, test_timeout):
    _wait_for_ready(api_base_url, timeout_seconds=float(test_timeout))
    r = requests.get(f"{api_base_url}/context/validate", headers=_headers(api_key), timeout=90)
    assert r.status_code == 200, r.text[:200]
    data = r.json() or {}
    for k in ("status", "errors", "warnings", "tests_run", "tests_passed"):
        assert k in data, data
    assert isinstance(data["errors"], list)
    assert isinstance(data["warnings"], list)


@pytest.mark.parametrize(
    "path",
    [
        "/context/validate/database",
        "/context/validate/keywords",
        "/context/validate/system_context",
        "/context/validate/semantic",
    ],
)
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")
def test_validation_sub_endpoints(_managed_servers, api_base_url, api_key, path):
    r = requests.get(f"{api_base_url}{path}", headers=_headers(api_key), timeout=60)
    assert r.status_code == 200, r.text[:200]
    data = r.json() or {}
    assert "status" in data, data
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


def test_table_validation_endpoint(_managed_servers, api_base_url, api_key):
    table_name, _ = _pick_table_and_field(api_base_url, api_key)
    r = requests.get(f"{api_base_url}/context/validate/{table_name}", headers=_headers(api_key), timeout=60)
    assert r.status_code == 200, r.text[:200]
    data = r.json() or {}
    assert "status" in data, data
    assert "errors" in data, data
    assert "warnings" in data, data
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


def test_field_validation_endpoint(_managed_servers, api_base_url, api_key):
    table_name, field_name = _pick_table_and_field(api_base_url, api_key)
    r = requests.get(
        f"{api_base_url}/context/validate/table/{table_name}/field/{field_name}",
        headers=_headers(api_key),
        timeout=60,
    )
    assert r.status_code == 200, r.text[:200]
    data = r.json() or {}
    assert "status" in data, data
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


def test_validation_missing_table_returns_error(_managed_servers, api_base_url, api_key):
    r = requests.get(f"{api_base_url}/context/validate/nonexistent_table_xyz", headers=_headers(api_key), timeout=60)
    assert r.status_code == 200, r.text[:200]
    data = r.json() or {}
    assert str(data.get("status") or "").upper() in {"ERROR", "FAILED"}
    assert len(data.get("errors") or []) > 0
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


def test_validation_missing_field_returns_error(_managed_servers, api_base_url, api_key):
    table_name, _ = _pick_table_and_field(api_base_url, api_key)
    r = requests.get(
        f"{api_base_url}/context/validate/table/{table_name}/field/nonexistent_field_xyz",
        headers=_headers(api_key),
        timeout=60,
    )
    assert r.status_code == 200, r.text[:200]
    data = r.json() or {}
    assert str(data.get("status") or "").upper() in {"ERROR", "FAILED"}
    assert len(data.get("errors") or []) > 0
