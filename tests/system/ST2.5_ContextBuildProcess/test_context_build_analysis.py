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
ST2.5 - Context Build Process: Analysis Phase (RULES-aligned)

Validates the `/context/test/analysis` diagnostic endpoint.
Config is provided via `--env` fixtures (no hardcoded URLs/keys).
"""

from __future__ import annotations

from typing import Dict

import pytest
import requests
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


def test_analysis_endpoint_accessible(_managed_servers, api_base_url, api_key):
    r = requests.get(f"{api_base_url}/context/test/analysis", headers=_headers(api_key), timeout=60)
    assert r.status_code == 200, r.text[:200]
    data = r.json() or {}
    assert "status" in data, data
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")


def test_analysis_returns_expected_test_results(_managed_servers, api_base_url, api_key):
    r = requests.get(f"{api_base_url}/context/test/analysis", headers=_headers(api_key), timeout=60)
    assert r.status_code == 200, r.text[:200]
    data = r.json() or {}

    if str(data.get("status") or "").upper() == "ERROR" and "not initialized" in str(data.get("errors", [])).lower():
        pytest.skip("Server still initialising - context_builder not ready yet")

    assert "test_results" in data, data
    tr = data.get("test_results") or {}
    assert isinstance(tr, dict), tr
    for k in ("common_columns_count", "temporal_tables_count", "metadata_count"):
        assert k in tr, tr
