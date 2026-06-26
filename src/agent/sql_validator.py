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
SQL Validation and Correction Layer
Detects and fixes common LLM-generated SQL patterns
Includes schema-aware validation to catch invented table/column names
"""
import re
from typing import List, Optional, Set, Tuple

from cloud_dog_logging import AppLogger, get_logger
logger = get_logger(__name__)


class SQLValidator:
    """Validate and correct SQL queries before execution"""
    
    # Anti-patterns that cause problems
    BAD_PATTERNS = [
        {
            "name": "Empty Intersection CTEs",
            "pattern": r"WITH\s+top_\w+\s+AS\s*\([^)]+LIMIT\s+\d+\s*\)[^;]+JOIN\s+top_",
            "description": "Separate top-N CTEs with intersection (usually returns empty)",
            "fix_suggestion": "Use single JOIN with ORDER BY instead of intersecting top-N lists"
        },
        {
            "name": "SELECT * Without Column List",
            "pattern": r"SELECT\s+\*\s+FROM",
            "description": "Using SELECT * makes column extraction difficult",
            "fix_suggestion": "Explicitly list all required columns"
        },
        {
            "name": "Missing Required Columns",
            "pattern": r"SELECT\s+(\w+\.)?country\s+FROM",
            "description": "Selecting only country name without metrics",
            "fix_suggestion": "Include all relevant metric columns (scores, indices, etc.)"
        }
    ]
    
    # Warning patterns (non-critical but should be noted)
    WARNING_PATTERNS = [
        {
            "name": "Multiple JOINs Without DISTINCT",
            "pattern": r"JOIN.*JOIN.*(?!.*DISTINCT)(?!.*GROUP\s+BY).*LIMIT",
            "description": "Multiple JOINs with LIMIT but no DISTINCT or GROUP BY (may produce duplicates)",
            "fix_suggestion": "Consider adding DISTINCT or GROUP BY to prevent duplicate rows"
        }
    ]
    
    def __init__(self, logger: Optional[AppLogger] = None):
        self.logger = logger or get_logger(__name__)
        self.schema_cache = None
        self._load_schema()
    
    def _load_schema(self):
        """Load database schema from in-memory context data"""
        try:
            from src.context.context_store import get_default_store
            store = get_default_store()
            context = store.get_context()
            if context:
                
                # Build schema lookup: {table_name: {column_names}}
                self.schema_cache = {}
                
                if 'tables' in context and isinstance(context['tables'], list):
                    for table in context['tables']:
                        table_name = table.get('name', '')
                        if not table_name:
                            continue
                        
                        # Get columns from schema.columns (dict) or columns (list)
                        columns = set()
                        if 'schema' in table and 'columns' in table['schema']:
                            col_data = table['schema']['columns']
                            if isinstance(col_data, dict):
                                columns = set(col_data.keys())
                            elif isinstance(col_data, list):
                                columns = {col.get('name', '') for col in col_data if isinstance(col, dict)}
                        elif 'columns' in table:
                            col_data = table['columns']
                            if isinstance(col_data, dict):
                                columns = set(col_data.keys())
                            elif isinstance(col_data, list):
                                columns = {col.get('name', '') for col in col_data if isinstance(col, dict)}
                        
                        self.schema_cache[table_name.lower()] = columns
                
                self.logger.info(f"Schema loaded: {len(self.schema_cache)} tables")
            else:
                self.logger.warning("Context not available for schema validation")
                self.schema_cache = {}
        except Exception as e:
            # During early startup, ContextStore may not be initialised yet; treat as non-fatal.
            self.logger.info(f"Schema not available yet (startup-safe): {e}")
            self.schema_cache = {}
    
    def _extract_table_names(self, sql: str) -> Set[str]:
        """Extract table names from SQL query (excluding CTEs)"""
        tables = set()
        
        # First, strip SQL comments to avoid false positives
        # Remove single-line comments (-- ...)
        sql_no_comments = re.sub(r'--[^\n]*', '', sql)
        # Remove multi-line comments (/* ... */)
        sql_no_comments = re.sub(r'/\*.*?\*/', '', sql_no_comments, flags=re.DOTALL)
        
        # Extract CTE (Common Table Expression) names from WITH clauses
        # These are valid temporary tables within the query scope
        cte_names = self._extract_cte_names(sql_no_comments)
        
        # Match FROM table_name or JOIN table_name
        patterns = [
            r'\bFROM\s+([`"]?)(\w+)\1',
            r'\bJOIN\s+([`"]?)(\w+)\1',
        ]
        
        for pattern in patterns:
            matches = re.finditer(pattern, sql_no_comments, re.IGNORECASE)
            for match in matches:
                table_name = match.group(2).lower()
                # Only add if it's not a CTE name
                if table_name not in cte_names:
                    tables.add(table_name)
        
        return tables
    
    def _extract_cte_names(self, sql: str) -> Set[str]:
        """Extract CTE (Common Table Expression) names from WITH clauses"""
        cte_names = set()
        
        # Match: WITH cte_name AS (...) or WITH RECURSIVE cte_name AS (...)
        # Pattern: WITH [RECURSIVE] identifier AS
        pattern = r'\bWITH\s+(?:RECURSIVE\s+)?([a-zA-Z_]\w*)\s+AS\s*\('
        matches = re.finditer(pattern, sql, re.IGNORECASE)
        
        for match in matches:
            cte_name = match.group(1).lower()
            cte_names.add(cte_name)
        
        # Also match chained CTEs: , cte_name AS (...)
        chained_pattern = r',\s*([a-zA-Z_]\w*)\s+AS\s*\('
        chained_matches = re.finditer(chained_pattern, sql, re.IGNORECASE)
        
        for match in chained_matches:
            cte_name = match.group(1).lower()
            cte_names.add(cte_name)
        
        return cte_names
    
    def _extract_columns_for_table(self, sql: str, table_name: str, alias: Optional[str] = None) -> Set[str]:
        """Extract column names used for a specific table"""
        columns = set()
        prefix = alias if alias else table_name
        
        # Match table_alias.column_name or table.column_name
        pattern = rf'\b{re.escape(prefix)}\.([`"]?)(\w+)\1'
        matches = re.finditer(pattern, sql, re.IGNORECASE)
        
        for match in matches:
            column_name = match.group(2).lower()
            columns.add(column_name)
        
        return columns
    
    def _extract_bare_columns_from_select(self, sql: str, table_name: str) -> Set[str]:
        """
        Extract bare column names from SELECT clause (columns without table prefix)
        Only for single-table queries where table is unambiguous
        
        Returns:
            Set of column names found in SELECT clause
        """
        columns = set()
        
        # Only extract bare columns if this is a single-table query
        tables_in_sql = self._extract_table_names(sql)
        if len(tables_in_sql) != 1 or table_name.lower() not in tables_in_sql:
            # Multi-table query or table not found - skip bare column extraction
            return columns
        
        # Extract SELECT clause
        # Match: SELECT col1, col2, ... FROM table
        select_match = re.search(r'SELECT\s+(.+?)\s+FROM', sql, re.IGNORECASE | re.DOTALL)
        if not select_match:
            return columns
        
        select_clause = select_match.group(1).strip()
        
        # Skip if SELECT * (all columns)
        if re.match(r'^\s*\*\s*$', select_clause):
            return columns
        
        # Extract column names from SELECT clause
        # Handle: col1, col2, col3 AS alias, func(col), etc.
        # Split by comma, but be careful with nested parentheses
        parts = []
        current = ""
        paren_depth = 0
        
        for char in select_clause:
            if char == '(':
                paren_depth += 1
                current += char
            elif char == ')':
                paren_depth -= 1
                current += char
            elif char == ',' and paren_depth == 0:
                parts.append(current.strip())
                current = ""
            else:
                current += char
        
        if current.strip():
            parts.append(current.strip())
        
        # Extract column names from each part
        for part in parts:
            part = part.strip()
            if not part:
                continue
            
            # Remove AS alias if present
            # Pattern: column AS alias or column alias
            alias_match = re.search(r'\bAS\s+([`"]?)(\w+)\1\s*$', part, re.IGNORECASE)
            if alias_match:
                part = part[:alias_match.start()].strip()
            
            # Remove function calls: func(col) -> col
            # Pattern: FUNCTION(column) or FUNCTION(table.column) or FUNCTION(*)
            func_match = re.search(r'\(([^)]+)\)', part)
            if func_match:
                inner = func_match.group(1).strip()
                # Skip if function argument is * (e.g., COUNT(*))
                if inner == '*' or inner == 'DISTINCT *':
                    continue
                # Check if it's table.column or just column
                if '.' in inner:
                    # Skip - this is a prefixed column, already handled
                    continue
                else:
                    # Extract column name from function argument
                    col_name = inner.split()[0]
                    # Remove quotes/backticks
                    col_name = re.sub(r'[`"]', '', col_name)
                    if col_name and col_name.lower() not in ['distinct', 'all', '*']:
                        columns.add(col_name.lower())
                continue
            
            # Check if this is a prefixed column (table.column)
            if '.' in part:
                # Skip - prefixed columns are handled by _extract_columns_for_table
                continue
            
            # Extract bare column name
            # Remove quotes/backticks and take first word
            col_name = re.sub(r'[`"]', '', part).split()[0]
            if col_name and col_name.lower() not in ['distinct', 'all', 'case', 'when', 'then', 'else', 'end']:
                columns.add(col_name.lower())
        
        return columns
    
    def _get_table_alias(self, sql: str, table_name: str) -> Optional[str]:
        """Extract table alias from SQL"""
        # Match: FROM table_name alias or JOIN table_name alias
        patterns = [
            rf'\bFROM\s+[`"]?{re.escape(table_name)}[`"]?\s+(?:AS\s+)?([a-zA-Z]\w*)',
            rf'\bJOIN\s+[`"]?{re.escape(table_name)}[`"]?\s+(?:AS\s+)?([a-zA-Z]\w*)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, sql, re.IGNORECASE)
            if match:
                return match.group(1).lower()
        
        return None
    
    def validate_schema(self, sql: str, job_id: Optional[str] = None) -> Tuple[bool, List[str]]:
        """
        Validate SQL against actual database schema
        Checks for invented table/column names (both prefixed and bare columns)
        
        Returns:
            (is_valid, list_of_issues)
        """
        if not self.schema_cache:
            # Schema not loaded yet - try to load from current context
            self._load_schema()
        if not self.schema_cache:
            # Still empty; skip validation
            return True, []
        
        issues = []
        
        # Extract tables from SQL
        tables_in_sql = self._extract_table_names(sql)
        
        # Check if tables exist
        for table_name in tables_in_sql:
            if table_name not in self.schema_cache:
                issue = f"INVENTED TABLE: '{table_name}' does not exist in schema"
                issues.append(issue)
                if job_id:
                    self.logger.error(f"[{job_id}] {issue}")
                else:
                    self.logger.error(issue)
                continue
            
            # Get table alias
            alias = self._get_table_alias(sql, table_name)
            
            # Extract columns used for this table (prefixed columns: table.column)
            columns_in_sql = self._extract_columns_for_table(sql, table_name, alias)
            
            # CRITICAL FIX: Also extract bare columns from SELECT clause
            # This catches invented column names like "SELECT entity FROM table"
            bare_columns = self._extract_bare_columns_from_select(sql, table_name)
            columns_in_sql.update(bare_columns)
            
            # Check if columns exist in table
            valid_columns = self.schema_cache[table_name]
            for column_name in columns_in_sql:
                if column_name not in valid_columns:
                    # Determine if this was a bare column or prefixed
                    is_bare = column_name in bare_columns
                    if is_bare:
                        issue = f"INVENTED COLUMN: '{column_name}' does not exist in table '{table_name}' (valid columns: {', '.join(sorted(valid_columns)[:5])}...)"
                    else:
                        issue = f"INVENTED COLUMN: '{table_name}.{column_name}' does not exist (valid columns: {', '.join(sorted(valid_columns)[:5])}...)"
                    issues.append(issue)
                    if job_id:
                        self.logger.error(f"[{job_id}] {issue}")
                    else:
                        self.logger.error(issue)
        
        is_valid = len(issues) == 0
        return is_valid, issues
    
    def validate(self, sql: str, job_id: Optional[str] = None) -> Tuple[bool, List[str]]:
        """
        Validate SQL query for known problematic patterns AND schema violations
        
        Returns:
            (is_valid, list_of_issues)
        """
        issues = []
        
        # Clean SQL for analysis
        sql_clean = re.sub(r'\s+', ' ', sql).strip()
        
        # 1. Check pattern-based anti-patterns
        for pattern_info in self.BAD_PATTERNS:
            if re.search(pattern_info["pattern"], sql_clean, re.IGNORECASE):
                issue = f"{pattern_info['name']}: {pattern_info['description']}"
                issues.append(issue)
                if job_id:
                    self.logger.warning(f"[{job_id}] SQL Issue Detected: {issue}")
                else:
                    self.logger.warning(f"SQL Issue Detected: {issue}")
        
        # 2. Check schema-based validation (CRITICAL: catches invented names)
        schema_valid, schema_issues = self.validate_schema(sql, job_id)
        if not schema_valid:
            issues.extend(schema_issues)
        
        is_valid = len(issues) == 0
        return is_valid, issues
    
    def check_duplicate_risk(self, sql: str, job_id: Optional[str] = None) -> Tuple[bool, List[str]]:
        """
        Check if SQL query has patterns that may produce duplicate results
        
        Returns:
            (has_risk, list_of_warnings)
        """
        warnings = []
        
        # Clean SQL for analysis
        sql_clean = re.sub(r'\s+', ' ', sql).strip()
        
        # Check warning patterns
        for pattern_info in self.WARNING_PATTERNS:
            if re.search(pattern_info["pattern"], sql_clean, re.IGNORECASE | re.DOTALL):
                warning = f"{pattern_info['name']}: {pattern_info['description']}"
                warnings.append(warning)
                if job_id:
                    self.logger.info(f"[{job_id}] Duplicate Risk Warning: {warning}")
                    self.logger.info(f"[{job_id}] Suggestion: {pattern_info['fix_suggestion']}")
                else:
                    self.logger.info(f"Duplicate Risk Warning: {warning}")
                    self.logger.info(f"Suggestion: {pattern_info['fix_suggestion']}")
        
        has_risk = len(warnings) > 0
        return has_risk, warnings
    
    def attempt_fix(self, sql: str, job_id: Optional[str] = None) -> Tuple[str, bool]:
        """
        Attempt to automatically fix known issues
        
        Returns:
            (fixed_sql, was_fixed)
        """
        was_fixed = False
        
        # Fix 1: Convert empty intersection CTEs to direct JOIN pattern
        if re.search(r"WITH\s+top_\w+\s+AS\s*\([^)]+LIMIT", sql, re.IGNORECASE):
            if job_id:
                self.logger.info(f"[{job_id}] Attempting to convert intersection CTEs to direct JOIN")
            else:
                self.logger.info("Attempting to convert intersection CTEs to direct JOIN")
            
            # This is complex - for now just warn and reject
            # In future, could rewrite the SQL
            was_fixed = False
        
        return sql, was_fixed
    
    def get_column_count(self, sql: str) -> int:
        """
        Extract and count columns in SELECT clause
        
        Returns:
            Number of columns being selected
        """
        try:
            # Find SELECT...FROM
            match = re.search(r'SELECT\s+(.+?)\s+FROM', sql, re.IGNORECASE | re.DOTALL)
            if not match:
                return 0
            
            select_clause = match.group(1)
            
            # Handle SELECT *
            if re.match(r'^\s*\*\s*$', select_clause):
                return -1  # Unknown count
            
            # Clean up and split by commas
            select_clause = re.sub(r'\s+', ' ', select_clause).strip()
            
            # Count commas + 1 (rough estimate, doesn't handle nested commas perfectly)
            column_count = select_clause.count(',') + 1
            
            return column_count
        except Exception as e:
            self.logger.error(f"Error counting columns: {e}")
            return 0
    
    def should_reject(self, sql: str, job_id: Optional[str] = None) -> Tuple[bool, str]:
        """
        Determine if SQL should be rejected before execution
        
        Returns:
            (should_reject, reason)
        """
        is_valid, issues = self.validate(sql, job_id)
        
        if not is_valid:
            # Check for critical issues
            for issue in issues:
                if "Empty Intersection" in issue:
                    reason = "SQL uses problematic intersection pattern that will likely return no results"
                    return True, reason
                
                # CRITICAL: Reject if invented table/column names detected
                if "INVENTED TABLE:" in issue or "INVENTED COLUMN:" in issue:
                    reason = f"Schema validation failed: {issue}"
                    return True, reason
        
        # Check column count for known problematic queries
        col_count = self.get_column_count(sql)
        if col_count == 1:
            # Single column might be OK for simple queries, but warn
            if job_id:
                self.logger.warning(f"[{job_id}] SQL only selects 1 column - may be incomplete")
            else:
                self.logger.warning("SQL only selects 1 column - may be incomplete")
        
        return False, ""


# Global validator instance
_validator = SQLValidator()


def validate_sql(sql: str, job_id: Optional[str] = None) -> Tuple[bool, List[str]]:
    """Convenience function for validation"""
    return _validator.validate(sql, job_id)


def should_reject_sql(sql: str, job_id: Optional[str] = None) -> Tuple[bool, str]:
    """Convenience function to check if SQL should be rejected"""
    return _validator.should_reject(sql, job_id)


def get_sql_column_count(sql: str) -> int:
    """Convenience function to get column count"""
    return _validator.get_column_count(sql)


def check_duplicate_risk(sql: str, job_id: Optional[str] = None) -> Tuple[bool, List[str]]:
    """Convenience function to check for duplicate risk"""
    return _validator.check_duplicate_risk(sql, job_id)
