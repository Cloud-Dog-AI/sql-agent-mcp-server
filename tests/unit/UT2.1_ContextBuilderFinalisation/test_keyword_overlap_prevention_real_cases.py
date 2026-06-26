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
Unit tests for keyword overlap prevention - real failure cases

These tests reproduce the actual 19 ambiguity errors found in production
and verify that the context builder prevents them.
"""

import unittest
from unittest.mock import Mock, MagicMock
import sys
from pathlib import Path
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


class TestKeywordOverlapPreventionRealCases(unittest.TestCase):
    """Test keyword overlap prevention with real production failure cases"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.logger = Mock()
        self.db_manager = Mock(spec=DatabaseManager)
        self.db_manager.get_all_schemas.return_value = {}
        self.db_manager.get_table_schema.return_value = {'columns': []}
        
        self.context_builder = ContextBuilder(
            db_manager=self.db_manager,
            cache_folder='./cache',
            logger=self.logger
        )
        
        self.validator = ContextValidator(logger=self.logger)
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_intentional_homicide_rates_vs_death_rates_overlap(self):
        """Test: intentional_homicide_rates keyword 'rates death rate per country' 
        should not overlap with 'death_rates_per_100000_population_by_cause'"""
        
        tables = [
            {
                'name': 'intentional_homicide_rates',
                'enabled': True,
                'description': 'Intentional homicide rates per country',
                'keywords': ['rates death rate per country'],
                'trigger_words': []
            },
            {
                'name': 'death_rates_per_100000_population_by_cause',
                'enabled': True,
                'description': 'Death rates per 100000 population by cause',
                'keywords': ['death rates'],
                'trigger_words': []
            }
        ]
        
        # Apply deterministic finalisation which should remove overlapping keywords
        for table in tables:
            self.context_builder._apply_deterministic_finalisation_to_table(
                table, tables
            )
        
        # Resolve ambiguities
        self.context_builder._resolve_keyword_ambiguities_comprehensive(tables)
        
        # Verify no overlap
        intentional_table = next(t for t in tables if t['name'] == 'intentional_homicide_rates')
        keywords = intentional_table.get('keywords', [])
        
        # Check that overlapping keyword was removed
        overlapping_keywords = [k for k in keywords if 'rates death rate per country' in k.lower()]
        self.assertEqual(len(overlapping_keywords), 0, 
                        f"Overlapping keyword 'rates death rate per country' should be removed, but found: {keywords}")
        
        # Validate with validator
        context = {'tables': tables}
        self.validator._check_keyword_ambiguities(context)
        ambiguity_errors = [e for e in self.validator.errors if 'CRITICAL_AMBIGUITY' in e and 'intentional_homicide_rates' in e]
        self.assertEqual(len(ambiguity_errors), 0, 
                        f"Should have no ambiguity errors, but found: {ambiguity_errors}")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_tb_voter_engagement_vs_v_dem_turnout_overlap(self):
        """Test: tb_voter_engagement_score keyword 'voter highest turnout in the' 
        should not overlap with 'v_dem_registered_voter_turnout'"""
        
        tables = [
            {
                'name': 'tb_voter_engagement_score',
                'enabled': True,
                'description': 'Voter engagement score',
                'keywords': ['voter highest turnout in the'],
                'trigger_words': []
            },
            {
                'name': 'v_dem_registered_voter_turnout',
                'enabled': True,
                'description': 'V-Dem registered voter turnout',
                'keywords': ['voter turnout'],
                'trigger_words': []
            }
        ]
        
        # Apply deterministic finalisation
        for table in tables:
            self.context_builder._apply_deterministic_finalisation_to_table(
                table, tables
            )
        
        # Resolve ambiguities
        self.context_builder._resolve_keyword_ambiguities_comprehensive(tables)
        
        # Verify no overlap
        tb_table = next(t for t in tables if t['name'] == 'tb_voter_engagement_score')
        keywords = tb_table.get('keywords', [])
        
        overlapping_keywords = [k for k in keywords if 'voter highest turnout in the' in k.lower()]
        self.assertEqual(len(overlapping_keywords), 0,
                        f"Overlapping keyword should be removed, but found: {keywords}")
        
        # Validate
        context = {'tables': tables}
        self.validator._check_keyword_ambiguities(context)
        ambiguity_errors = [e for e in self.validator.errors if 'CRITICAL_AMBIGUITY' in e and 'tb_voter_engagement_score' in e]
        self.assertEqual(len(ambiguity_errors), 0)
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_wb_gini_vs_wb_net_income_overlap(self):
        """Test: wb_gini_index_of_inequality keyword 'wb household income or' 
        should not overlap with 'wb_net_national_income_in_usd'"""
        
        tables = [
            {
                'name': 'wb_gini_index_of_inequality',
                'enabled': True,
                'description': 'World Bank Gini index of inequality',
                'keywords': ['wb household income or'],
                'trigger_words': []
            },
            {
                'name': 'wb_net_national_income_in_usd',
                'enabled': True,
                'description': 'World Bank net national income in USD',
                'keywords': ['wb income'],
                'trigger_words': []
            }
        ]
        
        # Apply deterministic finalisation
        for table in tables:
            self.context_builder._apply_deterministic_finalisation_to_table(
                table, tables
            )
        
        # Resolve ambiguities
        self.context_builder._resolve_keyword_ambiguities_comprehensive(tables)
        
        # Verify no overlap
        gini_table = next(t for t in tables if t['name'] == 'wb_gini_index_of_inequality')
        keywords = gini_table.get('keywords', [])
        
        overlapping_keywords = [k for k in keywords if 'wb household income or' in k.lower()]
        self.assertEqual(len(overlapping_keywords), 0,
                        f"Overlapping keyword should be removed, but found: {keywords}")
        
        # Validate
        context = {'tables': tables}
        self.validator._check_keyword_ambiguities(context)
        ambiguity_errors = [e for e in self.validator.errors if 'CRITICAL_AMBIGUITY' in e and 'wb_gini_index_of_inequality' in e]
        self.assertEqual(len(ambiguity_errors), 0)
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_who_prevalence_multiple_overlaps(self):
        """Test: who_prevelance_of_hypertension keyword 'who prevalence' 
        should not overlap with multiple other who_*_prevalence tables"""
        
        tables = [
            {
                'name': 'who_prevelance_of_hypertension',
                'enabled': True,
                'description': 'WHO prevalence of hypertension',
                'keywords': ['who prevalence', 'who prevalence of hypertension'],
                'trigger_words': []
            },
            {
                'name': 'who_diabetes_prevalence',
                'enabled': True,
                'description': 'WHO diabetes prevalence',
                'keywords': ['diabetes prevalence'],
                'trigger_words': []
            },
            {
                'name': 'who_tobacco_smoking_prevalence',
                'enabled': True,
                'description': 'WHO tobacco smoking prevalence',
                'keywords': ['tobacco prevalence'],
                'trigger_words': []
            },
            {
                'name': 'who_vaccination_prevalence',
                'enabled': True,
                'description': 'WHO vaccination prevalence',
                'keywords': ['vaccination prevalence'],
                'trigger_words': []
            }
        ]
        
        # Apply deterministic finalisation
        for table in tables:
            self.context_builder._apply_deterministic_finalisation_to_table(
                table, tables
            )
        
        # Resolve ambiguities
        self.context_builder._resolve_keyword_ambiguities_comprehensive(tables)
        
        # Verify no overlap
        hypertension_table = next(t for t in tables if t['name'] == 'who_prevelance_of_hypertension')
        keywords = hypertension_table.get('keywords', [])
        
        # Generic "who prevalence" should be removed (overlaps with multiple tables)
        generic_keywords = [k for k in keywords if k.lower() == 'who prevalence']
        self.assertEqual(len(generic_keywords), 0,
                        f"Generic 'who prevalence' should be removed, but found: {keywords}")
        
        # Validate
        context = {'tables': tables}
        self.validator._check_keyword_ambiguities(context)
        ambiguity_errors = [e for e in self.validator.errors if 'CRITICAL_AMBIGUITY' in e and 'who_prevelance_of_hypertension' in e]
        self.assertEqual(len(ambiguity_errors), 0,
                        f"Should have no ambiguity errors, but found: {ambiguity_errors}")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_keyword_generation_prevents_overlaps(self):
        """Test that keyword generation during finalisation checks for overlaps before adding"""
        
        tables = [
            {
                'name': 'test_table_one',
                'enabled': True,
                'description': 'Test table one description',
                'keywords': [],  # Empty - will be generated
                'trigger_words': []
            },
            {
                'name': 'test_table_two_overlap',
                'enabled': True,
                'description': 'Test table two with overlap',
                'keywords': [],
                'trigger_words': []
            }
        ]
        
        # Apply finalisation to first table
        self.context_builder._apply_deterministic_finalisation_to_table(
            tables[0], tables
        )
        
        # Check that generated keywords don't overlap with second table name
        generated_keywords = tables[0].get('keywords', [])
        
        # Verify no keyword overlaps with 'test_table_two_overlap'
        for keyword in generated_keywords:
            overlaps = self.context_builder._keyword_overlaps_table_name(
                keyword, 'test_table_two_overlap'
            )
            self.assertFalse(overlaps, 
                           f"Generated keyword '{keyword}' should not overlap with 'test_table_two_overlap'")


if __name__ == '__main__':
    unittest.main()
