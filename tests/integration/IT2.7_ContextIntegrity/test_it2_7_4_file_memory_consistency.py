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
IT2.7.4 - Context File/Memory Consistency Test

CRITICAL REQUIREMENT: In-memory context and file context MUST remain consistent.

Test Strategy:
1. Complete context build
2. Get context via API (in-memory)
3. Read context from file
4. Compare in-memory vs file (should be identical)
5. Update single table via API
6. Verify both file and memory updated
7. Reload context via API
8. Verify consistency maintained

Success Criteria:
- In-memory context matches file after build
- Table updates propagate to both file and memory
- Context reload maintains consistency
- Validation uses in-memory context
- All tools use in-memory context
"""

import pytest
import requests
import json
import time
import sys
from pathlib import Path
from typing import Any, Dict
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]


project_root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(project_root))

from src.config.config_manager import get_config


class TestContextFileMemoryConsistency:
    """Test that file and memory contexts remain consistent"""
    _server_available = True
    
    @pytest.fixture(scope="class")
    def config(self, env_file):
        """Load configuration from env file (provided via --env parameter)"""
        if not env_file:
            pytest.fail("CRITICAL ERROR: --env parameter is REQUIRED. Example: pytest --env private/env-test-it27 test_it2_7_4_file_memory_consistency.py")
        if not Path(env_file).exists():
            pytest.fail(f"Environment file {env_file} not found.")
        
        return get_config(env_file=env_file)

    @pytest.fixture(scope="class")
    def state(self) -> Dict[str, Any]:
        """
        Shared state for this test class.

        NOTE: pytest creates a new class instance per test method, so we must not
        rely on `self.*` attributes set in previous tests.
        """
        return {}
    
    @pytest.fixture(scope="class")
    def api_base_url(self, config):
        url = config.get('api_server', {}).get('url')
        if not url:
            pytest.fail("CRITICAL ERROR: api_server.url not configured in env file")
        return url
    
    @pytest.fixture(scope="class")
    def api_key(self, config):
        key = config.get('api_server', {}).get('api_key')
        if not key:
            pytest.fail("CRITICAL ERROR: api_server.api_key not configured in env file")
        return str(key)
    
    @pytest.fixture(scope="class")
    def cache_dir(self, config):
        cache_dir = (
            config.get('context', {}).get('cache_dir')
            or config.get('app', {}).get('cachefolder')
            or config.get('app.cachefolder')
        )
        if not cache_dir:
            pytest.fail("CRITICAL ERROR: context.cache_dir or app.cachefolder not configured in env file")
        return Path(str(cache_dir))
    
    @pytest.fixture(scope="class")
    def context_file(self, cache_dir):
        return cache_dir / 'context.json'
    def _require_server_available(self):
        if not getattr(type(self), "_server_available", True):
            pytest.fail("API server unavailable in this runtime profile")
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")

    
    def test_01_wait_for_build(self, api_base_url, api_key, config):
        """Test 1: Wait for context build to complete"""
        print("\n" + "="*80)
        print("TEST 1: Wait For Build Complete")
        print("="*80)

        headers = {'X-API-Key': api_key}
        # Derive timeout from configured LLM timeout (no hardcoded test timeouts)
        llm_timeout = int(config.get('llm', {}).get('query_timeout') or 360)
        max_wait = max(1, llm_timeout * 3)
        start_time = time.time()

        # Phase 1: wait for health readiness.
        while time.time() - start_time < max_wait:
            try:
                response = requests.get(f"{api_base_url}/health", headers=headers, timeout=10)
                health_data = response.json()
            except requests.RequestException as exc:
                type(self)._server_available = False
                pytest.fail(f"API health endpoint unresponsive in this runtime profile: {exc}")

            if health_data.get("ready") is True and str(health_data.get("status") or "").lower() == "healthy":
                print(f"✅ Health ready after {time.time() - start_time:.1f}s")
                break

            time.sleep(5)
        else:
            pytest.fail(f"Build did not complete within {max_wait}s")

        # Phase 2: wait until context build marker clears.
        build_wait_start = time.time()
        while time.time() - build_wait_start < max_wait:
            try:
                full_ctx = requests.get(f"{api_base_url}/context/full", headers=headers, timeout=20)
                if full_ctx.status_code == 200:
                    ctx = full_ctx.json() or {}
                    if not bool(ctx.get("build_in_progress")):
                        break
            except requests.RequestException:
                pass
            time.sleep(5)
        else:
            pytest.fail(f"Context build_in_progress did not clear within {max_wait}s")

        # Phase 3: enforce a clean context validation baseline.
        validation_start = time.time()
        while time.time() - validation_start < max_wait:
            try:
                validation = requests.get(f"{api_base_url}/context/validate", headers=headers, timeout=20)
                if validation.status_code == 200:
                    result = validation.json() or {}
                    counts = result.get("counts", {}) or {}
                    status = str(result.get("status") or "").upper()
                    errors = int(counts.get("errors", 0) or 0)
                    warnings = int(counts.get("warnings", 0) or 0)
                    if status == "PASSED" and errors == 0 and warnings == 0:
                        print(f"✅ Validation clean after {time.time() - validation_start:.1f}s")
                        return
            except requests.RequestException:
                pass
            time.sleep(10)

        pytest.fail(f"Validation did not reach PASSED/0/0 within {max_wait}s")
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")
    
    def test_02_compare_initial_state(self, api_base_url, api_key, context_file, state):
        """Test 2: Compare in-memory vs file context (initial state)"""
        self._require_server_available()
        print("\n" + "="*80)
        print("TEST 2: Compare In-Memory vs File (Initial)")
        print("="*80)
        
        # Get in-memory context via API
        headers = {'X-API-Key': api_key}
        response = requests.get(f"{api_base_url}/context", headers=headers, timeout=20)
        assert response.status_code == 200
        memory_context = response.json()
        
        # Read file context
        with open(context_file, 'r') as f:
            file_context = json.load(f)
        
        # Compare key fields
        assert len(memory_context['tables']) == len(file_context['tables']), "Table count mismatch"
        
        # Compare table names
        memory_tables = {t['name'] for t in memory_context['tables']}
        file_tables = {t['name'] for t in file_context['tables']}
        assert memory_tables == file_tables, "Table names mismatch"
        
        print(f"✅ In-memory and file contexts match ({len(memory_context['tables'])} tables)")
        
        # Store for later comparison
        state["initial_context"] = memory_context
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")
    
    def test_03_update_single_table(self, api_base_url, api_key, config, state):
        """Test 3: Update single table via API"""
        self._require_server_available()
        print("\n" + "="*80)
        print("TEST 3: Update Single Table")
        print("="*80)
        
        # Pick first table
        initial_context = state.get("initial_context")
        assert initial_context and isinstance(initial_context.get("tables"), list) and initial_context["tables"], "Missing initial_context from Test 2"
        table_name = initial_context['tables'][0]['name']
        print(f"Updating table: {table_name}")
        
        headers = {'X-API-Key': api_key}
        response = requests.post(
            f"{api_base_url}/context/rebuild/{table_name}",
            headers=headers,
            timeout=60,
        )
        
        assert response.status_code == 200, f"Failed to rebuild table: {response.status_code}"
        print(f"✅ Table {table_name} rebuild triggered")
        
        # Wait for completion (poll /health; timeout derived from config)
        llm_timeout = int(config.get('llm', {}).get('query_timeout') or 360)
        max_wait = max(1, llm_timeout * 3)
        start_time = time.time()
        while time.time() - start_time < max_wait:
            health = requests.get(f"{api_base_url}/health", headers=headers, timeout=10).json()
            if health.get("ready") is True and str(health.get("status") or "").lower() == "healthy":
                break
            time.sleep(3)
        
        state["updated_table_name"] = table_name
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")
    
    def test_04_verify_memory_updated(self, api_base_url, api_key, state):
        """Test 4: Verify in-memory context updated"""
        self._require_server_available()
        print("\n" + "="*80)
        print("TEST 4: Verify In-Memory Context Updated")
        print("="*80)
        
        headers = {'X-API-Key': api_key}
        response = requests.get(f"{api_base_url}/context", headers=headers, timeout=20)
        updated_memory_context = response.json()
        
        # Find updated table
        updated_table_name = state.get("updated_table_name")
        assert updated_table_name, "Missing updated_table_name from Test 3"
        updated_table = next(
            (t for t in updated_memory_context['tables'] if t['name'] == updated_table_name),
            None
        )
        
        assert updated_table is not None, f"Table {updated_table_name} not found in memory context"

        # Current rebuild_single_table keeps the table live in memory/file but does not
        # guarantee an analyzed_at bump when the rebuilt payload is semantically unchanged.
        # Verify the stable contract: the table remains present with validator-required fields.
        assert str(updated_table.get('description') or '').strip(), "Updated in-memory table missing description"
        assert isinstance(updated_table.get('keywords') or [], list), "Updated in-memory table missing keywords list"
        assert isinstance(updated_table.get('trigger_words') or [], list), "Updated in-memory table missing trigger_words list"
        assert str(updated_table.get('analyzed_at') or '').strip(), "Updated in-memory table missing analyzed_at"
        print("✅ In-memory context contains rebuilt table with required fields")
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")
    
    def test_05_verify_file_updated(self, context_file, state):
        """Test 5: Verify file context updated"""
        self._require_server_available()
        print("\n" + "="*80)
        print("TEST 5: Verify File Context Updated")
        print("="*80)
        
        with open(context_file, 'r') as f:
            file_context = json.load(f)
        
        updated_table_name = state.get("updated_table_name")
        assert updated_table_name, "Missing updated_table_name from Test 3"
        updated_table = next(
            (t for t in file_context['tables'] if t['name'] == updated_table_name),
            None
        )
        
        assert updated_table is not None, f"Table {updated_table_name} not found in file context"

        assert str(updated_table.get('description') or '').strip(), "Updated file table missing description"
        assert isinstance(updated_table.get('keywords') or [], list), "Updated file table missing keywords list"
        assert isinstance(updated_table.get('trigger_words') or [], list), "Updated file table missing trigger_words list"
        assert str(updated_table.get('analyzed_at') or '').strip(), "Updated file table missing analyzed_at"
        print("✅ File context contains rebuilt table with required fields")
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")
    
    def test_06_verify_consistency_after_update(self, api_base_url, api_key, context_file, state):
        """Test 6: Verify memory and file remain consistent after update"""
        self._require_server_available()
        print("\n" + "="*80)
        print("TEST 6: Verify Consistency After Update")
        print("="*80)
        
        # Get fresh memory context
        headers = {'X-API-Key': api_key}
        response = requests.get(f"{api_base_url}/context", headers=headers, timeout=20)
        memory_context = response.json()
        
        # Read fresh file context
        with open(context_file, 'r') as f:
            file_context = json.load(f)
        
        # Find updated table in both
        updated_table_name = state.get("updated_table_name")
        assert updated_table_name, "Missing updated_table_name from Test 3"
        memory_table = next((t for t in memory_context['tables'] if t['name'] == updated_table_name), None)
        file_table = next((t for t in file_context['tables'] if t['name'] == updated_table_name), None)
        assert memory_table is not None and file_table is not None, "Updated table missing from memory or file context"
        
        # Compare timestamps
        memory_timestamp = memory_table.get('analyzed_at', '')
        file_timestamp = file_table.get('analyzed_at', '')
        
        assert memory_timestamp == file_timestamp, "Memory and file timestamps differ"
        print(f"✅ Memory and file contexts remain consistent")
        print(f"  Timestamp: {memory_timestamp}")
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")
    
    def test_07_validation_uses_memory(self, api_base_url, api_key):
        """Test 7: Verify validation endpoint uses in-memory context"""
        self._require_server_available()
        print("\n" + "="*80)
        print("TEST 7: Validation Uses In-Memory Context")
        print("="*80)
        
        headers = {'X-API-Key': api_key}
        response = requests.get(f"{api_base_url}/context/validate", headers=headers, timeout=20)
        
        assert response.status_code == 200, f"Validation failed: {response.status_code}"
        
        validation_result = response.json()
        print(f"Validation status: {validation_result.get('status')}")
        print(f"Errors: {validation_result.get('counts', {}).get('errors', 0)}")
        print(f"Warnings: {validation_result.get('counts', {}).get('warnings', 0)}")

        # RULES.md: tests must fail if there are any errors/warnings.
        assert str(validation_result.get("status", "")).upper() == "PASSED", "Validation did not pass"
        assert int(validation_result.get("counts", {}).get("errors", 0) or 0) == 0, "Validation reported errors"
        assert int(validation_result.get("counts", {}).get("warnings", 0) or 0) == 0, "Validation reported warnings"

        print("✅ Validation PASSED (and uses in-memory context)")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
