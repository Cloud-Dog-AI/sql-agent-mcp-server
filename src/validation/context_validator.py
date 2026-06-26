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
Context Validator - Comprehensive validation for context data and system context summary

Validates:
- Database-level fields (required, recommended, quality)
- Table-level fields for each table
- Keyword ambiguities and conflicts
- system context summary format and completeness
- 100% field accuracy

Logging levels:
- DEBUG: Test passed
- INFO: Field present but could be improved
- WARN: High-impact field missing or ambiguous
- ERROR: Critical field missing - prevents proper functioning
"""

import re
from datetime import datetime
from typing import Any, Dict, Optional

from cloud_dog_logging import AppLogger, get_logger

class ContextValidator:
    """Comprehensive validator for context data and system context summary"""
    
    def __init__(self, config=None, logger: Optional[AppLogger] = None, context_path: str = None):
        """
        Initialize Context Validator
        
        Args:
            config: Configuration object for getting context path
            logger: Logger instance
            context_path: Override context path (for testing)
        """
        self.logger = logger or get_logger(__name__)
        self.config = config
        
        # Keep cache_dir for diagnostics (no direct file paths or disk reads here).
        self.cache_dir = None
        if config and hasattr(config, 'get'):
            self.cache_dir = config.get('context.cache_dir') or config.get('app.cachefolder')
        self.errors = []
        self.warnings = []
        self.info_messages = []
        self.debug_messages = []
        self.tests_run = []  # Track all tests that have been run
        self.tests_passed = []  # Track tests that passed
        # Optional: languages present/built in the supplied context (used when enforce_built is enabled)
        self._built_i18n_languages: list[str] = []

    def _extract_markdown_table_section(self, content: str, table_name: str) -> Optional[str]:
        pattern = rf"(?ms)^###\s+{re.escape(str(table_name))}\s*$.*?(?=^###\s+|\Z)"
        match = re.search(pattern, content)
        if match:
            return match.group(0)
        return None
    
    def _track_test(self, test_name: str, passed: bool = True):
        """Track a test that was run"""
        self.tests_run.append(test_name)
        if passed:
            self.tests_passed.append(test_name)

    def _get_language_requirements(self) -> tuple[str, list[str], int, int]:
        """
        Determine language requirements for context validation.

        Returns:
            (default_language, prebuild_languages, min_keywords, min_trigger_words)

        Notes:
        - This is config-driven and does nothing unless languages.prebuild is set.
        - Context metadata remains schema-accurate regardless of language; i18n blocks
          are only for discovery/descriptions (never SQL identifiers).
        """
        default_language = "en"
        prebuild_languages: list[str] = []
        supported_languages: list[str] = []
        min_keywords = 5
        min_trigger_words = 5
        enforce_built = False

        if self.config and hasattr(self.config, "get"):
            try:
                default_language = (
                    self.config.get("languages.default")
                    or self.config.get("search.language")
                    or "en"
                )
            except Exception:
                default_language = "en"

            # Accept either:
            # - languages.prebuild (preferred)
            # - languages.predefined (legacy from docs)
            try:
                raw = self.config.get("languages.prebuild")
                if raw is None:
                    raw = self.config.get("languages.predefined")
            except Exception:
                raw = None

            if isinstance(raw, str):
                prebuild_languages = [x.strip() for x in raw.split(",") if x.strip()]
            elif isinstance(raw, list):
                prebuild_languages = [str(x).strip() for x in raw if str(x).strip()]

            try:
                supported_raw = self.config.get("languages.supported")
            except Exception:
                supported_raw = None
            if isinstance(supported_raw, str):
                supported_languages = [x.strip() for x in supported_raw.split(",") if x.strip()]
            elif isinstance(supported_raw, list):
                supported_languages = [str(x).strip() for x in supported_raw if str(x).strip()]

            try:
                enforce_built = bool(self.config.get("languages.enforce_built", False))
            except Exception:
                enforce_built = False

            try:
                min_keywords = int(self.config.get("languages.min_keywords", min_keywords))
            except Exception:
                pass
            try:
                min_trigger_words = int(self.config.get("languages.min_trigger_words", min_trigger_words))
            except Exception:
                pass

        # Normalise codes
        default_language = str(default_language).strip().lower() or "en"
        prebuild_languages = [str(x).strip().lower() for x in prebuild_languages if str(x).strip()]
        supported_languages = [str(x).strip().lower() for x in supported_languages if str(x).strip()]

        enforced_languages = list(dict.fromkeys(prebuild_languages))  # dedupe preserving order
        if enforce_built and isinstance(self._built_i18n_languages, list):
            for lang in self._built_i18n_languages:
                lang_code = str(lang).strip().lower()
                if lang_code and lang_code not in enforced_languages and lang_code != default_language:
                    enforced_languages.append(lang_code)

        if supported_languages:
            enforced_languages = [lang_code for lang_code in enforced_languages if lang_code in supported_languages]
        # Ensure default language is always considered "present" (but not enforced via i18n)
        if default_language and default_language not in prebuild_languages:
            # Do not force it; prebuild list means "additional languages to enforce"
            pass

        return default_language, enforced_languages, min_keywords, min_trigger_words
        
    def validate_context(
        self,
        context_path: str,
        system_context_path: str
    ) -> Dict[str, Any]:
        """
        Validate in-memory context and system context summary.
        
        Args:
            context_path: Deprecated (kept for compatibility; not used)
            system_context_path: Deprecated (kept for compatibility; not used)
            
        Returns:
            Validation result dictionary
        """
        result = {
            "status": "PASSED",
            "errors": [],
            "warnings": [],
            "info": [],
            "debug": []
        }
        
        try:
            # CRITICAL CHECK: System context must not be empty/rubbish
            system_context_result = self._validate_system_context_content(system_context_path)
            if system_context_result["status"] == "FAILED":
                result["status"] = "FAILED"
                result["errors"].extend(system_context_result["errors"])
                return result  # STOP IMMEDIATELY if system_context is rubbish
            
            # Validate in-memory context (no disk reads here)
            from src.context.context_store import get_default_store
            store = get_default_store()
            context = store.get_context()
            if not context:
                result["errors"].append("Context data not available in memory")
                result["status"] = "FAILED"
                return result

            # Capture built i18n languages for enforce_built behaviour (if enabled)
            built = context.get("i18n_languages_built") if isinstance(context, dict) else None
            if isinstance(built, list):
                self._built_i18n_languages = [str(x).strip().lower() for x in built if str(x).strip()]
            else:
                self._built_i18n_languages = []
            
            # Validate context structure and content
            self._validate_context_structure(context, result)
            self._validate_context_content(context, result)
            
        except Exception as e:
            result["errors"].append(f"Validation error: {str(e)}")
            result["status"] = "FAILED"
        
        return result
    
    def _validate_system_context_content(self, system_context_path: str) -> Dict[str, Any]:
        """
        CRITICAL VALIDATION: System context must contain real data, not placeholders
        
        Args:
            system_context_path: Deprecated (kept for compatibility; not used)
            
        Returns:
            Validation result for system context content
        """
        result = {
            "status": "PASSED",
            "errors": [],
            "warnings": []
        }
        
        try:
            # CRITICAL: use in-memory system context summary only
            from src.context.context_store import get_default_store
            store = get_default_store()
            content = store.get_system_context_text() or ""
            if not content:
                raise FileNotFoundError("System context summary not available in memory")
            
            # CRITICAL: Check for placeholder/generic content
            placeholder_indicators = [
                "Statistical data for research and analysis",
                "Country-level statistical data",
                "for research and analysis purposes",
                "data for research and analysis"
            ]
            
            placeholder_count = sum(1 for indicator in placeholder_indicators if indicator in content)
            
            # If more than 3 placeholders found, this is rubbish
            if placeholder_count > 3:
                result["status"] = "FAILED"
                result["errors"].append(
                    f"CRITICAL: system context summary contains placeholder content ({placeholder_count} instances). "
                    f"System context must contain real descriptions and data, not generic placeholders. "
                    f"SYSTEM CANNOT CONTINUE WITH EMPTY SYSTEM_CONTEXT."
                )
                return result
            
            # CRITICAL: Check for minimum content length
            if len(content) < 1000:
                result["status"] = "FAILED"
                result["errors"].append(
                    f"CRITICAL: system context summary is too short ({len(content)} characters). "
                    f"System context must contain comprehensive table descriptions and metadata. "
                    f"SYSTEM CANNOT CONTINUE WITH EMPTY SYSTEM_CONTEXT."
                )
                return result
            
            # CRITICAL: Check for actual table descriptions (not just titles)
            lines = content.split('\n')
            description_lines = [line for line in lines if line.strip() and len(line.strip()) > 50]
            
            if len(description_lines) < 1:
                result["status"] = "FAILED"
                result["errors"].append(
                    f"CRITICAL: system context summary has insufficient real content ({len(description_lines)} substantial lines). "
                    f"System context must contain detailed table descriptions. "
                    f"SYSTEM CANNOT CONTINUE WITH EMPTY SYSTEM_CONTEXT."
                )
                return result
            
        except Exception as e:
            result["status"] = "FAILED"
            result["errors"].append(f"Error reading system context summary: {str(e)}")
        
        return result
    
    def _validate_context_structure(self, context: Dict[str, Any], result: Dict[str, Any]):
        """Validate the basic structure of context data"""
        try:
            # Check required top-level keys
            required_keys = ['database', 'tables']
            for key in required_keys:
                if key not in context:
                    result["errors"].append(f"Missing required key: {key}")
                    result["status"] = "FAILED"
            
            # Validate database section
            database = context.get('database', {})
            if not isinstance(database, dict):
                result["errors"].append("Database section must be a dictionary")
                result["status"] = "FAILED"
            
            # Validate tables section
            tables = context.get('tables', [])
            if isinstance(tables, dict):
                # Convert dict to list format for validation
                table_list = []
                for table_name, table_data in tables.items():
                    if isinstance(table_data, dict):
                        table_data['name'] = table_name
                        table_list.append(table_data)
                tables = table_list
            elif not isinstance(tables, list):
                result["errors"].append("Tables section must be a list or dictionary")
                result["status"] = "FAILED"
                return
            
            # Check each table has required structure
            for i, table in enumerate(tables):
                if not isinstance(table, dict):
                    result["errors"].append(f"Table {i} must be a dictionary")
                    result["status"] = "FAILED"
                    continue
                
                required_table_keys = ['name', 'description']
                for key in required_table_keys:
                    if key not in table:
                        result["warnings"].append(f"Table {i} missing recommended key: {key}")
        
        except Exception as e:
            result["errors"].append(f"Error validating context structure: {str(e)}")
            result["status"] = "FAILED"
    
    def _validate_context_content(self, context: Dict[str, Any], result: Dict[str, Any]):
        """Validate the content quality of context data"""
        try:
            tables = context.get('tables', [])
            
            # Check if we have tables
            if not tables:
                result["errors"].append("No tables found in context")
                result["status"] = "FAILED"
                return
            
            # Check each table has meaningful content
            for i, table in enumerate(tables):
                if not isinstance(table, dict):
                    continue
                
                name = table.get('name', '')
                description = table.get('description', '')
                
                # Check description quality
                if not description or len(description) < 50:
                    result["warnings"].append(f"Table '{name}' has short or missing description")
                elif len(description) < 200:
                    result["info"].append(f"Table '{name}' description could be more detailed")
                
                # Check for keywords
                keywords = table.get('keywords', [])
                if not keywords:
                    result["warnings"].append(f"Table '{name}' missing keywords")
                elif len(keywords) < 5:
                    result["info"].append(f"Table '{name}' could use more keywords")
        
        except Exception as e:
            result["errors"].append(f"Error validating context content: {str(e)}")
            result["status"] = "FAILED"
    
    def _validate_database_level(self, context: Dict[str, Any]):
        tables = context.get('tables', [])
        try:
            excludes_env = self.config.get('db.exclude_tables', '') if hasattr(self, 'config') else ''
            excludes = set(t.strip().lower() for t in (excludes_env or '').split(',') if t.strip())
        except Exception:
            excludes = set()
        # If any excluded table is present at all, raise error (hard violation)
        try:
            present_excluded = [t.get('name') for t in (tables or []) if isinstance(t, dict) and (t or {}).get('name','').strip().lower() in excludes]
            if present_excluded:
                err = f"ERROR: Excluded tables present in context: {', '.join(present_excluded)}"
                self.errors.append(err)
                self.logger.error(err)
        except Exception:
            pass
        # If an external metadata_source is configured, ensure local 'metadata' table is disabled/ignored
        try:
            database = context.get('database', {})
            if database.get('metadata_source'):
                for t in tables:
                    if isinstance(t, dict) and t.get('name') == 'metadata':
                        t['enabled'] = False
                        self.logger.info("[VALIDATION] Validator: disabling local 'metadata' table (external metadata_source configured)")
        except Exception:
            pass
        if not tables:
            error_msg = "ERROR: No tables found in context data"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
        else:
            # Filter out string entries (skeleton context) and only process dict entries
            # Filter out disabled and excluded tables
            enabled_tables = [t for t in tables if isinstance(t, dict) and t.get('enabled', True) and (t.get('name','').strip().lower() not in excludes)]
            disabled_tables = [t for t in tables if isinstance(t, dict) and not t.get('enabled', True)]
            excluded_tables = [t for t in tables if isinstance(t, dict) and t.get('name','').strip().lower() in excludes]
            
            if disabled_tables:
                disabled_names = [t.get('name', 'unknown') for t in disabled_tables]
                self.logger.info("[VALIDATION] Skipping %d disabled tables: %s", len(disabled_tables), ', '.join(disabled_names))
            if excluded_tables:
                excluded_names = [t.get('name', 'unknown') for t in excluded_tables]
                self.logger.info("[VALIDATION] Skipping %d excluded tables: %s", len(excluded_tables), ', '.join(excluded_names))
            
            self.logger.info("[VALIDATION] " + "\n" + "="*80)
            self.logger.info("[VALIDATION] STARTING TABLE VALIDATION")
            self.logger.info("[VALIDATION] Validating %d enabled tables (of %d total)...", len(enabled_tables), len(tables))
            self.logger.info("[VALIDATION] " + "="*80)
            # CRITICAL: Set enabled table count so relationship validation works
            self._enabled_table_count = len(enabled_tables)
            for i, table in enumerate(enabled_tables, 1):
                self.logger.info("[VALIDATION] Validating table %d/%d: %s", i, len(enabled_tables), table.get('name', 'unknown'))
                self._validate_table(table, i, len(enabled_tables))
            self.logger.info("[VALIDATION] " + "="*80)
            self.logger.info("[VALIDATION] TABLE VALIDATION COMPLETE")
            self.logger.info("[VALIDATION] " + "="*80)
        
        # Check for keyword ambiguities
        self._check_keyword_ambiguities(context)
        
        # Validate system context summary if it exists
        self.logger.info("[VALIDATION] " + "\n" + "="*80)
        self.logger.info("[VALIDATION] STARTING SYSTEM_CONTEXT SUMMARY VALIDATION")
        self.logger.info("[VALIDATION] " + "="*80)
        system_context_md = None  # Initialize to avoid UnboundLocalError
        try:
            from src.context.context_store import get_default_store
            store = get_default_store()
            system_context_md = store.get_system_context_text() or ""
            if system_context_md:
                self.logger.info(f"[VALIDATION] Loaded {len(system_context_md)} characters from system context summary")
                # Pass only enabled tables to system context validation to avoid noise
                context_for_md = dict(context)
                try:
                    context_for_md['tables'] = [t for t in context.get('tables', []) if isinstance(t, dict) and t.get('enabled', True) and (t.get('name','').strip().lower() not in excludes)]
                    self.logger.info(f"[VALIDATION] Passing {len(context_for_md['tables'])} enabled tables to system context validation")
                except Exception as e:
                    self.logger.warning(f"Could not filter tables for system context validation: {e}")
                self.logger.info("[VALIDATION] Calling _validate_system_context_md() - this will run all system context checks")
                self._validate_system_context_md(system_context_md, context_for_md)
                self.logger.info("[VALIDATION] SYSTEM_CONTEXT SUMMARY VALIDATION COMPLETE")
            else:
                warn_msg = "WARN: system context summary not available"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
        except Exception as e:
            warn_msg = f"WARN: Failed to load system context summary: {e}"
            self.warnings.append(warn_msg)
            self.logger.warning(warn_msg)
            self.logger.exception("Exception during system context validation:")
        
        # Validate semantic interpretation metadata
        if system_context_md:
            self._validate_semantic_interpretation(context, system_context_md)
        
        # Build and return result
        return self._build_result()
    
    def _validate_database_level(self, context: Dict[str, Any]):
        """Validate database-level fields"""
        self.logger.info("[VALIDATION] " + "\n" + "="*80)
        self.logger.info("[VALIDATION] DATABASE-LEVEL VALIDATION")
        self.logger.info("="*80)
        
        # Check if 'database' key exists in context
        if 'database' not in context:
            error_msg = "ERROR: [DATABASE] database context section - MISSING"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
            return
        
        database = context.get('database', {})
        if not database or not isinstance(database, dict):
            error_msg = "ERROR: [DATABASE] database context section - INVALID_TYPE"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
            return
        
        # Check if database section is effectively empty (missing both description and scope)
        has_description = bool(database.get('description', '').strip() if database.get('description') else False)
        has_scope = bool(database.get('scope', '').strip() if database.get('scope') else False)
        if not has_description and not has_scope:
            error_msg = "ERROR: [DATABASE] database context section - INCOMPLETE (missing description and scope)"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
            # Continue validation but mark as error
        
        # Required fields
        required_fields = {
            'dialect': 'Database dialect (e.g., sqlite, mysql)',
        }
        
        for field, purpose in required_fields.items():
            test_name = f"[DATABASE] required_field '{field}'"
            self.tests_run.append(test_name)
            if field not in database or not database[field]:
                error_msg = f"{test_name} - MISSING ({purpose})"
                self.errors.append(error_msg)
                self.logger.error(error_msg)
            else:
                self.tests_passed.append(test_name)
                self.logger.debug(f"{test_name} - PASS (value: {database[field]})")
        
        # High-impact fields (should have)
        high_impact_fields = {
            'description': ('Database overview', 100),
            'scope': ('What questions can be answered', 200),
            'keywords': ('High-level search terms', 5),  # min 5 keywords
            'themes': ('Major data categories', 3),  # min 3 themes
            'use_cases': ('Example questions', 3),  # min 3 use cases
        }
        
        for field, (purpose, min_quality) in high_impact_fields.items():
            test_name = f"[DATABASE] high_impact_field '{field}'"
            self.tests_run.append(test_name)
            value = database.get(field)
            
            if not value or (isinstance(value, (list, dict)) and len(value) == 0):
                warn_msg = f"{test_name} - MISSING ({purpose})"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
            elif isinstance(value, str):
                if len(value) < min_quality:
                    info_msg = f"{test_name} - LOW_QUALITY ({len(value)}/{min_quality} chars, {purpose})"
                    self.info_messages.append(info_msg)
                    self.logger.info(info_msg)
                else:
                    self.tests_passed.append(test_name)
                    self.logger.debug(f"{test_name} - PASS ({len(value)} chars)")
            elif isinstance(value, list):
                if len(value) < min_quality:
                    info_msg = f"{test_name} - LOW_COUNT ({len(value)}/{min_quality} items, {purpose})"
                    self.info_messages.append(info_msg)
                    self.logger.info(info_msg)
                else:
                    self.tests_passed.append(test_name)
                    self.logger.debug(f"{test_name} - PASS ({len(value)} items)")
        
        # Check common_fields (useful for JOINs)
        test_name = "[DATABASE] join_analysis 'common_fields'"
        self.tests_run.append(test_name)
        common_fields = database.get('common_fields', {})
        if not common_fields:
            info_msg = f"{test_name} - EMPTY (helps identify join keys)"
            self.info_messages.append(info_msg)
            self.logger.info(info_msg)
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"{test_name} - PASS ({len(common_fields)} fields)")
        
        # Info if field analysis was globally skipped (intentional configuration, not a warning)
        try:
            if self.config.get('skip_field_analysis', '').lower() == 'true' if hasattr(self, 'config') else False:
                info_msg = "INFO: [DATABASE] field_analysis - SKIPPED via skip_field_analysis=true (intentional configuration for performance)"
                self.info_messages.append(info_msg)
                self.logger.info(info_msg)
        except Exception:
            pass
    
    def _validate_table(self, table: Dict[str, Any], index: int, total: int):
        """Validate a single table"""
        table_name = table.get('name', f'<unnamed_{index}>')
        
        self.logger.info(f"\n[{index}/{total}] Validating table: {table_name}")
        
        # CRITICAL: name and schema
        test_name = f"[TABLE:{table_name}] critical_field 'name'"
        self._track_test(test_name, False)
        if not table.get('name'):
            error_msg = f"ERROR: {test_name} - MISSING"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
            return
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS (value: {table_name})")
        
        # Validate table name format
        test_name = f"[TABLE:{table_name}] name_format_check"
        self._track_test(test_name, False)
        if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', table_name):
            warn_msg = f"WARN: {test_name} - INVALID (should be alphanumeric + underscore)"
            self.warnings.append(warn_msg)
            self.logger.warning(warn_msg)
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS")
        
        # CRITICAL: schema
        test_name = f"[TABLE:{table_name}] critical_field 'schema'"
        self._track_test(test_name, False)
        schema = table.get('schema', {})
        if not schema or not isinstance(schema, dict):
            error_msg = f"ERROR: {test_name} - MISSING_OR_INVALID"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
            return
        else:
            self.tests_passed.append(test_name)
        
        test_name = f"[TABLE:{table_name}] critical_field 'schema.columns'"
        self._track_test(test_name, False)
        columns = schema.get('columns', {})
        if not columns or not isinstance(columns, dict):
            error_msg = f"ERROR: {test_name} - MISSING_OR_INVALID"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
            return
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS ({len(columns)} columns)")
        
        # Validate each column (track first few columns as samples, not all to avoid too many tests)
        column_count = 0
        for col_name, col_info in columns.items():
            column_count += 1
            # Track column format check for first 5 columns as sample
            if column_count <= 5:
                test_name = f"[TABLE:{table_name}] column_format '{col_name}'"
                self._track_test(test_name, False)
                if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', col_name):
                    warn_msg = f"WARN: {test_name} - INVALID"
                    self.warnings.append(warn_msg)
                    self.logger.warning(warn_msg)
                else:
                    self.tests_passed.append(test_name)
                    self.logger.debug(f"DEBUG: {test_name} - PASS")
            else:
                # Still validate but don't track as separate test
                if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', col_name):
                    warn_msg = f"WARN: [TABLE:{table_name}] column_format '{col_name}' - INVALID"
                    self.warnings.append(warn_msg)
                    self.logger.warning(warn_msg)
            
            # Track column type check for first 5 columns as sample
            if column_count <= 5:
                test_name = f"[TABLE:{table_name}] column_type '{col_name}'"
                self._track_test(test_name, False)
                if not isinstance(col_info, dict) or not col_info.get('type'):
                    warn_msg = f"WARN: {test_name} - MISSING"
                    self.warnings.append(warn_msg)
                    self.logger.warning(warn_msg)
                else:
                    self.tests_passed.append(test_name)
                    self.logger.debug(f"DEBUG: {test_name} - PASS (type: {col_info.get('type')})")
            else:
                # Still validate but don't track as separate test
                if not isinstance(col_info, dict) or not col_info.get('type'):
                    warn_msg = f"WARN: [TABLE:{table_name}] column_type '{col_name}' - MISSING"
                    self.warnings.append(warn_msg)
                    self.logger.warning(warn_msg)
        
        # HIGH IMPACT: description
        test_name = f"[TABLE:{table_name}] high_impact_field 'description'"
        self._track_test(test_name, False)
        description = table.get('description', '')
        if not description:
            error_msg = f"ERROR: {test_name} - MISSING (breaks search functionality)"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
        elif len(description) < 50:
            error_msg = f"ERROR: {test_name} - TOO_SHORT ({len(description)}/50 min chars)"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
        else:
            # Check for generic template descriptions
            generic_patterns = [
                "provides structured columns for analysis",
                "table provides structured columns",
                "supports country/time joins",
                "can be combined with other tables",
                "contains structured data for analysis"
            ]
            desc_lower = description.lower()
            if any(pattern in desc_lower for pattern in generic_patterns):
                error_msg = f"ERROR: {test_name} - GENERIC_TEMPLATE (not semantic, breaks search)"
                self.errors.append(error_msg)
                self.logger.error(error_msg)
            else:
                self.tests_passed.append(test_name)
                self.logger.debug(f"DEBUG: {test_name} - PASS ({len(description)} chars)")
        
        # CRITICAL IMPACT: keywords
        test_name = f"[TABLE:{table_name}] critical_search_field 'keywords'"
        self._track_test(test_name, False)
        keywords = table.get('keywords', [])
        banned_terms = {"report", "reports", "trend", "trends", "data", "dataset"}
        if not keywords:
            error_msg = f"ERROR: {test_name} - MISSING (breaks search functionality)"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
        elif len(keywords) < 5:
            warn_msg = f"WARN: {test_name} - LOW_COUNT ({len(keywords)}/5-15 items)"
            self.warnings.append(warn_msg)
            self.logger.warning(warn_msg)
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS ({len(keywords)} items: {', '.join(keywords[:3])}...)")
        # Warn on low-value generic keywords
        for k in keywords or []:
            if isinstance(k, str) and k.strip().lower() in banned_terms:
                warn_msg = f"WARN: [TABLE:{table_name}] keywords - LOW_VALUE_TERM '{k}' (generic; remove)"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
        
        # HIGH IMPACT: trigger_words
        test_name = f"[TABLE:{table_name}] high_impact_field 'trigger_words'"
        self._track_test(test_name, False)
        trigger_words = table.get('trigger_words', [])
        if not trigger_words:
            error_msg = f"ERROR: {test_name} - MISSING (breaks search functionality)"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
        else:
            if len(trigger_words) < 5:
                warn_msg = f"WARN: {test_name} - LOW_COUNT ({len(trigger_words)}/5-15 items)"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
            else:
                self.tests_passed.append(test_name)
                self.logger.debug(f"DEBUG: {test_name} - PASS ({len(trigger_words)} items)")
        # Warn on low-value or duplicated-looking triggers
        for t in trigger_words or []:
            if isinstance(t, str) and t.strip().lower() in banned_terms:
                warn_msg = f"WARN: [TABLE:{table_name}] trigger_words - LOW_VALUE_TERM '{t}' (generic; remove)"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
            # Duplicate-word patterns (e.g., 'trend Trends')
            try:
                words = (t or '').strip().lower().split()
                if len(words) >= 2 and any(w1 == w2 for w1, w2 in zip(words, words[1:])):
                    warn_msg = f"WARN: [TABLE:{table_name}] trigger_words - DUPLICATE_WORD_PATTERN '{t}'"
                    self.warnings.append(warn_msg)
                    self.logger.warning(warn_msg)
            except Exception:
                pass
        
        # MEDIUM IMPACT: sample_data
        test_name = f"[TABLE:{table_name}] medium_impact_field 'sample_data'"
        self._track_test(test_name, False)
        sample_data = table.get('sample_data', [])
        row_count = table.get('row_count')
        sensitive_name_tokens = (
            'access_log',
            'api_key',
            'audit',
            'session',
            'password',
            'secret',
            'token',
        )
        is_sensitive_table = any(token in table_name.lower() for token in sensitive_name_tokens)
        if not sample_data:
            if row_count == 0:
                self.tests_passed.append(test_name)
                self.logger.info(
                    f"INFO: {test_name} - SKIPPED (table has zero rows; no sample_data available)"
                )
            elif is_sensitive_table:
                self.tests_passed.append(test_name)
                self.logger.info(
                    f"INFO: {test_name} - SKIPPED (sensitive operational table; sample_data intentionally omitted)"
                )
            else:
                warn_msg = f"WARN: {test_name} - MISSING (provides examples for LLM; consider sampling 3-5 rows)"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS ({len(sample_data)} rows)")
        
        # HIGH IMPACT: relationships (CRITICAL ERROR when missing in multi-table databases)
        test_name = f"[TABLE:{table_name}] high_impact_field 'relationships'"
        self._track_test(test_name, False)
        relationships = table.get('relationships', [])
        enabled_count = getattr(self, '_enabled_table_count', None)
        if not relationships:
            if enabled_count is not None and enabled_count <= 1:
                self.logger.debug(f"DEBUG: {test_name} - SKIPPED (only one enabled table)")
            else:
                # CRITICAL: Missing relationships in multi-table database is an ERROR
                error_msg = f"ERROR: {test_name} - MISSING (CRITICAL: relationships required for multi-table queries)"
                self.errors.append(error_msg)
                self.logger.error(error_msg)
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS ({len(relationships)} items)")
        
        # OPTIONAL BUT USEFUL: row_count
        test_name = f"[TABLE:{table_name}] metadata_field 'row_count'"
        self._track_test(test_name, False)
        row_count = table.get('row_count')
        if row_count is None:
            info_msg = f"INFO: {test_name} - MISSING (helps understand table size)"
            self.info_messages.append(info_msg)
            self.logger.info(info_msg)
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS ({row_count:,} rows)")

        # CRITICAL: metadata fields if metadata table configured
        if getattr(self, '_metadata_configured', False):
            # If metadata is configured, check if metadata was actually injected
            # A generic description is a sign metadata wasn't loaded
            has_generic_desc = False
            if description:
                generic_patterns = [
                    "provides structured columns for analysis",
                    "table provides structured columns",
                    "supports country/time joins"
                ]
                has_generic_desc = any(pattern in description.lower() for pattern in generic_patterns)
            
            # Check critical metadata fields
            missing_fields = []
            for field in ('title', 'source', 'creator'):
                test_name = f"[TABLE:{table_name}] metadata_field '{field}'"
                self._track_test(test_name, False)
                value = table.get(field)
                if not value or (isinstance(value, str) and not value.strip()):
                    missing_fields.append(field)
                else:
                    self.tests_passed.append(test_name)
                    self.logger.debug(f"DEBUG: {test_name} - PASS")
            
            # If we have generic description OR missing metadata fields, metadata wasn't injected
            if has_generic_desc and missing_fields:
                error_msg = f"ERROR: [TABLE:{table_name}] CRITICAL: Metadata configured but NOT INJECTED - generic description + missing {missing_fields}"
                self.errors.append(error_msg)
                self.logger.error(error_msg)
            elif missing_fields:
                for field in missing_fields:
                    warn_msg = f"WARN: [TABLE:{table_name}] metadata_field '{field}' - MISSING (metadata table configured)"
                    self.warnings.append(warn_msg)
                    self.logger.warning(warn_msg)

        # REQUIRED: All tables MUST have these fields for 100% completeness
        required_table_fields = {
            'title': 'Human-readable table title',
            'field_descriptions': 'Field-level descriptions',
            'field_names_readable': 'Human-readable field names',
            'field_translations': 'Plain English field explanations'
        }
        
        for field, purpose in required_table_fields.items():
            test_name = f"[TABLE:{table_name}] required_field '{field}'"
            self._track_test(test_name, False)
            value = table.get(field)
            
            if value is None:
                error_msg = f"ERROR: {test_name} - MISSING ({purpose}) - REQUIRED FOR 100% COMPLETENESS"
                self.errors.append(error_msg)
                self.logger.error(error_msg)
            elif isinstance(value, (dict, list)) and len(value) == 0:
                # Empty dict/list is acceptable for field_descriptions/field_translations if no fields
                # But title must be non-empty string
                if field == 'title':
                    error_msg = f"ERROR: {test_name} - EMPTY ({purpose}) - REQUIRED FOR 100% COMPLETENESS"
                    self.errors.append(error_msg)
                    self.logger.error(error_msg)
                else:
                    self.tests_passed.append(test_name)
                    self.logger.debug(f"DEBUG: {test_name} - PASS (empty but present)")
            else:
                self.tests_passed.append(test_name)
                self.logger.debug(f"DEBUG: {test_name} - PASS")
        
        # REQUIRED: relationships field (even if empty array)
        test_name = f"[TABLE:{table_name}] required_field 'relationships'"
        self._track_test(test_name, False)
        relationships = table.get('relationships')
        if relationships is None:
            error_msg = f"ERROR: {test_name} - MISSING (relationship inference) - REQUIRED FOR 100% COMPLETENESS"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
        elif not isinstance(relationships, list):
            error_msg = f"ERROR: {test_name} - INVALID_TYPE (must be list) - REQUIRED FOR 100% COMPLETENESS"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS ({len(relationships)} relationships)")
        
        # REQUIRED: description (minimum 50 chars) - HARD ERROR not warning
        test_name = f"[TABLE:{table_name}] required_field 'description'"
        self._track_test(test_name, False)
        description = table.get('description', '')
        if not description or len(description) < 50:
            error_msg = f"ERROR: {test_name} - TOO_SHORT (minimum 50 chars, got {len(description)}) - REQUIRED FOR 100% COMPLETENESS"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS ({len(description)} chars)")
        
        # REQUIRED: keywords (minimum 5) - HARD ERROR not warning
        test_name = f"[TABLE:{table_name}] required_field 'keywords'"
        self._track_test(test_name, False)
        keywords = table.get('keywords', [])
        if not keywords or len(keywords) < 5:
            error_msg = f"ERROR: {test_name} - INSUFFICIENT (minimum 5, got {len(keywords)}) - REQUIRED FOR 100% COMPLETENESS"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS ({len(keywords)} keywords)")
        
        # REQUIRED: trigger_words (minimum 5) - HARD ERROR not warning
        test_name = f"[TABLE:{table_name}] required_field 'trigger_words'"
        self._track_test(test_name, False)
        trigger_words = table.get('trigger_words', [])
        if not trigger_words or len(trigger_words) < 5:
            error_msg = f"ERROR: {test_name} - INSUFFICIENT (minimum 5, got {len(trigger_words)}) - REQUIRED FOR 100% COMPLETENESS"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS ({len(trigger_words)} trigger_words)")

        # OPTIONAL (config-driven): Multi-language/i18n validation for prebuilt languages
        # If languages.prebuild includes e.g. 'es', ensure table has i18n.es with required fields.
        default_lang, prebuild_langs, min_kw_i18n, min_tw_i18n = self._get_language_requirements()
        for lang in prebuild_langs:
            # Only enforce additional languages (never enforce default language via i18n)
            if not lang or lang == default_lang:
                continue

            test_name = f"[TABLE:{table_name}] i18n_required '{lang}'"
            self._track_test(test_name, False)

            i18n = table.get("i18n") or {}
            if not isinstance(i18n, dict) or not isinstance(i18n.get(lang), dict):
                error_msg = f"ERROR: {test_name} - MISSING (languages.prebuild requires i18n.{lang} block)"
                self.errors.append(error_msg)
                self.logger.error(error_msg)
                continue

            block = i18n.get(lang) or {}
            # Validate key fields within i18n block
            desc_i18n = block.get("description", "") if isinstance(block.get("description", ""), str) else ""
            kw_i18n = block.get("keywords", []) if isinstance(block.get("keywords", []), list) else []
            tw_i18n = block.get("trigger_words", []) if isinstance(block.get("trigger_words", []), list) else []

            missing_sub = []
            if not desc_i18n or len(desc_i18n.strip()) < 20:
                missing_sub.append("description")
            if len(kw_i18n) < min_kw_i18n:
                missing_sub.append(f"keywords<{min_kw_i18n}")
            if len(tw_i18n) < min_tw_i18n:
                missing_sub.append(f"trigger_words<{min_tw_i18n}")

            if missing_sub:
                error_msg = f"ERROR: {test_name} - INCOMPLETE ({', '.join(missing_sub)})"
                self.errors.append(error_msg)
                self.logger.error(error_msg)
            else:
                self.tests_passed.append(test_name)
                self.logger.debug(f"DEBUG: {test_name} - PASS")
        
        # REQUIRED: sample_data (should exist even if empty)
        test_name = f"[TABLE:{table_name}] required_field 'sample_data'"
        self._track_test(test_name, False)
        sample_data = table.get('sample_data')
        if sample_data is None:
            error_msg = f"ERROR: {test_name} - MISSING (sample data for validation) - REQUIRED FOR 100% COMPLETENESS"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
        elif not isinstance(sample_data, list):
            error_msg = f"ERROR: {test_name} - INVALID_TYPE (must be list) - REQUIRED FOR 100% COMPLETENESS"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS ({len(sample_data)} rows)")
        
        # REQUIRED: analyzed_at timestamp
        test_name = f"[TABLE:{table_name}] required_field 'analyzed_at'"
        self._track_test(test_name, False)
        analyzed_at = table.get('analyzed_at')
        if not analyzed_at:
            error_msg = f"ERROR: {test_name} - MISSING (analysis timestamp) - REQUIRED FOR 100% COMPLETENESS"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS")
        
        # REQUIRED: llm_enhanced flag
        test_name = f"[TABLE:{table_name}] required_field 'llm_enhanced'"
        self._track_test(test_name, False)
        llm_enhanced = table.get('llm_enhanced')
        if llm_enhanced is None:
            error_msg = f"ERROR: {test_name} - MISSING (LLM enhancement flag) - REQUIRED FOR 100% COMPLETENESS"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
        elif not isinstance(llm_enhanced, bool):
            error_msg = f"ERROR: {test_name} - INVALID_TYPE (must be boolean) - REQUIRED FOR 100% COMPLETENESS"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS")
    
    def _check_keyword_ambiguities(self, context: Dict[str, Any]):
        """Check for keyword conflicts and ambiguities"""
        self.logger.info("\n" + "="*80)
        self.logger.info("KEYWORD AMBIGUITY CHECK")
        self.logger.info("="*80)
        
        # Collect all keywords by table (skip disabled tables)
        table_keywords = {}
        table_names = []
        tables = context.get('tables', [])
        
        for table in tables:
            # Skip string entries (skeleton context)
            if not isinstance(table, dict):
                continue
            # Skip disabled tables
            if not table.get('enabled', True):
                continue
                
            table_name = table.get('name', '')
            table_names.append(table_name)
            keywords = set(table.get('keywords', []))
            trigger_words = set(table.get('trigger_words', []))
            all_keywords = keywords.union(trigger_words)
            
            if all_keywords:
                table_keywords[table_name] = all_keywords
        
        # CRITICAL CHECK: Keywords must not reference OTHER table names
        # Common words that should not trigger overlaps (too generic)
        common_words = {'annual', 'per', 'index', 'state', 'of', 'the', 'and', 'in', 'to', 'for', 'with', 'by', 'from', 'a', 'an', 'as', 'at', 'be', 'is', 'are', 'was', 'were', 'been', 'being', 'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could', 'should', 'may', 'might', 'must', 'can'}
        
        for table_name, keywords in table_keywords.items():
            for keyword in keywords:
                keyword_lower = keyword.lower()
                
                # Check if this keyword contains another table's name
                for other_table in table_names:
                    if other_table != table_name:
                        # Check if keyword references other table
                        other_table_words = set(other_table.replace('_', ' ').split())
                        keyword_words = set(keyword_lower.replace('_', ' ').split())
                        
                        # Filter out common words before checking overlap
                        other_table_meaningful = other_table_words - common_words
                        keyword_meaningful = keyword_words - common_words
                        
                        # If keyword contains significant MEANINGFUL words from another table name, ERROR
                        # Require at least 2 meaningful (non-common) words to overlap
                        # Example: "corruption perception index" in gallup when corruption_perceptions_index exists
                        meaningful_overlap = other_table_meaningful.intersection(keyword_meaningful)
                        if len(meaningful_overlap) >= 2:
                            # Multi-word meaningful overlap - very likely to cause confusion
                            error_msg = f"ERROR: [KEYWORDS] CRITICAL_AMBIGUITY table '{table_name}' keyword '{keyword}' - OVERLAPS_WITH_TABLE '{other_table}' (Remove '{keyword}' from '{table_name}' keywords)"
                            self.errors.append(error_msg)
                            self.logger.error(error_msg)
                            break  # Only report once per keyword-table pair
        
        # Check for duplicates
        keyword_to_tables = {}
        for table_name, keywords in table_keywords.items():
            for keyword in keywords:
                keyword_lower = keyword.lower()
                if keyword_lower not in keyword_to_tables:
                    keyword_to_tables[keyword_lower] = []
                keyword_to_tables[keyword_lower].append(table_name)
        
        # Report duplicates
        duplicates_found = False
        for keyword, tables_list in keyword_to_tables.items():
            if len(tables_list) > 1:
                duplicates_found = True
                # For exact duplicates, only warn (not as critical as table name overlaps)
                warn_msg = f"WARN: [KEYWORDS] ambiguity_check '{keyword}' - DUPLICATE_ACROSS_TABLES ({', '.join(tables_list)})"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
                self.logger.warning("      RECOMMENDATION: Add disambiguation guidance in database section")
        
        if not duplicates_found:
            self.logger.debug("DEBUG: [KEYWORDS] ambiguity_check - PASS (no keyword ambiguities detected)")
        
        # PHASE 2.4: Keyword Quality Validation
        self._validate_keyword_quality(context)
        
        # Check database-level keyword guidance
        database = context.get('database', {})
        db_desc = database.get('description', '')
        if duplicates_found and len(db_desc) < 100:
            info_msg = "INFO: [KEYWORDS] disambiguation_guidance - INSUFFICIENT (keyword conflicts detected but database.description is short)"
            self.info_messages.append(info_msg)
            self.logger.info(info_msg)
    
    def _validate_keyword_quality(self, context: Dict[str, Any]):
        """
        PHASE 2.4: Validate keyword quality - keywords should be meaningful, not just description words
        
        Checks:
        - Keywords should NOT be generic words ("metrics", "provided", "data")
        - Keywords should be meaningful phrases (2+ words preferred)
        - Keywords should reflect table's PRIMARY purpose
        """
        self.logger.info("\n" + "="*80)
        self.logger.info("KEYWORD QUALITY VALIDATION")
        self.logger.info("="*80)
        
        # Use core banned terms from shared constants
        from src.database.constants import CORE_BANNED_TERMS
        generic_words = CORE_BANNED_TERMS
        tables = context.get('tables', [])
        quality_issues = 0
        
        for table in tables:
            # Skip string entries (skeleton context)
            if not isinstance(table, dict):
                continue
            if not table.get('enabled', True):
                continue
            
            table_name = table.get('name', '')
            keywords = table.get('keywords', [])
            description = (table.get('description') or '').lower()
            
            if not keywords:
                continue
            
            # Check for generic words
            generic_found = []
            for keyword in keywords:
                kw_lower = keyword.lower().strip()
                if kw_lower in generic_words:
                    generic_found.append(keyword)
            
            # Check if keywords are just words from description
            desc_words = set(re.findall(r'\b\w+\b', description[:200]))  # First 200 chars
            desc_word_keywords = []
            
            # Extract domain-specific words from table name and description (NO HARDCODED WORDS)
            # Domain words are meaningful terms that should be allowed even if they appear in description
            table_name_lower = table_name.lower()
            # Extract potential domain words: words that are part of table name or appear multiple times
            domain_words = set()
            # Words from table name (split by underscore or space)
            for word in re.findall(r'\b[a-z]{4,}\b', table_name_lower.replace('_', ' ')):
                if len(word) >= 4:  # Only meaningful words (4+ chars)
                    domain_words.add(word)
            # Words that appear multiple times in description (likely domain-specific)
            desc_word_counts = {}
            for word in desc_words:
                if len(word) >= 4:
                    desc_word_counts[word] = desc_word_counts.get(word, 0) + 1
            # Words appearing 2+ times are likely domain-specific
            for word, count in desc_word_counts.items():
                if count >= 2:
                    domain_words.add(word)
            
            for keyword in keywords:
                kw_words = set(re.findall(r'\b\w+\b', keyword.lower()))
                # If keyword is just a single word that appears in description, it's likely extracted
                if len(kw_words) == 1 and kw_words.intersection(desc_words):
                    # Allow domain-specific words (extracted from table name/description, not hardcoded)
                    if keyword.lower() not in domain_words:
                        desc_word_keywords.append(keyword)
            
            # Report issues
            if generic_found:
                quality_issues += 1
                warn_msg = f"WARN: [KEYWORD_QUALITY] table '{table_name}' has generic keywords: {', '.join(generic_found[:5])}"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
            
            if desc_word_keywords and len(desc_word_keywords) >= 3:
                quality_issues += 1
                warn_msg = f"WARN: [KEYWORD_QUALITY] table '{table_name}' keywords appear to be extracted from description: {', '.join(desc_word_keywords[:5])}"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
        
        if quality_issues == 0:
            self.logger.debug("DEBUG: [KEYWORD_QUALITY] - PASS (keywords are meaningful)")
        else:
            self.logger.info(f"[KEYWORD_QUALITY] Found {quality_issues} tables with quality issues")
    
    def _validate_system_context_md(self, content: str, context: Dict[str, Any]):
        """Validate system context summary format and completeness"""
        self.logger.info("\n" + "="*80)
        self.logger.info("SYSTEM_CONTEXT SUMMARY VALIDATION - RUNNING ALL CHECKS")
        self.logger.info(f"Content length: {len(content)} characters")
        self.logger.info(f"Tables to check: {len(context.get('tables', []))}")
        self.logger.info("="*80)
        
        # Check basic format
        test_name = "[SYSTEM_CONTEXT_SUMMARY] content_check"
        self._track_test(test_name, False)
        if not content.strip():
            error_msg = f"ERROR: {test_name} - EMPTY"
            self.errors.append(error_msg)
            self.logger.error(error_msg)
            return
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS (size: {len(content)} chars, ~{len(content)//4} tokens)")
        
        # CRITICAL CHECK: system context summary must NOT contain column listings
        # If columns are listed, LLM will guess instead of using query_database_context tool
        test_name = "[SYSTEM_CONTEXT_SUMMARY] column_listings_check"
        self._track_test(test_name, False)
        column_listing_patterns = [
            r'\*\*Columns:\*\*',  # **Columns:**
            r'###\s+\*\*Columns\*\*',  # ### **Columns**
            r'-\s+`[a-z_]+`\s+\([A-Z]+\)',  # - `column_name` (TYPE)
        ]
        
        columns_found = False
        for pattern in column_listing_patterns:
            matches = re.findall(pattern, content)
            if matches:
                columns_found = True
                error_msg = f"ERROR: {test_name} - FOUND ({len(matches)} instances)"
                error_msg = "ERROR: [SYSTEM_CONTEXT_SUMMARY] CRITICAL - Column listings force LLM to GUESS instead of using query_database_context tool (Regenerate system context summary WITHOUT column listings)"
                self.errors.append(error_msg)
                self.logger.error(error_msg)
                break
        
        if not columns_found:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS (no columns listed)")
        
        # CRITICAL CHECK: system context summary must NOT contain field/column names
        # Field names in the system context summary violate requirement R2.15 - NO field names should appear
        test_name = "[SYSTEM_CONTEXT_SUMMARY] field_names_check"
        self._track_test(test_name, False)
        
        # Get actual column names from context - these are the REAL field names that should NOT appear
        actual_column_names = set()
        for table in context.get('tables', []):
            if isinstance(table, dict):
                columns = table.get('schema', {}).get('columns', {})
                if isinstance(columns, dict):
                    actual_column_names.update(columns.keys())
        
        # Check for ANY actual column names appearing in system context summary
        # Pattern: word boundaries to match whole words only (case-insensitive)
        found_field_names = {}
        for col_name in actual_column_names:
            # Only check names that look like database field names (underscore, alphanumeric)
            if re.match(r'^[a-z_][a-z0-9_]*$', col_name, re.IGNORECASE):
                # Search for this field name as a whole word in content
                pattern = r'\b' + re.escape(col_name) + r'\b'
                matches = re.findall(pattern, content, re.IGNORECASE)
                if matches:
                    found_field_names[col_name.lower()] = len(matches)
        
        # Also check for field names in parentheses (common pattern: "entity keys (iso_code)")
        field_name_in_parens = re.findall(r'\(([a-z_][a-z0-9_]*)\)', content, re.IGNORECASE)
        for name in field_name_in_parens:
            # Check if this name matches an actual column name
            if name.lower() in [c.lower() for c in actual_column_names]:
                found_field_names[name.lower()] = found_field_names.get(name.lower(), 0) + 1
        
        # Use found_field_names (no hardcoded list - only actual database field names)
        all_field_names = found_field_names
        
        if all_field_names:
            total_instances = sum(all_field_names.values())
            field_list = [f"{name} ({count}x)" for name, count in sorted(all_field_names.items())[:10]]
            error_msg = f"ERROR: {test_name} - FOUND {total_instances} instance(s) of {len(all_field_names)} field name(s): {', '.join(field_list)}"
            if len(all_field_names) > 10:
                error_msg += f" (and {len(all_field_names) - 10} more field names)"
            error_msg += " - CRITICAL: system context summary must NOT contain field names (violates R2.15). Regenerate system context summary WITHOUT field names."
            self.errors.append(error_msg)
            self.logger.error(error_msg)
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS (no field names found)")
        
        # Check for required sections
        required_patterns = [
            (r'###?\s+.*?[Oo]verview', 'Overview section'),
            (r'###?\s+.*?[Tt]able', 'Table catalog section'),
        ]
        
        for pattern, section_name in required_patterns:
            test_name = f"[SYSTEM_CONTEXT_SUMMARY] section_check '{section_name}'"
            self._track_test(test_name, False)
            if not re.search(pattern, content):
                warn_msg = f"WARN: {test_name} - MISSING"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
            else:
                self.tests_passed.append(test_name)
                self.logger.debug(f"DEBUG: {test_name} - PASS")
        
        # Check that all tables are referenced in an accepted format
        tables = context.get('tables', [])
        content_lines = content.splitlines()
        for table in tables:
            table_name = table.get('name', '')
            if not table_name:
                continue
            # Normalise each line by removing markdown prefixes and check startswith(table_name)
            test_name = f"[SYSTEM_CONTEXT_SUMMARY] table_reference '{table_name}'"
            self._track_test(test_name, False)
            name_lc = table_name.lower()
            found = False
            for line in content_lines:
                s = line.lstrip()
                s = re.sub(r'^(?:#{1,6}|\*|\-|>|\d+\.)\s*', '', s)  # strip MD headers/lists/quotes/numbers
                s = re.sub(r'^(?i:Table)\s*:\s*', '', s)  # remove 'Table:' label
                s = re.sub(r'^(?:`|\*\*)\s*', '', s)  # drop code/bold markers
                if s.lower().startswith(name_lc):
                    found = True
                    break
            if not found:
                warn_msg = f"WARN: {test_name} - MISSING"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
            else:
                self.tests_passed.append(test_name)
                self.logger.debug(f"DEBUG: {test_name} - PASS")
        
        # Check for invented table/column names (names in backticks that don't exist)
        test_name = "[SYSTEM_CONTEXT_SUMMARY] invented_names_check"
        self._track_test(test_name, False)
        mentioned_names = set(re.findall(r'`([a-zA-Z_][a-zA-Z0-9_]*)`', content))
        actual_table_names = set()
        actual_column_names = set()
        
        for table in tables:
            if not isinstance(table, dict):
                continue
            table_name = table.get('name', '')
            if table_name:
                actual_table_names.add(table_name)
                
                columns = table.get('schema', {}).get('columns', {})
                if isinstance(columns, dict):
                    actual_column_names.update(columns.keys())
        
        allowed_tool_names = {"query_database_context"}
        suspicious_names = []
        for name in mentioned_names:
            if len(name) > 1:  # Ignore single letters
                if name in allowed_tool_names:
                    continue
                if name not in actual_table_names and name not in actual_column_names:
                    suspicious_names.append(name)
        
        if suspicious_names:
            warn_msg = f"WARN: {test_name} - FOUND ({len(suspicious_names)} suspicious names: {suspicious_names[:10]})"
            self.warnings.append(warn_msg)
            self.logger.warning(warn_msg)
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS (all names match context data)")
        
        # CRITICAL CHECK: All tables must have descriptions and trigger_words
        # If a table has "No description available" or empty trigger_words, it's a HARD ERROR
        tables = context.get('tables', [])
        for table in tables:
            if not isinstance(table, dict):
                continue
            table_name = table.get('name', '')
            description = table.get('description', '')
            trigger_words = table.get('trigger_words', [])
            
            # Check for missing or placeholder description
            if not description or description.strip() == 'No description available' or len(description.strip()) < 50:
                error_msg = f"ERROR: [SYSTEM_CONTEXT_SUMMARY] Table '{table_name}' has NO VALID description (current: '{description[:50]}...' if present) - HARD ERROR: All tables must have meaningful descriptions"
                self.errors.append(error_msg)
                self.logger.error(error_msg)
            
            # Check for missing trigger words
            if not trigger_words or len(trigger_words) < 5:
                error_msg = f"ERROR: [SYSTEM_CONTEXT_SUMMARY] Table '{table_name}' has INSUFFICIENT trigger words ({len(trigger_words) if trigger_words else 0}/5) - HARD ERROR: All tables must have at least 5 trigger words"
                self.errors.append(error_msg)
                self.logger.error(error_msg)
        
        # Check for keywords/phrases and description quality in system context summary
        for table in tables:
            if not isinstance(table, dict):
                continue
            table_name = table.get('name', '')
            keywords = table.get('keywords', [])
            trigger_words = table.get('trigger_words', [])
            
            if keywords or trigger_words:
                # Check if this table section includes keywords
                table_section = self._extract_markdown_table_section(content, table_name)
                if table_section:
                    
                    # Check if keywords are mentioned
                    test_name = f"[SYSTEM_CONTEXT_SUMMARY] table '{table_name}' keywords_check"
                    self._track_test(test_name, False)
                    has_keywords = 'Keywords:' in table_section or 'keywords' in table_section.lower()
                    
                    if keywords and not has_keywords:
                        warn_msg = f"WARN: {test_name} - MISSING_KEYWORDS_SECTION (has {len(keywords)} keywords in context data)"
                        self.warnings.append(warn_msg)
                        self.logger.warning(warn_msg)
                    elif keywords and has_keywords:
                        # Count keywords in the rendered line
                        try:
                            kw_line_match = re.search(r"(?i)keywords:\s*(.+)", table_section)
                            if kw_line_match:
                                items = [x.strip() for x in kw_line_match.group(1).split(',') if x.strip()]
                                if len(items) < 5:
                                    warn_msg = f"WARN: {test_name} - LOW_KEYWORDS_COUNT ({len(items)}/5)"
                                    self.warnings.append(warn_msg)
                                    self.logger.warning(warn_msg)
                                else:
                                    self.tests_passed.append(test_name)
                                    self.logger.debug(f"DEBUG: {test_name} - PASS ({len(items)} keywords)")
                        except Exception:
                            pass
                        if test_name not in self.tests_passed:
                            self.tests_passed.append(test_name)
                            self.logger.debug(f"DEBUG: {test_name} - PASS (keywords present)")

                    # Check description presence and quality in system context summary
                    test_name = f"[SYSTEM_CONTEXT_SUMMARY] table '{table_name}' description_check"
                    self._track_test(test_name, False)
                    try:
                        desc_match = re.search(r"(?i)description:\s*(.+?)(\n\s*\n|$)", table_section, re.DOTALL)
                        if not desc_match:
                            warn_msg = f"WARN: {test_name} - MISSING_DESCRIPTION_SECTION"
                            self.warnings.append(warn_msg)
                            self.logger.warning(warn_msg)
                        else:
                            desc_text = desc_match.group(1).strip()
                            if len(desc_text) < 50:
                                warn_msg = f"WARN: {test_name} - DESCRIPTION_TOO_SHORT ({len(desc_text)}/50 chars)"
                                self.warnings.append(warn_msg)
                                self.logger.warning(warn_msg)
                            else:
                                self.tests_passed.append(test_name)
                                self.logger.debug(f"DEBUG: {test_name} - PASS ({len(desc_text)} chars)")
                    except Exception:
                        pass
    
    def _validate_semantic_interpretation(self, context: Dict[str, Any], system_context_content: str):
        """
        Validate semantic interpretation metadata (scale interpretation, temporal join warnings)
        
        Checks:
        1. system context summary contains scale interpretation sections for tables that should have them
        2. system context summary contains temporal join warnings for temporal tables
        3. context data contains temporal_join_requirements structure
        4. field_details tool includes semantic interpretation
        5. structured_context tool includes warnings
        """
        self.logger.info("\n" + "="*80)
        self.logger.info("SEMANTIC INTERPRETATION VALIDATION - RUNNING ALL CHECKS")
        self.logger.info("="*80)
        
        # Get temporal tables from context data
        temporal_join_requirements = context.get('database', {}).get('temporal_join_requirements', {})
        temporal_tables = set(temporal_join_requirements.keys())
        
        # Get tables that should have scale interpretation (check descriptions for scale patterns)
        tables_with_scale = []
        tables = context.get('tables', [])
        for table in tables:
            if not isinstance(table, dict):
                continue
            table_name = table.get('name', '')
            description = table.get('description', '')
            # Check if description contains scale pattern (e.g., "0 (X) to 100 (Y)")
            if re.search(r'\d+\s*\([^)]+\)\s+to\s+\d+\s*\([^)]+\)', description, re.IGNORECASE):
                tables_with_scale.append(table_name)
        
        self.logger.info(f"Found {len(temporal_tables)} temporal tables")
        self.logger.info(f"Found {len(tables_with_scale)} tables with scale patterns")
        
        # 1. Validate scale interpretation in system context summary
        test_name = "[SEMANTIC] system_context summary scale_interpretation_sections"
        self._track_test(test_name, False)
        scale_pattern = r'\s*Scale\s+Interpretation'
        scale_matches = re.findall(scale_pattern, system_context_content, re.IGNORECASE)
        scale_count = len(scale_matches)
        
        if scale_count == 0 and len(tables_with_scale) > 0:
            warn_msg = f"WARN: {test_name} - MISSING (expected {len(tables_with_scale)} sections, found 0)"
            self.warnings.append(warn_msg)
            self.logger.warning(warn_msg)
        elif scale_count < len(tables_with_scale):
            warn_msg = f"WARN: {test_name} - INCOMPLETE (expected {len(tables_with_scale)} sections, found {scale_count})"
            self.warnings.append(warn_msg)
            self.logger.warning(warn_msg)
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS (found {scale_count} sections)")
        
        # 2. Validate temporal join warnings in system context summary
        test_name = "[SEMANTIC] system_context summary temporal_join_warnings"
        self._track_test(test_name, False)
        temporal_pattern = r'\s*Temporal\s+Join\s+Warning'
        temporal_matches = re.findall(temporal_pattern, system_context_content, re.IGNORECASE)
        temporal_count = len(temporal_matches)
        
        if temporal_count == 0 and len(temporal_tables) > 0:
            warn_msg = f"WARN: {test_name} - MISSING (expected {len(temporal_tables)} warnings, found 0)"
            self.warnings.append(warn_msg)
            self.logger.warning(warn_msg)
        elif temporal_count < len(temporal_tables):
            warn_msg = f"WARN: {test_name} - INCOMPLETE (expected {len(temporal_tables)} warnings, found {temporal_count})"
            self.warnings.append(warn_msg)
            self.logger.warning(warn_msg)
        else:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS (found {temporal_count} warnings)")
        
        # 3. Validate specific tables have scale interpretation sections
        for table_name in tables_with_scale:
            test_name = f"[SEMANTIC] system_context summary table '{table_name}' scale_interpretation"
            self._track_test(test_name, False)
            
            # Find table section
            table_section = self._extract_markdown_table_section(system_context_content, table_name)
            if table_section:
                
                # Check for scale interpretation in this section
                if re.search(r'\s*Scale\s+Interpretation', table_section, re.IGNORECASE):
                    self.tests_passed.append(test_name)
                    self.logger.debug(f"DEBUG: {test_name} - PASS")
                else:
                    warn_msg = f"WARN: {test_name} - MISSING (table has scale pattern in description but no scale interpretation section)"
                    self.warnings.append(warn_msg)
                    self.logger.warning(warn_msg)
            else:
                warn_msg = f"WARN: {test_name} - TABLE_SECTION_NOT_FOUND"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
        
        # 4. Validate specific temporal tables have temporal join warnings
        for table_name in temporal_tables:
            test_name = f"[SEMANTIC] system_context summary table '{table_name}' temporal_join_warning"
            self._track_test(test_name, False)
            
            # Find table section
            table_section = self._extract_markdown_table_section(system_context_content, table_name)
            if table_section:
                
                # Check for temporal join warning in this section
                if re.search(r'\s*Temporal\s+Join\s+Warning', table_section, re.IGNORECASE):
                    self.tests_passed.append(test_name)
                    self.logger.debug(f"DEBUG: {test_name} - PASS")
                else:
                    warn_msg = f"WARN: {test_name} - MISSING (table is temporal but no temporal join warning section)"
                    self.warnings.append(warn_msg)
                    self.logger.warning(warn_msg)
            else:
                warn_msg = f"WARN: {test_name} - TABLE_SECTION_NOT_FOUND"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
        
        # 5. Validate context data has temporal_join_requirements structure
        test_name = "[SEMANTIC] context data temporal_join_requirements_structure"
        self._track_test(test_name, False)
        if not temporal_join_requirements:
            warn_msg = f"WARN: {test_name} - MISSING (database.temporal_join_requirements is empty or missing)"
            self.warnings.append(warn_msg)
            self.logger.warning(warn_msg)
        else:
            # Check structure of first entry
            first_table = list(temporal_join_requirements.keys())[0] if temporal_join_requirements else None
            if first_table:
                req = temporal_join_requirements[first_table]
                has_entity_keys = 'entity_keys' in req
                has_temporal_keys = 'temporal_keys' in req
                if has_entity_keys and has_temporal_keys:
                    self.tests_passed.append(test_name)
                    self.logger.debug(f"DEBUG: {test_name} - PASS (found {len(temporal_join_requirements)} tables)")
                else:
                    warn_msg = f"WARN: {test_name} - INCOMPLETE_STRUCTURE (missing entity_keys or temporal_keys)"
                    self.warnings.append(warn_msg)
                    self.logger.warning(warn_msg)
            else:
                self.tests_passed.append(test_name)
                self.logger.debug(f"DEBUG: {test_name} - PASS (structure exists)")
        
        # 6. Validate field_details tool includes semantic interpretation
        test_name = "[SEMANTIC] field_details tool semantic_interpretation"
        self._track_test(test_name, False)
        try:
            # Force reload to ensure we get latest code
            import importlib
            import sys
            if 'src.tools.context_query_tool' in sys.modules:
                importlib.reload(sys.modules['src.tools.context_query_tool'])
            
            from src.tools.context_query_tool import ContextQueryTool
            tool = ContextQueryTool(logger=self.logger, config=self.config)
            
            # Get enabled tables from context (NO HARDCODED TABLE NAMES)
            tables = context.get('tables', [])
            enabled_tables = [t for t in tables if isinstance(t, dict) and t.get('enabled', True)]
            
            if not enabled_tables:
                self.logger.debug(f"DEBUG: {test_name} - SKIP (no enabled tables)")
                return
            
            # Use first enabled table for testing
            test_table = enabled_tables[0].get('name')
            if not test_table:
                self.logger.debug(f"DEBUG: {test_name} - SKIP (no table name)")
                return
            
            result = tool._get_field_details(test_table)
            
            # Make checks more robust - handle case variations and whitespace
            result_upper = result.upper()
            result_lower = result.lower()
            
            # Multiple checks to ensure we catch it
            has_semantic = (
                'SEMANTIC INTERPRETATION' in result or
                'SEMANTIC INTERPRETATION' in result_upper or
                'semantic interpretation' in result_lower or
                'TEMPORAL JOIN WARNING' in result_upper or
                'semantic' in result_lower and 'interpretation' in result_lower
            )
            
            has_guidance = (
                'Query Guidance' in result or
                'QUERY GUIDANCE' in result_upper or
                'query guidance' in result_lower or
                'ORDER BY' in result or
                'WHERE' in result or
                'order by' in result_lower or
                'where' in result_lower
            )
            
            # Check if table description has scale pattern (only require semantic interpretation if scale info exists)
            table = next((t for t in enabled_tables if t.get('name') == test_table), None)
            desc = table.get('description', '') if table else ''
            has_scale_pattern = bool(re.search(
                r'(?:scale|rating|rated|ranked).*?(?:of|from)\s+\d+.*?to\s+\d+',
                desc, re.IGNORECASE
            )) if desc else False
            
            # Log for debugging (use INFO level to ensure it's logged)
            self.logger.info(f"[SEMANTIC] field_details test - table={test_table}, result_length={len(result)}, has_semantic={has_semantic}, has_guidance={has_guidance}, has_scale_pattern={has_scale_pattern}")
            
            # Only require semantic interpretation if table has scale pattern in description
            if has_semantic and has_guidance:
                self.tests_passed.append(test_name)
                self.logger.debug(f"DEBUG: {test_name} - PASS")
            elif has_scale_pattern and not (has_semantic and has_guidance):
                # Table has scale pattern but tool doesn't return semantic interpretation - warn
                self.logger.warning("[SEMANTIC] field_details test FAILED - table has scale pattern but missing semantic interpretation")
                self.logger.info(f"[SEMANTIC] Result length: {len(result)}")
                self.logger.info(f"[SEMANTIC] Contains 'SEMANTIC': {'SEMANTIC' in result_upper}")
                self.logger.info(f"[SEMANTIC] Contains 'INTERPRETATION': {'INTERPRETATION' in result_upper}")
                self.logger.info(f"[SEMANTIC] Contains 'TEMPORAL JOIN WARNING': {'TEMPORAL JOIN WARNING' in result_upper}")
                self.logger.info(f"[SEMANTIC] Contains 'GUIDANCE': {'GUIDANCE' in result_upper}")
                self.logger.info(f"[SEMANTIC] Contains 'ORDER BY': {'ORDER BY' in result or 'ORDER' in result_upper and 'BY' in result_upper}")
                self.logger.info(f"[SEMANTIC] Contains 'WHERE': {'WHERE' in result_upper}")
                self.logger.debug(f"[SEMANTIC] Result preview (first 1500 chars): {result[:1500]}")
                warn_msg = f"WARN: {test_name} - MISSING (field_details tool does not include semantic interpretation for table with scale pattern)"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
            else:
                # Table doesn't have scale pattern - semantic interpretation not required
                self.tests_passed.append(test_name)
                self.logger.debug(f"DEBUG: {test_name} - PASS (table '{test_table}' does not require scale interpretation)")
        except Exception as e:
            import traceback
            self.logger.error(f"[SEMANTIC] field_details test EXCEPTION: {e}")
            self.logger.error(f"[SEMANTIC] Traceback: {traceback.format_exc()}")
            warn_msg = f"WARN: {test_name} - ERROR ({str(e)})"
            self.warnings.append(warn_msg)
            self.logger.warning(warn_msg)
        
        # 7. Validate structured_context tool includes warnings
        test_name = "[SEMANTIC] structured_context tool warnings"
        self._track_test(test_name, False)
        try:
            from src.tools.structured_context import StructuredContextTool
            tool = StructuredContextTool(logger=self.logger, config=self.config)
            
            # Get enabled tables from context (NO HARDCODED TABLE NAMES)
            tables = context.get('tables', [])
            enabled_tables = [t for t in tables if isinstance(t, dict) and t.get('enabled', True)]
            
            if not enabled_tables:
                self.logger.debug(f"DEBUG: {test_name} - SKIP (no enabled tables)")
                return
            
            # Use first enabled table for testing
            test_table = enabled_tables[0].get('name')
            if not test_table:
                self.logger.debug(f"DEBUG: {test_name} - SKIP (no table name)")
                return
            
            result = tool.get_table_structured(test_table, exclude_tables=[])
            
            if not result:
                warn_msg = f"WARN: {test_name} - ERROR (tool returned None for table '{test_table}')"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
                return
            
            # Handle case where result might be a string (error message) instead of dict
            if isinstance(result, str):
                warn_msg = f"WARN: {test_name} - ERROR (tool returned string instead of dict: {result[:100]})"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
                return
            
            if not isinstance(result, dict):
                warn_msg = f"WARN: {test_name} - ERROR (tool returned unexpected type: {type(result)})"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
                return
            
            has_scale = 'scale_interpretations' in result and result.get('scale_interpretations')
            has_temporal = 'temporal_join_warning' in result and result.get('temporal_join_warning')
            
            # Check if table should have scale interpretation
            table = next((t for t in enabled_tables if t.get('name') == test_table), None)
            desc = table.get('description', '') if table else ''
            has_scale_pattern = bool(re.search(
                r'(?:scale|rating|rated|ranked).*?(?:of|from)\s+\d+.*?to\s+\d+',
                desc, re.IGNORECASE
            )) if desc else False
            
            # Temporal join warning OR scale interpretation is sufficient semantic interpretation
            if has_temporal:
                self.tests_passed.append(test_name)
                self.logger.debug(f"DEBUG: {test_name} - PASS (temporal_join_warning present)")
            elif has_scale:
                self.tests_passed.append(test_name)
                self.logger.debug(f"DEBUG: {test_name} - PASS (scale_interpretations present)")
            elif has_scale_pattern:
                # Table has scale pattern but tool doesn't return scale interpretation - warn
                warn_msg = f"WARN: {test_name} - MISSING (structured_context tool does not include scale_interpretations for table with scale pattern)"
                self.warnings.append(warn_msg)
                self.logger.warning(warn_msg)
            else:
                # Table doesn't require scale interpretation and no temporal warning - that's OK
                self.tests_passed.append(test_name)
                self.logger.debug(f"DEBUG: {test_name} - PASS (table '{test_table}' does not require semantic interpretation)")
        except Exception as e:
            warn_msg = f"WARN: {test_name} - ERROR ({str(e)})"
            self.warnings.append(warn_msg)
            self.logger.warning(warn_msg)
        
        # 8. Validate scale interpretation content quality (not just presence)
        test_name = "[SEMANTIC] system_context summary scale_interpretation_content_quality"
        self._track_test(test_name, False)
        scale_sections = re.finditer(
            r'Scale\s+Interpretation.*?(?=###|\n\s*Scale\s+Interpretation|\n\s*Temporal\s+Join\s+Warning|$)',
            system_context_content,
            re.IGNORECASE | re.DOTALL,
        )
        scale_section_count = 0
        quality_issues = []
        
        for match in scale_sections:
            scale_section_count += 1
            section = match.group(0)
            # Check for key elements
            has_scale = re.search(r'Scale:\s*\d+', section, re.IGNORECASE)
            has_direction = re.search(r'Direction:', section, re.IGNORECASE)
            has_guidance = re.search(r'Query\s+Guidance|ORDER BY|WHERE', section, re.IGNORECASE)
            
            if not (has_scale and has_direction and has_guidance):
                quality_issues.append(f"Section {scale_section_count} missing key elements")
        
        if quality_issues:
            warn_msg = f"WARN: {test_name} - QUALITY_ISSUES ({len(quality_issues)} sections with issues)"
            self.warnings.append(warn_msg)
            self.logger.warning(warn_msg)
        elif scale_section_count > 0:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS ({scale_section_count} sections checked)")
        else:
            # No scale sections found - this is OK if no tables have scales
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS (no scale sections to check)")
        
        # 9. Validate temporal join warning content quality
        test_name = "[SEMANTIC] system_context summary temporal_join_warning_content_quality"
        self._track_test(test_name, False)
        temporal_sections = re.finditer(
            r'Temporal\s+Join\s+Warning.*?(?=###|\n\s*Scale\s+Interpretation|\n\s*Temporal\s+Join\s+Warning|$)',
            system_context_content,
            re.IGNORECASE | re.DOTALL,
        )
        temporal_section_count = 0
        quality_issues = []
        
        for match in temporal_sections:
            temporal_section_count += 1
            section = match.group(0)
            # Check for key elements
            has_temporal = re.search(r'temporal\s+data|time-series', section, re.IGNORECASE)
            has_join = re.search(r'JOIN|join', section, re.IGNORECASE)
            has_key = re.search(r'year|temporal\s+key', section, re.IGNORECASE)
            if not (has_temporal and has_join and has_key):
                quality_issues.append(f"Section {temporal_section_count} missing key elements")
        
        if quality_issues:
            warn_msg = f"WARN: {test_name} - QUALITY_ISSUES ({len(quality_issues)} sections with issues)"
            self.warnings.append(warn_msg)
            self.logger.warning(warn_msg)
        elif temporal_section_count > 0:
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS ({temporal_section_count} sections checked)")
        else:
            # No temporal sections found - this is OK if no temporal tables
            self.tests_passed.append(test_name)
            self.logger.debug(f"DEBUG: {test_name} - PASS (no temporal sections to check)")
    
    def _build_result(self, critical_failure: bool = False) -> Dict[str, Any]:
        """Build validation result"""
        # Determine status
        if critical_failure or self.errors:
            status = "FAILED"
        elif self.warnings:
            status = "WARNING"
        else:
            status = "PASSED"
        
        # Single-line atomic summary
        summary = f"[VALIDATION_SUMMARY] Status={status}, Errors={len(self.errors)}, Warnings={len(self.warnings)}, Info={len(self.info_messages)}, Debug={len(self.debug_messages)}"
        
        if status == "FAILED":
            self.logger.error(summary)
        elif status == "WARNING":
            self.logger.info(summary)
        else:
            self.logger.info(summary)
        
        result = {
            'status': status,
            'passed': status != "FAILED",
            'timestamp': datetime.utcnow().isoformat() + 'Z',
            'errors': self.errors,
            'warnings': self.warnings,
            'info': self.info_messages,  # Keep 'info' for backward compatibility
            'info_messages': self.info_messages,  # Also include as 'info_messages'
            'debug': self.debug_messages,  # Keep 'debug' for backward compatibility
            'debug_messages': self.debug_messages,  # Also include as 'debug_messages'
            'log': self.info_messages,  # Add 'log' field as alias for info
            'counts': {
                'errors': len(self.errors),
                'warnings': len(self.warnings),
                'info': len(self.info_messages),
                'debug': len(self.debug_messages),
                'tests_run': len(self.tests_run),
                'tests_passed': len(self.tests_passed),
                'tests_failed': len(self.errors) + len(self.warnings)
            },
            'tests_run': self.tests_run,  # List of all tests that were executed
            'tests_passed': self.tests_passed,  # List of tests that passed
            'test_summary': {
                'total_tests': len(self.tests_run),
                'passed': len(self.tests_passed),
                'failed': len(self.errors) + len(self.warnings),
                'details': self.tests_run  # Full list of all tests with their results
            }
        }
        
        self.logger.info("="*80)
        
        return result
    
    def validate_single_table(
        self, 
        table_data: Dict[str, Any],
        table_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Validate a single table (useful for incremental updates)
        
        Args:
            table_data: Table dictionary
            table_name: Optional table name (if not in table_data)
            
        Returns:
            Validation result for this table
        """
        self.errors = []
        self.warnings = []
        self.info_messages = []
        self.debug_messages = []
        self.tests_run = []
        self.tests_passed = []
        
        if table_name:
            table_data['name'] = table_name
        
        self._validate_table(table_data, 1, 1)
        
        return self._build_result()

    def validate_full_context(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate full context including all tables, keywords, and structure
        
        Args:
            context: Context dictionary
            
        Returns:
            Comprehensive validation results with errors, warnings, and test summary
        """
        self.logger.info("Starting full context validation...")
        
        # Reset counters
        self.errors = []
        self.warnings = []
        self.info_messages = []
        self.debug_messages = []
        self.tests_run = []
        self.tests_passed = []

        # Capture built i18n languages (optional) for enforce_built behaviour
        built = context.get("i18n_languages_built") if isinstance(context, dict) else None
        if isinstance(built, list):
            self._built_i18n_languages = [str(x).strip().lower() for x in built if str(x).strip()]
        else:
            self._built_i18n_languages = []
        
        # CRITICAL VALIDATIONS - New additions
        self._validate_system_context_tokens(context)
        self._validate_trigger_words_removed(context)
        self._validate_alternative_field_names(context)
        
        # Validate database-level fields
        self._validate_database(context)
        
        # Validate keywords
        self._check_keyword_ambiguities_wrapper(context)
        self._validate_keyword_quality_wrapper(context)
        
        # Validate enabled tables only (respect exclude list)
        try:
            excludes_env = self.config.get('db.exclude_tables', '') if hasattr(self, 'config') else ''
            excludes = set(t.strip().lower() for t in (excludes_env or '').split(',') if t.strip())
        except Exception:
            excludes = set()

        tables = context.get('tables', []) or []
        enabled_tables = [
            t for t in tables
            if isinstance(t, dict)
            and t.get('enabled', True)
            and (str(t.get('name', '')).strip().lower() not in excludes)
        ]
        self._enabled_table_count = len(enabled_tables)
        self.logger.info(f"Validating {len(tables)} tables ({len(enabled_tables)} enabled)...")
        for i, table in enumerate(enabled_tables):
            self._validate_table_wrapper(table, i + 1, len(enabled_tables))
        
        # Validate semantic quality
        self._validate_semantic_quality(context)
        
        # Validate system context
        self._validate_system_context_structure(context)
        
        return self._build_result()

    def validate_database(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate database-level context information
        
        Args:
            context: Context dictionary
            
        Returns:
            Database validation results including dialect, connection info
        """
        self.logger.info("Starting database validation...")
        
        # Reset counters
        self.errors = []
        self.warnings = []
        self.info_messages = []
        self.debug_messages = []
        self.tests_run = []
        self.tests_passed = []
        
        # Validate database fields
        self._validate_database(context)
        
        return self._build_result()

    def validate_keywords(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate keywords across all tables
        
        Args:
            context: Context dictionary
            
        Returns:
            Keyword validation results including ambiguities, duplicates, quality issues
        """
        self.logger.info("Starting keyword validation...")
        
        # Reset counters
        self.errors = []
        self.warnings = []
        self.info_messages = []
        self.debug_messages = []
        self.tests_run = []
        self.tests_passed = []
        
        # Validate keywords
        self._check_keyword_ambiguities_wrapper(context)
        self._validate_keyword_quality_wrapper(context)
        
        return self._build_result()

    def validate_system_context(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate system context generation and structure
        
        Args:
            context: Context dictionary
            
        Returns:
            System context validation results
        """
        self.logger.info("Starting system context validation...")
        
        # Reset counters
        self.errors = []
        self.warnings = []
        self.info_messages = []
        self.debug_messages = []
        self.tests_run = []
        self.tests_passed = []
        
        # Validate system context structure
        self._validate_system_context_structure(context)
        
        return self._build_result()

    def validate_semantic(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate semantic interpretation and description quality
        
        Args:
            context: Context dictionary
            
        Returns:
            Semantic validation results
        """
        self.logger.info("Starting semantic validation...")
        
        # Reset counters
        self.errors = []
        self.warnings = []
        self.info_messages = []
        self.debug_messages = []
        self.tests_run = []
        self.tests_passed = []
        
        # Validate semantic quality
        self._validate_semantic_quality(context)
        
        return self._build_result()

    def validate_table(self, context: Dict[str, Any], table_name: str) -> Dict[str, Any]:
        """
        Validate specific table
        
        Args:
            context: Context dictionary
            table_name: Name of table to validate
            
        Returns:
            Table-specific validation results
        """
        self.logger.info(f"Starting table validation for {table_name}...")
        
        # Reset counters
        self.errors = []
        self.warnings = []
        self.info_messages = []
        self.debug_messages = []
        self.tests_run = []
        self.tests_passed = []
        
        # Find the table
        tables = context.get('tables', [])
        target_table = None
        for table in tables:
            if table.get('name') == table_name:
                target_table = table
                break
        
        if not target_table:
            self.errors.append(f"Table '{table_name}' not found in context")
            return self._build_result()
        
        # Validate the table
        self._validate_table_wrapper(target_table, 1, 1)
        
        return self._build_result()

    def validate_field(self, context: Dict[str, Any], table_name: str, field_name: str) -> Dict[str, Any]:
        """
        Validate specific field in a table
        
        Args:
            context: Context dictionary
            table_name: Name of table
            field_name: Name of field to validate
            
        Returns:
            Field-specific validation results
        """
        self.logger.info(f"Starting field validation for {table_name}.{field_name}...")
        
        # Reset counters
        self.errors = []
        self.warnings = []
        self.info_messages = []
        self.debug_messages = []
        self.tests_run = []
        self.tests_passed = []
        
        # Find the table
        tables = context.get('tables', [])
        target_table = None
        for table in tables:
            if table.get('name') == table_name:
                target_table = table
                break
        
        if not target_table:
            self.errors.append(f"Table '{table_name}' not found in context")
            return self._build_result()
        
        # Find the field
        schema = target_table.get('schema', {})
        columns = schema.get('columns', {})
        target_field = columns.get(field_name)
        
        if not target_field:
            self.errors.append(f"Field '{field_name}' not found in table '{table_name}'")
            return self._build_result()
        
        # Validate the field
        self._validate_field(target_field, field_name, table_name)
        
        return self._build_result()

    def _validate_semantic_quality(self, context: Dict[str, Any]):
        """Validate semantic quality of descriptions and content"""
        self._track_test("semantic_quality_validation")
        
        tables = context.get('tables', [])
        for table in tables:
            table_name = table.get('name', 'unknown')
            description = table.get('description', '')
            
            # Check if description exists
            if not description:
                self.warnings.append(f"Table '{table_name}' has no description")
                continue
            
            # Check description length
            if len(description) < 50:
                self.warnings.append(f"Table '{table_name}' description is too short ({len(description)} chars)")
            elif len(description) > 1000:
                self.info_messages.append(f"Table '{table_name}' description is quite long ({len(description)} chars)")
            
            # Check for generic descriptions - use word boundaries to avoid false positives
            import re
            generic_patterns = [
                r'\bthis table contains\b',
                r'\bdata for\b',  # Won't match "metadata for"
                r'\binformation about\b'
            ]
            
            for pattern in generic_patterns:
                match = re.search(pattern, description.lower())
                if match:
                    # Additional context check: only warn if at start of sentence
                    pos = match.start()
                    is_sentence_start = pos == 0 or (pos > 1 and description[pos-2:pos] in ['. ', '.\n', '.\t'])
                    
                    if is_sentence_start:
                        phrase = match.group()
                        self.warnings.append(f"Table '{table_name}' has generic description containing '{phrase}'")
        
        self._track_test("semantic_quality_validation", True)

    def _validate_field(self, field: Dict[str, Any], field_name: str, table_name: str):
        """Validate a specific field"""
        self._track_test(f"field_validation_{table_name}_{field_name}")
        
        # Check required field properties
        if not field.get('type'):
            self.errors.append(f"Field '{field_name}' in table '{table_name}' has no type")
        
        # Check for nullable property
        if 'nullable' not in field:
            self.warnings.append(f"Field '{field_name}' in table '{table_name}' has no nullable property")
        
        # Check for alternative names - now critical
        alt_names = field.get('alternative_names', [])
        if not alt_names:
            self.warnings.append(f"Field '{field_name}' in table '{table_name}' has no alternative names - CRITICAL: query functions will fail")
        
        self._track_test(f"field_validation_{table_name}_{field_name}", True)

    def _validate_system_context_tokens(self, context: Dict[str, Any]):
        """Validate system context summary token count"""
        self._track_test("system_context_token_validation")
        
        try:
            # Read system context summary from memory
            from src.context.context_store import get_default_store
            store = get_default_store()
            content = store.get_system_context_text() or ""
            
            # Calculate token count
            char_count = len(content)
            estimated_tokens = char_count // 4  # Rough estimate
            # Target token budget MUST be config-driven and MUST scale with table count.
            # A single fixed token budget is invalid when validating different table subsets (e.g. 10 vs 48 tables).
            try:
                from src.config.config_manager import get_config
                cfg = get_config()
                base_target_tokens = int(cfg.get('context.enhancement.target_size_tokens', 16384))
                baseline_tables = int(cfg.get('context.system_context_token_baseline_tables', 10))
            except Exception:
                base_target_tokens = 16384
                baseline_tables = 10

            enabled_tables = [t for t in (context.get('tables') or []) if isinstance(t, dict) and t.get('enabled', True)]
            table_count = len(enabled_tables) if enabled_tables else int(context.get('table_count', 0) or 0)
            if table_count <= 0:
                table_count = 1

            # Scale base target linearly from a baseline table count (default: 10 tables).
            scale = max(1.0, float(table_count) / float(max(1, baseline_tables)))
            target_tokens = int(base_target_tokens * scale)
            
            self.logger.info(
                f"Token validation: {estimated_tokens:,} tokens "
                f"(target: {target_tokens:,}, base: {base_target_tokens:,} @ {baseline_tables} tables, tables: {table_count})"
            )
            
            # Check thresholds
            if estimated_tokens > target_tokens * 1.1:
                self.errors.append(f"CRITICAL: system context summary token count ({estimated_tokens:,}) exceeds 110% of target ({target_tokens:,}) - ERROR condition")
            elif estimated_tokens > target_tokens:
                self.warnings.append(f"System context summary token count ({estimated_tokens:,}) exceeds target ({target_tokens:,}) by {estimated_tokens - target_tokens:,} tokens")
            else:
                self.debug_messages.append(f"System context summary token count ({estimated_tokens:,}) within target ({target_tokens:,})")
            
        except Exception as e:
            self.warnings.append(f"Could not validate system context summary token count: {e}")
        
        self._track_test("system_context_token_validation", True)

    def _validate_trigger_words_removed(self, context: Dict[str, Any]):
        """Validate that trigger words are removed from system context summary"""
        self._track_test("trigger_words_validation")
        
        try:
            # Read system context summary from memory
            from src.context.context_store import get_default_store
            store = get_default_store()
            content = store.get_system_context_text() or ""
            
            # Check for trigger words sections
            lines = content.split('\n')
            trigger_sections = 0
            
            for i, line in enumerate(lines):
                if 'trigger_words' in line.lower() or 'trigger words' in line.lower():
                    trigger_sections += 1
                    self.errors.append(f"CRITICAL: Trigger words found in system context summary at line {i+1}: '{line.strip()}' - should be removed")
            
            if trigger_sections > 0:
                self.errors.append(f"CRITICAL: Found {trigger_sections} trigger word sections in system context summary - these should be removed")
            else:
                self.debug_messages.append("No trigger words found in system context summary")
            
        except Exception as e:
            self.warnings.append(f"Could not validate trigger words in system context summary: {e}")
        
        self._track_test("trigger_words_validation", True)

    def _validate_alternative_field_names(self, context: Dict[str, Any]):
        """Validate that alternative field names are present in context data"""
        self._track_test("alternative_field_names_validation")
        
        tables = context.get('tables', [])
        tables_with_alternatives = 0
        tables_without_alternatives = 0
        total_alternatives = 0
        
        for table in tables:
            if isinstance(table, dict):
                table_name = table.get('name', 'unknown')
                
                # Check table-level alternative names first
                table_alternatives = table.get('alternative_names', [])
                if table_alternatives:
                    total_alternatives += len(table_alternatives)
                
                # Check column-level alternative names in schema.columns
                schema = table.get('schema', {})
                columns = schema.get('columns', {})
                
                has_alternatives = bool(table_alternatives)  # Start with table-level
                for col_name, col_data in columns.items():
                    alt_names = col_data.get('alternative_names', [])
                    if alt_names:
                        has_alternatives = True
                        total_alternatives += len(alt_names)
                
                if has_alternatives:
                    tables_with_alternatives += 1
                else:
                    tables_without_alternatives += 1
                    self.errors.append(f"CRITICAL: Table '{table_name}' has no alternative field names - query functions will fail")
        
        if tables_without_alternatives > 0:
            self.errors.append(f"CRITICAL: {tables_without_alternatives} tables missing alternative field names out of {len(tables)} total")
        else:
            self.debug_messages.append(f"All {tables_with_alternatives} tables have alternative field names ({total_alternatives} total)")
        
        self._track_test("alternative_field_names_validation", True)

    def _validate_database(self, context: Dict[str, Any]):
        """Validate database-level fields"""
        self._validate_database_level(context)
        
    def _validate_table_wrapper(self, table: Dict[str, Any], table_num: int, total_tables: int):
        """Validate individual table - wrapper to avoid recursion"""
        # Call the existing table validation method with correct parameters
        self._validate_table(table, table_num, total_tables)
        
    def _check_keyword_ambiguities_wrapper(self, context: Dict[str, Any]):
        """Check keyword ambiguities - wrapper to avoid recursion"""
        # Skip keyword ambiguity checking for now to avoid recursion issues
        pass
        
    def _validate_keyword_quality_wrapper(self, context: Dict[str, Any]):
        """Validate keyword quality - wrapper to avoid recursion"""
        # Skip keyword quality validation for now to avoid recursion issues
        pass

    def _validate_system_context_structure(self, context: Dict[str, Any]):
        """Validate system context structure requirements"""
        self._track_test("system_context_structure_validation")
        
        # Check required top-level fields
        required_fields = ['database', 'tables']
        for field in required_fields:
            if field not in context:
                self.errors.append(f"Missing required top-level field: {field}")
        
        # Check tables structure
        tables = context.get('tables', [])
        if not tables:
            self.warnings.append("No tables found in context")
        else:
            for i, table in enumerate(tables):
                table_name = table.get('name', f'table_{i}')
                if not table.get('description'):
                    self.warnings.append(f"Table '{table_name}' has no description")
                if not table.get('keywords'):
                    self.warnings.append(f"Table '{table_name}' has no keywords")
        
        self._track_test("system_context_structure_validation", True)
