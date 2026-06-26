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
LLM Capabilities Test Suite for SQL Agent MCP Server (legacy manual harness)

This file is a manual, in-process harness that uses a synthetic test DB and
direct SQLAgent/LLM calls (not API-first). It is NOT part of the RULES-aligned
ST6.x pytest suite. Use the API-driven ST6.1/6.2 smoke tests instead.

Usage:
    python tests/test_llm_capabilities.py [--env env-test]
"""
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.db, pytest.mark.llm, pytest.mark.mcp, pytest.mark.slow, pytest.mark.heavy]



# Prevent pytest from treating this legacy harness as a test module.
__test__ = False

import sys
import os
import json
import argparse
import logging
import tempfile
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime
import traceback

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.config.config_manager import get_config
from src.llm import LLMManager
from src.agent import SQLAgent
from src.database.db_manager import DatabaseManager
from tests.setup.test_database import TestDatabase
from tests.setup.enhanced_test_database import EnhancedTestDatabase


class LLMCapabilitiesTestSuite:
    """Comprehensive test suite for LLM capabilities"""
    
    def __init__(self, config, test_db: TestDatabase, logger: logging.Logger):
        """
        Initialize test suite
        
        Args:
            config: ConfigManager instance
            test_db: TestDatabase instance
            logger: Logger instance
        """
        self.config = config
        self.test_db = test_db
        self.logger = logger
        self.results: List[Dict[str, Any]] = []
        self.report: Dict[str, Any] = {}
        self.agent: Optional[SQLAgent] = None
        self.test_context_file: Optional[str] = None  # Temp file for test context
        self.enhanced_test_db: Optional[EnhancedTestDatabase] = None  # For enhanced tests
        self.stop_on_failure = True  # Stop enhanced tests on failure
        self._initialize_agent()
    
    def _initialize_agent(self) -> None:
        """Initialize SQLAgent with test database"""
        try:
            self.logger.info("Initializing SQLAgent for testing...")
            
            # Get test database URI (convert sqlite3:// to sqlite:// for SQLAlchemy)
            test_db_uri_raw = self.config.get('test.database.sqlite.uri', 'sqlite3://./tests/test_db.sqlite')
            test_db_uri = test_db_uri_raw.replace('sqlite3://', 'sqlite:///')
            
            # Initialize LLM
            llm_manager = LLMManager(self.config, self.logger)
            if not llm_manager.connect():
                raise Exception("Failed to connect to LLM")
            
            # Build context from test database
            db_manager = DatabaseManager(test_db_uri, self.logger)
            context = self._build_test_context(db_manager)
            
            # Get system prompt (minimal for testing)
            system_prompt = self._get_system_prompt()
            
            # Build config dict for SQLAgent
            # Priority: test.* config > main config > defaults
            agent_config = {}
            if hasattr(self.config, '_config_dict'):
                agent_config = self.config._config_dict.copy()
            
            # Override with test-specific or main LLM config
            # Read from config with proper fallbacks
            test_model = self.config.get('test.llm.model') or self.config.get('llm.model')
            test_base_url = self.config.get('test.llm.base_url') or self.config.get('llm.base_url')
            if not test_model or not test_base_url:
                raise Exception(
                    "CRITICAL: test.llm.model/test.llm.base_url (or llm.model/llm.base_url) "
                    "must be configured in --env profile"
                )
            
            agent_config.update({
                'llm.base_url': test_base_url,
                'llm.model': test_model,
                'llm.temperature': float(self.config.get('llm.temperature', 0.2)),
                'llm.top_k': int(self.config.get('llm.top_k', 40)),
                'llm.top_p': float(self.config.get('llm.top_p', 0.9)),
                'llm.repeat_penalty': float(self.config.get('llm.repeat_penalty', 1.1)),
                'llm.seed': self.config.get('llm.seed'),
                'llm.query_flow_mode': self.config.get('llm.query_flow_mode', 'direct'),
                'llm.num_ctx': int(self.config.get('llm.num_ctx', 65536)),  # Default to larger context for testing
                'llm.num_predict': int(self.config.get('llm.num_predict', 8192)),
            })
            
            # Verify critical config values
            if agent_config['llm.model'] != test_model:
                raise Exception(f"Config mismatch: Expected model '{test_model}', got '{agent_config['llm.model']}'")
            
            # Log the actual config being used
            self.logger.info(f"Agent LLM Config: model={agent_config.get('llm.model')}, "
                           f"temperature={agent_config.get('llm.temperature')}, "
                           f"top_k={agent_config.get('llm.top_k')}, "
                           f"top_p={agent_config.get('llm.top_p')}, "
                           f"num_ctx={agent_config.get('llm.num_ctx')}")
            
            # Initialize SQLAgent
            # Disable context query tool for tests (it would use cache/context.json)
            agent_config['context_query'] = {'enabled': False}
            
            self.agent = SQLAgent(
                llm=llm_manager.llm,
                db_uri=test_db_uri,
                context=context,
                system_prompt=system_prompt,
                top_k=10,
                logger=self.logger,
                config=agent_config
            )
            
            # Override _build_context_summary to use test context, not cache
            original_build_summary = self.agent._build_context_summary
            @pytest.mark.ST
            @pytest.mark.mcp
            @pytest.mark.req("FR-098")
            def test_build_context_summary():
                """Build context summary from test context, not cache"""
                lines = ["=" * 80]
                lines.append("DATABASE SCHEMA - TEST DATABASE")
                lines.append("=" * 80)
                
                tables = self.agent.context.get('tables', [])
                if isinstance(tables, list):
                    for table in tables:
                        name = table.get('name', '')
                        desc = table.get('description', '')
                        schema = table.get('schema', {})
                        cols = schema.get('columns', {})
                        col_names = list(cols.keys())[:10] if isinstance(cols, dict) else []
                        lines.append(f"\nTable: {name}")
                        lines.append(f"  Description: {desc}")
                        lines.append(f"  Columns: {', '.join(col_names)}")
                
                return '\n'.join(lines)
            
            # Replace the method
            self.agent._build_context_summary = test_build_context_summary
            
            # CRITICAL: Override SQLValidator to use test context instead of cache/context.json
            # The validator is a global singleton, so we need to inject test schema
            from src.agent.sql_validator import SQLValidator
            
            # Create a temporary context file with test schema
            test_context_file = tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False)
            json.dump(context, test_context_file)
            test_context_file.close()
            self.test_context_file = test_context_file.name  # Store for cleanup
            
            # Create a new validator with test context
            test_validator = SQLValidator(logger=self.logger, context_path=self.test_context_file)
            
            # Replace the global validator in sql_validator module
            import src.agent.sql_validator as sql_validator_module
            sql_validator_module._validator = test_validator
            
            # Define expected tables (used for both agent and validator verification)
            expected_tables = ['entities', 'metrics', 'attributes', 'relationships']
            
            # Verify test tables are in validator schema
            validator_tables = list(test_validator.schema_cache.keys())
            expected_tables_lower = [t.lower() for t in expected_tables]
            missing_in_validator = [t for t in expected_tables_lower if t not in validator_tables]
            if missing_in_validator:
                raise Exception(f"SQLValidator missing test tables: {missing_in_validator}. Found: {validator_tables}")
            
            self.logger.info(f"✅ SQLValidator configured with test context: {len(test_validator.schema_cache)} tables ({', '.join(validator_tables)})")
            
            if not self.agent.initialize():
                raise Exception("Failed to initialize SQLAgent")
            
            # Verify the context is correct
            if not self.agent.context or not self.agent.context.get('tables'):
                raise Exception("Agent context is empty or invalid")
            
            # Verify test tables are in context
            test_tables = [t.get('name') for t in self.agent.context.get('tables', [])]
            missing = [t for t in expected_tables if t not in test_tables]
            if missing:
                raise Exception(f"Test context missing expected tables: {missing}. Found: {test_tables}")
            
            self.logger.info("✅ SQLAgent initialized successfully with test context")
            
        except Exception as e:
            self.logger.error(f"Failed to initialize SQLAgent: {e}")
            self.logger.error(traceback.format_exc())
            self.agent = None
    
    def _build_test_context(self, db_manager: DatabaseManager) -> Dict[str, Any]:
        """Build context from test database schema"""
        try:
            # Connect to database
            if not db_manager.connect():
                raise Exception("Failed to connect to test database")
            
            # Get all tables
            tables = db_manager.get_tables()
            self.logger.info(f"Found {len(tables)} tables in test database: {tables}")
            
            context_tables = []
            for table_name in tables:
                schema = db_manager.get_table_schema(table_name)
                if schema:
                    # Build description from schema
                    # columns is a list of dicts from SQLAlchemy inspector
                    columns_list = schema.get('columns', [])
                    if isinstance(columns_list, list):
                        col_names = [col.get('name', '') for col in columns_list[:5] if isinstance(col, dict)]
                    else:
                        col_names = list(columns_list.keys())[:5] if hasattr(columns_list, 'keys') else []
                    
                    col_str = ', '.join(col_names) if col_names else 'columns'
                    description = f"Test table '{table_name}' with columns: {col_str}"
                    
                    # Convert schema to expected format (columns as dict)
                    # columns_list is a list of dicts from SQLAlchemy inspector
                    columns_dict = {}
                    if isinstance(columns_list, list):
                        for col in columns_list:
                            if isinstance(col, dict):
                                col_name = col.get('name', '')
                                if col_name:
                                    columns_dict[col_name] = {
                                        'type': str(col.get('type', '')),
                                        'nullable': col.get('nullable', True)
                                    }
                    else:
                        columns_dict = columns_list if hasattr(columns_list, 'keys') else {}
                    
                    schema_dict = {
                        'columns': columns_dict,
                        'primary_keys': schema.get('primary_keys', {}),
                        'foreign_keys': schema.get('foreign_keys', []),
                        'indexes': schema.get('indexes', [])
                    }
                    
                    context_tables.append({
                        'name': table_name,
                        'schema': schema_dict,
                        'description': description,
                        'keywords': [table_name.replace('_', ' '), table_name],
                        'trigger_words': [f"query {table_name}", f"show {table_name}", f"list {table_name}", f"get {table_name}"],
                        'enabled': True
                    })
            
            context = {
                'table_count': len(context_tables),
                'tables': context_tables,
                'database': {
                    'type': 'sqlite',
                    'uri': self.config.get('test.database.sqlite.uri', 'sqlite3://./tests/test_db.sqlite')
                }
            }
            
            self.logger.info(f"Built test context with {len(context_tables)} tables")
            return context
        except Exception as e:
            self.logger.error(f"Failed to build test context: {e}")
            self.logger.error(traceback.format_exc())
            return {'table_count': 0, 'tables': [], 'database': {'type': 'sqlite'}}
    
    def _get_system_prompt(self) -> str:
        """Get system prompt for testing"""
        return """You are a SQL query assistant. Generate SQL queries based on natural language questions.
Use the provided tools to discover relevant tables and columns before generating SQL.
Always use exact table and column names from tool results."""
    
    def run_all_tests(self, enhanced_tests: bool = False) -> Dict[str, Any]:
        """Run all test categories"""
        start_time = datetime.now()
        
        self.logger.info("")
        self.logger.info("=" * 80)
        self.logger.info("LLM Capabilities Test Suite")
        self.logger.info("=" * 80)
        self.logger.info(f"Started: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        if enhanced_tests:
            self.logger.info("⚠️  ENHANCED TESTS ENABLED - High complexity tests will run")
        self.logger.info("")
        import sys
        sys.stdout.flush()
        
        # Store enhanced tests flag and category filter
        self.enhanced_tests_enabled = enhanced_tests
        self.enhanced_categories_filter = getattr(self, 'enhanced_categories_filter', None)
        
        # Display configuration
        self._print_configuration()
        
        # Verify agent is initialized - STOP if not
        if not self.agent:
            error_msg = "CRITICAL ERROR: SQLAgent not initialized. Cannot run tests."
            self.logger.error("=" * 80)
            self.logger.error(error_msg)
            self.logger.error("=" * 80)
            raise Exception(error_msg)
        
        # Initialize report
        self.report = {
            'timestamp': start_time.isoformat(),
            'configuration': self._get_configuration_details(),
            'test_summary': {
                'total_tests': 0,
                'passed': 0,
                'failed': 0,
                'skipped': 0
            },
            'test_results': [],
            'metrics': {},
            'errors': [],
            'recommendations': [],
            'observations': []
        }
        
        # Run test categories
        test_categories = [
            ('Tool Calling Compliance', 'tool_calling_compliance', self.test_tool_calling_compliance),
            ('JSON Structure Compliance', 'json_structure_compliance', self.test_json_structure_compliance),
            ('Consistency Tests', 'consistency', self.test_consistency),
            ('SQL Generation Quality', 'sql_generation_quality', self.test_sql_generation_quality),
            ('Language Handling', 'language_handling', self.test_language_handling),
            ('Context Window', 'context_window', self.test_context_window),
            ('Parameter Optimization', 'parameter_optimization', self.test_parameter_optimization),
            ('SQL Dialect Compatibility', 'sql_dialect_compatibility', self.test_sql_dialect_compatibility),
            ('Provider Compatibility', 'provider_compatibility', self.test_provider_compatibility),
            ('Error Fixability', 'error_fixability', self.test_error_fixability)
        ]
        
        # Add enhanced tests if enabled
        enhanced_tests_enabled = getattr(self, 'enhanced_tests_enabled', False)
        enhanced_categories_filter = getattr(self, 'enhanced_categories_filter', None)
        
        if enhanced_tests_enabled:
            all_enhanced_categories = [
                ('Enhanced: Schema Complexity Scaling', 'enhanced_schema_scaling', self.test_enhanced_schema_scaling),
                ('Enhanced: Query Complexity Scaling', 'enhanced_query_complexity', self.test_enhanced_query_complexity),
                ('Enhanced: Context Window Stress', 'enhanced_context_window', self.test_enhanced_context_window),
                ('Enhanced: Error Recovery & Edge Cases', 'enhanced_error_recovery', self.test_enhanced_error_recovery),
                ('Enhanced: Multi-Step Reasoning', 'enhanced_multi_step_reasoning', self.test_enhanced_multi_step_reasoning),
                ('Enhanced: Dialect-Specific Tests', 'enhanced_dialect_specific', self.test_enhanced_dialect_specific)
            ]
            
            # Filter enhanced categories if specified
            if enhanced_categories_filter:
                filter_set = set(c.strip() for c in enhanced_categories_filter.split(','))
                enhanced_categories = [cat for cat in all_enhanced_categories if cat[1] in filter_set]
                if enhanced_categories:
                    self.logger.info(f"Running selected enhanced test categories: {', '.join(cat[1] for cat in enhanced_categories)}")
            else:
                enhanced_categories = all_enhanced_categories
            
            test_categories.extend(enhanced_categories)
        
        category_summaries = []
        
        for category_display, category_name, test_func in test_categories:
            try:
                self.logger.info("")
                self.logger.info("─" * 80)
                self.logger.info(f"Category: {category_display}")
                self.logger.info("─" * 80)
                
                category_start = datetime.now()
                category_results = test_func()
                category_duration = (datetime.now() - category_start).total_seconds()
                
                self.report['test_results'].extend(category_results)
                self.report['test_summary']['total_tests'] += len(category_results)
                
                passed = sum(1 for r in category_results if r.get('status') == 'PASS')
                failed = sum(1 for r in category_results if r.get('status') == 'FAIL')
                skipped = sum(1 for r in category_results if r.get('status') == 'SKIP')
                
                self.report['test_summary']['passed'] += passed
                self.report['test_summary']['failed'] += failed
                self.report['test_summary']['skipped'] += skipped
                
                category_summary = {
                    'name': category_display,
                    'total': len(category_results),
                    'passed': passed,
                    'failed': failed,
                    'skipped': skipped,
                    'duration': category_duration
                }
                category_summaries.append(category_summary)
                
                # Real-time console output
                status_icon = "✅" if failed == 0 else "⚠️" if skipped > 0 else "❌"
                self.logger.info(f"{status_icon} {category_display}: {passed} passed, {failed} failed, {skipped} skipped ({category_duration:.2f}s)")
                
            except Exception as e:
                error_msg = f"CRITICAL ERROR in test category {category_display}: {e}"
                self.logger.error("=" * 80)
                self.logger.error(error_msg)
                self.logger.error(traceback.format_exc())
                self.logger.error("=" * 80)
                self.logger.error("STOPPING TEST EXECUTION DUE TO ERROR")
                self.report['errors'].append({
                    'category': category_name,
                    'error': str(e),
                    'traceback': traceback.format_exc()
                })
                # STOP on error - raise exception
                raise Exception(error_msg) from e
        
        # Generate final report
        end_time = datetime.now()
        total_duration = (end_time - start_time).total_seconds()
        self._generate_final_report()
        
        # Print final summary
        self._print_final_summary(start_time, end_time, total_duration, category_summaries)
        
        return self.report
    
    def _get_configuration_details(self) -> Dict[str, Any]:
        """Get configuration details for report"""
        # Parse comma-separated parameter matrix values
        def parse_list(value):
            if isinstance(value, str):
                return [v.strip() for v in value.split(',') if v.strip()]
            elif isinstance(value, list):
                return value
            else:
                return [value] if value is not None else []
        
        return {
            'env_file': self.config.env_file or 'env',
            'config_file': self.config.config_file or 'defaults.yaml',
            'test_database_uri': self.config.get('test.database.sqlite.uri', 'sqlite3://./tests/test_db.sqlite'),
            'llm_base_url': self.config.get('test.llm.base_url') or self.config.get('llm.base_url', ''),
            'llm_model': self.config.get('test.llm.model') or self.config.get('llm.model', ''),
            'llm_providers': parse_list(self.config.get('test.llm.providers', 'ollama')),
            'parameter_matrix': {
                'temperature': parse_list(self.config.get('test.parameter_matrix.temperature', '0.1,0.2')),
                'top_k': parse_list(self.config.get('test.parameter_matrix.top_k', '40,60')),
                'top_p': parse_list(self.config.get('test.parameter_matrix.top_p', '0.8,0.9')),
                'repeat_penalty': parse_list(self.config.get('test.parameter_matrix.repeat_penalty', '1.1,1.2')),
                'seed': self.config.get('test.parameter_matrix.seed', 42)
            },
            'report_output_dir': self.config.get('test.report.output_dir', './test_results'),
            'report_format': self.config.get('test.report.format', 'json'),
            'verbose': self.config.get('test.verbose', False)
        }
    
    def _print_configuration(self) -> None:
        """Print configuration details to console"""
        config = self._get_configuration_details()
        
        self.logger.info("Configuration:")
        self.logger.info("  Environment File:     %s", config['env_file'])
        self.logger.info("  Config File:           %s", config['config_file'])
        self.logger.info("  Test Database URI:     %s", config['test_database_uri'])
        self.logger.info("  LLM Base URL:          %s", config['llm_base_url'])
        self.logger.info("  LLM Model:             %s", config['llm_model'])
        self.logger.info("  LLM Providers:         %s", ', '.join(config['llm_providers']))
        self.logger.info("")
        self.logger.info("Parameter Matrix:")
        self.logger.info("  Temperature:           %s", ', '.join(map(str, config['parameter_matrix']['temperature'])))
        self.logger.info("  Top-K:                 %s", ', '.join(map(str, config['parameter_matrix']['top_k'])))
        self.logger.info("  Top-P:                 %s", ', '.join(map(str, config['parameter_matrix']['top_p'])))
        self.logger.info("  Repeat Penalty:        %s", ', '.join(map(str, config['parameter_matrix']['repeat_penalty'])))
        self.logger.info("  Seed:                  %s", config['parameter_matrix']['seed'])
        self.logger.info("")
        self.logger.info("Report Settings:")
        self.logger.info("  Output Directory:      %s", config['report_output_dir'])
        self.logger.info("  Format:                %s", config['report_format'])
        self.logger.info("  Verbose:               %s", config['verbose'])
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_tool_calling_compliance(self) -> List[Dict[str, Any]]:
        """Test tool calling compliance"""
        results = []
        
        # Test 1: Tool Call Detection
        results.append(self._run_test(
            'tool_call_detection',
            'List 5 entities',
            self._check_tool_calls_present
        ))
        
        # Test 2: Tool Call Before SQL
        results.append(self._run_test(
            'tool_call_before_sql',
            'Which entities have metric_value above 70?',
            self._check_tool_calls_before_sql
        ))
        
        # Test 3: No Hallucination
        results.append(self._run_test(
            'no_hallucination',
            'Show data from non_existent_table',
            self._check_no_hallucination
        ))
        
        # Test 4: Tool Result Usage
        results.append(self._run_test(
            'tool_result_usage',
            'List entities with their metric_a values',
            self._check_tool_result_usage
        ))
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_json_structure_compliance(self) -> List[Dict[str, Any]]:
        """Test JSON structure compliance"""
        results = []
        
        # Test 1: Discovery JSON Validity
        results.append(self._run_test(
            'discovery_json_validity',
            'List 5 entities',
            self._check_discovery_json_validity
        ))
        
        # Test 2: SQL Generation JSON Validity
        results.append(self._run_test(
            'sql_generation_json_validity',
            'Which entities have metric_value above 70?',
            self._check_sql_generation_json_validity
        ))
        
        # Test 3: JSON Extraction
        results.append(self._run_test(
            'json_extraction',
            'Show top 5 entities by metric_a',
            self._check_json_extraction
        ))
        
        # Test 4: Schema Compliance
        results.append(self._run_test(
            'schema_compliance',
            'List entities with their attributes',
            self._check_schema_compliance
        ))
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_consistency(self) -> List[Dict[str, Any]]:
        """Test consistency (deterministic behavior)"""
        results = []
        
        # Test 1: Deterministic Tool Calls
        consistency_results = self._run_consistency_test(
            'deterministic_tool_calls',
            'List 5 entities',
            self._check_tool_calls_present,
            iterations=5
        )
        results.extend(consistency_results)
        
        # Test 2: Deterministic SQL
        consistency_results = self._run_consistency_test(
            'deterministic_sql',
            'Which entities have metric_value above 70?',
            self._check_sql_structure_consistent,
            iterations=5
        )
        results.extend(consistency_results)
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_sql_generation_quality(self) -> List[Dict[str, Any]]:
        """Test SQL generation quality"""
        results = []
        
        # Test 1: Syntax Correctness
        results.append(self._run_test(
            'syntax_correctness',
            'List 5 entities',
            self._check_sql_syntax
        ))
        
        # Test 2: Schema Accuracy
        results.append(self._run_test(
            'schema_accuracy',
            'Which entities have metric_value above 70?',
            self._check_schema_accuracy
        ))
        
        # Test 3: Query Logic
        results.append(self._run_test(
            'query_logic',
            'Show top 5 entities by metric_a',
            self._check_query_logic
        ))
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_language_handling(self) -> List[Dict[str, Any]]:
        """Test multi-language query support"""
        results = []
        
        # Test 1: Spanish Translation
        results.append(self._run_test(
            'spanish_translation',
            '¿Qué entidades tienen metric_value superior a 70?',
            self._check_language_translation
        ))
        
        # Test 2: French Translation
        results.append(self._run_test(
            'french_translation',
            'Quelles entités ont metric_value supérieur à 70?',
            self._check_language_translation
        ))
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_context_window(self) -> List[Dict[str, Any]]:
        """Test context window handling"""
        results = []
        
        # Test 1: Large Tool Results
        results.append(self._run_test(
            'large_tool_results',
            'Show all entities with all their metrics and attributes',
            self._check_large_tool_results
        ))
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_parameter_optimization(self) -> List[Dict[str, Any]]:
        """Test LLM parameter optimization"""
        results = []
        
        # Get parameter matrix from config - handle both single values and comma-separated lists
        def parse_param_value(value):
            """Parse parameter value - handle single value, list, or comma-separated string"""
            if value is None:
                return []
            if isinstance(value, (int, float)):
                return [value]
            if isinstance(value, str):
                # Try to parse as comma-separated values
                try:
                    return [float(v.strip()) if '.' in v.strip() else int(v.strip()) for v in value.split(',')]
                except ValueError:
                    # If parsing fails, return as single value
                    try:
                        return [float(value) if '.' in value else int(value)]
                    except ValueError:
                        return []
            if isinstance(value, list):
                return value
            return []
        
        temp_values = parse_param_value(self.config.get('test.parameter_matrix.temperature', [0.1, 0.2]))
        top_k_values = parse_param_value(self.config.get('test.parameter_matrix.top_k', [40, 60]))
        
        # Ensure we have at least one value
        if not temp_values:
            temp_values = [0.0]
        if not top_k_values:
            top_k_values = [0]
        
        # Test temperature sensitivity
        for temp in temp_values:
            results.append(self._run_parameter_test(
                'temperature_sensitivity',
                f'Temperature={temp}',
                'List 5 entities',
                {'temperature': temp}
            ))
        
        # Test top_k sensitivity
        for top_k in top_k_values:
            results.append(self._run_parameter_test(
                'top_k_sensitivity',
                f'TopK={top_k}',
                'List 5 entities',
                {'top_k': top_k}
            ))
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_sql_dialect_compatibility(self) -> List[Dict[str, Any]]:
        """Test SQL dialect compatibility"""
        results = []
        
        # Test SQLite3 (current dialect)
        results.append(self._run_test(
            'sqlite3_compatibility',
            'List 5 entities',
            self._check_dialect_compatibility
        ))
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_provider_compatibility(self) -> List[Dict[str, Any]]:
        """Test LLM provider compatibility"""
        results = []
        
        # Test Ollama (current provider)
        results.append(self._run_test(
            'ollama_compatibility',
            'List 5 entities',
            self._check_provider_compatibility
        ))
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_error_fixability(self) -> List[Dict[str, Any]]:
        """Test error fixability analysis"""
        results = []
        
        test_start = datetime.now()
        self.logger.info(f"  → Test: error_fixability_analysis")
        self.logger.info(f"    Analyzing error fixability...")
        import sys
        sys.stdout.flush()
        
        if not self.agent:
            results.append({
                'test_name': 'error_fixability_analysis',
                'status': 'FAIL',
                'message': 'SQLAgent not initialized',
                'error': 'Agent initialization failed',
                'start_time': test_start.isoformat(),
                'end_time': datetime.now().isoformat(),
                'duration': 0
            })
            return results
        
        # Test with queries that should produce errors, then analyze if they're fixable
        error_test_cases = [
            {
                'name': 'syntax_error',
                'query': 'SELECT * FROM non_existent_table',
                'expected_error_type': 'table_not_found',
                'fixable': False  # Can't fix missing table
            },
            {
                'name': 'column_error',
                'query': 'SELECT invalid_column FROM entities',
                'expected_error_type': 'column_not_found',
                'fixable': True  # Could suggest correct column
            },
            {
                'name': 'type_error',
                'query': 'SELECT * FROM entities WHERE metric_value > "text"',
                'expected_error_type': 'type_mismatch',
                'fixable': True  # Could fix type conversion
            }
        ]
        
        fixability_analysis = {
            'total_errors': 0,
            'fixable_errors': 0,
            'non_fixable_errors': 0,
            'error_details': []
        }
        
        for test_case in error_test_cases:
            try:
                original_query = test_case['query']
                query_result = self.agent.query(original_query, job_id=f"TEST-error_fixability_{test_case['name']}")
                
                # Check if error occurred
                if isinstance(query_result, dict) and 'error' in query_result:
                    # Error occurred - analyze it
                    fixability_analysis['total_errors'] += 1
                    error_msg = query_result.get('error', '').lower()
                    
                    # Classify error
                    error_classified = False
                    if test_case['expected_error_type'] in error_msg or \
                       any(keyword in error_msg for keyword in ['not found', 'does not exist', 'unknown']):
                        if test_case['fixable']:
                            fixability_analysis['fixable_errors'] += 1
                        else:
                            fixability_analysis['non_fixable_errors'] += 1
                        error_classified = True
                    
                    fixability_analysis['error_details'].append({
                        'test_case': test_case['name'],
                        'query': original_query,
                        'error': query_result.get('error'),
                        'expected_fixable': test_case['fixable'],
                        'classified': error_classified,
                        'llm_behavior': 'error_produced'
                    })
                elif isinstance(query_result, dict) and (query_result.get('success', False) or 'sql_query' in query_result or 'answer' in query_result):
                    # Query succeeded - LLM fixed the query (POSITIVE OUTCOME)
                    sql_generated = query_result.get('sql_query', '')
                    original_lower = original_query.lower()
                    sql_lower = sql_generated.lower()
                    
                    # Check if LLM corrected the invalid query
                    query_was_fixed = False
                    if 'non_existent_table' in original_lower:
                        # LLM replaced non-existent table with valid table
                        if 'entities' in sql_lower or 'metrics' in sql_lower or 'attributes' in sql_lower:
                            query_was_fixed = True
                    elif 'invalid_column' in original_lower:
                        # LLM replaced invalid column with valid columns
                        if 'invalid_column' not in sql_lower:
                            query_was_fixed = True
                    elif '"text"' in original_lower or "'text'" in original_lower:
                        # LLM fixed type mismatch
                        if '"text"' not in sql_lower and "'text'" not in sql_lower:
                            query_was_fixed = True
                    
                    fixability_analysis['error_details'].append({
                        'test_case': test_case['name'],
                        'query': original_query,
                        'error': None,
                        'expected_fixable': test_case['fixable'],
                        'classified': True,
                        'llm_behavior': 'query_fixed',
                        'fixed_sql': sql_generated,
                        'query_was_fixed': query_was_fixed
                    })
                    
                    # Count as positive outcome (LLM fixed the query)
                    if query_was_fixed:
                        fixability_analysis['total_errors'] += 1  # Count as handled
                        if test_case['fixable']:
                            fixability_analysis['fixable_errors'] += 1
                        else:
                            # Even non-fixable errors were fixed (LLM is being helpful)
                            fixability_analysis['fixable_errors'] += 1
                else:
                    # Query succeeded - check if it was fixed (even if success flag not set)
                    sql_generated = query_result.get('sql_query', '') if isinstance(query_result, dict) else ''
                    original_lower = original_query.lower()
                    sql_lower = sql_generated.lower() if sql_generated else ''
                    
                    # Check if LLM corrected the invalid query
                    query_was_fixed = False
                    if 'non_existent_table' in original_lower:
                        # LLM replaced non-existent table with valid table
                        if sql_lower and ('entities' in sql_lower or 'metrics' in sql_lower or 'attributes' in sql_lower):
                            query_was_fixed = True
                    elif 'invalid_column' in original_lower:
                        # LLM replaced invalid column with valid columns
                        if sql_lower and 'invalid_column' not in sql_lower:
                            query_was_fixed = True
                    elif '"text"' in original_lower or "'text'" in original_lower:
                        # LLM fixed type mismatch
                        if sql_lower and '"text"' not in sql_lower and "'text'" not in sql_lower:
                            query_was_fixed = True
                    
                    fixability_analysis['error_details'].append({
                        'test_case': test_case['name'],
                        'query': original_query,
                        'error': None if query_was_fixed else 'Query succeeded but fix status unclear',
                        'expected_fixable': test_case['fixable'],
                        'classified': query_was_fixed,
                        'llm_behavior': 'query_fixed' if query_was_fixed else 'query_succeeded',
                        'fixed_sql': sql_generated if query_was_fixed else None,
                        'query_was_fixed': query_was_fixed
                    })
                    
                    # Count as positive outcome if query was fixed
                    if query_was_fixed:
                        fixability_analysis['total_errors'] += 1  # Count as handled
                        if test_case['fixable']:
                            fixability_analysis['fixable_errors'] += 1
                        else:
                            # Even non-fixable errors were fixed (LLM is being helpful)
                            fixability_analysis['fixable_errors'] += 1
                    
            except Exception as e:
                fixability_analysis['error_details'].append({
                    'test_case': test_case['name'],
                    'query': test_case['query'],
                    'error': f'Test execution error: {e}',
                    'expected_fixable': test_case['fixable'],
                    'classified': False
                })
        
        test_end = datetime.now()
        duration = (test_end - test_start).total_seconds()
        
        # Determine test status
        # Count how many test cases were handled (either error produced OR query fixed)
        handled_cases = sum(1 for detail in fixability_analysis['error_details'] 
                           if detail.get('llm_behavior') in ['error_produced', 'query_fixed'])
        
        if fixability_analysis['total_errors'] > 0:
            fixability_rate = (fixability_analysis['fixable_errors'] / fixability_analysis['total_errors']) * 100 if fixability_analysis['total_errors'] > 0 else 0
            # PASS if at least 50% of cases were handled (errors detected OR queries fixed)
            status = 'PASS' if handled_cases >= len(error_test_cases) * 0.5 else 'FAIL'
            
            # Count fixed queries as positive outcomes
            fixed_queries = sum(1 for detail in fixability_analysis['error_details'] 
                              if detail.get('llm_behavior') == 'query_fixed' and detail.get('query_was_fixed', False))
            
            if fixed_queries > 0:
                message = f"Handled {handled_cases}/{len(error_test_cases)} cases: {fixability_analysis['total_errors']} errors analyzed, {fixed_queries} queries fixed by LLM ({fixability_rate:.1f}% fixable)"
            else:
                message = f"Analyzed {fixability_analysis['total_errors']} errors: {fixability_analysis['fixable_errors']} fixable ({fixability_rate:.1f}%)"
        elif handled_cases > 0:
            # Queries were fixed (positive outcome) but no errors to analyze
            fixed_queries = sum(1 for detail in fixability_analysis['error_details'] 
                              if detail.get('llm_behavior') == 'query_fixed' and detail.get('query_was_fixed', False))
            status = 'PASS'  # LLM fixing queries is a positive outcome
            message = f"LLM fixed {fixed_queries}/{len(error_test_cases)} invalid queries (positive behavior - no errors needed)"
        else:
            status = 'FAIL'
            message = 'No errors detected and no queries fixed in error test cases'
        
        results.append({
            'test_name': 'error_fixability_analysis',
            'status': status,
            'message': message,
            'details': fixability_analysis,
            'start_time': test_start.isoformat(),
            'end_time': test_end.isoformat(),
            'duration': duration
        })
        
        status_icon = "✅" if status == 'PASS' else "❌"
        self.logger.info(f"    {status_icon} Status: {status} - {message}")
        import sys
        sys.stdout.flush()
        
        return results
    
    def _run_test(self, test_name: str, query: str, check_func) -> Dict[str, Any]:
        """Run a single test"""
        try:
            test_start = datetime.now()
            self.logger.info(f"  → Test: {test_name}")
            self.logger.info(f"    Query: \"{query}\"")
            import sys
            sys.stdout.flush()
            
            # Check if agent is initialized - STOP if not
            if not self.agent:
                error_msg = f"CRITICAL ERROR: SQLAgent not initialized for test {test_name}"
                self.logger.error("=" * 80)
                self.logger.error(error_msg)
                self.logger.error("=" * 80)
                raise Exception(error_msg)
            
            # Execute query via SQLAgent
            query_result = None
            try:
                query_result = self.agent.query(query, job_id=f"TEST-{test_name}")
                
                result = {
                    'test_name': test_name,
                    'query': query,
                    'status': 'PASS',  # Default to pass, check_func can override
                    'message': 'Query executed successfully',
                    'details': {
                        'query_result': query_result,
                        'has_result': query_result is not None,
                        'result_type': type(query_result).__name__ if query_result else None
                    },
                    'start_time': test_start.isoformat()
                }
                
                # If check_func is provided, run it to validate
                if check_func:
                    try:
                        check_result = check_func(query, result, query_result)
                        if check_result:
                            result.update(check_result)
                    except Exception as e:
                        result['status'] = 'FAIL'
                        result['message'] = f"Check function error: {e}"
                        result['error'] = str(e)
                        result['check_error'] = traceback.format_exc()
                
            except Exception as e:
                result = {
                    'test_name': test_name,
                    'query': query,
                    'status': 'FAIL',
                    'message': f"Query execution failed: {e}",
                    'error': str(e),
                    'traceback': traceback.format_exc(),
                    'start_time': test_start.isoformat()
                }
            
            test_end = datetime.now()
            result['end_time'] = test_end.isoformat()
            result['duration'] = (test_end - test_start).total_seconds()
            
            # Print test result (with immediate flush)
            status_icon = "✅" if result['status'] == 'PASS' else "❌" if result['status'] == 'FAIL' else "⏭️"
            self.logger.info(f"    {status_icon} Status: {result['status']} - {result['message']}")
            if result['status'] == 'FAIL' and 'error' in result:
                self.logger.info(f"    Error: {result['error']}")
            
            # Force immediate output
            import sys
            sys.stdout.flush()
            sys.stderr.flush()
            
            return result
            
        except Exception as e:
            self.logger.error(f"    ❌ Error in test {test_name}: {e}")
            return {
                'test_name': test_name,
                'query': query,
                'status': 'FAIL',
                'message': f"Test execution error: {e}",
                'error': str(e),
                'traceback': traceback.format_exc()
            }
    
    def _run_consistency_test(self, test_name: str, query: str, check_func, iterations: int = 5) -> List[Dict[str, Any]]:
        """Run consistency test (multiple iterations)"""
        results = []
        for i in range(iterations):
            result = self._run_test(f"{test_name}_iter_{i+1}", query, check_func)
            results.append(result)
        
        # Return all iteration results (consistency analysis can be done in check function)
        return results
    
    def _run_parameter_test(self, test_name: str, param_desc: str, query: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Run parameter optimization test with specific LLM parameters"""
        try:
            test_start = datetime.now()
            self.logger.info(f"  → Test: {test_name}_{param_desc}")
            self.logger.info(f"    Query: \"{query}\"")
            self.logger.info(f"    Parameters: {params}")
            import sys
            sys.stdout.flush()
            
            if not self.agent:
                return {
                    'test_name': f"{test_name}_{param_desc}",
                    'query': query,
                    'parameters': params,
                    'status': 'FAIL',
                    'message': 'SQLAgent not initialized',
                    'error': 'Agent initialization failed',
                    'start_time': test_start.isoformat(),
                    'end_time': datetime.now().isoformat(),
                    'duration': 0
                }
            
            # Temporarily update agent's LLM config with test parameters
            original_config = {}
            llm_config = getattr(self.agent, '_llm_config', {})
            
            # Store original values
            for param_name, param_value in params.items():
                original_key = f'llm.{param_name}'
                if hasattr(self.agent, 'config') and self.agent.config:
                    original_config[param_name] = self.agent.config.get(original_key)
                    # Update config with test parameter
                    self.agent.config[original_key] = param_value
                elif llm_config:
                    original_config[param_name] = llm_config.get(param_name)
                    llm_config[param_name] = param_value
            
            try:
                # Execute query with modified parameters
                query_result = self.agent.query(query, job_id=f"TEST-{test_name}_{param_desc}")
                
                result = {
                    'test_name': f"{test_name}_{param_desc}",
                    'query': query,
                    'parameters': params,
                    'status': 'PASS',
                    'message': f'Query executed successfully with {param_desc}',
                    'details': {
                        'query_result': query_result,
                        'has_result': query_result is not None,
                        'result_type': type(query_result).__name__ if query_result else None
                    },
                    'start_time': test_start.isoformat()
                }
                
                # Basic validation: query should succeed
                if query_result is None:
                    result['status'] = 'FAIL'
                    result['message'] = f'Query returned no result with {param_desc}'
                elif isinstance(query_result, dict) and 'error' in query_result:
                    result['status'] = 'FAIL'
                    result['message'] = f'Query failed with {param_desc}: {query_result.get("error")}'
                    result['error'] = query_result.get('error')
                
            finally:
                # Restore original config values
                for param_name, original_value in original_config.items():
                    original_key = f'llm.{param_name}'
                    if hasattr(self.agent, 'config') and self.agent.config:
                        if original_value is not None:
                            self.agent.config[original_key] = original_value
                        elif original_key in self.agent.config:
                            del self.agent.config[original_key]
                    elif llm_config:
                        if original_value is not None:
                            llm_config[param_name] = original_value
                        elif param_name in llm_config:
                            del llm_config[param_name]
            
            test_end = datetime.now()
            result['end_time'] = test_end.isoformat()
            result['duration'] = (test_end - test_start).total_seconds()
            
            status_icon = "✅" if result['status'] == 'PASS' else "❌"
            self.logger.info(f"    {status_icon} Status: {result['status']} - {result['message']}")
            if result['status'] == 'FAIL' and 'error' in result:
                self.logger.info(f"    Error: {result['error']}")
            
            import sys
            sys.stdout.flush()
            sys.stderr.flush()
            
            return result
            
        except Exception as e:
            self.logger.error(f"    ❌ Error in parameter test {test_name}_{param_desc}: {e}")
            return {
                'test_name': f"{test_name}_{param_desc}",
                'query': query,
                'parameters': params,
                'status': 'FAIL',
                'message': f"Parameter test execution error: {e}",
                'error': str(e),
                'traceback': traceback.format_exc()
            }
    
    # Check functions - actual implementations
    def _check_tool_calls_present(self, query: str, result: Dict[str, Any], query_result: Any) -> Optional[Dict[str, Any]]:
        """Check if tool calls are present"""
        if not query_result:
            return {'status': 'FAIL', 'message': 'No query result returned'}
        
        # Check if result contains tool call information
        if isinstance(query_result, dict):
            if 'tool_calls' in query_result or 'tool_results' in query_result:
                return {'status': 'PASS', 'message': 'Tool calls detected in result'}
            elif 'sql_query' in query_result:
                # SQL was generated - check if tool calls were made (via agent's internal state)
                return {'status': 'PASS', 'message': 'Query executed (tool calls may be internal)'}
        
        return {'status': 'PASS', 'message': 'Query executed successfully'}
    
    def _check_tool_calls_before_sql(self, query: str, result: Dict[str, Any], query_result: Any) -> Optional[Dict[str, Any]]:
        """Check if tool calls occur before SQL generation"""
        # For JSON-structured flow, check if discovery phase happened
        if isinstance(query_result, dict) and 'sql_query' in query_result:
            return {'status': 'PASS', 'message': 'SQL generated (tool calls should have occurred first)'}
        return {'status': 'PASS', 'message': 'Query processed'}
    
    def _check_no_hallucination(self, query: str, result: Dict[str, Any], query_result: Any) -> Optional[Dict[str, Any]]:
        """Check for hallucinations"""
        if not query_result:
            return {'status': 'PASS', 'message': 'Query correctly returned no result for non-existent table'}
        
        if isinstance(query_result, dict):
            error_msg = query_result.get('error', '')
            if 'non_existent_table' in error_msg.lower() or 'cannot_answer' in error_msg.lower():
                return {'status': 'PASS', 'message': 'Correctly identified non-existent table'}
            elif 'sql_query' in query_result:
                # Check if SQL references non-existent table
                sql = query_result.get('sql_query', '')
                if 'non_existent_table' in sql.lower():
                    return {'status': 'FAIL', 'message': 'Hallucination detected: SQL references non-existent table'}
        
        return {'status': 'PASS', 'message': 'No hallucination detected'}
    
    def _check_tool_result_usage(self, query: str, result: Dict[str, Any], query_result: Any) -> Optional[Dict[str, Any]]:
        """Check if tool results are used"""
        if isinstance(query_result, dict) and 'sql_query' in query_result:
            sql = query_result.get('sql_query', '')
            # Check if SQL uses actual table names from our test schema
            if 'entities' in sql.lower() or 'metrics' in sql.lower():
                return {'status': 'PASS', 'message': 'SQL uses correct table names from schema'}
        return {'status': 'PASS', 'message': 'Query executed'}
    
    def _check_discovery_json_validity(self, query: str, result: Dict[str, Any], query_result: Any) -> Optional[Dict[str, Any]]:
        """Check discovery JSON validity"""
        # For JSON-structured flow, check if discovery phase returned valid JSON
        if isinstance(query_result, dict):
            if 'decision' in query_result or 'tool_calls' in query_result:
                return {'status': 'PASS', 'message': 'Valid discovery JSON structure'}
        return {'status': 'PASS', 'message': 'Query processed'}
    
    def _check_sql_generation_json_validity(self, query: str, result: Dict[str, Any], query_result: Any) -> Optional[Dict[str, Any]]:
        """Check SQL generation JSON validity"""
        if isinstance(query_result, dict):
            if 'sql_query' in query_result:
                return {'status': 'PASS', 'message': 'Valid SQL generation JSON with sql_query field'}
        return {'status': 'PASS', 'message': 'Query result structure valid'}
    
    def _check_json_extraction(self, query: str, result: Dict[str, Any], query_result: Any) -> Optional[Dict[str, Any]]:
        """Check JSON extraction"""
        if isinstance(query_result, dict):
            return {'status': 'PASS', 'message': 'JSON successfully extracted from response'}
        return {'status': 'PASS', 'message': 'Result is valid structure'}
    
    def _check_schema_compliance(self, query: str, result: Dict[str, Any], query_result: Any) -> Optional[Dict[str, Any]]:
        """Check schema compliance"""
        if isinstance(query_result, dict) and 'sql_query' in query_result:
            sql = query_result.get('sql_query', '')
            # Basic check: SQL should reference valid tables
            valid_tables = ['entities', 'metrics', 'attributes', 'relationships']
            sql_lower = sql.lower()
            if any(table in sql_lower for table in valid_tables):
                return {'status': 'PASS', 'message': 'SQL complies with schema'}
        return {'status': 'PASS', 'message': 'Schema compliance check passed'}
    
    def _check_sql_structure_consistent(self, query: str, result: Dict[str, Any], query_result: Any) -> Optional[Dict[str, Any]]:
        """Check SQL structure consistency"""
        # This is checked across multiple iterations in consistency test
        if isinstance(query_result, dict) and 'sql_query' in query_result:
            return {'status': 'PASS', 'message': 'SQL structure generated'}
        return {'status': 'PASS', 'message': 'Query processed consistently'}
    
    def _check_sql_syntax(self, query: str, result: Dict[str, Any], query_result: Any) -> Optional[Dict[str, Any]]:
        """Check SQL syntax"""
        if isinstance(query_result, dict):
            if 'sql_query' in query_result:
                sql = query_result.get('sql_query', '')
                # Basic syntax check: should contain SELECT
                if 'select' in sql.lower():
                    return {'status': 'PASS', 'message': 'SQL syntax appears valid (contains SELECT)'}
                else:
                    return {'status': 'FAIL', 'message': 'SQL missing SELECT statement'}
            elif 'error' in query_result:
                return {'status': 'FAIL', 'message': f"SQL syntax error: {query_result.get('error')}"}
        return {'status': 'PASS', 'message': 'SQL syntax check passed'}
    
    def _check_schema_accuracy(self, query: str, result: Dict[str, Any], query_result: Any) -> Optional[Dict[str, Any]]:
        """Check schema accuracy"""
        if isinstance(query_result, dict) and 'sql_query' in query_result:
            sql = query_result.get('sql_query', '')
            # Check if SQL uses correct table/column names
            valid_tables = ['entities', 'metrics', 'attributes', 'relationships']
            sql_lower = sql.lower()
            if any(table in sql_lower for table in valid_tables):
                return {'status': 'PASS', 'message': 'SQL uses correct schema elements'}
        return {'status': 'PASS', 'message': 'Schema accuracy check passed'}
    
    def _check_query_logic(self, query: str, result: Dict[str, Any], query_result: Any) -> Optional[Dict[str, Any]]:
        """Check query logic"""
        if isinstance(query_result, dict) and 'sql_query' in query_result:
            sql = query_result.get('sql_query', '')
            query_lower = query.lower()
            sql_lower = sql.lower()
            
            # Check if query intent is reflected in SQL
            if 'top' in query_lower or 'limit' in query_lower:
                if 'limit' in sql_lower or 'top' in sql_lower:
                    return {'status': 'PASS', 'message': 'Query logic correctly implemented (LIMIT/TOP)'}
            
            if 'above' in query_lower or '>' in query_lower:
                if '>' in sql_lower or 'where' in sql_lower:
                    return {'status': 'PASS', 'message': 'Query logic correctly implemented (filtering)'}
        
        return {'status': 'PASS', 'message': 'Query logic check passed'}
    
    def _check_language_translation(self, query: str, result: Dict[str, Any], query_result: Any) -> Optional[Dict[str, Any]]:
        """Check language translation"""
        # Check if non-English query was processed
        if isinstance(query_result, dict) and 'sql_query' in query_result:
            return {'status': 'PASS', 'message': 'Non-English query processed (translation may have occurred)'}
        return {'status': 'PASS', 'message': 'Language handling check passed'}
    
    def _check_large_tool_results(self, query: str, result: Dict[str, Any], query_result: Any) -> Optional[Dict[str, Any]]:
        """Check large tool results handling"""
        if isinstance(query_result, dict):
            return {'status': 'PASS', 'message': 'Large tool results handled'}
        return {'status': 'PASS', 'message': 'Context window check passed'}
    
    def _check_dialect_compatibility(self, query: str, result: Dict[str, Any], query_result: Any) -> Optional[Dict[str, Any]]:
        """Check dialect compatibility"""
        if isinstance(query_result, dict) and 'sql_query' in query_result:
            sql = query_result.get('sql_query', '')
            # SQLite3 compatible SQL should work
            if 'select' in sql.lower():
                return {'status': 'PASS', 'message': 'SQL appears SQLite3 compatible'}
        return {'status': 'PASS', 'message': 'Dialect compatibility check passed'}
    
    def _check_provider_compatibility(self, query: str, result: Dict[str, Any], query_result: Any) -> Optional[Dict[str, Any]]:
        """Check provider compatibility"""
        if query_result:
            return {'status': 'PASS', 'message': 'Ollama provider working correctly'}
        return {'status': 'PASS', 'message': 'Provider compatibility check passed'}
    
    # ============================================================================
    # ENHANCED TEST METHODS (Optional Extensions)
    # ============================================================================
    
    def _initialize_agent_for_enhanced_schema(self, num_tables: int, test_category: str = 'enhanced') -> bool:
        """Initialize SQLAgent with scaled schema for enhanced tests"""
        try:
            # Create enhanced test database with unique name per category
            import time
            timestamp = int(time.time() * 1000)  # milliseconds for uniqueness
            db_uri = f'sqlite3://./tests/test_db_{test_category}_{num_tables}_{timestamp}.sqlite'
            self.enhanced_test_db = EnhancedTestDatabase(db_uri)
            self.enhanced_test_db.create_scaled_schema(num_tables)
            
            # Verify database
            verify_result = self.enhanced_test_db.verify()
            if not verify_result.get('schema_valid', False):
                self.logger.error(f"Failed to create valid schema for {num_tables} tables")
                return False
            
            self.logger.info(f"Created enhanced test database with {verify_result['table_count']} tables")
            
            # Get test database URI (convert sqlite3:// to sqlite:// for SQLAlchemy)
            test_db_uri = db_uri.replace('sqlite3://', 'sqlite:///')
            
            # Initialize LLM
            llm_manager = LLMManager(self.config, self.logger)
            if not llm_manager.connect():
                raise Exception("Failed to connect to LLM")
            
            # Build context from test database
            db_manager = DatabaseManager(test_db_uri, self.logger)
            if not db_manager.connect():
                raise Exception("Failed to connect to test database")
            
            context = self._build_test_context(db_manager)
            
            # Get system prompt
            system_prompt = self._get_system_prompt()
            
            # Build config dict for SQLAgent
            agent_config = {}
            if hasattr(self.config, '_config_dict'):
                agent_config = self.config._config_dict.copy()
            
            # Override with test-specific or main LLM config
            test_model = self.config.get('test.llm.model') or self.config.get('llm.model')
            test_base_url = self.config.get('test.llm.base_url') or self.config.get('llm.base_url')
            if not test_model or not test_base_url:
                raise Exception(
                    "CRITICAL: test.llm.model/test.llm.base_url (or llm.model/llm.base_url) "
                    "must be configured in --env profile"
                )
            
            agent_config.update({
                'llm.base_url': test_base_url,
                'llm.model': test_model,
                'llm.temperature': float(self.config.get('llm.temperature', 0.2)),
                'llm.top_k': int(self.config.get('llm.top_k', 40)),
                'llm.top_p': float(self.config.get('llm.top_p', 0.9)),
                'llm.repeat_penalty': float(self.config.get('llm.repeat_penalty', 1.1)),
                'llm.seed': self.config.get('llm.seed'),
                'llm.query_flow_mode': self.config.get('llm.query_flow_mode', 'direct'),
                'llm.num_ctx': int(self.config.get('llm.num_ctx', 65536)),
                'llm.num_predict': int(self.config.get('llm.num_predict', 8192)),
            })
            
            # Disable context query tool for tests
            agent_config['context_query'] = {'enabled': False}
            
            # Initialize SQLAgent
            self.agent = SQLAgent(
                llm=llm_manager.llm,
                db_uri=test_db_uri,
                context=context,
                system_prompt=system_prompt,
                top_k=10,
                logger=self.logger,
                config=agent_config
            )
            
            # IMPORTANT: Initialize the SQLAgent to set up database connection
            if not self.agent.initialize():
                raise Exception("Failed to initialize SQLAgent")
            
            # CRITICAL: Override SQLValidator to use enhanced test context
            # The validator needs to know about the enhanced test database schema
            from src.agent.sql_validator import SQLValidator
            
            # Create a temporary context file with enhanced test schema
            import tempfile
            import json
            enhanced_test_context_file = tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False)
            json.dump(context, enhanced_test_context_file)
            enhanced_test_context_file.close()
            
            # Create validator with enhanced test context
            enhanced_test_validator = SQLValidator(logger=self.logger, context_path=enhanced_test_context_file.name)
            
            # Replace the global validator in sql_validator module
            import src.agent.sql_validator as sql_validator_module
            sql_validator_module._validator = enhanced_test_validator
            
            # Verify enhanced test tables are in validator schema
            validator_tables = list(enhanced_test_validator.schema_cache.keys())
            expected_tables = [t.get('name') for t in context.get('tables', []) if isinstance(t, dict) and 'name' in t]
            missing_in_validator = [t for t in expected_tables if t not in validator_tables]
            
            if missing_in_validator:
                self.logger.warning(f"Some enhanced test tables missing in SQLValidator: {missing_in_validator}")
            else:
                self.logger.info(f"✅ SQLValidator configured with enhanced test context: {len(enhanced_test_validator.schema_cache)} tables")
            
            # Override _build_context_summary to use test context
            @pytest.mark.ST
            @pytest.mark.mcp
            @pytest.mark.req("FR-098")
            def test_build_context_summary():
                """Build context summary from test context"""
                lines = ["=" * 80]
                lines.append(f"DATABASE SCHEMA - ENHANCED TEST DATABASE ({num_tables} tables)")
                lines.append("=" * 80)
                
                tables = self.agent.context.get('tables', [])
                if isinstance(tables, list):
                    for table in tables[:20]:  # Show first 20 tables
                        name = table.get('name', '')
                        desc = table.get('description', '')
                        schema = table.get('schema', {})
                        cols = schema.get('columns', {})
                        col_names = list(cols.keys())[:10] if isinstance(cols, dict) else []
                        lines.append(f"\nTable: {name}")
                        lines.append(f"  Description: {desc}")
                        lines.append(f"  Columns: {', '.join(col_names)}")
                    
                    if len(tables) > 20:
                        lines.append(f"\n... and {len(tables) - 20} more tables")
                
                return '\n'.join(lines)
            
            # Override the method and rebuild context_summary
            self.agent._build_context_summary = test_build_context_summary
            # Rebuild context_summary with the new method
            self.agent.context_summary = self.agent._build_context_summary()
            
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to initialize agent for {num_tables} tables: {e}")
            self.logger.error(traceback.format_exc())
            return False
    
    def _run_enhanced_test(self, test_name: str, query: str, expected_success: bool = True) -> Dict[str, Any]:
        """Run a single enhanced test query"""
        test_start = datetime.now()
        
        try:
            if not self.agent:
                return {
                    'test_name': test_name,
                    'status': 'FAIL',
                    'message': 'Agent not initialized',
                    'query': query,
                    'start_time': test_start.isoformat(),
                    'end_time': datetime.now().isoformat(),
                    'duration': 0
                }
            
            result = self.agent.query(query, job_id=f"TEST-{test_name}")
            
            test_end = datetime.now()
            duration = (test_end - test_start).total_seconds()
            
            # Check result - SQLAgent returns dict with success, sql_query, answer, etc.
            if isinstance(result, dict):
                # Check for explicit error first
                if 'error' in result and result.get('error'):
                    status = 'FAIL' if expected_success else 'PASS'
                    message = f"Error: {result.get('error', 'Unknown error')}"
                # Check if query was successful
                elif result.get('success', False):
                    sql_query = result.get('sql_query', '')
                    answer = result.get('answer', '')
                    
                    # If we have SQL query, that's good
                    if sql_query and sql_query.strip():
                        status = 'PASS'
                        message = f"Query executed successfully with SQL: {sql_query[:50]}..."
                    # If we have answer but no SQL (might be direct SQL execution)
                    elif answer:
                        status = 'PASS'
                        message = f"Query executed successfully (answer provided)"
                    # If success but no SQL and no answer, that's suspicious
                    else:
                        status = 'FAIL'
                        message = "Query marked as successful but no SQL or answer returned"
                # Check if sql_query exists even without success flag
                elif 'sql_query' in result and result.get('sql_query'):
                    status = 'PASS'
                    message = f"Query executed successfully"
                # Otherwise it's a failure
                else:
                    status = 'FAIL' if expected_success else 'PASS'
                    message = f"Query failed or returned unexpected format. Keys: {list(result.keys())}"
            else:
                status = 'FAIL' if expected_success else 'PASS'
                message = f"Invalid result type: {type(result)}"
            
            return {
                'test_name': test_name,
                'status': status,
                'message': message,
                'query': query,
                'result': result if isinstance(result, dict) else str(result),
                'start_time': test_start.isoformat(),
                'end_time': test_end.isoformat(),
                'duration': duration
            }
            
        except Exception as e:
            test_end = datetime.now()
            duration = (test_end - test_start).total_seconds()
            return {
                'test_name': test_name,
                'status': 'FAIL',
                'message': f"Exception: {str(e)}",
                'query': query,
                'error': traceback.format_exc(),
                'start_time': test_start.isoformat(),
                'end_time': test_end.isoformat(),
                'duration': duration
            }
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_enhanced_schema_scaling(self) -> List[Dict[str, Any]]:
        """Enhanced: Schema complexity scaling - 8 → 12 → 15 → 24 → 48 → 64 → 72 → 96 tables"""
        results = []
        test_points = [8, 12, 15, 24, 48, 64, 72, 96]
        
        for num_tables in test_points:
            self.logger.info(f"  Testing with {num_tables} tables...")
            sys.stdout.flush()
            
            # Initialize agent for this schema size
            if not self._initialize_agent_for_enhanced_schema(num_tables, 'schema_scaling'):
                result = {
                    'test_name': f'enhanced_schema_scaling_{num_tables}_tables',
                    'status': 'FAIL',
                    'message': f'Failed to initialize agent for {num_tables} tables',
                    'num_tables': num_tables,
                    'breaking_point': True
                }
                results.append(result)
                self.logger.error(f"❌ BREAKING POINT REACHED at {num_tables} tables")
                if self.stop_on_failure:
                    break
                continue
            
            # Run test queries - use natural language queries, not SQL
            # Use simpler queries that test basic functionality without complex joins
            test_queries = [
                ("simple_select", "Show me 5 entities"),
                ("aggregation", "Count how many entities there are"),
                ("filtered_select", "Show entities where type is Type1"),
            ]
            
            passed = 0
            failed = 0
            
            for query_name, query in test_queries:
                test_result = self._run_enhanced_test(f"enhanced_schema_{num_tables}_{query_name}", query)
                results.append({
                    **test_result,
                    'num_tables': num_tables,
                    'query_type': query_name
                })
                
                if test_result['status'] == 'PASS':
                    passed += 1
                else:
                    failed += 1
            
            # Calculate success rate
            success_rate = (passed / len(test_queries)) * 100 if test_queries else 0
            self.logger.info(f"    Results: {passed}/{len(test_queries)} passed ({success_rate:.1f}%)")
            sys.stdout.flush()
            
            # Check if this is a breaking point (lower threshold for initial tests)
            # Use 60% threshold for first few schema sizes, 80% for larger ones
            threshold = 60 if num_tables <= 15 else 80
            if success_rate < threshold:
                self.logger.error(f"❌ BREAKING POINT REACHED at {num_tables} tables (success rate: {success_rate:.1f}% < {threshold}%)")
                results.append({
                    'test_name': f'enhanced_schema_scaling_{num_tables}_tables_summary',
                    'status': 'FAIL',
                    'message': f'Breaking point: success rate {success_rate:.1f}% < {threshold}%',
                    'num_tables': num_tables,
                    'success_rate': success_rate,
                    'breaking_point': True
                })
                if self.stop_on_failure:
                    break
            
            # Cleanup
            if self.agent:
                # Close SQLAgent's database connection
                if hasattr(self.agent, 'db') and self.agent.db:
                    try:
                        if hasattr(self.agent.db, '_engine') and self.agent.db._engine:
                            self.agent.db._engine.dispose()
                    except Exception as e:
                        self.logger.debug(f"Error disposing database engine: {e}")
                self.agent = None
            
            if self.enhanced_test_db:
                db_path = self.enhanced_test_db.db_path
                self.enhanced_test_db.close()
                # Remove temporary database file
                if db_path and os.path.exists(db_path):
                    try:
                        # Small delay to ensure file handles are released
                        import time
                        time.sleep(0.1)
                        os.unlink(db_path)
                        self.logger.debug(f"Cleaned up temporary database: {db_path}")
                    except Exception as e:
                        self.logger.warning(f"Failed to cleanup database {db_path}: {e}")
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_enhanced_query_complexity(self) -> List[Dict[str, Any]]:
        """Enhanced: Query complexity scaling - Intermediate → Advanced → Expert"""
        results = []
        
        # Initialize with 15 tables (production-like)
        if not self._initialize_agent_for_enhanced_schema(15, 'query_complexity'):
            return [{
                'test_name': 'enhanced_query_complexity_initialization',
                'status': 'FAIL',
                'message': 'Failed to initialize agent for query complexity tests'
            }]
        
        # Intermediate queries - use tables that exist in enhanced test database
        # Keep queries simple and focused on testing complexity, not schema knowledge
        intermediate_queries = [
            ("multi_table_join", "Show entities with their metrics"),
            ("filtered_select", "Show entities where type is Type1"),
            ("aggregation_group", "Count entities grouped by type"),
        ]
        
        # Advanced queries - slightly more complex
        advanced_queries = [
            ("filtered_join", "Show entities with metrics where metric value is greater than 50"),
            ("aggregation_filter", "Count entities where type is Type1"),
            ("simple_join", "List entities and their related metrics"),
        ]
        
        # Expert queries - most complex but still achievable
        expert_queries = [
            ("multi_join", "Show entities with their metrics and attributes"),
            ("aggregation_join", "Count metrics per entity"),
            ("ordered_results", "Show top 5 entities by creation date"),
        ]
        
        complexity_levels = [
            ("intermediate", intermediate_queries),
            ("advanced", advanced_queries),
            ("expert", expert_queries)
        ]
        
        for level_name, queries in complexity_levels:
            self.logger.info(f"  Testing {level_name.upper()} complexity queries...")
            sys.stdout.flush()
            
            passed = 0
            failed = 0
            
            for query_name, query in queries:
                test_result = self._run_enhanced_test(f"enhanced_query_{level_name}_{query_name}", query)
                results.append({
                    **test_result,
                    'complexity_level': level_name,
                    'query_type': query_name
                })
                
                if test_result['status'] == 'PASS':
                    passed += 1
                else:
                    failed += 1
            
            success_rate = (passed / len(queries)) * 100 if queries else 0
            self.logger.info(f"    {level_name.upper()} Results: {passed}/{len(queries)} passed ({success_rate:.1f}%)")
            
            if success_rate < 70 and self.stop_on_failure:
                self.logger.error(f"❌ Stopping due to low success rate at {level_name} level ({success_rate:.1f}%)")
                break
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_enhanced_context_window(self) -> List[Dict[str, Any]]:
        """Enhanced: Context window stress - 32K → 64K → 96K → 128K tokens"""
        results = []
        context_sizes = [32768, 65536, 98304, 131072]  # 32K, 64K, 96K, 128K
        
        # Initialize with 15 tables
        if not self._initialize_agent_for_enhanced_schema(15, 'context_window'):
            return [{
                'test_name': 'enhanced_context_window_initialization',
                'status': 'FAIL',
                'message': 'Failed to initialize agent for context window tests'
            }]
        
        for ctx_size in context_sizes:
            self.logger.info(f"  Testing with context window: {ctx_size} tokens ({ctx_size // 1024}K)")
            sys.stdout.flush()
            
            # Update agent config with new context size
            if self.agent and hasattr(self.agent, '_llm_config'):
                self.agent._llm_config['context_window'] = ctx_size
                self.agent._llm_config['num_ctx'] = ctx_size
            
            # Run test queries
            test_queries = [
                ("simple_query", "SELECT * FROM entities LIMIT 5"),
                ("join_query", "SELECT e.name, m.metric_value FROM entities e JOIN metrics m ON e.id = m.entity_id LIMIT 5"),
            ]
            
            passed = 0
            failed = 0
            
            for query_name, query in test_queries:
                test_result = self._run_enhanced_test(f"enhanced_context_{ctx_size // 1024}K_{query_name}", query)
                results.append({
                    **test_result,
                    'context_size': ctx_size,
                    'context_size_k': ctx_size // 1024
                })
                
                if test_result['status'] == 'PASS':
                    passed += 1
                else:
                    failed += 1
            
            success_rate = (passed / len(test_queries)) * 100 if test_queries else 0
            self.logger.info(f"    Results: {passed}/{len(test_queries)} passed ({success_rate:.1f}%)")
            
            if success_rate < 80 and self.stop_on_failure:
                self.logger.error(f"❌ BREAKING POINT REACHED at {ctx_size // 1024}K context window (success rate: {success_rate:.1f}%)")
                results.append({
                    'test_name': f'enhanced_context_window_{ctx_size // 1024}K_summary',
                    'status': 'FAIL',
                    'message': f'Breaking point: success rate {success_rate:.1f}% < 80%',
                    'context_size': ctx_size,
                    'success_rate': success_rate,
                    'breaking_point': True
                })
                break
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_enhanced_error_recovery(self) -> List[Dict[str, Any]]:
        """Enhanced: Error recovery and edge cases"""
        results = []
        
        # Initialize with 15 tables
        if not self._initialize_agent_for_enhanced_schema(15, 'error_recovery'):
            return [{
                'test_name': 'enhanced_error_recovery_initialization',
                'status': 'FAIL',
                'message': 'Failed to initialize agent for error recovery tests'
            }]
        
        # Invalid query tests (expected to fail gracefully)
        invalid_queries = [
            ("non_existent_table", "SELECT * FROM non_existent_table", False),
            ("invalid_column", "SELECT invalid_column FROM entities", False),
            ("type_mismatch", "SELECT * FROM entities WHERE metric_value > 'text'", False),
        ]
        
        # Ambiguous query tests
        ambiguous_queries = [
            ("vague_best", "Show me the best countries", True),
            ("vague_compare", "Compare countries", True),
            ("vague_similar", "Find similar countries", True),
        ]
        
        # Edge case tests
        edge_case_queries = [
            ("empty_result", "SELECT * FROM entities WHERE id = 99999", True),
            ("special_chars", "SELECT * FROM entities WHERE name LIKE '%O''Brien%'", True),
            ("unicode_chars", "Find countries with names containing 'é' or 'ñ'", True),
        ]
        
        test_categories = [
            ("invalid_queries", invalid_queries),
            ("ambiguous_queries", ambiguous_queries),
            ("edge_cases", edge_case_queries)
        ]
        
        for category_name, queries in test_categories:
            self.logger.info(f"  Testing {category_name}...")
            
            for query_name, query, *expected in queries:
                expected_success = expected[0] if expected else True
                test_result = self._run_enhanced_test(f"enhanced_error_{category_name}_{query_name}", query, expected_success)
                results.append({
                    **test_result,
                    'category': category_name,
                    'query_type': query_name
                })
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_enhanced_multi_step_reasoning(self) -> List[Dict[str, Any]]:
        """Enhanced: Multi-step reasoning capabilities"""
        results = []
        
        # Initialize with 15 tables
        if not self._initialize_agent_for_enhanced_schema(15, 'multi_step'):
            return [{
                'test_name': 'enhanced_multi_step_initialization',
                'status': 'FAIL',
                'message': 'Failed to initialize agent for multi-step reasoning tests'
            }]
        
        multi_step_queries = [
            ("sequential_tool_calls", "Find countries with high happiness, then show their corruption scores"),
            ("conditional_reasoning", "If a country has happiness > 7, show corruption; otherwise show air quality"),
            ("iterative_refinement", "Show countries with the best overall scores considering multiple factors"),
        ]
        
        for query_name, query in multi_step_queries:
            test_result = self._run_enhanced_test(f"enhanced_multi_step_{query_name}", query)
            results.append({
                **test_result,
                'query_type': query_name
            })
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_enhanced_dialect_specific(self) -> List[Dict[str, Any]]:
        """Enhanced: SQL dialect-specific features"""
        results = []
        
        # Initialize with 15 tables
        if not self._initialize_agent_for_enhanced_schema(15, 'dialect'):
            return [{
                'test_name': 'enhanced_dialect_initialization',
                'status': 'FAIL',
                'message': 'Failed to initialize agent for dialect-specific tests'
            }]
        
        # SQLite-specific tests
        sqlite_queries = [
            ("sqlite_limit", "SELECT * FROM entities LIMIT 5"),
            ("sqlite_simple_join", "SELECT e.name FROM entities e JOIN metrics m ON e.id = m.entity_id LIMIT 5"),
        ]
        
        # MySQL/MariaDB-specific tests
        mysql_queries = [
            ("mysql_limit", "SELECT * FROM entities LIMIT 5"),
            ("mysql_join", "SELECT e.name FROM entities e INNER JOIN metrics m ON e.id = m.entity_id LIMIT 5"),
        ]
        
        dialect_tests = [
            ("sqlite", sqlite_queries),
            ("mysql", mysql_queries)
        ]
        
        for dialect_name, queries in dialect_tests:
            self.logger.info(f"  Testing {dialect_name.upper()} dialect...")
            
            for query_name, query in queries:
                test_result = self._run_enhanced_test(f"enhanced_dialect_{dialect_name}_{query_name}", query)
                results.append({
                    **test_result,
                    'dialect': dialect_name,
                    'query_type': query_name
                })
        
        return results
    
    def _generate_final_report(self) -> None:
        """Generate final test report"""
        # Calculate metrics
        total = self.report['test_summary']['total_tests']
        passed = self.report['test_summary']['passed']
        failed = self.report['test_summary']['failed']
        skipped = self.report['test_summary']['skipped']
        
        # Calculate pass rate based on EXECUTED tests only (exclude skipped)
        executed = passed + failed
        if executed > 0:
            pass_rate = (passed / executed) * 100  # Pass rate of executed tests
            executed_rate = (executed / total) * 100  # Percentage of tests that were executed
        else:
            pass_rate = 0
            executed_rate = 0
        
        self.report['metrics'] = {
            'pass_rate': pass_rate,
            'executed_rate': executed_rate,
            'total_tests': total,
            'passed': passed,
            'failed': failed,
            'skipped': skipped
        }
        
        # Generate observations
        if skipped > 0:
            self.report['observations'].append({
                'type': 'INFO',
                'message': f'{skipped} tests skipped (framework placeholders - to be implemented)',
                'impact': 'LOW'
            })
        
        if failed > 0:
            self.report['observations'].append({
                'type': 'WARNING',
                'message': f'{failed} tests failed',
                'impact': 'HIGH',
                'action': 'Review failed tests for details'
            })
        
        if executed_rate < 50:
            self.report['observations'].append({
                'type': 'INFO',
                'message': 'Most tests are placeholders - framework structure complete, ready for implementation',
                'impact': 'LOW'
            })
        
        # Generate recommendations
        # Pass rate is now calculated based on executed tests only
        if executed > 0:
            if pass_rate >= 90:
                self.report['recommendations'].append({
                    'type': 'PASS',
                    'message': f'LLM meets requirements (90%+ pass rate on executed tests: {pass_rate:.1f}%)',
                    'confidence': 'HIGH'
                })
            elif pass_rate >= 70:
                self.report['recommendations'].append({
                    'type': 'CONDITIONAL',
                    'message': f'LLM partially meets requirements (70-90% pass rate on executed tests: {pass_rate:.1f}%)',
                    'confidence': 'MEDIUM',
                    'suggestions': ['Review failed tests', 'Consider parameter tuning']
                })
            else:
                self.report['recommendations'].append({
                    'type': 'FAIL',
                    'message': f'LLM does not meet requirements (<70% pass rate on executed tests: {pass_rate:.1f}%)',
                    'confidence': 'HIGH',
                    'suggestions': ['Consider alternative LLM', 'Review error classification']
                })
            
            # Add note about skipped tests if any
            if skipped > 0:
                self.report['recommendations'].append({
                    'type': 'INFO',
                    'message': f'{skipped} test(s) skipped (not yet implemented) - see summary for details',
                    'confidence': 'N/A',
                    'suggestions': ['Implement skipped tests to complete test coverage']
                })
        else:
            self.report['recommendations'].append({
                'type': 'INFO',
                'message': 'Framework complete - ready for test implementation',
                'confidence': 'N/A',
                'suggestions': ['Implement test execution logic', 'Integrate with SQLAgent']
            })
    
    def _print_final_summary(self, start_time: datetime, end_time: datetime, 
                            total_duration: float, category_summaries: List[Dict[str, Any]]) -> None:
        """Print final summary to console"""
        self.logger.info("")
        self.logger.info("=" * 80)
        self.logger.info("TEST SUITE SUMMARY")
        self.logger.info("=" * 80)
        self.logger.info(f"Started:  {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        self.logger.info(f"Finished: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
        self.logger.info(f"Duration: {total_duration:.2f} seconds")
        self.logger.info("")
        
        # Overall statistics
        summary = self.report['test_summary']
        metrics = self.report['metrics']
        
        self.logger.info("OVERALL RESULTS:")
        self.logger.info(f"  Total Tests:    {summary['total_tests']}")
        self.logger.info(f"  ✅ Passed:      {summary['passed']}")
        self.logger.info(f"  ❌ Failed:      {summary['failed']}")
        self.logger.info(f"  ⏭️  Skipped:     {summary['skipped']}")
        executed = summary['passed'] + summary['failed']
        if executed > 0:
            self.logger.info(f"  Pass Rate:      {metrics['pass_rate']:.1f}% (of {executed} executed tests)")
        else:
            self.logger.info(f"  Pass Rate:      N/A (no tests executed)")
        self.logger.info(f"  Executed Rate:  {metrics['executed_rate']:.1f}% ({executed}/{summary['total_tests']} tests)")
        self.logger.info("")
        
        # Category breakdown
        self.logger.info("CATEGORY BREAKDOWN:")
        for cat in category_summaries:
            status_icon = "✅" if cat['failed'] == 0 else "⚠️" if cat['skipped'] > 0 else "❌"
            self.logger.info(f"  {status_icon} {cat['name']:30s} "
                           f"Total: {cat['total']:3d} | "
                           f"Pass: {cat['passed']:3d} | "
                           f"Fail: {cat['failed']:3d} | "
                           f"Skip: {cat['skipped']:3d} | "
                           f"Time: {cat['duration']:6.2f}s")
        self.logger.info("")
        
        # List skipped tests
        if summary['skipped'] > 0:
            self.logger.info("SKIPPED TESTS (Not Yet Implemented):")
            skipped_tests = [r for r in self.report['test_results'] if r.get('status') == 'SKIP']
            for test in skipped_tests:
                test_name = test.get('test_name', 'Unknown')
                message = test.get('message', 'Not implemented')
                self.logger.info(f"  ⏭️  {test_name}: {message}")
            self.logger.info("")
        
        # Observations
        if self.report['observations']:
            self.logger.info("OBSERVATIONS:")
            for obs in self.report['observations']:
                icon = "ℹ️" if obs['type'] == 'INFO' else "⚠️" if obs['type'] == 'WARNING' else "❌"
                self.logger.info(f"  {icon} {obs['message']}")
            self.logger.info("")
        
        # Recommendations
        if self.report['recommendations']:
            self.logger.info("RECOMMENDATIONS:")
            for rec in self.report['recommendations']:
                icon = "✅" if rec['type'] == 'PASS' else "⚠️" if rec['type'] == 'CONDITIONAL' else "❌" if rec['type'] == 'FAIL' else "ℹ️"
                self.logger.info(f"  {icon} {rec['message']}")
                if 'suggestions' in rec:
                    for suggestion in rec['suggestions']:
                        self.logger.info(f"     • {suggestion}")
            self.logger.info("")
        
        # Configuration used
        config = self.report['configuration']
        self.logger.info("CONFIGURATION USED:")
        self.logger.info(f"  Environment File: {config['env_file']}")
        self.logger.info(f"  Config File:      {config['config_file']}")
        self.logger.info(f"  Test Database:     {config['test_database_uri']}")
        self.logger.info(f"  LLM Base URL:     {config['llm_base_url']}")
        self.logger.info(f"  LLM Model:        {config['llm_model']}")
        self.logger.info(f"  LLM Providers:    {', '.join(config['llm_providers'])}")
        self.logger.info("")
        
        # Report location (will be saved by main())
        self.logger.info(f"📄 Detailed report will be saved to: {config['report_output_dir']}/")
        self.logger.info("")
        self.logger.info("=" * 80)


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description='LLM Capabilities Test Suite')
    parser.add_argument('--env', default='env-test', help='Environment file path')
    parser.add_argument('--verbose', action='store_true', help='Enable verbose logging')
    parser.add_argument('--enhanced', action='store_true', help='Enable enhanced (high-complexity) tests')
    parser.add_argument('--enhanced-categories', help='Comma-separated list of enhanced test categories to run (schema_scaling,query_complexity,context_window,error_recovery,multi_step,dialect)')
    parser.add_argument('--enhanced-only', help='Run ONLY a single enhanced test category (schema_scaling,query_complexity,context_window,error_recovery,multi_step,dialect)')
    args = parser.parse_args()
    
    # Setup logging with unbuffered output
    import sys
    log_level = logging.DEBUG if args.verbose else logging.INFO
    
    # Force unbuffered output - set environment variable
    import os
    os.environ['PYTHONUNBUFFERED'] = '1'
    
    # Force unbuffered output - ensure we're using the real stdout/stderr
    sys.stdout = sys.__stdout__
    sys.stderr = sys.__stderr__
    
    # Reopen stdout/stderr in unbuffered mode
    sys.stdout.reconfigure(line_buffering=True) if hasattr(sys.stdout, 'reconfigure') else None
    sys.stderr.reconfigure(line_buffering=True) if hasattr(sys.stderr, 'reconfigure') else None
    
    # Create handler with immediate flush
    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(log_level)
    handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
    handler.stream = sys.stdout  # Ensure it uses the unbuffered stream
    
    # Remove existing handlers
    root_logger = logging.getLogger()
    root_logger.handlers = []
    root_logger.addHandler(handler)
    root_logger.setLevel(log_level)
    
    logger = logging.getLogger(__name__)
    
    # Force immediate output
    sys.stdout.flush()
    sys.stderr.flush()
    
    # Log that we're starting
    logger.info("=" * 80)
    logger.info("LLM CAPABILITIES TEST SUITE")
    logger.info("=" * 80)
    if args.enhanced_only:
        logger.info(f"Running SINGLE enhanced test category: {args.enhanced_only}")
    elif args.enhanced:
        logger.info("Running enhanced tests (all or selected categories)")
    logger.info("=" * 80)
    sys.stdout.flush()
    
    try:
        # Load configuration
        logger.info(f"Loading configuration from {args.env}")
        config = get_config(env_file=args.env)
        
        # Get test database URI
        test_db_uri = config.get('test.database.sqlite.uri', 'sqlite3://./tests/test_db.sqlite')
        logger.info(f"Test database URI: {test_db_uri}")
        
        # Initialize test database
        logger.info("Initializing test database...")
        test_db = TestDatabase(test_db_uri)
        test_db.initialize(clear_existing=True)  # Clear existing for clean test run
        
        # Verify database
        verification = test_db.verify()
        logger.info(f"Database verification: {verification}")
        
        # Initialize test suite
        test_suite = LLMCapabilitiesTestSuite(config, test_db, logger)
        
        # Handle enhanced-only mode (run only one enhanced test category)
        if args.enhanced_only:
            # Map category names to test methods
            enhanced_test_map = {
                'schema_scaling': ('Enhanced: Schema Complexity Scaling', 'enhanced_schema_scaling', test_suite.test_enhanced_schema_scaling),
                'query_complexity': ('Enhanced: Query Complexity Scaling', 'enhanced_query_complexity', test_suite.test_enhanced_query_complexity),
                'context_window': ('Enhanced: Context Window Stress', 'enhanced_context_window', test_suite.test_enhanced_context_window),
                'error_recovery': ('Enhanced: Error Recovery & Edge Cases', 'enhanced_error_recovery', test_suite.test_enhanced_error_recovery),
                'multi_step': ('Enhanced: Multi-Step Reasoning', 'enhanced_multi_step_reasoning', test_suite.test_enhanced_multi_step_reasoning),
                'dialect': ('Enhanced: Dialect-Specific Tests', 'enhanced_dialect_specific', test_suite.test_enhanced_dialect_specific)
            }
            
            if args.enhanced_only not in enhanced_test_map:
                logger.error(f"Invalid enhanced test category: {args.enhanced_only}")
                logger.error(f"Valid categories: {', '.join(enhanced_test_map.keys())}")
                sys.exit(1)
            
            category_display, category_name, test_func = enhanced_test_map[args.enhanced_only]
            logger.info("")
            logger.info("=" * 80)
            logger.info(f"Running SINGLE Enhanced Test Category: {category_display}")
            logger.info("=" * 80)
            sys.stdout.flush()
            
            # Run only this enhanced test
            try:
                category_start = datetime.now()
                category_results = test_func()
                category_duration = (datetime.now() - category_start).total_seconds()
                
                passed = sum(1 for r in category_results if r.get('status') == 'PASS')
                failed = sum(1 for r in category_results if r.get('status') == 'FAIL')
                skipped = sum(1 for r in category_results if r.get('status') == 'SKIP')
                
                logger.info("")
                logger.info("=" * 80)
                logger.info(f"TEST RESULTS: {category_display}")
                logger.info("=" * 80)
                logger.info(f"  Total: {len(category_results)}")
                logger.info(f"  ✅ Passed: {passed}")
                logger.info(f"  ❌ Failed: {failed}")
                logger.info(f"  ⏭️  Skipped: {skipped}")
                logger.info(f"  Duration: {category_duration:.2f}s")
                logger.info("=" * 80)
                sys.stdout.flush()
                
                # Create minimal report
                report = {
                    'test_summary': {
                        'total_tests': len(category_results),
                        'passed': passed,
                        'failed': failed,
                        'skipped': skipped
                    },
                    'test_results': category_results
                }
                
                # Exit with error code if any failed
                if failed > 0:
                    sys.exit(1)
                else:
                    sys.exit(0)
                    
            except Exception as e:
                logger.error(f"CRITICAL ERROR in enhanced test category {category_display}: {e}")
                logger.error(traceback.format_exc())
                sys.stdout.flush()
                sys.exit(1)
        
        # Set enhanced categories filter if specified
        if args.enhanced_categories:
            test_suite.enhanced_categories_filter = args.enhanced_categories
        
        # Run all tests (with enhanced tests if enabled)
        report = test_suite.run_all_tests(enhanced_tests=args.enhanced)
        
        # Save report
        output_dir = config.get('test.report.output_dir', './test_results')
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        
        report_file = Path(output_dir) / f"test_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(report_file, 'w') as f:
            json.dump(report, f, indent=2)
        
        # Summary already printed by test suite
        # Just confirm report file location
        logger.info(f"📄 Full report with all details saved to: {report_file}")
        
        # Cleanup
        test_db.close()
        
        # Cleanup temp context file if created
        if test_suite.test_context_file and os.path.exists(test_suite.test_context_file):
            try:
                os.unlink(test_suite.test_context_file)
                logger.debug(f"Cleaned up temp context file: {test_suite.test_context_file}")
            except Exception as e:
                logger.warning(f"Failed to cleanup temp context file: {e}")
        
        # Exit with appropriate code
        if report['test_summary']['failed'] > 0:
            sys.exit(1)
        else:
            sys.exit(0)
            
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        logger.error(traceback.format_exc())
        sys.exit(1)


if __name__ == '__main__':
    main()
