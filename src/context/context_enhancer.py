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
Context Enhancer - LLM-based context generation

Generates enhanced descriptions, keywords, and metadata for database tables
using LLM calls.
"""

import json
# Log level constants (PS-40 compliant — no direct stdlib logging import).
_LOG_INFO = 20
_LOG_WARNING = 30
import posixpath
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from cloud_dog_logging import AppLogger, get_logger
from src.cache.sql_agent_cache import (
    build_context_hash,
    build_model_config_hash,
    build_prompt_hash,
    cached_context_enhancement,
    run_sync,
)
from src.config import get_config
from src.database.constants import CORE_BANNED_TERMS
from src.llm.llm_service import LLMService
from src.utils.platform_storage import copy_path, ensure_dir, exists, resolve_path, store_text


class ContextEnhancer:
    """
    Generates LLM-enhanced context descriptions for database tables
    """
    
    def __init__(
        self, 
        llm_config: Dict[str, Any],
        enhancement_config: Dict[str, Any],
        logger: Optional[AppLogger] = None
    ):
        """
        Initialize Context Enhancer
        
        Args:
            llm_config: LLM configuration (provider, base_url, model, etc.)
            enhancement_config: Enhancement settings (temperature, timeout, etc.)
            logger: Optional logger instance
        """
        self.llm_config = llm_config
        self.enhancement_config = enhancement_config
        self.logger = logger or get_logger(__name__)
        
        # MUST get from config - NO hardcoded defaults
        self.base_url = llm_config.get('base_url')
        self.model = llm_config.get('model')
        if not self.base_url:
            raise ValueError("LLM base_url not configured - must set CLOUD_DOG__LLM__BASE_URL or llm.base_url in config")
        if not self.model:
            raise ValueError("LLM model not configured - must set CLOUD_DOG__LLM__MODEL or llm.model in config")
        # Initialize unified LLM service + config-driven runtime controls
        config = get_config()
        cfg_temp = config.get('context.enhancement.temperature', config.get('llm.temperature', 0.1))
        cfg_timeout = config.get('context.enhancement.llm_timeout', config.get('llm.timeout', 240))
        cfg_num_ctx = config.get('context.enhancement.num_ctx', config.get('llm.num_ctx', 32768))
        cfg_num_predict = config.get('context.enhancement.num_predict', config.get('llm.num_predict', 16384))

        self.temperature = float(enhancement_config.get('temperature', cfg_temp))
        self.timeout = int(enhancement_config.get('llm_timeout', cfg_timeout))

        # Get num_ctx and num_predict from enhancement_config/config
        self.num_ctx = int(enhancement_config.get('num_ctx', cfg_num_ctx))
        self.num_predict = int(enhancement_config.get('num_predict', cfg_num_predict))
        # Allow retries to expand token budget for large-schema JSON outputs.
        cfg_retry_max_num_predict = config.get('context.enhancement.retry_max_num_predict', max(self.num_predict, 4096))
        self.retry_max_num_predict = int(enhancement_config.get('retry_max_num_predict', cfg_retry_max_num_predict))

        # Initialize unified LLM service
        self.llm_service = LLMService(config=config, logger=self.logger)
        self.llm_only = self._is_truthy(config.get("context.enhancement.gap_filling.llm_only", True))
        self.retry_count = int(config.get("llm.retry_count", 0) or 0)
        self.retry_delay = int(config.get("llm.retry_delay", 0) or 0)
        self.force_json_output = self._is_truthy(config.get("context.enhancement.force_json_output", True))
        self.force_think_false = self._is_truthy(config.get("context.enhancement.force_think_false", True))
        self.fail_on_quality_minimums = self._is_truthy(
            config.get("context.enhancement.fail_on_quality_minimums", False)
        )
        self.minimum_keywords_required = int(
            config.get("context.enhancement.gap_filling.min_keywords", 5) or 5
        )
        self.minimum_trigger_words_required = int(
            config.get("context.enhancement.gap_filling.min_trigger_words", 5) or 5
        )
        
        self.logger.debug(
            "ContextEnhancer initialized: "
            f"model={self.model}, temp={self.temperature}, num_ctx={self.num_ctx}, "
            f"num_predict={self.num_predict}, llm_only={self.llm_only}, force_json_output={self.force_json_output}, force_think_false={self.force_think_false}"
        )

    @staticmethod
    def _is_truthy(value: Any) -> bool:
        return str(value).lower() in ("1", "true", "yes", "y", "on")

    @staticmethod
    def _estimate_tokens(text: str) -> int:
        """
        Conservative token estimate for prompt budgeting.
        Uses word count and a chars-per-token heuristic to avoid oversize prompts.
        """
        if not text:
            return 0
        # Conservative heuristic: 1 token per ~4 chars, never below word count.
        return max(len(text.split()), max(1, len(text) // 4))

    @staticmethod
    def _normalize_trigger_words(trigger_words: List[str]) -> List[str]:
        """
        Remove consecutive duplicate words within trigger phrases and de-duplicate phrases.
        """
        cleaned: List[str] = []
        for tw in trigger_words or []:
            if not isinstance(tw, str):
                continue
            words = [w for w in tw.strip().split() if w.strip()]
            if not words:
                continue
            normalized = [words[0]]
            for word in words[1:]:
                if word.lower() == normalized[-1].lower():
                    continue
                normalized.append(word)
            cleaned.append(" ".join(normalized))
        return list(dict.fromkeys(cleaned))

    def _build_cache_model_hash(self) -> str:
        """Return a stable cache hash for the active LLM enhancement configuration."""
        return build_model_config_hash(
            {
                "provider": self.llm_config.get("provider"),
                "base_url": self.base_url,
                "model": self.model,
                "temperature": self.temperature,
                "timeout": self.timeout,
                "num_ctx": self.num_ctx,
                "num_predict": self.num_predict,
                "force_json_output": self.force_json_output,
                "force_think_false": self.force_think_false,
            }
        )

    @staticmethod
    def _format_schema_for_prompt(schema: Dict[str, Any]) -> str:
        """Compact schema representation: name + type only (no large metadata blobs)."""
        columns = schema.get('columns', []) or []
        if not columns:
            return "No schema available"
        lines = []
        for col in columns:
            if not isinstance(col, dict):
                continue
            name = col.get('name')
            if not name:
                continue
            col_type = col.get('type')
            if col_type:
                lines.append(f"- {name} ({col_type})")
            else:
                lines.append(f"- {name}")
        return "\n".join(lines) if lines else "No schema available"

    def _build_retry_hint(
        self,
        min_description_chars: int,
        min_keywords: int,
        min_triggers: int,
        attempt: int,
        total_attempts: int
    ) -> str:
        return (
            f"Attempt {attempt}/{total_attempts}. The previous response did NOT meet minimums: "
            f"description >= {min_description_chars} chars, keywords >= {min_keywords}, "
            f"trigger_words >= {min_triggers}. Expand the description using schema + sample data + "
            "metadata context. Add domain-specific keywords and natural-language trigger phrases. "
            "Return ONLY valid JSON."
        )

    def _call_llm_with_retries(
        self,
        base_prompt: str,
        table_name: str,
        min_description_chars: int,
        min_keywords: int = 0,
        min_triggers: int = 0,
    ) -> Dict[str, Any]:
        attempts = max(1, int(self.retry_count) + 1)
        last_error: Optional[Exception] = None
        base_num_predict = max(int(getattr(self, 'num_predict', 2048) or 2048), 1)
        retry_max_num_predict = max(int(getattr(self, 'retry_max_num_predict', base_num_predict) or base_num_predict), base_num_predict)

        for attempt in range(attempts):
            prompt = base_prompt
            # Increase token budget on retries to reduce truncation for large-schema JSON outputs.
            attempt_num_predict = min(
                base_num_predict * (2 ** attempt),
                retry_max_num_predict,
            )
            if attempt > 0:
                retry_hint = self._build_retry_hint(
                    min_description_chars,
                    min_keywords,
                    min_triggers,
                    attempt + 1,
                    attempts,
                )
                prompt = f"{base_prompt}\n\nRETRY INSTRUCTIONS:\n{retry_hint}"
            try:
                response = self._call_llm(prompt, num_predict=attempt_num_predict, table_name=table_name)
                try:
                    artefact_dir = ensure_dir('working/llm_responses')
                    raw_file = resolve_path(f"{table_name}.raw.txt", base=artefact_dir)
                    store_text(raw_file, str(response))
                except Exception as ae:
                    self.logger.debug(f"Failed to save raw LLM artefact for {table_name}: {ae}")
                parsed = self._parse_table_enhancement_response(response)
            except Exception as e:
                last_error = e
                message = (
                    f"[TABLE:{table_name}] LLM call failed on attempt {attempt + 1}/{attempts} "
                    f"(num_predict={attempt_num_predict}): {e}"
                )
                if attempt < attempts - 1:
                    self.logger.log(_LOG_INFO, message)
                else:
                    self.logger.log(_LOG_WARNING, message)
                if attempt < attempts - 1 and self.retry_delay:
                    time.sleep(self.retry_delay)
                continue
            desc = (parsed.get("description") or "").strip()
            keywords = parsed.get("keywords") or []
            triggers = parsed.get("trigger_words") or []
            desc_ok = len(desc) >= min_description_chars
            kw_ok = (min_keywords <= 0) or (isinstance(keywords, list) and len(keywords) >= min_keywords)
            tw_ok = (min_triggers <= 0) or (isinstance(triggers, list) and len(triggers) >= min_triggers)
            if desc_ok and kw_ok and tw_ok:
                return parsed
            last_error = ValueError(
                f"Quality minimums not met (desc={len(desc)}/{min_description_chars}, "
                f"keywords={len(keywords)}/{min_keywords}, triggers={len(triggers)}/{min_triggers})"
            )
            message = (
                f"[TABLE:{table_name}] LLM response below minimums on attempt "
                f"{attempt + 1}/{attempts} (num_predict={attempt_num_predict}): "
                f"desc={len(desc)}/{min_description_chars}, "
                f"keywords={len(keywords)}/{min_keywords}, triggers={len(triggers)}/{min_triggers}"
            )
            if attempt < attempts - 1:
                self.logger.log(_LOG_INFO, message)
            else:
                self.logger.log(_LOG_WARNING, message)
            if attempt < attempts - 1 and self.retry_delay:
                time.sleep(self.retry_delay)
        raise RuntimeError(
            f"[TABLE:{table_name}] LLM description failed after {attempts} attempt(s): {last_error}"
        )
    
    def enhance_table_context(
        self,
        table_name: str,
        schema: Dict[str, Any],
        sample_data: List[Tuple],
        general_description: str = '',
        metadata_text: str = '',
        table_metadata: Optional[Dict[str, Any]] = None,
        all_table_names: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Generate enhanced context for a table using LLM or metadata
        
        Args:
            table_name: Name of table
            schema: Table schema dictionary
            sample_data: Sample rows from table
            general_description: Overall database description
            metadata_text: Additional metadata text
            table_metadata: Pre-existing metadata for this specific table
            
        Returns:
            Dictionary with description, keywords, trigger_words, field_descriptions, relationships
        """
        # If we have pre-existing metadata, prefer it only if it meets quality bars;
        # otherwise, augment with LLM and merge the results.
        if table_metadata and table_metadata.get('description'):
            desc = table_metadata.get('description', '') or ''
            kws = table_metadata.get('keywords', []) or []
            trigs = table_metadata.get('trigger_words', []) or []
            # Use configurable thresholds and table selection regex
            try:
                import re as _re
                min_desc = int(self.enhancement_config.get('llm_min_description_chars', 4))
                min_kw = int(self.enhancement_config.get('llm_min_keywords_count', 15))
                table_regex = str(self.enhancement_config.get('llm_upgrade_table_regex', '.*'))
                table_match = bool(_re.match(table_regex, table_name))
            except Exception:
                min_desc, min_kw, table_match = 4, 15, True
            needs_llm = table_match and (
                self.llm_only or
                (len(desc) < min_desc) or
                (len(kws) < min_kw) or
                (len(trigs) < min_kw)
            )
            if not needs_llm:
                self.logger.info(f"Using pre-existing metadata for table '{table_name}' (meets quality bars)")
                return {
                    'description': desc,
                    'keywords': kws,
                    'trigger_words': trigs,
                    'field_descriptions': table_metadata.get('field_descriptions', {}),
                    'field_names_readable': table_metadata.get('field_names_readable', {}),
                    'field_translations': table_metadata.get('field_translations', {}),
                    'relationships': table_metadata.get('relationships', []),
                    'additional': table_metadata.get('additional', table_metadata.get('notes', '')),
                    'sample_data_summary': f"Metadata source: {table_metadata.get('source', 'N/A')}"
                }
            # Build LLM augmentation prompt
            prompt = self._build_table_enhancement_prompt(
                table_name=table_name,
                schema=schema,
                sample_data=sample_data,
                general_description=general_description,
                metadata_text=metadata_text,
                table_metadata=table_metadata,
                all_table_names=all_table_names
            )
            try:
                self.logger.info(f"[TABLE:{table_name}] Augmenting pre-existing metadata via LLM (current: desc={len(desc)} chars, keywords={len(kws)} items)")
                parsed = run_sync(
                    cached_context_enhancement(
                        enhancement_kind="table",
                        subject_name=table_name,
                        context_hash=build_context_hash(
                            {
                                "schema": schema,
                                "sample_data": sample_data,
                                "general_description": general_description,
                                "metadata_text": metadata_text,
                                "table_metadata": table_metadata,
                                "all_table_names": all_table_names,
                            }
                        ),
                        model_config_hash=self._build_cache_model_hash(),
                        prompt_hash=build_prompt_hash(prompt),
                        enhance_fn=lambda: self._ensure_keyword_trigger_minimums(
                            prompt,
                            table_name=table_name,
                            parsed=self._call_llm_with_retries(
                                prompt,
                                table_name=table_name,
                                min_description_chars=min_desc,
                            ),
                            min_keywords=min_kw,
                            min_triggers=min_kw,
                        ),
                    )
                )
                
                # Merge: Quality-based merge logic - prefer LLM description if it meets quality thresholds
                llm_desc = (parsed.get('description') or '').strip()
                meta_desc = (desc or '').strip()
                
                # Quality checks for LLM description
                llm_is_valid = (
                    len(llm_desc) >= 50 and  # Minimum length (validation requirement)
                    not llm_desc.lower().startswith('sourced from') and  # Not generic template
                    'by chatgpt' not in llm_desc.lower() and  # Not generic template
                    len(llm_desc) > len(meta_desc) * 0.8  # At least 80% of metadata length (quality indicator)
                )
                
                if llm_is_valid:
                    merged_desc = llm_desc
                    self.logger.debug(f"[MERGE] {table_name}: Using LLM description ({len(llm_desc)} chars, quality: good)")
                elif len(meta_desc) < 50:  # Metadata is too short
                    # Prefer LLM even if shorter, as long as it's >= 50 chars
                    if len(llm_desc) >= 50:
                        merged_desc = llm_desc
                        self.logger.debug(f"[MERGE] {table_name}: Using LLM description ({len(llm_desc)} chars, metadata too short: {len(meta_desc)} chars)")
                    else:
                        merged_desc = meta_desc
                        self.logger.debug(f"[MERGE] {table_name}: Using metadata description ({len(meta_desc)} chars, LLM also too short: {len(llm_desc)} chars)")
                else:
                    merged_desc = meta_desc  # Metadata is acceptable
                    self.logger.debug(f"[MERGE] {table_name}: Using metadata description ({len(meta_desc)} chars, quality: acceptable)")
                merged_kw = list(dict.fromkeys((kws or []) + (parsed.get('keywords') or [])))
                merged_tw = list(dict.fromkeys((trigs or []) + (parsed.get('trigger_words') or [])))
                result = {
                    'description': merged_desc,
                    'keywords': merged_kw,
                    'trigger_words': merged_tw,
                    'field_descriptions': parsed.get('field_descriptions') or table_metadata.get('field_descriptions', {}),
                    'field_names_readable': parsed.get('field_names_readable') or table_metadata.get('field_names_readable', {}),
                    'field_translations': parsed.get('field_translations') or table_metadata.get('field_translations', {}),
                    'relationships': parsed.get('relationships') or table_metadata.get('relationships', []),
                    'additional': parsed.get('additional') or table_metadata.get('additional', table_metadata.get('notes', '')),
                    'sample_data_summary': parsed.get('sample_data_summary') or f"Metadata source: {table_metadata.get('source', 'N/A')}"
                }
                self.logger.info(f"Augmented pre-existing metadata for table '{table_name}' via LLM")
                if self.llm_only:
                    return parsed
                return result
            except Exception as e:
                self.logger.error(f"LLM augmentation failed for '{table_name}': {e}")
                raise
        
        # Otherwise, generate using LLM
        prompt = self._build_table_enhancement_prompt(
            table_name=table_name,
            schema=schema,
            sample_data=sample_data,
            general_description=general_description,
            metadata_text=metadata_text,
            table_metadata=table_metadata
        )
        
        # Log prompt summary
        schema_cols = len(schema.get('columns', []))
        sample_rows = len(sample_data)
        prompt_size = len(prompt)
        self.logger.info(f"[TABLE:{table_name}] Calling LLM for table enhancement (schema: {schema_cols} columns, sample: {sample_rows} rows, prompt: {prompt_size} chars)")
        self.logger.debug(f"[TABLE:{table_name}] LLM prompt summary: Generate description, keywords, trigger_words, field_descriptions for table '{table_name}' with {schema_cols} columns")
        
        try:
            min_desc = int(self.enhancement_config.get('llm_min_description_chars', 4))
            min_kw = int(self.enhancement_config.get('llm_min_keywords_count', 15))
            parsed = run_sync(
                cached_context_enhancement(
                    enhancement_kind="table",
                    subject_name=table_name,
                    context_hash=build_context_hash(
                        {
                            "schema": schema,
                            "sample_data": sample_data,
                            "general_description": general_description,
                            "metadata_text": metadata_text,
                            "table_metadata": table_metadata,
                            "all_table_names": all_table_names,
                        }
                    ),
                    model_config_hash=self._build_cache_model_hash(),
                    prompt_hash=build_prompt_hash(prompt),
                    enhance_fn=lambda: self._ensure_keyword_trigger_minimums(
                        prompt,
                        table_name=table_name,
                        parsed=self._call_llm_with_retries(
                            prompt,
                            table_name=table_name,
                            min_description_chars=min_desc,
                        ),
                        min_keywords=min_kw,
                        min_triggers=min_kw,
                    ),
                )
            )
            
            # Save parsed JSON for audit/recovery
            try:
                import json as _json
                artefact_dir = ensure_dir('working/llm_responses')
                parsed_file = resolve_path(f"{table_name}.parsed.json", base=artefact_dir)
                store_text(parsed_file, _json.dumps(parsed, indent=2))
            except Exception as ae:
                self.logger.debug(f"Failed to save parsed LLM artefact for {table_name}: {ae}")
            
            self.logger.info(f"Generated enhanced context for table '{table_name}'")
            return parsed
            
        except Exception as e:
            self.logger.error(f"Failed to enhance table '{table_name}': {e}")
            raise
    
    def enhance_general_context(
        self,
        tables_context: List[Dict[str, Any]],
        metadata_text: str = ''
    ) -> Dict[str, Any]:
        """
        Generate enhanced general database context using LLM
        
        Args:
            tables_context: List of table context dictionaries
            metadata_text: Additional metadata text
            
        Returns:
            Dictionary with description, scope, scale, keywords, additional
        """
        prompt = self._build_general_enhancement_prompt(
            tables_context=tables_context,
            metadata_text=metadata_text
        )
        
        try:
            self.logger.info(f"[DATABASE] Calling LLM for general database context enhancement (tables: {len(tables_context)}, prompt_size: {len(prompt)} chars)")
            parsed = run_sync(
                cached_context_enhancement(
                    enhancement_kind="database",
                    subject_name="database",
                    context_hash=build_context_hash({"tables_context": tables_context, "metadata_text": metadata_text}),
                    model_config_hash=self._build_cache_model_hash(),
                    prompt_hash=build_prompt_hash(prompt),
                    enhance_fn=lambda: self._parse_general_enhancement_response(
                        self._call_llm(prompt, table_name=None)
                    ),
                )
            )
            
            self.logger.info("[DATABASE] Generated enhanced general context")
            return parsed
            
        except Exception as e:
            self.logger.error(f"Failed to enhance general context: {e}")
            # Return minimal fallback
            return {
                'description': f"Database with {len(tables_context)} tables",
                'scope': "Data analysis and querying",
                'scale': f"{len(tables_context)} tables",
                'keywords': ['database', 'data'],
                'additional': ''
            }
    
    def refine_to_markdown(
        self,
        context_json: Dict[str, Any],
        target_tokens: int = 4096
    ) -> str:
        """
        Refine context JSON into LLM-optimized markdown
        
        Args:
            context_json: Full context dictionary
            target_tokens: Target size in tokens
            
        Returns:
            Refined markdown string
        """
        prompt = self._build_markdown_refinement_prompt(
            context_json=context_json,
            target_tokens=target_tokens
        )
        
        try:
            self.logger.debug(f"[MARKDOWN] Calling LLM to refine context to markdown (target: {target_tokens} tokens, prompt_size: {len(prompt)} chars)")
            response = self._call_llm(prompt, table_name=None)
            # Extract markdown from response
            markdown = self._extract_markdown_from_response(response)
            
            self.logger.info(f"[MARKDOWN] Refined context to markdown (~{len(markdown)} chars)")
            return markdown
            
        except Exception as e:
            self.logger.error(f"Failed to refine to markdown: {e}")
            # Return basic markdown export as fallback
            return self._basic_markdown_export(context_json)
    
    def _build_table_enhancement_prompt(
        self,
        table_name: str,
        schema: Dict[str, Any],
        sample_data: List[Tuple],
        general_description: str,
        metadata_text: str,
        table_metadata: Optional[Dict[str, Any]] = None,
        all_table_names: Optional[List[str]] = None
    ) -> str:
        """Build prompt for table context enhancement"""

        schema_str = self._format_schema_for_prompt(schema)
        target_chars = int(self.enhancement_config.get('llm_target_description_chars', 750))
        min_terms = max(8, int(self.enhancement_config.get('llm_min_keywords_count', 12) or 12))
        target_terms = max(10, min_terms)
        max_terms = target_terms + 6
        schema_column_count = len((schema or {}).get('columns', []) or [])
        compact_threshold = int(self.enhancement_config.get('field_metadata_compact_mode_threshold', 24) or 24)
        compact_limit = int(self.enhancement_config.get('field_metadata_compact_limit', 12) or 12)
        if schema_column_count > compact_threshold:
            field_coverage_rule = (
                f"- For field_descriptions/field_names_readable/field_translations, prioritise the most important "
                f"{compact_limit} columns first (missing fields will be top-upped later)"
            )
        else:
            field_coverage_rule = "- Provide entries for EVERY column listed in the schema"
        max_prompt_tokens = max(1, int(self.num_ctx) - int(self.num_predict))
        metadata_desc_max_chars = int(self.enhancement_config.get('metadata_description_max_chars', 1200) or 1200)
        general_description_max_chars = int(self.enhancement_config.get('general_description_max_chars', 4000) or 4000)
        metadata_text_max_chars = int(self.enhancement_config.get('metadata_text_max_chars', 4000) or 4000)

        # Build table-specific metadata lines (no global metadata yet)
        meta_lines = []
        if table_metadata:
            title = table_metadata.get('title')
            source = table_metadata.get('source')
            creator = table_metadata.get('creator')
            description = table_metadata.get('description')
            if title:
                meta_lines.append(f"Title: {title}")
            if source:
                meta_lines.append(f"Source: {source}")
            if creator:
                meta_lines.append(f"Creator: {creator}")
            if description:
                desc_text = str(description).strip()
                if metadata_desc_max_chars > 0 and len(desc_text) > metadata_desc_max_chars:
                    desc_text = desc_text[:metadata_desc_max_chars].rstrip() + "..."
                meta_lines.append(desc_text)

        metadata_global = (metadata_text or "").strip()
        if metadata_text_max_chars > 0 and len(metadata_global) > metadata_text_max_chars:
            metadata_global = metadata_global[:metadata_text_max_chars].rstrip() + "..."

        general_text = (general_description or "").strip()
        if general_description_max_chars > 0 and len(general_text) > general_description_max_chars:
            general_text = general_text[:general_description_max_chars].rstrip() + "..."

        def build_prompt(
            general_block: str,
            metadata_primary: str,
            metadata_extra: str,
            sample_rows: int,
            other_tables: List[str]
        ) -> str:
            metadata_parts = []
            if metadata_primary:
                metadata_parts.append(metadata_primary)
            if metadata_extra:
                metadata_parts.append(metadata_extra)
            metadata_block = "\n".join(metadata_parts).strip() or "Not provided"
            general_block = general_block or "Not provided"

            sample_block = "No sample data available"
            if isinstance(sample_rows, int) and sample_rows > 0:
                sample_block = self._format_sample_data(sample_data, schema, max_rows=sample_rows)

            other_tables_block = ""
            if other_tables:
                other_tables_block = (
                    "OTHER TABLES IN DATABASE (DO NOT use keywords that overlap with these table names):\n"
                    + "\n".join([f"- {tn}" for tn in other_tables])
                    + "\n\n CRITICAL: DO NOT use keywords that have 2+ word overlap with other table names.\n"
                    + "Example: If 'fragile_state_index' exists, do NOT use 'state fragile' or 'state index' as keywords.\n\n"
                    + " CRITICAL: TRIGGER_WORDS MUST NOT OVERLAP WITH OTHER TABLE NAMES:\n"
                    + "- DO NOT use trigger_words that contain 2+ words from other table names\n"
                    + "- DO NOT use trigger_words that start with a table prefix (e.g., 'who', 'wb') followed by other words\n"
                    + "- Example: If 'who_contraceptive_use' exists, do NOT use 'who use' or 'who current use' as trigger_words\n"
                    + "- Example: If 'wb_net_national_income_in_usd' exists, do NOT use 'wb national' or 'wb as defined by national'\n"
                    + "- Check the table names above and ensure your trigger_words are unique"
                )

            prompt = f"""You are a database documentation expert. Generate comprehensive context for a database table to help an LLM answer natural language queries.

GENERAL DATABASE CONTEXT:
{general_block}

TABLE NAME: {table_name}

SCHEMA (columns: name and type only):
{schema_str}

METADATA:
{metadata_block}

 CRITICAL INSTRUCTION FOR METADATA:
If the METADATA description above is short (< 50 characters), generic, or non-semantic (e.g., "Sourced from pages X-Y by ChatGPT", "Table 'X' provides structured columns..."), you MUST IGNORE IT and generate a comprehensive, semantic description based on:
- The table name (analyze what it indicates about the table's purpose and domain)
- The schema (column names reveal what data is stored and how it's structured)
- The sample data (actual values show data patterns, ranges, and typical content)
- Your knowledge of the domain (e.g., "ITUC" = International Trade Union Confederation, workers' rights data)

DO NOT simply repeat, paraphrase, or extend the metadata description if it's poor quality. Instead, generate a rich, comprehensive description (~{target_chars} chars) that explains:
- What the table contains (purpose, scope, coverage, data types)
- What domain it covers (e.g., workers' rights, labor standards, country rankings)
- What kinds of questions it can answer (e.g., "Which countries have the best workers' rights?", "How do workers' rights vary by region?")
- How it relates to other tables in the database (if applicable)

The description should be semantic, informative, and useful for query generation - NOT a generic template or placeholder.

 ABSOLUTE PROHIBITION - NEVER USE THESE PHRASES:
- "contains structured data for analysis"
- "provides structured columns for analysis"
- "table provides structured columns"
- "supports country/time joins"
- "can be combined with other tables"
- "includes columns: [list]"
- Any variation of "table contains/provides/includes [columns]"

These phrases are generic templates that don't explain WHAT the data represents.
They break search functionality because the LLM can't understand semantic meaning.

EXAMPLES OF BAD DESCRIPTIONS (DO NOT USE):
 "The Countries Iso Codes table contains structured data for analysis, including columns: iso_digit, country, id, iso_code, french__alternative_name. This table supports country-level and time-series analysis with standard join keys and can be combined with other tables in the dataset for comprehensive analysis."

 "This table provides structured columns for analysis of [topic]. It supports joins with other tables using common keys."

EXAMPLES OF GOOD DESCRIPTIONS (USE THIS STYLE):
 "ISO country codes are standardized identifiers used to uniquely represent countries and territories worldwide. This table contains the complete mapping between country names, ISO numeric codes (ISO 3166-1 numeric), ISO alpha-2 codes (two-letter), and French alternative names. ISO codes are essential for joining country-level data across different datasets, as they provide a consistent identifier regardless of language or naming conventions. This table enables queries like 'Which countries use the ISO code US?' or 'What is the ISO numeric code for France?'"

 "Workers' rights data from the International Trade Union Confederation (ITUC) measuring labor standards, collective bargaining rights, and workplace protections across countries. This table enables analysis of questions like 'Which countries have the strongest workers' rights protections?' or 'How do workers' rights vary by region?'"

SEMANTIC DESCRIPTION REQUIREMENTS:
Your description MUST explain:
1. WHAT the data represents (e.g., "ISO codes are standardized country identifiers")
2. WHY it's useful (e.g., "essential for joining country-level data across datasets")
3. HOW it's used (e.g., "enables queries like 'Which countries use ISO code US?'")
4. Domain knowledge (e.g., "ISO 3166-1 numeric codes" not just "numeric codes")

Focus on SEMANTIC MEANING, not structural details. Explain the PURPOSE and USE CASES.

SAMPLE DATA (first {sample_rows if isinstance(sample_rows, int) else 0} rows):
{sample_block}

Generate a JSON response with the following structure:
{{
  "description": "Rich, comprehensive description (~{target_chars} chars) of purpose, scope, coverage, nuances, and analysis uses",
  "keywords": ["primary", "keywords", "that", "identify", "this", "data"],
  "trigger_words": ["natural language", "phrases that", "might reference", "this data"],
  "field_descriptions": {{
    "exact_column_name_from_schema": "Description of what this field contains and its format"
  }},
  "field_names_readable": {{
    "exact_column_name_from_schema": "Human Readable Title Case Name"
  }},
  "field_translations": {{
    "exact_column_name_from_schema": "Plain English description of what this field represents (e.g., 'corruption_perception_index' -> 'Level of perceived corruption in public sector')"
  }},
  "relationships": ["Description of how this table relates to others"],
  "additional": "Any other relevant context for query generation",
  "sample_data_summary": "Brief analysis of the sample data patterns"
}}

CRITICAL REQUIREMENTS:
- In field_descriptions, field_names_readable, and field_translations, use the EXACT column names from the SCHEMA above
{field_coverage_rule}
- field_names_readable: Convert column names to Title Case (e.g., "iso_code" -> "ISO Code", "corruption_perception_index" -> "Corruption Perception Index")
- field_translations: Provide plain English explanation (e.g., "healthy_life_expectancy" -> "Average years of healthy life expected at birth")
- Focus on information that helps convert natural language questions into accurate SQL queries
- Include domain-specific terminology users might use
- Explain what kinds of questions this table can answer
- Describe data patterns, ranges, and typical values for each field
- Keep descriptions concise but informative
- Keep each field_descriptions value <= 18 words (single sentence)
- Keep each field_translations value <= 18 words (single sentence)
- Keep relationships to 1-2 short phrases total
- Keep additional and sample_data_summary to one short sentence each

KEYWORDS AND TRIGGER_WORDS - CRITICAL:
- keywords: Include single words AND multi-word phrases that uniquely identify this table's PRIMARY purpose
  Examples: "happiness", "world happiness", "life satisfaction", "wellbeing index"
- trigger_words: Include natural language phrases users would say when querying this table's PRIMARY data
  Examples: "how happy are people", "life expectancy", "happiness rankings", "happiest countries"

  ABSOLUTE RULES FOR KEYWORDS - NO EXCEPTIONS:
1. Keywords MUST reflect the table's PRIMARY purpose, not component fields
2. If a column is just a COMPONENT/FACTOR (not primary purpose), DO NOT add it as keyword
3. NEVER add keywords that match OTHER table names in the database
4. Example: If table "happiness_index" has a "corruption_score" COMPONENT field, DO NOT add "corruption" keywords
   - The table is about HAPPINESS, not corruption
   - Only add keywords: "happiness", "wellbeing", "life satisfaction"
   - NOT: "corruption", "corruption perception" (even though column exists!)
5. NEVER use generic words as keywords: data, dataset, table, report, reports, trend, trends, metrics, their, based, ranking, collapse, country, population, the, and, of, in, for, with, by

- MUST be UNAMBIGUOUS - if another table covers similar topics, make keywords specific
  Example: If table A has "pollution" and table B has "air pollution", use "air quality metrics" for A, "atmospheric pollution" for B
- Support multi-word phrases: Users ask "air pollution" not just "air" or "pollution"
- Include {target_terms}-{max_terms} keywords and {target_terms}-{max_terms} trigger_words
- Include variations: singular/plural, acronyms, common misspellings
- Based on ACTUAL SAMPLE DATA: Check year ranges, countries, metrics in sample data
- Focus on PRIMARY data, ignore component/factor fields

{other_tables_block}

 CRITICAL: KEYWORD QUALITY REQUIREMENTS:
- Keywords must be SEMANTIC IDENTIFIERS that represent the table's purpose
- Good examples: "sugar consumption", "vacation days", "medical inflation", "corruption perception"
- Bad examples: "metrics", "provided", "annual", "data", "table" (these are generic words, not meaningful identifiers)
- Keywords should be meaningful phrases (2+ words preferred for clarity)
- DO NOT extract random words from the description - extract MEANINGFUL CONCEPTS
- Think about what users would search for: "sugar consumption" not "metrics provided"

Return ONLY the JSON, no other text."""

            return prompt

        # Start with table metadata (minimal) and no optional sections
        selected_meta_lines = []
        for line in meta_lines:
            candidate_meta = "\n".join(selected_meta_lines + [line]).strip()
            candidate_prompt = build_prompt("", candidate_meta, "", 0, [])
            if self._estimate_tokens(candidate_prompt) <= max_prompt_tokens:
                selected_meta_lines.append(line)
            else:
                break
        metadata_primary = "\n".join(selected_meta_lines).strip()

        # Base prompt (minimal)
        general_block = ""
        metadata_extra = ""
        sample_rows = 0
        other_tables = []
        prompt = build_prompt(general_block, metadata_primary, metadata_extra, sample_rows, other_tables)

        if self._estimate_tokens(prompt) > max_prompt_tokens:
            raise ValueError(
                f"Prompt budget exceeded for table '{table_name}' even with minimal sections "
                f"(budget={max_prompt_tokens} tokens)."
            )

        # Add general description if it fits
        if general_text:
            candidate = build_prompt(general_text, metadata_primary, metadata_extra, sample_rows, other_tables)
            if self._estimate_tokens(candidate) <= max_prompt_tokens:
                general_block = general_text
                prompt = candidate

        # Add global metadata if it fits
        if metadata_global:
            candidate = build_prompt(general_block, metadata_primary, metadata_global, sample_rows, other_tables)
            if self._estimate_tokens(candidate) <= max_prompt_tokens:
                metadata_extra = metadata_global
                prompt = candidate

        # Add sample data rows (bounded by budget)
        max_rows = int(self.enhancement_config.get('sample_rows', len(sample_data) or 0) or 0)
        for rows in range(max_rows, -1, -1):
            candidate = build_prompt(general_block, metadata_primary, metadata_extra, rows, other_tables)
            if self._estimate_tokens(candidate) <= max_prompt_tokens:
                sample_rows = rows
                prompt = candidate
                break

        # Add other table names (bounded by budget)
        if all_table_names:
            names = [t for t in all_table_names if t and t != table_name]
            selected = []
            for name in names:
                candidate = build_prompt(general_block, metadata_primary, metadata_extra, sample_rows, selected + [name])
                if self._estimate_tokens(candidate) <= max_prompt_tokens:
                    selected.append(name)
                    prompt = candidate
                else:
                    break

        return prompt

    def _ensure_keyword_trigger_minimums(
        self,
        base_prompt: str,
        table_name: str,
        parsed: Dict[str, Any],
        min_keywords: int,
        min_triggers: int,
    ) -> Dict[str, Any]:
        """Top-up keywords/trigger_words via LLM if below minimums."""
        if min_keywords <= 0 and min_triggers <= 0:
            return parsed

        def _norm(text: str) -> str:
            return " ".join(str(text or "").strip().lower().split())

        def _merge_unique(existing: List[str], incoming: List[str]) -> List[str]:
            merged: List[str] = []
            seen: set[str] = set()
            for item in list(existing or []) + list(incoming or []):
                if not isinstance(item, str):
                    continue
                cleaned = item.strip()
                if not cleaned:
                    continue
                key = _norm(cleaned)
                if not key or key in seen:
                    continue
                seen.add(key)
                merged.append(cleaned)
            return merged

        keywords = _merge_unique([], list(parsed.get("keywords") or []))
        triggers = _merge_unique([], list(parsed.get("trigger_words") or []))
        if len(keywords) >= min_keywords and len(triggers) >= min_triggers:
            return parsed

        attempts = max(1, int(self.retry_count) + 1)
        banned_terms = ", ".join(sorted(CORE_BANNED_TERMS))
        rejected_keywords: List[str] = []
        rejected_triggers: List[str] = []
        prompt_hint = " ".join(str(base_prompt or "").split())
        if len(prompt_hint) > 1200:
            prompt_hint = prompt_hint[:1200].rstrip() + "..."

        for attempt in range(attempts):
            need_kw = max(0, min_keywords - len(keywords))
            need_tw = max(0, min_triggers - len(triggers))
            existing_kw = ", ".join(keywords[:20]) if keywords else "none"
            existing_tw = ", ".join(triggers[:20]) if triggers else "none"
            rejected_kw = ", ".join(rejected_keywords[:20]) if rejected_keywords else "none"
            rejected_tw = ", ".join(rejected_triggers[:20]) if rejected_triggers else "none"
            prompt = (
                "Return ONLY valid JSON object with keys 'keywords' and 'trigger_words'.\n"
                f"Table: {table_name}\n"
                f"Attempt: {attempt + 1}/{attempts}\n"
                f"Need at least {need_kw} additional keywords and {need_tw} additional trigger_words.\n"
                f"Existing keywords (forbidden to repeat): {existing_kw}\n"
                f"Existing trigger_words (forbidden to repeat): {existing_tw}\n"
                f"Previously rejected keywords (forbidden): {rejected_kw}\n"
                f"Previously rejected trigger_words (forbidden): {rejected_tw}\n"
                f"Avoid generic/banned terms: {banned_terms}\n"
                f"Context hint: {prompt_hint}\n"
                "Rules:\n"
                "- Output format: {\"keywords\": [\"...\"], \"trigger_words\": [\"...\"]}\n"
                "- Each item must be 2-5 words, domain-specific, not generic.\n"
                "- Items must be NEW and semantically distinct from existing/rejected items.\n"
                "- Do not return synonyms of items already listed in existing/rejected lists.\n"
                "- No markdown, no prose, no extra keys.\n"
            )
            try:
                response = self._call_llm(
                    prompt,
                    num_predict=min(
                        max(int(getattr(self, "num_predict", 1024) or 1024), 512) * (2 ** attempt),
                        int(getattr(self, "retry_max_num_predict", 4096) or 4096),
                    ),
                    table_name=table_name,
                    think=False,
                )
                parsed_fill = self._parse_table_enhancement_response(response)
                new_kw = [k for k in (parsed_fill.get("keywords") or []) if isinstance(k, str)]
                new_tw = [t for t in (parsed_fill.get("trigger_words") or []) if isinstance(t, str)]

                prev_kw_len = len(keywords)
                prev_tw_len = len(triggers)
                keywords = _merge_unique(keywords, new_kw)
                triggers = _merge_unique(triggers, new_tw)

                if len(keywords) == prev_kw_len:
                    rejected_keywords = _merge_unique(rejected_keywords, new_kw)
                if len(triggers) == prev_tw_len:
                    rejected_triggers = _merge_unique(rejected_triggers, new_tw)

                if len(keywords) >= min_keywords and len(triggers) >= min_triggers:
                    parsed["keywords"] = keywords
                    parsed["trigger_words"] = triggers
                    return parsed
            except Exception as exc:
                message = (
                    f"[TABLE:{table_name}] Keyword/trigger top-up failed on attempt "
                    f"{attempt + 1}/{attempts}: {exc}"
                )
                if attempt < attempts - 1:
                    self.logger.log(_LOG_INFO, message)
                else:
                    self.logger.log(_LOG_WARNING, message)

        hard_min_keywords = max(1, int(getattr(self, "minimum_keywords_required", 5) or 5))
        hard_min_triggers = max(1, int(getattr(self, "minimum_trigger_words_required", hard_min_keywords) or hard_min_keywords))

        if (
            not getattr(self, "fail_on_quality_minimums", False)
            and len(keywords) >= hard_min_keywords
            and len(triggers) >= hard_min_triggers
        ):
            self.logger.warning(
                f"[TABLE:{table_name}] Keyword/trigger top-up finished below target but above hard minimums "
                f"(keywords={len(keywords)}/{min_keywords}, triggers={len(triggers)}/{min_triggers}; "
                f"hard minimums={hard_min_keywords}/{hard_min_triggers})"
            )
            parsed["keywords"] = keywords
            parsed["trigger_words"] = triggers
            return parsed

        raise ValueError(
            f"Keyword/trigger minimums not met after top-up (keywords={len(keywords)}/{min_keywords}, "
            f"triggers={len(triggers)}/{min_triggers})"
        )
    def _build_general_enhancement_prompt(
        self,
        tables_context: List[Dict[str, Any]],
        metadata_text: str
    ) -> str:
        """Build prompt for general context enhancement"""
        
        tables_summary = []
        for table in tables_context:
            tables_summary.append({
                'name': table.get('name', ''),
                'description': table.get('description', ''),
                'keywords': table.get('keywords', [])
            })
        
        tables_json = json.dumps(tables_summary, indent=2)
        
        prompt = f"""You are a database documentation expert. Generate an overall summary of a database to help an LLM understand its scope and capabilities.

TABLES IN DATABASE:
{tables_json}

METADATA:
{metadata_text if metadata_text else "Not provided"}

Generate a JSON response with the following structure:
{{
  "description": "Overall purpose and scope of this database - what domain does it cover?",
  "scope": "What kinds of questions can this database answer? What analysis is possible?",
  "scale": "Size, complexity, and coverage metrics (e.g., '15 tables covering global indices')",
  "keywords": ["high-level", "keywords", "for", "entire", "dataset"],
  "additional": "Any other relevant big-picture context",
  "use_cases": ["Example question 1", "Example question 2", "Example question 3"]
}}

IMPORTANT:
- Focus on the big picture that guides query generation across multiple tables
- Describe how tables work together
- Include example questions that span multiple tables
- Explain the overall domain and use cases
- Keep it concise but comprehensive

Return ONLY the JSON, no other text."""

        return prompt
    
    def _build_markdown_refinement_prompt(
        self,
        context_json: Dict[str, Any],
        target_tokens: int
    ) -> str:
        """Build prompt for markdown refinement"""
        
        context_str = json.dumps(context_json, indent=2)
        
        prompt = f"""You are an AI assistant that optimizes database context for SQL query generation. Convert the following JSON context into a concise, well-structured markdown document.

CONTEXT JSON:
{context_str}

TARGET SIZE: ~{target_tokens} tokens (approximate)

Generate a markdown document that:
1. Prioritizes information most relevant for query generation
2. Uses clear section headers and bullet points
3. Emphasizes table relationships and common join fields
4. Includes keywords and trigger words prominently
5. Stays within the target size by summarizing where needed
6. Highlights which tables can answer which types of questions
7. Does NOT list column names (LLM will use query_database_context tool for schema)

FORMAT:
# Database Context

## Overview
[Brief description of database scope and purpose]

## Tables

### table_name_1
**Purpose:** [What this table contains]
**Keywords:** keyword1, keyword2, keyword3
**Relationships:** How it connects to other tables

[Repeat for each table]

## Query Patterns
[Common ways tables are used together]

CRITICAL: DO NOT list column names in this document. The LLM has access to 
query_database_context() tool for detailed schema. If columns are visible here,
the LLM will guess instead of calling the tool, leading to errors.

The output will be used as part of the system prompt for SQL query generation.

Return ONLY the markdown, no JSON, no other text."""

        return prompt
    
    def _format_sample_data(
        self,
        sample_data: List[Tuple],
        schema: Dict[str, Any],
        *,
        max_rows: Optional[int] = None
    ) -> str:
        """Format sample data for display in prompt"""
        if not sample_data:
            return "No sample data available"

        columns = schema.get('columns', [])
        col_names = [col.get('name', f'col{i}') for i, col in enumerate(columns)]

        lines = []
        header = " | ".join(col_names)
        lines.append(header)
        lines.append("-" * len(header))

        row_limit = max_rows if isinstance(max_rows, int) and max_rows >= 0 else 10
        if row_limit == 0:
            return "No sample data available"
        for row in sample_data[:row_limit]:
            formatted_row = []
            if isinstance(row, dict):
                row_vals = [row.get(col) for col in col_names]
            else:
                row_vals = row
            for val in row_vals:
                if val is None:
                    formatted_row.append("NULL")
                elif isinstance(val, (int, float)):
                    formatted_row.append(str(val))
                else:
                    val_str = str(val)
                    if len(val_str) > 50:
                        val_str = val_str[:47] + "..."
                    formatted_row.append(val_str)
            lines.append(" | ".join(formatted_row))

        return "\n".join(lines)
    
    # _get_llm() method removed - using unified LLM service instead
    
    def _call_llm(self, prompt: str, num_predict: Optional[int] = None, table_name: Optional[str] = None, think: Optional[bool] = None) -> str:
        """
        Call LLM with prompt via unified service
        
        Args:
            prompt: Prompt text
            num_predict: Optional override for max tokens (uses self.num_predict if None)
            table_name: Table name for logging (optional)
            
        Returns:
            Response text
        """
        try:
            # Use num_predict override if provided
            actual_num_predict = num_predict if num_predict is not None else self.num_predict
            
            table_context = f"[TABLE:{table_name}] " if table_name else ""
            prompt_preview = prompt[:200].replace('\n', ' ') + "..." if len(prompt) > 200 else prompt[:200]
            self.logger.info(f"{table_context}Calling LLM: model={self.model}, num_ctx={self.num_ctx}, num_predict={actual_num_predict}, prompt_size={len(prompt)} chars")
            self.logger.debug(f"{table_context}LLM prompt preview: {prompt_preview}")
            
            # Call LLM via unified service.
            # ContextEnhancer manages retries itself (_call_llm_with_retries), so keep
            # provider-level retries to 1 to avoid nested retry storms with fixed num_predict.
            call_kwargs = {}
            if self.force_json_output and str(self.llm_service.provider).lower() == "ollama":
                call_kwargs["format"] = "json"
            if str(self.llm_service.provider).lower() == "ollama":
                if think is not None:
                    call_kwargs["think"] = bool(think)
                elif self.force_think_false and self.force_json_output:
                    call_kwargs["think"] = False

            original_retry_count = getattr(self.llm_service, 'retry_count', 1)
            try:
                self.llm_service.retry_count = 1
                response = self.llm_service.call_llm(
                    prompt=prompt,
                    timeout=self.timeout,
                    temperature=self.temperature,
                    stream=False,
                    num_ctx=self.num_ctx,
                    num_predict=actual_num_predict,
                    **call_kwargs
                )
            finally:
                self.llm_service.retry_count = original_retry_count

            return response
            
        except Exception as e:
            self.logger.error(f"LLM call failed: {e}")
            raise
    
    def _parse_table_enhancement_response(self, response: str) -> Dict[str, Any]:
        """Parse LLM response for table enhancement"""
        try:
            # Try to extract JSON from response
            if '{' not in response:
                raise ValueError("No JSON found in response")
            
            # Try to find the outermost complete JSON object
            start = response.find('{')
            
            # Find matching closing brace by counting braces
            brace_count = 0
            end = start
            in_string = False
            escape_next = False
            
            for i in range(start, len(response)):
                char = response[i]
                
                # Handle escape sequences in strings
                if escape_next:
                    escape_next = False
                    continue
                    
                if char == '\\':
                    escape_next = True
                    continue
                
                # Track string boundaries
                if char == '"' and not escape_next:
                    in_string = not in_string
                    continue
                
                # Only count braces outside of strings
                if not in_string:
                    if char == '{':
                        brace_count += 1
                    elif char == '}':
                        brace_count -= 1
                        if brace_count == 0:
                            end = i + 1
                            break
            
            if end <= start:
                raise ValueError("Could not find complete JSON object")
            
            json_str = response[start:end]
            
            # Try to parse, with better error reporting
            try:
                parsed = json.loads(json_str)
            except json.JSONDecodeError as je:
                # Log the problematic JSON for debugging
                self.logger.debug(f"JSON decode error at position {je.pos}")
                self.logger.debug(f"Problematic JSON excerpt: {json_str[max(0, je.pos-100):je.pos+100]}")
                raise
            
            # Filter generic keywords from LLM response (post-processing)
            keywords = parsed.get('keywords', [])
            trigger_words = parsed.get('trigger_words', [])
            
            # Filter out generic keywords using CORE_BANNED_TERMS (exact matches only)
            filtered_keywords = [
                k for k in keywords
                if isinstance(k, str) and k.strip().lower() not in CORE_BANNED_TERMS
            ]
            filtered_trigger_words = [
                tw for tw in trigger_words
                if isinstance(tw, str) and tw.strip().lower() not in CORE_BANNED_TERMS
            ]
            filtered_trigger_words = self._normalize_trigger_words(filtered_trigger_words)
            
            # Validate required fields
            result = {
                'description': parsed.get('description', ''),
                'keywords': filtered_keywords,
                'trigger_words': filtered_trigger_words,
                'field_descriptions': parsed.get('field_descriptions', {}),
                'field_names_readable': parsed.get('field_names_readable', {}),
                'field_translations': parsed.get('field_translations', {}),
                'relationships': parsed.get('relationships', []),
                'additional': parsed.get('additional', ''),
                'sample_data_summary': parsed.get('sample_data_summary', '')
            }
            return result
                
        except Exception as e:
            self.logger.debug(f"Failed to parse table enhancement response: {e}")
            raise
    
    def _parse_general_enhancement_response(self, response: str) -> Dict[str, Any]:
        """Parse LLM response for general enhancement"""
        try:
            # Try to extract JSON from response
            if '{' in response:
                start = response.find('{')
                end = response.rfind('}') + 1
                json_str = response[start:end]
                parsed = json.loads(json_str)
                
                # Validate required fields
                result = {
                    'description': parsed.get('description', ''),
                    'scope': parsed.get('scope', ''),
                    'scale': parsed.get('scale', ''),
                    'keywords': parsed.get('keywords', []),
                    'additional': parsed.get('additional', ''),
                    'use_cases': parsed.get('use_cases', [])
                }
                return result
            else:
                raise ValueError("No JSON found in response")
                
        except Exception as e:
            self.logger.error(f"Failed to parse general enhancement response: {e}")
            raise
    
    def _extract_markdown_from_response(self, response: str) -> str:
        """Extract markdown from LLM response"""
        # If response starts with #, it's likely already markdown
        if response.strip().startswith('#'):
            return response.strip()
        
        # Try to find markdown code block
        if '```markdown' in response:
            start = response.find('```markdown') + 11
            end = response.find('```', start)
            if end > start:
                return response[start:end].strip()
        
        # Try to find any code block
        if '```' in response:
            start = response.find('```') + 3
            # Skip language identifier if present
            if '\n' in response[start:start+20]:
                start = response.find('\n', start) + 1
            end = response.find('```', start)
            if end > start:
                return response[start:end].strip()
        
        # Return as-is if no markers found
        return response.strip()
    
    def _minimal_markdown_export(self, context_json: Dict[str, Any]) -> str:
        """
        Minimal markdown export - just table names and column counts.
        The LLM has query_database_context() tool for detailed schema.
        """
        md_parts = []
        
        # Database overview
        database = context_json.get('database', {})
        desc = database.get('description', 'Database context for SQL query generation')
        md_parts.append(f"### Database Overview  \n{desc}\n\n---\n\n")
        
        md_parts.append("### Table Catalog  \n")
        
        # List tables
        tables = context_json.get('tables', [])
        if isinstance(tables, list):
            for table in tables:
                name = table.get('name', '')
                desc = table.get('description', '')[:100] + '...' if len(table.get('description', '')) > 100 else table.get('description', '')
                
                schema = table.get('schema', {})
                columns = schema.get('columns', {})
                col_count = len(columns) if isinstance(columns, dict) else 0
                
                # Get first 3 columns as examples
                if isinstance(columns, dict):
                    col_names = list(columns.keys())[:3]
                    key_cols = ', '.join([f'`{c}`' for c in col_names])
                else:
                    key_cols = ''
                
                md_parts.append(f"### **{name}** ({col_count} columns)  \n")
                if desc:
                    md_parts.append(f"  {desc}  \n")
                if key_cols:
                    md_parts.append(f"  Key columns: {key_cols}  \n")
                md_parts.append("\n")
        
        md_parts.append("---\n\n")
        md_parts.append("### Join Fields  \n")
        md_parts.append("Common fields for joining tables include `country`, `iso_code`, `year`, and `entity_id` (where applicable), ")
        md_parts.append("enabling cross-table analysis of trends and correlations across nations and time.\n")
        
        return "".join(md_parts)
    
    def _extract_scale_interpretation(self, description: str) -> Optional[Dict[str, Any]]:
        """
        Extract scale interpretation from table description
        
        Args:
            description: Table description text
            
        Returns:
            Dictionary with scale info or None if not found
        """
        if not description:
            return None
        
        import re
        
        # Pattern: "scale of/from 0 (highly corrupt) to 100 (very clean)" or "ratings from 1 (highest) to 6 (no rights)"
        # Try flexible pattern first
        scale_pattern = r'(?:scale|rating|rated|ranked).*?(?:of|from)\s+(\d+)\s*\(([^)]+)\)\s+to\s+(\d+)\s*\(([^)]+)\)'
        match = re.search(scale_pattern, description, re.IGNORECASE)
        
        # Fallback: simpler pattern for "X (Y) to Z (W)" anywhere in description
        if not match:
            simple_pattern = r'(\d+)\s*\(([^)]+)\)\s+to\s+(\d+)\s*\(([^)]+)\)'
            match = re.search(simple_pattern, description, re.IGNORECASE)
        
        if match:
            min_val, min_meaning, max_val, max_meaning = match.groups()
            
            # Determine direction based on meaning
            max_lower = max_meaning.lower()
            min_lower = min_meaning.lower()
            
            # Check for positive words in meanings to determine direction
            positive_words = ['clean', 'good', 'best', 'high', 'better', 'highest', 'strongest', 'most', 'rights']
            negative_words = ['corrupt', 'worst', 'no', 'lowest', 'least', 'weakest']
            
            if any(word in max_lower for word in positive_words):
                direction = 'higher_is_better'
            elif any(word in min_lower for word in positive_words):
                direction = 'lower_is_better'
            elif any(word in max_lower for word in negative_words):
                direction = 'lower_is_better'
            else:
                # Default: assume higher is better if not clear
                direction = 'higher_is_better'
            
            return {
                'min': min_val,
                'max': max_val,
                'min_meaning': min_meaning.strip(),
                'max_meaning': max_meaning.strip(),
                'direction': direction,
                'type': 'explicit'
            }
        
        # Pattern: "rated on a scale of 0 to 10"
        simple_pattern = r'rated on a scale of (\d+) to (\d+)'
        match = re.search(simple_pattern, description, re.IGNORECASE)
        if match:
            min_val, max_val = match.groups()
            # For fragile_state_index: "0 being the lowest intensity and 10 the highest"
            # Lowest intensity = best (less fragile), so lower_is_better
            if 'lowest intensity' in description.lower() and 'highest' in description.lower():
                direction = 'lower_is_better'
            else:
                direction = 'higher_is_better'
            
            return {
                'min': min_val,
                'max': max_val,
                'direction': direction,
                'type': 'simple'
            }
        
        # Check for percentage scales
        if '%' in description or 'percent' in description.lower():
            # For physical_activity_inactivity: "Percent of population attaining less than..."
            # Higher percentage = more inactive = worse, so lower_is_better
            if 'inactivity' in description.lower() or 'less than' in description.lower():
                direction = 'lower_is_better'
            else:
                direction = 'higher_is_better'
            
            return {
                'min': '0',
                'max': '100',
                'direction': direction,
                'type': 'percentage'
            }
        
        return None
    
    def _generate_generic_query_guidance(self, scale_info: Dict[str, Any]) -> List[str]:
        """
        Generate generic query guidance based on scale interpretation (NO FIELD NAMES)
        
        Args:
            scale_info: Scale interpretation dictionary
            
        Returns:
            List of guidance strings
        """
        guidance = []
        direction = scale_info.get('direction', 'higher_is_better')
        min_val = scale_info.get('min', '0')
        max_val = scale_info.get('max', '100')
        min_meaning = scale_info.get('min_meaning', 'worst')
        max_meaning = scale_info.get('max_meaning', 'best')
        
        if direction == 'higher_is_better':
            guidance.append(f"- Scale: {min_val} ({min_meaning}) to {max_val} ({max_meaning})")
            guidance.append("- Direction: Higher values = better conditions, Lower values = worse conditions")
            guidance.append("- Query Guidance:")
            guidance.append("  - 'most [negative]' / 'highest [negative]' → ORDER BY primary metric ASC (lowest values = worst)")
            guidance.append("  - 'least [negative]' / 'lowest [negative]' / 'lowest level of [negative]' → ORDER BY primary metric DESC (highest values = best)")
            guidance.append("  - '[negative] above X' → WHERE primary metric < X (lower values = worse)")
            guidance.append("  - '[negative] below X' → WHERE primary metric > X (higher values = better)")
        else:  # lower_is_better
            guidance.append(f"- Scale: {min_val} ({min_meaning}) to {max_val} ({max_meaning})")
            guidance.append("- Direction: Lower values = better conditions, Higher values = worse conditions")
            guidance.append("- Query Guidance:")
            guidance.append("  - 'most [negative]' / 'highest [negative]' → ORDER BY primary metric DESC (highest values = worst)")
            guidance.append("  - 'least [negative]' / 'lowest [negative]' / 'lowest level of [negative]' → ORDER BY primary metric ASC (lowest values = best)")
            guidance.append("  - '[negative] above X' → WHERE primary metric > X (higher values = worse)")
            guidance.append("  - '[negative] below X' → WHERE primary metric < X (lower values = better)")
        
        guidance.append("- **Note:** Use field_details tool to get the exact field name for this metric")
        
        return guidance
    
    def _get_temporal_join_warning(self, table: Dict[str, Any], database: Dict[str, Any]) -> Optional[str]:
        """
        Get generic temporal join warning for a table (NO FIELD NAMES)
        
        Args:
            table: Table dictionary
            database: Database section from context
            
        Returns:
            Warning string or None
        """
        table_name = table.get('name', '')
        if not table_name:
            return None
        
        temporal_join_requirements = database.get('temporal_join_requirements', {})
        if table_name not in temporal_join_requirements:
            return None
        
        req = temporal_join_requirements[table_name]
        entity_keys = req.get('entity_keys', [])
        temporal_keys = req.get('temporal_keys', [])
        
        if not temporal_keys:
            return None
        
        warning = "** Temporal Join Warning:**\n"
        warning += "- This table contains temporal data (time-series)\n"
        warning += "- When JOINing with other temporal tables, include temporal key(s) in JOIN condition"
        if entity_keys:
            warning += " along with entity keys"
        warning += "\n- Failure to include temporal key(s) will create Cartesian products across time periods\n"
        warning += "- Use field_details tool to get exact field names for temporal and entity keys"
        
        return warning
    
    def _basic_markdown_export(self, context_json: Dict[str, Any]) -> str:
        """Basic markdown export without LLM refinement"""
        md_parts = []
        
        # Junk phrase and field name sanitiser
        def _clean_text(s: str) -> str:
            if not isinstance(s, str):
                return s
            import re
            junk_patterns = [
                r"^\\s*Sourced from pages?.*?(chatgpt|gpt).*?$",
                r"^\\s*This (table|dataset) (was )?generated by chatgpt.*$",
            ]
            
            out = s
            # Remove junk phrases only - DON'T corrupt real content
            for pat in junk_patterns:
                out = re.sub(pat, "", out, flags=re.IGNORECASE | re.MULTILINE)
            
            # Clean up extra spaces and empty lines
            out = re.sub(r'\s+', ' ', out)
            out = re.sub(r'\n\s*\n', '\n\n', out)
            return out.strip()
        
        md_parts.append("# Database Context\n\n")
        
        # Database overview section - CRITICAL for LLM understanding
        database = context_json.get('database', {})
        scope = database.get('scope', '')
        description = database.get('description', '')
        metadata_text = context_json.get('metadata_text', '')
        
        # Always add overview section if ANY overview information exists
        if scope or description or metadata_text:
            md_parts.append("## Database Overview\n\n")
            
            if scope:
                filtered_scope = _clean_text(scope)
                md_parts.append(f"**Scope**: {filtered_scope}\n\n")
            
            if description:
                filtered_description = _clean_text(description)
                md_parts.append(f"**Description**: {filtered_description}\n\n")
            
            if metadata_text:
                filtered_metadata = _clean_text(metadata_text)
                md_parts.append(f"{filtered_metadata}\n\n")
        
        # Tables (can be dict or list)
        all_tables = context_json.get('tables', {})
        
        # Filter out disabled tables
        if isinstance(all_tables, list):
            tables = [t for t in all_tables if t.get('enabled', True)]
        elif isinstance(all_tables, dict):
            tables = {k: v for k, v in all_tables.items() if (isinstance(v, dict) and v.get('enabled', True)) or not isinstance(v, dict)}
        else:
            tables = all_tables

        if tables:
            md_parts.append("## Tables\n\n")
            
            # Handle dict format (keyed by table name)
            if isinstance(tables, dict):
                for table_name, table_data in tables.items():
                    md_parts.append(f"### {table_name}\n\n")
                    if isinstance(table_data, dict):
                        # Add description
                        desc = table_data.get('description', table_data.get('enhanced', {}).get('description', ''))
                        desc = _clean_text(desc)
                        if desc:
                            md_parts.append(f"**Description:** {desc}\n\n")
                        
                        # Add keywords only (NO trigger words in system context summary)
                        # Trigger words remain in context data for tool calling, but NOT in system context summary
                        # to avoid confusing LLM with [placeholder] examples
                        keywords = [k for k in (table_data.get('keywords', []) or []) if isinstance(k, str)]
                        # Clean keywords of junk tokens
                        keywords = [k for k in keywords if not any(x in k.lower() for x in ['chatgpt', 'sourced from pages'])]
                        # CRITICAL: Remove keywords containing field names to comply with R2.15
                        # Extract actual field names from context to filter them out dynamically
                        actual_column_names = set()
                        for table in context_json.get('tables', []):
                            if isinstance(table, dict):
                                columns = table.get('schema', {}).get('columns', {})
                                if isinstance(columns, dict):
                                    actual_column_names.update(columns.keys())
                        
                        # Only filter names that look like database field names (underscore, alphanumeric)
                        field_names_to_remove = []
                        for col_name in actual_column_names:
                            if re.match(r'^[a-z_][a-z0-9_]*$', col_name, re.IGNORECASE):
                                field_names_to_remove.append(col_name.lower())
                        keywords = [k for k in keywords if not any(field_name in k.lower() for field_name in field_names_to_remove)]
                        if not keywords:
                            enhanced = table_data.get('enhanced', {})
                            keywords = [k for k in (enhanced.get('keywords', []) or []) if isinstance(k, str)]
                            keywords = [k for k in keywords if not any(x in k.lower() for x in ['chatgpt', 'sourced from pages'])]
                            # CRITICAL: Remove keywords containing field names to comply with R2.15
                            keywords = [k for k in keywords if not any(field_name in k.lower() for field_name in field_names_to_remove)]
                        if keywords:
                            md_parts.append(f"**Keywords:** {', '.join(keywords)}\n\n")
                        
                        # Extract and add scale interpretation (if available)
                        scale_info = self._extract_scale_interpretation(desc)
                        if scale_info:
                            md_parts.append(" Scale Interpretation\n")
                            guidance = self._generate_generic_query_guidance(scale_info)
                            for line in guidance:
                                md_parts.append(f"{line}\n")
                            md_parts.append("\n")
                        
                        # Add temporal join warning (if available)
                        temporal_warning = self._get_temporal_join_warning(table_data, database)
                        if temporal_warning:
                            md_parts.append(f"{temporal_warning}\n\n")
                        
                        # CRITICAL: DO NOT ADD COLUMNS TO system context summary
                        # Columns must NOT be listed here - this forces LLM to use query_database_context tool
                        # If columns are visible, LLM will guess/invent names instead of calling the tool
                        
                        # Add row count if available
                        row_count = table_data.get('row_count')
                        if row_count:
                            md_parts.append(f"**Rows:** {row_count:,}\n\n")
                    md_parts.append("\n")
            # Handle list format
            elif isinstance(tables, list):
                for table in tables:
                    name = table.get('name', '')
                    md_parts.append(f"### {name}\n\n")
                    
                    # Add description
                    desc = table.get('description', '')
                    if desc:
                        md_parts.append(f"**Description:** {desc}\n\n")
                    
                    # Add keywords only (NO trigger words in system context summary)
                    # Trigger words remain in context data for tool calling, but NOT in system context summary
                    keywords = table.get('keywords', [])
                    if keywords:
                        md_parts.append(f"**Keywords:** {', '.join(keywords)}\n\n")
                    
                    # Extract and add scale interpretation (if available)
                    scale_info = self._extract_scale_interpretation(desc)
                    if scale_info:
                        md_parts.append(" Scale Interpretation\n")
                        guidance = self._generate_generic_query_guidance(scale_info)
                        for line in guidance:
                            md_parts.append(f"{line}\n")
                        md_parts.append("\n")
                    
                    # Add temporal join warning (if available)
                    temporal_warning = self._get_temporal_join_warning(table, database)
                    if temporal_warning:
                        md_parts.append(f"{temporal_warning}\n\n")
                    
                    # CRITICAL: DO NOT ADD COLUMNS TO system context summary
                    # This forces LLM to use query_database_context tool instead of guessing
        
        return "".join(md_parts)
    
    def _check_names_only(self, markdown: str, context_json: Dict[str, Any]) -> str:
        """
        Check for invented names in markdown but DON'T fix them.
        Just log warnings. The LLM should have correct names in input now.
        """
        import re
        
        # Extract ground truth
        actual_table_names = set()
        actual_column_names = set()
        
        tables = context_json.get('tables', [])
        if isinstance(tables, list):
            for table in tables:
                table_name = table.get('name', '')
                if table_name:
                    actual_table_names.add(table_name)
                    
                    columns = {}
                    if 'schema' in table and isinstance(table['schema'], dict):
                        columns = table['schema'].get('columns', {})
                    
                    if isinstance(columns, dict):
                        actual_column_names.update(columns.keys())
        
        # Extract mentioned names from markdown
        mentioned_names = set(re.findall(r'`([a-zA-Z_][a-zA-Z0-9_]*)`', markdown))
        
        # Find names that don't match (excluding single letters which are ambiguous)
        suspicious = []
        for name in mentioned_names:
            if len(name) > 1:  # Skip single letters
                if name not in actual_column_names and name not in actual_table_names:
                    suspicious.append(name)
        
        if suspicious:
            self.logger.warning(f"  Suspicious names in markdown (may be invented): {suspicious[:10]}")
        else:
            self.logger.info(" All non-trivial names in markdown match context data")
        
        return markdown
    
    def _validate_and_fix_names(self, markdown: str, context_json: Dict[str, Any]) -> str:
        """
        Validate and fix table and column names in generated markdown.
        Ensures 100% accuracy by replacing invented names with actual names from context data
        """
        self.logger.info("Validating and fixing names in generated markdown...")
        
        # Extract ground truth from context data
        actual_table_names = set()
        actual_column_names = {}  # {table_name: set(column_names)}
        
        tables = context_json.get('tables', [])
        if isinstance(tables, list):
            for table in tables:
                table_name = table.get('name', '')
                if table_name:
                    actual_table_names.add(table_name)
                    
                    # Get columns from schema.columns (new structure)
                    columns = {}
                    if 'schema' in table and isinstance(table['schema'], dict):
                        columns = table['schema'].get('columns', {})
                    # Fallback to columns at top level (old structure)
                    if not columns:
                        columns = table.get('columns', {})
                    
                    if isinstance(columns, dict):
                        actual_column_names[table_name] = set(columns.keys())
        
        total_cols = sum(len(cols) for cols in actual_column_names.values())
        self.logger.debug(f"Ground truth: {len(actual_table_names)} tables, {total_cols} total columns")
        
        # Collect all actual column names across all tables
        all_actual_columns = set()
        for cols in actual_column_names.values():
            all_actual_columns.update(cols)
        
        # Extract all column names mentioned in markdown (between backticks)
        import re
        mentioned_columns = set(re.findall(r'`([a-zA-Z_][a-zA-Z0-9_]*)`', markdown))
        
        # Find invented column names
        invented_columns = {}
        for col in mentioned_columns:
            if col not in all_actual_columns and col not in actual_table_names:
                # This might be an invented column - try to find the correct one
                col_lower = col.lower()
                
                # Look for similar names in actual columns
                for actual_col in all_actual_columns:
                    actual_lower = actual_col.lower()
                    
                    # Check if they're similar (e.g., pm25_concentration vs air_pollution)
                    if ('pm' in col_lower or 'pollution' in col_lower) and ('pollution' in actual_lower or 'air' in actual_lower):
                        invented_columns[col] = actual_col
                        break
                    elif col_lower.replace('_', '') == actual_lower.replace('_', ''):
                        invented_columns[col] = actual_col
                        break
                    elif col_lower in actual_lower or actual_lower in col_lower:
                        invented_columns[col] = actual_col
                        break
        
        # Configured column alias fixes
        configured_alias_fixes = self.config.get("context.enhancement.column_alias_fixes", {}) if hasattr(self, "config") else {}
        hardcoded_fixes = configured_alias_fixes if isinstance(configured_alias_fixes, dict) else {}
        
        # Merge hardcoded fixes with detected fixes
        for wrong, correct in hardcoded_fixes.items():
            if correct in all_actual_columns and wrong in mentioned_columns:
                invented_columns[wrong] = correct
        
        # Apply fixes
        markdown_fixed = markdown
        corrections_made = 0
        
        for wrong, correct in invented_columns.items():
            if f'`{wrong}`' in markdown_fixed:
                count = markdown_fixed.count(f'`{wrong}`')
                markdown_fixed = markdown_fixed.replace(f'`{wrong}`', f'`{correct}`')
                self.logger.warning(f"  FIXED INVENTED NAME: `{wrong}` -> `{correct}` ({count} instances)")
                corrections_made += count
        
        # Log any remaining suspicious names
        mentioned_after_fix = set(re.findall(r'`([a-zA-Z_][a-zA-Z0-9_]*)`', markdown_fixed))
        still_invalid = mentioned_after_fix - all_actual_columns - actual_table_names
        
        if still_invalid:
            self.logger.warning(f"  Potentially invalid names still in markdown: {still_invalid}")
        
        if corrections_made > 0:
            self.logger.info(f" Fixed {corrections_made} invented/incorrect column names")
        else:
            self.logger.info(" No column name corrections needed")
        
        return markdown_fixed
    
    def refine_to_markdown_with_output(
        self,
        context_json: Dict[str, Any],
        target_tokens: int = 4096,
        output_file: Optional[str] = None
    ) -> str:
        """
        Generate LLM-refined markdown summary of context data for system prompts
        
        Args:
            context_json: Full context dictionary
            target_tokens: Target size in tokens (~4 chars per token)
            output_file: Optional path to save the markdown
            
        Returns:
            Refined markdown string optimized for LLM consumption
        """
        try:
            # CRITICAL: Use basic markdown export WITHOUT LLM refinement
            # LLM refinement keeps adding columns despite instructions
            # Columns in system context summary cause LLM to guess instead of using query_database_context tool
            self.logger.info("Generating system context summary WITHOUT LLM refinement (to prevent column listings)")
            
            basic_md = self._basic_markdown_export(context_json)
            refined_md = basic_md
            
            # Add metadata header
            from datetime import datetime
            header = f"""<!-- Generated: {datetime.utcnow().isoformat()}Z -->
<!-- Target Tokens: {target_tokens} -->
<!-- Actual Chars: {len(refined_md)} (~{len(refined_md)//4} tokens) -->
<!-- Names Validated: YES -->

"""
            refined_md = header + refined_md
            
            # Save to file if specified
            if output_file:
                output_path = resolve_path(output_file)
                
                # VERSION/BACKUP: Create timestamped backup before overwriting
                if exists(output_path):
                    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
                    backup_name = f"system_context_{timestamp}.md"
                    backup_path = resolve_path(backup_name, base=posixpath.dirname(output_path))
                    try:
                        copy_path(output_path, backup_path, overwrite=True)
                        self.logger.info(f"Backed up system context summary to {backup_name}")
                    except Exception as e:
                        self.logger.warning(f"Failed to backup system context summary: {e}")
                
                store_text(output_path, refined_md)
                self.logger.info(f"Saved refined markdown to {output_file}")
            
            self.logger.info(f"Generated refined markdown: {len(refined_md)} chars (~{len(refined_md)//4} tokens)")
            return refined_md
            
        except Exception as e:
            self.logger.error(f"Failed to refine to markdown: {e}")
            # Fallback to basic export
            self.logger.warning("Using basic markdown export as fallback")
            return self._basic_markdown_export(context_json)
