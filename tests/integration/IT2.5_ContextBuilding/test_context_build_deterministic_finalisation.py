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
Integration test for deterministic finalisation flow.

Exercises the managed env-IT stack instead of relying on ad hoc localhost
fallbacks, and validates the `/context/test/finalisation` diagnostic endpoint.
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


def test_finalisation_endpoint_accessible(_managed_servers, api_base_url, api_key):
    response = requests.get(
        f"{api_base_url}/context/test/finalisation",
        headers=_headers(api_key),
        timeout=60,
    )
    assert response.status_code == 200, response.text[:200]
    data = response.json() or {}
    assert "status" in data, data
    assert "test_results" in data, data
    assert isinstance(data["test_results"], list), data
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_finalisation_meets_requirements(_managed_servers, api_base_url, api_key):
    response = requests.get(
        f"{api_base_url}/context/test/finalisation",
        headers=_headers(api_key),
        timeout=60,
    )
    assert response.status_code == 200, response.text[:200]
    data = response.json() or {}

    if str(data.get("status") or "").upper() == "ERROR":
        errors = [str(error).lower() for error in (data.get("errors") or [])]
        if any("not initialized" in error for error in errors):
            pytest.skip("Server still initialising - context builder not ready yet")
        if any("context.json not found" in error for error in errors):
            pytest.skip("context.json not found - build context first")

    test_results = data.get("test_results") or []
    assert isinstance(test_results, list), test_results

    if test_results:
        meets_requirements = [row for row in test_results if row.get("meets_requirements")]
        assert meets_requirements, "At least some tables should meet requirements"
