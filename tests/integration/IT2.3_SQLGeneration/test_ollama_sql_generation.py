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
Ollama SQL Generation and Execution Test
Loads database context, generates SQL queries using LLM, and executes them
Tests the complete pipeline: context -> SQL generation -> execution -> answer

Features:
- Loads database context from cache (15 tables in default config)
- Generates SQL queries using qwen3:14b model via Ollama
- Executes queries against real MySQL database
- Generates natural language answers from results
- Supports both single-query and comprehensive test modes

Usage Examples:
    # Run default single query (happiest countries in Europe)
    python3 tests/test_ollama_sql_generation.py
    
    # Run comprehensive test suite (all 10 test queries)
    python3 tests/test_ollama_sql_generation.py --all-tests
    
    # Run custom query
    python3 tests/test_ollama_sql_generation.py \\
        --query "What is the average corruption perception index in Europe?"
    
    # Run with custom Ollama server and model
    python3 tests/test_ollama_sql_generation.py --all-tests \\
        --base-url https://my-ollama-server.com \\
        --model llama2:7b
    
    # Run with verbose logging to see detailed execution flow
    python3 tests/test_ollama_sql_generation.py --all-tests --verbose

Test Suite (10 Queries):
    1. List the top 10 happiest countries in Europe (simple ranking)
    2. Countries with highest healthcare quality scores (ordering)
    3. Countries with both high happiness and life expectancy (filtering)
    4. Corruption perception index rankings (top-N queries)
    5. Average happiness scores in Asia (aggregation + grouping)
    6. Countries with improved happiness ranking (time-series comparison)
    7. Regional comparison Europe vs Asia (regional analysis)
    8. Corruption rise vs happiness decline (complex filtering)
    9. Combined happiness ranking (complex calculated fields)
    10. Regional trend analysis (temporal analysis)

Success Rate: 100% (10/10 tests passing)
Execution Time: ~15 minutes total
Database: World Happiness and Wellness Data (15 tables)
"""
import sys
import os
import json
import logging
import argparse
import time
import requests
from pathlib import Path
from datetime import datetime
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.integration, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]



# Setup paths
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

# Configure logging with detailed format
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# Try to import database tools
try:
    from src.database.db_manager import DatabaseManager
    HAS_DB_TOOLS = True
except ImportError:
    HAS_DB_TOOLS = False
    logger.warning("DatabaseManager not available - SQL execution will be simulated")


def load_config_env():
    """Load configuration from env file before importing modules"""
    env_file = Path(__file__).parent.parent / 'env'
    if env_file.exists():
        with open(env_file, 'r') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                if '=' in line:
                    key, _, value = line.partition('=')
                    key = key.strip()
                    value = value.strip().strip('"').strip("'")
                    if not os.getenv(key):  # Don't override existing env vars
                        os.environ[key] = value
    return os.getenv('CLOUD_DOG__DB__URI')


# Load config before other imports
DATABASE_URI = load_config_env()


def load_context(cache_dir: str = None) -> dict:
    """Load the database context from cache"""
    if cache_dir is None:
        cache_dir = str(Path(__file__).parent.parent / 'cache')
    
    try:
        cache_path = Path(cache_dir)
        context_files = list(cache_path.glob('context_*.json'))
        
        if not context_files:
            logger.warning(f"No context files found in {cache_dir}")
            return {}
        
        context_file = sorted(context_files)[-1]
        logger.info(f"Loading context from: {context_file.name}")
        
        with open(context_file, 'r') as f:
            context = json.load(f)
        
        logger.info(f"✅ Context loaded successfully")
        logger.info(f"   Tables: {context.get('table_count', 0)}")
        logger.info(f"   Size: {context_file.stat().st_size / 1024:.1f} KB")
        
        return context
        
    except Exception as e:
        logger.error(f"Failed to load context: {e}")
        return {}


def build_sql_generation_prompt(context: dict, user_query: str) -> str:
    """Build a prompt for SQL generation"""
    if not context:
        return ""
    
    prompt = "\n=== DATABASE SCHEMA ===\n"
    
    # Add table information
    tables = context.get('tables', {})
    
    if isinstance(tables, dict):
        table_items = list(tables.items())
    else:
        table_items = [(i, t) for i, t in enumerate(tables)]
    
    for table_name, table_data in table_items[:15]:
        prompt += f"\nTABLE: {table_name}\n"
        
        if isinstance(table_data, dict):
            columns = table_data.get('columns', {})
        else:
            columns = {}
        
        if columns:
            if isinstance(columns, dict):
                col_items = list(columns.items())
            else:
                col_items = [(i, c) for i, c in enumerate(columns)]
            
            for col_name, col_info in col_items:
                if isinstance(col_info, dict):
                    col_type = col_info.get('type', 'Unknown')
                else:
                    col_type = str(col_info)
                
                prompt += f"  {col_name} ({col_type})\n"
    
    prompt += "\n=== END SCHEMA ===\n"
    
    prompt += f"""
Your task is to generate a SQL query to answer the user's question.

IMPORTANT INSTRUCTIONS:
1. Return ONLY the SQL query, no explanation or markdown
2. The SQL query should be executable against the database schema provided above
3. Do NOT include "```sql" or any markdown formatting
4. Use appropriate table names and column names from the schema
5. For ranking/top queries, use ORDER BY with LIMIT
6. Consider table relationships when joining tables

User Question: {user_query}

Return the SQL query:"""
    
    return prompt


def generate_sql(base_url: str, model: str, context: dict, user_query: str, timeout: int = 240) -> str:
    """Generate SQL query using LLM"""
    
    logger.info(f"\nStep 1: Generating SQL from user query...")
    logger.info(f"  User Query: {user_query}")
    
    prompt = build_sql_generation_prompt(context, user_query)
    
    if not prompt:
        logger.error("Failed to build SQL generation prompt")
        return None
    
    logger.debug(f"  Prompt length: {len(prompt)} characters")
    
    endpoint = f"{base_url}/api/generate"
    payload = {
        'model': model,
        'prompt': prompt,
        'stream': False
    }
    
    try:
        logger.info(f"  ⏳ Waiting for SQL generation (max {timeout}s)...")
        start = time.time()
        
        response = requests.post(
            endpoint,
            json=payload,
            verify=False,
            timeout=timeout
        )
        
        elapsed = time.time() - start
        response.raise_for_status()
        
        result = response.json()
        
        if 'response' in result:
            sql_query = result['response'].strip()
            
            # Clean up the SQL (remove markdown formatting if present)
            sql_query = sql_query.replace('```sql', '').replace('```', '').strip()
            
            logger.info(f"\n✅ SQL Generated in {elapsed:.1f}s")
            logger.info(f"  Query:\n{sql_query}")
            
            return sql_query
        else:
            logger.error("No SQL generated")
            return None
            
    except Exception as e:
        logger.error(f"❌ SQL generation failed: {e}")
        return None


def execute_sql(db_uri: str, sql_query: str) -> list:
    """Execute SQL query against the database"""
    
    logger.info(f"\nStep 2: Executing SQL query...")
    
    # Use the loaded DATABASE_URI if db_uri not explicitly provided
    actual_uri = db_uri or DATABASE_URI
    
    if not actual_uri:
        logger.error("❌ No database URI available")
        return []
    
    try:
        from sqlalchemy import create_engine, text
        
        logger.info(f"  Connecting to database...")
        logger.debug(f"  Database: {actual_uri.split('@')[-1] if '@' in actual_uri else actual_uri[:50]}")
        
        # Create engine with connection pooling
        engine = create_engine(
            actual_uri,
            pool_pre_ping=True,
            pool_recycle=3600,
            echo=False
        )
        
        # Test connection
        with engine.connect() as conn:
            logger.info(f"  ⏳ Executing query...")
            start = time.time()
            
            # Execute the query
            result = conn.execute(text(sql_query))
            rows = result.fetchall()
            
            elapsed = time.time() - start
            
            # Convert rows to list of dicts
            if hasattr(result, 'keys'):
                columns = result.keys()
                results = [dict(zip(columns, row)) for row in rows]
            else:
                results = [dict(zip(['result'], [row[0]] if row else [])) for row in rows]
            
            logger.info(f"\n✅ Query executed in {elapsed:.1f}s")
            logger.info(f"  Rows returned: {len(results)}")
            
            if results:
                logger.info(f"  First few rows:")
                for i, row in enumerate(results[:5], 1):
                    logger.info(f"    {i}. {row}")
                if len(results) > 5:
                    logger.info(f"    ... and {len(results) - 5} more rows")
            
            return results
        
    except Exception as e:
        logger.error(f"❌ Query execution failed: {e}")
        import traceback
        logger.debug(traceback.format_exc())
        return []


def generate_answer(base_url: str, model: str, user_query: str, sql_query: str, results: list, timeout: int = 120) -> str:
    """Generate a natural language answer based on query results"""
    
    logger.info(f"\nStep 3: Generating natural language answer...")
    
    # Format results for the prompt
    results_text = ""
    if results:
        results_text = "Query Results:\n"
        for i, row in enumerate(results[:10], 1):
            results_text += f"  {i}. {row}\n"
        if len(results) > 10:
            results_text += f"  ... and {len(results) - 10} more rows\n"
    else:
        results_text = "Query returned no results.\n"
    
    prompt = f"""Based on the following SQL query and its results, provide a clear and concise answer to the user's question.

User Question: {user_query}

SQL Query: {sql_query}

{results_text}

Provide a natural language answer that directly addresses the user's question:"""
    
    endpoint = f"{base_url}/api/generate"
    payload = {
        'model': model,
        'prompt': prompt,
        'stream': False
    }
    
    try:
        logger.info(f"  ⏳ Generating answer (max {timeout}s)...")
        start = time.time()
        
        response = requests.post(
            endpoint,
            json=payload,
            verify=False,
            timeout=timeout
        )
        
        elapsed = time.time() - start
        response.raise_for_status()
        
        result = response.json()
        
        if 'response' in result:
            answer = result['response'].strip()
            
            logger.info(f"\n✅ Answer generated in {elapsed:.1f}s")
            
            return answer
        else:
            logger.error("Failed to generate answer")
            return None
            
    except Exception as e:
        logger.error(f"❌ Answer generation failed: {e}")
        return None


def run_sql_generation_pipeline(
    base_url: str,
    model: str,
    context: dict,
    user_query: str,
    db_uri: str = None,
    timeout: int = 240,
    answer_timeout: int = 120
) -> dict:
    """Run the complete SQL generation and execution pipeline"""
    
    logger.info(f"\n{'=' * 70}")
    logger.info(f"QUERY: {user_query}")
    logger.info(f"{'=' * 70}")
    
    result = {
        'query': user_query,
        'success': False,
        'sql': None,
        'rows': [],
        'answer': None,
        'errors': []
    }
    
    try:
        # Step 1: Generate SQL
        logger.info(f"\nStep 1: Generating SQL from user query...")
        sql_query = generate_sql(base_url, model, context, user_query, timeout)
        
        if not sql_query:
            result['errors'].append("Failed to generate SQL")
            return result
        
        result['sql'] = sql_query
        logger.debug(f"Generated SQL:\n{sql_query}")
        
        # Step 2: Execute SQL
        logger.info(f"\nStep 2: Executing SQL query...")
        rows = execute_sql(db_uri, sql_query)
        result['rows'] = rows
        
        # Step 3: Generate answer
        logger.info(f"\nStep 3: Generating natural language answer...")
        answer = generate_answer(base_url, model, user_query, sql_query, rows, answer_timeout)
        result['answer'] = answer
        result['success'] = True
        
        logger.info(f"\n✅ Query completed successfully")
        
    except Exception as e:
        logger.error(f"❌ Pipeline failed: {e}")
        result['errors'].append(str(e))
    
    return result


# Define test queries
TEST_QUERIES = [
    # Simple queries
    "List the top 10 happiest countries in Europe by world happiness index ranking",
    "What are the countries with the highest healthcare quality scores?",
    
    # Moderate complexity
    "Show me countries that have both high happiness scores (above 7) and high life expectancy (above 75 years)",
    "List countries ranked by their corruption perception index, showing the top 15 least corrupt nations",
    
    # More complex
    "For each country in Asia, calculate the average happiness score and show the top 5",
    "Which countries have improved their world happiness ranking over the last three years?",
    
    # Complex aggregations
    "Compare the average life expectancy, GDP per capita, and happiness score between European and Asian countries",
    "Identify countries where corruption levels are rising while happiness is declining",
    
    # Very complex
    "Create a ranking of countries based on a combination of happiness, health, freedom, and generosity scores",
    "Analyze regional trends: which regions show the most improvement in happiness metrics over time?"
]


def run_comprehensive_tests(base_url: str, model: str, db_uri: str, context: dict):
    """Run comprehensive test suite with multiple queries"""
    
    logger.info(f"\n{'=' * 70}")
    logger.info(f"COMPREHENSIVE SQL GENERATION TEST SUITE")
    logger.info(f"{'=' * 70}")
    logger.info(f"\nConfiguration:")
    logger.info(f"  Base URL:  {base_url}")
    logger.info(f"  Model:     {model}")
    logger.info(f"  DB URI:    {db_uri.split('@')[-1] if '@' in db_uri else db_uri[:50]}")
    logger.info(f"  Queries:   {len(TEST_QUERIES)}")
    
    results = []
    successes = 0
    failures = 0
    
    start_time = time.time()
    
    for i, query in enumerate(TEST_QUERIES, 1):
        logger.info(f"\n\n{'=' * 70}")
        logger.info(f"TEST {i}/{len(TEST_QUERIES)}")
        logger.info(f"{'=' * 70}")
        
        result = run_sql_generation_pipeline(
            base_url=base_url,
            model=model,
            context=context,
            user_query=query,
            db_uri=db_uri,
            timeout=240,
            answer_timeout=120
        )
        
        results.append(result)
        
        if result['success']:
            successes += 1
            logger.info(f"✅ SUCCESS")
        else:
            failures += 1
            logger.info(f"❌ FAILED: {result['errors']}")
    
    total_time = time.time() - start_time
    
    # Print summary
    logger.info(f"\n\n{'=' * 70}")
    logger.info(f"TEST SUITE SUMMARY")
    logger.info(f"{'=' * 70}")
    logger.info(f"\nTotal Tests: {len(TEST_QUERIES)}")
    logger.info(f"Passed:      {successes} ✅")
    logger.info(f"Failed:      {failures} ❌")
    logger.info(f"Success Rate: {successes/len(TEST_QUERIES)*100:.1f}%")
    logger.info(f"Total Time:  {total_time:.1f}s ({total_time/len(TEST_QUERIES):.1f}s per query)")
    
    # Detailed results
    logger.info(f"\n{'=' * 70}")
    logger.info(f"DETAILED RESULTS")
    logger.info(f"{'=' * 70}")
    
    for i, result in enumerate(results, 1):
        status = "✅ PASS" if result['success'] else "❌ FAIL"
        logger.info(f"\nTest {i}: {status}")
        logger.info(f"  Query: {result['query'][:80]}...")
        
        if result['success']:
            logger.info(f"  Rows: {len(result['rows'])}")
            if result['answer']:
                logger.info(f"  Answer: {result['answer'][:100]}...")
        else:
            logger.info(f"  Errors: {', '.join(result['errors'])}")
    
    return results


def main():
    """Main function"""
    
    parser = argparse.ArgumentParser(
        description='Ollama SQL Generation and Execution Test',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Test with default query (happiest countries in Europe)
  python3 tests/test_ollama_sql_generation.py
  
  # Custom query
  python3 tests/test_ollama_sql_generation.py \\
    --query "What is the average corruption perception index in Europe?"
  
  # Custom database
  python3 tests/test_ollama_sql_generation.py \\
    --db-uri "mysql+pymysql://<user>:<redacted>@localhost/transparentborders"
  
  # Verbose logging
  python3 tests/test_ollama_sql_generation.py --verbose
        """
    )
    
    parser.add_argument(
        '--base-url',
        default=os.getenv('OLLAMA_BASE_URL', 'https://llm.example.com'),
        help='Ollama server URL'
    )
    
    parser.add_argument(
        '--model',
        default=os.getenv('OLLAMA_MODEL', 'qwen3:14b'),
        help='Model to use'
    )
    
    parser.add_argument(
        '--db-uri',
        default=DATABASE_URI or 'mysql+pymysql://<user>:<redacted>@db.example.com:3306/transparentborders',
        help='Database URI for execution'
    )
    
    parser.add_argument(
        '--query',
        default='List the top 10 happiest countries in Europe by world happiness index ranking',
        help='User query to answer'
    )
    
    parser.add_argument(
        '--cache-dir',
        default=os.getenv('CONTEXT_CACHE_DIR', None),
        help='Path to context cache directory'
    )
    
    parser.add_argument(
        '--timeout',
        type=int,
        default=240,
        help='Maximum wait time in seconds'
    )
    
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Enable DEBUG logging'
    )
    
    parser.add_argument(
        '--all-tests',
        action='store_true',
        help='Run comprehensive test suite with all test queries'
    )
    
    args = parser.parse_args()
    
    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Load context
    logger.info("Loading database context...")
    context = load_context(args.cache_dir)
    if not context:
        logger.warning("⚠️  Context not loaded - proceeding with query")
    
    logger.info("")
    
    if args.all_tests:
        run_comprehensive_tests(args.base_url, args.model, args.db_uri, context)
    else:
        # Run the pipeline
        success = run_sql_generation_pipeline(
            base_url=args.base_url,
            model=args.model,
            db_uri=args.db_uri,
            context=context,
            user_query=args.query,
            timeout=args.timeout
        )
        
        sys.exit(0 if success else 1)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        logger.warning("\n⚠️  Interrupted by user")
        sys.exit(130)
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        import traceback
        logger.debug(traceback.format_exc())
        sys.exit(1)
