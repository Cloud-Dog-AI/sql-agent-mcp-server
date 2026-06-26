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
UT1.5 - LLM capability smoke via API (RULES-aligned, pytest)

Purpose:
- Validate the configured LLM can answer smoke questions via REAL API endpoints
  using configured prompts and strict output validation.

Constraints:
- Uses REAL API server via /query + /jobs (no direct LLM calls).
- No hardcoded URLs/models/keys/timeouts.
- All prompts/questions are configuration-driven.
"""

from __future__ import annotations

import pytest
import requests

from tests.llm_smoke_helpers import run_smoke_questions
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.llm, pytest.mark.fast, pytest.mark.heavy]



def _as_bool(value: object, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_ut1_5_llm_smoke_via_api(api_base_url, api_key, test_config):
    """
    UT must not block for long-running external readiness.

    This smoke executes in UT only when explicitly enabled in profile:
    - test.llm.smoke.run_in_ut=true
    """
    if not _as_bool(test_config.get("test.llm.smoke.run_in_ut"), default=False):
        pytest.skip("UT1.5 disabled by default; enable with test.llm.smoke.run_in_ut=true")

    try:
        health = requests.get(
            f"{str(api_base_url).rstrip('/')}/health",
            headers={"X-API-Key": str(api_key)},
            timeout=5,
        )
        if health.status_code != 200:
            pytest.skip(f"API health unavailable for UT smoke (HTTP {health.status_code})")
    except Exception as exc:
        pytest.skip(f"API health unavailable for UT smoke: {exc}")

    run_smoke_questions(api_base_url, api_key, test_config, config_prefix="test.llm.smoke")
