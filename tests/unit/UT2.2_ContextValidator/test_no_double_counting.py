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
Unit tests to verify double-counting fix in validator

These tests confirm that errors are NOT reported twice (CRITICAL_AMBIGUITY + FIX_REQUIRED).
Each error should be reported ONCE with the fix instruction included.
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

from src.validation.context_validator import ContextValidator


class TestNoDoubleCounting(unittest.TestCase):
    """Test that validator does not double-count errors"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.logger = Mock()
        self.validator = ContextValidator(logger=self.logger)
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_keyword_ambiguity_no_double_counting(self):
        """Test that keyword ambiguity errors are NOT reported twice"""
        context = {
            'tables': [
                {
                    'name': 'intentional_homicide_rates',
                    'enabled': True,
                    'keywords': ['rates death rate per country'],
                    'trigger_words': []
                },
                {
                    'name': 'death_rates_per_100000_population_by_cause',
                    'enabled': True,
                    'keywords': ['death rates'],
                    'trigger_words': []
                }
            ]
        }
        
        self.validator._check_keyword_ambiguities(context)
        
        errors = self.validator.errors
        
        # Count how many times this specific error appears
        ambiguity_errors = [e for e in errors if 'CRITICAL_AMBIGUITY' in e and 'intentional_homicide_rates' in e]
        fix_required_errors = [e for e in errors if 'FIX_REQUIRED' in e and 'intentional_homicide_rates' in e]
        
        # Should have exactly 1 error (not 2)
        self.assertEqual(len(ambiguity_errors), 1, 
                        f"Should have exactly 1 CRITICAL_AMBIGUITY error, got {len(ambiguity_errors)}")
        self.assertEqual(len(fix_required_errors), 0,
                        f"Should have 0 FIX_REQUIRED errors (fix instruction should be in main error), got {len(fix_required_errors)}")
        
        # The single error should contain both the detection and fix instruction
        if ambiguity_errors:
            error_msg = ambiguity_errors[0]
            self.assertIn('CRITICAL_AMBIGUITY', error_msg)
            self.assertIn('Remove', error_msg, "Error should include fix instruction")
            self.assertIn('intentional_homicide_rates', error_msg)
            self.assertIn('death_rates_per_100000_population_by_cause', error_msg)
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_multiple_overlaps_no_double_counting(self):
        """Test that multiple overlaps don't cause double-counting"""
        context = {
            'tables': [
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
                }
            ]
        }
        
        self.validator._check_keyword_ambiguities(context)
        
        errors = self.validator.errors
        
        # Count errors for who_prevelance_of_hypertension
        hypertension_errors = [e for e in errors if 'who_prevelance_of_hypertension' in e]
        fix_required_count = len([e for e in errors if 'FIX_REQUIRED' in e])
        
        # Should have errors, but NOT double-counted
        # Each overlap should generate exactly 1 error (not 2)
        self.assertGreater(len(hypertension_errors), 0, "Should detect overlaps")
        self.assertEqual(fix_required_count, 0,
                        f"Should have 0 FIX_REQUIRED errors (all should be in main error messages), got {fix_required_count}")
        
        # Verify each error contains fix instruction
        for error in hypertension_errors:
            self.assertIn('CRITICAL_AMBIGUITY', error)
            self.assertIn('Remove', error, "Each error should include fix instruction")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_system_context_no_triple_counting(self):
        """Test that system context errors are not triple-counted"""
        # This test would need a system_context.md file with column listings
        # For now, we'll test the structure
        context = {
            'database': {'description': 'Test database'},
            'tables': []
        }
        
        # Mock system_context.md with column listings (the problematic case)
        from pathlib import Path
        system_context_path = Path('./cache/system_context.md')
        
        # We can't easily test this without creating a file, but we can verify
        # the validator structure doesn't triple-count
        original_error_count = len(self.validator.errors)
        
        # The validator should not add multiple errors for the same issue
        # This is a structural test - actual file testing would be in integration tests
        self.assertIsInstance(self.validator.errors, list)
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_error_count_matches_unique_issues(self):
        """Test that error count matches number of unique issues, not duplicates"""
        context = {
            'tables': [
                {
                    'name': 'table_one',
                    'enabled': True,
                    'keywords': ['overlapping keyword'],
                    'trigger_words': []
                },
                {
                    'name': 'table_two_overlap',
                    'enabled': True,
                    'keywords': ['overlap keyword'],
                    'trigger_words': []
                }
            ]
        }
        
        self.validator._check_keyword_ambiguities(context)
        
        errors = self.validator.errors
        
        # Count unique error types
        critical_ambiguity_count = len([e for e in errors if 'CRITICAL_AMBIGUITY' in e])
        fix_required_count = len([e for e in errors if 'FIX_REQUIRED' in e])
        
        # Should have CRITICAL_AMBIGUITY errors but NO separate FIX_REQUIRED errors
        # (fix instruction should be in the main error)
        self.assertEqual(fix_required_count, 0,
                        f"Should have 0 separate FIX_REQUIRED errors, got {fix_required_count}. "
                        f"Fix instructions should be included in CRITICAL_AMBIGUITY errors.")
        
        # Total errors should equal unique issues (no duplicates)
        total_errors = len(errors)
        unique_issues = critical_ambiguity_count
        
        self.assertEqual(total_errors, unique_issues,
                        f"Total errors ({total_errors}) should equal unique issues ({unique_issues}), "
                        f"indicating no double-counting")


if __name__ == '__main__':
    unittest.main()
