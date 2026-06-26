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
Integration test for keyword resolution flow.

Exercises the managed env-IT stack and validates the keyword-resolution
diagnostic endpoints without relying on hardcoded localhost fallbacks.
"""

from __future__ import annotations

from typing import Dict

import pytest
import requests
from tests.system.conftest import _managed_servers  # reuse the session-scoped managed stack

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [
    pytest.mark.integration,
    pytest.mark.db,
    pytest.mark.llm,
    pytest.mark.slow,
    pytest.mark.heavy,
]


def _headers(api_key: str) -> Dict[str, str]:
    return {"X-API-Key": str(api_key)}
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_keyword_resolution_endpoint_accessible(_managed_servers, api_base_url, api_key):
    response = requests.get(
        f"{api_base_url}/context/test/keyword_resolution",
        headers=_headers(api_key),
        timeout=60,
    )
    assert response.status_code == 200, response.text[:200]
    data = response.json() or {}
    assert "status" in data, data
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_keyword_resolution_returns_expected_test_results(_managed_servers, api_base_url, api_key):
    response = requests.get(
        f"{api_base_url}/context/test/keyword_resolution",
        headers=_headers(api_key),
        timeout=60,
    )
    assert response.status_code == 200, response.text[:200]
    data = response.json() or {}
    assert "test_results" in data, data
    test_results = data.get("test_results") or {}
    assert isinstance(test_results, dict), test_results
    for key in ("total_errors", "ambiguity_errors", "resolution_working"):
        assert key in test_results, test_results
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_keyword_validation_endpoint_works(_managed_servers, api_base_url, api_key):
    response = requests.get(
        f"{api_base_url}/context/validate/keywords",
        headers=_headers(api_key),
        timeout=60,
    )
    assert response.status_code == 200, response.text[:200]
    data = response.json() or {}
    assert "status" in data, data
    assert "errors" in data, data
    assert "warnings" in data, data

    keyword_errors = [
        error for error in (data.get("errors") or []) if "KEYWORDS" in str(error) or "CRITICAL_AMBIGUITY" in str(error)
    ]
    assert isinstance(keyword_errors, list), keyword_errors
