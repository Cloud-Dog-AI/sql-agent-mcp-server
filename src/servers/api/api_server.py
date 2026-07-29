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

"""REST API Server implementation using FastAPI

Covers: FR-30 through FR-63 (web UI, API endpoints, query, jobs, context,
        metadata, configuration, admin, auth)
Covers: UC-01 through UC-07 (SQL query submission and result viewing)
Covers: UC-23 through UC-29 (job management)
Covers: UC-30 through UC-42 (context and metadata management)
"""

import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import uvicorn
from cloud_dog_api_kit import create_app, create_health_router
from cloud_dog_api_kit.errors.exceptions import InternalError
from cloud_dog_logging import AppLogger
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from src.auth.permissions import Permission, require_permission
from src.auth.web_flat_roles import FLAT_ROLE_PERMISSIONS
from src.utils.platform_storage import exists, read_json, resolve_path
from src.utils import get_logger

# Module-level logger for formatting functions
logger = get_logger("sql_agent_server.api")


def _remove_api_kit_health_routes(app: FastAPI) -> None:
    """Drop package health endpoints so this legacy server can define its own."""
    keep_routes = []
    for route in app.router.routes:
        path = getattr(route, "path", "")
        if path in {"/health", "/ready", "/live", "/status"}:
            continue
        keep_routes.append(route)
    app.router.routes = keep_routes


def format_response_as_table(answer: str) -> str:
    """
    Convert query results to a nice ASCII table format
    Extracts [Query Result] section and displays it as a formatted table
    
    Args:
        answer: The raw answer from the agent
        
    Returns:
        Formatted table response or original answer if no data found
    """
    try:
        # First, extract the [Query Result] section which contains the actual data
        result_match = re.search(r'\[Query Result\]\s*\n(.*?)$', answer, re.DOTALL)
        if not result_match:
            return answer  # No results found, return original
        
        data_str = result_match.group(1).strip()
        rows = []
        
        # Parse tuple/row data from query results
        # Use a more robust pattern that handles nested parentheses (like Decimal('...'))
        # Match tuples properly by counting parentheses
        tuple_pattern = r'\([^()]*(?:\([^()]*\)[^()]*)*\)'
        for row_str in re.findall(tuple_pattern, data_str):
            # Extract values: quoted strings, Decimal values, and plain numbers
            values = re.findall(r"'([^']*)'|Decimal\('([^']+)'\)|\"([^\"]*)\"|(\-?\d+\.?\d*)", row_str)
            row = [v[0] or v[1] or v[2] or v[3] for v in values if any(v)]
            if row:
                rows.append(row)
        
        if not rows:
            return answer  # No rows parsed, return original
        
        # Extract column names from the SQL query in the answer
        headers = [f"Col{i+1}" for i in range(len(rows[0]))]
        
        # Try to extract SELECT clause for column names - from SQL block, not markdown text
        # First try to find SQL in code block (```sql ... ```)
        sql_block_match = re.search(r'```sql\s+(.*?)```', answer, re.IGNORECASE | re.DOTALL)
        sql_text = sql_block_match.group(1) if sql_block_match else answer
        
        # For CTEs (WITH ... AS (...)), we need the main SELECT, not the CTE SELECT
        main_select_match = re.search(r'\)\s+SELECT\s+(.+?)\s+FROM', sql_text, re.IGNORECASE | re.DOTALL)
        if not main_select_match:
            main_select_match = re.search(r'SELECT\s+(.+?)\s+FROM', sql_text, re.IGNORECASE | re.DOTALL)
        
        if main_select_match:
            cols_str = main_select_match.group(1)
            # Remove DISTINCT keyword if present
            cols_str = re.sub(r'^\s*DISTINCT\s+', '', cols_str, flags=re.IGNORECASE)
            # Clean up whitespace and newlines
            cols_str = ' '.join(cols_str.split())
            
            logger.debug(f"Extracted SELECT clause: {cols_str[:300]}")
            
            # Split by comma, handling newlines and expressions
            cols = []
            current_col = ""
            paren_depth = 0
            for char in cols_str:
                if char == '(':
                    paren_depth += 1
                    current_col += char
                elif char == ')':
                    paren_depth -= 1
                    current_col += char
                elif char == ',' and paren_depth == 0:
                    cols.append(current_col.strip())
                    current_col = ""
                else:
                    current_col += char
            if current_col.strip():
                cols.append(current_col.strip())
            
            logger.debug(f"Parsed {len(cols)} columns")
            logger.debug(f"Number of columns in data: {len(rows[0])}")
            
            # Only process as many columns as we have data for
            headers = []
            for col in cols[:len(rows[0])]:
                # Extract the column name (last word after AS alias or just the column)
                col_clean = col.strip()
                parts = col_clean.split()
                
                # Check for AS alias
                if len(parts) >= 3 and parts[-2].upper() == 'AS':
                    header = parts[-1].replace(')','').replace('(','').replace(',','').strip()
                elif len(parts) >= 2 and 'AS' in col_clean.upper():
                    # Find AS and take next word
                    as_idx = col_clean.upper().find(' AS ')
                    if as_idx > 0:
                        after_as = col_clean[as_idx+4:].strip().split()[0]
                        header = after_as.replace(')','').replace('(','').replace(',','').strip()
                    else:
                        header = parts[-1].replace(')','').replace('(','').replace(',','').strip()
                else:
                    # No AS, take the column name (last part after dot if present)
                    header = parts[-1].replace(')','').replace('(','').replace(',','').strip()
                    if '.' in header:
                        header = header.split('.')[-1]
                
                headers.append(header)
            
            # If we didn't get enough headers, pad with generic names
            while len(headers) < len(rows[0]):
                headers.append(f"Col{len(headers)+1}")
            
            logger.debug(f"Final headers ({len(headers)}): {headers}")
        
        # Calculate column widths with max of 30 chars per column
        col_widths = []
        for i in range(len(headers)):
            max_width = len(str(headers[i]))
            for row in rows:
                if i < len(row):
                    max_width = max(max_width, len(str(row[i])))
            col_widths.append(min(max_width, 30))
        
        # Build ASCII table
        table_lines = []
        
        # Top border
        table_lines.append("┌" + "┬".join("─" * (w + 2) for w in col_widths) + "┐")
        
        # Header row
        header_cells = []
        for i, h in enumerate(headers):
            cell = f" {str(h)[:col_widths[i]]:<{col_widths[i]}} "
            header_cells.append(cell)
        table_lines.append("│" + "│".join(header_cells) + "│")
        
        # Header separator
        table_lines.append("├" + "┼".join("─" * (w + 2) for w in col_widths) + "┤")
        
        # Data rows
        for row in rows:
            data_cells = []
            for i, value in enumerate(row):
                cell = f" {str(value)[:col_widths[i]]:<{col_widths[i]}} "
                data_cells.append(cell)
            table_lines.append("│" + "│".join(data_cells) + "│")
        
        # Bottom border
        table_lines.append("└" + "┴".join("─" * (w + 2) for w in col_widths) + "┘")
        
        # Build final response
        # For table format, return ONLY the table (explanation/SQL in separate fields)
        table_output = "\n".join(table_lines)
        
        result = f"###  Query Results\n\n{table_output}\n\n(Showing {len(rows)} rows)"
        return result
        
    except Exception:
        # If formatting fails, return original answer
        return answer


def format_response_as_json(answer: str) -> str:
    """
    Extract ONLY the query result data as clean JSON
    
    Args:
        answer: The raw answer from the agent
        
    Returns:
        JSON string with just the query results
    """
    try:
        # Check if this is a "Cannot Answer" response (no SQL executed)
        if "Cannot Answer This Query" in answer or "cannot generate SQL" in answer.lower():
            # Return simple message for results, full details available in job
            return json.dumps({
                "type": "no_sql_generated", 
                "message": "No results - insufficient data available to answer this query",
                "details": "See full analysis in job details"
            }, indent=2)
        
        # Extract [Query Result] section
        result_match = re.search(r'\[Query Result\]\s*\n(.*?)$', answer, re.DOTALL)
        if not result_match:
            # No query results - return simple message
            return json.dumps({
                "type": "no_query_results",
                "message": "No query results found",
                "details": "See full response in job details"
            }, indent=2)
        
        data_str = result_match.group(1).strip()
        
        # Check if data_str is empty (query returned 0 rows)
        if not data_str or data_str == '':
            logger.debug("Query returned empty result set (0 rows)")
            return json.dumps({"message": "Query executed successfully but returned no rows (0 results)", "rows": []}, indent=2)
        
        # Parse Python list of tuples into JSON array of objects
        try:
            import ast
            
            # Replace Decimal(...) with just the numeric value for parsing
            sanitized_result = re.sub(r"Decimal\('([^']+)'\)", r"'\1'", data_str)
            result_data = ast.literal_eval(sanitized_result)
            
            # Convert to list of lists
            rows = []
            if isinstance(result_data, list):
                for item in result_data:
                    if isinstance(item, tuple):
                        # Convert tuple to list, parse strings back to numbers where applicable
                        row = []
                        for val in item:
                            if isinstance(val, str) and val.replace('.', '', 1).replace('-', '', 1).isdigit():
                                # Convert numeric strings back to numbers
                                row.append(float(val) if '.' in val else int(val))
                            else:
                                row.append(val)
                        rows.append(row)
                    else:
                        rows.append([item])
        except Exception as e:
            logger.error(f"Failed to parse result data using ast.literal_eval: {e}")
            # Fallback to regex parsing if ast fails
            rows = []
            for row_str in re.findall(r'\([^)]+\)', data_str):
                values = re.findall(r"'([^']*)'|\"([^\"]*)\"|(\d+\.?\d*|-\d+\.?\d*)", row_str)
                row = [v[0] or v[1] or v[2] for v in values if any(v)]
                if row:
                    rows.append(row)
        
        if not rows:
            # Return error that will be detected by job system
            return json.dumps({"error": "No data rows found - query returned empty result set"}, indent=2)
        
        # Try to extract column names from SQL query (from SQL block, not markdown text)
        headers = []
        # First try to find SQL in code block (```sql ... ```)
        sql_block_match = re.search(r'```sql\s+(.*?)```', answer, re.IGNORECASE | re.DOTALL)
        sql_text = sql_block_match.group(1) if sql_block_match else answer
        
        # For CTEs (WITH ... AS (...)), we need the main SELECT, not the CTE SELECT
        # Try to find SELECT after a closing parenthesis (end of CTE)
        main_select_match = re.search(r'\)\s+SELECT\s+(.+?)\s+FROM', sql_text, re.IGNORECASE | re.DOTALL)
        if not main_select_match:
            # No CTE, use regular SELECT
            main_select_match = re.search(r'SELECT\s+(.+?)\s+FROM', sql_text, re.IGNORECASE | re.DOTALL)
        
        if main_select_match:
            cols_str = main_select_match.group(1)
            
            # Remove DISTINCT keyword if present
            cols_str = re.sub(r'^\s*DISTINCT\s+', '', cols_str, flags=re.IGNORECASE)
            
            # Clean up whitespace and newlines
            cols_str = ' '.join(cols_str.split())
            
            # Split on commas to get individual columns
            for col in cols_str.split(','):
                col = col.strip()
                
                # Handle AS aliases (case-insensitive)
                if ' as ' in col.lower():
                    # Extract the alias part after AS
                    parts = re.split(r'\s+as\s+', col, flags=re.IGNORECASE)
                    col = parts[-1].strip()
                
                # Remove table prefix if present (e.g., h.country -> country)
                if '.' in col:
                    col = col.split('.')[-1]
                
                # Remove any remaining whitespace or special characters
                col = re.sub(r'[^\w]', '', col)
                
                if col:
                    headers.append(col)
        
        # If we couldn't extract headers or count doesn't match, use generic names
        if not headers or len(headers) != len(rows[0]):
            headers = [f"col{i+1}" for i in range(len(rows[0]))]
        
        # Convert rows to array of objects
        result = []
        for row in rows:
            obj = {}
            for i, val in enumerate(row):
                if i < len(headers):
                    obj[headers[i]] = val
                else:
                    obj[f"col{i+1}"] = val
            result.append(obj)
        
        return json.dumps(result, indent=2, ensure_ascii=False)
        
    except Exception as e:
        return json.dumps({"error": f"Failed to parse results: {str(e)}"}, indent=2)


def format_response_as_markdown(answer: str) -> str:
    """
    Convert JSON response to a cleaner markdown format
    
    Args:
        answer: The raw answer from the agent
        
    Returns:
        Cleaned markdown format with query results formatted as a table
    """
    # Extract [Query Result] section if it exists
    result_match = re.search(r'\[Query Result\]\s*\n(.*?)$', answer, re.DOTALL)
    
    if result_match:
        # Remove the [Query Result] marker but keep the data
        query_result = result_match.group(1).strip()
        # Try to format the query result as a markdown table if it looks like Python list of tuples
        if query_result.startswith('[') and query_result.endswith(']'):
            try:
                import ast
                
                # Replace Decimal(...) with just the numeric value for parsing
                # This allows ast.literal_eval to work with Decimal output
                sanitized_result = re.sub(r"Decimal\('([^']+)'\)", r"'\1'", query_result)
                result_data = ast.literal_eval(sanitized_result)
                
                if result_data and isinstance(result_data[0], tuple):
                    # Format as markdown table
                    num_cols = len(result_data[0])
                    logger.debug(f"Markdown formatting: num_cols={num_cols}, first_row={result_data[0]}")
                    
                    # Try to extract column names from SQL in answer (from SQL block, not markdown)
                    headers = []
                    # First try to find SQL in code block (```sql ... ```)
                    sql_block_match = re.search(r'```sql\s+(.*?)```', answer, re.IGNORECASE | re.DOTALL)
                    sql_text = sql_block_match.group(1) if sql_block_match else answer
                    
                    # For CTEs (WITH ... AS (...)), we need the main SELECT, not the CTE SELECT
                    main_select_match = re.search(r'\)\s+SELECT\s+(.+?)\s+FROM', sql_text, re.IGNORECASE | re.DOTALL)
                    if not main_select_match:
                        main_select_match = re.search(r'SELECT\s+(.+?)\s+FROM', sql_text, re.IGNORECASE | re.DOTALL)
                    
                    if main_select_match:
                        cols_str = main_select_match.group(1)
                        # Remove DISTINCT keyword if present
                        cols_str = re.sub(r'^\s*DISTINCT\s+', '', cols_str, flags=re.IGNORECASE)
                        logger.debug(f"SQL SELECT clause: {cols_str}")
                        # Basic column name extraction
                        for col in cols_str.split(','):
                            col = col.strip()
                            logger.debug(f"Processing column: '{col}'")
                            # Handle AS aliases
                            if ' AS ' in col.upper():
                                col = col.upper().split(' AS ')[-1].strip()
                            # Remove functions/expressions, keep last identifier or table.column
                            col = re.sub(r'.*[^\w\.](\w+)$', r'\1', col)
                            # Remove table prefix if present (e.g., h.country -> country)
                            if '.' in col:
                                col = col.split('.')[-1]
                            logger.debug(f"Extracted column name: '{col}'")
                            headers.append(col)
                    
                    logger.debug(f"Headers extracted: {headers}, len={len(headers)}")
                    
                    # If we couldn't extract headers or count doesn't match, use generic names
                    if not headers or len(headers) != num_cols:
                        logger.debug("Using generic column names")
                        headers = [f'Column_{i+1}' for i in range(num_cols)]
                    
                    logger.debug(f"Final headers: {headers}")
                    
                    # Create header row with extracted column names
                    header_row = '| ' + ' | '.join(headers) + ' |'
                    separator_row = '| ' + ' | '.join(['---' for _ in range(num_cols)]) + ' |'
                    logger.debug(f"Header row: {header_row}")
                    logger.debug(f"Separator row: {separator_row}")
                    
                    # Create data rows
                    data_rows = []
                    for row in result_data:
                        formatted_row = '| ' + ' | '.join([str(cell) for cell in row]) + ' |'
                        data_rows.append(formatted_row)
                    
                    # Combine - FOR MARKDOWN FORMAT, RETURN ONLY THE TABLE (no explanation/SQL)
                    formatted_result = '\n### Query Results:\n\n' + header_row + '\n' + separator_row + '\n' + '\n'.join(data_rows)
                    return formatted_result
            except (ValueError, SyntaxError, IndexError, Exception):
                # If parsing fails, just return the raw results in markdown code block
                return '### Query Results:\n\n```\n' + query_result + '\n```'
        else:
            # Just add the result as markdown code block if it doesn't look like a list
            return '### Query Results:\n\n```\n' + query_result + '\n```'
    else:
        # No query result section, return answer as-is
        return answer.strip()


def format_response_as_csv(answer: str) -> str:
    """
    Convert query results to CSV format
    
    Args:
        answer: The raw answer from the agent
        
    Returns:
        CSV formatted string with headers and data
    """
    import csv
    import io
    
    # Extract [Query Result] section if it exists
    result_match = re.search(r'\[Query Result\]\s*\n(.*?)$', answer, re.DOTALL)
    
    if result_match:
        query_result = result_match.group(1).strip()
        
        # Try to parse as Python list of tuples
        if query_result.startswith('[') and query_result.endswith(']'):
            try:
                import ast
                
                # Replace Decimal(...) with just the numeric value for parsing
                sanitized_result = re.sub(r"Decimal\('([^']+)'\)", r"'\1'", query_result)
                result_data = ast.literal_eval(sanitized_result)
                
                if result_data and isinstance(result_data[0], tuple):
                    # Extract column names from SQL (from SQL block, not markdown text)
                    headers = []
                    # First try to find SQL in code block (```sql ... ```)
                    sql_block_match = re.search(r'```sql\s+(.*?)```', answer, re.IGNORECASE | re.DOTALL)
                    sql_text = sql_block_match.group(1) if sql_block_match else answer
                    
                    # For CTEs (WITH ... AS (...)), we need the main SELECT, not the CTE SELECT
                    main_select_match = re.search(r'\)\s+SELECT\s+(.+?)\s+FROM', sql_text, re.IGNORECASE | re.DOTALL)
                    if not main_select_match:
                        main_select_match = re.search(r'SELECT\s+(.+?)\s+FROM', sql_text, re.IGNORECASE | re.DOTALL)
                    
                    if main_select_match:
                        cols_str = main_select_match.group(1)
                        # Remove DISTINCT keyword if present
                        cols_str = re.sub(r'^\s*DISTINCT\s+', '', cols_str, flags=re.IGNORECASE)
                        cols_str = ' '.join(cols_str.split())  # Clean whitespace
                        
                        for col in cols_str.split(','):
                            col = col.strip()
                            # Handle AS aliases (case-insensitive)
                            if ' as ' in col.lower():
                                parts = re.split(r'\s+as\s+', col, flags=re.IGNORECASE)
                                col = parts[-1].strip()
                            # Remove table prefix if present (e.g., h.country -> country)
                            if '.' in col:
                                col = col.split('.')[-1]
                            # Remove any remaining whitespace or special characters
                            col = re.sub(r'[^\w]', '', col)
                            if col:
                                headers.append(col)
                    
                    # Fallback to generic column names if extraction failed
                    if not headers or len(headers) != len(result_data[0]):
                        headers = [f'col{i+1}' for i in range(len(result_data[0]))]
                    
                    # Create CSV
                    output = io.StringIO()
                    writer = csv.writer(output)
                    writer.writerow(headers)
                    for row in result_data:
                        writer.writerow(row)
                    
                    return output.getvalue()
            except (ValueError, SyntaxError, IndexError, Exception) as e:
                # If parsing fails, return error message
                return f"Error converting to CSV: {str(e)}"
        
        # If not a list format, return as single-column CSV
        return f"result\n{query_result}"
    else:
        # No query result section
        return "No query result found"


class QueryRequest(BaseModel):
    """Query request model"""
    question: str
    use_history: bool = True
    format: str = "json"  # 'json', 'table', or 'markdown'
    # W28B-318 (I11): optional PS-96 agentic strategy. None preserves the
    # existing single-shot flow (default 'simple'); 'react'/'codeact'/'rlm'/
    # 'reflexion' opt in to agentic modes. Existing callers omit it.
    agent_strategy: Optional[str] = None


class QueryResponse(BaseModel):
    """Query response model"""
    success: bool
    question: str
    answer: Optional[str] = None
    error: Optional[str] = None
    # W28B-318: surface PS-96 agentic-strategy metadata when a non-simple
    # strategy ran (None on the default simple path — N1 unchanged).
    agent_strategy: Optional[str] = None
    agent_trace: Optional[Dict[str, Any]] = None


class ContextResponse(BaseModel):
    """Context response model"""
    context: str


class StatusResponse(BaseModel):
    """Status response model"""
    status: str
    message: str


class RebuildTableRequest(BaseModel):
    """Request model for rebuilding a single table"""
    force: bool = False


class RebuildTableResponse(BaseModel):
    """Response model for table rebuild operation"""
    success: bool
    table_name: str
    message: str
    context_updated: bool = False
    error: Optional[str] = None


class RebuildAllTablesRequest(BaseModel):
    """Request model for rebuilding all tables"""
    force: bool = False


class RebuildAllTablesResponse(BaseModel):
    """Response model for rebuild all tables operation"""
    success: bool
    message: str
    tables_rebuilt: int = 0
    tables_failed: int = 0
    error: Optional[str] = None


# Covers: FR-10
# Covers: FR-11
# Covers: FR-12
# Covers: FR-13
# Covers: FR-14
# Covers: FR-15
# Covers: FR-16
# Covers: FR-17
# Covers: FR-18
# Covers: FR-19
# Covers: FR-20
# Covers: FR-21
# Covers: FR-22
# Covers: FR-23
# Covers: FR-24
# Covers: FR-25
# Covers: FR-26
# Covers: FR-27
# Covers: FR-34
# Covers: FR-38
# Covers: FR-39
# Covers: FR-40
# Covers: FR-41
# Covers: FR-42
# Covers: FR-43
# Covers: FR-44
# Covers: FR-45
# Covers: FR-46
# Covers: FR-47
# Covers: FR-48
# Covers: FR-49
# Covers: FR-50
# Covers: FR-51
# Covers: FR-80
class APIServer:
    """REST API Server for SQL Agent"""
    
    def __init__(
        self,
        agent: Any,
        config: Dict[str, Any],
        logger: Optional[AppLogger] = None
    ):
        """
        Initialize API Server
        
        Args:
            agent: SQL Agent instance
            config: Server configuration
            logger: Logger instance
        """
        self.agent = agent
        self.config = config
        self.logger = logger or get_logger(__name__)
        self.port = config.get('port', 8083)
        self.api_key = config.get('api_key', '')
        
        # Initialize user management (if database URI is available)
        self.user_db = None
        self.user_manager = None
        self.group_manager = None
        self.api_key_manager = None
        self.profile_manager = None
        self.role_service = None
        try:
            db_uri = config.get('db.server_db_uri') or config.get('db.server_db')
            if db_uri:
                # Convert to full URI if needed
                if db_uri.startswith("sqlite:///"):
                    db_uri = f"sqlite3://{db_uri[len('sqlite:///'):]}"
                elif db_uri.startswith("sqlite://"):
                    db_uri = f"sqlite3://{db_uri[len('sqlite://'):]}"
                elif not db_uri.startswith(("sqlite3://", "mysql://", "postgresql://")):
                    if db_uri.endswith(".db"):
                        db_uri = f"sqlite3://{db_uri}"
                from src.auth import APIKeyManager, GroupManager, PasswordManager, ServiceDatabase, UserManager, bootstrap_idam_credentials
                from src.config.profile_manager import ProfileManager
                self.user_db = ServiceDatabase(db_uri)
                password_manager = PasswordManager(config)
                self.user_manager = UserManager(self.user_db, password_manager)
                self.group_manager = GroupManager(self.user_db)
                self.api_key_manager = APIKeyManager(self.user_db)
                self.profile_manager = ProfileManager(self.user_db)
                bootstrap_idam_credentials(
                    config,
                    self.user_manager,
                    self.group_manager,
                    self.api_key_manager,
                )
                # W28A-876 (Gate 4b): roles CRUD backed by cloud_dog_idam.
                from src.auth.admin_roles import AdminRoleService
                self.role_service = AdminRoleService(user_db=self.user_db, logger=self.logger)
                try:
                    self.role_service.ensure_roles_seed()
                except Exception:
                    self.logger.debug("Role baseline seed deferred", exc_info=True)
                self.logger.info("User management system initialized for API server")
        except Exception as e:
            raise RuntimeError(f"User management initialization failed: {e}") from e
        
        cors_origins = self.config.get("api_server.cors_origins") or []
        if not isinstance(cors_origins, list):
            cors_origins = [str(cors_origins)]

        # Create FastAPI app
        self.app = create_app(
            title="SQL Agent API",
            description="REST API for SQL Agent with natural language queries",
            version="1.0.0",
            api_prefix=str(self.config.get("api_server.base_path", "/v1") or "/v1"),
            enable_request_logging=False,
            cors_origins=cors_origins,
            timeout_seconds=float(self.config.get("api_server.request_timeout", 300)),
        )
        # Platform health via create_health_router().
        _remove_api_kit_health_routes(self.app)
        self.app.include_router(create_health_router(
            application_name="sql-agent-mcp-server",
            version="1.0.0",
        ))

        # Create API key verification dependency
        self.verify_api_key = self._create_verify_api_key_dependency()

        self._setup_routes()

        # W28A-876: mount the canonical SHARED cloud_dog_idam idam_v1_router (resource-registry +
        # rbac-bindings) at both no-prefix and api base so the RBAC page resolves regardless of
        # the api-kit base-path style. ONE estate-wide implementation.
        try:
            from cloud_dog_idam.api.fastapi.router import (
                idam_v1_router as _idam_v1_router,
                set_idam_v1_engine as _set_idam_v1_engine,
            )

            try:
                _eng = getattr(self, "engine", None)
                if _eng is None:
                    _eng = getattr(getattr(self, "user_manager", None), "engine", None)
                _set_idam_v1_engine(_eng)
            except Exception:
                pass
            _idam_bp = str(self.config.get("api_server.base_path", "/v1") or "/v1")
            self.app.include_router(_idam_v1_router, include_in_schema=False)
            if _idam_bp:
                self.app.include_router(_idam_v1_router, prefix=_idam_bp, include_in_schema=False)
        except Exception:
            pass

    def _create_verify_api_key_dependency(self):
        """Create a dependency function for API key verification"""
        async def _auth_dependency(request: Request) -> bool:
            x_api_key = request.headers.get("x-api-key", "") or request.headers.get("X-API-Key", "")
            if not x_api_key:
                raise HTTPException(status_code=401, detail="Missing credentials")
            if not self.api_key_manager:
                raise HTTPException(status_code=503, detail="IDAM API-key manager unavailable")
            try:
                api_key = self.api_key_manager.verify_api_key(x_api_key)
                if api_key is None:
                    raise HTTPException(status_code=401, detail="Invalid API key")
                user = self.user_manager.get_user_by_id(api_key.user_id) if self.user_manager else None
                if user and not user.is_valid():
                    self.logger.info(f"Rejected API key for disabled/invalid user {user.username}")
                    raise HTTPException(status_code=401, detail="Invalid API key owner")
                effective_user = user
                effective_api_key = api_key
                if str(request.headers.get("x-request-source", "")).strip().lower() == "webui":
                    forwarded_username = str(request.headers.get("x-request-user", "")).strip()
                    if forwarded_username:
                        if not self.user_manager:
                            raise HTTPException(status_code=503, detail="IDAM user manager unavailable")
                        forwarded_user = self.user_manager.get_user_by_username(forwarded_username)
                        if forwarded_user is None or not forwarded_user.is_valid():
                            raise HTTPException(status_code=401, detail="Invalid forwarded user")
                        effective_user = forwarded_user
                        effective_api_key = None
                        request.state.service_api_key = api_key
                        request.state.service_user = user

                request.state.user = effective_user
                request.state.api_key = effective_api_key
                request.state.user_id = getattr(effective_user, "id", None)
                request.state.tenant_id = None
                request.state.roles = ["admin"] if bool(getattr(effective_user, "is_system_admin", False)) else []
                return True
            except HTTPException:
                raise
            except Exception as e:
                self.logger.debug(f"API key verification error: {e}")
                raise HTTPException(status_code=401, detail="Invalid API key") from e

        return _auth_dependency
    
    def _log_api_access(self, api_key_id: Optional[int], user_id: Optional[int], access_type: str, request: Optional[Request]):
        """
        Log API access for audit trail
        
        Args:
            api_key_id: API key ID (if using API key auth)
            user_id: User ID (if using user auth)
            access_type: Type of access ('api_key', 'service', 'session')
            request: FastAPI Request object for metadata
        """
        if not self.user_db or not request:
            return
        
        try:
            from datetime import datetime

            from src.auth.storage_models import AccessLogRecord

            client_ip = request.client.host if request.client else 'unknown'
            user_agent = request.headers.get('user-agent', 'unknown')
            endpoint = str(request.url.path)
            method = request.method

            username = None
            if user_id and self.user_manager:
                user = self.user_manager.get_user_by_id(user_id)
                if user:
                    username = user.username

            with self.user_db.session() as session:
                session.add(
                    AccessLogRecord(
                        user_id=user_id,
                        api_key_id=api_key_id,
                        username=username,
                        access_type=access_type,
                        ip_address=client_ip,
                        user_agent=user_agent,
                        endpoint=endpoint,
                        method=method,
                        status_code=200,
                        created_at=datetime.now(),
                    )
                )
        except Exception as e:
            self.logger.warning(f"Error logging API access: {e}")

    @staticmethod
    def _parse_datetime(value: Any) -> Optional[datetime]:
        if value in (None, ""):
            return None
        if isinstance(value, datetime):
            return value
        text = str(value).strip()
        if not text:
            return None
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
        return parsed

    @staticmethod
    def _profile_to_dict(profile, *, include_secrets: bool = False) -> dict[str, Any]:
        if hasattr(profile, "to_dict"):
            return profile.to_dict(include_secrets=include_secrets)
        return dict(profile or {})
    
    def _setup_routes(self):
        """Setup API routes"""

        @self.app.get("/")
        async def root():
            """Root endpoint"""
            return {
                "name": "SQL Agent API",
                "version": "1.0.0",
                "status": "running"
            }

        @self.app.get("/api-docs", include_in_schema=False)
        @self.app.get("/-docs", include_in_schema=False)
        async def docs_alias() -> RedirectResponse:
            """Preserve ingress-rewritten docs probes without changing auth behavior."""
            return RedirectResponse(url="/docs", status_code=307)

        # Health endpoints provided by create_health_router() above.

        async def _require_admin_api(http_request: Request, _: bool = Depends(self.verify_api_key)) -> bool:
            from src.auth.permissions import has_permission

            user = getattr(http_request.state, "user", None)
            api_key = getattr(http_request.state, "api_key", None)
            if not has_permission(user, api_key, Permission.SYSTEM_ADMIN):
                raise HTTPException(status_code=403, detail="Admin access required")
            return True

        def _require_idam_managers() -> None:
            if not (self.user_manager and self.group_manager and self.api_key_manager):
                raise HTTPException(status_code=503, detail="IDAM managers unavailable")

        def _api_key_payload(api_key, *, include_plain: bool = False) -> dict[str, Any]:
            return api_key.to_dict(include_plain=include_plain) if api_key else {}

        def _user_payload(user) -> dict[str, Any]:
            return user.to_dict() if user else {}

        def _group_payload(group) -> dict[str, Any]:
            if not group:
                return {}
            payload = group.to_dict()
            if self.group_manager and getattr(group, "id", None) is not None:
                try:
                    members, admins = self.group_manager.get_group_members(int(group.id))
                    payload["members"] = [_user_payload(member) for member in members]
                    payload["admin_members"] = [_user_payload(member) for member in admins]
                    payload["member_count"] = len(members)
                except Exception:
                    self.logger.debug("Failed to serialize group members", exc_info=True)
            return payload

        @self.app.get("/admin/users")
        async def admin_list_users(include_disabled: bool = False, _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            users = [_user_payload(user) for user in self.user_manager.list_users(include_disabled=include_disabled)]
            return {"success": True, "users": users, "data": {"users": users}}

        @self.app.post("/admin/users")
        async def admin_create_user(request: Dict[str, Any], _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            user = self.user_manager.create_user(
                username=str(request.get("username") or "").strip(),
                name=str(request.get("name") or request.get("username") or "").strip(),
                email=str(request.get("email") or "").strip(),
                password=request.get("password"),
                is_system_user=bool(request.get("is_system_user", False)),
                is_system_admin=bool(request.get("is_system_admin", False)),
                groups=list(request.get("groups") or []),
                group_admins=list(request.get("group_admins") or []),
                valid_until=self._parse_datetime(request.get("valid_until")),
                enforce_password_policy=bool(request.get("enforce_password_policy", True)),
            )
            return {"success": True, "user": _user_payload(user)}

        @self.app.get("/admin/users/{user_id}")
        async def admin_get_user(user_id: int, _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            user = self.user_manager.get_user_by_id(user_id)
            if user is None:
                raise HTTPException(status_code=404, detail="User not found")
            return {"success": True, "user": _user_payload(user)}

        @self.app.put("/admin/users/{user_id}")
        async def admin_update_user(user_id: int, request: Dict[str, Any], _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            user = self.user_manager.get_user_by_id(user_id)
            if user is None:
                raise HTTPException(status_code=404, detail="User not found")
            for attr in ("name", "email"):
                if attr in request:
                    setattr(user, attr, str(request.get(attr) or ""))
            if "is_system_admin" in request:
                user.is_system_admin = bool(request.get("is_system_admin"))
            if "disabled" in request:
                user.disabled = bool(request.get("disabled"))
            if "force_password_renewal" in request:
                user.force_password_renewal = bool(request.get("force_password_renewal"))
            if "valid_until" in request:
                user.valid_until = self._parse_datetime(request.get("valid_until"))
            updated = self.user_manager.update_user(user)
            if "groups" in request:
                group_names = [str(item) for item in (request.get("groups") or []) if str(item).strip()]
                group_ids = []
                for group_name in group_names or ["default"]:
                    group = self.group_manager.get_group_by_name(group_name)
                    if group is None:
                        group = self.group_manager.create_group(group_name, description=f"Managed group {group_name}")
                    group_ids.append(int(group.id))
                current_groups, _ = self.group_manager.get_user_groups(int(user_id))
                current_group_ids = {int(group.id) for group in current_groups if group.id is not None}
                for current_group_id in sorted(current_group_ids - set(group_ids)):
                    self.group_manager.remove_user_from_group(int(user_id), int(current_group_id))
                for group_id in group_ids:
                    self.group_manager.add_user_to_group(int(user_id), int(group_id), is_admin=False)
                updated = self.user_manager.get_user_by_id(int(user_id))
            return {"success": True, "user": _user_payload(updated)}

        @self.app.delete("/admin/users/{user_id}")
        async def admin_delete_user(user_id: int, _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            deleted = self.user_manager.delete_user(user_id)
            if not deleted:
                raise HTTPException(status_code=404, detail="User not found")
            return {"success": True, "deleted": True}

        @self.app.post("/admin/users/{user_id}/disable")
        async def admin_disable_user(user_id: int, _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            if not self.user_manager.disable_user(user_id):
                raise HTTPException(status_code=404, detail="User not found")
            return {"success": True, "user": _user_payload(self.user_manager.get_user_by_id(user_id))}

        @self.app.post("/admin/users/{user_id}/enable")
        async def admin_enable_user(user_id: int, _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            if not self.user_manager.enable_user(user_id):
                raise HTTPException(status_code=404, detail="User not found")
            return {"success": True, "user": _user_payload(self.user_manager.get_user_by_id(user_id))}

        @self.app.get("/admin/users/{user_id}/api-keys")
        async def admin_user_api_keys(user_id: int, _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            keys = [_api_key_payload(api_key) for api_key in self.api_key_manager.get_user_api_keys(user_id)]
            return {"success": True, "api_keys": keys, "data": {"api_keys": keys}}

        @self.app.post("/admin/users/{user_id}/api-keys")
        async def admin_create_user_api_key(user_id: int, request: Dict[str, Any], _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            api_key = self.api_key_manager.create_api_key(
                user_id,
                name=request.get("name"),
                groups=list(request.get("groups") or []),
                expires_at=self._parse_datetime(request.get("expires_at")),
            )
            payload = _api_key_payload(api_key, include_plain=True)
            return {"success": True, "api_key": payload}

        @self.app.get("/admin/groups")
        async def admin_list_groups(_admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            groups = [_group_payload(group) for group in self.group_manager.list_groups()]
            return {"success": True, "groups": groups, "data": {"groups": groups}}

        @self.app.post("/admin/groups")
        async def admin_create_group(request: Dict[str, Any], _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            group = self.group_manager.create_group(
                str(request.get("name") or "").strip(),
                description=request.get("description"),
                is_default=bool(request.get("is_default", False)),
            )
            member_ids = request.get("member_user_ids")
            if member_ids is None:
                member_ids = request.get("user_ids")
            if member_ids is not None or "admin_user_ids" in request:
                self.group_manager.sync_group_members(
                    int(group.id),
                    list(member_ids or []),
                    admin_user_ids=list(request.get("admin_user_ids") or []),
                )
                group = self.group_manager.get_group_by_id(int(group.id))
            return {"success": True, "group": _group_payload(group)}

        @self.app.get("/admin/groups/{group_id}")
        async def admin_get_group(group_id: int, _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            group = self.group_manager.get_group_by_id(group_id)
            if group is None:
                raise HTTPException(status_code=404, detail="Group not found")
            return {"success": True, "group": _group_payload(group)}

        @self.app.put("/admin/groups/{group_id}")
        async def admin_update_group(group_id: int, request: Dict[str, Any], _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            group = self.group_manager.update_group(
                group_id,
                name=request.get("name"),
                description=request.get("description"),
                is_default=request.get("is_default") if "is_default" in request else None,
            )
            if group is None:
                raise HTTPException(status_code=404, detail="Group not found")
            member_ids = request.get("member_user_ids")
            if member_ids is None:
                member_ids = request.get("user_ids")
            if member_ids is not None or "admin_user_ids" in request:
                self.group_manager.sync_group_members(
                    group_id,
                    list(member_ids or []),
                    admin_user_ids=list(request.get("admin_user_ids") or []),
                )
            return {"success": True, "group": _group_payload(self.group_manager.get_group_by_id(group_id))}

        @self.app.delete("/admin/groups/{group_id}")
        async def admin_delete_group(group_id: int, _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            try:
                deleted = self.group_manager.delete_group(group_id)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            if not deleted:
                raise HTTPException(status_code=404, detail="Group not found")
            return {"success": True, "deleted": True}

        def _require_role_service():
            if not self.role_service:
                raise HTTPException(status_code=503, detail="Role service unavailable")
            return self.role_service

        def _role_http_error(exc) -> HTTPException:
            from src.auth.admin_roles import AdminRoleError
            if isinstance(exc, AdminRoleError):
                return HTTPException(status_code=exc.status, detail=str(exc))
            return HTTPException(status_code=400, detail=str(exc))

        @self.app.get("/admin/roles")
        async def admin_list_roles(_admin: bool = Depends(_require_admin_api)):
            service = _require_role_service()
            roles = service.list_roles()
            return {"success": True, "roles": roles, "data": {"roles": roles}}

        @self.app.get("/admin/permissions")
        async def admin_list_permissions(_admin: bool = Depends(_require_admin_api)):
            permission_values = {permission.value for permission in Permission}
            for grants in FLAT_ROLE_PERMISSIONS.values():
                permission_values.update(str(grant) for grant in grants)
            permissions = sorted(permission_values)
            return {"success": True, "permissions": permissions, "data": {"permissions": permissions}}

        @self.app.post("/admin/roles")
        async def admin_create_role(request: Dict[str, Any], _admin: bool = Depends(_require_admin_api)):
            service = _require_role_service()
            from src.auth.admin_roles import AdminRoleError
            try:
                role = service.create_role(
                    name=str(request.get("name") or ""),
                    description=str(request.get("description") or ""),
                    permissions=request.get("permissions") or [],
                )
            except AdminRoleError as exc:
                raise _role_http_error(exc) from exc
            return {"success": True, "role": role}

        @self.app.get("/admin/roles/{role_id}")
        async def admin_get_role(role_id: str, _admin: bool = Depends(_require_admin_api)):
            service = _require_role_service()
            from src.auth.admin_roles import AdminRoleError
            try:
                role = service.get_role(role_id)
            except AdminRoleError as exc:
                raise _role_http_error(exc) from exc
            return {"success": True, "role": role}

        @self.app.put("/admin/roles/{role_id}")
        async def admin_update_role(role_id: str, request: Dict[str, Any], _admin: bool = Depends(_require_admin_api)):
            service = _require_role_service()
            from src.auth.admin_roles import AdminRoleError
            try:
                role = service.update_role(role_id, data=request)
            except AdminRoleError as exc:
                raise _role_http_error(exc) from exc
            return {"success": True, "role": role}

        @self.app.patch("/admin/roles/{role_id}")
        async def admin_patch_role(role_id: str, request: Dict[str, Any], _admin: bool = Depends(_require_admin_api)):
            service = _require_role_service()
            from src.auth.admin_roles import AdminRoleError
            try:
                role = service.update_role(role_id, data=request)
            except AdminRoleError as exc:
                raise _role_http_error(exc) from exc
            return {"success": True, "role": role}

        @self.app.delete("/admin/roles/{role_id}")
        async def admin_delete_role(role_id: str, _admin: bool = Depends(_require_admin_api)):
            service = _require_role_service()
            from src.auth.admin_roles import AdminRoleError
            try:
                result = service.delete_role(role_id)
            except AdminRoleError as exc:
                raise _role_http_error(exc) from exc
            return {"success": True, "result": result}

        @self.app.get("/admin/api-keys")
        async def admin_list_api_keys(include_disabled: bool = True, _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            keys = [_api_key_payload(api_key) for api_key in self.api_key_manager.list_api_keys(include_disabled=include_disabled)]
            return {"success": True, "api_keys": keys, "data": {"api_keys": keys}}

        @self.app.post("/admin/api-keys")
        async def admin_create_api_key(request: Dict[str, Any], _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            api_key = self.api_key_manager.create_api_key(
                int(request.get("user_id") or 0),
                name=request.get("name"),
                groups=list(request.get("groups") or []),
                expires_at=self._parse_datetime(request.get("expires_at")),
            )
            return {"success": True, "api_key": _api_key_payload(api_key, include_plain=True)}

        @self.app.post("/admin/api-keys/{api_key_id}/rotate")
        async def admin_rotate_api_key(api_key_id: int, request: Optional[Dict[str, Any]] = None, _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            request = request or {}
            rotated = self.api_key_manager.rotate_api_key(
                api_key_id,
                name=request.get("name"),
                expires_at=self._parse_datetime(request.get("expires_at")),
            )
            if rotated is None:
                raise HTTPException(status_code=404, detail="API key not found")
            return {"success": True, "api_key": _api_key_payload(rotated, include_plain=True), "rotated_from": api_key_id}

        @self.app.post("/admin/api-keys/{api_key_id}/revoke")
        async def admin_revoke_api_key(api_key_id: int, _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            if not self.api_key_manager.revoke_api_key(api_key_id):
                raise HTTPException(status_code=404, detail="API key not found")
            return {"success": True, "api_key": _api_key_payload(self.api_key_manager.get_api_key_by_id(api_key_id))}

        @self.app.post("/admin/api-keys/{api_key_id}/expire")
        async def admin_expire_api_key(api_key_id: int, _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            api_key = self.api_key_manager.expire_api_key(api_key_id)
            if api_key is None:
                raise HTTPException(status_code=404, detail="API key not found")
            return {"success": True, "api_key": _api_key_payload(api_key)}

        @self.app.get("/admin/api-keys/{api_key_id}")
        async def admin_get_api_key(api_key_id: int, _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            api_key = self.api_key_manager.get_api_key_by_id(api_key_id)
            if api_key is None:
                raise HTTPException(status_code=404, detail="API key not found")
            return {"success": True, "api_key": _api_key_payload(api_key)}

        @self.app.put("/admin/api-keys/{api_key_id}")
        async def admin_update_api_key(api_key_id: int, request: Dict[str, Any], _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            api_key = self.api_key_manager.update_api_key(
                api_key_id,
                name=request.get("name") if "name" in request else None,
                disabled=request.get("disabled") if "disabled" in request else None,
                expires_at=self._parse_datetime(request.get("expires_at")) if "expires_at" in request else None,
                groups=list(request.get("groups")) if "groups" in request and request.get("groups") is not None else None,
            )
            if api_key is None:
                raise HTTPException(status_code=404, detail="API key not found")
            return {"success": True, "api_key": _api_key_payload(api_key)}

        @self.app.delete("/admin/api-keys/{api_key_id}")
        async def admin_delete_api_key(api_key_id: int, _admin: bool = Depends(_require_admin_api)):
            _require_idam_managers()
            if not self.api_key_manager.delete_api_key(api_key_id):
                raise HTTPException(status_code=404, detail="API key not found")
            return {"success": True, "deleted": True}

        @self.app.get("/admin/profiles")
        async def admin_list_profiles(_admin: bool = Depends(_require_admin_api)):
            if not self.profile_manager:
                raise HTTPException(status_code=503, detail="Profile manager unavailable")
            profiles = [self._profile_to_dict(profile) for profile in self.profile_manager.list_profiles()]
            return {"success": True, "profiles": profiles, "data": {"profiles": profiles}}

        @self.app.post("/admin/profiles")
        async def admin_create_profile(request: Dict[str, Any], _admin: bool = Depends(_require_admin_api)):
            if not self.profile_manager:
                raise HTTPException(status_code=503, detail="Profile manager unavailable")
            profile = self.profile_manager.create_profile(request)
            return {"success": True, "profile": self._profile_to_dict(profile, include_secrets=True)}

        @self.app.get("/admin/profiles/{profile_id}")
        async def admin_get_profile(profile_id: int, _admin: bool = Depends(_require_admin_api)):
            if not self.profile_manager:
                raise HTTPException(status_code=503, detail="Profile manager unavailable")
            profile = self.profile_manager.get_profile(profile_id)
            if profile is None:
                raise HTTPException(status_code=404, detail="Profile not found")
            return {"success": True, "profile": self._profile_to_dict(profile, include_secrets=True)}

        @self.app.put("/admin/profiles/{profile_id}")
        async def admin_update_profile(profile_id: int, request: Dict[str, Any], _admin: bool = Depends(_require_admin_api)):
            if not self.profile_manager:
                raise HTTPException(status_code=503, detail="Profile manager unavailable")
            profile = self.profile_manager.update_profile(profile_id, request)
            if profile is None:
                raise HTTPException(status_code=404, detail="Profile not found")
            return {"success": True, "profile": self._profile_to_dict(profile, include_secrets=True)}

        @self.app.delete("/admin/profiles/{profile_id}")
        async def admin_delete_profile(profile_id: int, _admin: bool = Depends(_require_admin_api)):
            if not self.profile_manager:
                raise HTTPException(status_code=503, detail="Profile manager unavailable")
            if not self.profile_manager.delete_profile(profile_id):
                raise HTTPException(status_code=404, detail="Profile not found")
            return {"success": True, "deleted": True}

        # A2A agent card + task submission (W28A-563)
        _card = {
            "name": "sql-agent",
            "description": "SQL Agent MCP Server — natural language database queries",
            "url": "",
            "version": "1.0.0",
            "capabilities": {"streaming": False, "pushNotifications": False},
            "skills": [
                {"id": "query_database", "name": "Query Database", "description": "Execute natural language database queries"},
                {"id": "list_tables", "name": "List Tables", "description": "List available database tables"},
                {"id": "get_context", "name": "Get Context", "description": "Retrieve database schema context"},
            ],
        }

        @self.app.get("/.well-known/agent.json")
        async def agent_card(_: bool = Depends(self.verify_api_key)):
            from fastapi.responses import JSONResponse
            return JSONResponse(_card)

        @self.app.post("/a2a/tasks")
        @self.app.post("/tasks")
        @require_permission(Permission.JOB_DISPATCH)
        async def a2a_tasks(request: Request, _: bool = Depends(self.verify_api_key)):
            from fastapi.responses import JSONResponse
            body = await request.json()
            task_id = body.get("id", "auto")
            skill_id = body.get("skill_id", "health")
            if skill_id == "health":
                return JSONResponse({"id": task_id, "status": "completed", "output": {"type": "text", "text": "sql-agent is healthy"}})
            return JSONResponse({"id": task_id, "status": "completed", "output": {"type": "text", "text": f"Skill '{skill_id}' acknowledged"}})

        @self.app.post("/query", response_model=QueryResponse)
        @require_permission(Permission.QUERY_EXECUTE)
        async def query(
            request: QueryRequest,
            http_request: Request,
            _: bool = Depends(self.verify_api_key)
        ):
            """
            Query the database using natural language
            
            Args:
                request: Query request with question, options, and format
                http_request: HTTP request (for user/API key access)
            
            Returns:
                Query response with answer or error (formatted based on request)
            """
            try:
                # Get user/API key from request state (set by verify_api_key)
                user = getattr(http_request.state, 'user', None)
                api_key = getattr(http_request.state, 'api_key', None)
                
                # Filter context if user management is enabled (Phase 3)
                if user or api_key:
                    from src.auth.context_filter import ContextFilter
                    context_filter = ContextFilter(user, api_key)
                    # Filter agent's context before query
                    if self.agent.context:
                        filtered_context = context_filter.filter_context(self.agent.context)
                        # Temporarily replace agent's context for this query
                        original_context = self.agent.context
                        original_summary = self.agent.context_summary
                        try:
                            self.agent.context = filtered_context
                            self.agent.context_summary = self.agent._build_context_summary()
                            result = self.agent.query(request.question, request.use_history, agent_strategy=request.agent_strategy)
                        finally:
                            # Restore original context
                            self.agent.context = original_context
                            self.agent.context_summary = original_summary
                    else:
                        result = self.agent.query(request.question, request.use_history, agent_strategy=request.agent_strategy)
                else:
                    result = self.agent.query(request.question, request.use_history, agent_strategy=request.agent_strategy)
                
                # Format response based on request format
                if request.format == "table":
                    result['answer'] = format_response_as_table(result.get('answer', ''))
                elif request.format == "markdown":
                    result['answer'] = format_response_as_markdown(result.get('answer', ''))
                # else: 'json' format - return as is
                
                return QueryResponse(**result)
            except Exception as e:
                self.logger.error(f"Error in query endpoint: {e}")
                raise InternalError()
        
        @self.app.get("/context")
        @require_permission(Permission.CONTEXT_VIEW)
        async def get_context(http_request: Request, _: bool = Depends(self.verify_api_key)):
            """
            Get database context information
            
            Returns:
                Context information as JSON
            """
            try:
                from src.context.context_store import get_default_store

                # CRITICAL: Use in-memory context; disk reads only via ContextStore
                try:
                    store = get_default_store()
                    latest_context = store.get_context()
                except RuntimeError:
                    latest_context = None
                if latest_context:
                    self.agent.context = latest_context
                    agent_context = latest_context
                else:
                    agent_context = self.agent.context if self.agent.context else {}
                
                # Filter context based on user/API key groups
                user = getattr(http_request.state, 'user', None)
                api_key = getattr(http_request.state, 'api_key', None)
                if user or api_key:
                    from src.auth.context_filter import ContextFilter
                    context_filter = ContextFilter(user, api_key)
                    agent_context = context_filter.filter_context(agent_context)
                
                return agent_context
            except Exception as e:
                self.logger.error(f"Error in context endpoint: {e}")
                import traceback
                self.logger.error(traceback.format_exc())
                raise InternalError()
        
        @self.app.get("/context/metadata")
        async def get_context_metadata(http_request: Request, _: bool = Depends(self.verify_api_key)):
            """
            Get context metadata including creation time (filtered by user groups)
            
            Returns:
                Context metadata, filtered based on user's groups
            """
            try:
                context = self.agent.context
                
                # Filter context based on user/API key groups
                user = getattr(http_request.state, 'user', None)
                api_key = getattr(http_request.state, 'api_key', None)
                if user or api_key:
                    from src.auth.context_filter import ContextFilter
                    context_filter = ContextFilter(user, api_key)
                    context = context_filter.filter_context(context)
                
                return {
                    "timestamp": context.get('timestamp'),
                    "database_dialect": context.get('database_dialect'),
                    "table_count": context.get('table_count'),
                    "metadata_text": context.get('metadata_text'),
                    "tables": list(context.get('tables', {}).keys()) if isinstance(context.get('tables'), dict) else [t.get('name', '') for t in context.get('tables', [])],
                    "common_columns_count": len(context.get('common_columns', {}))
                }
            except Exception as e:
                self.logger.error(f"Error in context metadata endpoint: {e}")
                raise InternalError()
        
        @self.app.get("/context/validate")
        async def validate_full_context(http_request: Request, _: bool = Depends(self.verify_api_key)):
            """
            Validate full context including all tables, keywords, and structure
            
            Returns:
                Comprehensive validation results with errors, warnings, and test summary
            """
            try:
                from src.context.context_store import get_default_store
                from src.validation.context_validator import ContextValidator

                # CRITICAL: Use in-memory context (no direct disk reads here)
                store = get_default_store()
                context = store.get_context()
                if not context:
                    raise HTTPException(status_code=404, detail="Context not available - rebuild required")
                
                # Run comprehensive validation
                validator = ContextValidator(config=self.config, logger=self.logger)
                validation_result = validator.validate_full_context(context)
                
                return validation_result
                
            except Exception as e:
                self.logger.error(f"Error in full context validation: {e}")
                raise InternalError()
        
        @self.app.get("/context/validate/database")
        async def validate_database_context(http_request: Request, _: bool = Depends(self.verify_api_key)):
            """
            Validate database-level context information
            
            Returns:
                Database validation results including dialect, connection info
            """
            try:
                from src.context.context_store import get_default_store
                from src.validation.context_validator import ContextValidator

                store = get_default_store()
                context = store.get_context()
                if not context:
                    raise HTTPException(status_code=404, detail="Context not available - rebuild required")
                
                # Run database validation
                validator = ContextValidator(logger=self.logger)
                validation_result = validator.validate_database(context)
                
                return validation_result
                
            except Exception as e:
                self.logger.error(f"Error in database validation: {e}")
                raise InternalError()
        
        @self.app.get("/context/validate/keywords")
        async def validate_keywords(http_request: Request, _: bool = Depends(self.verify_api_key)):
            """
            Validate keywords across all tables
            
            Returns:
                Keyword validation results including ambiguities, duplicates, quality issues
            """
            try:
                from src.context.context_store import get_default_store
                from src.validation.context_validator import ContextValidator

                store = get_default_store()
                context = store.get_context()
                if not context:
                    raise HTTPException(status_code=404, detail="Context not available - rebuild required")
                
                # Run keyword validation
                validator = ContextValidator(logger=self.logger)
                validation_result = validator.validate_keywords(context)
                
                return validation_result
                
            except Exception as e:
                self.logger.error(f"Error in keyword validation: {e}")
                raise InternalError()
        
        @self.app.get("/context/validate/system_context")
        async def validate_system_context(http_request: Request, _: bool = Depends(self.verify_api_key)):
            """
            Validate system context generation and structure
            
            Returns:
                System context validation results
            """
            try:
                from src.context.context_store import get_default_store
                from src.validation.context_validator import ContextValidator

                store = get_default_store()
                context = store.get_context()
                if not context:
                    raise HTTPException(status_code=404, detail="Context not available - rebuild required")
                
                # Run system context validation
                validator = ContextValidator(logger=self.logger)
                validation_result = validator.validate_system_context(context)
                
                return validation_result
                
            except Exception as e:
                self.logger.error(f"Error in system context validation: {e}")
                raise InternalError()
        
        @self.app.get("/context/validate/semantic")
        async def validate_semantic_interpretation(http_request: Request, _: bool = Depends(self.verify_api_key)):
            """
            Validate semantic interpretation and description quality
            
            Returns:
                Semantic validation results
            """
            try:
                from src.context.context_store import get_default_store
                from src.validation.context_validator import ContextValidator

                store = get_default_store()
                context = store.get_context()
                if not context:
                    raise HTTPException(status_code=404, detail="Context not available - rebuild required")
                
                # Run semantic validation
                validator = ContextValidator(logger=self.logger)
                validation_result = validator.validate_semantic(context)
                
                return validation_result
                
            except Exception as e:
                self.logger.error(f"Error in semantic validation: {e}")
                raise InternalError()
        
        @self.app.get("/context/validate/{table_name}/{field_name}")
        async def validate_field(table_name: str, field_name: str, http_request: Request, _: bool = Depends(self.verify_api_key)):
            """
            Validate specific field in a table
            
            Returns:
                Field-specific validation results
            """
            try:
                from src.context.context_store import get_default_store
                from src.validation.context_validator import ContextValidator

                store = get_default_store()
                context = store.get_context()
                if not context:
                    raise HTTPException(status_code=404, detail="Context not available - rebuild required")
                
                # Run field validation
                validator = ContextValidator(logger=self.logger)
                validation_result = validator.validate_field(context, table_name, field_name)
                
                return validation_result
                
            except Exception as e:
                self.logger.error(f"Error in field validation for {table_name}.{field_name}: {e}")
                raise InternalError()
        @self.app.get("/context/validate/{table_name}")
        async def validate_table(table_name: str, http_request: Request, _: bool = Depends(self.verify_api_key)):
            """
            Validate specific table
            
            Returns:
                Table-specific validation results
            """
            try:
                from src.context.context_store import get_default_store
                from src.validation.context_validator import ContextValidator

                store = get_default_store()
                context = store.get_context()
                if not context:
                    raise HTTPException(status_code=404, detail="Context not available - rebuild required")
                
                # Run table validation
                validator = ContextValidator(logger=self.logger)
                validation_result = validator.validate_table(context, table_name)
                
                return validation_result
                
            except Exception as e:
                self.logger.error(f"Error in table validation for {table_name}: {e}")
                raise InternalError()
        
        @self.app.get("/context/full")
        async def get_full_context(http_request: Request, _: bool = Depends(self.verify_api_key)):
            """
            Get full context data structure (filtered by user groups)
            
            Returns:
                Complete context dictionary, filtered based on user's groups
            """
            try:
                from src.context.context_store import get_default_store

                # CRITICAL: Use in-memory context; disk reads only via ContextStore
                store = get_default_store()
                latest_context = store.get_context() or {}

                # Keep agent context consistent
                if latest_context:
                    self.agent.context = latest_context
                    agent_context = latest_context
                else:
                    agent_context = {}
                
                # Filter fallback context too
                user = getattr(http_request.state, 'user', None)
                api_key = getattr(http_request.state, 'api_key', None)
                if user or api_key:
                    from src.auth.context_filter import ContextFilter
                    context_filter = ContextFilter(user, api_key)
                    agent_context = context_filter.filter_context(agent_context)
                
                return agent_context
            except Exception as e:
                self.logger.error(f"Error in full context endpoint: {e}")
                raise InternalError()

        @self.app.get("/context/system_summary")
        async def get_system_context_summary(http_request: Request, _: bool = Depends(self.verify_api_key)):
            """
            Get system context summary text from memory.

            Returns:
                JSON payload with the summary text and length.
            """
            try:
                from src.context.context_store import get_default_store
                store = get_default_store()
                summary_text = store.get_system_context_text() or ""
                if not summary_text:
                    raise HTTPException(status_code=404, detail="System context summary not available")
                return {
                    "text": summary_text,
                    "length": len(summary_text)
                }
            except HTTPException:
                raise
            except Exception as e:
                self.logger.error(f"Error in system context summary endpoint: {e}")
                raise InternalError()
        
        @self.app.get("/context/raw")
        async def get_context_raw(http_request: Request, _: bool = Depends(self.verify_api_key)):
            """
            Get raw context data directly from memory (filtered by user groups).
            This endpoint provides access even during build/preparation.
            
            Returns:
                Raw context data as JSON, filtered based on user's groups
            """
            try:
                from src.context.context_store import get_default_store

                # Prefer in-memory (raw == unformatted, not disk)
                store = get_default_store()
                raw_context = store.get_context()
                if raw_context:
                    
                    # Filter context based on user/API key groups
                    user = getattr(http_request.state, 'user', None)
                    api_key = getattr(http_request.state, 'api_key', None)
                    if user or api_key:
                        from src.auth.context_filter import ContextFilter
                        context_filter = ContextFilter(user, api_key)
                        raw_context = context_filter.filter_context(raw_context)
                    
                    return raw_context
                else:
                    return {
                        "error": "Context data not available",
                        "exists": False
                    }
            except Exception as e:
                self.logger.error(f"Error reading raw context: {e}")
                raise InternalError()
        
        @self.app.get("/lessons")
        async def get_lessons(http_request: Request, _: bool = Depends(self.verify_api_key)):
            """
            Get query lessons knowledge base (Task 1.22)
            
            Returns:
                Complete lessons.json data or 404 if not exists
            """
            # Config-driven cache location (NO hardcoded paths)
            cache_dir = self.config.get("learning.cache_dir") or self.config.get("app.cachefolder")
            if not cache_dir:
                raise HTTPException(status_code=500, detail="Learning cache directory not configured (learning.cache_dir/app.cachefolder)")

            lessons_file = resolve_path("lessons.json", base=str(cache_dir))
            
            if not exists(lessons_file):
                raise HTTPException(status_code=404, detail="Lessons file not found. Learning may be disabled or no queries have been processed yet.")
            
            try:
                return read_json(lessons_file)
            except Exception as e:
                self.logger.error(f"Error reading lessons file: {e}")
                raise InternalError(message="Error reading lessons")
        
        @self.app.post("/context/rebuild/{table_name}", response_model=RebuildTableResponse)
        async def rebuild_table(
            table_name: str,
            request: RebuildTableRequest,
            http_request: Request,
            _: bool = Depends(self.verify_api_key)
        ):
            """
            Rebuild context for a single table
            
            Args:
                table_name: Name of the table to rebuild
                request: Rebuild options (force flag)
            
            Returns:
                Rebuild status and updated context information
            """
            try:
                self.logger.info(f"API request to rebuild table: {table_name} (force={request.force})")
                
                # Get context builder from agent
                if not hasattr(self.agent, 'context_builder'):
                    return RebuildTableResponse(
                        success=False,
                        table_name=table_name,
                        message="Context builder not available",
                        error="Agent does not have context_builder attribute"
                    )
                
                context_builder = self.agent.context_builder
                
                # Rebuild the table
                updated_context = context_builder.rebuild_single_table(table_name)
                
                if updated_context:
                    # Reload context into agent
                    self.agent.context = updated_context
                    
                    # Update global context variable
                    import sys
                    start_module = sys.modules.get('start_api_server')
                    if start_module:
                        start_module.context = updated_context
                    
                    return RebuildTableResponse(
                        success=True,
                        table_name=table_name,
                        message=f"Table '{table_name}' rebuilt successfully",
                        context_updated=True
                    )
                else:
                    return RebuildTableResponse(
                        success=False,
                        table_name=table_name,
                        message=f"Failed to rebuild table '{table_name}'",
                        error="rebuild_single_table returned None"
                    )
                    
            except Exception as e:
                self.logger.error(f"Error rebuilding table {table_name}: {e}")
                import traceback
                self.logger.error(traceback.format_exc())
                return RebuildTableResponse(
                    success=False,
                    table_name=table_name,
                    message=f"Error rebuilding table '{table_name}'",
                    error=str(e)
                )
        
        @self.app.post("/context/rebuild", response_model=RebuildAllTablesResponse)
        async def rebuild_all_tables(
            request: RebuildAllTablesRequest,
            http_request: Request,
            _: bool = Depends(self.verify_api_key)
        ):
            """
            Rebuild context for all tables
            
            Args:
                request: Rebuild options (force flag)
            
            Returns:
                Rebuild status with count of tables rebuilt and failed
            """
            try:
                self.logger.info(f"API request to rebuild all tables (force={request.force})")
                
                # Get context builder from agent
                if not hasattr(self.agent, 'context_builder'):
                    return RebuildAllTablesResponse(
                        success=False,
                        message="Context builder not available",
                        error="Agent does not have context_builder attribute"
                    )
                
                context_builder = self.agent.context_builder
                
                # Get current context to find all tables
                current_context = context_builder._load_from_cache()
                if not current_context or 'tables' not in current_context:
                    return RebuildAllTablesResponse(
                        success=False,
                        message="No existing context found",
                        error="Cannot rebuild - no context data available"
                    )
                
                tables = current_context.get('tables', [])
                if isinstance(tables, dict):
                    table_names = list(tables.keys())
                else:
                    table_names = [t.get('name') for t in tables if t.get('name')]
                
                rebuilt_count = 0
                failed_count = 0
                
                for table_name in table_names:
                    try:
                        self.logger.info(f"Rebuilding table {rebuilt_count + failed_count + 1}/{len(table_names)}: {table_name}")
                        updated_context = context_builder.rebuild_single_table(table_name)
                        if updated_context:
                            rebuilt_count += 1
                            # Update agent context with latest
                            self.agent.context = updated_context
                        else:
                            failed_count += 1
                            self.logger.warning(f"Failed to rebuild table: {table_name}")
                    except Exception as e:
                        failed_count += 1
                        self.logger.error(f"Error rebuilding table {table_name}: {e}")
                
                # Update global context variable with final state
                import sys
                start_module = sys.modules.get('start_api_server')
                if start_module and self.agent.context:
                    start_module.context = self.agent.context
                
                success = failed_count == 0
                message = f"Rebuilt {rebuilt_count}/{len(table_names)} tables"
                if failed_count > 0:
                    message += f" ({failed_count} failed)"
                
                return RebuildAllTablesResponse(
                    success=success,
                    message=message,
                    tables_rebuilt=rebuilt_count,
                    tables_failed=failed_count
                )
                    
            except Exception as e:
                self.logger.error(f"Error rebuilding all tables: {e}")
                import traceback
                self.logger.error(traceback.format_exc())
                return RebuildAllTablesResponse(
                    success=False,
                    message="Error rebuilding all tables",
                    error=str(e)
                )
        
        @self.app.post("/history/clear", response_model=StatusResponse)
        async def clear_history(http_request: Request, _: bool = Depends(self.verify_api_key)):
            """
            Clear conversation history
            
            Returns:
                Status message
            """
            try:
                self.agent.clear_history()
                return StatusResponse(status="success", message="History cleared")
            except Exception as e:
                self.logger.error(f"Error in clear history endpoint: {e}")
                raise InternalError()
        
        @self.app.get("/history")
        async def get_history(http_request: Request, _: bool = Depends(self.verify_api_key)):
            """
            Get conversation history
            
            Returns:
                Conversation history
            """
            try:
                history = self.agent.get_history()
                # Convert messages to serializable format
                history_data = []
                for msg in history:
                    history_data.append({
                        'type': msg.__class__.__name__,
                        'content': msg.content
                    })
                return {"history": history_data}
            except Exception as e:
                self.logger.error(f"Error in get history endpoint: {e}")
                raise InternalError()
        
        # Test suite endpoints (accessible from WebUI)
        @self.app.get("/tests/auth/run")
        async def run_auth_tests(http_request: Request, _: bool = Depends(self.verify_api_key)):
            """
            Run comprehensive authentication test suite
            
            Returns:
                Test results with summary and detailed results
            """
            try:
                # Check permission - system admin or test access
                user = getattr(http_request.state, 'user', None)
                api_key = getattr(http_request.state, 'api_key', None)
                if user or api_key:
                    from src.auth.permissions import Permission, has_permission
                    if not (has_permission(user, api_key, Permission.SYSTEM_ADMIN) or 
                           has_permission(user, api_key, Permission.TEST_ACCESS)):
                        raise HTTPException(status_code=403, detail="Permission denied: Test access required")
                
                from tests.test_auth_suite import run_tests_via_api
                results = run_tests_via_api(self.config)
                return results
            except HTTPException:
                raise
            except Exception as e:
                self.logger.error(f"Error running auth tests: {e}", exc_info=True)
                raise InternalError()
        
        @self.app.get("/tests/auth/status")
        async def get_auth_test_status(http_request: Request, _: bool = Depends(self.verify_api_key)):
            """
            Get status of authentication system
            
            Returns:
                Status information about user management system
            """
            try:
                status = {
                    'user_management_enabled': self.user_db is not None,
                    'user_count': 0,
                    'group_count': 0,
                    'api_key_count': 0
                }
                
                if self.user_manager and self.group_manager and self.api_key_manager:
                    try:
                        users = self.user_manager.list_users(include_disabled=True)
                        groups = self.group_manager.list_groups()
                        status['user_count'] = len(users)
                        status['group_count'] = len(groups)
                        # Count API keys
                        total_keys = 0
                        for user in users:
                            keys = self.api_key_manager.get_user_api_keys(user.id)
                            total_keys += len(keys)
                        status['api_key_count'] = total_keys
                    except Exception as e:
                        self.logger.warning(f"Error getting auth status: {e}")
                        status['error'] = str(e)
                
                return status
            except Exception as e:
                self.logger.error(f"Error in auth test status endpoint: {e}")
                raise InternalError()
    
    def start(self):
        """Start the API server (blocking)"""
        self.logger.info(f"Starting API server on port {self.port}...")
        # Disable access logs by default for cleaner log files
        enable_access_log = self.config.get('log.enable_access_log', False)

        app_logger = getattr(self.logger, "underlying_logger", None) or getattr(self.logger, "_logger", None) or self.logger
        
        # Configure uvicorn's logger to use our standard format
        uvicorn_logger = get_logger("uvicorn")
        uvicorn_logger.handlers = []  # Remove default handlers
        # Add our handler with standard format
        for handler in getattr(app_logger, "handlers", []):
            uvicorn_logger.addHandler(handler)
        uvicorn_logger.propagate = False
        
        # Also configure uvicorn.error logger
        uvicorn_error_logger = get_logger("uvicorn.error")
        uvicorn_error_logger.handlers = []
        for handler in getattr(app_logger, "handlers", []):
            uvicorn_error_logger.addHandler(handler)
        uvicorn_error_logger.propagate = False
        
        uvicorn.run(
            self.app,
            host="0.0.0.0",
            port=self.port,
            log_level="info",
            access_log=enable_access_log
        )
