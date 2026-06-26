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
ST2.4 - Validation Endpoint Coverage (RULES-aligned)

This file replaces a legacy script-style runner with pytest tests so that CI and
local runs exercise the endpoints under `--env` without hardcoded URLs/keys.
"""

from __future__ import annotations

import pytest
import requests
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.db, pytest.mark.slow]



def _headers(api_key: str):
    return {"X-API-Key": str(api_key)}


@pytest.mark.parametrize(
    "path",
    [
        "/context/validate",
        "/context/validate/database",
        "/context/validate/keywords",
        "/context/validate/system_context",
        "/context/validate/semantic",
    ],
)
@pytest.mark.ST
@pytest.mark.mcp
@pytest.mark.req("FR-098")
def test_validation_endpoints_return_200(_managed_servers, api_base_url, api_key, path):
    r = requests.get(f"{api_base_url}{path}", headers=_headers(api_key), timeout=60)
    assert r.status_code == 200, r.text[:200]
    data = r.json() or {}
    assert "status" in data, data
