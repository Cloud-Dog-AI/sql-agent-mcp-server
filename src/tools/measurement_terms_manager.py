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
Measurement Terms Manager

Manages measurement/aggregation terms for column prioritization.
Supports multi-language with dialect support (en_uk, en_us, etc.).
Uses LLM to generate language-specific terms on-demand with caching.
"""

import json
import re
from typing import Any, Dict, List, Optional

from cloud_dog_logging import AppLogger, get_logger
from src.llm.llm_service import LLMService
from src.utils.platform_storage import exists, load_text, read_json, resolve_path, write_json

logger = get_logger(__name__)


class MeasurementTermsManager:
    """Manages measurement/aggregation terms for column prioritization"""
    
    # Base English terms (includes both US and UK forms)
    ENGLISH_TERMS = [
        # Aggregation terms
        'total', 'sum', 'average', 'avg', 'mean', 'median',
        'maximum', 'max', 'minimum', 'min', 'count',
        'aggregate', 'aggregation', 'accumulate', 'accumulation',
        'combine', 'combination', 'collect', 'collection',
        # Summary terms (both US and UK)
        'summary', 'summarize', 'summarise',  # UK spelling
        'summarization', 'summarisation',  # Both dialects
        'overview',
        # Comparison terms
        'compare', 'comparison', 'contrast',
        # Trend terms
        'trend', 'trending', 'change', 'growth', 'decline',
        # Statistical terms
        'statistic', 'statistics', 'metric', 'metrics',
        'measure', 'measurement', 'indicator', 'indicators',
        # Ranking terms
        'rank', 'ranking', 'rankings', 'highest', 'lowest', 'best', 'worst',
        # Measurement terms
        'score', 'index', 'value', 'amount', 'rate', 'ratio',
        'percentage', 'percent', 'level',
        # Compound terms
        'cumulative', 'grand', 'running'
    ]
    
    def __init__(self, config: Dict[str, Any], logger: Optional[AppLogger] = None, llm_service: Optional[LLMService] = None):
        """
        Initialize Measurement Terms Manager
        
        Args:
            config: Configuration dict (with llm.base_url, llm.model, etc.)
            logger: Optional logger
        """
        self.config = config
        self.logger = logger or get_logger(__name__)
        self.llm_service = llm_service
        self.terms_cache: Dict[str, List[str]] = {}
        self.default_language = self._get_default_language()
        # RULES.md: runtime MUST NOT modify repository config files.
        # config.yaml may be read as an optional *source* of defaults, but it must never be written by the app/tests.
        self.config_file = resolve_path("config.yaml")

        # Cache location must follow configured cache directory (env/config-driven),
        # and must be a generated artefact (safe to create/overwrite).
        cache_dir = self.config.get('context.cache_dir') or self.config.get('app.cachefolder') or 'cache'
        self.cache_file = resolve_path("measurement_terms.json", base=str(cache_dir))
        
        # Load English terms as base
        self.terms_cache['en'] = self.ENGLISH_TERMS.copy()
        
        # Load cached terms from config/cache
        self._load_cached_terms()
    
    def _get_default_language(self) -> str:
        """Get default language from config"""
        # Check env override first
        env_lang = self.config.get('search.language', 'en')
        # Normalize dialect codes (en_uk, en_us -> en for base terms)
        if env_lang.startswith('en_'):
            return 'en'  # Use English base for dialects
        return env_lang
    
    def _load_cached_terms(self):
        """Load cached terms from config.yaml or cache file"""
        # Try config.yaml first
        if exists(self.config_file):
            try:
                import yaml
                config_data = yaml.safe_load(load_text(self.config_file)) or {}
                search_config = config_data.get('search', {})
                terms = search_config.get('measurement_terms', {})
                if isinstance(terms, dict):
                    for lang, term_list in terms.items():
                        if isinstance(term_list, list):
                            self.terms_cache[lang] = term_list
                            self.logger.debug(f"Loaded {len(term_list)} terms for language: {lang}")
            except Exception as e:
                self.logger.warning(f"Could not load terms from config.yaml: {e}")
        
        # Try cache file as fallback
        if exists(self.cache_file):
            try:
                cache_data = read_json(self.cache_file)
                if isinstance(cache_data, dict):
                    for lang, term_list in cache_data.items():
                        if isinstance(term_list, list):
                            if lang not in self.terms_cache:  # Don't overwrite config
                                self.terms_cache[lang] = term_list
            except Exception as e:
                self.logger.warning(f"Could not load terms from cache file: {e}")
    
    def _save_terms(self, language: str, terms: List[str]):
        """Save generated terms to the cache file (never to config.yaml)."""
        self.terms_cache[language] = terms

        # Cache file (generated artefact)
        try:
            cache_data = {}
            if exists(self.cache_file):
                cache_data = read_json(self.cache_file) or {}
            
            cache_data[language] = terms
            write_json(self.cache_file, cache_data)
            
            self.logger.info(f"Saved {len(terms)} terms for language '{language}' to measurement terms cache")
        except Exception as e:
            self.logger.error(f"Could not save terms to cache file: {e}")
    
    def has_terms_for_language(self, language: str) -> bool:
        """Check if terms exist for a language"""
        # Normalize dialect codes
        base_lang = language.split('_')[0].split('-')[0]
        
        # Check cache
        if base_lang in self.terms_cache:
            return True

        # Try to load from cache file
        self._load_cached_terms()
        return base_lang in self.terms_cache
    
    def get_terms_for_language(self, language: str) -> List[str]:
        """Get terms for a language (from cache or generate)"""
        # Normalize dialect codes
        base_lang = language.split('_')[0].split('-')[0]
        
        if base_lang in self.terms_cache:
            return self.terms_cache[base_lang]
        
        # Try to load from config
        self._load_cached_terms()
        if base_lang in self.terms_cache:
            return self.terms_cache[base_lang]
        
        # Return English as fallback
        return self.ENGLISH_TERMS.copy()
    
    def generate_terms_for_language(self, language: str) -> List[str]:
        """Generate terms for a language using LLM"""
        # Normalize dialect codes
        base_lang = language.split('_')[0].split('-')[0]
        
        english_terms_str = ', '.join(self.ENGLISH_TERMS)
        
        prompt = f"""Translate these English measurement/aggregation terms to {base_lang}.
Return only the translated terms as a JSON array.
Include common variations (e.g., 'total', 'totals', 'totalling').

Terms: {english_terms_str}

Language: {base_lang}

Return JSON array only:"""
        
        try:
            # Get LLM config - MUST get from config - NO hardcoded defaults
            base_url = self.config.get('llm.base_url')
            model = self.config.get('llm.model')
            if not base_url:
                raise ValueError("LLM base_url not configured - must set CLOUD_DOG__LLM__BASE_URL or llm.base_url in config")
            if not model:
                raise ValueError("LLM model not configured - must set CLOUD_DOG__LLM__MODEL or llm.model in config")
            
            # Route via unified LLM service to keep logging/retries/timeouts consistent.
            if self.llm_service is None:
                self.llm_service = LLMService(self.config, logger=self.logger)

            timeout_seconds = int(self.config.get('llm.query_timeout', 60) or 60)
            llm_response = self.llm_service.call_llm(
                prompt=prompt,
                system_prompt="You translate terms and return only a JSON array.",
                timeout=timeout_seconds,
                temperature=0.3,
                stream=False,
                model=model,
                num_predict=2048,
            ) or ''
            llm_response = str(llm_response)
            
            # Parse JSON response
            # Try to extract JSON array from response
            json_match = re.search(r'\[.*?\]', llm_response, re.DOTALL)
            if json_match:
                terms = json.loads(json_match.group(0))
                if isinstance(terms, list):
                    self.logger.info(f"Generated {len(terms)} terms for language '{base_lang}'")
                    return terms
            
            # Fallback: try to parse entire response as JSON
            terms = json.loads(llm_response)
            if isinstance(terms, list):
                return terms
            
            self.logger.warning(f"Could not parse LLM response for language '{base_lang}', using English terms")
            return self.ENGLISH_TERMS.copy()
            
        except Exception as e:
            self.logger.error(f"Error generating terms for language '{base_lang}': {e}")
            return self.ENGLISH_TERMS.copy()
    
    def initialize(self):
        """Initialize on startup - generate terms for default language if needed"""
        lang = self.default_language
        
        if not self.has_terms_for_language(lang):
            self.logger.info(f"Generating measurement terms for default language: {lang}")
            terms = self.generate_terms_for_language(lang)
            self._save_terms(lang, terms)
        else:
            terms = self.get_terms_for_language(lang)
            self.logger.info(f"Using cached measurement terms for language: {lang} ({len(terms)} terms)")
    
    def get_terms_for_query(self, query: str, detect_language: bool = True) -> List[str]:
        """
        Get measurement terms for a query
        
        Args:
            query: User query string
            detect_language: Whether to detect query language (default: True)
        
        Returns:
            List of measurement terms to use for column prioritization
        """
        # Use default language
        lang = self.default_language
        
        # Detect language if enabled.
        # IMPORTANT: Do not auto-generate new language term lists at query time.
        # Language detection on short/keyword-only strings is unreliable and can trigger expensive LLM calls.
        # If a detected language has no cached terms, fall back to the default language terms.
        if detect_language:
            try:
                from langdetect import DetectorFactory, detect
                DetectorFactory.seed = 0
                detect_query = self._sanitize_for_language_detection(query)
                if not detect_query or len(detect_query) < 12:
                    detect_query = query
                detected_lang = detect(detect_query)
                # Normalise dialect/region codes (en_uk, pt-br, zh-cn -> base)
                detected_base = detected_lang.split('_')[0].split('-')[0]
                default_base = lang.split('_')[0].split('-')[0]
                
                if detected_base != default_base:
                    # Only switch if we already have cached terms for that language.
                    # Otherwise, keep default language (typically 'en') to avoid query-time generation.
                    if self.has_terms_for_language(detected_base):
                        lang = detected_base
                        self.logger.info(f"Detected language: {detected_lang} (base: {detected_base}), using cached terms for: {lang}")
                    else:
                        self.logger.info(
                            f"Detected language: {detected_lang} (base: {detected_base}) but no cached terms; using default language terms: {lang}"
                        )
            except ImportError:
                self.logger.debug("langdetect not available, using default language")
            except Exception as e:
                self.logger.debug(f"Language detection failed: {e}, using default language")
        
        return self.get_terms_for_language(lang)
    
    def detect_language(self, query: str) -> Dict[str, Any]:
        """
        Detect language from a query
        
        Args:
            query: User query string
        
        Returns:
            Dict with language info
        """
        try:
            from langdetect import DetectorFactory, LangDetectException, detect
            DetectorFactory.seed = 0
            detect_query = self._sanitize_for_language_detection(query)
            if not detect_query or len(detect_query) < 12:
                detect_query = query
            detected_lang = detect(detect_query)
            # Normalise dialect/region codes (pt-br, zh-cn, en_uk -> base)
            base_lang = detected_lang.split('_')[0].split('-')[0]
            
            has_terms = self.has_terms_for_language(base_lang)
            
            return {
                "detected_language": detected_lang,
                "base_language": base_lang,
                "default_language": self.default_language,
                "has_terms": has_terms,
                "terms_available": self.get_terms_for_language(base_lang) if has_terms else []
            }
        except ImportError:
            return {
                "error": "langdetect not available",
                "default_language": self.default_language
            }
        except LangDetectException as e:
            return {
                "error": f"Language detection failed: {str(e)}",
                "default_language": self.default_language
            }
        except Exception as e:
            return {
                "error": f"Error: {str(e)}",
                "default_language": self.default_language
            }

    @staticmethod
    def _sanitize_for_language_detection(query: str) -> str:
        """
        Remove schema-like tokens (snake_case, IDs, SQL-ish tokens) to improve language detection.
        """
        if not isinstance(query, str):
            return ""
        cleaned = query
        # Drop snake_case identifiers and tokens with digits (table/column names, IDs).
        cleaned = re.sub(r"\b[\w]*_[\w_]+\b", " ", cleaned)
        cleaned = re.sub(r"\b\w*\d\w*\b", " ", cleaned)
        # Drop ALLCAPS/underscore tokens (e.g. SQL keywords, acronyms).
        cleaned = re.sub(r"\b[A-Z0-9_]{3,}\b", " ", cleaned)
        # Strip bracket-like punctuation that skews detection.
        cleaned = re.sub(r"[`\"()\\[\\]{}<>]", " ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned
    
    def extract_terms_from_query(self, query: str) -> List[str]:
        """
        Extract measurement terms from query using cached language-specific terms
        
        Args:
            query: User query string
        
        Returns:
            List of measurement terms found in query
        """
        terms_list = self.get_terms_for_query(query)
        query_lower = query.lower()
        found_terms = []
        
        for term in terms_list:
            # Use word boundary matching
            pattern = r'\b' + re.escape(term.lower()) + r'\b'
            if re.search(pattern, query_lower):
                found_terms.append(term)
        
        return found_terms
