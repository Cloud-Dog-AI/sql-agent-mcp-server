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
ST2.5 - Context Build Process: Keyword Resolution Phase (RULES-aligned)

Validates `/context/test/keyword_resolution` and verifies the keywords validation
endpoint does not mis-route to a table named "keywords".
"""

from __future__ import annotations

from typing import Dict

import requests
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.db, pytest.mark.slow]



def _headers(api_key: str) -> Dict[str, str]:
    return {"X-API-Key": str(api_key)}
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


def test_keyword_resolution_endpoint_accessible(_managed_servers, api_base_url, api_key):
    r = requests.get(f"{api_base_url}/context/test/keyword_resolution", headers=_headers(api_key), timeout=60)
    assert r.status_code == 200, r.text[:200]
    data = r.json() or {}
    assert "status" in data, data
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


def test_keyword_resolution_returns_expected_test_results(_managed_servers, api_base_url, api_key):
    r = requests.get(f"{api_base_url}/context/test/keyword_resolution", headers=_headers(api_key), timeout=60)
    assert r.status_code == 200, r.text[:200]
    data = r.json() or {}
    assert "test_results" in data, data
    tr = data.get("test_results") or {}
    assert isinstance(tr, dict), tr
    for k in ("total_errors", "ambiguity_errors", "resolution_working"):
        assert k in tr, tr
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


def test_keyword_validation_endpoint_does_not_lookup_table_named_keywords(_managed_servers, api_base_url, api_key):
    r = requests.get(f"{api_base_url}/context/validate/keywords", headers=_headers(api_key), timeout=60)
    assert r.status_code == 200, r.text[:200]
    data = r.json() or {}
    errors = data.get("errors") or []
    table_not_found = [e for e in errors if "table 'keywords' not found" in str(e).lower()]
    assert len(table_not_found) == 0, f"Endpoint should not look for table 'keywords' (errors={errors[:5]})"
