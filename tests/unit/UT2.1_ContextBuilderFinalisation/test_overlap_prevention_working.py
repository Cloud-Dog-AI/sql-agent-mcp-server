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
Unit tests to verify overlap prevention is working correctly

These tests confirm that:
1. Overlapping keywords are detected correctly
2. Overlapping keywords are removed during ambiguity resolution
3. Common words are filtered before overlap detection
4. The fix actually works
"""

import unittest
from unittest.mock import Mock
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
from src.validation.context_validator import ContextValidator


class TestOverlapPreventionWorking(unittest.TestCase):
    """Test that overlap prevention is actually working"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.logger = Mock()
        self.db_manager = Mock()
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
    
    def test_overlap_detection_filters_common_words(self):
        """Test that overlap detection correctly filters common words"""
        # "rates death rate per country" vs "death_rates_per_100000_population_by_cause"
        # Should overlap on "rates" and "death" (meaningful words)
        # Should NOT overlap on "per" (common word)
        
        keyword = "rates death rate per country"
        table_name = "death_rates_per_100000_population_by_cause"
        
        overlaps = self.context_builder._keyword_overlaps_table_name(keyword, table_name)
        
        # Should detect overlap (rates + death are meaningful words)
        self.assertTrue(overlaps, 
                       "Should detect overlap on meaningful words 'rates' and 'death'")
        
        # Test with only common words - should NOT overlap
        keyword_common_only = "per of the and"
        overlaps_common = self.context_builder._keyword_overlaps_table_name(keyword_common_only, table_name)
        self.assertFalse(overlaps_common,
                        "Should NOT detect overlap when only common words match")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_ambiguity_resolution_removes_overlaps(self):
        """Test that ambiguity resolution actually removes overlapping keywords"""
        tables = [
            {
                'name': 'intentional_homicide_rates',
                'enabled': True,
                'keywords': ['rates death rate per country', 'intentional', 'homicide'],
                'trigger_words': []
            },
            {
                'name': 'death_rates_per_100000_population_by_cause',
                'enabled': True,
                'keywords': ['death rates'],
                'trigger_words': []
            }
        ]
        
        # Before resolution
        intentional_table = next(t for t in tables if t['name'] == 'intentional_homicide_rates')
        keywords_before = intentional_table['keywords'].copy()
        self.assertIn('rates death rate per country', keywords_before)
        
        # Apply resolution
        self.context_builder._resolve_keyword_ambiguities_comprehensive(tables)
        
        # After resolution
        intentional_table_after = next(t for t in tables if t['name'] == 'intentional_homicide_rates')
        keywords_after = intentional_table_after['keywords']
        
        # Overlapping keyword should be removed
        self.assertNotIn('rates death rate per country', keywords_after,
                        "Overlapping keyword should be removed")
        
        # Should track removed keyword
        removed = intentional_table_after.get('_removed_keywords', [])
        self.assertIn('rates death rate per country', [r.lower() if isinstance(r, str) else r for r in removed],
                     "Removed keyword should be tracked")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_resolution_prevents_validation_errors(self):
        """Test that resolution prevents validation errors"""
        tables = [
            {
                'name': 'tb_voter_engagement_score',
                'enabled': True,
                'keywords': ['voter highest turnout in the'],
                'trigger_words': []
            },
            {
                'name': 'v_dem_registered_voter_turnout',
                'enabled': True,
                'keywords': ['voter turnout'],
                'trigger_words': []
            }
        ]
        
        # Validate BEFORE resolution - should have errors
        context_before = {'tables': tables}
        self.validator._check_keyword_ambiguities(context_before)
        errors_before = len(self.validator.errors)
        self.assertGreater(errors_before, 0, "Should have errors before resolution")
        
        # Apply resolution
        self.context_builder._resolve_keyword_ambiguities_comprehensive(tables)
        
        # Validate AFTER resolution - should have fewer/no errors
        self.validator = ContextValidator(logger=self.logger)  # Reset validator
        context_after = {'tables': tables}
        self.validator._check_keyword_ambiguities(context_after)
        errors_after = len(self.validator.errors)
        
        self.assertLess(errors_after, errors_before,
                        f"Should have fewer errors after resolution ({errors_after} < {errors_before})")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_common_words_not_causing_false_positives(self):
        """Test that common words don't cause false positive overlaps"""
        # "annual of the minimum" vs "annual_per_capita_consumption_of_sugar_and_sweeteners"
        # Should NOT overlap (only "annual" and "of" match, but "of" is common)
        
        keyword = "annual of the minimum"
        table_name = "annual_per_capita_consumption_of_sugar_and_sweeteners"
        
        overlaps = self.context_builder._keyword_overlaps_table_name(keyword, table_name)
        
        # Should NOT detect overlap (only 1 meaningful word "annual" matches, need 2+)
        self.assertFalse(overlaps,
                        "Should NOT detect overlap when only 1 meaningful word matches (need 2+)")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_real_production_cases_work(self):
        """Test actual production cases that were failing"""
        test_cases = [
            {
                'name': 'wb_gini_index_of_inequality',
                'keywords': ['wb household income or'],
                'overlaps_with': 'wb_net_national_income_in_usd',
                'should_overlap': True
            },
            {
                'name': 'wb_human_capital_index',
                'keywords': ['wb database provides'],
                'overlaps_with': 'wb_findex_database',
                'should_overlap': True
            },
            {
                'name': 'wb_internet_users',
                'keywords': ['wb population'],
                'overlaps_with': 'wb_population_living_in_urban_areas',
                'should_overlap': True
            }
        ]
        
        for case in test_cases:
            keyword = case['keywords'][0]
            table_name = case['overlaps_with']
            should_overlap = case['should_overlap']
            
            overlaps = self.context_builder._keyword_overlaps_table_name(keyword, table_name)
            
            self.assertEqual(overlaps, should_overlap,
                           f"Case {case['name']}: Expected overlap={should_overlap}, got {overlaps}")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_resolution_works_for_all_tables(self):
        """Test that resolution works when applied to multiple tables"""
        tables = [
            {
                'name': 'who_prevelance_of_hypertension',
                'enabled': True,
                'keywords': ['who prevalence', 'who prevalence of hypertension'],
                'trigger_words': []
            },
            {
                'name': 'who_diabetes_prevalence',
                'enabled': True,
                'keywords': ['diabetes prevalence'],
                'trigger_words': []
            },
            {
                'name': 'who_tobacco_smoking_prevalence',
                'enabled': True,
                'keywords': ['tobacco prevalence'],
                'trigger_words': []
            },
            {
                'name': 'who_vaccination_prevalence',
                'enabled': True,
                'keywords': ['vaccination prevalence'],
                'trigger_words': []
            }
        ]
        
        # Apply resolution
        self.context_builder._resolve_keyword_ambiguities_comprehensive(tables)
        
        # Check that generic "who prevalence" was removed
        hypertension_table = next(t for t in tables if t['name'] == 'who_prevelance_of_hypertension')
        keywords_after = hypertension_table['keywords']
        
        # Generic "who prevalence" should be removed (overlaps with multiple tables)
        self.assertNotIn('who prevalence', keywords_after,
                        "Generic 'who prevalence' should be removed (overlaps with multiple tables)")
        
        # Validate - should have fewer errors
        context = {'tables': tables}
        self.validator._check_keyword_ambiguities(context)
        errors = [e for e in self.validator.errors if 'who_prevelance_of_hypertension' in e]
        
        # Should have no errors for this table after resolution
        self.assertEqual(len(errors), 0,
                        f"Should have no errors after resolution, got {len(errors)}")


if __name__ == '__main__':
    unittest.main()
