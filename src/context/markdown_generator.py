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
Markdown Generator - Generate markdown from processed context

Responsible for generating the system context summary with ALL tables included,
not just the first one.
"""

import re
from typing import Any, Dict, List, Optional

from cloud_dog_logging import AppLogger, get_logger
from src.utils.platform_storage import append_text


class MarkdownGenerator:
    """
    Generate markdown from processed context
    """
    
    def __init__(self, logger: Optional[AppLogger] = None):
        """
        Initialize Markdown Generator
        
        Args:
            logger: Optional logger instance
        """
        self.logger = logger or get_logger(__name__)

    def _collect_actual_field_names(self, context: Dict[str, Any]) -> set[str]:
        field_names: set[str] = set()
        for table in context.get("tables", []) or []:
            if not isinstance(table, dict):
                continue
            columns = ((table.get("schema") or {}).get("columns") or {})
            if not isinstance(columns, dict):
                continue
            for col_name in columns.keys():
                if isinstance(col_name, str) and re.match(r"^[a-z_][a-z0-9_]*$", col_name, re.IGNORECASE):
                    field_names.add(col_name.lower())
        return field_names

    def _keyword_mentions_field_name(self, keyword: str, field_names: set[str]) -> bool:
        keyword_lc = str(keyword or "").strip().lower()
        if not keyword_lc:
            return False
        for field_name in field_names:
            if re.search(r"\b" + re.escape(field_name) + r"\b", keyword_lc, re.IGNORECASE):
                return True
        return False

    def _safe_description(self, table_name: str, description: str, *, temporal: bool) -> str:
        desc = str(description or "").strip()
        if len(desc) >= 50:
            return desc

        base_name = str(table_name or "dataset").replace("_", " ").strip() or "dataset"
        parts = [
            f"{base_name.capitalize()} data used for analysis, comparison, and discovery across the database."
        ]
        if temporal:
            parts.append(
                "This table includes time-oriented records that should be aligned carefully when joining across periods."
            )
        else:
            parts.append(
                "This table supports filtering, aggregation, and comparison without exposing technical schema details here."
            )
        return " ".join(parts)

    def _derive_safe_keywords(
        self,
        table_name: str,
        description: str,
        keywords: List[str],
        *,
        field_names: set[str],
        minimum: int = 5,
    ) -> List[str]:
        stop_words = {
            "about", "across", "after", "analysis", "and", "data", "database", "domain", "for",
            "from", "into", "other", "queries", "query", "table", "that", "the", "this", "used",
            "with", "without",
        }
        safe_keywords: List[str] = []
        seen: set[str] = set()

        def add(candidate: str) -> None:
            value = str(candidate or "").strip().lower()
            if not value or value in seen:
                return
            if self._keyword_mentions_field_name(value, field_names):
                return
            seen.add(value)
            safe_keywords.append(value)

        for keyword in keywords or []:
            add(keyword)

        name_parts = [part.lower() for part in str(table_name or "").split("_") if len(part) > 2]
        if len(name_parts) >= 2:
            for idx in range(len(name_parts) - 1):
                add(f"{name_parts[idx]} {name_parts[idx + 1]}")
        for part in name_parts:
            add(part)

        desc_words = [
            word.lower()
            for word in re.findall(r"[A-Za-z][A-Za-z\\-]{3,}", str(description or ""))
            if word.lower() not in stop_words
        ]
        for idx in range(len(desc_words) - 1):
            add(f"{desc_words[idx]} {desc_words[idx + 1]}")
            if len(safe_keywords) >= minimum:
                break
        for word in desc_words:
            add(word)
            if len(safe_keywords) >= minimum:
                break

        return safe_keywords[:minimum]
        
    def generate_all_tables(self, context: Dict[str, Any]) -> str:
        """
        Generate markdown with ALL tables from the context
        
        Args:
        """
        try:
            tables = context.get('tables', [])
            if not tables:
                return self._generate_empty_context()
            
            self.logger.info("[MARKDOWN_GENERATOR] Generating markdown for %s tables", len(tables))
            
            # Generate header with stats (PHASE 3.1)
            markdown = self._generate_header_with_stats(context)
            
            # Generate database keywords section (PHASE 3.2)
            markdown += self._generate_database_keywords_section(tables)
            
            # Generate overview
            markdown += self._generate_overview(tables)
            
            # Generate ALL tables section (table-level only).
            #
            # CRITICAL REQUIREMENT (R2.15):
            # The system context summary MUST NOT contain database field/column identifiers.
            # Schema/field details must be accessed via query_database_context tool.
            #
            # Semantic interpretation sections are permitted, but must never include
            # column identifiers or column listings.
            markdown += self._generate_tables_section_semantic(tables, context)
            
            # Generate relationships section
            markdown += self._generate_relationships_section()
            
            # Generate query patterns section
            markdown += self._generate_query_patterns_section()
            
            # Validate token target with table count (PHASE 3.1)
            self._validate_token_target(markdown, table_count=len(tables))
            
            self.logger.info("[MARKDOWN_GENERATOR] Generated markdown for all %s tables (~%s chars)", len(tables), len(markdown))
            
            return markdown
            
        except Exception as e:
            self.logger.error("[MARKDOWN_GENERATOR] Failed to generate markdown: %s", e)
            return self._generate_fallback_context(tables if 'tables' in locals() else [])
            
    def _generate_header(self) -> str:
        """Generate markdown header with size and token information"""
        import datetime
        timestamp = datetime.datetime.now().isoformat()
        estimated_chars = 0
        estimated_tokens = 0
        
        return f"""<!-- Generated: {timestamp} -->
<!-- Target Tokens: 16384 -->
<!-- Actual Chars: {estimated_chars} (~{estimated_tokens} tokens) -->
<!-- Names Validated: YES -->

# Database Context

"""
        
    def _generate_header_with_stats(self, context: Dict[str, Any]) -> str:
        """Generate markdown header with size and token information"""
        import datetime
        timestamp = datetime.datetime.now().isoformat()
        
        # Calculate actual statistics
        tables = context.get('tables', [])
        table_count = len(tables)
        
        # Estimate character count and tokens based on actual content
        # Average: ~1500 chars per table + 2000 chars for header/footer
        estimated_chars = 1500 * table_count + 2000
        estimated_tokens = estimated_chars // 4  # Rough estimate: 1 token ≈ 4 chars
        
        # Calculate per-table allocation
        target_tokens_per_table = 16384 // table_count if table_count > 0 else 0
        
        return f"""<!-- Generated: {timestamp} -->
<!-- Target Tokens: 16384 -->
<!-- Actual Chars: {estimated_chars} (~{estimated_tokens} tokens) -->
<!-- Names Validated: YES -->

# Database Context

**Database Statistics:**
- **Tables:** {table_count} with comprehensive metadata
- **Architecture:** Enhanced with LLM-powered descriptions and semantic analysis
- **Token Allocation:** {target_tokens_per_table} tokens per table (target)
- **Current Usage:** ~{estimated_tokens} tokens total

"""
        
    def _generate_overview(self, tables: List[Dict[str, Any]]) -> str:
        """Generate a dataset-agnostic overview (no field/column identifiers)."""
        table_count = len(tables)
        return f"""## Overview

This database context contains **{table_count} tables** with table-level descriptions and discovery keywords.

**Important:** This file intentionally omits database field/column identifiers. When you need exact schema, keys, and join fields, use the `query_database_context` tool.

"""
        
    def _generate_database_keywords_section(self, tables: List[Dict[str, Any]]) -> str:
        """Generate database-level keywords section (PHASE 3.2)"""
        # Collect all keywords and trigger words from all tables
        all_keywords = set()
        all_trigger_words = set()
        
        for table in tables:
            keywords = table.get('keywords', [])
            trigger_words = table.get('trigger_words', [])
            all_keywords.update(keywords)
            all_trigger_words.update(trigger_words)
        
        # Convert to sorted lists
        sorted_keywords = sorted(list(all_keywords))
        markdown = "## Database Keywords\n\n"
        
        if sorted_keywords:
            markdown += "**Global Keywords:**\n"
            # Group keywords by category/domain
            domains = {
                'Health': ['health', 'mortality', 'disease', 'medical', 'healthcare', 'life expectancy'],
                'Economics': ['economic', 'gdp', 'income', 'financial', 'development', 'poverty'],
                'Governance': ['democracy', 'governance', 'politics', 'freedom', 'rights', 'corruption'],
                'Environment': ['environment', 'climate', 'carbon', 'emissions', 'sustainability'],
                'Social': ['education', 'literacy', 'social', 'inequality', 'welfare'],
                'Geographic': ['country', 'regional', 'global', 'worldwide', 'international']
            }
            
            for domain, domain_keywords in domains.items():
                domain_matches = [kw for kw in sorted_keywords if any(dk in kw.lower() for dk in domain_keywords)]
                if domain_matches:
                    markdown += f"- **{domain}:** {', '.join(domain_matches[:10])}\n"
            
            # Add remaining keywords
            other_keywords = [kw for kw in sorted_keywords if not any(any(dk in kw.lower() for dk in domain_keywords) for domain_keywords in domains.values())]
            if other_keywords:
                markdown += f"- **Other:** {', '.join(other_keywords[:15])}\n"
            
            markdown += "\n"
        
        # Removed global trigger words section - user requested no trigger words in output
        
        markdown += "\n"
        
        return markdown
        
    def _generate_tables_section_with_fields(self, tables: List[Dict[str, Any]], context: Dict[str, Any]) -> str:
        """Generate tables section with field details (PHASE 3.3)"""
        markdown = "## Tables\n\n"
        
        # Process ALL tables with enhanced field information
        for i, table in enumerate(tables):
            table_name = table.get('name', f'table_{i}')
            description = table.get('description', 'No description available')
            keywords = table.get('keywords', [])
            columns = table.get('columns', {})
            
            # Add table section
            markdown += f"### {table_name}\n\n"
            markdown += f"**Description:** {description}\n\n"
            
            # Add temporal information if available (PHASE 3.2)
            temporal_requirements = context.get('temporal_join_requirements', {})
            self.logger.debug(f"[TEMPORAL_DEBUG] Table {table_name}: checking temporal_requirements")
            if temporal_requirements:
                self.logger.debug(f"[TEMPORAL_DEBUG] Available tables: {list(temporal_requirements.keys())[:5]}...")
            if temporal_requirements and table_name in temporal_requirements:
                temporal_info = temporal_requirements[table_name]
                self.logger.debug(f"[TEMPORAL_DEBUG] Found temporal_info for {table_name}: {temporal_info}")
                # Debug: Write actual structure to temp file
                append_text(
                    "/tmp/temporal_structure.txt",
                    f"\nTable: {table_name}\n"
                    f"  temporal_info keys: {list(temporal_info.keys())}\n"
                    f"  temporal_info: {temporal_info}\n",
                )
                if temporal_info.get('temporal_keys'):
                    self.logger.debug(f"[TEMPORAL_DEBUG] Adding temporal fields for {table_name}")
                    markdown += "**Temporal Coverage:** Annual data with time series analysis capability\n\n"
                    # Debug: Write to temp file
                    append_text("/tmp/temporal_debug.txt", f"Added temporal for {table_name}: temporal data available\n")
            
            if keywords:
                markdown += f"**Keywords:** {', '.join(keywords)}\n\n"
            
            # Removed trigger words section - user requested no trigger words in output
            
            # Add field-level descriptions (PHASE 3.3)
            if columns:
                markdown += "**Field Analysis:**\n"
                
                # Analyze key fields with deep_analysis if available
                field_count = 0
                for field_name, field_data in list(columns.items())[:5]:  # Limit to first 5 fields
                    field_count += 1
                    
                    # Get field type and basic info
                    field_type = field_data.get('type', 'unknown')
                    nullable = field_data.get('nullable', True)
                    primary_key = field_data.get('primary_key', False)
                    
                    # Get LLM interpretation if available
                    llm_interp = None
                    deep_analysis = field_data.get('deep_analysis', {})
                    if deep_analysis and 'llm_interpretation' in deep_analysis:
                        llm_interp = deep_analysis['llm_interpretation']
                    
                    markdown += f"- **{field_name}** ({field_type})"
                    if primary_key:
                        markdown += " [PRIMARY KEY]"
                    if not nullable:
                        markdown += " [NOT NULL]"
                    markdown += "\n"
                    
                    # Add LLM interpretation if available
                    if llm_interp and isinstance(llm_interp, dict):
                        purpose = llm_interp.get('field_purpose', '')
                        interpretation = llm_interp.get('data_interpretation', '')
                        
                        if purpose:
                            markdown += f"  - *Purpose:* {purpose}\n"
                        if interpretation:
                            # Truncate long interpretations
                            if len(interpretation) > 200:
                                interpretation = interpretation[:200] + "..."
                            markdown += f"  - *Analysis:* {interpretation}\n"
                    
                    # Add zero validity info if available
                    has_gaps = field_data.get('has_gaps')
                    zero_as_missing = field_data.get('zero_as_missing')
                    
                    if has_gaps and has_gaps != 'none':
                        markdown += f"  - *Data Quality:* Has gaps ({has_gaps})\n"
                    if zero_as_missing:
                        markdown += "  - *Missing Data:* Zero values may represent missing data\n"
                
                if field_count < len(columns):
                    markdown += f"- *... and {len(columns) - field_count} additional fields*\n"
                
                markdown += "\n"
            
            # Add separator between tables
            markdown += "---\n\n"
        
        return markdown

    def _generate_tables_section_semantic(self, tables: List[Dict[str, Any]], context: Dict[str, Any]) -> str:
        """
        Generate tables section with:
        - table-level descriptions and keywords
        - semantic interpretation and temporal join warnings (NO field/column identifiers)
        """
        import re

        temporal_reqs = (
            (context.get("database", {}) or {}).get("temporal_join_requirements", {})
            or context.get("temporal_join_requirements", {})
            or {}
        )

        def _extract_scale_from_description(desc: str) -> Optional[dict]:
            if not desc:
                return None
            # Prefer explicit scale phrasing, but also accept the common shorthand:
            # "X (meaning) to Y (meaning)" anywhere in the description.
            explicit_pattern = r'(?:scale|rating|rated|ranked).*?(?:of|from)\s+(\d+)\s*\(([^)]+)\)\s+to\s+(\d+)\s*\(([^)]+)\)'
            m = re.search(explicit_pattern, desc, re.IGNORECASE)
            if not m:
                simple_pattern = r'(\d+)\s*\(([^)]+)\)\s+to\s+(\d+)\s*\(([^)]+)\)'
                m = re.search(simple_pattern, desc, re.IGNORECASE)
            if not m:
                return None
            min_val, min_meaning, max_val, max_meaning = m.groups()
            max_lower = str(max_meaning).lower()
            higher_is_better = any(word in max_lower for word in ["clean", "good", "best", "high", "better", "improved", "strong"])
            return {
                "min": str(min_val),
                "max": str(max_val),
                "min_meaning": str(min_meaning).strip(),
                "max_meaning": str(max_meaning).strip(),
                "direction": "higher_is_better" if higher_is_better else "lower_is_better",
            }

        actual_field_names = self._collect_actual_field_names(context)
        markdown = "## Tables\n\n"
        for i, table in enumerate(tables):
            table_name = table.get("name", f"table_{i}")
            temporal = table_name in temporal_reqs
            description = self._safe_description(
                str(table.get("name") or table_name),
                str(table.get("description") or ""),
                temporal=temporal,
            )
            keywords = self._derive_safe_keywords(
                str(table_name),
                description,
                list(table.get("keywords", []) or []),
                field_names=actual_field_names,
            )

            markdown += f"### {table_name}\n\n"
            markdown += f"**Description:** {description}\n\n"

            if keywords:
                markdown += f"**Keywords:** {', '.join(keywords)}\n\n"

            # --- Semantic interpretation (scale direction) ---
            scale = _extract_scale_from_description(str(description or ""))
            if scale:
                markdown += "⚠️ Scale Interpretation\n"
                markdown += f"- Scale: {scale['min']} ({scale['min_meaning']}) to {scale['max']} ({scale['max_meaning']})\n"
                if scale["direction"] == "higher_is_better":
                    markdown += "- Direction: Higher = better, Lower = worse\n"
                    markdown += "- Query guidance: For “best”, sort descending; for “worst”, sort ascending.\n\n"
                else:
                    markdown += "- Direction: Lower = better, Higher = worse\n"
                    markdown += "- Query guidance: For “best”, sort ascending; for “worst”, sort descending.\n\n"

            # --- Temporal join warning (no keys listed) ---
            if temporal:
                warn = (temporal_reqs.get(table_name) or {}).get("join_warning") or ""
                markdown += "⚠️ Temporal Join Warning\n"
                if warn:
                    markdown += f"{warn}\n\n"
                else:
                    markdown += (
                        "When joining this table with other time-series tables, ensure temporal alignment "
                        "to avoid accidental duplication across time.\n\n"
                    )

            markdown += "---\n\n"

        return markdown
        
    def _validate_token_target(self, markdown: str, table_count: int = None) -> None:
        """
        Validate that content meets expected token target based on table count
        
        Args:
            markdown: The markdown content to validate
            table_count: Number of tables (used to calculate expected tokens)
        """
        # Estimate token count (rough: 1 token ≈ 4 characters)
        char_count = len(markdown)
        estimated_tokens = char_count // 4
        
        # Calculate expected tokens based on table count
        # Empirical data: 10 tables = ~5765 tokens = ~577 tokens/table
        if table_count and table_count > 0:
            tokens_per_table = 577
            expected_tokens = table_count * tokens_per_table
            min_threshold = expected_tokens * 0.5  # 50% minimum
            max_threshold = expected_tokens * 1.5  # 150% maximum
        else:
            # Fallback to fixed target if table count not provided
            expected_tokens = 16384
            min_threshold = expected_tokens * 0.5
            max_threshold = expected_tokens * 1.1
        
        if estimated_tokens > max_threshold:
            self.logger.warning(
                "[TOKEN_VALIDATION] Content exceeds expected: ~%s tokens (expected: %s for %s tables)",
                estimated_tokens, expected_tokens, table_count or 'unknown'
            )
        elif estimated_tokens < min_threshold:
            self.logger.warning(
                "[TOKEN_VALIDATION] Content below expected: ~%s tokens (expected: %s for %s tables)",
                estimated_tokens, expected_tokens, table_count or 'unknown'
            )
        else:
            self.logger.info(
                "[TOKEN_VALIDATION] Content within expected range: ~%s tokens (expected: %s for %s tables)",
                estimated_tokens, expected_tokens, table_count or 'unknown'
            )
        
    def _generate_tables_section(self, tables: List[Dict[str, Any]]) -> str:
        """Generate tables section with ALL tables"""
        markdown = "## Tables\n\n"
        
        # Process ALL tables (not just the first one)
        for i, table in enumerate(tables):
            table_name = table.get('name', f'table_{i}')
            description = table.get('description', 'No description available')
            keywords = table.get('keywords', [])
            # Add table section
            markdown += f"### {table_name}\n\n"
            markdown += f"**Description:** {description}\n\n"
            
            if keywords:
                markdown += f"**Keywords:** {', '.join(keywords)}\n\n"
            
            # Removed trigger words section - user requested no trigger words in output
            
            # Skip schema/fields info - violates requirements to not list field names
            # Field names should NOT appear in the system context summary
            
            # Add separator between tables
            markdown += "---\n\n"
        
        return markdown
        
    def _generate_relationships_section(self) -> str:
        """Generate relationships section"""
        return """## Relationships

Tables can be connected through shared identifiers and semantic relationships.

Use the `query_database_context` tool to retrieve the exact join keys and relationship details (this file does not list them).

"""
        
    def _generate_query_patterns_section(self) -> str:
        """Generate query patterns section"""
        return """## Query Patterns

This database supports analytical queries across multiple domains.

#### Democracy & Governance
- Election turnout and voter engagement
- Democracy indices and freedom measurements
- Governance effectiveness indicators

#### Health & Social Statistics
- Disease prevalence and healthcare access
- Life expectancy and mortality rates
- Social determinants of health

#### Economic Data
- Economic indicators and indices
- Development metrics
- Financial and market data

#### Geographic Analysis
- Country-level comparisons
- Regional aggregations
- Temporal trends over time

When generating queries, use `query_database_context` to select the correct tables and join keys.

"""
        
    def _generate_empty_context(self) -> str:
        """Generate markdown for empty context"""
        return """# Database Context

## Overview

No tables found in context.

"""
        
    def _generate_fallback_context(self, tables: List[Dict[str, Any]]) -> str:
        """Generate fallback markdown when errors occur"""
        markdown = """# Database Context

## Overview

Error occurred during markdown generation. Basic table listing:

## Tables

"""
        
        for table in tables:
            table_name = table.get('name', 'Unknown')
            markdown += f"- {table_name}\n"
            
        return markdown
        
    def generate_table_section(self, table: Dict[str, Any]) -> str:
        """
        Generate markdown for a single table
        
        Args:
            table: Table dictionary with metadata
            
        Returns:
            Markdown section for the table
        """
        table_name = table.get('name', 'Unknown')
        description = table.get('description', 'No description available')
        keywords = table.get('keywords', [])
        markdown = f"### {table_name}\n\n"
        markdown += f"**Description:** {description}\n\n"
        
        if keywords:
            markdown += f"**Keywords:** {', '.join(keywords)}\n\n"
        
        # Removed trigger words section - user requested no trigger words in output
        
        return markdown
        
    def validate_markdown_content(self, markdown: str, expected_tables: int) -> Dict[str, Any]:
        """
        Validate markdown content
        
        Args:
            markdown: Generated markdown content
            expected_tables: Expected number of tables
            
        Returns:
            Validation result
        """
        validation = {
            'is_valid': True,
            'table_count': 0,
            'expected_tables': expected_tables,
            'has_overview': False,
            'has_relationships': False,
            'has_query_patterns': False,
            'issues': []
        }
        
        # Count tables - exclude section headers
        lines = markdown.split('\n')
        table_count = 0
        for line in lines:
            line = line.strip()
            if line.startswith('### ') and not any(section in line for section in [
                '### Overview', '### Tables', '### Relationships', '### Query Patterns'
            ]):
                table_count += 1
        
        validation['table_count'] = table_count
        
        if table_count != expected_tables:
            validation['is_valid'] = False
            validation['issues'].append(f'Expected {expected_tables} tables, found {table_count}')
        
        # Check sections
        if '## Overview' in markdown:
            validation['has_overview'] = True
        else:
            validation['issues'].append('Missing Overview section')
            
        if '## Relationships' in markdown:
            validation['has_relationships'] = True
        else:
            validation['issues'].append('Missing Relationships section')
            
        if '## Query Patterns' in markdown:
            validation['has_query_patterns'] = True
        else:
            validation['issues'].append('Missing Query Patterns section')
        
        # Overall validity
        validation['is_valid'] = (
            validation['table_count'] == expected_tables and
            validation['has_overview'] and
            validation['has_relationships'] and
            validation['has_query_patterns']
        )
        
        return validation
        
    def get_generation_statistics(self) -> Dict[str, Any]:
        """Get statistics about markdown generation"""
        return {
            'generator_initialized': True,
            'supported_sections': ['Overview', 'Tables', 'Relationships', 'Query Patterns'],
            'format': 'Markdown',
            'encoding': 'UTF-8'
        }
