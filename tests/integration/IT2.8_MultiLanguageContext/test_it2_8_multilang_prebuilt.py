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
IT2.8 - Multi-Language Context (Prebuilt Language) Integration Tests

These tests are intentionally contract-based (API-only), fully config-driven via --env,
and exercise real systems (API server + DB + LLM) per RULES.md.

Core requirements under test:
- If languages.prebuild includes 'es', then context must contain tables[].i18n.es
- /context/validate must PASS with 0 errors and 0 warnings
"""

# Covers: FR-85
# Covers: FR-86
# Covers: FR-87

from __future__ import annotations

import json
import time
from typing import Any, Dict, List

import pytest
import requests
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]



def _wait_for_ready(api_base_url: str, headers: Dict[str, str], timeout_seconds: int) -> dict:
    start = time.time()
    last = None
    while time.time() - start < timeout_seconds:
        r = requests.get(f"{api_base_url}/health", headers=headers, timeout=timeout_seconds)
        r.raise_for_status()
        last = r.json()
        if last.get("ready") is True and not last.get("context_updating", False):
            return last
        time.sleep(5)
    raise AssertionError(f"Server did not become ready within {timeout_seconds}s. Last health: {json.dumps(last or {}, indent=2)}")


class TestIT28PrebuiltLanguage:
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-85")  # W28E-1806A semantic binding: archived probe semantic binding
    def test_01_server_ready(self, _managed_it28_servers, api_base_url, api_key, test_timeout):
        headers = {"X-API-Key": api_key}
        timeout_seconds = int(test_timeout)
        health = _wait_for_ready(api_base_url, headers, timeout_seconds=timeout_seconds)
        assert health.get("status") == "healthy"
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-85")  # W28E-1806A semantic binding: archived probe semantic binding

    def test_02_context_contains_prebuilt_language_blocks(self, _managed_it28_servers, api_base_url, api_key, test_timeout):
        headers = {"X-API-Key": api_key}
        ctx = requests.get(f"{api_base_url}/context/full", headers=headers, timeout=int(test_timeout)).json()

        tables: List[Dict[str, Any]] = [t for t in (ctx.get("tables") or []) if isinstance(t, dict)]
        assert tables, "No tables returned from /context/full"

        status = requests.get(f"{api_base_url}/context/i18n/status", headers=headers, timeout=30).json()
        raw = status.get("prebuild") or []
        if isinstance(raw, str):
            prebuild_langs = [x.strip().lower() for x in raw.split(",") if x.strip()]
        elif isinstance(raw, list):
            prebuild_langs = [str(x).strip().lower() for x in raw if str(x).strip()]
        else:
            prebuild_langs = []

        assert prebuild_langs, "CRITICAL: runtime i18n prebuild list must be configured for IT2.8"

        missing = []
        for t in tables:
            if not t.get("enabled", True):
                continue
            for lang in prebuild_langs:
                i18n = t.get("i18n")
                if not isinstance(i18n, dict) or not isinstance(i18n.get(lang), dict):
                    missing.append(f"{t.get('name')}:{lang}")
                    continue
                block = i18n.get(lang) or {}
                # Minimal structural checks (quality thresholds enforced by validator)
                if not (block.get("description") and isinstance(block.get("description"), str)):
                    missing.append(f"{t.get('name')}:{lang}")
                    continue
                if not isinstance(block.get("keywords"), list) or len(block.get("keywords")) == 0:
                    missing.append(f"{t.get('name')}:{lang}")
                    continue
                if not isinstance(block.get("trigger_words"), list) or len(block.get("trigger_words")) == 0:
                    missing.append(f"{t.get('name')}:{lang}")
                    continue

        assert not missing, f"Missing i18n blocks for enabled tables: {missing}"
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-85")  # W28E-1806A semantic binding: archived probe semantic binding

    def test_03_validation_passes_with_prebuilt_language(self, _managed_it28_servers, api_base_url, api_key, test_timeout):
        headers = {"X-API-Key": api_key}
        res = requests.get(f"{api_base_url}/context/validate", headers=headers, timeout=int(test_timeout)).json()

        assert res.get("status") == "PASSED", f"Validation did not PASS. Status={res.get('status')}, errors={len(res.get('errors', []))}, warnings={len(res.get('warnings', []))}"
        assert res.get("errors") == [], f"Expected 0 errors, got: {res.get('errors')[:5]}"
        assert res.get("warnings") == [], f"Expected 0 warnings, got: {res.get('warnings')[:5]}"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v", "-s"]))
