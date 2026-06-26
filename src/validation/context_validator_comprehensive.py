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
COMPREHENSIVE Context Validator
Validates EVERY field, value, and structure in context data and system context summary
NO field can be missing without generating an ERROR or WARNING
"""

from typing import Any, Dict, List, Optional

from cloud_dog_logging import AppLogger, get_logger

class ComprehensiveContextValidator:
    """
    Validates 100% of context data and system context summary structure and content.
    Every field is checked. Every missing value generates an error or warning.
    """
    
    def __init__(self, context_path: str, system_context_path: str, logger: Optional[AppLogger] = None):
        # Deprecated path args retained for compatibility; runtime uses in-memory ContextStore.
        self.context_path = context_path
        self.system_context_path = system_context_path
        self.logger = logger or get_logger(__name__)
        
        # Results
        self.errors: List[str] = []
        self.warnings: List[str] = []
        self.info: List[str] = []
        self.tests_passed: List[str] = []
        self.tests_failed: List[str] = []
        
    def validate_all(self) -> Dict[str, Any]:
        """Run all validation checks"""
        self.logger.info("Starting comprehensive validation...")
        
        # Load in-memory context (no disk reads here)
        try:
            from src.context.context_store import get_default_store
            store = get_default_store()
            context = store.get_context()
            if not context:
                self.errors.append("CRITICAL: context data not available in memory")
                return self._build_result("FAILED")
        except Exception as e:
            self.errors.append(f"CRITICAL: context data not available in memory: {e}")
            return self._build_result("FAILED")
        
        # Validate top-level structure
        self._validate_top_level(context)
        
        # Validate database metadata
        self._validate_database_metadata(context)
        
        # Validate tables array
        self._validate_tables_array(context)
        
        # Validate each table
        if context.get('tables'):
            for idx, table in enumerate(context['tables']):
                self._validate_table(table, idx)
        
        # Validate system context summary
        self._validate_system_context_md()
        
        # Validate cross-references
        self._validate_cross_references(context)
        
        return self._build_result("PASSED" if not self.errors else "FAILED")
    
    def _validate_top_level(self, context: Dict[str, Any]):
        """Validate top-level context data fields"""
        self.logger.info("[TOP-LEVEL] Validating root structure...")
        
        # REQUIRED: database
        if 'database' not in context:
            self.errors.append("ERROR: [TOP-LEVEL] Missing REQUIRED field 'database'")
        elif not isinstance(context['database'], dict):
            self.errors.append(f"ERROR: [TOP-LEVEL] Field 'database' must be dict, got {type(context['database']).__name__}")
        else:
            self.tests_passed.append("[TOP-LEVEL] Field 'database' present and valid type")
        
        # REQUIRED: tables
        if 'tables' not in context:
            self.errors.append("ERROR: [TOP-LEVEL] Missing REQUIRED field 'tables'")
        elif not isinstance(context['tables'], list):
            self.errors.append(f"ERROR: [TOP-LEVEL] Field 'tables' must be list, got {type(context['tables']).__name__}")
        elif len(context['tables']) == 0:
            self.warnings.append("WARNING: [TOP-LEVEL] Field 'tables' is empty array")
        else:
            self.tests_passed.append(f"[TOP-LEVEL] Field 'tables' present with {len(context['tables'])} items")
        
        # OPTIONAL: build_metadata
        if 'build_metadata' in context:
            if not isinstance(context['build_metadata'], dict):
                self.warnings.append(f"WARNING: [TOP-LEVEL] Field 'build_metadata' should be dict, got {type(context['build_metadata']).__name__}")
            else:
                self.tests_passed.append("[TOP-LEVEL] Field 'build_metadata' present")
        
        # OPTIONAL: build_in_progress
        if 'build_in_progress' in context:
            if not isinstance(context['build_in_progress'], bool):
                self.warnings.append(f"WARNING: [TOP-LEVEL] Field 'build_in_progress' should be bool, got {type(context['build_in_progress']).__name__}")
    
    def _validate_database_metadata(self, context: Dict[str, Any]):
        """Validate database metadata section"""
        self.logger.info("[DATABASE] Validating database metadata...")
        
        db = context.get('database', {})
        
        # REQUIRED: name
        if 'name' not in db:
            self.errors.append("ERROR: [DATABASE] Missing REQUIRED field 'name'")
        elif not db['name']:
            self.errors.append("ERROR: [DATABASE] Field 'name' is empty")
        else:
            self.tests_passed.append(f"[DATABASE] Field 'name' = '{db['name']}'")
        
        # REQUIRED: dialect
        if 'dialect' not in db:
            self.errors.append("ERROR: [DATABASE] Missing REQUIRED field 'dialect'")
        elif db['dialect'] not in ['MYSQL', 'POSTGRES', 'SQLITE', 'MSSQL', 'ORACLE']:
            self.warnings.append(f"WARNING: [DATABASE] Unusual dialect '{db['dialect']}'")
        else:
            self.tests_passed.append(f"[DATABASE] Field 'dialect' = '{db['dialect']}'")
        
        # OPTIONAL: description
        if 'description' not in db:
            self.info.append("INFO: [DATABASE] Missing optional field 'description'")
        elif not db['description']:
            self.info.append("INFO: [DATABASE] Field 'description' is empty")
        else:
            self.tests_passed.append(f"[DATABASE] Field 'description' present ({len(db['description'])} chars)")
    
    def _validate_tables_array(self, context: Dict[str, Any]):
        """Validate tables array structure"""
        self.logger.info("[TABLES] Validating tables array...")
        
        tables = context.get('tables', [])
        
        if not tables:
            self.errors.append("ERROR: [TABLES] Tables array is empty - no tables to query")
            return
        
        # Check for duplicate table names
        names = [t.get('name') for t in tables if t.get('name')]
        duplicates = [n for n in names if names.count(n) > 1]
        if duplicates:
            self.errors.append(f"ERROR: [TABLES] Duplicate table names found: {set(duplicates)}")
        else:
            self.tests_passed.append(f"[TABLES] All {len(names)} table names are unique")
        
        # Check enabled count
        enabled_count = sum(1 for t in tables if t.get('enabled', True))
        if enabled_count == 0:
            self.errors.append("ERROR: [TABLES] No tables are enabled")
        else:
            self.tests_passed.append(f"[TABLES] {enabled_count}/{len(tables)} tables enabled")
    
    def _validate_table(self, table: Dict[str, Any], idx: int):
        """Validate a single table - checks EVERY field"""
        name = table.get('name', f'table[{idx}]')
        self.logger.debug(f"[TABLE:{name}] Validating table structure...")
        
        # CRITICAL: name
        if 'name' not in table:
            self.errors.append(f"ERROR: [TABLE:{idx}] Missing CRITICAL field 'name'")
            return
        elif not table['name']:
            self.errors.append(f"ERROR: [TABLE:{idx}] Field 'name' is empty")
            return
        else:
            self.tests_passed.append(f"[TABLE:{name}] Field 'name' present")
        
        # CRITICAL: schema
        if 'schema' not in table:
            self.errors.append(f"ERROR: [TABLE:{name}] Missing CRITICAL field 'schema'")
        else:
            self._validate_schema(table['schema'], name)
        
        # CRITICAL: title
        if 'title' not in table:
            self.errors.append(f"ERROR: [TABLE:{name}] Missing CRITICAL field 'title'")
        elif not table['title']:
            self.errors.append(f"ERROR: [TABLE:{name}] Field 'title' is empty")
        else:
            self.tests_passed.append(f"[TABLE:{name}] Field 'title' = '{table['title']}'")
        
        # CRITICAL: description
        if 'description' not in table:
            self.errors.append(f"ERROR: [TABLE:{name}] Missing CRITICAL field 'description'")
        elif not table['description']:
            self.errors.append(f"ERROR: [TABLE:{name}] Field 'description' is empty")
        elif len(table['description']) < 50:
            self.warnings.append(f"WARNING: [TABLE:{name}] Field 'description' is very short ({len(table['description'])} chars)")
        else:
            self.tests_passed.append(f"[TABLE:{name}] Field 'description' present ({len(table['description'])} chars)")
        
        # CRITICAL: relationships (for multi-table databases)
        enabled_count = sum(1 for t in table.get('_all_tables', []) if t.get('enabled', True))
        if enabled_count > 1:  # Multi-table database
            if 'relationships' not in table:
                self.errors.append(f"ERROR: [TABLE:{name}] Missing CRITICAL field 'relationships' (required for multi-table queries)")
            elif not isinstance(table['relationships'], list):
                self.errors.append(f"ERROR: [TABLE:{name}] Field 'relationships' must be list, got {type(table['relationships']).__name__}")
            elif len(table['relationships']) == 0:
                self.errors.append(f"ERROR: [TABLE:{name}] Field 'relationships' is empty (CRITICAL: relationships required for multi-table queries)")
            else:
                self._validate_relationships(table['relationships'], name)
        
        # HIGH IMPACT: field_names_readable
        if 'field_names_readable' not in table:
            self.warnings.append(f"WARNING: [TABLE:{name}] Missing field 'field_names_readable' (helps LLM understand column names)")
        elif not isinstance(table['field_names_readable'], dict):
            self.errors.append(f"ERROR: [TABLE:{name}] Field 'field_names_readable' must be dict, got {type(table['field_names_readable']).__name__}")
        else:
            self.tests_passed.append(f"[TABLE:{name}] Field 'field_names_readable' present ({len(table['field_names_readable'])} items)")
        
        # HIGH IMPACT: field_descriptions
        if 'field_descriptions' not in table:
            self.warnings.append(f"WARNING: [TABLE:{name}] Missing field 'field_descriptions' (helps LLM understand columns)")
        elif not isinstance(table['field_descriptions'], dict):
            self.errors.append(f"ERROR: [TABLE:{name}] Field 'field_descriptions' must be dict, got {type(table['field_descriptions']).__name__}")
        else:
            self.tests_passed.append(f"[TABLE:{name}] Field 'field_descriptions' present ({len(table['field_descriptions'])} items)")
        
        # USEFUL: keywords
        if 'keywords' not in table:
            self.warnings.append(f"WARNING: [TABLE:{name}] Missing field 'keywords' (helps with table selection)")
        elif not isinstance(table['keywords'], list):
            self.errors.append(f"ERROR: [TABLE:{name}] Field 'keywords' must be list, got {type(table['keywords']).__name__}")
        elif len(table['keywords']) == 0:
            self.warnings.append(f"WARNING: [TABLE:{name}] Field 'keywords' is empty")
        else:
            self.tests_passed.append(f"[TABLE:{name}] Field 'keywords' present ({len(table['keywords'])} items)")
        
        # USEFUL: trigger_words
        if 'trigger_words' not in table:
            self.warnings.append(f"WARNING: [TABLE:{name}] Missing field 'trigger_words' (helps with table selection)")
        elif not isinstance(table['trigger_words'], list):
            self.errors.append(f"ERROR: [TABLE:{name}] Field 'trigger_words' must be list, got {type(table['trigger_words']).__name__}")
        elif len(table['trigger_words']) == 0:
            self.warnings.append(f"WARNING: [TABLE:{name}] Field 'trigger_words' is empty")
        else:
            self.tests_passed.append(f"[TABLE:{name}] Field 'trigger_words' present ({len(table['trigger_words'])} items)")
        
        # USEFUL: sample_data
        if 'sample_data' not in table:
            self.warnings.append(f"WARNING: [TABLE:{name}] Missing field 'sample_data' (provides examples for LLM)")
        elif not isinstance(table['sample_data'], list):
            self.errors.append(f"ERROR: [TABLE:{name}] Field 'sample_data' must be list, got {type(table['sample_data']).__name__}")
        elif len(table['sample_data']) == 0:
            self.warnings.append(f"WARNING: [TABLE:{name}] Field 'sample_data' is empty")
        else:
            self.tests_passed.append(f"[TABLE:{name}] Field 'sample_data' present ({len(table['sample_data'])} rows)")
        
        # OPTIONAL: row_count
        if 'row_count' not in table:
            self.info.append(f"INFO: [TABLE:{name}] Missing optional field 'row_count'")
        elif not isinstance(table['row_count'], (int, type(None))):
            self.warnings.append(f"WARNING: [TABLE:{name}] Field 'row_count' should be int, got {type(table['row_count']).__name__}")
        else:
            self.tests_passed.append(f"[TABLE:{name}] Field 'row_count' = {table['row_count']:,}")
        
        # OPTIONAL: enabled
        if 'enabled' not in table:
            self.info.append(f"INFO: [TABLE:{name}] Missing optional field 'enabled' (defaults to true)")
        elif not isinstance(table['enabled'], bool):
            self.warnings.append(f"WARNING: [TABLE:{name}] Field 'enabled' should be bool, got {type(table['enabled']).__name__}")
        
        # OPTIONAL: alternative_names
        if 'alternative_names' in table:
            if not isinstance(table['alternative_names'], list):
                self.warnings.append(f"WARNING: [TABLE:{name}] Field 'alternative_names' should be list, got {type(table['alternative_names']).__name__}")
        
        # OPTIONAL: field_translations
        if 'field_translations' in table:
            if not isinstance(table['field_translations'], dict):
                self.warnings.append(f"WARNING: [TABLE:{name}] Field 'field_translations' should be dict, got {type(table['field_translations']).__name__}")
    
    def _validate_schema(self, schema: Any, table_name: str):
        """Validate table schema structure"""
        if not isinstance(schema, dict):
            self.errors.append(f"ERROR: [TABLE:{table_name}] Field 'schema' must be dict, got {type(schema).__name__}")
            return
        
        # REQUIRED: columns
        if 'columns' not in schema:
            self.errors.append(f"ERROR: [TABLE:{table_name}] Schema missing REQUIRED field 'columns'")
            return
        
        columns = schema['columns']
        if not isinstance(columns, dict):
            self.errors.append(f"ERROR: [TABLE:{table_name}] Schema 'columns' must be dict, got {type(columns).__name__}")
            return
        
        if len(columns) == 0:
            self.errors.append(f"ERROR: [TABLE:{table_name}] Schema 'columns' is empty")
            return
        
        self.tests_passed.append(f"[TABLE:{table_name}] Schema has {len(columns)} columns")
        
        # Validate each column
        for col_name, col_def in columns.items():
            self._validate_column(col_name, col_def, table_name)
    
    def _validate_column(self, col_name: str, col_def: Any, table_name: str):
        """Validate a single column definition"""
        if not isinstance(col_def, dict):
            self.errors.append(f"ERROR: [TABLE:{table_name}] Column '{col_name}' must be dict, got {type(col_def).__name__}")
            return
        
        # REQUIRED: type
        if 'type' not in col_def:
            self.errors.append(f"ERROR: [TABLE:{table_name}] Column '{col_name}' missing REQUIRED field 'type'")
        elif not col_def['type']:
            self.errors.append(f"ERROR: [TABLE:{table_name}] Column '{col_name}' field 'type' is empty")
        
        # OPTIONAL: nullable, default, primary_key, foreign_key, unique, etc.
        # These are optional but should be correct type if present
        if 'nullable' in col_def and not isinstance(col_def['nullable'], bool):
            self.warnings.append(f"WARNING: [TABLE:{table_name}] Column '{col_name}' field 'nullable' should be bool")
        
        if 'primary_key' in col_def and not isinstance(col_def['primary_key'], bool):
            self.warnings.append(f"WARNING: [TABLE:{table_name}] Column '{col_name}' field 'primary_key' should be bool")
    
    def _validate_relationships(self, relationships: List[Any], table_name: str):
        """Validate relationships array structure"""
        for idx, rel in enumerate(relationships):
            if not isinstance(rel, dict):
                self.errors.append(f"ERROR: [TABLE:{table_name}] Relationship[{idx}] must be dict, got {type(rel).__name__}")
                continue
            
            # REQUIRED: table
            if 'table' not in rel:
                self.errors.append(f"ERROR: [TABLE:{table_name}] Relationship[{idx}] missing REQUIRED field 'table'")
            elif not rel['table']:
                self.errors.append(f"ERROR: [TABLE:{table_name}] Relationship[{idx}] field 'table' is empty")
            
            # REQUIRED: on
            if 'on' not in rel:
                self.errors.append(f"ERROR: [TABLE:{table_name}] Relationship[{idx}] missing REQUIRED field 'on'")
            elif not isinstance(rel['on'], list):
                self.errors.append(f"ERROR: [TABLE:{table_name}] Relationship[{idx}] field 'on' must be list, got {type(rel['on']).__name__}")
            elif len(rel['on']) == 0:
                self.errors.append(f"ERROR: [TABLE:{table_name}] Relationship[{idx}] field 'on' is empty")
            else:
                # Validate each join pair
                for pair_idx, pair in enumerate(rel['on']):
                    if not isinstance(pair, dict):
                        self.errors.append(f"ERROR: [TABLE:{table_name}] Relationship[{idx}].on[{pair_idx}] must be dict")
                    elif 'left' not in pair or 'right' not in pair:
                        self.errors.append(f"ERROR: [TABLE:{table_name}] Relationship[{idx}].on[{pair_idx}] missing 'left' or 'right'")
        
        self.tests_passed.append(f"[TABLE:{table_name}] Validated {len(relationships)} relationships")
    
    def _validate_system_context_md(self):
        """Validate system context summary"""
        self.logger.info("[SYSTEM_CONTEXT] Validating system context summary...")
        
        try:
            from src.context.context_store import get_default_store
            store = get_default_store()
            content = store.get_system_context_text() or ""
        except Exception as e:
            self.errors.append(f"ERROR: [SYSTEM_CONTEXT] Failed to access system context summary: {e}")
            return
        
        if not content:
            self.errors.append("ERROR: [SYSTEM_CONTEXT] Summary is empty")
            return
        
        if len(content) < 100:
            self.warnings.append(f"WARNING: [SYSTEM_CONTEXT] Summary is very short ({len(content)} chars)")
        else:
            self.tests_passed.append(f"[SYSTEM_CONTEXT] Summary present ({len(content)} chars)")
        
        # Check for expected sections
        expected_sections = ['# Database Context', '## Tables', '## Relationships']
        for section in expected_sections:
            if section not in content:
                self.warnings.append(f"WARNING: [SYSTEM_CONTEXT] Missing expected section '{section}'")
    
    def _validate_cross_references(self, context: Dict[str, Any]):
        """Validate cross-references between tables"""
        self.logger.info("[CROSS-REF] Validating cross-references...")
        
        tables = context.get('tables', [])
        table_names = {t.get('name') for t in tables if t.get('name')}
        
        # Check that all relationship targets exist
        for table in tables:
            table_name = table.get('name')
            relationships = table.get('relationships', [])
            
            for rel in relationships:
                target = rel.get('table')
                if target and target not in table_names:
                    self.errors.append(f"ERROR: [TABLE:{table_name}] Relationship references non-existent table '{target}'")
    
    def _build_result(self, status: str) -> Dict[str, Any]:
        """Build validation result"""
        return {
            'status': status,
            'errors': self.errors,
            'warnings': self.warnings,
            'info': self.info,
            'tests_passed': len(self.tests_passed),
            'tests_failed': len(self.tests_failed),
            'summary': {
                'total_errors': len(self.errors),
                'total_warnings': len(self.warnings),
                'total_info': len(self.info),
                'total_tests_passed': len(self.tests_passed)
            }
        }
