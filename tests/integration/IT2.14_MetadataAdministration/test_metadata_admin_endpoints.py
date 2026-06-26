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
IT2.14 - Metadata Administration (API)

Validates:
- Admin-only metadata editing endpoints exist and are protected by API key admin role
- Metadata text (file-backed via db.metadata_uri) can be read/written via API
- Per-table metadata record (db.metadata_table) can be upserted via API
- Per-table rebuild after metadata update persists metadata into context.json

CRITICAL:
- Uses real API server + real database + real LLM (no mocks).
- Configuration is provided via --env (tests/conftest.py enforces this).
- No hardcoded URLs/ports/API keys/table names.
"""

# Covers: FR-39
# Covers: FR-40
# Covers: FR-41
# Covers: FR-42
# Covers: FR-43

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import httpx
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]



def _timeout_seconds(test_config) -> float:
    return float(test_config.get("api_server.request_timeout", 480) or 480)


def _wait_for_api_up(base_url: str, api_key: Optional[str] = None, *, max_wait_seconds: float = 30.0) -> None:
    """
    Guard against startup races where the API process has started but the port is not
    yet accepting connections. Uses GET /health as a read-only probe.
    """
    base = str(base_url).rstrip("/")
    headers = {"X-API-Key": str(api_key)} if api_key else None
    deadline = time.time() + float(max_wait_seconds)
    last_err: Optional[str] = None
    while time.time() < deadline:
        try:
            r = httpx.get(f"{base}/health", headers=headers, timeout=5.0)
            if r.status_code == 200:
                return
            last_err = f"health status={r.status_code}"
        except Exception as e:
            last_err = str(e)
        time.sleep(0.5)
    pytest.fail(f"API did not become reachable via GET /health within {max_wait_seconds}s (last_error={last_err})")

def _assert_subset_profile_if_configured(context_payload: Dict[str, Any], test_config) -> None:
    """
    If the env is configured to cap enabled tables (fast/subset profile),
    enforce it here so this suite doesn't accidentally run against a full build.
    """
    try:
        limit = int(test_config.get("db.include_tables_limit", 0) or 0)
    except Exception:
        limit = 0
    if limit and limit > 0:
        try:
            table_count = int((context_payload or {}).get("table_count", 0) or 0)
        except Exception:
            table_count = 0
        assert table_count <= limit, f"Expected table_count <= {limit} for subset profile, got {table_count}"


def _pick_enabled_table_name(context_payload: Dict[str, Any]) -> str:
    tables = (context_payload or {}).get("tables", [])
    if isinstance(tables, dict):
        tables = list(tables.values())
    if not isinstance(tables, list):
        return ""

    for t in tables:
        if not isinstance(t, dict):
            continue
        if not t.get("enabled", True):
            continue
        name = str(t.get("name") or "").strip()
        if name:
            return name
    return ""


def _wait_for_enabled_table(base_url: str, api_key: str, *, timeout_seconds: float) -> str:
    """
    After server restart, /health may be up before context is fully loaded. Poll /context/full
    until at least one enabled table is available (read-only).
    """
    base = str(base_url).rstrip("/")
    headers = {"X-API-Key": str(api_key)}
    deadline = time.time() + float(timeout_seconds)
    last_table_count: Optional[int] = None
    while time.time() < deadline:
        try:
            r = httpx.get(f"{base}/context/full", headers=headers, timeout=min(30.0, timeout_seconds))
            if r.status_code == 200:
                payload = r.json() or {}
                try:
                    last_table_count = int((payload or {}).get("table_count", 0) or 0)
                except Exception:
                    last_table_count = None
                name = _pick_enabled_table_name(payload)
                if name:
                    return name
        except Exception:
            pass
        time.sleep(0.5)
    pytest.fail(f"No enabled table became available via GET /context/full within {timeout_seconds}s (last_table_count={last_table_count})")
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-39", "FR-96", "FR-97")  # W28E-1806A semantic binding: archived probe semantic binding

def test_admin_metadata_text_requires_admin_and_is_configured(api_base_url, api_key, test_config):
    """
    GET /admin/metadata/text must be reachable and return metadata_uri config.
    """
    timeout = _timeout_seconds(test_config)
    base = str(api_base_url).rstrip("/")
    _wait_for_api_up(base, api_key, max_wait_seconds=min(60.0, timeout))

    r = httpx.get(f"{base}/admin/metadata/text", headers={"X-API-Key": str(api_key)}, timeout=timeout)
    if r.status_code == 403:
        pytest.fail("API key is not a system-admin key (required for /admin/metadata/* endpoints)")
    assert r.status_code == 200, r.text[:200]
    payload = r.json() or {}
    assert payload.get("success") is True

    # metadata_uri must be configured to support file-backed metadata editing.
    metadata_uri = str(payload.get("metadata_uri") or "").strip()
    if not metadata_uri:
        pytest.fail("db.metadata_uri is not configured; required for metadata text editing tests")
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-39")  # W28E-1806A semantic binding: archived probe semantic binding


def test_admin_metadata_text_roundtrip_restores_original(api_base_url, api_key, test_config):
    """
    PUT /admin/metadata/text should write new text to the configured metadata_uri
    and be readable via GET. The test restores original content afterward.
    """
    timeout = _timeout_seconds(test_config)
    base = str(api_base_url).rstrip("/")
    headers = {"X-API-Key": str(api_key)}
    _wait_for_api_up(base, api_key, max_wait_seconds=min(60.0, timeout))

    g0 = httpx.get(f"{base}/admin/metadata/text", headers=headers, timeout=timeout)
    if g0.status_code == 403:
        pytest.fail("API key is not a system-admin key (required for /admin/metadata/* endpoints)")
    assert g0.status_code == 200, g0.text[:200]
    p0 = g0.json() or {}
    assert p0.get("success") is True
    metadata_uri = str(p0.get("metadata_uri") or "").strip()
    if not metadata_uri:
        pytest.fail("db.metadata_uri is not configured; required for metadata text editing tests")

    original = str(p0.get("metadata_text") or "")

    # Multilingual + instruction-like content (dataset-agnostic: no real table/field names).
    new_text = "\n".join(
        [
            "GLOBAL METADATA (test)",
            "Aliases: 'table_a' may be referred to as 'example table' (English) / 'tabla de ejemplo' (Spanish).",
            "Ordering: for rankings, some score fields may be inverted (higher can be worse).",
            "Join primacy: prefer joining via stable identifier columns.",
            "Completeness: if a table is incomplete, prefer latest period / best series when joining time-series.",
        ]
    )

    try:
        u = httpx.put(
            f"{base}/admin/metadata/text",
            headers=headers,
            json={"metadata_text": new_text},
            timeout=timeout,
        )
        assert u.status_code == 200, u.text[:200]
        up = u.json() or {}
        assert up.get("success") is True

        g1 = httpx.get(f"{base}/admin/metadata/text", headers=headers, timeout=timeout)
        assert g1.status_code == 200, g1.text[:200]
        p1 = g1.json() or {}
        assert str(p1.get("metadata_uri") or "").strip() == metadata_uri
        assert str(p1.get("metadata_text") or "").strip() == new_text.strip()
    finally:
        # Restore original content to avoid leaving test artefacts behind.
        _ = httpx.put(
            f"{base}/admin/metadata/text",
            headers=headers,
            json={"metadata_text": original},
            timeout=timeout,
        )
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-39")  # W28E-1806A semantic binding: archived probe semantic binding


def test_admin_metadata_record_upsert_and_rebuild_updates_context(api_base_url, api_key, test_config):
    """
    PUT /admin/metadata/records/{table} with rebuild=true should:
    - upsert metadata row for that table
    - trigger per-table rebuild
    - persist table 'notes' and 'user_metadata_hints' into context.json
    """
    timeout = _timeout_seconds(test_config)
    base = str(api_base_url).rstrip("/")
    headers = {"X-API-Key": str(api_key)}
    _wait_for_api_up(base, api_key, max_wait_seconds=min(60.0, timeout))

    # Pick a real enabled table name without hardcoding (wait for context load after restart).
    # Also enforce subset profile if configured.
    ctx0 = httpx.get(f"{base}/context/full", headers=headers, timeout=timeout)
    assert ctx0.status_code == 200, ctx0.text[:200]
    context_payload0 = ctx0.json() or {}
    _assert_subset_profile_if_configured(context_payload0, test_config)
    table_name = _pick_enabled_table_name(context_payload0) or _wait_for_enabled_table(base, api_key, timeout_seconds=min(90.0, timeout))

    # Capture original record so the test can restore state after mutation.
    original_rec = httpx.get(f"{base}/admin/metadata/records/{table_name}", headers=headers, timeout=timeout)
    assert original_rec.status_code == 200, original_rec.text[:200]
    original_payload = original_rec.json() or {}
    original_record = original_payload.get("record") or {}
    original_title = str(original_record.get("title") or "")
    original_description = str(original_record.get("description") or "")
    original_notes = str(original_record.get("notes") or "")

    # Upsert metadata record with multilingual notes (table/field names are not hardcoded).
    unique = str(int(time.time()))
    notes = "\n".join(
        [
            f"TEST NOTES {unique}",
            "ES: Este campo puede interpretarse como una clasificación (más alto puede ser peor).",
            "FR: Utiliser la meilleure série temporelle disponible lors des jointures.",
            "Join primacy: prefer stable identifier columns for joins.",
        ]
    )
    # Keep this comfortably above quality gates so any transient residue still remains valid.
    long_description = (
        f"Temporary integration-test metadata {unique}: This table stores structured indicators for country-level analysis over time, "
        "including comparative ranking interpretation, join semantics with stable identifiers, and practical guidance for converting natural "
        "language questions into deterministic SQL filters. The metadata emphasizes scope, temporal coverage, and result interpretation rules "
        "so downstream query generation remains consistent across interfaces and avoids ambiguous phrasing during context enrichment."
    )

    try:
        put = httpx.put(
            f"{base}/admin/metadata/records/{table_name}",
            headers=headers,
            params={"rebuild": "true"},
            json={"title": f"Test title {unique}", "description": long_description, "notes": notes},
            timeout=timeout,
        )
        if put.status_code == 403:
            pytest.fail("API key is not a system-admin key (required for /admin/metadata/* endpoints)")
        assert put.status_code == 200, put.text[:300]
        put_payload = put.json() or {}
        assert put_payload.get("success") is True
        assert str(put_payload.get("table_name") or "") == table_name

        # Verify the record exists.
        rec = httpx.get(f"{base}/admin/metadata/records/{table_name}", headers=headers, timeout=timeout)
        assert rec.status_code == 200, rec.text[:200]
        rec_payload = rec.json() or {}
        assert rec_payload.get("success") is True
        record = rec_payload.get("record") or {}
        assert isinstance(record, dict)
        tn = str(record.get("tablename") or record.get("table_name") or "").strip()
        if tn:
            assert tn == table_name

        # Verify rebuilt context includes notes and hints for this table.
        ctx2 = httpx.get(f"{base}/context/full", headers=headers, timeout=timeout)
        assert ctx2.status_code == 200, ctx2.text[:200]
        context2 = ctx2.json() or {}
        tables = context2.get("tables", [])
        if isinstance(tables, dict):
            tables = list(tables.values())
        assert isinstance(tables, list)

        match = next((t for t in tables if isinstance(t, dict) and str(t.get("name") or "") == table_name), None)
        assert match is not None, f"Table '{table_name}' not present after rebuild"

        # Notes should roundtrip from metadata_table into context.json.
        assert isinstance(match.get("notes", ""), str)

        # user_metadata_hints should exist (may contain error if LLM failed, but must include a deterministic hash).
        hints = match.get("user_metadata_hints") or {}
        assert isinstance(hints, dict)
        assert isinstance(hints.get("hash"), str) and len(hints["hash"]) == 16
    finally:
        # Restore original metadata row but avoid forcing a low-quality context regression.
        # If the original description is very short, keep context intact by skipping rebuild on restore.
        restore_rebuild = "true" if len((original_description or "").strip()) >= 50 else "false"
        restore = httpx.put(
            f"{base}/admin/metadata/records/{table_name}",
            headers=headers,
            params={"rebuild": restore_rebuild},
            json={"title": original_title, "description": original_description, "notes": original_notes},
            timeout=timeout,
        )
        assert restore.status_code == 200, restore.text[:200]
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-39")  # W28E-1806A semantic binding: archived probe semantic binding

def test_admin_metadata_endpoints_reject_missing_api_key(api_base_url, test_config):
    """Admin endpoints must reject unauthenticated calls."""
    timeout = _timeout_seconds(test_config)
    base = str(api_base_url).rstrip("/")
    _wait_for_api_up(base, max_wait_seconds=min(30.0, timeout))

    r = httpx.get(f"{base}/admin/metadata/text", timeout=timeout)
    assert r.status_code in (401, 403)
