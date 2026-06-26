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
Unit Tests for ContextValidator table-level validation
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

from src.validation.context_validator import ContextValidator


class TestContextValidatorTable(unittest.TestCase):
    """Test suite for table-level validation"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.logger = Mock()
        self.validator = ContextValidator(logger=self.logger)
        self.validator._enabled_table_count = 2  # Set for relationship checks
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_table_name_missing(self):
        """Test that missing table name is detected"""
        table = {}
        
        self.validator._validate_table(table, 1, 1)
        
        errors = [e for e in self.validator.errors if "critical_field 'name' - MISSING" in e]
        self.assertGreater(len(errors), 0, "Missing table name should trigger error")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_table_description_missing(self):
        """Test that missing description is detected"""
        table = {
            'name': 'test_table',
            'schema': {'columns': {'col1': {'type': 'INTEGER'}}}
        }
        
        self.validator._validate_table(table, 1, 1)
        
        errors = [e for e in self.validator.errors if "high_impact_field 'description' - MISSING" in e]
        self.assertGreater(len(errors), 0, "Missing description should trigger error")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_table_description_too_short(self):
        """Test that too short description is detected"""
        table = {
            'name': 'test_table',
            'description': 'Short',
            'schema': {'columns': {'col1': {'type': 'INTEGER'}}}
        }
        
        self.validator._validate_table(table, 1, 1)
        
        errors = [e for e in self.validator.errors if "high_impact_field 'description' - TOO_SHORT" in e]
        self.assertGreater(len(errors), 0, "Too short description should trigger error")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_table_keywords_missing(self):
        """Test that missing keywords is detected"""
        table = {
            'name': 'test_table',
            'description': 'A' * 50,
            'schema': {'columns': {'col1': {'type': 'INTEGER'}}}
        }
        
        self.validator._validate_table(table, 1, 1)
        
        errors = [e for e in self.validator.errors if "critical_search_field 'keywords' - MISSING" in e]
        self.assertGreater(len(errors), 0, "Missing keywords should trigger error")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_table_keywords_low_count(self):
        """Test that low keyword count triggers warning"""
        table = {
            'name': 'test_table',
            'description': 'A' * 50,
            'keywords': ['kw1', 'kw2'],
            'schema': {'columns': {'col1': {'type': 'INTEGER'}}}
        }
        
        self.validator._validate_table(table, 1, 1)
        
        warnings = [w for w in self.validator.warnings if "critical_search_field 'keywords' - LOW_COUNT" in w]
        self.assertGreater(len(warnings), 0, "Low keyword count should trigger warning")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_table_trigger_words_missing(self):
        """Test that missing trigger_words is detected"""
        table = {
            'name': 'test_table',
            'description': 'A' * 50,
            'keywords': ['kw1', 'kw2', 'kw3', 'kw4', 'kw5'],
            'schema': {'columns': {'col1': {'type': 'INTEGER'}}}
        }
        
        self.validator._validate_table(table, 1, 1)
        
        errors = [e for e in self.validator.errors if "high_impact_field 'trigger_words' - MISSING" in e]
        self.assertGreater(len(errors), 0, "Missing trigger_words should trigger error")


if __name__ == '__main__':
    unittest.main()
