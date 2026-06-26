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
Tests to Identify Validation Errors and Warnings

These tests specifically check for the issues that cause:
- 10 CRITICAL_AMBIGUITY errors (keywords overlapping with other table names)
- 17 warnings (keyword quality, duplicates, etc.)
"""

import sys
from pathlib import Path
import unittest
from unittest.mock import Mock
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.fast]



# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from src.database.context_builder import ContextBuilder
from src.database.db_manager import DatabaseManager
from src.validation.context_validator import ContextValidator


class TestValidationErrors(unittest.TestCase):
    """Test that identifies validation errors and warnings"""

    def setUp(self):
        """Set up test fixtures"""
        self.logger = Mock()
        self.db_manager = Mock(spec=DatabaseManager)
        self.context_builder = ContextBuilder(
            db_manager=self.db_manager,
            cache_folder="./cache",
            logger=self.logger
        )
        self.validator = ContextValidator(logger=self.logger)
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")

    def test_critical_ambiguity_detection(self):
        """Test: Detect CRITICAL_AMBIGUITY errors (keywords overlapping with other table names)"""
        # Create context with overlapping keywords
        context = {
            'database': {'name': 'test_db', 'description': 'Test database'},
            'tables': [
                {
                    'name': 'intentional_homicide_rates',
                    'enabled': True,
                    'keywords': ['death population cause', 'homicide data'],
                    'trigger_words': []
                },
                {
                    'name': 'death_rates_per_100000_population_by_cause',
                    'enabled': True,
                    'keywords': ['death rates', 'mortality'],
                    'trigger_words': []
                }
            ]
        }

        # Run validator
        self.validator._check_keyword_ambiguities(context)

        # ASSERT: Should detect CRITICAL_AMBIGUITY error
        # keyword overlaps with meaningful words from death_rates_per_100000_population_by_cause
        errors = [e for e in self.validator.errors if 'CRITICAL_AMBIGUITY' in e]
        self.assertGreater(len(errors), 0,
            f"Should detect CRITICAL_AMBIGUITY error. Errors: {self.validator.errors}")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")

    def test_keyword_quality_detection(self):
        """Test: Detect KEYWORD_QUALITY warnings"""
        # Create context with weak/generic keywords
        context = {
            'database': {'name': 'test_db', 'description': 'Test database'},
            'tables': [
                {
                    'name': 'annual_per_capita_consumption_of_sugar_and_sweeteners',
                    'enabled': True,
                    'description': 'Annual consumption data for sugar and sweeteners per capita analysis',
                    'keywords': ['annual', 'consumption', 'data', 'sugar', 'sweeteners'],
                    'trigger_words': []
                }
            ]
        }

        # Run validator
        self.validator._validate_keyword_quality(context)

        # ASSERT: Should detect KEYWORD_QUALITY warning
        warnings = [w for w in self.validator.warnings if 'KEYWORD_QUALITY' in w]
        self.assertGreater(len(warnings), 0,
            f"Should detect KEYWORD_QUALITY warning. Warnings: {self.validator.warnings}")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")

    def test_duplicate_across_tables_detection(self):
        """Test: Detect DUPLICATE_ACROSS_TABLES warnings"""
        # Create context with duplicate keywords across tables
        context = {
            'database': {'name': 'test_db', 'description': 'Test database'},
            'tables': [
                {
                    'name': 'table1',
                    'enabled': True,
                    'keywords': ['iso', 'country data'],
                    'trigger_words': []
                },
                {
                    'name': 'table2',
                    'enabled': True,
                    'keywords': ['iso', 'region data'],
                    'trigger_words': []
                }
            ]
        }

        # Run validator
        self.validator._check_keyword_ambiguities(context)

        # ASSERT: Should detect DUPLICATE_ACROSS_TABLES warning
        warnings = [w for w in self.validator.warnings if 'DUPLICATE_ACROSS_TABLES' in w]
        self.assertGreater(len(warnings), 0,
            f"Should detect DUPLICATE_ACROSS_TABLES warning. Warnings: {self.validator.warnings}")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")

    def test_keyword_overlap_prevention_in_builder(self):
        """Test: ContextBuilder should NOT generate keywords that overlap with other table names"""
        table = {
            'name': 'intentional_homicide_rates',
            'description': 'Intentional homicide rates caused by various factors',
            'schema': {'columns': {}},
            'keywords': [],
            'trigger_words': []
        }

        other_table = {
            'name': 'death_rates_per_100000_population_by_cause',
            'keywords': []
        }

        # Generate keywords
        self.context_builder._apply_deterministic_finalisation_to_table(table, [other_table])

        # Validate
        context = {
            'database': {'name': 'test_db', 'description': 'Test database'},
            'tables': [table, other_table]
        }
        self.validator._check_keyword_ambiguities(context)

        # ASSERT: Should NOT have CRITICAL_AMBIGUITY errors
        errors = [e for e in self.validator.errors if 'CRITICAL_AMBIGUITY' in e]
        self.assertEqual(len(errors), 0,
            f"Should NOT generate keywords that cause CRITICAL_AMBIGUITY errors. Errors: {errors}, Keywords: {table.get('keywords', [])}")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")

    def test_keyword_quality_prevention_in_builder(self):
        """Test: ContextBuilder should NOT generate weak keywords"""
        table = {
            'name': 'annual_per_capita_consumption_of_sugar_and_sweeteners',
            'description': 'Annual consumption data for sugar and sweeteners per capita analysis',
            'schema': {'columns': {}},
            'keywords': [],
            'trigger_words': []
        }

        # Generate keywords
        self.context_builder._apply_deterministic_finalisation_to_table(table, [])

        # Validate
        context = {
            'database': {'name': 'test_db', 'description': 'Test database'},
            'tables': [table]
        }
        self.validator._validate_keyword_quality(context)

        # ASSERT: Should NOT have KEYWORD_QUALITY warnings
        warnings = [w for w in self.validator.warnings if 'KEYWORD_QUALITY' in w]
        self.assertEqual(len(warnings), 0,
            f"Should NOT generate keywords that cause KEYWORD_QUALITY warnings. Warnings: {warnings}, Keywords: {table.get('keywords', [])}")


if __name__ == '__main__':
    unittest.main()
