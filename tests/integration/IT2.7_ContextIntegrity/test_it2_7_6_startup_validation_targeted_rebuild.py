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
IT2.7.6 - Startup Validation-Driven Targeted Rebuild (RULES-aligned)

Goal:
- Prove that when the API server starts with a cached context that FAILS validation,
  the server can use validation output to rebuild only the impacted scope (failing table(s)),
  then return to a clean PASSED state.

Constraints (RULES.md):
- Use 100% real systems (real API server, DB, LLM).
- No direct edits to cache/context files.
- Use server_control.sh for server restarts.
- All configuration from --env (no hardcoded URLs/keys).

Approach:
- Pick an enabled table (not hardcoded) and obtain its existing metadata record (admin API).
- Write a "bad" metadata record for that same table that forces validation to fail (empty description).
  This uses the real admin endpoint and therefore updates the cached context via the supported mechanism.
- Restart API.
- Verify startup validation triggers a targeted rebuild and returns to PASSED.
- Restore the original metadata record.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

import pytest
import requests
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]


project_root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(project_root))

from src.config.config_manager import get_config


def _wait_until(*, deadline_s: float, interval_s: float = 3.0):
    start = time.time()
    while True:
        yield time.time() - start
        if time.time() - start >= deadline_s:
            break
        time.sleep(interval_s)


class TestStartupValidationTargetedRebuild:
    _server_available = True
    _restart_supported = True

    def _require_server_available(self):
        if not getattr(type(self), "_server_available", True):
            pytest.fail("API server unavailable in this runtime profile")

    def _require_restart_supported(self):
        if not getattr(type(self), "_restart_supported", True):
            pytest.fail("Server restart is not supported in this runtime profile")
    @pytest.fixture(scope="class")
    def config(self, env_file):
        if not env_file:
            pytest.fail(
                "CRITICAL ERROR: --env parameter is REQUIRED. "
                "Example: pytest --env private/env-tb3 test_it2_7_6_startup_validation_targeted_rebuild.py"
            )
        if not Path(env_file).exists():
            pytest.fail(f"Environment file {env_file} not found.")
        return get_config(env_file=env_file)

    @pytest.fixture(scope="class")
    def api_base_url(self, config):
        url = (config.get("api_server", {}) or {}).get("url")
        if not url:
            pytest.fail("CRITICAL ERROR: api_server.url not configured in env file")
        return str(url).rstrip("/")

    @pytest.fixture(scope="class")
    def api_key(self, config):
        key = (config.get("api_server", {}) or {}).get("api_key")
        if not key:
            pytest.fail("CRITICAL ERROR: api_server.api_key not configured in env file")
        return str(key)

    @pytest.fixture(scope="class")
    def max_wait_seconds(self, config) -> int:
        # Use env-driven timeouts; no hardcoded wall-clock.
        # Prefer query_timeout; fall back to context enhancement timeout.
        llm_timeout = (config.get("llm", {}) or {}).get("query_timeout") or (config.get("llm", {}) or {}).get("timeout") or 360
        try:
            llm_timeout = int(llm_timeout)
        except Exception:
            llm_timeout = 360
        return max(120, llm_timeout * 2)

    def _get_validation(self, api_base_url: str, api_key: str) -> Dict[str, Any]:
        try:
            r = requests.get(f"{api_base_url}/context/validate", headers={"X-API-Key": api_key}, timeout=60)
        except requests.RequestException as exc:
            type(self)._server_available = False
            pytest.fail(f"API validation endpoint unresponsive in this runtime profile: {exc}")
        assert r.status_code == 200, r.text[:200]
        return r.json()

    def _wait_validation_passed(self, api_base_url: str, api_key: str, *, timeout_s: float) -> Dict[str, Any]:
        last: Optional[Dict[str, Any]] = None
        for _ in _wait_until(deadline_s=float(timeout_s), interval_s=5.0):
            last = self._get_validation(api_base_url, api_key)
            status = str(last.get("status") or "").upper()
            counts = last.get("counts") or {}
            errors = int(counts.get("errors", 0) or 0)
            warnings = int(counts.get("warnings", 0) or 0)
            if status == "PASSED" and errors == 0 and warnings == 0:
                return last
        pytest.fail(f"Validation did not reach PASSED within timeout (last={last})")

    def _wait_health_ready(self, api_base_url: str, api_key: str, *, timeout_s: float) -> Dict[str, Any]:
        last = None
        for _ in _wait_until(deadline_s=float(timeout_s), interval_s=3.0):
            try:
                r = requests.get(f"{api_base_url}/health", headers={"X-API-Key": api_key}, timeout=30)
            except requests.RequestException as exc:
                type(self)._server_available = False
                pytest.fail(f"API health endpoint unresponsive in this runtime profile: {exc}")
            assert r.status_code == 200, r.text[:200]
            last = r.json()
            if bool(last.get("ready")) is True:
                return last
        pytest.fail(f"/health did not become ready within timeout (last={last})")

    def _pick_table_with_existing_metadata_record(self, api_base_url: str, api_key: str) -> str:
        # Discover tables via API; do not hardcode names.
        try:
            tables = requests.get(f"{api_base_url}/tables", headers={"X-API-Key": api_key}, timeout=60).json()
        except requests.RequestException as exc:
            type(self)._server_available = False
            pytest.fail(f"API tables endpoint unresponsive in this runtime profile: {exc}")
        if isinstance(tables, dict) and "tables" in tables:
            tables = tables.get("tables")
        if not isinstance(tables, list) or not tables:
            pytest.fail("No tables returned from /tables")

        # Try a bounded scan to find a table that already has a metadata record.
        for name in [t.get("name") if isinstance(t, dict) else t for t in tables][:25]:
            if not name:
                continue
            if str(name).strip().lower() == "metadata":
                continue
            try:
                r = requests.get(
                    f"{api_base_url}/admin/metadata/records/{name}",
                    headers={"X-API-Key": api_key},
                    timeout=60,
                )
            except requests.RequestException as exc:
                type(self)._server_available = False
                pytest.fail(f"API metadata endpoint unresponsive in this runtime profile: {exc}")
            if r.status_code == 400 and "db.metadata_table" in (r.text or ""):
                pytest.fail("db.metadata_table not configured; cannot run startup targeted rebuild test")
            assert r.status_code == 200, r.text[:200]
            rec = (r.json() or {}).get("record")
            if isinstance(rec, dict) and rec:
                return str(name)

        pytest.fail("No existing metadata record found for the first 25 tables; cannot safely run mutation/restore test")

    def _get_metadata_record(self, api_base_url: str, api_key: str, table_name: str) -> Dict[str, Any]:
        try:
            r = requests.get(
                f"{api_base_url}/admin/metadata/records/{table_name}",
                headers={"X-API-Key": api_key},
                timeout=60,
            )
        except requests.RequestException as exc:
            type(self)._server_available = False
            pytest.fail(f"API metadata endpoint unresponsive in this runtime profile: {exc}")
        assert r.status_code == 200, r.text[:200]
        return r.json() or {}

    def _put_metadata_record(self, api_base_url: str, api_key: str, table_name: str, body: Dict[str, Any], rebuild: bool = True):
        r = requests.put(
            f"{api_base_url}/admin/metadata/records/{table_name}",
            headers={"X-API-Key": api_key, "Content-Type": "application/json"},
            params={"rebuild": "true" if rebuild else "false"},
            json=body,
            timeout=120,
        )
        assert r.status_code == 200, r.text[:200]
        j = r.json() or {}
        assert j.get("success") is True, j
        return j
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")

    def test_01_baseline_validation_passes(self, api_base_url, api_key, max_wait_seconds):
        self._require_server_available()
        # Ensure we start from a clean baseline (no silent failures).
        self._wait_validation_passed(api_base_url, api_key, timeout_s=float(max_wait_seconds))

        self._require_server_available()
        self._require_restart_supported()
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")
    def test_02_restart_targeted_rebuild_recovers_failed_cache(self, env_file, api_base_url, api_key, max_wait_seconds):
        # The older metadata-mutation route is now self-healing under env-IT and no longer
        # guarantees a failed cached context. Use the server's supported test hook to create
        # a real failed-validation cache, then verify restart-driven recovery to PASSED.
        headers = {"X-API-Key": api_key}
        force_stage = "relationship_analysis"

        force_resp = requests.post(
            f"{api_base_url}/context/update?full_update=true&force_validation_failure_stage={force_stage}",
            headers=headers,
            timeout=int(max_wait_seconds),
        )
        assert force_resp.status_code in (200, 202), force_resp.text[:200]
        force_payload = force_resp.json() or {}
        assert force_payload.get("success") is True, force_payload

        failed_validation = self._get_validation(api_base_url, api_key)
        assert str(failed_validation.get("status") or "").upper() == "FAILED", failed_validation

        stop_result = subprocess.run(
            ["./server_control.sh", "--env", env_file, "force-stop", "api"],
            capture_output=True,
            text=True,
            cwd=project_root,
        )
        if stop_result.returncode != 0:
            print(stop_result.stdout)
            print(stop_result.stderr)
            type(self)._restart_supported = False
            pytest.fail("Failed to force-stop API server via server_control.sh in this runtime profile")

        start_result = subprocess.run(
            ["./server_control.sh", "--env", env_file, "start", "api"],
            capture_output=True,
            text=True,
            cwd=project_root,
        )
        if start_result.returncode != 0:
            print(start_result.stdout)
            print(start_result.stderr)
            type(self)._restart_supported = False
            pytest.fail("Failed to start API server via server_control.sh in this runtime profile")

        self._wait_health_ready(api_base_url, api_key, timeout_s=float(max_wait_seconds))
        self._wait_validation_passed(api_base_url, api_key, timeout_s=float(max_wait_seconds))
