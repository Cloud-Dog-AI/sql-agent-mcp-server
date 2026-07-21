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
Context Query Tool

Covers: UC-30 through UC-42 (context and metadata management)
Covers: UC-79 through UC-87 (platform ops and lifecycle use cases)

Provides LLM access to detailed database context metadata including:
- Table descriptions and purposes
- Field names (technical, human-readable, and plain English)
- Relationships and join fields
- Keywords and trigger words
- Sample data patterns
"""

import json
from typing import Any, Dict, Optional

from cloud_dog_logging import AppLogger, get_logger
from src.config import get_config
from src.cache.sql_agent_cache import (
    cached_context_query_result,
    ensure_context_query_cache_fingerprint,
    run_sync,
)
from src.utils.platform_storage import exists, read_json


class ContextQueryTool:
    """Tool for querying database context metadata"""
    
    def __init__(
        self,
        logger: Optional[AppLogger] = None,
        config: Optional[Any] = None,
        context_file: Optional[str] = None,
        context_data: Optional[Dict[str, Any]] = None,
    ):
        """
        Initialize Context Query Tool

        Args:
            logger: Optional logger instance
            config: Optional config manager (for initialising ContextStore if needed)
            context_file: Optional explicit context.json path (used by tests/tools)
        """
        self.logger = logger or get_logger(__name__)
        self.config = config
        if self.config is None and not context_file:
            try:
                self.config = get_config()
            except Exception:
                self.config = None
        self.context_file = str(context_file).strip() if context_file else None
        self._context_override = context_data is not None
        self.context_data = context_data
        # Runtime exclude list (optional; configured elsewhere)
        self._exclude_tables = set()
        if not self._context_override:
            self.load_context()
    
    def load_context(self) -> bool:
        """Load context from explicit file override or in-memory ContextStore."""
        try:
            if self.context_file:
                if not exists(self.context_file):
                    self.logger.error(f"CRITICAL: context_file not found: {self.context_file}")
                    return False
                self.context_data = read_json(self.context_file)
                self.logger.info(f" Loaded context from context_file with {len(self.context_data.get('tables', []))} tables")
                return True

            from src.context.context_store import (
                get_default_store,
                get_or_init_default_store,
            )
            try:
                store = get_default_store()
            except Exception:
                # Initialise store from config if provided; does not read from disk.
                cfg = self.config
                if cfg is None:
                    from src.config import get_config
                    cfg = get_config()
                store = get_or_init_default_store(cfg, logger=self.logger)

            global_context = store.get_context()

            if global_context:
                self.context_data = global_context
                self.logger.info(f" Context available with {len(self.context_data.get('tables', []))} tables")
                return True

            self.logger.error("CRITICAL: In-memory context not available (ContextStore not initialised)")
            return False

        except Exception as e:
            self.logger.error(f"Failed to load context: {e}")
            return False
    def get_tool_description(self) -> Dict[str, Any]:
        """
        Get tool description for LLM function calling
        
        Returns:
            Tool description in function calling format
        """
        return {
            "name": "query_database_context",
            "description": """Query detailed database context metadata to understand available tables, fields, and relationships.

This tool provides access to:
- Complete table descriptions and purposes
- All field names with three formats:
  * Technical database field names (e.g., entity identifier columns)
  * Human-readable Title Case names (e.g., 'ISO Code')  
  * Plain English explanations (e.g., 'International standard country code')
- Identified join fields and table relationships
- Keywords and natural language trigger words
- Data patterns, ranges, and formats

Use this tool when you need to:
- Understand what data is available in the database
- Find the correct table for a query
- Identify how to join tables together
- Translate user's natural language to technical field names
- Understand field meanings and data types

Parameters:
- query_type: Type of query ('list_tables', 'table_details', 'field_details', 'relationships', 'search_keywords')
- table_name: Specific table name (optional, for table_details/field_details)
- search_term: Search term for finding relevant tables/fields (optional, for search_keywords)""",
            "parameters": {
                "type": "object",
                "properties": {
                    "query_type": {
                        "type": "string",
                        "enum": ["list_tables", "table_details", "field_details", "relationships", "search_keywords"],
                        "description": "Type of context query to perform"
                    },
                    "table_name": {
                        "type": "string",
                        "description": "Specific table name (optional)"
                    },
                    "search_term": {
                        "type": "string",
                        "description": "Search term for finding relevant tables/fields (optional)"
                    }
                },
                "required": ["query_type"]
            }
        }
    
    def query_context(self, query_type: str, table_name: Optional[str] = None, search_term: Optional[str] = None) -> str:
        """
        Query the database context
        
        Args:
            query_type: Type of query to perform
            table_name: Specific table name (optional)
            search_term: Search term (optional)
            
        Returns:
            Query result as formatted string
        """
        # DEBUG: Log query entry
        self.logger.debug("="*80)
        self.logger.debug("[CONTEXT_QUERY] Query received")
        self.logger.debug(f"[CONTEXT_QUERY] Type: {query_type}")
        self.logger.debug(f"[CONTEXT_QUERY] Table: {table_name}")
        self.logger.debug(f"[CONTEXT_QUERY] Search: {search_term}")

        # Refresh shared runtime context, while a profile-bound agent retains
        # its explicitly supplied database context for the full query.
        if not self._context_override:
            self.load_context()
        
        if not self.context_data:
            self.logger.warning("[CONTEXT_QUERY] Context data not loaded!")
            return "Error: Context data not loaded. Database metadata unavailable."
        
        try:
            if query_type == "list_tables":
                self.logger.debug("[CONTEXT_QUERY] Executing: list_tables")
                generator = self._list_tables

            elif query_type == "table_details":
                if not table_name:
                    self.logger.warning("[CONTEXT_QUERY] Missing table_name for table_details")
                    return "Error: table_name required for table_details query"
                self.logger.debug(f"[CONTEXT_QUERY] Executing: table_details for '{table_name}'")
                generator = lambda: self._get_table_details(table_name)

            elif query_type == "field_details":
                if not table_name:
                    self.logger.warning("[CONTEXT_QUERY] Missing table_name for field_details")
                    return "Error: table_name required for field_details query"
                self.logger.debug(f"[CONTEXT_QUERY] Executing: field_details for '{table_name}'")
                generator = lambda: self._get_field_details(table_name)

            elif query_type == "relationships":
                if table_name:
                    self.logger.debug(f"[CONTEXT_QUERY] Executing: relationships for '{table_name}'")
                    generator = lambda: self._get_table_relationships(table_name)
                else:
                    self.logger.debug("[CONTEXT_QUERY] Executing: all_relationships")
                    generator = self._get_all_relationships

            elif query_type == "search_keywords":
                if not search_term:
                    self.logger.warning("[CONTEXT_QUERY] Missing search_term for search_keywords")
                    return "Error: search_term required for search_keywords query"
                self.logger.debug(f"[CONTEXT_QUERY] Executing: search_keywords for '{search_term}'")
                generator = lambda: self._search_by_keywords(search_term, top_k=5)

            else:
                self.logger.error(f"[CONTEXT_QUERY] Unknown query_type: {query_type}")
                return f"Error: Unknown query_type '{query_type}'"

            fingerprint = run_sync(
                ensure_context_query_cache_fingerprint(
                    config=self.config,
                    context_data=self.context_data,
                    context_file=self.context_file,
                )
            )
            result = run_sync(
                cached_context_query_result(
                    query_type=query_type,
                    table_name=table_name,
                    search_term=search_term,
                    context_hash=str(fingerprint.get("context_hash", "")),
                    model_config_hash=str(fingerprint.get("model_config_hash", "")),
                    prompt_hash=str(fingerprint.get("prompt_hash", "")),
                    generate_fn=generator,
                )
            )
            
            # DEBUG: Log result
            result_len = len(result) if result else 0
            result_preview = result[:200] if result else "None"
            self.logger.debug(f"[CONTEXT_QUERY] Result length: {result_len} chars")
            self.logger.debug(f"[CONTEXT_QUERY] Result preview: {result_preview}...")
            self.logger.debug("[CONTEXT_QUERY] Query completed successfully")
            self.logger.debug("="*80)
            
            return result
        
        except Exception as e:
            self.logger.error(f"[CONTEXT_QUERY] Query failed: {e}")
            import traceback
            self.logger.debug(f"[CONTEXT_QUERY] Traceback: {traceback.format_exc()}")
            return f"Error: Query failed - {str(e)}"
    
    def _list_tables(self) -> str:
        """List all available tables with brief descriptions"""
        all_tables = self.context_data.get('tables', [])
        
        # Filter out disabled tables
        # Filter out string entries (skeleton context) and disabled tables
        tables = [t for t in all_tables if isinstance(t, dict) and t.get('enabled', True) and t.get('name','').lower() not in self._exclude_tables]
        
        result = [f"DATABASE OVERVIEW: {len(tables)} tables available\n"]
        result.append(f"General: {self.context_data.get('general', {}).get('description', 'N/A')}\n")
        result.append("\nAVAILABLE TABLES:")
        
        for table in tables:
            name = table.get('name', 'unknown')
            desc = table.get('description', 'No description')
            columns_dict = table.get('schema', {}).get('columns', {})
            columns = len(columns_dict)
            keywords = ', '.join(table.get('keywords', [])[:5])
            
            result.append(f"\n- {name} ({columns} columns)")
            result.append(f"  Description: {desc[:150]}{'...' if len(desc) > 150 else ''}")
            result.append(f"  Keywords: {keywords}")
        
        return '\n'.join(result)
    
    def _get_table_details(self, table_name: str) -> str:
        """Get detailed information about a specific table"""
        all_tables = self.context_data.get('tables', [])
        
        # Filter out disabled tables
        # Filter out string entries (skeleton context) and disabled tables
        tables = [t for t in all_tables if isinstance(t, dict) and t.get('enabled', True) and t.get('name','').lower() not in self._exclude_tables]
        
        # Respect exclusions explicitly
        if table_name and table_name.strip().lower() in self._exclude_tables:
            return f"Error: Table '{table_name}' is not available (excluded)"

        table = next((t for t in tables if t.get('name') == table_name), None)
        
        # Check if table exists but is disabled
        if not table:
            disabled_table = next((t for t in all_tables if isinstance(t, dict) and t.get('name') == table_name and not t.get('enabled', True)), None)
            if disabled_table:
                return f"Error: Table '{table_name}' is not available (disabled)"
        
        if not table:
            # Try partial match
            table = next((t for t in tables if table_name.lower() in t.get('name', '').lower()), None)
            if not table:
                available = ', '.join([t.get('name', '') for t in tables])
                return f"Error: Table '{table_name}' not found. Available tables: {available}"
        
        result = [f"TABLE: {table.get('name')}"]
        result.append(f"\nDescription: {table.get('description', 'N/A')}")
        result.append(f"\nKeywords: {', '.join(table.get('keywords', []))}")
        result.append(f"Trigger Words: {', '.join(table.get('trigger_words', []))}")
        
        # Schema info
        columns = table.get('schema', {}).get('columns', {})
        col_names = list(columns.keys())
        result.append(f"\nColumns ({len(col_names)}): {', '.join(col_names)}")
        
        # Join fields
        join_fields = table.get('common_join_fields', [])
        if join_fields:
            # Remove duplicates
            unique_joins = list(set(join_fields))
            result.append(f"\nCommon Join Fields: {', '.join(unique_joins)}")
        
        # Relationships
        relationships = table.get('relationships', [])
        if relationships:
            result.append("\nRelationships:")
            for rel in relationships[:5]:  # Limit to first 5
                result.append(f"  - {rel}")
        
        # Temporal Join Requirements - CRITICAL for preventing Cartesian products
        temporal_reqs = table.get('temporal_join_requirements')
        if temporal_reqs:
            result.append("\n  TEMPORAL JOIN WARNING:")
            result.append(f"  Entity Keys: {', '.join(temporal_reqs.get('entity_keys', []))}")
            result.append(f"  Temporal Keys: {', '.join(temporal_reqs.get('temporal_keys', []))}")
            result.append(f"\n  {temporal_reqs.get('join_warning', '')}")
        
        result.append(f"\nAdditional: {table.get('additional', 'N/A')}")
        
        return '\n'.join(result)
    
    def _get_field_details(self, table_name: str) -> str:
        """Get detailed field information for a table"""
        all_tables = self.context_data.get('tables', [])
        
        # Filter out disabled tables
        # Filter out string entries (skeleton context) and disabled tables
        tables = [t for t in all_tables if isinstance(t, dict) and t.get('enabled', True) and t.get('name','').lower() not in self._exclude_tables]
        
        if table_name and table_name.strip().lower() in self._exclude_tables:
            return f"Error: Table '{table_name}' is not available (excluded)"

        table = next((t for t in tables if t.get('name') == table_name), None)
        
        # Check if table exists but is disabled
        if not table:
            disabled_table = next((t for t in all_tables if isinstance(t, dict) and t.get('name') == table_name and not t.get('enabled', True)), None)
            if disabled_table:
                return f"Error: Table '{table_name}' is not available (disabled)"
            return f"Error: Table '{table_name}' not found"
        
        result = [f"FIELDS FOR TABLE: {table.get('name')}\n"]
        
        columns = table.get('schema', {}).get('columns', {})
        field_descriptions = table.get('field_descriptions', {})
        field_readable = table.get('field_names_readable', {})
        field_translations = table.get('field_translations', {})
        
        for field_name, col_info in columns.items():
            field_type = col_info.get('type', 'unknown')
            
            result.append(f"Field: {field_name}")
            result.append(f"  Type: {field_type}")
            
            if field_name in field_readable:
                result.append(f"  Human-Readable: {field_readable[field_name]}")
            
            if field_name in field_translations:
                result.append(f"  Plain English: {field_translations[field_name]}")
            
            if field_name in field_descriptions:
                result.append(f"  Description: {field_descriptions[field_name]}")
            
            # Check for fuzzy match requirement
            fuzzy_match = col_info.get('fuzzy_match', {})
            if fuzzy_match.get('enabled'):
                strategy = fuzzy_match.get('strategy', 'contains')
                reason = fuzzy_match.get('reason', 'entity name variations')
                result.append("")
                result.append(f"    FUZZY MATCH: Use LIKE operator (strategy: {strategy})")
                result.append(f"  Reason: {reason}")
                result.append("")
            
            # Add field-specific semantic interpretation if available
            field_scale_info = self._get_field_scale_interpretation(table, field_name)
            if field_scale_info:
                result.append("")
                result.append("    SEMANTIC INTERPRETATION:")
                result.append(f"  Scale: {field_scale_info.get('min', '0')} ({field_scale_info.get('min_meaning', 'worst')}) to {field_scale_info.get('max', '100')} ({field_scale_info.get('max_meaning', 'best')})")
                result.append(f"  Direction: {'Higher = better, Lower = worse' if field_scale_info.get('direction') == 'higher_is_better' else 'Lower = better, Higher = worse'}")
                result.append("")
                result.append("  Query Guidance:")
                if field_scale_info.get('direction') == 'higher_is_better':
                    result.append(f"    - 'most [negative]' → ORDER BY {field_name} ASC")
                    result.append(f"    - 'least [negative]' / 'lowest level of [negative]' → ORDER BY {field_name} DESC")
                    result.append(f"    - '[negative] above X' → WHERE {field_name} < X")
                    result.append(f"    - '[negative] below X' → WHERE {field_name} > X")
                else:
                    result.append(f"    - 'most [negative]' → ORDER BY {field_name} DESC")
                    result.append(f"    - 'least [negative]' / 'lowest level of [negative]' → ORDER BY {field_name} ASC")
                    result.append(f"    - '[negative] above X' → WHERE {field_name} > X")
                    result.append(f"    - '[negative] below X' → WHERE {field_name} < X")
            
            result.append("")  # Blank line between fields
        
        # Temporal Join Requirements - CRITICAL
        temporal_reqs = table.get('temporal_join_requirements')
        if temporal_reqs:
            result.append("\n" + "="*70)
            result.append("  TEMPORAL JOIN REQUIREMENT:")
            result.append("="*70)
            join_keys = temporal_reqs.get('entity_keys', [])
            temporal_keys = temporal_reqs.get('temporal_keys', [])
            result.append(f"Join Keys: {', '.join(join_keys)}")
            result.append(f"Temporal Keys: {', '.join(temporal_keys)}")
            result.append(f"\n{temporal_reqs.get('join_warning', '')}")
            result.append("="*70 + "\n")
        
        return '\n'.join(result)
    
    def _get_field_scale_interpretation(self, table: Dict[str, Any], field_name: str) -> Optional[Dict[str, Any]]:
        """
        Get scale interpretation for a specific field
        
        Args:
            table: Table dictionary
            field_name: Field name to check
            
        Returns:
            Scale interpretation dictionary or None
        """
        import re
        
        field_descriptions = table.get('field_descriptions', {}) or {}
        field_translations = table.get('field_translations', {}) or {}
        table_name = str(table.get('name', '') or '').lower()
        field_lower = str(field_name or '').lower()
        field_tokens = set(part for part in field_lower.split('_') if part)
        desc = " ".join(
            part.strip()
            for part in [
                table.get('description', ''),
                field_descriptions.get(field_name, ''),
                field_translations.get(field_name, ''),
            ]
            if isinstance(part, str) and part.strip()
        )

        # Some AT profiles exercise partially enriched context caches where
        # who_obesity arrives without descriptions. The field name still tells us
        # this is a 0-100 prevalence percentage where lower values are better.
        is_obesity_percentage_field = (
            field_lower.startswith("percent_of_population_that_are_obese_bmi_gt_30_")
            or (
                'percent' in field_tokens
                and ('obese' in field_tokens or 'obesity' in field_tokens)
            )
            or (table_name == 'who_obesity' and 'percent' in field_tokens)
        )
        if is_obesity_percentage_field:
            return {
                'min': '0',
                'max': '100',
                'min_meaning': 'lowest obesity prevalence',
                'max_meaning': 'highest obesity prevalence',
                'direction': 'lower_is_better',
            }

        if not desc:
            return None
        
        # Extract scale info from description
        # Match: "scale from X (meaning) to Y (meaning)", "ranging from X (meaning) to Y (meaning)", etc.
        scale_pattern = r'(?:scale|rating|rated|ranked|ranging|scores?\s+ranging|scores?\s+from).*?(?:of|from)\s+(\d+)\s*\(([^)]+)\)\s+to\s+(\d+)\s*\(([^)]+)\)'
        match = re.search(scale_pattern, desc, re.IGNORECASE)
        
        if match:
            min_val, min_meaning, max_val, max_meaning = match.groups()
            
            # Determine direction
            max_lower = max_meaning.lower()
            if any(word in max_lower for word in ['clean', 'good', 'best', 'high', 'better']):
                direction = 'higher_is_better'
            else:
                direction = 'lower_is_better'
            
            # Check if this field is likely the primary metric
            # For corruption_perceptions_index table, the field corruption_perception_index is the metric
            table_name = table.get('name', '').lower()
            field_lower = field_name.lower()
            table_name_no_underscore = table_name.replace('_', '')
            field_name_no_underscore = field_lower.replace('_', '')
            
            # Check if field name matches table name (handle singular/plural)
            # e.g., corruption_perceptions_index -> corruption_perception_index
            # CRITICAL: Must match main index field, not row_index or other fields
            table_keywords = set(table_name.split('_'))
            field_keywords = set(field_lower.split('_'))
            common_keywords = table_keywords & field_keywords
            
            # Exclude generic fields (row_index, id, etc.)
            generic_fields = {'row', 'index', 'id', 'key', 'pk'}
            is_generic = len(field_keywords - generic_fields) == 0 or field_lower in ['row_index', 'id', 'pk']
            
            # Match if: field matches table name OR has 2+ common meaningful words (excluding generic)
            if not is_generic and (field_name_no_underscore in table_name_no_underscore or 
                table_name_no_underscore in field_name_no_underscore or
                len(common_keywords - generic_fields) >= 2):
                return {
                    'min': min_val,
                    'max': max_val,
                    'min_meaning': min_meaning.strip(),
                    'max_meaning': max_meaning.strip(),
                    'direction': direction
                }
            
            # Check if field name contains key terms from scale description
            desc_lower = desc.lower()
            
            # For corruption_perceptions_index: field is "corruption_perception_index" or similar
            # Check if field contains main terms from table name
            table_keywords = set(table_name.split('_'))
            field_keywords = set(field_lower.split('_'))
            if len(table_keywords & field_keywords) >= 2:  # At least 2 common words
                return {
                    'min': min_val,
                    'max': max_val,
                    'min_meaning': min_meaning.strip(),
                    'max_meaning': max_meaning.strip(),
                    'direction': direction
                }
            
            # Fallback: check if field contains index/score/rating terms
            if ('corruption' in desc_lower and ('corruption' in field_lower or 'index' in field_lower or 'cpi' in field_lower)) or \
               ('index' in field_lower and 'index' in table_name) or \
               ('score' in field_lower and 'score' in table_name) or \
               ('rating' in field_lower and 'rating' in table_name):
                return {
                    'min': min_val,
                    'max': max_val,
                    'min_meaning': min_meaning.strip(),
                    'max_meaning': max_meaning.strip(),
                    'direction': direction
                }
            
            # For ituc_global_workers_rights_index_2024: check for workers rights or index fields
            if 'workers rights' in desc_lower or 'workers_rights' in desc_lower:
                if 'workers' in field_lower or 'rights' in field_lower or 'index' in field_lower:
                    return {
                        'min': min_val,
                        'max': max_val,
                        'min_meaning': min_meaning.strip(),
                        'max_meaning': max_meaning.strip(),
                        'direction': direction
                    }
            
            # For fragile_state_index: field might be "fragile_state_index" or similar
            if 'fragile' in desc_lower and ('fragile' in field_lower or 'index' in field_lower):
                return {
                    'min': min_val,
                    'max': max_val,
                    'min_meaning': min_meaning.strip(),
                    'max_meaning': max_meaning.strip(),
                    'direction': direction
                }
            
            # For physical_activity_inactivity: field might be "inactivity" or "percentage"
            if 'inactivity' in desc_lower and ('inactivity' in field_lower or 'percent' in field_lower):
                return {
                    'min': min_val,
                    'max': max_val,
                    'min_meaning': min_meaning.strip(),
                    'max_meaning': max_meaning.strip(),
                    'direction': direction
                }
        
        # Check for simple scale patterns
        simple_pattern = r'rated on a scale of (\d+) to (\d+)'
        match = re.search(simple_pattern, desc, re.IGNORECASE)
        if match:
            min_val, max_val = match.groups()
            if 'lowest intensity' in desc.lower():
                direction = 'lower_is_better'
            else:
                direction = 'higher_is_better'
            
            # Check if field matches table purpose
            table_name = table.get('name', '')
            if 'fragile' in table_name.lower() and ('fragile' in field_name.lower() or 'index' in field_name.lower()):
                return {
                    'min': min_val,
                    'max': max_val,
                    'direction': direction
                }

        # Match field-level guidance like:
        # "with 0=highly corrupt and 100=very clean"
        equals_pattern = r'(\d+)\s*=\s*([^,.;()]+?)\s+and\s+(\d+)\s*=\s*([^,.;()]+?)(?:[.,;()]|$)'
        match = re.search(equals_pattern, desc, re.IGNORECASE)
        if match:
            min_val, min_meaning, max_val, max_meaning = match.groups()
            max_lower = max_meaning.lower()
            direction = 'higher_is_better' if any(
                word in max_lower for word in ['clean', 'good', 'best', 'high', 'better']
            ) else 'lower_is_better'

            table_name = table.get('name', '').lower()
            field_lower = field_name.lower()
            if (
                'corrupt' in field_lower
                or 'cpi' in field_lower
                or ('corrupt' in table_name and 'index' in field_lower)
            ):
                return {
                    'min': min_val,
                    'max': max_val,
                    'min_meaning': min_meaning.strip(),
                    'max_meaning': max_meaning.strip(),
                    'direction': direction,
                }

        # Check for percentage scales
        if '%' in desc or 'percent' in desc.lower():
            if 'inactivity' in desc.lower():
                direction = 'lower_is_better'
            else:
                direction = 'higher_is_better'
            
            if 'inactivity' in field_name.lower() or 'percent' in field_name.lower():
                return {
                    'min': '0',
                    'max': '100',
                    'direction': direction
                }
        
        return None
    
    def _get_table_relationships(self, table_name: str) -> str:
        """Get relationships for a specific table"""
        tables = self.context_data.get('tables', [])
        table = next((t for t in tables if t.get('name') == table_name), None)
        
        if not table:
            return f"Error: Table '{table_name}' not found"
        
        result = [f"RELATIONSHIPS FOR: {table.get('name')}\n"]
        
        join_fields = list(set(table.get('common_join_fields', [])))  # Remove duplicates
        if join_fields:
            result.append(f"Can join using: {', '.join(join_fields)}")
        
        relationships = table.get('relationships', [])
        if relationships:
            result.append("\nRelationship Details:")
            for rel in relationships:
                result.append(f"  - {rel}")
        else:
            result.append("No documented relationships")
        
        # Temporal Join Requirements - CRITICAL
        temporal_reqs = table.get('temporal_join_requirements')
        if temporal_reqs:
            result.append("\n" + "="*70)
            result.append("  TEMPORAL JOIN WARNING:")
            result.append("="*70)
            result.append(f"Entity Keys: {', '.join(temporal_reqs.get('entity_keys', []))}")
            result.append(f"Temporal Keys: {', '.join(temporal_reqs.get('temporal_keys', []))}")
            result.append(f"\n{temporal_reqs.get('join_warning', '')}")
            result.append("="*70)
        
        return '\n'.join(result)
    
    def _get_all_relationships(self) -> str:
        """Get overview of all table relationships"""
        tables = [t for t in self.context_data.get('tables', []) if t.get('enabled', True) and t.get('name','').lower() not in self._exclude_tables]
        
        # Collect join fields
        join_field_usage = {}
        for table in tables:
            table_name = table.get('name')
            join_fields = set(table.get('common_join_fields', []))
            for field in join_fields:
                if field not in join_field_usage:
                    join_field_usage[field] = []
                join_field_usage[field].append(table_name)
        
        result = ["DATABASE RELATIONSHIPS OVERVIEW\n"]
        result.append("Common Join Fields:")
        
        for field, tables_list in sorted(join_field_usage.items(), key=lambda x: len(x[1]), reverse=True):
            result.append(f"\n{field}: Used in {len(tables_list)} tables")
            result.append(f"  Tables: {', '.join(tables_list[:10])}{'...' if len(tables_list) > 10 else ''}")
        
        return '\n'.join(result)
    
    def _search_by_keywords(self, search_term: str, top_k: Optional[int] = None) -> str:
        """
        Search for tables/fields by keywords
        
        Handles multi-word phrases by splitting into individual words
        and matching ANY word (e.g., "air pollution" → matches "air" OR "pollution")
        
        Args:
            search_term: Search term to match
            top_k: Optional limit on number of results (default: all matches)
        """
        # Determine configured search language from the shared config adapter.
        search_language = "en"
        try:
            from src.config import get_config

            cfg = get_config()
            cfg_lang = (cfg.get("languages.default") or cfg.get("search.language") or "").strip()
            if cfg_lang:
                search_language = cfg_lang
        except Exception:
            pass

        all_tables = self.context_data.get('tables', [])
        
        # Filter out disabled and excluded tables
        # Filter out string entries (skeleton context) and disabled tables
        tables = [t for t in all_tables if isinstance(t, dict) and t.get('enabled', True) and t.get('name','').lower() not in self._exclude_tables]
        
        search_lower = search_term.lower()
        
        # Canonicalisation helpers for fuzzy matching
        import re
        import unicodedata

        def strip_accents(text: str) -> str:
            # Make matching accent-insensitive (e.g. "corrupción" == "corrupcion")
            return ''.join(ch for ch in unicodedata.normalize('NFKD', text or '') if not unicodedata.combining(ch))

        def canonical_tokens(text: str) -> list:
            # Unicode-aware tokenisation (exclude underscore so identifiers split into words).
            # Normalise accents so users can search with/without diacritics.
            normalised = strip_accents((text or '').lower())
            tokens = re.findall(r"[^\W_]+", normalised, flags=re.UNICODE)

            cjk_sequences = re.findall(r"[\u3400-\u9fff]+", normalised)
            for seq in cjk_sequences:
                if seq not in tokens:
                    tokens.append(seq)
                for n in (2, 3):
                    if len(seq) >= n:
                        tokens.extend(seq[i:i + n] for i in range(len(seq) - n + 1))

            cleaned = []
            for token in tokens:
                if len(token) > 3 and token.endswith('s') and token.isascii():
                    token = token[:-1]
                if token:
                    cleaned.append(token)
            return cleaned
        
        def canonical_join(tokens: list) -> str:
            return ''.join(tokens)
        
        # Basic synonyms/abbreviations map (extendable)
        SYN_MAP = {
            'male': ['sex', 'gender', 'men'],
            'female': ['sex', 'gender', 'women'],
            'sex': ['gender'],
            'gender': ['sex'],
            'iso': ['code', 'countrycode', 'iso3', 'alpha3'],
            'iso3': ['iso', 'alpha3'],
            'alpha3': ['iso', 'iso3'],
            'pm25': ['pollution', 'airpollution'],
            'air': ['pollution', 'airpollution'],
            'pollution': ['air', 'airpollution'],
            # Spanish accent-insensitive mappings
            'corrupcion': ['corruption', 'cpi', 'corrupt'],
            'korupcja': ['corruption', 'cpi', 'corrupt'],
            'korupcji': ['korupcja', 'corruption', 'cpi', 'corrupt'],
            'kraj': ['country', 'countries'],
            'kraje': ['kraj', 'country', 'countries'],
            # German accent-insensitive mappings (e.g., "Glück" -> "gluck")
            'gesundheit': ['health', 'healthy', 'life', 'lifeexpectancy', 'uhc'],
            'gluck': ['happiness', 'happy', 'wellbeing', 'well-being'],
            'korruption': ['corruption', 'cpi', 'corrupt'],
            # Chinese discovery mappings
            '国家': ['country', 'countries'],
            '腐败': ['corruption', 'cpi', 'corrupt'],
            '腐敗': ['corruption', 'cpi', 'corrupt'],
            '最低': ['lowest', 'low'],
            '程度': ['level', 'score', 'index'],
        }
        
        # Normalise common numeric tokens (e.g., PM2.5 -> PM25) before tokenisation
        search_lower = re.sub(r"\bpm\s*2\.?5\b", "pm25", search_lower)
        
        # Split multi-word search terms into individual words and expand synonyms
        base_words = [w.strip() for w in canonical_tokens(search_lower) if w.strip()]
        expanded_words = set(base_words)
        for w in base_words:
            for syn in SYN_MAP.get(w, []):
                expanded_words.add(syn)
        search_words = list(expanded_words)
        
        matches = []
        
        # Search in table names, descriptions, keywords, and trigger words
        for table in tables:
            table_name = table.get('name', '')
            score = 0
            reasons = []
            
            # Gather alias pools for fields
            columns = table.get('schema', {}).get('columns', {})
            if isinstance(columns, dict):
                field_names = list(columns.keys())
            elif isinstance(columns, list):
                field_names = [c.get('name', '') for c in columns if isinstance(c, dict)]
            else:
                field_names = []
            
            # Alternative names from schema (if present)
            alt_names = []
            if isinstance(columns, dict):
                for col_name, col_info in columns.items():
                    if isinstance(col_info, dict) and 'alternative_names' in col_info:
                        alt_list = col_info.get('alternative_names') or []
                        alt_names.extend([str(a) for a in alt_list if isinstance(a, str)])
            
            # Human-readable and translations from enrichment
            field_readable = table.get('field_names_readable', {}) or {}
            field_translations = table.get('field_translations', {}) or {}
            readable_vals = [v for v in field_readable.values() if isinstance(v, str)]
            translation_vals = [v for v in field_translations.values() if isinstance(v, str)]

            # Multi-language/i18n pools (optional; context data may include language-specific keywords/descriptions)
            i18n = table.get('i18n', {}) or {}
            i18n_block = {}
            if isinstance(i18n, dict) and search_language and isinstance(i18n.get(search_language), dict):
                i18n_block = i18n.get(search_language) or {}

            # Always include i18n keywords/trigger words from ALL languages so non-English queries
            # can still discover tables without requiring a configured search_language.
            i18n_keywords_all: list[str] = []
            i18n_trigger_words_all: list[str] = []
            if isinstance(i18n, dict):
                for _lang, blk in i18n.items():
                    if not isinstance(blk, dict):
                        continue
                    if isinstance(blk.get('keywords'), list):
                        i18n_keywords_all.extend([x for x in blk.get('keywords', []) if isinstance(x, str)])
                    if isinstance(blk.get('trigger_words'), list):
                        i18n_trigger_words_all.extend([x for x in blk.get('trigger_words', []) if isinstance(x, str)])

            i18n_description = i18n_block.get('description', '') if isinstance(i18n_block.get('description', ''), str) else ''
            i18n_field_readable = i18n_block.get('field_names_readable', {}) if isinstance(i18n_block.get('field_names_readable', {}), dict) else {}
            i18n_field_translations = i18n_block.get('field_translations', {}) if isinstance(i18n_block.get('field_translations', {}), dict) else {}
            i18n_readable_vals = [v for v in i18n_field_readable.values() if isinstance(v, str)]
            i18n_translation_vals = [v for v in i18n_field_translations.values() if isinstance(v, str)]
            
            # Build canonical strings for fuzzy compare pools
            def any_match_in_texts(words: list, texts: list, base_weight: float) -> float:
                local = 0.0
                for txt in texts:
                    txt_tokens = canonical_tokens(txt)
                    txt_canon = canonical_join(txt_tokens)
                    # full canon containment
                    if any(canonical_join(canonical_tokens(w)) in txt_canon for w in words):
                        local += base_weight
                        continue
                    # token overlap (partial)
                    txt_set = set(txt_tokens)
                    overlap = len(txt_set.intersection(set(words)))
                    if overlap > 0:
                        local += base_weight * min(1.0, overlap / max(1, len(words))) * 0.8
                return local
            
            # Check table name (try both full phrase and individual words)
            name_weight = any_match_in_texts(search_words, [table_name], 10)
            if name_weight > 0:
                score += name_weight
                reasons.append("name match")
             
            # Check description (try both full phrase and individual words)
            description = table.get('description', '')
            if i18n_description and search_language.lower() != "en":
                description = f"{description}\n{i18n_description}"
            desc_weight = any_match_in_texts(search_words, [description], 5)
            if desc_weight > 0:
                score += desc_weight
                reasons.append("description")
             
            # Check keywords
            keywords = (table.get('keywords', []) or []) + (i18n_keywords_all or [])
            kw_weight = any_match_in_texts(search_words, keywords, 8)
            if kw_weight > 0:
                score += kw_weight
                reasons.append("keywords")
             
            # Check trigger words
            trigger_words = (table.get('trigger_words', []) or []) + (i18n_trigger_words_all or [])
            tw_weight = any_match_in_texts(search_words, trigger_words, 7)
            if tw_weight > 0:
                score += tw_weight
                reasons.append("trigger words")
             
            # Check field names and aliases/readables/translations/alternatives
            fields_weight = any_match_in_texts(search_words, field_names, 6)
            if fields_weight > 0:
                score += fields_weight
                reasons.append("field names")
            alias_weight = any_match_in_texts(
                search_words,
                alt_names + readable_vals + translation_vals + i18n_readable_vals + i18n_translation_vals,
                6,
            )
            if alias_weight > 0:
                score += alias_weight
                reasons.append("field aliases")

            # If the query is obesity-focused, boost tables with obesity signals
            if any(w.startswith("obes") or w == "bmi" for w in search_words):
                obesity_haystack = " ".join([
                    table_name,
                    description,
                    " ".join([str(k) for k in (keywords or [])]),
                    " ".join([str(k) for k in (trigger_words or [])]),
                ]).lower()
                if "obes" in obesity_haystack or "bmi" in obesity_haystack:
                    score += 120
                    reasons.append("obesity boost")

            # If the query is happiness-focused, boost happiness tables
            if any(w.startswith("happi") or w in ("wellbeing", "well-being") for w in search_words):
                happiness_haystack = " ".join([
                    table_name,
                    description,
                    " ".join([str(k) for k in (keywords or [])]),
                    " ".join([str(k) for k in (trigger_words or [])]),
                ]).lower()
                if "happi" in happiness_haystack or "well-being" in happiness_haystack or "wellbeing" in happiness_haystack:
                    score += 80
                    reasons.append("happiness boost")

            # If the query is corruption-focused, boost corruption tables
            if any(w.startswith("corrupt") or w == "cpi" for w in search_words):
                corruption_haystack = " ".join([
                    table_name,
                    description,
                    " ".join([str(k) for k in (keywords or [])]),
                    " ".join([str(k) for k in (trigger_words or [])]),
                ]).lower()
                if "corrupt" in corruption_haystack or "cpi" in corruption_haystack:
                    score += 80
                    reasons.append("corruption boost")
             
            if score > 0:
                matches.append({
                    'table': table_name,
                    'score': score,
                    'reasons': reasons,
                    'description': description[:150]
                })
         
        if not matches:
            return f"No tables found matching '{search_term}'"
         
        # Sort by score
        matches.sort(key=lambda x: x['score'], reverse=True)
        
        # Apply top_k limit if specified
        display_limit = top_k if top_k else 10  # Default to 10 if not specified
         
        result = [f"SEARCH RESULTS FOR: '{search_term}'\n"]
        result.append(f"Found {len(matches)} matching table(s), showing top {min(display_limit, len(matches))}:\n")
         
        for match in matches[:display_limit]:
            result.append(f"Table: {match['table']} (relevance: {int(match['score'])})")
            result.append(f"  Matched: {', '.join(sorted(set(match['reasons'])))}")
            result.append(f"  Description: {match['description']}{'...' if len(match['description']) >= 150 else ''}")
            result.append("")
         
        return '\n'.join(result)


def get_context_query_function_for_llm() -> Dict[str, Any]:
    """
    Get function definition for LLM function calling
    
    Returns:
        Function definition dictionary
    """
    tool = ContextQueryTool()
    return tool.get_tool_description()
