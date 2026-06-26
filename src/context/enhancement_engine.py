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
Enhancement Engine - LLM enhancement with clear interfaces

Responsible for LLM-based table enhancement with simplified prompts
and clear separation of concerns.
"""

import json
import re
from typing import Any, Dict, List, Optional

from cloud_dog_logging import AppLogger, get_logger
from langchain_core.language_models.chat_models import BaseChatModel


class EnhancementEngine:
    """
    LLM enhancement with clear interfaces
    """
    
    def __init__(self, llm_config: Dict[str, Any], logger: Optional[AppLogger] = None):
        """
        Initialize Enhancement Engine
        
        Args:
            llm_config: LLM configuration (provider, base_url, model, etc.)
            logger: Optional logger instance
        """
        self.llm_config = llm_config
        self.logger = logger or get_logger(__name__)
        
        # Enhancement configuration
        self.temperature = llm_config.get('temperature', 0.1)
        self.num_ctx = llm_config.get('num_ctx', 32768)
        self.num_predict = llm_config.get('num_predict', 16384)
        
        # Initialize LLM client using centralized LLMManager
        self.llm_client = self._init_llm_client()
        
    def _init_llm_client(self) -> BaseChatModel:
        """Initialize the LLM client using centralized LLMManager"""
        try:
            from src.config import get_config
            from src.llm.llm_manager import LLMManager
            
            # Get full config (not just llm_config subset)
            config = get_config()
            
            self.logger.info("[ENHANCEMENT_ENGINE] Initializing LLM via LLMManager")
            
            # Use centralized LLMManager
            llm_manager = LLMManager(config=config, logger=self.logger)
            if not llm_manager.initialize():
                raise RuntimeError("Failed to initialize LLM via LLMManager")
            
            return llm_manager.llm
            
        except Exception as e:
            self.logger.error(f"[ENHANCEMENT_ENGINE] Failed to initialize LLM: {e}")
            raise
            
    def enhance_table(self, table_name: str, schema: Dict[str, Any], 
                     description: str = "", sample_data: List[Dict] = None,
                     existing_metadata: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Enhance a single table with LLM
        
        Args:
            table_name: Name of the table
            schema: Table schema dictionary
            description: Optional existing description
            sample_data: Optional sample data rows
            existing_metadata: Optional existing metadata
            
        Returns:
            Enhanced table dictionary with description, keywords, trigger_words
        """
        self.logger.info(f"[ENHANCEMENT_ENGINE] Enhancing table: {table_name}")
        
        # Build simple enhancement prompt
        prompt = self._build_simple_enhancement_prompt(
            table_name, schema, description, sample_data, existing_metadata
        )
        
        try:
            # Call LLM with simple prompt
            response = self.llm_client.invoke([
                {"role": "system", "content": "You are a database expert. Generate metadata in JSON format only."},
                {"role": "user", "content": prompt}
            ])
            
            # Parse response
            enhanced_data = self._parse_llm_response(response.content)
            
            # Validate and clean results
            enhanced_data = self._validate_enhancement(table_name, enhanced_data)
            
            # Ensure minimum required fields are never empty
            if not enhanced_data.get('keywords'):
                enhanced_data['keywords'] = self._generate_fallback_keywords(table_name, schema)
            if not enhanced_data.get('trigger_words'):
                enhanced_data['trigger_words'] = self._generate_fallback_trigger_words(table_name, schema)
            if not enhanced_data.get('description') or len(enhanced_data.get('description', '')) < 50:
                enhanced_data['description'] = self._generate_fallback_description(table_name, schema)
            
            self.logger.info(f"[ENHANCEMENT_ENGINE] Enhanced {table_name}: description={len(enhanced_data.get('description', ''))} chars, keywords={len(enhanced_data.get('keywords', []))}, trigger_words={len(enhanced_data.get('trigger_words', []))}")
            
            return enhanced_data
            
        except Exception as e:
            self.logger.error(f"[ENHANCEMENT_ENGINE] Failed to enhance {table_name}: {e}")
            # Return fallback enhancement
            return self._create_fallback_enhancement(table_name, schema, description)
            
    def _build_simple_enhancement_prompt(self, table_name: str, schema: Dict[str, Any],
                                       description: str, sample_data: List[Dict],
                                       existing_metadata: Dict[str, Any]) -> str:
        """Build simple enhancement prompt"""
        
        # Extract field names
        field_names = list(schema.keys()) if schema else []
        
        # Build prompt
        prompt = f"""You are a database documentation expert. Generate comprehensive metadata for database table: {table_name}

CURRENT DESCRIPTION: {description[:200] if description else 'No description available'}

TABLE FIELDS: {', '.join(field_names[:15])}

REQUIREMENTS:
1. Generate a DETAILED description (300-500 characters) that includes:
   - What specific data the table contains
   - Time period coverage (years, temporal scope)
   - Geographic scope (countries, regions, global)
   - Key measurements and units
   - Data sources and collection methods
   - Primary use cases and analytical purposes
   - Important limitations or caveats

2. Include temporal information in description:
   - Years covered (e.g., "1990-2023", "annual data from 2000-2022")
   - Frequency (annual, quarterly, monthly)
   - Time series nature if applicable

3. Generate 10 domain-specific keywords that would help users find this table

4. Generate 10 natural language phrases that would trigger queries to this table

Generate JSON with:
{{
  "description": "Detailed 300-500 character description including temporal coverage, geographic scope, measurements, and use cases",
  "keywords": ["domain1", "domain2", "domain3", "temporal", "geographic", "measurement_type", "data_source", "use_case", "indicator_type", "region"],
  "trigger_words": ["natural phrase 1", "natural phrase 2", "natural phrase 3", "temporal query phrase", "geographic query phrase", "measurement phrase", "comparison phrase", "trend phrase", "analysis phrase", "specific use case"]
}}

EXAMPLE for temporal table:
"Annual GDP data by country from 1990-2023, covering 195 nations with quarterly economic indicators measured in USD billions, sourced from World Bank national accounts, used for economic growth analysis and cross-country comparisons."

Return ONLY valid JSON."""
        
        return prompt
        
    def _parse_llm_response(self, response_text: str) -> Dict[str, Any]:
        """Parse LLM response and extract JSON"""
        try:
            # Clean response text
            response_text = response_text.strip()
            
            # Look for JSON in response
            json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if json_match:
                json_text = json_match.group()
            else:
                json_text = response_text
                
            # Parse JSON
            parsed = json.loads(json_text)
            
            # Ensure required fields
            result = {
                'description': parsed.get('description', ''),
                'keywords': parsed.get('keywords', []),
                'trigger_words': parsed.get('trigger_words', [])
            }
            
            return result
            
        except json.JSONDecodeError as e:
            self.logger.error(f"[ENHANCEMENT_ENGINE] Failed to parse JSON response: {e}")
            return {'description': '', 'keywords': [], 'trigger_words': []}
    
    def _generate_fallback_keywords(self, table_name: str, schema: Dict[str, Any]) -> List[str]:
        """Generate generic, schema-driven fallback keywords (no table-specific hardcoding)."""
        stop = {
            'table', 'data', 'dataset', 'report', 'reports', 'index', 'metrics', 'values',
            'the', 'and', 'for', 'with', 'from', 'into', 'over', 'under', 'per'
        }
        tokens: List[str] = []

        # Table-name-derived tokens/phrases
        table_parts = [p for p in re.split(r'[_\-\s]+', (table_name or '').lower()) if p]
        table_parts = [p for p in table_parts if len(p) > 2 and p not in stop]
        tokens.extend(table_parts)
        if table_parts:
            tokens.append(' '.join(table_parts[:3]))
            tokens.append(' '.join(table_parts[-2:]))

        # Schema-derived tokens
        field_names = list((schema or {}).keys()) if isinstance(schema, dict) else []
        for field in field_names[:8]:
            parts = [p for p in re.split(r'[_\-\s]+', str(field).lower()) if p]
            parts = [p for p in parts if len(p) > 2 and p not in stop]
            tokens.extend(parts[:2])

        # Generic discovery terms (domain-agnostic)
        tokens.extend(['time series', 'comparison', 'trend analysis'])

        # De-duplicate while preserving order
        seen = set()
        out: List[str] = []
        for token in tokens:
            token = token.strip()
            if not token:
                continue
            key = token.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(token)

        return out[:10]

    def _generate_fallback_trigger_words(self, table_name: str, schema: Dict[str, Any]) -> List[str]:
        """Generate generic trigger phrases from table/schema semantics (no hardcoded domains)."""
        table_readable = (table_name or '').replace('_', ' ').replace('-', ' ').strip().lower()
        if not table_readable:
            table_readable = 'table data'

        field_names = list((schema or {}).keys()) if isinstance(schema, dict) else []
        field_readable = [str(f).replace('_', ' ').replace('-', ' ').lower() for f in field_names[:4]]

        trigger_words = [
            f"show {table_readable}",
            f"compare {table_readable}",
            f"trends in {table_readable}",
            f"latest {table_readable}",
            f"analyze {table_readable}",
        ]

        for field in field_readable:
            trigger_words.append(f"{field} in {table_readable}")

        # De-duplicate while preserving order
        seen = set()
        out: List[str] = []
        for phrase in trigger_words:
            phrase = phrase.strip()
            if not phrase:
                continue
            key = phrase.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(phrase)

        return out[:10]

    def _validate_enhancement(self, table_name: str, enhanced_data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate and clean enhancement data"""
        
        # Clean description
        description = enhanced_data.get('description', '').strip()
        if len(description) < 20:
            description = f"Table {table_name} contains data with schema fields."
        
        # Clean keywords
        keywords = enhanced_data.get('keywords', [])
        if not isinstance(keywords, list):
            keywords = []
        # Remove duplicates and empty strings
        keywords = list(set(k.strip() for k in keywords if k and k.strip()))
        
        # Clean trigger words
        trigger_words = enhanced_data.get('trigger_words', [])
        if not isinstance(trigger_words, list):
            trigger_words = []
        # Remove duplicates and empty strings
        trigger_words = list(set(tw.strip() for tw in trigger_words if tw and tw.strip()))
        
        return {
            'description': description,
            'keywords': keywords[:15],  # Limit to 15 keywords
            'trigger_words': trigger_words[:10]  # Limit to 10 trigger words
        }
        
    def _create_fallback_enhancement(self, table_name: str, schema: Dict[str, Any], 
                                   description: str) -> Dict[str, Any]:
        """Create fallback enhancement when LLM fails"""
        
        # Generate basic keywords from table name and schema
        keywords = [table_name.lower()]
        if schema:
            field_names = list(schema.keys())
            keywords.extend([name.lower() for name in field_names[:5]])
        
        # Generate basic trigger words
        trigger_words = [
            f"data from {table_name}",
            f"{table_name} information",
            f"analyze {table_name}"
        ]
        
        return {
            'description': description or f"Table {table_name} contains structured data.",
            'keywords': keywords[:15],
            'trigger_words': trigger_words[:10]
        }
        
    def enhance_all_tables(self, tables: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Enhance all tables efficiently
        
        Args:
            tables: List of table dictionaries with name, schema, etc.
            
        Returns:
            List of enhanced table dictionaries
        """
        self.logger.info(f"[ENHANCEMENT_ENGINE] Enhancing {len(tables)} tables")
        
        enhanced_tables = []
        
        for i, table in enumerate(tables):
            table_name = table.get('name', f'table_{i}')
            schema = table.get('schema', {})
            description = table.get('description', '')
            sample_data = table.get('sample_data', [])
            existing_metadata = table.get('metadata', {})
            
            # Enhance the table
            enhanced_data = self.enhance_table(
                table_name, schema, description, sample_data, existing_metadata
            )
            
            # Merge with original table data
            enhanced_table = table.copy()
            enhanced_table.update(enhanced_data)
            
            enhanced_tables.append(enhanced_table)
            
            # Log progress
            if (i + 1) % 10 == 0:
                self.logger.info(f"[ENHANCEMENT_ENGINE] Enhanced {i + 1}/{len(tables)} tables")
        
        self.logger.info(f"[ENHANCEMENT_ENGINE] Completed enhancing {len(enhanced_tables)} tables")
        return enhanced_tables
        
    def get_enhancement_statistics(self) -> Dict[str, Any]:
        """Get statistics about enhancement engine"""
        return {
            'llm_model': self.llm_config.get('model'),
            'base_url': self.llm_config.get('base_url'),
            'temperature': self.temperature,
            'num_ctx': self.num_ctx,
            'num_predict': self.num_predict,
            'llm_client_initialized': self.llm_client is not None
        }
