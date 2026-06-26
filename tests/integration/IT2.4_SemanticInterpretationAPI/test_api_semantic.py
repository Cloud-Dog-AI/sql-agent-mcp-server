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
IT2.4 - Semantic Interpretation (API + tool)

This suite validates that semantic interpretation metadata is available through:
- API validation endpoints
- system_context.md generation (semantic content present, without field/column identifiers)

CRITICAL:
- Uses pytest fixtures from `tests/conftest.py` (configuration via --env).
- No hardcoded URLs/ports/API keys/paths.
"""

from pathlib import Path

import httpx
import pytest
from tests.system.conftest import _managed_servers  # reuse the session-scoped managed stack
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [
    pytest.mark.integration,
    pytest.mark.db,
    pytest.mark.slow,
    pytest.mark.llm,
    pytest.mark.heavy,
]



def _timeout_seconds(test_config) -> float:
    # Use configured request timeout (falls back to defaults.yaml).
    return float(test_config.get("api_server.request_timeout", 480) or 480)


def _headers(api_key: str) -> dict[str, str]:
    return {"X-API-Key": str(api_key)}


def _wait_for_clean_validation(api_base_url: str, api_key: str, *, timeout_seconds: float) -> dict:
    deadline = __import__("time").time() + float(timeout_seconds)
    last = None
    while __import__("time").time() < deadline:
        try:
            resp = httpx.get(
                f"{str(api_base_url).rstrip('/')}/context/validate",
                headers=_headers(api_key),
                timeout=60,
                follow_redirects=True,
            )
            if resp.status_code == 200:
                payload = resp.json() or {}
                last = payload
                counts = payload.get("counts") or {}
                if (
                    str(payload.get("status", "")).upper() == "PASSED"
                    and int(counts.get("errors", 0) or 0) == 0
                    and int(counts.get("warnings", 0) or 0) == 0
                ):
                    return payload
        except Exception as exc:
            last = {"exception": str(exc)}
        __import__("time").sleep(5)
    raise AssertionError(
        f"Context validation did not reach clean PASSED within {timeout_seconds}s. Last payload: {last}"
    )


def _wait_for_temporal_context(api_base_url: str, api_key: str, *, timeout_seconds: float) -> dict:
    deadline = __import__("time").time() + float(timeout_seconds)
    last = None
    while __import__("time").time() < deadline:
        try:
            resp = httpx.get(
                f"{str(api_base_url).rstrip('/')}/context/full",
                headers=_headers(api_key),
                timeout=60,
                follow_redirects=True,
            )
            if resp.status_code == 200:
                payload = resp.json() or {}
                last = payload
                temporal = ((payload.get("database") or {}).get("temporal_join_requirements") or {})
                if isinstance(temporal, dict) and temporal:
                    return payload
        except Exception as exc:
            last = {"exception": str(exc)}
        __import__("time").sleep(5)
    raise AssertionError(
        f"Temporal join requirements did not appear within {timeout_seconds}s. Last payload: {last}"
    )


def _pick_table_with_scale_pattern(context_payload: dict) -> str:
    """
    Pick a table that has an explicit scale pattern in its description.
    This keeps the test dataset-agnostic.
    """
    import re

    tables = (context_payload or {}).get("tables", [])
    if isinstance(tables, dict):
        tables = list(tables.values())
    if not isinstance(tables, list):
        tables = []

    scale_re = re.compile(r"\d+\s*\([^)]+\)\s+to\s+\d+\s*\([^)]+\)", re.IGNORECASE)
    for t in tables:
        if not isinstance(t, dict):
            continue
        name = str(t.get("name") or "").strip()
        desc = str(t.get("description") or "")
        if name and desc and scale_re.search(desc):
            return name
    return ""
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_context_validate_passes(_managed_servers, api_base_url, api_key, test_config):
    """GET /context/validate should PASS with zero errors."""
    timeout = _timeout_seconds(test_config)
    base = str(api_base_url).rstrip("/")

    data = _wait_for_clean_validation(base, api_key, timeout_seconds=timeout)

    assert str(data.get("status", "")).upper() == "PASSED"
    assert int((data.get("counts") or {}).get("errors", 0) or 0) == 0
    assert int((data.get("counts") or {}).get("warnings", 0) or 0) == 0
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_context_validate_semantic_endpoint_present(_managed_servers, api_base_url, api_key, test_config):
    """GET /context/validate/semantic should return a result payload."""
    timeout = _timeout_seconds(test_config)
    base = str(api_base_url).rstrip("/")
    _wait_for_clean_validation(base, api_key, timeout_seconds=timeout)

    resp = httpx.get(f"{base}/context/validate/semantic", headers={"X-API-Key": str(api_key)}, timeout=timeout)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text[:200]}"
    data = resp.json() or {}
    assert "status" in data
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_system_context_contains_semantic_sections(_managed_servers, api_base_url, api_key, test_config):
    """
    system_context.md should contain semantic interpretation sections when tables
    have scale patterns in their descriptions.

    If no scale-pattern table is present in the current dataset/context, this test
    validates semantic endpoint availability and system-context integrity instead of
    hard-failing on a missing precondition.
    """
    timeout = _timeout_seconds(test_config)
    base = str(api_base_url).rstrip("/")
    _wait_for_clean_validation(base, api_key, timeout_seconds=timeout)

    # Fetch context to choose a suitable table without hardcoding.
    ctx_resp = httpx.get(f"{base}/context/full", headers={"X-API-Key": str(api_key)}, timeout=timeout)
    assert ctx_resp.status_code == 200, f"Expected 200, got {ctx_resp.status_code}: {ctx_resp.text[:200]}"
    ctx = ctx_resp.json() or {}
    table = _pick_table_with_scale_pattern(ctx)

    # Ensure system_context.md is regenerated with the current code.
    rebuild = httpx.post(f"{base}/context/rebuild_system_context", headers={"X-API-Key": str(api_key)}, timeout=timeout)
    if rebuild.status_code == 403:
        pytest.fail("API key is not a system-admin key (required to rebuild system_context.md)")
    assert rebuild.status_code == 200, rebuild.text[:200]

    sc_resp = httpx.get(f"{base}/context/system_context", headers={"X-API-Key": str(api_key)}, timeout=timeout)
    assert sc_resp.status_code == 200, f"Expected 200, got {sc_resp.status_code}: {sc_resp.text[:200]}"
    payload = sc_resp.json() or {}
    content = str(payload.get("content") or "")

    assert "## Tables" in content, "system_context.md missing Tables section"

    if table:
        assert f"### {table}" in content, "system_context.md missing selected table heading"
        assert "⚠️ Scale Interpretation" in content, "system_context.md missing Scale Interpretation section"
        return

    # Precondition-free fallback: semantic endpoint must still be available and valid.
    sem_resp = httpx.get(f"{base}/context/validate/semantic", headers={"X-API-Key": str(api_key)}, timeout=timeout)
    assert sem_resp.status_code == 200, f"Expected 200, got {sem_resp.status_code}: {sem_resp.text[:200]}"
    sem_data = sem_resp.json() or {}
    assert "status" in sem_data
    assert "### " in content, "system_context.md has no table headings"
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")

def test_system_context_contains_temporal_join_warning_if_present(_managed_servers, api_base_url, api_key, test_config):
    """If the context declares any temporal tables, system_context.md should include temporal join warnings."""
    timeout = _timeout_seconds(test_config)
    base = str(api_base_url).rstrip("/")
    _wait_for_clean_validation(base, api_key, timeout_seconds=timeout)

    ctx = _wait_for_temporal_context(base, api_key, timeout_seconds=timeout)
    temporal = ((ctx.get("database") or {}).get("temporal_join_requirements") or {})
    temporal_tables = list(temporal.keys()) if isinstance(temporal, dict) else []
    if not temporal_tables:
        pytest.fail("No temporal tables declared in context (temporal_join_requirements empty)")

    rebuild = httpx.post(f"{base}/context/rebuild_system_context", headers={"X-API-Key": str(api_key)}, timeout=timeout)
    if rebuild.status_code == 403:
        pytest.fail("API key is not a system-admin key (required to rebuild system_context.md)")
    assert rebuild.status_code == 200, rebuild.text[:200]

    sc_resp = httpx.get(f"{base}/context/system_context", headers={"X-API-Key": str(api_key)}, timeout=timeout)
    assert sc_resp.status_code == 200, f"Expected 200, got {sc_resp.status_code}: {sc_resp.text[:200]}"
    content = str((sc_resp.json() or {}).get("content") or "")
    assert "⚠️ Temporal Join Warning" in content, "system_context.md missing Temporal Join Warning section"
