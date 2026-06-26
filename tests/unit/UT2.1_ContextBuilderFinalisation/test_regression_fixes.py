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
Regression Tests - Confirm Code Fixes Work

These tests specifically target the original problems that caused:
- UnboundLocalError: local variable 're' referenced before assignment
- 96 errors, 146 warnings after deployment
- Missing keywords and trigger_words
"""

import sys
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
import inspect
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


class TestRegressionFixes(unittest.TestCase):
    """Regression tests to confirm fixes work"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.logger = Mock()
        self.db_manager = Mock(spec=DatabaseManager)
        self.context_builder = ContextBuilder(
            db_manager=self.db_manager,
            cache_folder="./cache",
            logger=self.logger
        )
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_no_local_import_re_in_derive_terms(self):
        """REGRESSION TEST: Confirm no local 'import re' in _apply_deterministic_finalisation_to_table
        
        Original Problem: UnboundLocalError: local variable 're' referenced before assignment
        Root Cause: Local 'import re' inside function shadowed module-level import
        Fix: Remove all local 'import re' statements, use module-level import
        """
        # Get the source code of the method
        source = inspect.getsource(self.context_builder._apply_deterministic_finalisation_to_table)
        
        # Check for local 'import re' statements (indented, not at module level)
        lines = source.split('\n')
        for i, line in enumerate(lines):
            stripped = line.lstrip()
            # Check if it's an import re statement that's indented (local)
            if stripped.startswith('import re') or stripped.startswith('import re '):
                indent = len(line) - len(line.lstrip())
                if indent > 0:  # Indented = local import
                    self.fail(
                        f"FOUND LOCAL 'import re' at line {i+1} in _apply_deterministic_finalisation_to_table:\n"
                        f"  {line}\n"
                        f"This will cause UnboundLocalError. Use module-level import instead."
                    )
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_no_local_import_re_in_derive_terms_nested(self):
        """REGRESSION TEST: Confirm no local 'import re' in nested _derive_terms function
        
        Original Problem: UnboundLocalError when _derive_terms calls re.findall
        Root Cause: Local 'import re' inside nested function
        Fix: Remove local import, use module-level import
        """
        # Get the source code of the method
        source = inspect.getsource(self.context_builder._apply_deterministic_finalisation_to_table)
        
        # Check for local 'import re' inside _derive_terms (nested function)
        in_derive_terms = False
        lines = source.split('\n')
        for i, line in enumerate(lines):
            if 'def _derive_terms' in line:
                in_derive_terms = True
            elif in_derive_terms:
                if line.strip().startswith('def '):
                    # New function, exit _derive_terms scope
                    in_derive_terms = False
                elif 'import re' in line and line.strip().startswith('import re'):
                    indent = len(line) - len(line.lstrip())
                    if indent > 0:  # Indented = local import
                        self.fail(
                            f"FOUND LOCAL 'import re' in nested _derive_terms function at line {i+1}:\n"
                            f"  {line}\n"
                            f"This will cause UnboundLocalError. Use module-level import instead."
                        )
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_re_module_available_at_module_level(self):
        """REGRESSION TEST: Confirm 're' module is imported at module level
        
        Original Problem: Code tried to use 're' but it wasn't available
        Fix: Ensure 're' is imported at module level in context_builder.py
        """
        import src.database.context_builder as cb_module
        self.assertTrue(hasattr(cb_module, 're'), 
            "Module 're' must be imported at module level in context_builder.py")
        self.assertIsNotNone(cb_module.re,
            "Module 're' must be available (not None)")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_deterministic_finalisation_does_not_raise_unboundlocalerror(self):
        """REGRESSION TEST: Confirm _apply_deterministic_finalisation_to_table doesn't raise UnboundLocalError
        
        Original Problem: UnboundLocalError: local variable 're' referenced before assignment
        This test ensures the fix works by actually calling the method
        """
        table = {
            'name': 'test_table',
            'description': 'Test table description with enough characters to pass validation requirements',
            'schema': {
                'columns': {
                    'id': {'type': 'INT'},
                    'value': {'type': 'DECIMAL'}
                }
            },
            'keywords': [],
            'trigger_words': []
        }
        
        # This should NOT raise UnboundLocalError
        try:
            self.context_builder._apply_deterministic_finalisation_to_table(table, [])
        except UnboundLocalError as e:
            if 're' in str(e):
                self.fail(
                    f"UnboundLocalError still occurs with 're': {e}\n"
                    f"This means the fix is incomplete - there's still a local 'import re' somewhere."
                )
            else:
                raise  # Different UnboundLocalError, re-raise
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_derive_terms_uses_re_without_error(self):
        """REGRESSION TEST: Confirm _derive_terms can use 're' module
        
        Original Problem: _derive_terms called re.findall but 're' was not available
        This test ensures _derive_terms can actually use re module
        """
        table = {
            'name': 'test_table',
            'description': 'Annual consumption data for sugar and sweeteners per capita analysis',
            'schema': {'columns': {}},
            'keywords': [],
            'trigger_words': []
        }
        
        # Call the method - it internally calls _derive_terms which uses re
        # This should NOT raise UnboundLocalError
        try:
            self.context_builder._apply_deterministic_finalisation_to_table(table, [])
        except UnboundLocalError as e:
            if 're' in str(e):
                self.fail(
                    f"UnboundLocalError in _derive_terms when using 're': {e}\n"
                    f"This means _derive_terms still has a local 'import re' that needs to be removed."
                )
            else:
                raise
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_keywords_generated_when_empty(self):
        """REGRESSION TEST: Confirm keywords are generated when table has 0 keywords
        
        Original Problem: 96 errors - many tables had 0 keywords
        Fix: Ensure deterministic finalisation always generates at least 5 keywords
        """
        table = {
            'name': 'test_table',
            'description': 'Test table description with enough characters to pass validation requirements',
            'schema': {'columns': {}},
            'keywords': [],  # Empty - should trigger generation
            'trigger_words': []
        }
        
        self.context_builder._apply_deterministic_finalisation_to_table(table, [])
        
        # Assertions
        self.assertGreaterEqual(len(table['keywords']), 5,
            f"REGRESSION: Table should have at least 5 keywords, got {len(table['keywords'])}: {table['keywords']}")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_trigger_words_generated_when_empty(self):
        """REGRESSION TEST: Confirm trigger_words are generated when table has 0 trigger_words
        
        Original Problem: 146 warnings - many tables had 0 trigger_words
        Fix: Ensure deterministic finalisation always generates at least 5 trigger_words
        """
        # Use realistic test data that provides context for phrase generation
        table = {
            'name': 'sugar_consumption_table',
            'description': 'Annual sugar consumption data per capita for countries worldwide with comprehensive metrics and analysis',
            'schema': {
                'columns': {
                    'id': {'type': 'INT'},
                    'country_code': {'type': 'VARCHAR'},
                    'year': {'type': 'INT'},
                    'sugar_consumption': {'type': 'DECIMAL'}
                }
            },
            'keywords': ['sugar', 'consumption', 'annual', 'per capita', 'countries'],
            'trigger_words': []  # Empty - should trigger generation
        }
        
        self.context_builder._apply_deterministic_finalisation_to_table(table, [])
        
        # Assertions
        self.assertGreaterEqual(len(table['trigger_words']), 5,
            f"REGRESSION: Table should have at least 5 trigger_words, got {len(table['trigger_words'])}: {table['trigger_words']}")
        self.assertLessEqual(len(table['trigger_words']), 15,
            f"REGRESSION: Table should have at most 15 trigger_words, got {len(table['trigger_words'])}")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_trigger_words_generated_with_simple_data(self):
        """REGRESSION TEST: Confirm trigger_words are generated even with simple/generic data
        
        Tests the fallback mechanisms when description doesn't provide good phrases
        """
        # Use simple test data to test fallback mechanisms
        table = {
            'name': 'test_table',
            'description': 'Test table description with enough characters to pass validation requirements',
            'schema': {'columns': {}},
            'keywords': ['test', 'data', 'analysis', 'results', 'metrics'],
            'trigger_words': []  # Empty - should trigger generation via fallbacks
        }
        
        self.context_builder._apply_deterministic_finalisation_to_table(table, [])
        
        # Assertions - fallbacks should still generate at least 5
        # Fallback 1: "find X" patterns
        # Fallback 2: "show X", "list X", "get X" patterns
        # Fallback 3: Table name + description words
        # Fallback 4: Table name with prefixes
        # Fallback 5: Any table name words with prefixes
        self.assertGreaterEqual(len(table['trigger_words']), 5,
            f"REGRESSION: Table should have at least 5 trigger_words via fallbacks, got {len(table['trigger_words'])}: {table['trigger_words']}")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")

    def test_sparse_idam_table_reaches_five_keywords_from_schema_phrases(self):
        """REGRESSION TEST: sparse IDAM tables must still reach 5 keywords

        Reproduces the real W28A-890b failure mode where `groups`/`users` style
        tables could collapse to 1-2 keywords after filtering.
        """
        table = {
            'name': 'groups',
            'description': 'Data about groups. Contains entity identifiers for joining with other datasets.',
            'schema': {
                'columns': {
                    'id': {'type': 'INT'},
                    'name': {'type': 'VARCHAR'},
                    'description': {'type': 'TEXT'},
                    'is_default': {'type': 'BOOLEAN'},
                    'created_at': {'type': 'DATETIME'},
                }
            },
            'keywords': ['default'],
            'trigger_words': ['find description', 'groups contains', 'description about', 'description groups'],
        }

        self.context_builder._apply_deterministic_finalisation_to_table(table, [table])

        self.assertGreaterEqual(
            len(table['keywords']), 5,
            f"REGRESSION: sparse IDAM table should have at least 5 keywords, got {len(table['keywords'])}: {table['keywords']}"
        )
        self.assertTrue(
            any('group ' in kw or ' name' in kw or 'description' in kw for kw in table['keywords']),
            f"Expected schema-derived phrases in keywords, got: {table['keywords']}"
        )
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")

    def test_whole_context_validation_repair_restores_live_low_keyword_tables(self):
        """REGRESSION TEST: whole-context repair must recover live low-keyword tables.

        Reproduces the W28A-890b startup state where targeted rebuilds still left
        merged tables like groups/users/who_* below validator minimums until a
        final whole-context deterministic pass was applied.
        """
        context = {
            'tables': [
                {
                    'name': 'groups',
                    'description': 'Data about groups. Contains entity identifiers for joining with other datasets. Enables analysis and queries about the data domain.',
                    'schema': {
                        'columns': {
                            'id': {'type': 'INT'},
                            'name': {'type': 'VARCHAR'},
                            'description': {'type': 'TEXT'},
                            'is_default': {'type': 'BOOLEAN'},
                            'created_at': {'type': 'DATETIME'},
                        }
                    },
                    'keywords': ['default'],
                    'trigger_words': ['description about', 'description groups', 'find description', 'groups contains'],
                },
                {
                    'name': 'user_groups',
                    'description': 'Data about user. Contains entity identifiers for joining with other datasets. Enables analysis and queries about the data domain.',
                    'schema': {
                        'columns': {
                            'user_id': {'type': 'INT'},
                            'group_id': {'type': 'INT'},
                            'assigned_at': {'type': 'DATETIME'},
                        }
                    },
                    'keywords': ['admin'],
                    'trigger_words': ['groups user', 'find admin', 'user queries about the', 'user entity identifiers for joining'],
                },
                {
                    'name': 'users',
                    'description': 'Data about users. Contains entity identifiers for joining with other datasets. Enables analysis and queries about the data domain.',
                    'schema': {
                        'columns': {
                            'id': {'type': 'INT'},
                            'username': {'type': 'VARCHAR'},
                            'email': {'type': 'VARCHAR'},
                            'password_hash': {'type': 'TEXT'},
                            'failed_login_attempts': {'type': 'INT'},
                            'force_password_renewal': {'type': 'BOOLEAN'},
                            'disabled': {'type': 'BOOLEAN'},
                        }
                    },
                    'keywords': ['system user', 'failed login attempts'],
                    'trigger_words': ['password hash about', 'password hash users', 'find password hash'],
                },
                {
                    'name': 'who_obesity',
                    'description': 'The proportion of the population of a country aged 15 and over who have a Body Mass Index of 30 or more, broken down between males and females. Data is crude estimate for the country as an average. Use fuzzy matching for country names.',
                    'schema': {
                        'columns': {
                            'country_name': {'type': 'TEXT'},
                            'iso_code': {'type': 'TEXT'},
                            'percent_of_population_that_are_obese_bmi_gt_30_for_both': {'type': 'DOUBLE'},
                            'percent_of_population_that_are_obese_bmi_gt_30_for_males': {'type': 'DOUBLE'},
                            'percent_of_population_that_are_obese_bmi_gt_30_for_females': {'type': 'DOUBLE'},
                        }
                    },
                    'keywords': [
                        'obesity',
                        'percent population that are obese bmi for males',
                        'percent population that are obese bmi for females',
                        'percent population that are obese bmi for both',
                    ],
                    'trigger_words': ['find obesity', 'who the proportion of the', 'who population of a', 'who crude estimate for the'],
                },
            ]
        }

        repaired = self.context_builder.repair_context_for_validation(context, persist=False)

        for table in repaired['tables']:
            self.assertGreaterEqual(
                len(table.get('keywords') or []), 5,
                f"REGRESSION: {table['name']} should have at least 5 keywords after whole-context repair, got {table.get('keywords')}"
            )
            self.assertGreaterEqual(
                len(table.get('trigger_words') or []), 5,
                f"REGRESSION: {table['name']} should have at least 5 trigger_words after whole-context repair, got {table.get('trigger_words')}"
            )
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_duplicate_word_patterns_cleaned(self):
        """REGRESSION TEST: Confirm duplicate word patterns are cleaned from trigger_words
        
        Original Problem: Warnings about duplicate word patterns (e.g., "test test data")
        Fix: Clean consecutive duplicate words in all trigger_words generation paths
        """
        # Test with data that will generate trigger_words with duplicates
        table = {
            'name': 'sugar_consumption_table',
            'description': 'Annual sugar consumption data per capita for countries worldwide',
            'schema': {'columns': {}},
            'keywords': ['sugar', 'consumption', 'annual', 'per capita', 'countries'],
            'trigger_words': ['test test data', 'show show results', 'sugar sugar consumption']  # Has duplicates
        }
        
        self.context_builder._apply_deterministic_finalisation_to_table(table, [])
        
        # Assertions - check that duplicates are cleaned
        for tw in table['trigger_words']:
            words = tw.lower().split()
            # Check for consecutive duplicates
            for i in range(len(words) - 1):
                self.assertNotEqual(words[i], words[i+1],
                    f"REGRESSION: Trigger word '{tw}' still has consecutive duplicate '{words[i]} {words[i+1]}'")
        
        # Also verify that cleaned versions exist
        # "test test data" should become "test data"
        # "show show results" should become "show results"
        # "sugar sugar consumption" should become "sugar consumption"
        cleaned_phrases = [tw.lower() for tw in table['trigger_words']]
        self.assertIn('test data', cleaned_phrases, 
            "REGRESSION: 'test test data' should be cleaned to 'test data'")
        self.assertIn('show results', cleaned_phrases,
            "REGRESSION: 'show show results' should be cleaned to 'show results'")
        self.assertIn('sugar consumption', cleaned_phrases,
            "REGRESSION: 'sugar sugar consumption' should be cleaned to 'sugar consumption'")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_keyword_quality_filtering_prevents_description_extraction(self):
        """REGRESSION TEST: Confirm keyword quality filtering prevents description-extracted single words
        
        Original Problem: Warnings about keywords extracted from descriptions
        Fix: Filter out single-word keywords that are just description words
        """
        table = {
            'name': 'test_table',
            'description': 'Annual consumption data for sugar and sweeteners per capita analysis',
            'schema': {'columns': {}},
            'keywords': ['annual', 'consumption', 'data', 'sugar', 'sweeteners'],  # All from description
            'trigger_words': []
        }
        
        self.context_builder._apply_deterministic_finalisation_to_table(table, [])
        
        # Assertions - check that single words from description are filtered
        desc_words = set(['annual', 'consumption', 'data', 'sugar', 'sweeteners', 'per', 'capita', 'analysis'])
        single_word_from_desc = []
        for kw in table['keywords']:
            kw_words = set(kw.lower().split())
            if len(kw_words) == 1:
                if kw.lower() in desc_words and kw.lower() not in ['sugar']:  # Allow domain-specific
                    single_word_from_desc.append(kw)
        
        # Should have filtered most single words from description
        # (Some may remain if needed to reach minimum 5, but should be minimized)
        self.assertLess(len(single_word_from_desc), len([k for k in table['keywords'] if ' ' not in k]),
            f"REGRESSION: Too many single-word keywords from description: {single_word_from_desc}")


if __name__ == '__main__':
    unittest.main()
