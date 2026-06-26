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
SQL Normalization Layer
Ensures consistent SQL output regardless of minor LLM variations
"""
import re
from typing import Dict, List, Optional, Tuple

from cloud_dog_logging import AppLogger, get_logger
logger = get_logger(__name__)


class SQLNormalizer:
    """Normalize SQL queries for consistency"""
    
    # Standard column aliases for common metrics
    STANDARD_ALIASES = {
        # Happiness metrics
        r'\bhappiness_score\b': 'happiness_score',
        
        # Corruption metrics  
        r'\bcorruption_perception_index\b': 'corruption_score',
        r'\bcorruption_score\b': 'corruption_score',
        r'\bcpi\b': 'corruption_score',
        
        # Failed state metrics
        r'\bfailed_state_index\b': 'failed_state_index',
        r'\bfailed_state_total\b': 'failed_state_index',
        r'\bfragile_state_index\b': 'failed_state_index',
        r'\btotal\b': 'failed_state_index',  # When in context of failed_state table
        
        # Country identifiers
        r'\bcountry_name\b': 'country',
    }
    
    # Table name normalization
    TABLE_ALIASES = {
        'happiness': 'gallup_world_happiness_index',
        'corruption': 'corruption_perceptions_index',
        'failed_state': 'fragile_state_index_2023',
    }
    
    def __init__(self, logger: Optional[AppLogger] = None):
        self.logger = logger or get_logger(__name__)
        self.normalization_stats = {
            'queries_normalized': 0,
            'changes_made': 0,
            'column_aliases_fixed': 0,
            'table_names_fixed': 0,
            'distinct_injections': 0,
        }
    
    def normalize(self, sql: str, job_id: Optional[str] = None) -> Tuple[str, Dict[str, any]]:
        """
        Normalize SQL query for consistency

        Returns:
            (normalized_sql, changes_dict)
        """
        original_sql = sql
        changes = {
            'normalized': False,
            'changes': []
        }

        # 0. Fix invalid "(WITH ... ) UNION ..." wrapper patterns (MariaDB/MySQL syntax)
        sql, cte_wrap_changes = self._fix_wrapped_cte_union(sql, job_id)
        if cte_wrap_changes:
            changes['changes'].extend(cte_wrap_changes)

        # 1. Normalize table names in FROM/JOIN clauses
        sql, table_changes = self._normalize_table_names(sql)
        if table_changes:
            changes['changes'].extend(table_changes)
            self.normalization_stats['table_names_fixed'] += len(table_changes)

        # 1b. Fix schema-aware column mismatches for known lookup tables
        sql, schema_column_changes = self._normalize_schema_specific_columns(sql)
        if schema_column_changes:
            changes['changes'].extend(schema_column_changes)

        # 2. Normalize column aliases
        sql, column_changes = self._normalize_column_aliases(sql)
        if column_changes:
            changes['changes'].extend(column_changes)
            self.normalization_stats['column_aliases_fixed'] += len(column_changes)

        # 3. Ensure standard column order for common queries
        sql, order_changes = self._normalize_column_order(sql)
        if order_changes:
            changes['changes'].extend(order_changes)

        # 4. Auto-inject DISTINCT for multi-JOIN queries
        sql, distinct_changes = self._inject_distinct_if_needed(sql, job_id)
        if distinct_changes:
            changes['changes'].extend(distinct_changes)
            self.normalization_stats['distinct_injections'] = self.normalization_stats.get('distinct_injections', 0) + len(distinct_changes)

        # 5. Fix invalid "FROM <table> WHERE ... ) AS <alias> JOIN ..." patterns
        sql, missing_wrapper_fixes = self._fix_missing_derived_wrapper_before_alias(sql, job_id)
        if missing_wrapper_fixes:
            changes['changes'].extend(missing_wrapper_fixes)

        # 6. Qualify ambiguous unqualified WHERE columns when a preferred alias is obvious
        sql, qualify_fixes = self._qualify_ambiguous_where_columns(sql, job_id)
        if qualify_fixes:
            changes['changes'].extend(qualify_fixes)

        # 7. Fix single SELECT queries with WHERE clause after derived table
        sql, derived_table_fixes = self._fix_derived_table_where_clause(sql, job_id)
        if derived_table_fixes:
            changes['changes'].extend(derived_table_fixes)

        # 8. Fix UNION ALL queries with WHERE clause after derived table
        sql, union_fixes = self._fix_union_all_derived_table(sql, job_id)
        if union_fixes:
            changes['changes'].extend(union_fixes)

        # 9. Fix invalid stacked JOIN modifiers (e.g. RIGHT LEFT JOIN)
        sql, join_mod_fixes = self._fix_invalid_join_combinations(sql, job_id)
        if join_mod_fixes:
            changes['changes'].extend(join_mod_fixes)

        # 10. Preserve key metric projection when query filters on a metric but only selects entity
        sql, projection_fixes = self._ensure_metric_column_projection(sql, job_id)
        if projection_fixes:
            changes['changes'].extend(projection_fixes)

        # 11. Fix CTE intersection queries (rewrite main SELECT + inject source-table JOINs)
        sql, cte_fixes = self._fix_cte_intersection_queries(sql, job_id)
        if cte_fixes:
            changes['changes'].extend(cte_fixes)

        # Track if any changes were made
        if sql != original_sql:
            changes['normalized'] = True
            self.normalization_stats['queries_normalized'] += 1
            self.normalization_stats['changes_made'] += len(changes['changes'])

            if job_id:
                self.logger.info(f"[{job_id}] SQL normalized: {len(changes['changes'])} change(s)")
            else:
                self.logger.info(f"SQL normalized: {len(changes['changes'])} change(s)")

            for change in changes['changes']:
                if job_id:
                    self.logger.debug(f"[{job_id}]   - {change}")
                else:
                    self.logger.debug(f"  - {change}")

        return sql, changes
    def _fix_missing_derived_wrapper_before_alias(self, sql: str, job_id: Optional[str] = None) -> Tuple[str, List[str]]:
        """
        Fix invalid SQL where a filtered base table is later aliased as if it were a derived table:

           FROM table_a WHERE <cond>) AS t LEFT JOIN ...
           FROM (SELECT * FROM table_a WHERE <cond>) AS t LEFT JOIN ...

        This is a conservative fix that only triggers when:
        - The first FROM is a bare table name followed immediately by WHERE
        - A later ') AS <alias> (LEFT|INNER|RIGHT|FULL|CROSS)? JOIN' exists
        """
        changes: List[str] = []
        original_sql = sql

        # Fast rejects
        if not re.search(r'\bFROM\s+\w+\s+WHERE\b', sql, re.IGNORECASE):
            return sql, changes

        # Only apply when we see an alias applied after a ')' before a JOIN keyword
        if not re.search(r'\)\s+(?:AS\s+)?\w+\s+(?:LEFT|INNER|RIGHT|FULL|CROSS)?\s*JOIN\b', sql, re.IGNORECASE):
            return sql, changes

        # Avoid rewriting already-correct derived table forms
        if re.search(r'\bFROM\s*\(\s*SELECT\b', sql, re.IGNORECASE):
            return sql, changes

        def repl(m: re.Match) -> str:
            table_name = m.group(1)
            return f"FROM (SELECT * FROM {table_name} WHERE"

        # Rewrite only the first occurrence (top-level FROM in the common failure mode)
        new_sql = re.sub(r'\bFROM\s+(\w+)\s+WHERE\b', repl, sql, count=1, flags=re.IGNORECASE)

        if new_sql != original_sql:
            changes.append("FIXED: Wrapped bare 'FROM <table> WHERE ... ) AS <alias> JOIN' into derived-table subquery")
            if job_id:
                self.logger.info(f"[{job_id}]  AUTO-FIX: Wrapped missing derived-table wrapper before alias")
            else:
                self.logger.info(" AUTO-FIX: Wrapped missing derived-table wrapper before alias")
            sql = new_sql

        return sql, changes

    def _qualify_ambiguous_where_columns(self, sql: str, job_id: Optional[str] = None) -> Tuple[str, List[str]]:
        """
        When multiple table sources exist (JOINs), unqualified column references in WHERE can be ambiguous
        (e.g. 'WHERE country_name IS NOT NULL' when both sides have country_name).

        This fix is conservative:
        - It targets ONLY the *top-level* WHERE clause (depth==0), not WHERE clauses inside derived tables.
        - It only qualifies unqualified occurrences of a column in that top-level WHERE when a preferred
          alias is clearly present elsewhere in the query (e.g. '<alias>.<col>' in SELECT).
        """
        changes: List[str] = []
        # Only relevant for multi-source queries
        if not re.search(r'\bJOIN\b', sql, re.IGNORECASE):
            return sql, changes
        if not re.search(r'\bWHERE\b', sql, re.IGNORECASE):
            return sql, changes

        def _find_top_level_keyword(s: str, kw: str) -> Optional[int]:
            up = s.upper()
            kw_up = kw.upper()
            depth = 0
            in_sq = False
            in_dq = False
            i = 0
            while i < len(s):
                ch = s[i]
                if ch == "'" and not in_dq:
                    in_sq = not in_sq
                elif ch == '"' and not in_sq:
                    in_dq = not in_dq
                elif not in_sq and not in_dq:
                    if ch == '(':
                        depth += 1
                    elif ch == ')':
                        depth = max(0, depth - 1)
                    if depth == 0 and up.startswith(kw_up, i):
                        # enforce word boundaries for the keyword
                        before_ok = i == 0 or not (up[i - 1].isalnum() or up[i - 1] == "_")
                        after_i = i + len(kw_up)
                        after_ok = after_i >= len(up) or not (up[after_i].isalnum() or up[after_i] == "_")
                        if before_ok and after_ok:
                            return i
                i += 1
            return None

        where_idx = _find_top_level_keyword(sql, "WHERE")
        if where_idx is None:
            return sql, changes
        start = where_idx + len("WHERE")

        # End of top-level WHERE is the first top-level GROUP BY / ORDER BY / LIMIT (or end of string)
        end_idx = None
        for kw in ("GROUP BY", "ORDER BY", "LIMIT"):
            idx = _find_top_level_keyword(sql[start:], kw)
            if idx is not None:
                abs_idx = start + idx
                end_idx = abs_idx if end_idx is None else min(end_idx, abs_idx)
        end = end_idx if end_idx is not None else len(sql)

        where_chunk = sql[start:end]

        # Pick preferred alias from first qualified column in SELECT list
        select_match = re.search(r'\bSELECT\b(.+?)\bFROM\b', sql, re.IGNORECASE | re.DOTALL)
        preferred_alias = None
        if select_match:
            select_part = select_match.group(1)
            m_alias = re.search(r'\b([A-Za-z_]\w*)\s*\.\s*([A-Za-z_]\w*)\b', select_part)
            if m_alias:
                preferred_alias = m_alias.group(1)

        if not preferred_alias:
            return sql, changes

        # Only qualify if the preferred alias already references country_name somewhere (strong signal)
        if not re.search(rf'\b{re.escape(preferred_alias)}\s*\.\s*country_name\b', sql, re.IGNORECASE):
            return sql, changes

        # Qualify unqualified `country_name` in WHERE chunk only (avoid touching already qualified refs)
        new_where = re.sub(
            r'(?<!\.)\bcountry_name\b',
            f"{preferred_alias}.country_name",
            where_chunk,
            flags=re.IGNORECASE,
        )

        if new_where != where_chunk:
            sql = sql[:start] + new_where + sql[end:]
            changes.append(f"FIXED: Qualified ambiguous WHERE column 'country_name' with alias '{preferred_alias}'")
            if job_id:
                self.logger.info(f"[{job_id}]  AUTO-FIX: Qualified ambiguous WHERE column(s) with alias {preferred_alias}")
            else:
                self.logger.info(f" AUTO-FIX: Qualified ambiguous WHERE column(s) with alias {preferred_alias}")

        return sql, changes

    def _fix_wrapped_cte_union(self, sql: str, job_id: Optional[str] = None) -> Tuple[str, List[str]]:
        """
        Fix invalid SQL where a CTE is wrapped in parentheses as part of a UNION component:
           (WITH cte AS (...) SELECT ...) UNION ALL (SELECT ...)
           WITH cte AS (...) (SELECT ...) UNION ALL (SELECT ...)

        This pattern appears when UNION-all parenthesis fixes wrap the first component that contains a CTE.
        """
        changes: List[str] = []
        original_sql = sql

        # Only target leading "(WITH"
        if not re.match(r'^\s*\(\s*WITH\b', sql, re.IGNORECASE):
            return sql, changes

        # Remove the leading "(" before WITH
        sql = re.sub(r'^\s*\(\s*(WITH\b)', r'\1', sql, count=1, flags=re.IGNORECASE)

        # Re-introduce parentheses around the first SELECT (not around the CTE).
        # Convert the first occurrence of ") SELECT" (end of CTE definition) into ") (SELECT".
        sql = re.sub(r'\)\s*SELECT\b', r')\n(SELECT', sql, count=1, flags=re.IGNORECASE)

        if sql != original_sql:
            changes.append("FIXED: Unwrapped leading '(WITH ...' and re-parenthesized first SELECT for UNION")
            if job_id:
                self.logger.info(f"[{job_id}]  AUTO-FIX: Repaired wrapped CTE/UNION syntax")
            else:
                self.logger.info(" AUTO-FIX: Repaired wrapped CTE/UNION syntax")

        return sql, changes
    
    def _normalize_table_names(self, sql: str) -> Tuple[str, List[str]]:
        """Normalize table names to full names"""
        changes = []
        
        # Don't normalize if already using full names
        if 'gallup_world_happiness_index' in sql.lower():
            return sql, changes
        
        for short_name, full_name in self.TABLE_ALIASES.items():
            # Match table name in FROM or JOIN clauses
            pattern = r'\b' + short_name + r'\b'
            if re.search(pattern, sql, re.IGNORECASE):
                sql = re.sub(pattern, full_name, sql, flags=re.IGNORECASE)
                changes.append(f"Table '{short_name}' → '{full_name}'")
        
        return sql, changes
    
    def _normalize_column_aliases(self, sql: str) -> Tuple[str, List[str]]:
        """Normalize column names/aliases"""
        changes = []
        
        # Extract SELECT clause
        select_match = re.search(r'SELECT\s+(.+?)\s+FROM', sql, re.IGNORECASE | re.DOTALL)
        if not select_match:
            return sql, changes
        
        select_clause = select_match.group(1)
        original_select = select_clause
        
        # Apply alias normalization
        for pattern, standard_name in self.STANDARD_ALIASES.items():
            # Match in AS clauses
            as_pattern = r'AS\s+' + pattern
            if re.search(as_pattern, select_clause, re.IGNORECASE):
                new_select = re.sub(as_pattern, f'AS {standard_name}', select_clause, flags=re.IGNORECASE)
                if new_select != select_clause:
                    changes.append(f"Column alias normalized to '{standard_name}'")
                    select_clause = new_select
            
            # Special case: 'total AS ...' when from failed_state table
            if 'fragile_state_index_2023' in sql.lower() or 'failed_state' in sql.lower():
                if re.search(r'\btotal\s+AS\s+\w+', select_clause, re.IGNORECASE):
                    select_clause = re.sub(
                        r'\btotal\s+AS\s+\w+',
                        'total AS failed_state_index',
                        select_clause,
                        flags=re.IGNORECASE
                    )
                    changes.append("'total' alias → 'failed_state_index'")
        
        # Replace SELECT clause if changes were made
        if select_clause != original_select:
            sql = sql.replace(select_match.group(0), f'SELECT {select_clause} FROM', 1)
        
        return sql, changes

    def _normalize_schema_specific_columns(self, sql: str) -> Tuple[str, List[str]]:
        """
        Fix known schema-specific column hallucinations conservatively.

        Current rule:
        - The `countries` lookup table exposes `country_code`, not `iso_code`.
          When the LLM writes `countries_alias.iso_code`, rewrite it to
          `countries_alias.country_code`.
        """
        changes: List[str] = []
        rewritten = sql

        alias_matches = re.findall(
            r"\b(?:FROM|JOIN)\s+countries(?:\s+(?:AS\s+)?([a-zA-Z_][a-zA-Z0-9_]*))?",
            sql,
            flags=re.IGNORECASE,
        )
        aliases = {alias for alias in alias_matches if alias}
        aliases.add("countries")

        for alias in sorted(aliases):
            pattern = rf"\b{re.escape(alias)}\.iso_code\b"
            replacement = f"{alias}.country_code"
            rewritten, count = re.subn(pattern, replacement, rewritten, flags=re.IGNORECASE)
            if count > 0:
                changes.append(
                    f"Schema fix: rewrote '{alias}.iso_code' to '{alias}.country_code' for countries table"
                )

        return rewritten, changes
    
    def _normalize_column_order(self, sql: str) -> Tuple[str, List[str]]:
        """
        Ensure standard column order for common queries
        Standard order: country, iso_code, metrics..., computed_scores
        """
        changes = []
        
        # This is complex - for now just return unchanged
        # Future: parse SELECT, reorder columns to standard pattern
        
        return sql, changes
    
    def _inject_distinct_if_needed(self, sql: str, job_id: Optional[str] = None) -> Tuple[str, List[str]]:
        """
        Automatically inject DISTINCT for multi-JOIN queries without GROUP BY
        This prevents the most common duplicate result problem.
        
        Returns:
            (possibly_modified_sql, list_of_changes)
        """
        changes = []
        
        # Clean SQL for analysis
        sql_upper = sql.upper()
        sql_clean = re.sub(r'\s+', ' ', sql_upper).strip()
        
        # Check if query has multiple JOINs
        join_count = sql_clean.count(' JOIN ')
        if join_count < 2:
            # Single JOIN or no JOINs - no risk of duplicates
            return sql, changes
        
        # Check if already has DISTINCT
        if re.search(r'SELECT\s+DISTINCT', sql, re.IGNORECASE):
            # Already has DISTINCT, no need to inject
            return sql, changes
        
        # Check if has GROUP BY
        if re.search(r'\bGROUP\s+BY\b', sql, re.IGNORECASE):
            # Has GROUP BY, which handles uniqueness
            return sql, changes
        
        # Check if has ROW_NUMBER() window function (also handles uniqueness)
        if re.search(r'ROW_NUMBER\s*\(\s*\)', sql, re.IGNORECASE):
            # Has ROW_NUMBER, likely using it for deduplication
            return sql, changes
        
        # At this point: Multiple JOINs, no DISTINCT, no GROUP BY, no ROW_NUMBER
        # INJECT DISTINCT to prevent duplicates
        
        # Find SELECT keyword and inject DISTINCT after it
        # Pattern: SELECT <whitespace> <not-DISTINCT>
        select_pattern = r'(\bSELECT\s+)(?!DISTINCT)(\s*)'
        
        if re.search(select_pattern, sql, re.IGNORECASE):
            # Inject DISTINCT
            new_sql = re.sub(
                select_pattern,
                r'\1DISTINCT ',
                sql,
                count=1,  # Only replace first SELECT
                flags=re.IGNORECASE
            )
            
            if new_sql != sql:
                changes.append(f"AUTO-INJECTED DISTINCT (detected {join_count} JOINs without GROUP BY)")
                
                if job_id:
                    self.logger.warning(
                        f"[{job_id}]   AUTO-FIX: Injected DISTINCT into multi-JOIN query to prevent duplicates"
                    )
                else:
                    self.logger.warning(
                        "  AUTO-FIX: Injected DISTINCT into multi-JOIN query to prevent duplicates"
                    )
                
                sql = new_sql
        
        return sql, changes
    
    def _fix_derived_table_where_clause(self, sql: str, job_id: Optional[str] = None) -> Tuple[str, List[str]]:
        """
        Fix single SELECT queries with WHERE clause after derived table (invalid SQL syntax)
        
        Pattern to fix:
         BAD: SELECT ... FROM (SELECT ... FROM table WHERE inner) WHERE outer
         GOOD: SELECT ... FROM table WHERE inner AND outer
        
        This is similar to UNION ALL fix but for single SELECT queries (not UNION ALL).
        
        Returns:
            (fixed_sql, list_of_changes)
        """
        changes = []
        original_sql = sql
        
        # Skip if this is a UNION ALL query (handled by _fix_union_all_derived_table)
        if re.search(r'\bUNION\s+ALL\b', sql, re.IGNORECASE):
            return sql, changes
        
        # Pattern: SELECT outer_cols FROM (SELECT inner_cols FROM table WHERE inner) WHERE outer
        # Match: SELECT ... FROM (SELECT ... FROM table_name WHERE inner_where) WHERE outer_where
        # We need to preserve the outer SELECT clause, not the inner one
        pattern = r'(SELECT\s+.*?)\s+FROM\s*\(\s*SELECT\s+.*?\s+FROM\s+(\w+)\s+WHERE\s+(.*?)\s*\)\s+WHERE\s+(.*?)(?:\s+ORDER\s+BY|\s+LIMIT|\s*;|\s*$)'
        match = re.search(pattern, sql, re.IGNORECASE | re.DOTALL)
        
        if match:
            select_clause = match.group(1).strip()  # Outer SELECT clause
            base_table = match.group(2)
            inner_where = match.group(3).strip()
            outer_where = match.group(4).strip()
            
            # Combine WHERE conditions
            combined_where = f"{inner_where} AND {outer_where}"
            
            # Extract ORDER BY and LIMIT if present after outer WHERE
            order_by = ""
            limit = ""
            
            # Find position after outer WHERE
            outer_where_end = match.end(4)
            remaining = sql[outer_where_end:].strip()
            
            # Extract ORDER BY
            order_by_match = re.search(r'ORDER\s+BY\s+([^;]+?)(?:\s+LIMIT\s+(\d+))?(?:\s*;|\s*$)', remaining, re.IGNORECASE | re.DOTALL)
            if order_by_match:
                order_by = f"ORDER BY {order_by_match.group(1).strip()}"
                if order_by_match.group(2):
                    limit = f"LIMIT {order_by_match.group(2)}"
            
            # Rebuild query: SELECT ... FROM table WHERE combined_where ORDER BY ... LIMIT ...
            # select_clause already includes "SELECT", so use it directly
            fixed_sql = f"{select_clause} FROM {base_table} WHERE {combined_where}"
            if order_by:
                fixed_sql += f" {order_by}"
            if limit:
                fixed_sql += f" {limit}"
            fixed_sql = fixed_sql.strip()
            
            # Preserve trailing semicolon if present
            if sql.rstrip().endswith(';'):
                fixed_sql += ";"
            
            if fixed_sql != original_sql:
                changes.append("FIXED: Removed WHERE clause after derived table (single SELECT)")
                if job_id:
                    self.logger.info(f"[{job_id}]  AUTO-FIX: Fixed WHERE after derived table in single SELECT query")
                else:
                    self.logger.info(" AUTO-FIX: Fixed WHERE after derived table in single SELECT query")
                sql = fixed_sql
        
        return sql, changes
    
    def _fix_union_all_derived_table(self, sql: str, job_id: Optional[str] = None) -> Tuple[str, List[str]]:
        """
        Fix UNION ALL queries with WHERE clause after derived table (invalid SQL syntax)
        
        Pattern to fix:
         BAD: SELECT ... FROM (SELECT ... WHERE ...) WHERE ... UNION ALL ...
         GOOD: SELECT ... FROM table WHERE ... ORDER BY ... LIMIT N UNION ALL SELECT ... FROM table WHERE ... ORDER BY ... LIMIT N
        
        Returns:
            (fixed_sql, list_of_changes)
        """
        changes = []
        # Check if this is a UNION ALL query
        if not re.search(r'\bUNION\s+ALL\b', sql, re.IGNORECASE):
            return sql, changes
        
        # Fix 1: Add parentheses around UNION ALL parts for MariaDB compatibility.
        # IMPORTANT: If the query uses a CTE (WITH ...), DO NOT wrap the CTE itself in parentheses.
        union_match = re.search(r'\bUNION\s+ALL\b', sql, re.IGNORECASE)
        if union_match:
            prefix = ""
            core = sql.strip()

            # If SQL starts with a CTE, split off the CTE prefix and only parenthesize the UNION parts after it.
            if re.match(r'^\s*WITH\b', sql, re.IGNORECASE):
                def find_main_select_idx(s: str) -> Optional[int]:
                    up = s.upper()
                    depth = 0
                    in_sq = False
                    in_dq = False
                    i = 0
                    while i < len(s):
                        ch = s[i]
                        if ch == "'" and not in_dq:
                            in_sq = not in_sq
                        elif ch == '"' and not in_sq:
                            in_dq = not in_dq
                        elif not in_sq and not in_dq:
                            if ch == '(':
                                depth += 1
                            elif ch == ')':
                                depth = max(0, depth - 1)
                            if depth == 0 and up.startswith("SELECT", i):
                                return i
                        i += 1
                    return None

                idx = find_main_select_idx(sql)
                if idx is not None:
                    prefix = sql[:idx].rstrip()
                    core = sql[idx:].strip()

            union_parts = re.split(r'\s+UNION\s+ALL\s+', core, flags=re.IGNORECASE)
            if len(union_parts) == 2:
                part1 = union_parts[0].strip()
                part2 = union_parts[1].strip()

                # Remove trailing semicolon from part2 (we add it back at the end)
                if part2.endswith(';'):
                    part2 = part2[:-1].strip()

                part1_has_parens = part1.startswith('(') and part1.endswith(')')
                part2_has_parens = part2.startswith('(') and part2.endswith(')')

                if not (part1_has_parens and part2_has_parens):
                    part1_wrapped = part1 if part1_has_parens else f"({part1})"
                    part2_wrapped = part2 if part2_has_parens else f"({part2})"
                    new_core = f"{part1_wrapped} UNION ALL {part2_wrapped};"
                    new_sql = f"{prefix} {new_core}".strip() if prefix else new_core

                    if new_sql != sql:
                        changes.append("FIXED UNION ALL: Added parentheses around UNION ALL parts for MariaDB compatibility (CTE-safe)")
                        if job_id:
                            self.logger.info(f"[{job_id}]  AUTO-FIX: Wrapped UNION ALL parts in parentheses (CTE-safe)")
                        else:
                            self.logger.info(" AUTO-FIX: Wrapped UNION ALL parts in parentheses (CTE-safe)")
                        sql = new_sql
        
        # Fix 2: Pattern: FROM (SELECT ...) WHERE ... (invalid - WHERE after derived table)
        # This pattern appears in UNION ALL queries and needs to be fixed
        # Pattern: FROM (SELECT ... FROM table WHERE ...) WHERE ... UNION ALL ...
        # Convert to: FROM table WHERE ... (combine WHERE conditions) UNION ALL ...
        
        # Check for the pattern in each UNION ALL part
        union_parts_fixed = []
        union_parts = re.split(r'\s+UNION\s+ALL\s+', sql, flags=re.IGNORECASE)
        
        for part in union_parts:
            # Check if this part has FROM (SELECT ...) WHERE pattern
            # Pattern: FROM (SELECT * FROM table WHERE ...) WHERE ...
            # Or: FROM (SELECT col1, col2 FROM table WHERE ...) WHERE ...
            pattern = r'FROM\s*\(\s*SELECT\s+.*?\s+FROM\s+(\w+)\s+WHERE\s+(.*?)\s*\)\s+WHERE\s+(.*?)(?:\s+ORDER|\s+LIMIT|$)'
            match = re.search(pattern, part, re.IGNORECASE | re.DOTALL)
            if match:
                base_table = match.group(1)
                inner_where = match.group(2).strip()
                outer_where = match.group(3).strip()
                
                # Combine WHERE conditions
                combined_where = f"{inner_where} AND {outer_where}"
                
                # Extract SELECT clause (everything before FROM)
                select_match = re.search(r'(SELECT\s+.*?)\s+FROM\s*\(', part, re.IGNORECASE | re.DOTALL)
                if select_match:
                    select_clause = select_match.group(1).strip()
                    
                    # Find ORDER BY and LIMIT after the outer WHERE
                    # Pattern: WHERE ... ORDER BY ... LIMIT ... or WHERE ... ORDER BY ... (no LIMIT)
                    # Need to capture everything after the outer WHERE until UNION ALL or end
                    # Extract ORDER BY and LIMIT separately for better control
                    
                    # Find the position after the outer WHERE clause
                    outer_where_end = part.find(outer_where) + len(outer_where)
                    remaining = part[outer_where_end:].strip()
                    
                    # Extract ORDER BY (everything from ORDER BY to LIMIT or UNION ALL or end)
                    order_by_match = re.search(r'ORDER\s+BY\s+([^;]+?)(?:\s+LIMIT\s+(\d+))?(?:\s+UNION|\s*$)', remaining, re.IGNORECASE | re.DOTALL)
                    order_by = ""
                    limit = ""
                    if order_by_match:
                        order_by = f"ORDER BY {order_by_match.group(1).strip()}"
                        if order_by_match.group(2):
                            limit = f"LIMIT {order_by_match.group(2)}"
                    
                    # Rebuild: SELECT ... FROM table WHERE combined_where ORDER BY ... LIMIT ...
                    fixed_part = f"{select_clause} FROM {base_table} WHERE {combined_where}"
                    if order_by:
                        fixed_part += f" {order_by}"
                    if limit:
                        fixed_part += f" {limit}"
                    fixed_part = fixed_part.strip()
                    
                    union_parts_fixed.append(fixed_part)
                    changes.append("FIXED UNION ALL: Removed WHERE after derived table in UNION ALL part")
                    if job_id:
                        self.logger.info(f"[{job_id}]  AUTO-FIX: Fixed WHERE after derived table in UNION ALL")
                    else:
                        self.logger.info(" AUTO-FIX: Fixed WHERE after derived table in UNION ALL")
                    continue
            
            # No fix needed for this part
            union_parts_fixed.append(part.strip())
        
        # Rebuild SQL if fixes were made
        if len(union_parts_fixed) > 1 and union_parts_fixed != [p.strip() for p in union_parts]:
            # Rejoin with UNION ALL
            new_sql = " UNION ALL ".join(union_parts_fixed)
            if not new_sql.endswith(';'):
                new_sql += ";"
            sql = new_sql
        
        # Legacy pattern check (for non-UNION queries or if above didn't catch it)
        pattern = r'FROM\s*\(\s*SELECT\s+.*?\s+WHERE\s+.*?\s*\)\s+WHERE\s+'
        
        if re.search(pattern, sql, re.IGNORECASE | re.DOTALL):
            if job_id:
                self.logger.warning(f"[{job_id}]   AUTO-FIX: Detected WHERE clause after derived table in UNION ALL query")
            else:
                self.logger.warning("  AUTO-FIX: Detected WHERE clause after derived table in UNION ALL query")
            
            # Try to extract the base table and conditions
            # This is complex - for now, we'll try to convert to CTE pattern
            # Pattern: FROM (SELECT ... FROM table WHERE ...) WHERE ... 
            # Convert to: WITH filtered AS (SELECT ... FROM table WHERE ...) SELECT ... FROM filtered WHERE ...
            
            # Extract the subquery part
            subquery_match = re.search(r'FROM\s*\(\s*(SELECT\s+.*?\s+FROM\s+(\w+)\s+WHERE\s+.*?)\s*\)', sql, re.IGNORECASE | re.DOTALL)
            if subquery_match:
                subquery_content = subquery_match.group(1)
                base_table = subquery_match.group(2)
                
                # Extract the outer WHERE clause
                outer_where_match = re.search(r'\)\s+WHERE\s+(.*?)(?:\s+UNION|\s+ORDER|\s+LIMIT|$)', sql, re.IGNORECASE | re.DOTALL)
                if outer_where_match:
                    outer_where = outer_where_match.group(1).strip()
                    
                    # Convert to CTE pattern
                    # Find the SELECT part before FROM
                    select_match = re.search(r'(SELECT\s+.*?)\s+FROM\s*\(', sql, re.IGNORECASE | re.DOTALL)
                    if select_match:
                        outer_select = select_match.group(1)
                        
                        # Build CTE version
                        # WITH filtered AS (SELECT ... FROM table WHERE ...) SELECT ... FROM filtered WHERE ...
                        cte_sql = f"WITH filtered AS ({subquery_content}) {outer_select} FROM filtered WHERE {outer_where}"
                        
                        # Replace the problematic part
                        problematic_part = re.search(r'FROM\s*\(.*?\)\s+WHERE\s+.*?(?=\s+UNION|\s+ORDER|\s+LIMIT|$)', sql, re.IGNORECASE | re.DOTALL)
                        if problematic_part:
                            # Replace with CTE version
                            new_sql = sql[:problematic_part.start()] + cte_sql + sql[problematic_part.end():]
                            
                            # But wait - we need to handle the UNION ALL part too
                            # For now, let's try a simpler approach: move WHERE conditions into the subquery
                            # This is safer and more likely to work
                            
                            # Actually, the simplest fix is to extract table name and rewrite as direct query
                            # Let's try that instead
                            
                            # Pattern: SELECT ... FROM (SELECT ... FROM table WHERE inner_where) WHERE outer_where UNION ALL ...
                            # Convert to: SELECT ... FROM table WHERE inner_where AND outer_where UNION ALL ...
                            
                            # Extract inner WHERE
                            inner_where_match = re.search(r'FROM\s+(\w+)\s+WHERE\s+(.*?)\s*\)', subquery_content, re.IGNORECASE | re.DOTALL)
                            if inner_where_match:
                                inner_where = inner_where_match.group(2)
                                
                                # Combine WHERE conditions
                                combined_where = f"{inner_where} AND {outer_where}"
                                
                                # Rebuild query: SELECT ... FROM table WHERE combined_where
                                # But we need to preserve ORDER BY and LIMIT from subquery
                                order_limit_match = re.search(r'(ORDER\s+BY\s+.*?)(?:\s+LIMIT\s+\d+)?', subquery_content, re.IGNORECASE | re.DOTALL)
                                order_limit = order_limit_match.group(1) if order_limit_match else ""
                                limit_match = re.search(r'LIMIT\s+(\d+)', subquery_content, re.IGNORECASE)
                                limit_clause = f"LIMIT {limit_match.group(1)}" if limit_match else ""
                                
                                # Rebuild: outer_select FROM base_table WHERE combined_where order_limit limit_clause
                                fixed_part = f"{outer_select} FROM {base_table} WHERE {combined_where} {order_limit} {limit_clause}".strip()
                                
                                # Replace the problematic FROM (...) WHERE part
                                new_sql = re.sub(
                                    r'FROM\s*\(.*?\)\s+WHERE\s+.*?(?=\s+UNION|\s+ORDER|\s+LIMIT|$)',
                                    f'FROM {base_table} WHERE {combined_where} {order_limit} {limit_clause}',
                                    sql,
                                    count=1,
                                    flags=re.IGNORECASE | re.DOTALL
                                )
                                
                                if new_sql != sql:
                                    changes.append("FIXED UNION ALL: Moved WHERE clause from after derived table into subquery WHERE")
                                    if job_id:
                                        self.logger.info(f"[{job_id}]  AUTO-FIX: Converted derived table with WHERE to direct query")
                                    else:
                                        self.logger.info(" AUTO-FIX: Converted derived table with WHERE to direct query")
                                    sql = new_sql
        
        return sql, changes
    
    def _find_top_level_keyword(self, s: str, kw: str) -> Optional[int]:
        """Find a top-level SQL keyword index (ignores nested parentheses and quoted strings)."""
        up = s.upper()
        kw_up = kw.upper()
        depth = 0
        in_sq = False
        in_dq = False
        i = 0
        while i < len(s):
            ch = s[i]
            if ch == "'" and not in_dq:
                in_sq = not in_sq
            elif ch == '"' and not in_sq:
                in_dq = not in_dq
            elif not in_sq and not in_dq:
                if ch == '(':
                    depth += 1
                elif ch == ')':
                    depth = max(0, depth - 1)
                if depth == 0 and up.startswith(kw_up, i):
                    before_ok = i == 0 or not (up[i - 1].isalnum() or up[i - 1] == "_")
                    after_i = i + len(kw_up)
                    after_ok = after_i >= len(up) or not (up[after_i].isalnum() or up[after_i] == "_")
                    if before_ok and after_ok:
                        return i
            i += 1
        return None

    def _fix_invalid_join_combinations(self, sql: str, job_id: Optional[str] = None) -> Tuple[str, List[str]]:
        """Repair syntactically invalid stacked JOIN modifiers produced by some LLM outputs."""
        changes: List[str] = []
        original = sql
        replacements = [
            (r"\bRIGHT\s+LEFT\s+JOIN\b", "LEFT JOIN"),
            (r"\bLEFT\s+RIGHT\s+JOIN\b", "RIGHT JOIN"),
            (r"\bINNER\s+LEFT\s+JOIN\b", "LEFT JOIN"),
            (r"\bINNER\s+RIGHT\s+JOIN\b", "RIGHT JOIN"),
            (r"\bLEFT\s+INNER\s+JOIN\b", "INNER JOIN"),
            (r"\bRIGHT\s+INNER\s+JOIN\b", "INNER JOIN"),
            (r"\bFULL\s+LEFT\s+JOIN\b", "LEFT JOIN"),
            (r"\bFULL\s+RIGHT\s+JOIN\b", "RIGHT JOIN"),
        ]
        for pattern, repl in replacements:
            sql = re.sub(pattern, repl, sql, flags=re.IGNORECASE)

        if sql != original:
            changes.append("FIXED: Normalized invalid stacked JOIN modifiers")
            if job_id:
                self.logger.info(f"[{job_id}]  AUTO-FIX: Normalized invalid JOIN modifier combinations")
        return sql, changes

    def _ensure_metric_column_projection(self, sql: str, job_id: Optional[str] = None) -> Tuple[str, List[str]]:
        """
        If a query selects only an entity/name column but filters by a metric in WHERE,
        append that metric column to SELECT so ranking/range answers remain inspectable.
        """
        changes: List[str] = []

        # Skip complex shapes where conservative extraction is risky.
        if re.search(r"\bUNION\b|\bWITH\b", sql, re.IGNORECASE):
            return sql, changes

        m = re.match(r"\s*SELECT\s+(.+?)\s+FROM\s+(.+)$", sql, re.IGNORECASE | re.DOTALL)
        if not m:
            return sql, changes

        select_clause = m.group(1).strip()
        from_tail = m.group(2)
        if "," in select_clause:
            return sql, changes

        # Only act when the query selects a name/identifier style column.
        select_expr_lower = select_clause.lower()
        if not any(tok in select_expr_lower for tok in ("country", "name", "entity", "iso_code", "country_code")):
            return sql, changes

        where_idx = self._find_top_level_keyword(from_tail, "WHERE")
        if where_idx is None:
            return sql, changes

        end_idx = len(from_tail)
        for kw in ("GROUP BY", "ORDER BY", "LIMIT"):
            idx = self._find_top_level_keyword(from_tail, kw)
            if idx is not None and idx < end_idx and idx > where_idx:
                end_idx = idx
        where_chunk = from_tail[where_idx:end_idx]

        metric_candidates = []
        for mm in re.finditer(r"\b([A-Za-z_]\w*)\s*(?:\.|\b)\s*([A-Za-z_]\w*)?\s*(=|<>|!=|<|>|<=|>=|BETWEEN)\b", where_chunk, re.IGNORECASE):
            left = mm.group(1)
            right = mm.group(2)
            if right:
                col = right
            else:
                col = left
            col_l = col.lower()
            if col_l in {"year", "rank", "row_index", "id", "iso_code", "country_code", "country_name", "name"}:
                continue
            if any(tok in col_l for tok in ("index", "score", "rate", "percent", "ratio", "value", "obes", "happiness", "corrupt", "health", "air_pollution", "alcohol")):
                metric_candidates.append(col)

        if not metric_candidates:
            return sql, changes

        metric_col = metric_candidates[0]
        # Keep existing aliasing style when possible.
        alias_match = re.match(r"\s*([A-Za-z_]\w*)\s*\.\s*[A-Za-z_]\w*\s*$", select_clause)
        metric_expr = f"{alias_match.group(1)}.{metric_col}" if alias_match else metric_col

        if re.search(rf"\b{re.escape(metric_col)}\b", select_clause, re.IGNORECASE):
            return sql, changes

        new_select = f"{select_clause}, {metric_expr}"
        new_sql = re.sub(
            r"^\s*SELECT\s+.+?\s+FROM\s+",
            f"SELECT {new_select} FROM ",
            sql,
            count=1,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if new_sql != sql:
            sql = new_sql
            changes.append(f"FIXED: Added filtered metric column '{metric_col}' to SELECT projection")
            if job_id:
                self.logger.info(f"[{job_id}]  AUTO-FIX: Added metric column '{metric_col}' to SELECT projection")

        return sql, changes

    def _fix_cte_intersection_queries(self, sql: str, job_id: Optional[str] = None) -> Tuple[str, List[str]]:
        """
        Fix CTE intersection queries where main SELECT pulls non-existent metric columns from CTE aliases.
        Safely rewrites ONLY the main SELECT and injects JOINs in the main query scope.
        """
        changes: List[str] = []

        if not re.search(r'\bWITH\s+\w+\s+AS\s*\(.*ROW_NUMBER', sql, re.IGNORECASE | re.DOTALL):
            return sql, changes

        cte_matches: List[Tuple[str, str]] = []
        with_match = re.search(r'\bWITH\s+', sql, re.IGNORECASE)
        if not with_match:
            return sql, changes

        pos = with_match.end()
        while pos < len(sql):
            cte_name_match = re.match(r'(\w+)\s+AS\s*\(', sql[pos:], re.IGNORECASE)
            if not cte_name_match:
                break
            cte_name = cte_name_match.group(1)
            pos += cte_name_match.end()

            paren_count = 1
            start_pos = pos
            while pos < len(sql) and paren_count > 0:
                if sql[pos] == '(':
                    paren_count += 1
                elif sql[pos] == ')':
                    paren_count -= 1
                pos += 1

            if paren_count != 0:
                break

            cte_body = sql[start_pos:pos - 1]
            cte_matches.append((cte_name, cte_body))
            while pos < len(sql) and sql[pos] in ', \n\t':
                pos += 1

        if not cte_matches:
            return sql, changes

        cte_columns: Dict[str, set[str]] = {}
        cte_to_table: Dict[str, str] = {}
        for cte_name, cte_body in cte_matches:
            select_match = re.search(r'SELECT\s+(.+?)\s+FROM\s+(\w+)', cte_body, re.IGNORECASE | re.DOTALL)
            if not select_match:
                continue
            select_cols = select_match.group(1)
            source_table = select_match.group(2)
            cte_to_table[cte_name.lower()] = source_table

            cols: set[str] = set()
            col_expressions: List[str] = []
            current = ''
            depth = 0
            for ch in select_cols:
                if ch == '(':
                    depth += 1
                    current += ch
                elif ch == ')':
                    depth = max(0, depth - 1)
                    current += ch
                elif ch == ',' and depth == 0:
                    if current.strip():
                        col_expressions.append(current.strip())
                    current = ''
                else:
                    current += ch
            if current.strip():
                col_expressions.append(current.strip())

            for expr in col_expressions:
                as_match = re.search(r'\s+AS\s+(\w+)$', expr, re.IGNORECASE)
                if as_match:
                    cols.add(as_match.group(1).lower())
                    continue
                if '(' in expr:
                    continue
                simple = re.match(r'^(\w+)', expr, re.IGNORECASE)
                if simple:
                    cols.add(simple.group(1).lower())
            cte_columns[cte_name.lower()] = cols

        main_select_pos = self._find_top_level_keyword(sql[pos:], "SELECT")
        if main_select_pos is None:
            return sql, changes
        main_select_pos = pos + main_select_pos

        main_sql = sql[main_select_pos:]
        main_select_match = re.match(r'\s*SELECT\s+(.+?)\s+FROM\s+(.+)$', main_sql, re.IGNORECASE | re.DOTALL)
        if not main_select_match:
            return sql, changes

        select_clause = main_select_match.group(1)
        from_tail = main_select_match.group(2)

        from_cte_match = re.match(r'\s*(\w+)\s+(\w+)', from_tail, re.IGNORECASE)
        if not from_cte_match:
            return sql, changes

        all_cte_aliases: Dict[str, str] = {}
        first_source = from_cte_match.group(1).lower()
        first_alias = from_cte_match.group(2).lower()
        if first_source in cte_columns:
            all_cte_aliases[first_alias] = first_source

        joined_tables: Dict[str, str] = {}
        for join_match in re.finditer(r'\bJOIN\s+(\w+)\s+(\w+)\s+ON\b', from_tail, re.IGNORECASE):
            src = join_match.group(1).lower()
            alias = join_match.group(2).lower()
            joined_tables[alias] = src
            if src in cte_columns:
                all_cte_aliases[alias] = src

        fixes_needed: List[Tuple[str, str, str, str, Optional[str]]] = []
        for col_match in re.finditer(r'(\w+)\.(\w+)', select_clause, re.IGNORECASE):
            alias = col_match.group(1).lower()
            col_name = col_match.group(2).lower()
            if alias not in all_cte_aliases:
                continue
            cte_name = all_cte_aliases[alias]
            cte_cols = cte_columns.get(cte_name, set())
            if col_name in cte_cols or col_name == 'rnk':
                continue

            source_table = cte_to_table.get(cte_name)
            if not source_table:
                continue

            existing_alias: Optional[str] = None
            for joined_alias, joined_table in joined_tables.items():
                if joined_table == source_table.lower():
                    existing_alias = joined_alias
                    break
            fixes_needed.append((alias, col_name, cte_name, source_table, existing_alias))

        if not fixes_needed:
            return sql, changes

        new_select = select_clause
        joins_to_add: List[str] = []
        used_aliases = set(joined_tables.keys()) | set(all_cte_aliases.keys())

        for cte_alias, col_name, cte_name, source_table, existing_alias in fixes_needed:
            if existing_alias:
                new_select = re.sub(
                    rf'\b{re.escape(cte_alias)}\.{re.escape(col_name)}\b',
                    f'{existing_alias}.{col_name}',
                    new_select,
                    flags=re.IGNORECASE,
                )
                continue

            cte_cols = list(cte_columns.get(cte_name, set()))
            entity_col = None
            priority = ["country_name", "country_code", "iso_code", "entity_id", "id", "code", "name"]
            for cand in priority:
                if cand in cte_cols:
                    entity_col = cand
                    break
            if entity_col is None:
                for cand in cte_cols:
                    if cand == "rnk":
                        continue
                    if any(tok in cand for tok in ("_code", "_id", "code", "id", "name")):
                        entity_col = cand
                        break
            if entity_col is None:
                for cand in cte_cols:
                    if cand != "rnk":
                        entity_col = cand
                        break
            if entity_col is None:
                continue

            base_alias = source_table[0].lower() if source_table else "t"
            table_alias = base_alias
            suffix = 2
            while table_alias in used_aliases:
                table_alias = f"{base_alias}{suffix}"
                suffix += 1
            used_aliases.add(table_alias)

            joins_to_add.append(
                f" JOIN {source_table} {table_alias} ON {cte_alias}.{entity_col} = {table_alias}.{entity_col}"
            )
            new_select = re.sub(
                rf'\b{re.escape(cte_alias)}\.{re.escape(col_name)}\b',
                f'{table_alias}.{col_name}',
                new_select,
                flags=re.IGNORECASE,
            )

        if new_select == select_clause and not joins_to_add:
            return sql, changes

        if joins_to_add:
            insert_idx = len(from_tail)
            for kw in ("WHERE", "GROUP BY", "ORDER BY", "LIMIT"):
                idx = self._find_top_level_keyword(from_tail, kw)
                if idx is not None and idx < insert_idx:
                    insert_idx = idx
            from_tail = from_tail[:insert_idx] + "".join(joins_to_add) + " " + from_tail[insert_idx:]

        new_main_sql = f"SELECT {new_select} FROM {from_tail}"
        sql = sql[:main_select_pos] + new_main_sql
        changes.append("Fixed CTE intersection: rewrote main SELECT metric aliases and injected source-table JOINs")
        if job_id:
            self.logger.info(f"[{job_id}]  AUTO-FIX: Corrected CTE intersection metric projection")

        return sql, changes
    def get_stats(self) -> Dict[str, int]:
        """Get normalization statistics"""
        return self.normalization_stats.copy()
    
    def reset_stats(self):
        """Reset statistics"""
        self.normalization_stats = {
            'queries_normalized': 0,
            'changes_made': 0,
            'column_aliases_fixed': 0,
            'table_names_fixed': 0,
            'distinct_injections': 0,
        }


# Global normalizer instance
_normalizer = SQLNormalizer()


def normalize_sql(sql: str, job_id: Optional[str] = None) -> Tuple[str, Dict]:
    """Convenience function for normalization"""
    return _normalizer.normalize(sql, job_id)


def get_normalization_stats() -> Dict[str, int]:
    """Get normalization statistics"""
    return _normalizer.get_stats()
