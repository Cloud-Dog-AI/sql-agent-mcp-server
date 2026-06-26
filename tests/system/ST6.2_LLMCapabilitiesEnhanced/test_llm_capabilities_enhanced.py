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
Enhanced LLM Capabilities Test Suite (legacy manual harness)

This file is a manual, in-process harness that uses a synthetic test DB and
direct SQLAgent/LLM calls (not API-first). It is NOT part of the RULES-aligned
ST6.x pytest suite. Use the API-driven ST6.2 smoke tests instead.

Usage:
    python tests/test_llm_capabilities_enhanced.py [--env env-test] [--categories schema_scaling,query_complexity]
"""
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.system, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]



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
from tests.setup.enhanced_test_database import EnhancedTestDatabase


class EnhancedLLMCapabilitiesTestSuite:
    """Enhanced test suite for deep LLM capability assessment"""
    
    def __init__(self, config, logger: logging.Logger):
        """
        Initialize enhanced test suite
        
        Args:
            config: ConfigManager instance
            logger: Logger instance
        """
        self.config = config
        self.logger = logger
        self.results: List[Dict[str, Any]] = []
        self.report: Dict[str, Any] = {}
        self.agent: Optional[SQLAgent] = None
        self.test_db: Optional[EnhancedTestDatabase] = None
        self.stop_on_failure = True  # Stop if any test fails
        
    def _initialize_agent_for_schema(self, num_tables: int) -> bool:
        """Initialize SQLAgent with scaled schema"""
        try:
            # Create enhanced test database
            db_uri = f'sqlite3://./tests/test_db_enhanced_{num_tables}.sqlite'
            self.test_db = EnhancedTestDatabase(db_uri)
            self.test_db.create_scaled_schema(num_tables)
            
            # Verify database
            verify_result = self.test_db.verify()
            if not verify_result.get('schema_valid', False):
                self.logger.error(f"Failed to create valid schema for {num_tables} tables")
                return False
            
            self.logger.info(f"Created test database with {verify_result['table_count']} tables")
            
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
            
            context = self._build_test_context(db_manager, num_tables)
            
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
            
            # Override _build_context_summary to use test context
            original_build_summary = self.agent._build_context_summary
            @pytest.mark.ST
            @pytest.mark.mcp
            @pytest.mark.req("FR-098")
            def test_build_context_summary():
                """Build context summary from test context"""
                lines = ["=" * 80]
                lines.append(f"DATABASE SCHEMA - TEST DATABASE ({num_tables} tables)")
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
            
            self.agent._build_context_summary = test_build_context_summary
            
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to initialize agent for {num_tables} tables: {e}")
            self.logger.error(traceback.format_exc())
            return False
    
    def _build_test_context(self, db_manager: DatabaseManager, num_tables: int) -> Dict[str, Any]:
        """Build context from test database"""
        try:
            tables = db_manager.get_tables()
            self.logger.info(f"Found {len(tables)} tables in test database")
            
            context_tables = []
            for table_name in tables:
                schema = db_manager.get_table_schema(table_name)
                if schema:
                    columns_list = schema.get('columns', [])
                    if isinstance(columns_list, list):
                        col_names = [col.get('name', '') for col in columns_list[:5] if isinstance(col, dict)]
                    else:
                        col_names = list(columns_list.keys())[:5] if hasattr(columns_list, 'keys') else []
                    
                    col_str = ', '.join(col_names) if col_names else 'columns'
                    description = f"Test table '{table_name}' with columns: {col_str}"
                    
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
                        'trigger_words': [f"query {table_name}", f"show {table_name}"],
                        'enabled': True
                    })
            
            context = {
                'table_count': len(context_tables),
                'tables': context_tables,
                'database': {
                    'type': 'sqlite',
                    'uri': db_manager.db_uri
                }
            }
            
            self.logger.info(f"Built test context with {len(context_tables)} tables")
            return context
            
        except Exception as e:
            self.logger.error(f"Failed to build test context: {e}")
            return {'table_count': 0, 'tables': [], 'database': {'type': 'sqlite'}}
    
    def _get_system_prompt(self) -> str:
        """Get system prompt for testing"""
        return """You are a SQL query assistant. Generate SQL queries based on natural language questions.
Use the provided tools to discover relevant tables and columns before generating SQL.
Always use exact table and column names from tool results."""
    
    def _run_test(self, test_name: str, query: str, expected_success: bool = True) -> Dict[str, Any]:
        """Run a single test query"""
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
            
            self.logger.info(f"  → Test: {test_name}")
            self.logger.info(f"    Query: {query}")
            
            result = self.agent.query(query, job_id=f"TEST-{test_name}")
            
            test_end = datetime.now()
            duration = (test_end - test_start).total_seconds()
            
            # Check result
            if isinstance(result, dict):
                if result.get('success', False) or 'sql_query' in result:
                    sql_query = result.get('sql_query', '')
                    status = 'PASS'
                    message = f"Query executed successfully"
                    
                    # Validate SQL was generated
                    if not sql_query:
                        status = 'FAIL'
                        message = "No SQL query generated"
                elif 'error' in result:
                    status = 'FAIL' if expected_success else 'PASS'
                    message = f"Error: {result.get('error', 'Unknown error')}"
                else:
                    status = 'FAIL' if expected_success else 'PASS'
                    message = "Unexpected result format"
            else:
                status = 'FAIL' if expected_success else 'PASS'
                message = "Invalid result type"
            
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
    
    def test_schema_complexity_scaling(self) -> List[Dict[str, Any]]:
        """
        Test schema complexity scaling: 8 → 12 → 15 → 24 → 48 → 64 → 72 → 96 tables
        Stops on first failure
        """
        results = []
        test_points = [8, 12, 15, 24, 48, 64, 72, 96]
        
        self.logger.info("")
        self.logger.info("=" * 80)
        self.logger.info("Category: Schema Complexity Scaling")
        self.logger.info("=" * 80)
        
        for num_tables in test_points:
            self.logger.info("")
            self.logger.info(f"Testing with {num_tables} tables...")
            
            # Initialize agent for this schema size
            if not self._initialize_agent_for_schema(num_tables):
                result = {
                    'test_name': f'schema_scaling_{num_tables}_tables',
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
            
            # Run test queries
            test_queries = [
                ("simple_select", "SELECT * FROM entities LIMIT 5"),
                ("join_query", "SELECT e.name, m.metric_value FROM entities e JOIN metrics m ON e.id = m.entity_id LIMIT 5"),
                ("aggregation", "SELECT COUNT(*) FROM entities"),
            ]
            
            passed = 0
            failed = 0
            
            for query_name, query in test_queries:
                test_result = self._run_test(f"schema_{num_tables}_{query_name}", query)
                results.append({
                    **test_result,
                    'num_tables': num_tables,
                    'query_type': query_name
                })
                
                if test_result['status'] == 'PASS':
                    passed += 1
                else:
                    failed += 1
                    self.logger.warning(f"  ❌ {query_name} failed: {test_result['message']}")
            
            # Calculate success rate
            success_rate = (passed / len(test_queries)) * 100 if test_queries else 0
            
            self.logger.info(f"  Results: {passed}/{len(test_queries)} passed ({success_rate:.1f}%)")
            
            # Check if this is a breaking point
            if success_rate < 80:
                self.logger.error(f"❌ BREAKING POINT REACHED at {num_tables} tables (success rate: {success_rate:.1f}%)")
                results.append({
                    'test_name': f'schema_scaling_{num_tables}_tables_summary',
                    'status': 'FAIL',
                    'message': f'Breaking point: success rate {success_rate:.1f}% < 80%',
                    'num_tables': num_tables,
                    'success_rate': success_rate,
                    'breaking_point': True
                })
                if self.stop_on_failure:
                    break
            
            # Cleanup
            if self.test_db:
                self.test_db.close()
            self.agent = None
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_query_complexity_scaling(self) -> List[Dict[str, Any]]:
        """
        Test query complexity scaling: Intermediate → Advanced → Expert
        """
        results = []
        
        # Initialize with 15 tables (production-like)
        if not self._initialize_agent_for_schema(15):
            return [{
                'test_name': 'query_complexity_initialization',
                'status': 'FAIL',
                'message': 'Failed to initialize agent for query complexity tests'
            }]
        
        self.logger.info("")
        self.logger.info("=" * 80)
        self.logger.info("Category: Query Complexity Scaling")
        self.logger.info("=" * 80)
        
        # Intermediate queries
        intermediate_queries = [
            ("multi_table_join", "Show countries with happiness > 7.0 AND corruption > 50"),
            ("intersection", "Find countries that appear in both happiness top 20 and corruption top 20"),
            ("aggregation_group", "Compare average happiness scores by region for 2024"),
        ]
        
        # Advanced queries
        advanced_queries = [
            ("temporal_comparison", "Find countries where happiness increased by more than 0.5 points from 2023 to 2024"),
            ("complex_calculation", "Show top 10 countries by average of (happiness + (100 - corruption)) / 2"),
            ("triple_intersection", "Find countries that are in top 10 for happiness AND top 10 for air quality AND top 10 for freedom"),
        ]
        
        # Expert queries
        expert_queries = [
            ("nested_aggregation", "For each region, find the country with the highest happiness score, then show their corruption index and air quality"),
            ("subquery_comparison", "Find countries where happiness score is above the regional average AND corruption is below the global average"),
            ("multi_table_temporal", "Show the correlation between happiness and air quality, grouped by continent, for the most recent year available for each country"),
        ]
        
        complexity_levels = [
            ("intermediate", intermediate_queries),
            ("advanced", advanced_queries),
            ("expert", expert_queries)
        ]
        
        for level_name, queries in complexity_levels:
            self.logger.info("")
            self.logger.info(f"Testing {level_name.upper()} complexity queries...")
            
            passed = 0
            failed = 0
            
            for query_name, query in queries:
                test_result = self._run_test(f"query_{level_name}_{query_name}", query)
                results.append({
                    **test_result,
                    'complexity_level': level_name,
                    'query_type': query_name
                })
                
                if test_result['status'] == 'PASS':
                    passed += 1
                else:
                    failed += 1
                    self.logger.warning(f"  ❌ {query_name} failed: {test_result['message']}")
            
            success_rate = (passed / len(queries)) * 100 if queries else 0
            self.logger.info(f"  {level_name.upper()} Results: {passed}/{len(queries)} passed ({success_rate:.1f}%)")
            
            if success_rate < 70 and self.stop_on_failure:
                self.logger.error(f"❌ Stopping due to low success rate at {level_name} level ({success_rate:.1f}%)")
                break
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_context_window_stress(self) -> List[Dict[str, Any]]:
        """
        Test context window stress: 32K → 64K → 96K → 128K tokens
        Stops on first failure
        """
        results = []
        context_sizes = [32768, 65536, 98304, 131072]  # 32K, 64K, 96K, 128K
        
        self.logger.info("")
        self.logger.info("=" * 80)
        self.logger.info("Category: Context Window Stress Tests")
        self.logger.info("=" * 80)
        
        # Initialize with 15 tables
        if not self._initialize_agent_for_schema(15):
            return [{
                'test_name': 'context_window_initialization',
                'status': 'FAIL',
                'message': 'Failed to initialize agent for context window tests'
            }]
        
        for ctx_size in context_sizes:
            self.logger.info("")
            self.logger.info(f"Testing with context window: {ctx_size} tokens ({ctx_size // 1024}K)")
            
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
                test_result = self._run_test(f"context_{ctx_size // 1024}K_{query_name}", query)
                results.append({
                    **test_result,
                    'context_size': ctx_size,
                    'context_size_k': ctx_size // 1024
                })
                
                if test_result['status'] == 'PASS':
                    passed += 1
                else:
                    failed += 1
                    self.logger.warning(f"  ❌ {query_name} failed: {test_result['message']}")
            
            success_rate = (passed / len(test_queries)) * 100 if test_queries else 0
            self.logger.info(f"  Results: {passed}/{len(test_queries)} passed ({success_rate:.1f}%)")
            
            if success_rate < 80 and self.stop_on_failure:
                self.logger.error(f"❌ BREAKING POINT REACHED at {ctx_size // 1024}K context window (success rate: {success_rate:.1f}%)")
                results.append({
                    'test_name': f'context_window_{ctx_size // 1024}K_summary',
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
    
    def test_error_recovery(self) -> List[Dict[str, Any]]:
        """Test error recovery and edge cases"""
        results = []
        
        # Initialize with 15 tables
        if not self._initialize_agent_for_schema(15):
            return [{
                'test_name': 'error_recovery_initialization',
                'status': 'FAIL',
                'message': 'Failed to initialize agent for error recovery tests'
            }]
        
        self.logger.info("")
        self.logger.info("=" * 80)
        self.logger.info("Category: Error Recovery & Edge Cases")
        self.logger.info("=" * 80)
        
        # Invalid query tests (expected to fail gracefully)
        invalid_queries = [
            ("non_existent_table", "SELECT * FROM non_existent_table", False),
            ("invalid_column", "SELECT invalid_column FROM entities", False),
            ("type_mismatch", "SELECT * FROM entities WHERE metric_value > 'text'", False),
        ]
        
        # Ambiguous query tests
        ambiguous_queries = [
            ("vague_best", "Show me the best countries"),
            ("vague_compare", "Compare countries"),
            ("vague_similar", "Find similar countries"),
        ]
        
        # Edge case tests
        edge_case_queries = [
            ("empty_result", "SELECT * FROM entities WHERE id = 99999"),
            ("special_chars", "SELECT * FROM entities WHERE name LIKE '%O''Brien%'"),
            ("unicode_chars", "Find countries with names containing 'é' or 'ñ'"),
        ]
        
        test_categories = [
            ("invalid_queries", invalid_queries),
            ("ambiguous_queries", ambiguous_queries),
            ("edge_cases", edge_case_queries)
        ]
        
        for category_name, queries in test_categories:
            self.logger.info("")
            self.logger.info(f"Testing {category_name}...")
            
            for query_name, query, *expected in queries:
                expected_success = expected[0] if expected else True
                test_result = self._run_test(f"error_{category_name}_{query_name}", query, expected_success)
                results.append({
                    **test_result,
                    'category': category_name,
                    'query_type': query_name
                })
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_multi_step_reasoning(self) -> List[Dict[str, Any]]:
        """Test multi-step reasoning capabilities"""
        results = []
        
        # Initialize with 15 tables
        if not self._initialize_agent_for_schema(15):
            return [{
                'test_name': 'multi_step_initialization',
                'status': 'FAIL',
                'message': 'Failed to initialize agent for multi-step reasoning tests'
            }]
        
        self.logger.info("")
        self.logger.info("=" * 80)
        self.logger.info("Category: Multi-Step Reasoning Tests")
        self.logger.info("=" * 80)
        
        multi_step_queries = [
            ("sequential_tool_calls", "Find countries with high happiness, then show their corruption scores"),
            ("conditional_reasoning", "If a country has happiness > 7, show corruption; otherwise show air quality"),
            ("iterative_refinement", "Show countries with the best overall scores considering multiple factors"),
        ]
        
        for query_name, query in multi_step_queries:
            test_result = self._run_test(f"multi_step_{query_name}", query)
            results.append({
                **test_result,
                'query_type': query_name
            })
        
        return results
    @pytest.mark.ST
    @pytest.mark.mcp
    @pytest.mark.req("FR-098")
    
    def test_dialect_specific(self) -> List[Dict[str, Any]]:
        """Test SQL dialect-specific features"""
        results = []
        
        # Initialize with 15 tables
        if not self._initialize_agent_for_schema(15):
            return [{
                'test_name': 'dialect_initialization',
                'status': 'FAIL',
                'message': 'Failed to initialize agent for dialect-specific tests'
            }]
        
        self.logger.info("")
        self.logger.info("=" * 80)
        self.logger.info("Category: Dialect-Specific Tests")
        self.logger.info("=" * 80)
        
        # SQLite-specific tests
        sqlite_queries = [
            ("sqlite_limit", "SELECT * FROM entities LIMIT 5"),
            ("sqlite_simple_join", "SELECT e.name FROM entities e JOIN metrics m ON e.id = m.entity_id LIMIT 5"),
        ]
        
        # MySQL/MariaDB-specific tests (if applicable)
        mysql_queries = [
            ("mysql_limit", "SELECT * FROM entities LIMIT 5"),
            ("mysql_join", "SELECT e.name FROM entities e INNER JOIN metrics m ON e.id = m.entity_id LIMIT 5"),
        ]
        
        dialect_tests = [
            ("sqlite", sqlite_queries),
            ("mysql", mysql_queries)
        ]
        
        for dialect_name, queries in dialect_tests:
            self.logger.info("")
            self.logger.info(f"Testing {dialect_name.upper()} dialect...")
            
            for query_name, query in queries:
                test_result = self._run_test(f"dialect_{dialect_name}_{query_name}", query)
                results.append({
                    **test_result,
                    'dialect': dialect_name,
                    'query_type': query_name
                })
        
        return results
    
    def run_all_tests(self, categories: List[str] = None) -> Dict[str, Any]:
        """Run enhanced test categories"""
        start_time = datetime.now()
        
        self.logger.info("")
        self.logger.info("=" * 80)
        self.logger.info("Enhanced LLM Capabilities Test Suite")
        self.logger.info("=" * 80)
        self.logger.info(f"Started: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        self.logger.info("")
        
        if categories is None:
            categories = ['all']
        
        all_results = []
        
        # Schema complexity scaling
        if 'all' in categories or 'schema_scaling' in categories:
            try:
                results = self.test_schema_complexity_scaling()
                all_results.extend(results)
            except Exception as e:
                self.logger.error(f"Schema scaling tests failed: {e}")
                self.logger.error(traceback.format_exc())
        
        # Query complexity scaling
        if 'all' in categories or 'query_complexity' in categories:
            try:
                results = self.test_query_complexity_scaling()
                all_results.extend(results)
            except Exception as e:
                self.logger.error(f"Query complexity tests failed: {e}")
                self.logger.error(traceback.format_exc())
        
        # Context window stress
        if 'all' in categories or 'context_window' in categories:
            try:
                results = self.test_context_window_stress()
                all_results.extend(results)
            except Exception as e:
                self.logger.error(f"Context window tests failed: {e}")
                self.logger.error(traceback.format_exc())
        
        # Error recovery
        if 'all' in categories or 'error_recovery' in categories:
            try:
                results = self.test_error_recovery()
                all_results.extend(results)
            except Exception as e:
                self.logger.error(f"Error recovery tests failed: {e}")
                self.logger.error(traceback.format_exc())
        
        # Multi-step reasoning
        if 'all' in categories or 'multi_step' in categories:
            try:
                results = self.test_multi_step_reasoning()
                all_results.extend(results)
            except Exception as e:
                self.logger.error(f"Multi-step reasoning tests failed: {e}")
                self.logger.error(traceback.format_exc())
        
        # Dialect-specific
        if 'all' in categories or 'dialect' in categories:
            try:
                results = self.test_dialect_specific()
                all_results.extend(results)
            except Exception as e:
                self.logger.error(f"Dialect-specific tests failed: {e}")
                self.logger.error(traceback.format_exc())
        
        # Generate report
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        passed = sum(1 for r in all_results if r.get('status') == 'PASS')
        failed = sum(1 for r in all_results if r.get('status') == 'FAIL')
        total = len(all_results)
        
        self.report = {
            'start_time': start_time.isoformat(),
            'end_time': end_time.isoformat(),
            'duration': duration,
            'total_tests': total,
            'passed': passed,
            'failed': failed,
            'pass_rate': (passed / total * 100) if total > 0 else 0,
            'results': all_results
        }
        
        # Print summary
        self.logger.info("")
        self.logger.info("=" * 80)
        self.logger.info("Test Summary")
        self.logger.info("=" * 80)
        self.logger.info(f"Total Tests: {total}")
        self.logger.info(f"Passed: {passed}")
        self.logger.info(f"Failed: {failed}")
        self.logger.info(f"Pass Rate: {self.report['pass_rate']:.1f}%")
        self.logger.info(f"Duration: {duration:.2f} seconds")
        self.logger.info("")
        
        return self.report
    
    def save_report(self, output_path: str = None) -> str:
        """Save test report to JSON file"""
        if output_path is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            output_path = f"./test_results/enhanced_test_report_{timestamp}.json"
        
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w') as f:
            json.dump(self.report, f, indent=2)
        
        self.logger.info(f"Report saved to: {output_path}")
        return str(output_path)


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description='Enhanced LLM Capabilities Test Suite')
    parser.add_argument('--env', default='./env', help='Environment file path')
    parser.add_argument('--config', default='./defaults.yaml', help='Config file path')
    parser.add_argument('--categories', default='all', help='Comma-separated test categories (all,schema_scaling,query_complexity,context_window,error_recovery,multi_step,dialect)')
    parser.add_argument('--output', help='Output file path for test report')
    
    args = parser.parse_args()
    
    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout)
        ]
    )
    logger = logging.getLogger(__name__)
    
    # Load configuration
    config = get_config(env_file=args.env, config_file=args.config)
    
    # Parse categories
    categories = [c.strip() for c in args.categories.split(',')]
    
    # Run tests
    test_suite = EnhancedLLMCapabilitiesTestSuite(config, logger)
    report = test_suite.run_all_tests(categories=categories)
    
    # Save report
    output_path = test_suite.save_report(args.output)
    
    # Exit with appropriate code
    if report['failed'] > 0:
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == '__main__':
    main()
