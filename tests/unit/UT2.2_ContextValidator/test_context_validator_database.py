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
Unit Tests for ContextValidator database-level validation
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


class TestContextValidatorDatabase(unittest.TestCase):
    """Test suite for database-level validation"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.logger = Mock()
        self.validator = ContextValidator(logger=self.logger)
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_database_section_missing(self):
        """Test that missing database section is detected"""
        context = {}
        
        self.validator._validate_database_level(context)
        
        errors = [e for e in self.validator.errors if 'database context section - MISSING' in e]
        self.assertGreater(len(errors), 0, "Missing database section should trigger error")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_database_section_invalid_type(self):
        """Test that invalid database section type is detected"""
        context = {'database': 'not a dict'}
        
        self.validator._validate_database_level(context)
        
        errors = [e for e in self.validator.errors if 'database context section - INVALID_TYPE' in e]
        self.assertGreater(len(errors), 0, "Invalid database section type should trigger error")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_database_dialect_missing(self):
        """Test that missing dialect is detected"""
        # Use a dict with some content but missing dialect (empty dict returns early)
        context = {'database': {'description': 'test'}}
        
        self.validator._validate_database_level(context)
        
        # Check for missing dialect error
        errors = [e for e in self.validator.errors if "required_field 'dialect'" in e and "MISSING" in e]
        self.assertGreater(len(errors), 0, "Missing dialect should trigger error")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_database_dialect_present(self):
        """Test that present dialect passes validation"""
        context = {'database': {'dialect': 'mysql'}}
        
        self.validator._validate_database_level(context)
        
        errors = [e for e in self.validator.errors if "required_field 'dialect' - MISSING" in e]
        self.assertEqual(len(errors), 0, "Present dialect should not trigger error")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_database_description_missing(self):
        """Test that missing description triggers warning"""
        context = {'database': {'dialect': 'mysql'}}
        
        self.validator._validate_database_level(context)
        
        warnings = [w for w in self.validator.warnings if "high_impact_field 'description' - MISSING" in w]
        self.assertGreater(len(warnings), 0, "Missing description should trigger warning")


if __name__ == '__main__':
    unittest.main()
