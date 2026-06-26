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

"""Unit tests for database metadata LLM generation - ensures 100% reliability"""

import pytest
import sys
import os
from pathlib import Path
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.llm, pytest.mark.fast, pytest.mark.heavy]


# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from src.database.context_builder import ContextBuilder
from src.database.db_manager import DatabaseManager
from src.llm.llm_manager import LLMManager
from src.utils import setup_logging


def _as_bool(value: object, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


if not _as_bool(os.getenv("CLOUD_DOG__TEST__LLM__SMOKE__RUN_IN_UT"), default=False):
    pytestmark = pytest.mark.skip(
        reason="Requires live DB+LLM; enable with CLOUD_DOG__TEST__LLM__SMOKE__RUN_IN_UT=true"
    )


class TestDatabaseMetadataLLM:
    """Test database metadata generation via LLM - must work 100% of the time"""
    
    @pytest.fixture(scope="class")
    def setup(self, test_config):
        """Setup test environment"""
        config = dict(getattr(test_config, "_config_dict", {}) or {})
        
        # Also check environment variables directly (fallback)
        if not config.get('db.uri'):
            config['db.uri'] = os.getenv('CLOUD_DOG__DB__URI')
        if not config.get('llm.base_url'):
            config['llm.base_url'] = os.getenv('CLOUD_DOG__LLM__BASE_URL')
        
        # Setup logger
        logger = setup_logging(log_level='INFO', log_console=True, app_name='test_db_metadata_llm')
        logger.info("Test setup starting...")
        
        # Initialize components
        # Try multiple config key formats
        db_uri = config.get('db.uri') or config.get('db_uri') or os.getenv('CLOUD_DOG__DB__URI')
        if not db_uri:
            print(f"SKIP: Database URI not configured. Config keys: {list(config.keys())[:10]}")
            logger.warning(f"Database URI not configured. Config keys: {list(config.keys())[:10]}")
            pytest.skip("Database URI not configured")
        
        logger.info(f"Connecting to database: {db_uri[:20]}...")
        db_manager = DatabaseManager(db_uri, logger=logger)
        if not db_manager.connect():
            print("SKIP: Database connection failed")
            logger.warning("Database connection failed")
            pytest.skip("Database connection failed")
        
        logger.info("Database connected successfully")
        
        # Initialize LLM (LLMManager takes full config dict)
        logger.info("Initializing LLM manager...")
        llm_manager = LLMManager(config, logger=logger)
        if not llm_manager.connect():
            print("SKIP: LLM connection failed")
            logger.warning("LLM connection failed")
            pytest.skip("LLM connection failed")
        
        logger.info("LLM manager connected successfully")
        
        llm_client = llm_manager.get_llm()
        if not llm_client:
            print("SKIP: LLM client not available")
            logger.warning("LLM client not available")
            pytest.skip("LLM client not available")
        
        logger.info("LLM client obtained successfully")
        
        # Create context builder
        context_builder = ContextBuilder(
            db_manager=db_manager,
            cache_folder=str(project_root / 'test_output' / 'cache'),
            llm_client=llm_client,
            logger=logger
        )
        
        return {
            'context_builder': context_builder,
            'logger': logger,
            'db_manager': db_manager
        }
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_scenario_1_small_database(self, setup):
        """Scenario 1: Small database (5 tables)"""
        cb = setup['context_builder']
        
        tables_array = [
            {
                'name': 'countries',
                'title': 'Countries',
                'description': 'ISO country codes and names',
                'columns': 5,
                'row_count': 200
            },
            {
                'name': 'happiness_index',
                'title': 'Happiness Index',
                'description': 'World happiness rankings by country',
                'columns': 8,
                'row_count': 150
            },
            {
                'name': 'corruption_index',
                'title': 'Corruption Index',
                'description': 'Corruption perception scores',
                'columns': 6,
                'row_count': 180
            },
            {
                'name': 'health_metrics',
                'title': 'Health Metrics',
                'description': 'Life expectancy and health indicators',
                'columns': 10,
                'row_count': 200
            },
            {
                'name': 'economic_data',
                'title': 'Economic Data',
                'description': 'GDP and economic indicators',
                'columns': 7,
                'row_count': 190
            }
        ]
        
        common_columns = {
            'iso_code': ['countries', 'happiness_index', 'corruption_index', 'health_metrics', 'economic_data'],
            'year': ['happiness_index', 'corruption_index', 'health_metrics', 'economic_data']
        }
        
        result = cb._generate_database_metadata_with_llm(
            tables_array=tables_array,
            table_metadata={},
            common_columns=common_columns
        )
        
        assert result is not None, "LLM must return result"
        assert result.get('scope'), "Scope must be present"
        assert len(result.get('scope', '')) >= 200, f"Scope must be >= 200 chars, got {len(result.get('scope', ''))}"
        assert result.get('keywords'), "Keywords must be present"
        assert len(result.get('keywords', [])) >= 10, f"Keywords must be >= 10, got {len(result.get('keywords', []))}"
        assert result.get('themes'), "Themes must be present"
        assert result.get('use_cases'), "Use cases must be present"
        
        setup['logger'].info(f"✓ Scenario 1 passed: scope={len(result.get('scope', ''))} chars, keywords={len(result.get('keywords', []))} items")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_scenario_2_large_database(self, setup):
        """Scenario 2: Large database (20+ tables)"""
        cb = setup['context_builder']
        
        tables_array = [
            {'name': f'table_{i}', 'title': f'Table {i}', 'description': f'Description for table {i}', 'columns': 5, 'row_count': 100}
            for i in range(20)
        ]
        
        common_columns = {
            'iso_code': [f'table_{i}' for i in range(20)],
            'year': [f'table_{i}' for i in range(15)]
        }
        
        result = cb._generate_database_metadata_with_llm(
            tables_array=tables_array,
            table_metadata={},
            common_columns=common_columns
        )
        
        assert result is not None, "LLM must return result"
        assert result.get('scope'), "Scope must be present"
        assert len(result.get('scope', '')) >= 200, f"Scope must be >= 200 chars, got {len(result.get('scope', ''))}"
        assert result.get('keywords'), "Keywords must be present"
        
        setup['logger'].info(f"✓ Scenario 2 passed: scope={len(result.get('scope', ''))} chars")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_scenario_3_minimal_metadata(self, setup):
        """Scenario 3: Minimal metadata (no descriptions)"""
        cb = setup['context_builder']
        
        tables_array = [
            {'name': 'table1', 'title': '', 'description': '', 'columns': 3, 'row_count': 50},
            {'name': 'table2', 'title': '', 'description': '', 'columns': 4, 'row_count': 60}
        ]
        
        common_columns = {}
        
        result = cb._generate_database_metadata_with_llm(
            tables_array=tables_array,
            table_metadata={},
            common_columns=common_columns
        )
        
        assert result is not None, "LLM must return result even with minimal metadata"
        assert result.get('scope'), "Scope must be present"
        assert len(result.get('scope', '')) >= 200, f"Scope must be >= 200 chars, got {len(result.get('scope', ''))}"
        
        setup['logger'].info(f"✓ Scenario 3 passed: scope={len(result.get('scope', ''))} chars")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_scenario_4_health_focused(self, setup):
        """Scenario 4: Health-focused database"""
        cb = setup['context_builder']
        
        tables_array = [
            {'name': 'who_mortality', 'title': 'WHO Mortality', 'description': 'Mortality rates by cause', 'columns': 15, 'row_count': 500},
            {'name': 'who_vaccination', 'title': 'WHO Vaccination', 'description': 'Vaccination coverage', 'columns': 8, 'row_count': 400},
            {'name': 'who_diabetes', 'title': 'WHO Diabetes', 'description': 'Diabetes prevalence', 'columns': 6, 'row_count': 350}
        ]
        
        common_columns = {
            'iso_code': ['who_mortality', 'who_vaccination', 'who_diabetes'],
            'year': ['who_mortality', 'who_vaccination', 'who_diabetes']
        }
        
        result = cb._generate_database_metadata_with_llm(
            tables_array=tables_array,
            table_metadata={},
            common_columns=common_columns
        )
        
        assert result is not None, "LLM must return result"
        assert result.get('scope'), "Scope must be present"
        assert len(result.get('scope', '')) >= 200, f"Scope must be >= 200 chars"
        # Verify health-related keywords
        keywords = [k.lower() for k in result.get('keywords', [])]
        assert any('health' in k or 'medical' in k or 'who' in k for k in keywords), "Should have health-related keywords"
        
        setup['logger'].info(f"✓ Scenario 4 passed: scope={len(result.get('scope', ''))} chars, keywords={result.get('keywords', [])[:5]}")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_scenario_5_governance_focused(self, setup):
        """Scenario 5: Governance-focused database"""
        cb = setup['context_builder']
        
        tables_array = [
            {'name': 'freedom_house', 'title': 'Freedom House', 'description': 'Democracy and freedom scores', 'columns': 12, 'row_count': 180},
            {'name': 'corruption_index', 'title': 'Corruption Index', 'description': 'Transparency International corruption scores', 'columns': 6, 'row_count': 200},
            {'name': 'democracy_index', 'title': 'Democracy Index', 'description': 'Democracy indicators', 'columns': 10, 'row_count': 190}
        ]
        
        common_columns = {
            'iso_code': ['freedom_house', 'corruption_index', 'democracy_index'],
            'year': ['freedom_house', 'corruption_index', 'democracy_index']
        }
        
        result = cb._generate_database_metadata_with_llm(
            tables_array=tables_array,
            table_metadata={},
            common_columns=common_columns
        )
        
        assert result is not None, "LLM must return result"
        assert result.get('scope'), "Scope must be present"
        assert len(result.get('scope', '')) >= 200, f"Scope must be >= 200 chars"
        # Verify governance-related keywords
        keywords = [k.lower() for k in result.get('keywords', [])]
        assert any('governance' in k or 'democracy' in k or 'corruption' in k or 'freedom' in k for k in keywords), "Should have governance-related keywords"
        
        setup['logger'].info(f"✓ Scenario 5 passed: scope={len(result.get('scope', ''))} chars")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_scenario_6_timeout_handling(self, setup):
        """Scenario 6: Verify timeout handling works (should complete within timeout)"""
        cb = setup['context_builder']
        
        tables_array = [
            {'name': f'table_{i}', 'title': f'Table {i}', 'description': f'Description {i}', 'columns': 5, 'row_count': 100}
            for i in range(10)
        ]
        
        common_columns = {'iso_code': [f'table_{i}' for i in range(10)]}
        
        import time
        start = time.time()
        result = cb._generate_database_metadata_with_llm(
            tables_array=tables_array,
            table_metadata={},
            common_columns=common_columns
        )
        elapsed = time.time() - start
        
        assert result is not None, "LLM must return result"
        assert elapsed < 240, f"Should complete within 240s timeout, took {elapsed:.1f}s"
        
        setup['logger'].info(f"✓ Scenario 6 passed: completed in {elapsed:.1f}s")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_scenario_7_json_parsing_robustness(self, setup):
        """Scenario 7: Verify JSON parsing handles various LLM response formats"""
        cb = setup['context_builder']
        
        tables_array = [
            {'name': 'test_table', 'title': 'Test', 'description': 'Test description', 'columns': 5, 'row_count': 100}
        ]
        
        common_columns = {}
        
        result = cb._generate_database_metadata_with_llm(
            tables_array=tables_array,
            table_metadata={},
            common_columns=common_columns
        )
        
        assert result is not None, "LLM must return result"
        assert isinstance(result, dict), "Result must be a dictionary"
        assert 'scope' in result, "Result must have 'scope' key"
        assert 'keywords' in result, "Result must have 'keywords' key"
        
        setup['logger'].info(f"✓ Scenario 7 passed: result keys={list(result.keys())}")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_scenario_8_empty_tables_array(self, setup):
        """Scenario 8: Empty tables array (edge case)"""
        cb = setup['context_builder']
        
        tables_array = []
        common_columns = {}
        
        # Should still work (LLM can generate metadata for empty database)
        result = cb._generate_database_metadata_with_llm(
            tables_array=tables_array,
            table_metadata={},
            common_columns=common_columns
        )
        
        assert result is not None, "LLM must return result even for empty database"
        assert result.get('scope'), "Scope must be present"
        
        setup['logger'].info(f"✓ Scenario 8 passed: scope={len(result.get('scope', ''))} chars")


if __name__ == '__main__':
    pytest.main([__file__, '-v', '-s'])
