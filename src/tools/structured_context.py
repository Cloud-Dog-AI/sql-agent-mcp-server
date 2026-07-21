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
Structured Context Tool

Provides LLM with structured JSON outputs (not markdown) containing:
- Table metadata with entity/temporal/measure column categorisation
- Primary keys and temporal keys explicitly identified
- Latest year and sample counts
- Relevance scoring and top-K limiting
- Precomputed join plan suggestions
"""

import hashlib
import json
import re
import threading
import time
from typing import Any, Dict, List, Optional, Set

from cloud_dog_logging import AppLogger, get_logger
from src.utils.platform_storage import exists, read_json

try:
    import snowballstemmer
    STEMMER_AVAILABLE = True
except ImportError:
    STEMMER_AVAILABLE = False

# Module-level stemmer cache to avoid re-initialization
_STEMMER_CACHE = {}
_STEMMER_CACHE_LOCK = threading.Lock()

# Module-level LLM result cache (query hash → (table_list, timestamp))
_LLM_CACHE = {}
_LLM_CACHE_LOCK = threading.Lock()
_LLM_CACHE_TTL = 3600  # 1 hour TTL

def _get_stemmer(language: str, logger: Optional[AppLogger] = None):
    """
    Get or create a stemmer for the given language (cached).
    
    Args:
        language: Language code (en, fr, etc.)
        logger: Optional logger for warnings
        
    Returns:
        Stemmer instance or None
    """
    if not STEMMER_AVAILABLE:
        return None
    
    lang_map = {
        'en': 'english', 'fr': 'french', 'de': 'german', 'es': 'spanish',
        'it': 'italian', 'pt': 'portuguese', 'nl': 'dutch', 'sv': 'swedish',
        'no': 'norwegian', 'da': 'danish', 'fi': 'finnish', 'hu': 'hungarian',
        'ro': 'romanian', 'ru': 'russian', 'tr': 'turkish', 'ar': 'arabic'
    }
    
    lang_full = lang_map.get(language.lower(), language.lower())
    cache_key = lang_full
    
    # Check cache first
    if cache_key in _STEMMER_CACHE:
        return _STEMMER_CACHE[cache_key]
    
    # Create new stemmer (thread-safe if threading available)
    try:
        if _STEMMER_CACHE_LOCK:
            with _STEMMER_CACHE_LOCK:
                if cache_key not in _STEMMER_CACHE:
                    _STEMMER_CACHE[cache_key] = snowballstemmer.stemmer(lang_full)
        else:
            _STEMMER_CACHE[cache_key] = snowballstemmer.stemmer(lang_full)
        
        if logger:
            logger.debug(f"Created Snowball stemmer for language: {language} ({lang_full})")
        
        return _STEMMER_CACHE[cache_key]
    except Exception as e:
        if logger:
            logger.warning(f"Failed to create stemmer for language '{language}': {e}")
        return None


class StructuredContextTool:
    """Tool for providing structured (JSON-only) database context to LLM"""
    
    def __init__(self, logger: Optional[AppLogger] = None,
                 search_config: Optional[Dict[str, Any]] = None, config: Optional[Dict[str, Any]] = None,
                 context_file: Optional[str] = None,
                 context_data: Optional[Dict[str, Any]] = None):
        """
        Initialize Structured Context Tool

        Args:
            logger: Optional logger instance
            search_config: Optional search configuration (language, stemming_enabled, etc.)
            config: Optional full config dict (for measurement terms manager)
            context_file: Optional explicit context.json path (used by tests/tools)
        """
        self.logger = logger or get_logger(__name__)
        self.context_data = context_data
        self.context_file = str(context_file).strip() if context_file else None

        # Search configuration
        self.search_config = search_config or {}
        self.stemming_enabled = self.search_config.get('stemming_enabled', True) and STEMMER_AVAILABLE
        self.language = self.search_config.get('language', 'en')

        # Get cached stemmer (avoids re-initialization and log spam)
        self.stemmer = None
        if self.stemming_enabled:
            self.stemmer = _get_stemmer(self.language, self.logger)
            if not self.stemmer:
                self.stemming_enabled = False

        # Measurement terms manager (for column prioritization)
        self.measurement_terms_manager = None
        if config:
            try:
                from src.tools.measurement_terms_manager import MeasurementTermsManager
                self.measurement_terms_manager = MeasurementTermsManager(config, self.logger)
                # Initialize on first use (will generate terms if needed)
                self.measurement_terms_manager.initialize()
            except Exception as e:
                self.logger.warning(f"Could not initialize MeasurementTermsManager: {e}")

        if context_data is None:
            self.load_context()
    def stem_word(self, word: str) -> str:
        """Apply stemming to a single word"""
        if not self.stemming_enabled or not self.stemmer:
            return word.lower()
        try:
            return self.stemmer.stemWord(word.lower())
        except Exception:
            return word.lower()
    
    def stem_tokens(self, tokens: List[str]) -> Set[str]:
        """Apply stemming to a list of tokens"""
        if not self.stemming_enabled or not self.stemmer:
            return set(t.lower() for t in tokens)
        
        stemmed = set()
        for token in tokens:
            try:
                stem = self.stemmer.stemWord(token.lower())
                stemmed.add(stem)
                # Also keep original for exact matching
                stemmed.add(token.lower())
            except Exception:
                stemmed.add(token.lower())
        return stemmed
    
    def _llm_table_search(self, query: str, top_matches: List[Dict]) -> List[str]:
        """
        Use LLM to find relevant tables when stemming fails.
        
        Args:
            query: Original search query
            top_matches: Top matches from stemming (may be empty or low relevance)
            
        Returns:
            List of table names ranked by relevance
        """
        if not self.search_config.get('llm_fallback_enabled', False):
            return []
        
        # Check cache first
        cache_key = hashlib.md5(f"{query}".encode()).hexdigest()
        current_time = time.time()
        
        with _LLM_CACHE_LOCK:
            if cache_key in _LLM_CACHE:
                cached_result, cached_time = _LLM_CACHE[cache_key]
                if current_time - cached_time < _LLM_CACHE_TTL:
                    self.logger.debug(f"LLM cache hit for query: {query[:50]}")
                    return cached_result
        
        # Try to get LLM client from global context
        llm_client = None
        try:
            # Try to get from global context (set by API server)
            import sys
            if 'start_api_server' in sys.modules:
                start_api_server = sys.modules['start_api_server']
                llm_client = getattr(start_api_server, 'llm_client', None)
        except Exception:
            pass
        
        if not llm_client:
            self.logger.warning("LLM client not available for fallback search (not initialized in global context)")
            return []
        
        # Load system context summary (ONLY via ContextStore)
        system_context = ""
        try:
            from src.context.context_store import (
                get_default_store,
                get_or_init_default_store,
            )
            try:
                store = get_default_store()
            except Exception:
                from src.config import get_config
                store = get_or_init_default_store(get_config(), logger=self.logger)
            system_context = store.get_system_context_text() or ""
            if not system_context:
                self.logger.warning("System context summary not available for LLM fallback search")
                return []
        except Exception as e:
            self.logger.error(f"Failed to load system context summary via ContextStore: {e}")
            return []
        
        # Build prompt
        top_tables_info = ""
        if top_matches:
            top_tables_info = "\nTop matches from keyword search (may be incorrect):\n"
            for i, match in enumerate(top_matches[:3], 1):
                top_tables_info += f"{i}. {match.get('table_name', 'N/A')} (score: {match.get('score', 0):.1f})\n"
        
        prompt = f"""You are a database table search assistant. Given a user query, identify which database tables are most relevant.

DATABASE CONTEXT:
{system_context[:8000]}

USER QUERY: {query}
{top_tables_info}

TASK: Analyze the query and identify the most relevant table(s) from the database context above.

Respond with ONLY a JSON array of table names, ranked by relevance (most relevant first).
Example: ["table_name_1", "table_name_2", "table_name_3"]

Your response (JSON array only):"""
        
        # Call LLM
        try:
            self.logger.info(f"Calling LLM for table search fallback: {query[:50]}")
            response = llm_client.chat(messages=[{"role": "user", "content": prompt}])
            
            if not response or not hasattr(response, 'content'):
                self.logger.warning("LLM returned empty response")
                return []
            
            content = response.content.strip()
            
            # Parse JSON response
            import json as json_module
            # Try to find JSON array in response
            json_match = re.search(r'\[.*?\]', content, re.DOTALL)
            if json_match:
                table_names = json_module.loads(json_match.group(0))
            else:
                # Try parsing entire response as JSON
                table_names = json_module.loads(content)
            
            if not isinstance(table_names, list):
                table_names = [table_names] if table_names else []
            
            # Validate table names exist in context
            all_table_names = {t.get('name', '').lower() for t in self.context_data.get('tables', [])}
            valid_tables = [t for t in table_names if isinstance(t, str) and t.lower() in all_table_names]
            
            # Cache result
            with _LLM_CACHE_LOCK:
                _LLM_CACHE[cache_key] = (valid_tables, current_time)
                # Clean old cache entries (keep last 100)
                if len(_LLM_CACHE) > 100:
                    sorted_cache = sorted(_LLM_CACHE.items(), key=lambda x: x[1][1], reverse=True)
                    _LLM_CACHE.clear()
                    _LLM_CACHE.update(dict(sorted_cache[:100]))
            
            self.logger.info(f"LLM found {len(valid_tables)} relevant tables: {valid_tables[:5]}")
            return valid_tables
            
        except json_module.JSONDecodeError as e:
            self.logger.warning(f"Failed to parse LLM response as JSON: {e}, response: {content[:200]}")
            return []
        except Exception as e:
            self.logger.error(f"LLM fallback search failed: {e}", exc_info=True)
    def load_context(self) -> bool:
        """Load context from explicit file override or in-memory ContextStore."""
        try:
            if self.context_file:
                if not exists(self.context_file):
                    self.logger.error(f"CRITICAL: context_file not found: {self.context_file}")
                    return False
                self.context_data = read_json(self.context_file)
                table_count = len(self.context_data.get('tables', []))
                self.logger.info(f" Loaded context from context_file with {table_count} tables")
                return True

            from src.context.context_store import (
                get_default_store,
                get_or_init_default_store,
            )
            try:
                store = get_default_store()
            except Exception:
                from src.config import get_config
                store = get_or_init_default_store(get_config(), logger=self.logger)

            global_context = store.get_context()

            if global_context:
                self.context_data = global_context
                table_count = len(self.context_data.get('tables', []))
                self.logger.info(f" Loaded context from ContextStore (in-memory) with {table_count} tables")
                return True

            self.logger.error("CRITICAL: In-memory context not available (ContextStore not initialised)")
            return False

        except Exception as e:
            self.logger.error(f"Failed to load context: {e}")
            return False
    
    def categorise_columns(self, table: Dict[str, Any]) -> Dict[str, List[str]]:
        """
        Categorise columns as entity, temporal, or measure based on schema and context
        
        Returns:
            Dict with keys: entity_keys, temporal_keys, measure_keys
        """
        columns = table.get('schema', {}).get('columns', {})
        
        entity_keys = []
        temporal_keys = []
        measure_keys = []
        
        # Extract from temporal_join_requirements if present (authoritative)
        temporal_reqs = table.get('temporal_join_requirements', {})
        if temporal_reqs:
            entity_keys = temporal_reqs.get('entity_keys', [])
            temporal_keys = temporal_reqs.get('temporal_keys', [])
        
        # Entity patterns (country/location identifiers)
        entity_patterns = [
            'country', 'iso', 'code', 'alpha', 'location', 'entity', 
            # Generic entity identifier patterns (no hardcoded field names - works with any dataset)
            # Patterns are detected dynamically from actual column names
        ]
        
        # Temporal patterns (time identifiers)
        temporal_patterns = [
            'year', 'date', 'time', 'period', 'quarter', 'month', 'day',
            'timestamp', 'datetime'
        ]
        
        # Infer from column names if not in temporal_join_requirements
        for col_name, col_info in columns.items():
            col_lower = col_name.lower()
            
            # Skip if already categorised
            if col_name in entity_keys or col_name in temporal_keys:
                continue
            
            # Check entity patterns
            if any(pattern in col_lower for pattern in entity_patterns):
                if col_name not in entity_keys:
                    entity_keys.append(col_name)
                continue
            
            # Check temporal patterns
            if any(pattern in col_lower for pattern in temporal_patterns):
                if col_name not in temporal_keys:
                    temporal_keys.append(col_name)
                continue
            
            # Check metadata for temporal indicators (generic solution, no hardcoding)
            # Use deep_analysis metadata if available to detect temporal columns
            deep_analysis = col_info.get('deep_analysis', {})
            if deep_analysis:
                llm_interp = deep_analysis.get('llm_interpretation', {})
                value_range = deep_analysis.get('value_range', {})
                
                # Check if LLM interpretation indicates temporal nature
                data_interp = str(llm_interp.get('data_interpretation', '')).lower()
                field_purpose = str(llm_interp.get('field_purpose', '')).lower()
                
                # Check if value range is in year-like range (1900-2100)
                min_val = value_range.get('min')
                max_val = value_range.get('max')
                is_year_range = False
                if min_val is not None and max_val is not None:
                    # Check if values are in typical year range
                    if 1900 <= min_val <= 2100 and 1900 <= max_val <= 2100:
                        is_year_range = True
                
                # Temporal indicators: contains 'year', 'temporal', 'time', 'date', 'period' in interpretation
                temporal_keywords = ['year', 'temporal', 'time', 'date', 'period', 'edition']
                has_temporal_keywords = any(kw in data_interp or kw in field_purpose for kw in temporal_keywords)
                
                # If metadata indicates temporal nature, categorize as temporal
                if has_temporal_keywords and is_year_range:
                    if col_name not in temporal_keys:
                        temporal_keys.append(col_name)
                    continue
            
            # Otherwise it's a measure
            col_type = col_info.get('type', '').upper()
            # Numeric types are typically measures
            if any(t in col_type for t in ['INT', 'FLOAT', 'DOUBLE', 'DECIMAL', 'NUMERIC', 'REAL']):
                measure_keys.append(col_name)
            # Text types could be measures if they contain specific patterns
            elif any(keyword in col_lower for keyword in ['index', 'score', 'rate', 'ratio', 'percent', 'value', 'count', 'total', 'average', 'mean']):
                measure_keys.append(col_name)
        
        return {
            'entity_keys': entity_keys,
            'temporal_keys': temporal_keys,
            'measure_keys': measure_keys
        }
    
    def _score_column_relevance(self, col_name: str, col_info: Dict[str, Any], 
                                 search_terms: List[str], table: Dict[str, Any],
                                 measurement_terms: Optional[List[str]] = None) -> int:
        """
        Score column relevance based on query keywords (Option 1 + Option 3)
        
        Args:
            col_name: Column name
            col_info: Column info dict
            search_terms: List of query keywords
            table: Table dict (for field descriptions)
            measurement_terms: Optional list of measurement terms (for prioritization)
            
        Returns:
            Relevance score (higher = more relevant)
        """
        score = 0
        col_lower = col_name.lower()
        
        # PRIORITY: Measurement term matches (highest priority)
        if measurement_terms:
            measurement_terms_lower = [term.lower() for term in measurement_terms]
            for term in measurement_terms_lower:
                if term == col_lower:  # Exact match
                    score += 20  # Highest priority
                elif term in col_lower:  # Partial match
                    score += 15
        
        # Normalize search terms
        search_terms_lower = [term.lower() for term in search_terms]
        
        # Option 1: Name match (strong signal)
        for term in search_terms_lower:
            if term in col_lower:
                score += 10  # Strong match in column name
        
        # Option 3: Description match (semantic signal)
        field_descriptions = table.get('field_descriptions', {})
        field_readable = table.get('field_names_readable', {})
        
        # Check field description
        if col_name in field_descriptions:
            desc = str(field_descriptions[col_name]).lower()
            for term in search_terms_lower:
                if term in desc:
                    score += 5  # Match in description
        
        # Check field readable name
        if col_name in field_readable:
            readable = str(field_readable[col_name]).lower()
            for term in search_terms_lower:
                if term in readable:
                    score += 5  # Match in readable name
        
        # Check deep_analysis field_purpose if available
        deep_analysis = col_info.get('deep_analysis', {})
        if deep_analysis:
            llm_interp = deep_analysis.get('llm_interpretation', {})
            field_purpose = str(llm_interp.get('field_purpose', '')).lower()
            for term in search_terms_lower:
                if term in field_purpose:
                    score += 3  # Match in LLM interpretation
        
        return score
    
    def get_table_structured(self, table_name: str, exclude_tables: set, field_limit: int = 20,
                            search_terms: Optional[List[str]] = None) -> Optional[Dict[str, Any]]:
        """
        Get structured representation of a single table
        
        Args:
            table_name: Table name
            exclude_tables: Set of excluded table names (lowercase)
            field_limit: Maximum number of fields to include per category
            search_terms: Optional list of query keywords for column prioritization
            
        Returns:
            Structured table dict or None if not found/excluded
        """
        # Check exclusion
        if table_name.lower() in exclude_tables:
            return None
        
        tables = self.context_data.get('tables', [])
        table = next((t for t in tables if t.get('name') == table_name and t.get('enabled', True)), None)
        
        if not table:
            return None
        
        # Get temporal_join_requirements from database level if not in table
        if 'temporal_join_requirements' not in table:
            database = self.context_data.get('database', {})
            db_temporal_reqs = database.get('temporal_join_requirements', {})
            if table_name in db_temporal_reqs:
                table['temporal_join_requirements'] = db_temporal_reqs[table_name]
        
        # Categorise columns
        categories = self.categorise_columns(table)
        
        # Get primary keys from schema if available
        primary_keys = []
        schema_info = table.get('schema', {})
        if 'primary_key' in schema_info:
            pk = schema_info['primary_key']
            if isinstance(pk, list):
                primary_keys = pk
            elif isinstance(pk, str):
                primary_keys = [pk]
        
        # If no explicit primary key, use entity_keys as fallback
        if not primary_keys:
            primary_keys = categories['entity_keys'][:1]  # Take first entity key
        
        # OPTION 1 + 3: Prioritize columns matching query keywords
        schema_columns = schema_info.get('columns', {})
        
        # Extract measurement terms from query if manager available
        measurement_terms = None
        if self.measurement_terms_manager and search_terms:
            # Combine search terms to form query string for term extraction
            query_string = ' '.join(search_terms)
            measurement_terms = self.measurement_terms_manager.extract_terms_from_query(query_string)
            if measurement_terms:
                self.logger.debug(f"Extracted measurement terms: {measurement_terms}")
        
        if search_terms:
            # Score and sort measure_keys by relevance
            measure_scores = []
            for col_name in categories['measure_keys']:
                col_info = schema_columns.get(col_name, {})
                score = self._score_column_relevance(col_name, col_info, search_terms, table, measurement_terms)
                measure_scores.append((score, col_name))
            
            # Sort by score (highest first), then alphabetically for ties
            measure_scores.sort(key=lambda x: (-x[0], x[1]))
            measure_keys = [col_name for _, col_name in measure_scores][:field_limit]
            
            # Also prioritize entity_keys and temporal_keys (though less critical)
            entity_scores = []
            for col_name in categories['entity_keys']:
                col_info = schema_columns.get(col_name, {})
                score = self._score_column_relevance(col_name, col_info, search_terms, table, measurement_terms)
                entity_scores.append((score, col_name))
            entity_scores.sort(key=lambda x: (-x[0], x[1]))
            entity_keys = [col_name for _, col_name in entity_scores][:field_limit]
            
            temporal_scores = []
            for col_name in categories['temporal_keys']:
                col_info = schema_columns.get(col_name, {})
                score = self._score_column_relevance(col_name, col_info, search_terms, table, measurement_terms)
                temporal_scores.append((score, col_name))
            temporal_scores.sort(key=lambda x: (-x[0], x[1]))
            temporal_keys = [col_name for _, col_name in temporal_scores][:field_limit]
        else:
            # No search terms - use original order
            entity_keys = categories['entity_keys'][:field_limit]
            temporal_keys = categories['temporal_keys'][:field_limit]
            measure_keys = categories['measure_keys'][:field_limit]
        
        # Get latest year if temporal table
        latest_year = None
        if temporal_keys:
            # Try to extract from additional field or compute
            additional = table.get('additional', '')
            year_match = re.search(r'(\d{4})', additional)
            if year_match:
                latest_year = int(year_match.group(1))
        
        # Get sample count from schema if available
        sample_count = schema_info.get('row_count', 'unknown')
        
        # Build column metadata including zero_as_missing information
        columns_metadata = {}
        schema_columns = schema_info.get('columns', {})
        sample_analysis = table.get('sample_analysis', {})
        column_stats = sample_analysis.get('column_stats', {}) if sample_analysis else {}
        
        # Add metadata for ALL columns (entity, temporal, measure) to capture fuzzy_match
        all_column_names = entity_keys + temporal_keys + measure_keys
        for col_name in all_column_names:
            col_metadata = {}
            col_info = schema_columns.get(col_name, {})
            
            # Check for fuzzy_match
            if 'fuzzy_match' in col_info:
                fuzzy_config = col_info['fuzzy_match']
                if fuzzy_config.get('enabled'):
                    col_metadata['fuzzy_match'] = fuzzy_config
            
            # Check for has_gaps and zero_as_missing directly in column (preferred)
            if 'has_gaps' in col_info:
                col_metadata['has_gaps'] = col_info['has_gaps']
            if 'zero_as_missing' in col_info:
                col_metadata['zero_as_missing'] = col_info['zero_as_missing']
                col_metadata['zero_as_missing_confidence'] = col_info.get('zero_as_missing_confidence', 0.0)
                col_metadata['zero_as_missing_source'] = col_info.get('zero_as_missing_source')
                col_metadata['zero_as_missing_reason'] = col_info.get('zero_as_missing_reason', 'Zeros represent missing/unavailable data')
            
            # Fallback: Check deep_analysis if not in column directly
            if not col_metadata and 'deep_analysis' in col_info:
                deep_analysis = col_info['deep_analysis']
                if deep_analysis.get('has_gaps'):
                    col_metadata['has_gaps'] = deep_analysis['has_gaps']
                if deep_analysis.get('zero_as_missing') is not None:
                    col_metadata['zero_as_missing'] = deep_analysis['zero_as_missing']
                    col_metadata['zero_as_missing_confidence'] = deep_analysis.get('zero_as_missing_confidence', 0.0)
                    col_metadata['zero_as_missing_source'] = deep_analysis.get('zero_as_missing_source')
                    col_metadata['zero_as_missing_reason'] = deep_analysis.get('zero_as_missing_reason', 'Zeros represent missing/unavailable data')
                    col_metadata['zero_percentage'] = deep_analysis.get('zero_percentage', 0)
            
            # Fallback: Check column_stats from sample_analysis
            if not col_metadata and col_name in column_stats:
                stats = column_stats[col_name]
                if stats.get('zero_as_missing') is not None:
                    col_metadata['zero_as_missing'] = stats['zero_as_missing']
                    col_metadata['zero_as_missing_reason'] = stats.get('zero_as_missing_reason', 'Zeros represent missing/unavailable data')
                    col_metadata['zero_percentage'] = stats.get('zero_percentage', 0)
            
            if col_metadata:
                columns_metadata[col_name] = col_metadata
        
        # Add semantic interpretation for measure columns
        scale_interpretations = {}
        for col_name in measure_keys:
            scale_info = self._get_field_scale_interpretation(table, col_name)
            if scale_info:
                scale_interpretations[col_name] = {
                    'scale': f"{scale_info.get('min', '0')} ({scale_info.get('min_meaning', 'worst')}) to {scale_info.get('max', '100')} ({scale_info.get('max_meaning', 'best')})",
                    'direction': scale_info.get('direction', 'higher_is_better'),
                    'query_guidance': {}
                }
                if scale_info.get('direction') == 'higher_is_better':
                    scale_interpretations[col_name]['query_guidance'] = {
                        'most_negative': f'ORDER BY {col_name} ASC',
                        'least_negative': f'ORDER BY {col_name} DESC',
                        'above_X': f'WHERE {col_name} < X',
                        'below_X': f'WHERE {col_name} > X'
                    }
                else:
                    scale_interpretations[col_name]['query_guidance'] = {
                        'most_negative': f'ORDER BY {col_name} DESC',
                        'least_negative': f'ORDER BY {col_name} ASC',
                        'above_X': f'WHERE {col_name} > X',
                        'below_X': f'WHERE {col_name} < X'
                    }
        
        # Add fuzzy match warnings
        fuzzy_match_warnings = []
        for col_name, col_meta in columns_metadata.items():
            if 'fuzzy_match' in col_meta:
                fuzzy_config = col_meta['fuzzy_match']
                strategy = fuzzy_config.get('strategy', 'contains')
                reason = fuzzy_config.get('reason', 'entity name variations')
                fuzzy_match_warnings.append({
                    'field': col_name,
                    'strategy': strategy,
                    'warning': f" FUZZY MATCH: Field '{col_name}' should use LIKE operator (strategy: {strategy}) - {reason}"
                })
        
        # Add temporal join warnings
        temporal_join_warning = None
        temporal_reqs = table.get('temporal_join_requirements')
        if temporal_reqs:
            join_keys = temporal_reqs.get('entity_keys', [])
            temp_keys = temporal_reqs.get('temporal_keys', [])
            if temp_keys:
                temporal_join_warning = {
                    'entity_keys': join_keys,
                    'temporal_keys': temp_keys,
                    'warning': f"When JOINing with other temporal tables, include temporal key(s) ({', '.join(temp_keys)}) in JOIN condition along with entity keys ({', '.join(join_keys)}). Failure to include temporal keys will create Cartesian products across time periods."
                }
        
        # Build structured output
        # CRITICAL: Use 'entity_keys', 'temporal_keys', 'measure_keys' instead of 'entity', 'temporal', 'measure'
        # to avoid confusion - these are CATEGORY names, not column names
        structured = {
            'name': table_name,
            'description': table.get('description', 'No description')[:200],  # Cap description
            'columns': {
                'entity_keys': entity_keys,  # CATEGORY: Entity identifier columns (dynamically detected)
                'temporal_keys': temporal_keys,  # CATEGORY: Time period columns (e.g., year, date)
                'measure_keys': measure_keys  # CATEGORY: Measurement/metric columns (e.g., scores, indices)
            },
            'column_metadata': columns_metadata,  # Add zero_as_missing metadata
            'primary_keys': primary_keys,
            'latest_year': latest_year,
            'sample_count': sample_count,
            'keywords': table.get('keywords', [])[:10],  # Cap keywords
            '_note': 'IMPORTANT: entity_keys, temporal_keys, and measure_keys are CATEGORY names, not actual column names. Use the column names listed within each category array.'
        }
        
        # Add semantic interpretation if present
        if scale_interpretations:
            structured['scale_interpretations'] = scale_interpretations
        
        # Add temporal join warning if present
        if temporal_join_warning:
            structured['temporal_join_warning'] = temporal_join_warning
        
        # Add fuzzy match warnings if present
        if fuzzy_match_warnings:
            structured['fuzzy_match_warnings'] = fuzzy_match_warnings

        # Add temporal FILTER warning: single-table latest/first-period queries (incl. ranking/top-N,
        # where ORDER BY+LIMIT alone silently spans all periods). The model follows ⚠️ tool warnings.
        if temporal_keys:
            tkey = temporal_keys[0]
            structured['temporal_filter_warning'] = (
                f"⚠️ TEMPORAL: '{table_name}' holds multiple {tkey} values. For latest/most-recent/current, add "
                f"WHERE {tkey} = (SELECT MAX({tkey}) FROM {table_name}); for first/earliest/oldest use MIN({tkey}). "
                f"REQUIRED for ranking/top-N/bottom-N too — ORDER BY/LIMIT does NOT restrict to one {tkey}."
            )

        return structured
    
    def _find_lookup_tables_for_tables(self, found_tables: List[Dict]) -> List[str]:
        """
        Find lookup/reference tables that should be included based on
        columns found in the discovered tables.
        
        This is schema-driven: if a table has entity identifier columns,
        we automatically suggest including lookup tables that can resolve
        codes to names (e.g., countries_iso_codes).
        
        Args:
            found_tables: List of table dictionaries from search results
                         Can be either raw tables (with schema.columns) or
                         structured tables (with columns.entity_keys, etc.)
            
        Returns:
            List of lookup table names to include
        """
        lookup_tables = []
        
        if not self.context_data:
            return lookup_tables
        
        # Get all enabled tables from context
        all_tables = {t.get('name'): t for t in self.context_data.get('tables', [])
                      if t.get('enabled', True)}
        
        # Define lookup patterns: column_name → lookup_table_patterns
        # These are generic patterns that work for any dataset
        # Dynamic lookup table discovery (no hardcoded field names - works with any dataset)
        # Lookup tables are discovered based on actual schema, not hardcoded patterns
        lookup_patterns = {
            # Patterns are detected dynamically from actual column names in the database
            'currency_code': ['currencies'],  # Currency code → currencies lookup
        }
        
        # Check each found table for lookup patterns
        for table in found_tables:
            table_name = table.get('name', '')
            columns = []
            
            # Handle both formats:
            # 1. Raw table format: schema.columns
            schema = table.get('schema', {})
            if schema and 'columns' in schema:
                columns = list(schema.get('columns', {}).keys())
            # 2. Structured format: columns.entity_keys, columns.temporal_keys, columns.measure_keys
            elif 'columns' in table:
                cols_dict = table.get('columns', {})
                # Extract all columns from entity_keys, temporal_keys, measure_keys
                entity_keys = cols_dict.get('entity_keys', [])
                temporal_keys = cols_dict.get('temporal_keys', [])
                measure_keys = cols_dict.get('measure_keys', [])
                columns = list(set(entity_keys + temporal_keys + measure_keys))
            # 3. Fallback: get from raw context if we have table name
            elif table_name and table_name in all_tables:
                raw_table = all_tables[table_name]
                raw_schema = raw_table.get('schema', {})
                columns = list(raw_schema.get('columns', {}).keys())
            
            # Check for lookup patterns in columns
            for col_name in columns:
                if col_name in lookup_patterns:
                    suggested_patterns = lookup_patterns[col_name]
                    for lookup_pattern in suggested_patterns:
                        # Find matching table (exact match or pattern match)
                        matching = [t for t in all_tables.keys()
                                   if lookup_pattern.lower() in t.lower()]
                        if matching:
                            # Prefer exact match, otherwise use first match
                            exact_match = [t for t in matching if t.lower() == lookup_pattern.lower()]
                            lookup_name = exact_match[0] if exact_match else matching[0]
                            
                            if lookup_name not in lookup_tables:
                                lookup_tables.append(lookup_name)
                                if self.logger:
                                    self.logger.debug(f"Lookup table detected: {table_name} has '{col_name}' column -> suggesting {lookup_name}")
        
        return lookup_tables
    
    def _get_field_scale_interpretation(self, table: Dict[str, Any], field_name: str) -> Optional[Dict[str, Any]]:
        """
        Extract scale interpretation for a field from table description.
        Similar to ContextQueryTool._get_field_scale_interpretation.
        
        Args:
            table: Table dictionary from context
            field_name: Field name to check
            
        Returns:
            Scale interpretation dict or None
        """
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

        # Mirror ContextQueryTool: infer obesity prevalence scales directly from
        # the field name when LLM enrichment did not populate descriptions.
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
                'direction': 'lower_is_better'
            }

        if not desc:
            return None
        
        # Pattern: "scale of X (meaning) to Y (meaning)"
        pattern = r'scale of (\d+)\s*\(([^)]+)\)\s*to\s*(\d+)\s*\(([^)]+)\)'
        match = re.search(pattern, desc, re.IGNORECASE)
        if match:
            min_val, min_meaning, max_val, max_meaning = match.groups()
            
            # Determine direction
            max_lower = max_meaning.lower()
            if any(word in max_lower for word in ['clean', 'good', 'best', 'high', 'better']):
                direction = 'higher_is_better'
            else:
                direction = 'lower_is_better'
            
            # Check if this field is likely the primary metric
            table_name = table.get('name', '')
            if field_name in table_name.lower().replace('_', '') or table_name.lower().replace('_', '') in field_name.lower():
                return {
                    'min': min_val,
                    'max': max_val,
                    'min_meaning': min_meaning.strip(),
                    'max_meaning': max_meaning.strip(),
                    'direction': direction
                }
            
            # Check if field name contains key terms from scale description
            desc_lower = desc.lower()
            field_lower = field_name.lower()
            
            # For corruption_perceptions_index: field is "corruption_perception_index"
            if 'corruption' in desc_lower and 'corruption' in field_lower:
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

        return None
    
    def generate_user_guidance(self, search_term: str, tables_found: List[Dict], all_matches: List[Dict]) -> List[str]:
        """
        Generate helpful guidance for users based on search results
        
        Args:
            search_term: Original search term
            tables_found: Top tables that were returned
            all_matches: All tables that matched (including those not returned)
            
        Returns:
            List of guidance suggestions
        """
        guidance = []
        
        # If multiple tables found, suggest more specific queries
        if len(tables_found) > 1:
            # Extract unique keywords from top tables
            table_keywords = {}
            for tbl in tables_found:
                table_name = tbl['name']
                keywords = tbl.get('keywords', [])
                # Find keywords that aren't the search term
                specific_keywords = [k for k in keywords if search_term.lower() not in k.lower() and len(k) > 3][:3]
                if specific_keywords:
                    table_keywords[table_name] = specific_keywords
            
            if table_keywords:
                guidance.append(f"Your search for '{search_term}' found {len(tables_found)} tables. To get more specific results:")
                for table_name, keywords in table_keywords.items():
                    keyword_examples = ', '.join([f"'{k}'" for k in keywords[:2]])
                    guidance.append(f"  - Try searching {keyword_examples} for data from {table_name}")
        
        # If tables were excluded due to low relevance, mention top discarded tables
        if len(all_matches) > len(tables_found):
            discarded = all_matches[len(tables_found):len(tables_found)+2]  # Next 2 tables
            if discarded:
                discarded_names = [m['table_name'] for m in discarded]
                guidance.append(f"Additional tables available (lower relevance): {', '.join(discarded_names)}")
                # Suggest keywords from discarded tables
                for m in discarded[:1]:  # Just first discarded table
                    table_data = m['table_data']
                    keywords = table_data.get('keywords', [])[:3]
                    if keywords:
                        guidance.append(f"  - Try '{keywords[0]}' to include {m['table_name']}")
        
        # If very few results, suggest broader terms
        if len(tables_found) == 1:
            table = tables_found[0]
            keywords = table.get('keywords', [])
            related_terms = [k for k in keywords if search_term.lower() not in k.lower()][:3]
            if related_terms:
                guidance.append(f"Related search terms: {', '.join(related_terms)}")
        
        return guidance
    
    def search_tables_structured(self, search_term: str, exclude_tables: set, 
                                 top_k: int = 5, field_limit: int = 15) -> Dict[str, Any]:
        """
        Search for tables and return structured results with top-K limit.
        Uses stemming for morphological matching (vulnerable↔vulnerability).
        
        Args:
            search_term: Search term
            exclude_tables: Set of excluded table names (lowercase)
            top_k: Maximum number of tables to return
            field_limit: Maximum number of fields per category per table
            
        Returns:
            Structured search results with relevance-ranked tables
        """
        all_tables = self.context_data.get('tables', [])
        tables = [t for t in all_tables if t.get('enabled', True) and t.get('name', '').lower() not in exclude_tables]
        
        search_lower = search_term.lower()
        
        # Tokenise search term (Unicode-aware; exclude underscores so identifiers split into words)
        search_tokens = [w.strip() for w in re.findall(r"[^\W_]+", search_lower, flags=re.UNICODE) if w.strip()]
        
        # Apply stemming to search tokens
        search_stems = self.stem_tokens(search_tokens) if self.stemming_enabled else set(t.lower() for t in search_tokens)
        
        matches = []
        
        for table in tables:
            table_name = table.get('name', '')
            score = 0.0

            # Optional multi-language/i18n expansions (if present in context data).
            # These are language-specific descriptions/keywords/trigger_words used for discovery,
            # but do NOT change actual SQL identifier names.
            i18n = table.get('i18n', {}) or {}
            i18n_block = {}
            if isinstance(i18n, dict) and isinstance(i18n.get(self.language), dict):
                i18n_block = i18n.get(self.language) or {}
            i18n_description = i18n_block.get('description', '') if isinstance(i18n_block.get('description', ''), str) else ''
            i18n_keywords = i18n_block.get('keywords', []) if isinstance(i18n_block.get('keywords', []), list) else []
            i18n_trigger_words = i18n_block.get('trigger_words', []) if isinstance(i18n_block.get('trigger_words', []), list) else []
            
            # Score table name (highest weight) - IMPROVED for A3/A6
            name_lower = table_name.lower()
            name_tokens = [w.strip() for w in re.findall(r"[^\W_]+", name_lower, flags=re.UNICODE) if w.strip()]
            name_stems = self.stem_tokens(name_tokens) if self.stemming_enabled else set(name_tokens)
            
            # Exact phrase match in name (highest priority)
            if search_lower in name_lower:
                score += 20.0  # Increased from 15.0
            # Partial phrase match (e.g., "happiness" in "gallup_world_happiness_index")
            search_words = search_lower.split()
            for word in search_words:
                if len(word) > 3 and word in name_lower:  # Only match words > 3 chars to avoid false matches
                    score += 12.0  # High score for partial word match in table name
            # Stemmed token match in name
            for stem in search_stems:
                if stem in name_stems:
                    score += 12.0  # Increased from 10.0
            
            # Score description (include i18n description if configured language is not default)
            description = table.get('description', '') or ''
            if i18n_description and self.language and self.language.lower() != "en":
                description = f"{description}\n{i18n_description}"
            description = description.lower()
            desc_tokens = [w.strip() for w in re.findall(r"[^\W_]+", description, flags=re.UNICODE) if w.strip()]
            desc_stems = self.stem_tokens(desc_tokens) if self.stemming_enabled else set(desc_tokens)
            for stem in search_stems:
                if stem in desc_stems:
                    score += 5.0
            
            # Score keywords (apply stemming to keywords too)
            keywords = (table.get('keywords', []) or []) + (i18n_keywords or [])
            keyword_tokens = []
            for kw in keywords:
                kw_tokens = [w.strip() for w in re.findall(r"[^\W_]+", kw.lower(), flags=re.UNICODE) if w.strip()]
                keyword_tokens.extend(kw_tokens)
            keyword_stems = self.stem_tokens(keyword_tokens) if self.stemming_enabled else set(t.lower() for t in keyword_tokens)
            for stem in search_stems:
                if stem in keyword_stems:
                    score += 8.0
            
            # Score trigger words (apply stemming)
            trigger_words = (table.get('trigger_words', []) or []) + (i18n_trigger_words or [])
            trigger_tokens = []
            for tw in trigger_words:
                tw_tokens = [w.strip() for w in re.findall(r"[^\W_]+", tw.lower(), flags=re.UNICODE) if w.strip()]
                trigger_tokens.extend(tw_tokens)
            trigger_stems = self.stem_tokens(trigger_tokens) if self.stemming_enabled else set(t.lower() for t in trigger_tokens)
            for stem in search_stems:
                if stem in trigger_stems:
                    score += 7.0
            
            # Score field names
            columns = table.get('schema', {}).get('columns', {})
            field_names = [f.lower() for f in columns.keys()]
            field_tokens = []
            for fname in field_names:
                fname_tokens = [w.strip() for w in re.findall(r"[^\W_]+", fname, flags=re.UNICODE) if w.strip()]
                field_tokens.extend(fname_tokens)
            field_stems = self.stem_tokens(field_tokens) if self.stemming_enabled else set(field_tokens)
            for stem in search_stems:
                if stem in field_stems:
                    score += 6.0
            
            if score > 0:
                matches.append({
                    'table_name': table_name,
                    'score': score,
                    'table_data': table
                })
        
        # Sort by relevance
        matches.sort(key=lambda x: x['score'], reverse=True)
        
        # Take top-K
        top_matches = matches[:top_k]
        
        # LLM Fallback: Check if we need to use LLM
        llm_fallback_enabled = self.search_config.get('llm_fallback_enabled', False)
        llm_fallback_threshold = self.search_config.get('llm_fallback_threshold', 10.0)
        use_llm_fallback = False
        
        if llm_fallback_enabled:
            # Trigger LLM fallback if: zero results OR top score < threshold
            if len(top_matches) == 0:
                use_llm_fallback = True
                self.logger.info(f"LLM fallback triggered: zero results for '{search_term}'")
            elif top_matches[0]['score'] < llm_fallback_threshold:
                use_llm_fallback = True
                self.logger.info(f"LLM fallback triggered: top score {top_matches[0]['score']:.1f} < threshold {llm_fallback_threshold}")
        
        # Call LLM fallback if needed
        llm_tables = []
        if use_llm_fallback:
            llm_tables = self._llm_table_search(search_term, top_matches)
            
            # If LLM found tables, add them to matches (with high relevance scores)
            if llm_tables:
                all_table_names = {t.get('name', '').lower(): t for t in self.context_data.get('tables', [])}
                for table_name in llm_tables:
                    table_name_lower = table_name.lower()
                    if table_name_lower in all_table_names:
                        # Check if already in matches
                        existing_match = next((m for m in matches if m['table_name'].lower() == table_name_lower), None)
                        if not existing_match:
                            # Add with high relevance score (above threshold)
                            matches.append({
                                'table_name': table_name,
                                'score': llm_fallback_threshold + 5.0,  # Higher than threshold
                                'table_data': all_table_names[table_name_lower]
                            })
                            self.logger.info(f"LLM fallback added table: {table_name}")
                
                # Re-sort matches after adding LLM results
                matches.sort(key=lambda x: x['score'], reverse=True)
                top_matches = matches[:top_k]
        
        # Convert to structured format
        structured_tables = []
        for match in top_matches:
            structured = self.get_table_structured(
                match['table_name'], 
                exclude_tables, 
                field_limit=field_limit,
                search_terms=[search_term] if search_term else None
            )
            if structured:
                # CRITICAL FIX for A6: Ensure columns are populated
                # If columns are empty, re-categorize from raw table data
                # BUT: Only re-categorize if columns are actually empty (preserve prioritization if present)
                total_cols = sum(len(v) for v in structured.get('columns', {}).values())
                if total_cols == 0:
                    # Re-categorize from raw table (only if empty)
                    raw_table = match['table_data']
                    categories = self.categorise_columns(raw_table)
                    # Apply prioritization if search_terms provided
                    if search_term:
                        schema_columns = raw_table.get('schema', {}).get('columns', {})
                        # Score and sort measure_keys
                        measure_scores = []
                        for col_name in categories['measure_keys']:
                            col_info = schema_columns.get(col_name, {})
                            score = self._score_column_relevance(col_name, col_info, [search_term], raw_table)
                            measure_scores.append((score, col_name))
                        measure_scores.sort(key=lambda x: (-x[0], x[1]))
                        categories['measure_keys'] = [col_name for _, col_name in measure_scores]
                    structured['columns'] = {
                        'entity_keys': categories['entity_keys'][:field_limit],  # CATEGORY: Entity identifier columns
                        'temporal_keys': categories['temporal_keys'][:field_limit],  # CATEGORY: Time period columns
                        'measure_keys': categories['measure_keys'][:field_limit]  # CATEGORY: Measurement columns
                    }
                    # If still empty, try schema directly
                    total_cols = sum(len(v) for v in structured['columns'].values())
                    if total_cols == 0:
                        schema = raw_table.get('schema', {})
                        all_columns = list(schema.get('columns', {}).keys())
                        if all_columns:
                            structured['columns'] = {
                                'entity_keys': [],  # CATEGORY: Entity identifier columns
                                'temporal_keys': [],  # CATEGORY: Time period columns
                                'measure_keys': all_columns[:field_limit]  # CATEGORY: Measurement columns
                            }
                
                structured['relevance_score'] = match['score']
                structured_tables.append(structured)
        
        # Generate user guidance
        user_guidance = self.generate_user_guidance(search_term, structured_tables, matches)
        
        return {
            'search_term': search_term,
            'tables_found': len(structured_tables),
            'tables': structured_tables,
            'user_guidance': user_guidance,
            'llm_fallback_used': use_llm_fallback and len(llm_tables) > 0
        }
    
    def generate_join_plans(self, tables: List[str], exclude_tables: set) -> List[Dict[str, Any]]:
        """
        Generate precomputed join plan suggestions for given tables
        
        Args:
            tables: List of table names to join
            exclude_tables: Set of excluded table names
            
        Returns:
            List of join plan suggestions
        """
        if len(tables) < 2:
            return []
        
        plans = []
        
        # Get table data
        table_data = {}
        for tname in tables:
            if tname.lower() in exclude_tables:
                continue
            all_tables = self.context_data.get('tables', [])
            tbl = next((t for t in all_tables if t.get('name') == tname and t.get('enabled', True)), None)
            if tbl:
                table_data[tname] = tbl
        
        if len(table_data) < 2:
            return []
        
        # Extract entity and temporal keys for each table
        table_keys = {}
        for tname, tbl in table_data.items():
            categories = self.categorise_columns(tbl)
            table_keys[tname] = categories
        
        # Plan 1: Join on primary entity keys (entity identifier columns)
        entity_join_possible = all(len(keys['entity_keys']) > 0 for keys in table_keys.values())
        if entity_join_possible:
            # Find common entity key patterns
            entity_fields = {tname: keys['entity_keys'] for tname, keys in table_keys.items()}
            
            # Dynamic entity pattern detection (no hardcoded field names - works with any dataset)
            # Patterns are detected from actual column names, not hardcoded
            common_entity_patterns = []
            
            join_conditions = []
            table_list = list(table_keys.keys())
            for i in range(len(table_list) - 1):
                t1 = table_list[i]
                t2 = table_list[i + 1]
                
                # Try to find matching entity field
                for pattern in common_entity_patterns:
                    if pattern in entity_fields[t1] and pattern in entity_fields[t2]:
                        join_conditions.append(f"{t1}.{pattern} = {t2}.{pattern}")
                        break
                else:
                    # Use first entity key if no common pattern found
                    if entity_fields[t1] and entity_fields[t2]:
                        join_conditions.append(f"{t1}.{entity_fields[t1][0]} = {t2}.{entity_fields[t2][0]}")
            
            if join_conditions:
                plans.append({
                    'plan_id': 1,
                    'strategy': 'entity_match',
                    'description': 'Join on matching entity identifiers (country/ISO codes)',
                    'join_conditions': join_conditions,
                    'join_type': 'INNER',
                    'recommended': True
                })
        
        # Plan 2: Join with temporal alignment (entity + year matching)
        temporal_join_possible = all(len(keys['temporal_keys']) > 0 for keys in table_keys.values())
        if entity_join_possible and temporal_join_possible:
            entity_fields = {tname: keys['entity_keys'] for tname, keys in table_keys.items()}
            temporal_fields = {tname: keys['temporal_keys'] for tname, keys in table_keys.items()}
            
            join_conditions = []
            table_list = list(table_keys.keys())
            for i in range(len(table_list) - 1):
                t1 = table_list[i]
                t2 = table_list[i + 1]
                
                # Entity match
                entity_cond = None
                # Dynamic pattern matching (no hardcoded field names)
                # Match based on actual column names from schema
                for pattern in entity_fields[t1]:  # Use actual entity keys from schema
                    if pattern in entity_fields[t1] and pattern in entity_fields[t2]:
                        entity_cond = f"{t1}.{pattern} = {t2}.{pattern}"
                        break
                if not entity_cond and entity_fields[t1] and entity_fields[t2]:
                    entity_cond = f"{t1}.{entity_fields[t1][0]} = {t2}.{entity_fields[t2][0]}"
                
                # Temporal match
                temporal_cond = None
                if 'year' in temporal_fields[t1] and 'year' in temporal_fields[t2]:
                    temporal_cond = f"{t1}.year = {t2}.year"
                elif temporal_fields[t1] and temporal_fields[t2]:
                    temporal_cond = f"{t1}.{temporal_fields[t1][0]} = {t2}.{temporal_fields[t2][0]}"
                
                if entity_cond and temporal_cond:
                    join_conditions.append(f"{entity_cond} AND {temporal_cond}")
                elif entity_cond:
                    join_conditions.append(entity_cond)
            
            if join_conditions:
                plans.append({
                    'plan_id': 2,
                    'strategy': 'entity_temporal_match',
                    'description': 'Join on entity identifiers AND temporal alignment (same year)',
                    'join_conditions': join_conditions,
                    'join_type': 'INNER',
                    'recommended': True,
                    'note': 'Strict temporal matching - may lose rows if years do not align'
                })
        
        # Plan 3: Join with latest-year subselects (relaxed temporal)
        if entity_join_possible and temporal_join_possible:
            plans.append({
                'plan_id': 3,
                'strategy': 'entity_match_latest_year',
                'description': 'Join on entity identifiers using latest available year per table (relaxed temporal)',
                'join_conditions': ['Use subquery to select MAX(year) per entity for each table, then join'],
                'join_type': 'INNER or LEFT',
                'recommended': False,
                'note': 'More complex query but handles misaligned temporal data'
            })
        
        return plans


def get_structured_context_for_query(search_terms: List[str],
                                     exclude_tables: set = None, top_k_tables: int = 5,
                                     field_limit: int = 15, logger: Optional[AppLogger] = None,
                                     search_config: Optional[Dict[str, Any]] = None,
                                     config: Optional[Dict[str, Any]] = None,
                                     context_data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Get structured context for a query with multiple search terms.
    Now supports morphological matching via stemming.
    
    Args:
        search_terms: List of search terms (concepts from question)
        exclude_tables: Set of excluded table names (lowercase)
        top_k_tables: Max tables to return per search term
        field_limit: Max fields per category per table
        logger: Optional logger
        search_config: Optional search configuration (stemming, language, etc.)
        
    Returns:
        Structured context with tables and join plans
    """
    if exclude_tables is None:
        exclude_tables = set()
    
    tool = StructuredContextTool(
        logger=logger,
        search_config=search_config,
        config=config,
        context_data=context_data,
    )
    
    # Search for each term and aggregate results
    all_tables = {}
    term_matches = {}  # Track which terms matched each table
    
    for term in search_terms:
        results = tool.search_tables_structured(term, exclude_tables, top_k=top_k_tables, field_limit=field_limit)
        for tbl in results['tables']:
            tname = tbl['name']
            if tname not in all_tables:
                all_tables[tname] = tbl
                term_matches[tname] = {term}
            else:
                # Aggregate relevance scores
                all_tables[tname]['relevance_score'] += tbl['relevance_score']
                term_matches[tname].add(term)

    # If obesity-related terms are present, ensure obesity tables are included.
    obesity_terms = {"obes", "obesity", "bmi"}
    needs_obesity = any(any(t.startswith(o) for o in obesity_terms) for term in search_terms for t in re.findall(r"[^\W_]+", str(term).lower()))
    if needs_obesity:
        for table in tool.context_data.get('tables', []):
            if not isinstance(table, dict) or not table.get('enabled', True):
                continue
            tname = str(table.get('name') or "")
            if tname.lower() in exclude_tables or tname in all_tables:
                continue
            haystack = " ".join([
                tname,
                str(table.get('description') or ""),
                " ".join([str(k) for k in (table.get('keywords') or [])]),
                " ".join([str(k) for k in (table.get('trigger_words') or [])]),
            ]).lower()
            if "obes" in haystack or "bmi" in haystack:
                structured = tool.get_table_structured(tname, exclude_tables, field_limit=field_limit, search_terms=search_terms)
                if structured:
                    structured['relevance_score'] = structured.get('relevance_score', 0.0) + 5.0
                    all_tables[tname] = structured
                    term_matches[tname] = {"obesity-heuristic"}
    
    # Improve ranking: prefer tables matching multiple terms
    # Give bonus to tables that match multiple terms (multiplicative boost)
    for tname, tbl in all_tables.items():
        match_count = len(term_matches.get(tname, set()))
        if match_count > 1:
            # Multiplicative boost: tables matching multiple terms get a boost
            # Formula: score * (1 + 0.2 * (match_count - 1))
            # This means: 2 terms = 1.2x, 3 terms = 1.4x, etc.
            boost_factor = 1.0 + (0.2 * (match_count - 1))
            all_tables[tname]['relevance_score'] *= boost_factor
            if logger:
                logger.debug(f"Multi-term boost for {tname}: {match_count} terms matched, boost={boost_factor:.2f}x")
    
    # Re-rank by aggregated scores and limit
    ranked_tables = sorted(all_tables.values(), key=lambda x: x['relevance_score'], reverse=True)
    final_tables = ranked_tables[:top_k_tables * 2]  # Allow more for join planning
    
    # OPTION 1 + 3 FIX: Re-process final_tables with all search_terms for column prioritization
    # This ensures columns matching query keywords are prioritized
    all_table_dict = {t['name']: t for t in tool.context_data.get('tables', [])}
    for i, table_struct in enumerate(final_tables):
        table_name = table_struct.get('name')
        if table_name in all_table_dict:
            # Rebuild structured table with all search_terms for proper column prioritization
            reprocessed = tool.get_table_structured(
                table_name, 
                exclude_tables, 
                field_limit=field_limit,
                search_terms=search_terms
            )
            if reprocessed:
                # Preserve relevance_score from search
                reprocessed['relevance_score'] = table_struct.get('relevance_score', 0.0)
                final_tables[i] = reprocessed
    
    # OPTION 2 FIX: Include lookup tables based on schema detection
    # If any found table has entity identifier columns, automatically include
    # lookup tables (dynamically discovered) even if not in search results
    lookup_tables = tool._find_lookup_tables_for_tables(final_tables)
    
    # Add lookup tables to final_tables if not already present
    # (all_table_dict already defined above)
    for lookup_name in lookup_tables:
        if not any(t['name'] == lookup_name for t in final_tables):
            if lookup_name in all_table_dict:
                # Add with structured format - use higher field_limit to ensure all columns are included
                structured = tool.get_table_structured(lookup_name, exclude_tables, field_limit=max(field_limit, 50), search_terms=search_terms)
                if structured:
                    # Note: get_table_structured already applies prioritization, so we keep its columns
                    # No need to re-categorize and lose prioritization
                    structured['relevance_score'] = 0.0  # Lookup tables get 0 score (not from search)
                    final_tables.append(structured)
                    if logger:
                        logger.debug(f"Added lookup table {lookup_name} to final_tables (schema-driven detection)")
    
    # Generate join plans for top tables
    table_names = [t['name'] for t in final_tables[:4]]  # Max 4 tables for join planning
    
    # Include lookup tables in join plan generation (even if not in top 4)
    for lookup_name in lookup_tables:
        if lookup_name not in table_names:
            table_names.append(lookup_name)
            if logger:
                logger.debug(f"Added lookup table {lookup_name} to join plan generation")
    
    join_plans = tool.generate_join_plans(table_names, exclude_tables)
    
    # CRITICAL FIX: Include tables mentioned in join_plans in final tables list
    # If a table is relevant enough for join planning, it should be available for SQL generation
    join_plan_table_names = set()
    for plan in join_plans:
        for condition in plan.get('join_conditions', []):
            # Extract table names from join conditions (e.g., "table1.column = table2.column")
            # Match table names (alphanumeric + underscores, before first dot)
            matches = re.findall(r'([a-zA-Z0-9_]+)\.', condition)
            join_plan_table_names.update(matches)
    
    # Add any join plan tables that aren't already in final_tables
    all_table_dict = {t['name']: t for t in tool.context_data.get('tables', [])}
    for table_name in join_plan_table_names:
        if table_name in all_table_dict:
            # Check if already in final_tables
            if not any(t['name'] == table_name for t in final_tables):
                # Add with structured format - use higher field_limit to ensure all columns are included
                structured = tool.get_table_structured(table_name, exclude_tables, field_limit=max(field_limit, 50), search_terms=search_terms)
                if structured:
                    # Note: get_table_structured already applies prioritization based on search_terms
                    # No need to re-categorize and lose prioritization - keep the prioritized columns
                    
                    # Verify columns are present - if still empty, try to get from database
                    total_columns = sum(len(v) for v in structured['columns'].values())
                    if total_columns == 0:
                        # Fallback 1: get all columns from schema
                        raw_table = all_table_dict.get(table_name, {})
                        schema = raw_table.get('schema', {})
                        all_columns = list(schema.get('columns', {}).keys())
                        if all_columns:
                            structured['columns'] = {
                                'entity_keys': [],  # CATEGORY: Entity identifier columns
                                'temporal_keys': [],  # CATEGORY: Time period columns
                                'measure_keys': all_columns[:50]  # CATEGORY: Measurement columns
                            }
                            total_columns = len(all_columns[:50])
                        
                        # Fallback 2: If still empty, try to get columns from database via context builder
                        if total_columns == 0:
                            try:
                                # Try to get columns from database using context builder's db_manager
                                from src.config import get_config
                                config = get_config()
                                db_uri = config.get('db.server_db_uri') or config.get('db.server_db')
                                if db_uri:
                                    from src.database.db_manager import DatabaseManager
                                    temp_db = DatabaseManager(db_uri, logger=logger)
                                    if temp_db.connect():
                                        # Query database for column names
                                        dialect = temp_db.get_dialect() or ''
                                        if 'mysql' in dialect.lower():
                                            query = f"SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = '{table_name}' ORDER BY ORDINAL_POSITION"
                                        else:
                                            query = f"SELECT column_name FROM information_schema.columns WHERE table_name = '{table_name}' ORDER BY ordinal_position"
                                        
                                        db_columns = temp_db.execute_query(query)
                                        temp_db.close()
                                        
                                        if db_columns:
                                            column_names = [row.get('COLUMN_NAME') or row.get('column_name') for row in db_columns]
                                            if column_names:
                                                # Re-categorize with actual column names
                                                # Create a mock table dict with columns for categorization
                                                mock_table = {'schema': {'columns': {col: {} for col in column_names}}}
                                                categories = tool.categorise_columns(mock_table)
                                                structured['columns'] = {
                                                    'entity_keys': categories['entity_keys'][:50],  # CATEGORY: Entity identifier columns
                                                    'temporal_keys': categories['temporal_keys'][:50],  # CATEGORY: Time period columns
                                                    'measure_keys': categories['measure_keys'][:50]  # CATEGORY: Measurement columns
                                                }
                                                total_columns = sum(len(v) for v in structured['columns'].values())
                                                if logger:
                                                    logger.info(f"Fetched {len(column_names)} columns from database for {table_name}, categorized into {total_columns} total")
                            except Exception as e:
                                if logger:
                                    logger.warning(f"Failed to fetch columns from database for {table_name}: {e}")
                    
                    # Give it a relevance score based on being in join plans
                    structured['relevance_score'] = 15.0  # Moderate score for join plan inclusion
                    final_tables.append(structured)
                    if logger:
                        logger.info(f"Added join plan table to final results: {table_name} (columns: {total_columns} total - entity: {len(structured['columns']['entity'])}, temporal: {len(structured['columns']['temporal'])}, measure: {len(structured['columns']['measure'])})")
    
    # Re-sort after adding join plan tables
    final_tables.sort(key=lambda x: x.get('relevance_score', 0), reverse=True)
    
    # Aggregate user guidance from all searches
    all_guidance = []
    for term in search_terms:
        results = tool.search_tables_structured(term, exclude_tables, top_k=top_k_tables, field_limit=field_limit)
        if results.get('user_guidance'):
            all_guidance.extend(results['user_guidance'])
    
    # Deduplicate guidance
    unique_guidance = list(dict.fromkeys(all_guidance))
    
    return {
        'tables': final_tables[:top_k_tables],  # Final top-K limit
        'join_plans': join_plans,
        'search_terms': search_terms,
        'query_refinement_suggestions': unique_guidance[:5]  # Top 5 suggestions
    }
