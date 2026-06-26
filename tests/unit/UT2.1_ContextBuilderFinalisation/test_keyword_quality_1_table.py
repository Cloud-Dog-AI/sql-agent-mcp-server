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

"""Unit test: Keyword quality scoring with 1 table - must work 100% or fail hard"""

import unittest
from unittest.mock import Mock, MagicMock, patch
import sys
import os
from pathlib import Path
import json
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.llm, pytest.mark.fast, pytest.mark.heavy]


# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from src.database.context_builder import ContextBuilder
from src.config.config_manager import ConfigManager
from src.database.db_manager import DatabaseManager
from src.llm.llm_manager import LLMManager
from src.utils import setup_logging


def _as_bool(value: object, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


if not _as_bool(os.getenv("CLOUD_DOG__TEST__ENABLE_UT2_1_KEYWORD_QUALITY"), default=False):
    pytestmark = pytest.mark.skip(reason="Requires live DB+LLM; enable with CLOUD_DOG__TEST__ENABLE_UT2_1_KEYWORD_QUALITY=true")


class TestKeywordQuality1Table(unittest.TestCase):
    """Test keyword quality scoring with 1 table - must work 100% or fail hard"""
    
    @classmethod
    def setUpClass(cls):
        """Set up test fixtures once for all tests"""
        # Load env file first to populate environment variables
        env_file = project_root / 'private' / 'env-tb3'
        if not env_file.exists():
            raise unittest.SkipTest(f"Environment file not found: {env_file}")
        
        from dotenv import load_dotenv
        load_dotenv(str(env_file))
        
        # Load config
        config_manager = ConfigManager(env_file=str(env_file))
        config = config_manager._config_dict
        
        # Also check environment variables directly (fallback)
        if not config.get('db.uri'):
            config['db.uri'] = os.getenv('CLOUD_DOG__DB__URI')
        if not config.get('llm.base_url'):
            config['llm.base_url'] = os.getenv('CLOUD_DOG__LLM__BASE_URL')
        
        # Setup logger
        cls.logger = setup_logging(log_level='INFO', log_console=True, app_name='test_keyword_quality')
        
        # Check if database and LLM are configured
        db_uri = config.get('db.uri') or config.get('db_uri') or os.getenv('CLOUD_DOG__DB__URI')
        if not db_uri:
            raise unittest.SkipTest("Database URI not configured")
        
        # Initialize database manager
        cls.db_manager = DatabaseManager(db_uri, logger=cls.logger)
        if not cls.db_manager.connect():
            raise unittest.SkipTest("Database connection failed")
        
        # Initialize LLM manager
        cls.llm_manager = LLMManager(config, logger=cls.logger)
        if not cls.llm_manager.connect():
            raise unittest.SkipTest("LLM connection failed")
        
        # Get LLM client
        cls.llm_client = cls.llm_manager.get_llm()
        if not cls.llm_client:
            raise unittest.SkipTest("LLM client not available")
    
    def setUp(self):
        """Set up test fixtures for each test"""
        self.cb = ContextBuilder(
            db_manager=self.db_manager,
            cache_folder='./test_cache',
            llm_client=self.llm_client,
            logger=self.logger
        )
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-18")  # W28E-1806A semantic binding: keyword quality coverage
    
    def test_keyword_quality_scoring_works(self):
        """Test that keyword quality scoring works correctly for 1 table"""
        keyword = "governance"
        table_name = "test_table"
        table_description = "This table contains governance indicators and metrics"
        existing_keywords = ["indicators", "metrics"]
        all_table_keywords = {}  # No other tables
        
        # Call LLM scoring
        result = self.cb._score_keyword_quality_llm(
            keyword=keyword,
            table_name=table_name,
            table_description=table_description,
            existing_keywords=existing_keywords,
            all_table_keywords=all_table_keywords
        )
        
        # Verify result structure
        self.assertIsNotNone(result, "LLM scoring must return a result (fail hard if it doesn't)")
        self.assertIsInstance(result, dict, "Result must be a dictionary")
        
        # Verify required keys
        required_keys = ['specificity', 'uniqueness', 'semantic_value', 'genericness', 'composite_score']
        for key in required_keys:
            self.assertIn(key, result, f"Result must contain '{key}'")
            self.assertIsInstance(result[key], (int, float), f"'{key}' must be a number")
        
        # Verify score ranges
        self.assertGreaterEqual(result['specificity'], 0.0, "Specificity must be >= 0")
        self.assertLessEqual(result['specificity'], 1.0, "Specificity must be <= 1")
        self.assertGreaterEqual(result['uniqueness'], 0.0, "Uniqueness must be >= 0")
        self.assertLessEqual(result['uniqueness'], 1.0, "Uniqueness must be <= 1")
        self.assertGreaterEqual(result['semantic_value'], 0.0, "Semantic value must be >= 0")
        self.assertLessEqual(result['semantic_value'], 1.0, "Semantic value must be <= 1")
        self.assertGreaterEqual(result['genericness'], 0.0, "Genericness must be >= 0")
        self.assertLessEqual(result['genericness'], 1.0, "Genericness must be <= 1")
        
        print(f"\n✓ Keyword quality scoring works:")
        print(f"  Keyword: {keyword}")
        print(f"  Specificity: {result['specificity']:.2f}")
        print(f"  Uniqueness: {result['uniqueness']:.2f}")
        print(f"  Semantic Value: {result['semantic_value']:.2f}")
        print(f"  Genericness: {result['genericness']:.2f}")
        print(f"  Composite Score: {result['composite_score']:.2f}")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-18")  # W28E-1806A semantic binding: keyword quality coverage
    
    def test_keyword_quality_scoring_fails_hard_on_llm_error(self):
        """Test that keyword quality scoring fails hard when LLM is unavailable"""
        # Create ContextBuilder without LLM client
        cb_no_llm = ContextBuilder(
            db_manager=self.db_manager,
            cache_folder='./test_cache',
            llm_client=None,  # No LLM client
            logger=Mock()
        )
        
        keyword = "test"
        table_name = "test_table"
        table_description = "Test description"
        existing_keywords = []
        all_table_keywords = {}
        
        # Should raise RuntimeError (fail hard)
        with self.assertRaises(RuntimeError) as context:
            cb_no_llm._score_keyword_quality_llm(
                keyword=keyword,
                table_name=table_name,
                table_description=table_description,
                existing_keywords=existing_keywords,
                all_table_keywords=all_table_keywords
            )
        
        # Verify error message
        self.assertIn("LLM client not available", str(context.exception))
        self.assertIn("CRITICAL", str(context.exception))
        print(f"\n✓ Keyword quality scoring fails hard when LLM unavailable:")
        print(f"  Error: {context.exception}")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-18")  # W28E-1806A semantic binding: keyword quality coverage
    
    def test_keyword_quality_scoring_rejects_duplicate_keywords(self):
        """Test that keywords appearing in 3+ other tables are rejected"""
        keyword = "iso_code"  # Common keyword
        table_name = "test_table"
        table_description = "Test table"
        existing_keywords = []
        # Simulate keyword appearing in 3 other tables
        all_table_keywords = {
            "table1": ["iso_code", "country"],
            "table2": ["iso_code", "region"],
            "table3": ["iso_code", "location"]
        }
        
        # Call LLM scoring
        result = self.cb._score_keyword_quality_llm(
            keyword=keyword,
            table_name=table_name,
            table_description=table_description,
            existing_keywords=existing_keywords,
            all_table_keywords=all_table_keywords
        )
        
        # Should return None (rejected) because it appears in 3+ tables
        self.assertIsNone(result, "Keywords appearing in 3+ tables should be rejected")
        print(f"\n✓ Keyword rejection works:")
        print(f"  Keyword '{keyword}' rejected (appears in 3+ tables)")


if __name__ == '__main__':
    unittest.main()
