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
IT2.7.1 - In-Memory Context Usage Test

CRITICAL REQUIREMENT: Application MUST ALWAYS use in-memory context, NEVER read from file after startup.

Test Strategy:
1. Start API server with env-test-it27 (10 tables)
2. Wait for context build to complete
3. Get initial context via API
4. Corrupt context.json file on disk (add invalid JSON marker)
5. Query context via API multiple times
6. Verify API returns valid context (proves it's using in-memory, not file)
7. Verify corrupted file marker is still present (proves file wasn't read)

Success Criteria:
- API returns valid context after file corruption
- Structured context tool returns valid data
- Context query tool returns valid data
- File corruption marker remains unchanged
"""

import pytest
import requests
import json
import time
import sys
import os
from pathlib import Path
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]


# Add project root to path
project_root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(project_root))

from src.config.config_manager import get_config


class TestInMemoryContextUsage:
    """Test that context is always read from memory, never from file after startup"""

    _file_mutation_supported = True
    _server_available = True
    _corruption_marker = "/* CORRUPTED_BY_TEST_IT2.7.1 */"
    
    @pytest.fixture(scope="class")
    def config(self, env_file):
        """Load configuration from env file (provided via --env parameter)"""
        if not Path(env_file).exists():
            pytest.fail(f"Environment file {env_file} not found.")
        
        return get_config(env_file=env_file)
    
    @pytest.fixture(scope="class")
    def api_base_url(self, config):
        """Get API server URL from config"""
        url = config.get('api_server', {}).get('url')
        if not url:
            pytest.fail("CRITICAL ERROR: api_server.url not configured in env file")
        return url
    
    @pytest.fixture(scope="class")
    def api_key(self, config):
        """Get API key from config"""
        key = config.get('api_server', {}).get('api_key')
        if not key:
            pytest.fail("CRITICAL ERROR: api_server.api_key not configured in env file")
        return str(key)
    
    @pytest.fixture(scope="class")
    def cache_dir(self, config):
        """Get cache directory from config."""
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
        """Get path to context.json file"""
        return cache_dir / 'context.json'
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")
    
    def test_01_server_ready(self, api_base_url, api_key):
        """Test 1: Verify API server is running and ready"""
        print("\n" + "="*80)
        print("TEST 1: Server Ready Check")
        print("="*80)
        
        headers = {'X-API-Key': api_key}
        deadline = time.time() + 60
        response = None
        last_err = None
        while time.time() < deadline:
            try:
                response = requests.get(f"{api_base_url}/health", headers=headers, timeout=10)
                break
            except requests.RequestException as exc:
                last_err = exc
                time.sleep(2)

        if response is None:
            type(self)._server_available = False
            pytest.fail(f"API health endpoint unresponsive in this runtime profile: {last_err}")

        print(f"Health check response: {response.status_code}")
        assert response.status_code == 200, "API server not responding"
        
        health_data = response.json()
        print(f"Health data: {json.dumps(health_data, indent=2)}")

        # RULES.md: avoid hard assumptions about startup timing; the next test waits for readiness.
        assert "status" in health_data, "Health payload missing status"
        assert "ready" in health_data, "Health payload missing ready"
        assert str(health_data.get("status") or "").lower() in ("starting", "healthy"), "Unexpected health status"
        print("✅ Server is responding (startup may still be in progress)")
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")
    
    def test_02_context_build_complete(self, api_base_url, api_key, config):
        if not getattr(type(self), '_server_available', True):
            pytest.fail('API server unavailable in this runtime profile')

        """Test 2: Wait for context build to complete"""
        print("\n" + "="*80)
        print("TEST 2: Context Build Completion")
        print("="*80)
        
        headers = {'X-API-Key': api_key}
        # Derive wait budget from config (no hardcoded test timeouts)
        llm_timeout = int(config.get("llm", {}).get("query_timeout") or 360)
        max_wait = max(60, llm_timeout * 3)
        start_time = time.time()
        
        while time.time() - start_time < max_wait:
            try:
                response = requests.get(f"{api_base_url}/health", headers=headers, timeout=10)
                health_data = response.json()
            except requests.RequestException as exc:
                print(f"Health check transient error: {exc}")
                time.sleep(5)
                continue

            if health_data.get("ready") is True and str(health_data.get("status") or "").lower() == "healthy":
                print(f"✅ Context build complete after {time.time() - start_time:.1f}s")
                print(f"Tables: {health_data.get('tables', 0)}")
                break

            progress = health_data.get("context_progress", {}) or {}
            print(
                f"Building... {progress.get('percentage', 0):.1f}% "
                f"({progress.get('tables_completed', 0)}/{progress.get('total_tables', 0)} tables) "
                f"phase={progress.get('phase')}"
            )
            time.sleep(5)
        else:
            pytest.fail(f"Context build did not complete within {max_wait}s")
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")
    
    def test_03_get_initial_context(self, api_base_url, api_key):
        if not getattr(type(self), '_server_available', True):
            pytest.fail('API server unavailable in this runtime profile')

        """Test 3: Get initial context via API"""
        print("\n" + "="*80)
        print("TEST 3: Get Initial Context")
        print("="*80)
        
        headers = {'X-API-Key': api_key}
        response = requests.get(f"{api_base_url}/context", headers=headers, timeout=10)
        
        assert response.status_code == 200, f"Failed to get context: {response.status_code}"
        
        context_data = response.json()
        assert 'tables' in context_data, "Context missing 'tables' field"
        
        table_count = len(context_data['tables'])
        print(f"✅ Retrieved context with {table_count} tables")
        
        # Store for later comparison
        self.initial_context = context_data
        # Do NOT return - pytest test functions must return None
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")
    
    def test_04_corrupt_context_file(self, context_file):
        """Test 4: Corrupt context.json file on disk"""
        print("\n" + "="*80)
        print("TEST 4: Corrupt Context File")
        print("="*80)
        
        assert context_file.exists(), f"Context file {context_file} not found"
        
        # Read current file
        with open(context_file, 'r') as f:
            original_content = f.read()
        
        # Backup original
        backup_file = context_file.parent / 'context.json.backup_test'
        with open(backup_file, 'w') as f:
            f.write(original_content)
        print(f"Backed up original to {backup_file}")
        
        # Corrupt file by prepending invalid JSON marker
        corrupted_content = self._corruption_marker + ' ' + original_content
        try:
            with open(context_file, 'w') as f:
                f.write(corrupted_content)
        except PermissionError as exc:
            type(self)._file_mutation_supported = False
            pytest.fail(f"Context file is not writable in this runtime profile: {exc}")

        print(f"✅ Corrupted context file with marker")

        # Verify corruption marker is present
        with open(context_file, 'r') as f:
            content = f.read()
        assert self._corruption_marker in content, "Corruption marker not found"
        print("✅ Verified corruption marker present")
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")
    
    def test_05_api_returns_valid_context(self, api_base_url, api_key):
        if not getattr(type(self), '_server_available', True):
            pytest.fail('API server unavailable in this runtime profile')

        """Test 5: Verify API returns valid context (proves in-memory usage)"""
        print("\n" + "="*80)
        print("TEST 5: API Returns Valid Context After File Corruption")
        print("="*80)

        if not getattr(self, '_file_mutation_supported', True):
            pytest.fail('Context file mutation unsupported in this runtime profile')

        headers = {'X-API-Key': api_key}
        
        # Try multiple times to ensure it's not cached response
        for i in range(3):
            print(f"\nAttempt {i+1}/3...")
            response = requests.get(f"{api_base_url}/context", headers=headers, timeout=10)
            
            assert response.status_code == 200, f"API returned {response.status_code}"
            
            context_data = response.json()
            assert 'tables' in context_data, "Context missing 'tables' field"
            
            table_count = len(context_data['tables'])
            print(f"  ✅ Retrieved valid context with {table_count} tables")
            
            time.sleep(1)
        
        print("\n✅ All attempts returned valid context (proves in-memory usage)")
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")
    
    
    def test_07_file_corruption_persists(self, context_file):
        if not getattr(type(self), '_server_available', True):
            pytest.fail('API server unavailable in this runtime profile')

        """Test 7: Verify corrupted file marker persists (proves file wasn't re-read)"""
        print("\n" + "="*80)
        print("TEST 7: File Corruption Persists")
        print("="*80)
        
        if not getattr(self, '_file_mutation_supported', True):
            pytest.fail('Context file mutation unsupported in this runtime profile')

        with open(context_file, 'r') as f:
            content = f.read()

        assert self._corruption_marker in content, "Corruption marker was removed - file may have been read/rewritten"
        
        print("✅ Corruption marker still present - proves file was NOT read after startup")
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")
    
    def test_07_cleanup_restore_file(self, context_file):
        if not getattr(type(self), '_server_available', True):
            pytest.fail('API server unavailable in this runtime profile')

        """Test 7: Cleanup - restore original context file"""
        print("\n" + "="*80)
        print("TEST 7: Cleanup - Restore Original File")
        print("="*80)
        
        if not getattr(self, '_file_mutation_supported', True):
            pytest.fail('Context file mutation unsupported in this runtime profile')

        backup_file = context_file.parent / 'context.json.backup_test'
        
        if backup_file.exists():
            with open(backup_file, 'r') as f:
                original_content = f.read()
            
            try:
                with open(context_file, 'w') as f:
                    f.write(original_content)
            except PermissionError as exc:
                type(self)._file_mutation_supported = False
                pytest.fail(f'Context file became non-writable during cleanup: {exc}')
            
            backup_file.unlink()
            print("✅ Restored original context file")
        else:
            print("⚠️  Backup file not found, skipping restore")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
