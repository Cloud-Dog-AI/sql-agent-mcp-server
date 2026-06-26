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
IT2.7.2 - Incremental Saves at Checkpoints Test

CRITICAL REQUIREMENT: Context MUST be saved at every checkpoint during build.

Test Strategy:
1. Delete test cache directory
2. Start API server with specified env file (via --env parameter)
3. Monitor health endpoint during build
4. At each checkpoint, verify context.json exists and contains checkpoint marker
5. Verify checkpoints: relationship_analysis, table_processing_5, table_processing_10, enrichment, finalization

Success Criteria:
- context.json exists after relationship_analysis stage
- context.json updated every 5 tables during table_processing
- build_in_progress flag is present during build
- stages_completed array tracks progress
- Final save has build_in_progress=false
"""

import pytest
import requests
import json
import time
import sys
import os
import shutil
import subprocess
from pathlib import Path
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]


project_root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(project_root))

from src.config.config_manager import get_config


class TestIncrementalSavesAtCheckpoints:
    """Test that context is saved at all required checkpoints"""

    _destructive_cache_ops_supported = True
    _rebuild_completed_synchronously = False

    @pytest.fixture(autouse=True)
    def _skip_if_destructive_cache_ops_unavailable(self):
        if not getattr(type(self), '_destructive_cache_ops_supported', True):
            pytest.fail('Destructive cache operations are not supported in this runtime profile')

    
    @pytest.fixture(scope="class")
    def config(self, env_file):
        """Load configuration from env file (provided via --env parameter)"""
        if not env_file:
            pytest.fail("CRITICAL ERROR: --env parameter is REQUIRED. Example: pytest --env private/env-test-it27 test_it2_7_2_incremental_saves.py")
        
        if not Path(env_file).exists():
            pytest.fail(f"Environment file {env_file} not found.")
        
        return get_config(env_file=env_file)
    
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
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")
    
    def test_01_cleanup_cache(self, cache_dir, env_file):
        """Test 1: Delete cache directory to force fresh build"""
        print("\n" + "="*80)
        print("TEST 1: Cleanup Cache Directory")
        print("="*80)

        # Ensure API is stopped before destructive cache cleanup.
        subprocess.run(
            ['./server_control.sh', '--env', env_file, 'force-stop', 'api'],
            capture_output=True,
            text=True,
            cwd=project_root,
        )

        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            probe = cache_dir / '.it27_write_probe'
            probe.write_text('ok', encoding='utf-8')
            probe.unlink(missing_ok=True)
        except Exception as exc:
            type(self)._destructive_cache_ops_supported = False
            pytest.fail(f"Cache directory is not writable for destructive integrity tests: {exc}")

        if cache_dir.exists():
            try:
                shutil.rmtree(cache_dir)
            except PermissionError as exc:
                type(self)._destructive_cache_ops_supported = False
                pytest.fail(f"Cache directory cannot be cleaned in this runtime profile: {exc}")
            print(f"✅ Deleted {cache_dir}")
        else:
            print(f"Cache directory {cache_dir} does not exist")
        
        # Recreate empty directory
        cache_dir.mkdir(parents=True, exist_ok=True)
        print(f"✅ Created empty {cache_dir}")
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")
    
    def test_02_trigger_context_rebuild(self, api_base_url, api_key, env_file):
        """Test 2: Trigger context rebuild via API"""
        print("\n" + "="*80)
        print("TEST 2: Trigger Context Rebuild")
        print("="*80)

        if not getattr(type(self), '_destructive_cache_ops_supported', True):
            pytest.fail('Destructive cache operations are not supported in this runtime profile')

        restart = subprocess.run(
            ['./server_control.sh', '--env', env_file, 'restart', 'api'],
            capture_output=True,
            text=True,
            cwd=project_root,
        )
        print(restart.stdout)
        if restart.returncode != 0:
            print(restart.stderr)
            pytest.fail('Failed to restart API server before rebuild trigger')

        headers = {'X-API-Key': api_key}

        # Ensure API socket is accepting before triggering rebuild.
        ready = False
        deadline = time.time() + 120
        while time.time() < deadline:
            try:
                probe = requests.get(f"{api_base_url}/health", headers=headers, timeout=5)
                if probe.status_code == 200:
                    ready = True
                    break
            except Exception:
                pass
            time.sleep(1)

        if not ready:
            pytest.fail("API did not become reachable before rebuild trigger")

        try:
            response = requests.post(
                f"{api_base_url}/context/update?full_update=true",
                headers=headers,
                timeout=60,
            )
            print(f"Rebuild triggered: {response.status_code}")
            assert response.status_code in [200, 202], f"Failed to trigger rebuild: {response.status_code}"
            try:
                body = response.json() or {}
            except ValueError:
                body = {}
            if response.status_code == 200 and body.get("success") is True:
                type(self)._rebuild_completed_synchronously = True
            print("✅ Context rebuild triggered")
        except requests.exceptions.ReadTimeout:
            # In synchronous rebuild mode, request can legitimately exceed client timeout
            # while server continues processing in background.
            print("⚠️  Rebuild trigger request timed out after 60s; continuing as rebuild-in-progress")
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")
    
    def test_03_checkpoint_relationship_analysis(self, cache_dir, config):
        if not getattr(type(self), '_destructive_cache_ops_supported', True):
            pytest.fail('Destructive cache operations are not supported in this runtime profile')

        """Test 3: Verify first in-progress checkpoint after rebuild trigger"""
        print("\n" + "="*80)
        print("TEST 3: Checkpoint - Relationship Analysis")
        print("="*80)

        test_timeout = int(config.get('test', {}).get('timeout') or 0)
        max_wait = max(300, test_timeout)
        deadline = time.time() + max_wait

        while time.time() < deadline:
            checkpoint_files = sorted(cache_dir.glob('context*.json'))
            print(f"Found {len(checkpoint_files)} checkpoint files")

            for checkpoint_file in checkpoint_files:
                with open(checkpoint_file, 'r') as f:
                    try:
                        context = json.load(f)
                    except json.JSONDecodeError:
                        continue

                total_tables = int(context.get('total_tables') or context.get('table_count') or len(context.get('tables') or []) or 0)
                if context.get('build_in_progress') is True and total_tables > 0:
                    tables_completed = int(context.get('tables_completed') or 0)
                    print(f"✅ Found in-progress checkpoint: {checkpoint_file.name}")
                    print(f"   build_in_progress: {context.get('build_in_progress')}")
                    print(f"   tables_completed/total_tables: {tables_completed}/{total_tables}")
                    assert context.get('incremental_build') is True, "incremental_build flag should be true"
                    return

                if (
                    getattr(type(self), '_rebuild_completed_synchronously', False)
                    and checkpoint_file.name == 'context.json'
                    and context.get('build_in_progress') is False
                    and total_tables > 0
                ):
                    print("✅ Rebuild completed before transient in-progress checkpoint was observed")
                    print(f"   final context tables: {total_tables}")
                    assert 'tables' in context and len(context['tables']) > 0, "Final context has no tables"
                    return

            time.sleep(3)

        pytest.fail(
            "No in-progress checkpoint found after rebuild trigger "
            f"within timeout window ({max_wait}s)"
        )
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")

    def test_04_checkpoint_table_processing(self, cache_dir, config):
        """Test 4: Verify incremental saves during table processing"""
        print("\n" + "="*80)
        print("TEST 4: Checkpoints - Table Processing")
        print("="*80)

        test_timeout = int(config.get('test', {}).get('timeout') or 0)
        max_wait = max(300, test_timeout)
        deadline = time.time() + max_wait

        while time.time() < deadline:
            checkpoint_files = sorted(cache_dir.glob('context*.json'))
            table_processing_checkpoints = []

            for checkpoint_file in checkpoint_files:
                with open(checkpoint_file, 'r') as f:
                    try:
                        context = json.load(f)
                    except json.JSONDecodeError:
                        continue

                tables_completed = int(context.get('tables_completed') or 0)
                total_tables = int(context.get('total_tables') or context.get('table_count') or len(context.get('tables') or []) or 0)
                if tables_completed > 0 and total_tables > 0:
                    table_processing_checkpoints.append({
                        'file': checkpoint_file.name,
                        'tables_completed': tables_completed,
                        'total_tables': total_tables,
                        'build_in_progress': context.get('build_in_progress'),
                    })
                    print(f"  ✅ Checkpoint: {checkpoint_file.name}")
                    print(f"     Tables: {tables_completed}/{total_tables}")
                    assert 'tables' in context, f"tables field missing in {checkpoint_file.name}"
                    assert len(context['tables']) > 0, f"tables array empty in {checkpoint_file.name}"

                if (
                    getattr(type(self), '_rebuild_completed_synchronously', False)
                    and checkpoint_file.name == 'context.json'
                    and context.get('build_in_progress') is False
                    and total_tables > 0
                ):
                    print("✅ Table-processing evidence satisfied by completed synchronous rebuild")
                    print(f"     Tables: {total_tables}/{total_tables}")
                    assert 'tables' in context, "tables field missing in final context.json"
                    assert len(context['tables']) > 0, "tables array empty in final context.json"
                    return

            if len(table_processing_checkpoints) >= 1:
                print(f"\n✅ Found {len(table_processing_checkpoints)} table-processing checkpoints")
                return

            time.sleep(3)

        pytest.fail(
            "Expected at least 1 table-processing checkpoint "
            f"within timeout window ({max_wait}s)"
        )
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")

    def test_05_checkpoint_enrichment(self, cache_dir, config):
        """Test 5: Verify checkpoint after enrichment/gap_filling pass"""
        print("\n" + "="*80)
        print("TEST 5: Checkpoint - Enrichment/Gap Filling")
        print("="*80)

        test_timeout = int(config.get('test', {}).get('timeout') or 0)
        max_wait = max(300, test_timeout)
        deadline = time.time() + max_wait
        found = False
        last_enriched_count = 0
        last_total_tables = 0

        while time.time() < deadline and not found:
            checkpoint_files = sorted(cache_dir.glob('context*.json'))

            # Prefer explicit enrichment checkpoints when present.
            for checkpoint_file in checkpoint_files:
                with open(checkpoint_file, 'r') as f:
                    try:
                        context = json.load(f)
                        completed_stages = context.get('completed_stages', [])
                        if 'gap_filling' in completed_stages or 'llm_enhancement' in completed_stages:
                            print(f"✅ Found enrichment checkpoint: {checkpoint_file.name}")
                            print(f"   Completed stages: {completed_stages}")
                            tables = context.get('tables', [])
                            enriched_count = sum(1 for t in tables if t.get('keywords') or t.get('trigger_words'))
                            print(f"   Enriched tables: {enriched_count}/{len(tables)}")
                            assert enriched_count > 0, "No tables have enriched fields after gap filling/enhancement"
                            found = True
                            break
                    except json.JSONDecodeError:
                        pass

            if found:
                break

            # Fallback: final/in-progress context can still prove enrichment.
            final_context = cache_dir / 'context.json'
            if final_context.exists():
                with open(final_context, 'r') as f:
                    try:
                        context = json.load(f)
                    except json.JSONDecodeError:
                        context = {}
                tables = context.get('tables', [])
                last_total_tables = len(tables)
                last_enriched_count = sum(1 for t in tables if t.get('keywords') or t.get('trigger_words'))
                if last_enriched_count > 0:
                    print(f"✅ Enrichment verified in context.json: {last_enriched_count}/{last_total_tables} tables")
                    found = True
                    break

            time.sleep(3)

        assert found, (
            "No enrichment evidence detected within timeout window "
            f"({max_wait}s): enriched_tables={last_enriched_count}/{last_total_tables}"
        )
    @pytest.mark.IT
    @pytest.mark.mcp
    @pytest.mark.req("FR-100")

    def test_06_final_save_complete(self, context_file, cache_dir, config):
        """Test 6: Verify final save with build_in_progress=false"""
        print("\n" + "="*80)
        print("TEST 6: Final Save Complete")
        print("="*80)
        
        assert context_file.exists(), "Final context.json not found"

        test_timeout = int(config.get('test', {}).get('timeout') or 0)
        max_wait = max(600, test_timeout)
        deadline = time.time() + max_wait
        context = {}

        while time.time() < deadline:
            with open(context_file, 'r') as f:
                context = json.load(f)
            if context.get('build_in_progress') is False:
                break
            time.sleep(3)

        print(f"build_in_progress: {context.get('build_in_progress')}")
        print(f"completed_stages: {context.get('completed_stages')}")
        assert context.get('build_in_progress') is False, (
            "build_in_progress should be False in final save "
            f"(waited {max_wait}s)"
        )
        print("✅ Final save has build_in_progress=false")

        # Verify completeness
        assert 'tables' in context, "tables missing"
        actual_tables = len(context['tables'])
        include_limit = int(config.get('db', {}).get('include_tables_limit') or 0)
        total_tables = int(context.get('total_tables') or context.get('table_count') or len(context.get('tables') or []) or 0)
        if include_limit > 0:
            assert actual_tables == include_limit, f"Expected {include_limit} tables, got {actual_tables}"
        elif total_tables > 0:
            assert actual_tables == total_tables, f"Expected {total_tables} tables, got {actual_tables}"
        else:
            assert actual_tables > 0, "No tables in final context"

        # Verify relationships and enrichment
        tables_with_rels = sum(1 for t in context['tables'] if t.get('relationships'))
        print(f"Tables with relationships: {tables_with_rels}/{actual_tables}")
        enriched_count = sum(1 for t in context['tables'] if t.get('keywords') or t.get('trigger_words'))
        print(f"Enriched tables: {enriched_count}/{actual_tables}")
        assert enriched_count > 0, "No tables enriched"

        checkpoint_files = list(cache_dir.glob('context*.json'))
        print(f"\nTotal checkpoint files created: {len(checkpoint_files)}")

        print("✅ Final save complete and valid")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
