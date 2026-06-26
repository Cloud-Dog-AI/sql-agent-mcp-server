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
ST2.3 - Context Quality (RULES-aligned)

Validates context quality invariants via the running API server (no direct file reads):
- tables[].keywords count >= 5
- tables[].trigger_words count >= 5
- tables[].sample_data exists (list; may be empty depending on table)
- tables[].relationships exists (list)

This complements `/context/validate` by asserting a few high-signal invariants directly
against `/context/full` and producing a compact failure summary.
"""

# Covers: FR-14
# Covers: FR-18

from __future__ import annotations

from typing import Any, Dict, List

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
@pytest.mark.req("FR-18")  # W28E-1806A semantic binding: context quality coverage


def test_context_quality_minimums(_managed_servers, api_base_url, api_key):
    r = requests.get(f"{api_base_url}/context/full", headers=_headers(api_key), timeout=60)
    assert r.status_code == 200, r.text[:200]
    body = r.json() or {}

    tables = body.get("tables") or []
    assert isinstance(tables, list) and tables, "Expected non-empty tables[] from /context/full"

    issues: List[str] = []

    for t in tables:
        if not isinstance(t, dict):
            issues.append("table entry is not an object")
            continue
        name = str(t.get("name") or "<unknown>")

        kw = t.get("keywords")
        if not isinstance(kw, list) or len(kw) < 5:
            issues.append(f"[{name}] keywords<5")

        tw = t.get("trigger_words")
        if not isinstance(tw, list) or len(tw) < 5:
            issues.append(f"[{name}] trigger_words<5")

        rel = t.get("relationships")
        if not isinstance(rel, list):
            issues.append(f"[{name}] relationships missing/invalid")

        sd = t.get("sample_data")
        if sd is None or not isinstance(sd, list):
            issues.append(f"[{name}] sample_data missing/invalid")

    if issues:
        # Keep failure output small (terminal-friendly)
        raise AssertionError(f"Context quality issues found (count={len(issues)}). First 15: {issues[:15]}")
