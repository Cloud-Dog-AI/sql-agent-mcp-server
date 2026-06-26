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
Enhanced Query Learning System

This module implements a comprehensive knowledge base that learns from successful and failed queries.
It structures lessons around:
- Queries/Phrases: Natural language patterns, field mappings, synonyms
- Database: Join patterns, relationships, failure modes
- Tables: Alternative names, key columns, join hints, synonyms

The lessons are stored in the configured cache directory (lessons.json) with temporal tracking for validation.
"""

import hashlib
import json
from cloud_dog_logging import get_logger
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.utils.platform_storage import (
    copy_path,
    delete_path,
    ensure_dir,
    exists,
    list_dir,
    read_json,
    resolve_path,
    store_text,
)


@dataclass
class LessonMetadata:
    """Metadata for tracking lesson validity"""
    created_at: str
    modified_at: str
    source_job_ids: List[str]
    confidence: str  # 'confirmed', 'questionable', 'conflicting'
    context_hash: Optional[str] = None  # Hash of related context data section


@dataclass
class QueryLesson:
    """Lessons about natural language query patterns"""
    query_pattern: str  # e.g., "happiness score", "air quality"
    mapped_tables: List[str]  # Tables that can answer this
    mapped_fields: List[str]  # Specific fields related to this concept
    synonyms: List[str]  # Alternative phrasings
    failed_attempts: List[Dict[str, str]]  # What didn't work and why
    success_examples: List[Dict[str, str]]  # What worked
    metadata: LessonMetadata


@dataclass
class DatabaseLesson:
    """Lessons about database structure and relationships"""
    relationship_type: str  # e.g., "common_join", "temporal_join"
    tables_involved: List[str]
    join_pattern: str  # SQL pattern or description
    when_to_use: str  # Guidance on applicability
    common_mistakes: List[str]
    metadata: LessonMetadata


@dataclass
class TableLesson:
    """Lessons about specific tables"""
    table_name: str
    alternative_names: List[str]  # How users might refer to it
    key_columns_hints: Dict[str, str]  # Column -> hint about usage
    common_queries: List[str]  # Types of questions this table answers
    join_requirements: List[str]  # Special join considerations
    distinct_required_when: List[str]  # When DISTINCT is needed
    synonyms: Dict[str, List[str]]  # Field synonyms
    what_we_dont_know: List[str]  # Knowledge gaps identified
    metadata: LessonMetadata


@dataclass
class LessonsKnowledgeBase:
    """Complete lessons knowledge base"""
    version: str
    last_updated: str
    queries: Dict[str, QueryLesson]
    database: Dict[str, DatabaseLesson]
    tables: Dict[str, TableLesson]
    context_version_hash: str  # Hash of current context data


class QueryLearner:
    """
    Enhanced learning system that builds a comprehensive knowledge base
    from query successes and failures.
    """
    
    def __init__(self, cache_dir: str, max_size_mb: float = 5.0):
        self.cache_dir = ensure_dir(str(cache_dir))
        self.lessons_file = resolve_path("lessons.json", base=self.cache_dir)
        self.backup_dir = ensure_dir("lessons_backups", base=self.cache_dir)
        self.max_size_bytes = int(max_size_mb * 1024 * 1024)
        self.logger = get_logger("query_learner")
        
        # Load existing lessons
        self.knowledge_base = self._load_lessons()
    
    def _load_lessons(self) -> LessonsKnowledgeBase:
        """Load existing lessons or create new knowledge base"""
        if exists(self.lessons_file):
            try:
                data = read_json(self.lessons_file)
                
                # Convert dicts back to dataclass instances
                queries = {
                    k: QueryLesson(**{**v, 'metadata': LessonMetadata(**v['metadata'])})
                    for k, v in data.get('queries', {}).items()
                }
                database = {
                    k: DatabaseLesson(**{**v, 'metadata': LessonMetadata(**v['metadata'])})
                    for k, v in data.get('database', {}).items()
                }
                tables = {
                    k: TableLesson(**{**v, 'metadata': LessonMetadata(**v['metadata'])})
                    for k, v in data.get('tables', {}).items()
                }
                
                return LessonsKnowledgeBase(
                    version=data.get('version', '1.0.0'),
                    last_updated=data.get('last_updated', datetime.now().isoformat()),
                    queries=queries,
                    database=database,
                    tables=tables,
                    context_version_hash=data.get('context_version_hash', '')
                )
            except Exception as e:
                self.logger.error(f"Failed to load lessons: {e}")
                return self._create_empty_knowledge_base()
        else:
            return self._create_empty_knowledge_base()
    
    def _create_empty_knowledge_base(self) -> LessonsKnowledgeBase:
        """Create a new empty knowledge base"""
        return LessonsKnowledgeBase(
            version="1.0.0",
            last_updated=datetime.now().isoformat(),
            queries={},
            database={},
            tables={},
            context_version_hash=""
        )
    
    def _save_lessons(self):
        """Save lessons to file with backup"""
        # Create backup of existing file
        if exists(self.lessons_file):
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_file = resolve_path(f"lessons_backup_{timestamp}.json", base=self.backup_dir)
            copy_path(self.lessons_file, backup_file, overwrite=True)
            
            # Clean old backups (keep last 5)
            backups = sorted(
                path for path in list_dir(self.backup_dir)
                if path.rsplit("/", 1)[-1].startswith("lessons_backup_") and path.endswith(".json")
            )
            if len(backups) > 5:
                for old_backup in backups[:-5]:
                    delete_path(old_backup, missing_ok=True)
        
        # Update last_updated
        self.knowledge_base.last_updated = datetime.now().isoformat()
        
        # Convert dataclasses to dicts
        data = {
            'version': self.knowledge_base.version,
            'last_updated': self.knowledge_base.last_updated,
            'context_version_hash': self.knowledge_base.context_version_hash,
            'queries': {k: asdict(v) for k, v in self.knowledge_base.queries.items()},
            'database': {k: asdict(v) for k, v in self.knowledge_base.database.items()},
            'tables': {k: asdict(v) for k, v in self.knowledge_base.tables.items()}
        }
        
        # Check size
        json_str = json.dumps(data, indent=2)
        if len(json_str.encode('utf-8')) > self.max_size_bytes:
            self.logger.warning(f"Lessons file exceeds max size ({self.max_size_bytes} bytes), pruning old entries")
            self._prune_old_lessons()
            data = {
                'version': self.knowledge_base.version,
                'last_updated': self.knowledge_base.last_updated,
                'context_version_hash': self.knowledge_base.context_version_hash,
                'queries': {k: asdict(v) for k, v in self.knowledge_base.queries.items()},
                'database': {k: asdict(v) for k, v in self.knowledge_base.database.items()},
                'tables': {k: asdict(v) for k, v in self.knowledge_base.tables.items()}
            }
            json_str = json.dumps(data, indent=2)
        
        # Save
        store_text(self.lessons_file, json_str)
        
        self.logger.info(f"Saved lessons to {self.lessons_file} ({len(json_str)} bytes)")
    
    def _prune_old_lessons(self):
        """Remove oldest lessons to stay within size limit"""
        # Sort all lessons by modified_at and remove oldest 10%
        all_lessons = []
        
        for key, lesson in self.knowledge_base.queries.items():
            all_lessons.append(('queries', key, lesson.metadata.modified_at))
        for key, lesson in self.knowledge_base.database.items():
            all_lessons.append(('database', key, lesson.metadata.modified_at))
        for key, lesson in self.knowledge_base.tables.items():
            all_lessons.append(('tables', key, lesson.metadata.modified_at))
        
        all_lessons.sort(key=lambda x: x[2])
        
        # Remove oldest 10%
        to_remove = int(len(all_lessons) * 0.1)
        for category, key, _ in all_lessons[:to_remove]:
            if category == 'queries':
                del self.knowledge_base.queries[key]
            elif category == 'database':
                del self.knowledge_base.database[key]
            elif category == 'tables':
                del self.knowledge_base.tables[key]
        
        self.logger.info(f"Pruned {to_remove} old lessons")
    
    def update_context_version(self, context_data: Dict[str, Any]):
        """Update context version hash to track context changes"""
        context_str = json.dumps(context_data, sort_keys=True)
        new_hash = hashlib.sha256(context_str.encode()).hexdigest()[:16]
        
        if self.knowledge_base.context_version_hash != new_hash:
            self.logger.info("Context changed, marking lessons as questionable")
            # Mark all lessons as questionable until reaffirmed
            for lesson in self.knowledge_base.queries.values():
                if lesson.metadata.confidence == 'confirmed':
                    lesson.metadata.confidence = 'questionable'
            for lesson in self.knowledge_base.database.values():
                if lesson.metadata.confidence == 'confirmed':
                    lesson.metadata.confidence = 'questionable'
            for lesson in self.knowledge_base.tables.values():
                if lesson.metadata.confidence == 'confirmed':
                    lesson.metadata.confidence = 'questionable'
            
            self.knowledge_base.context_version_hash = new_hash
            self._save_lessons()
    
    def learn_from_query(self, job_id: str, question: str, sql: str, 
                        success: bool, error: Optional[str] = None,
                        retry_count: int = 0, tool_calls: Optional[List[Dict]] = None):
        """
        Learn from a query attempt (success or failure).
        
        Args:
            job_id: Job identifier
            question: Natural language query
            sql: Generated SQL (or attempted SQL)
            success: Whether query succeeded
            error: Error message if failed
            retry_count: Which retry attempt this was
            tool_calls: List of tool calls made by LLM
        """
        now = datetime.now().isoformat()
        
        # Extract tables from SQL
        tables_used = self._extract_tables_from_sql(sql)
        
        # Extract query concepts
        concepts = self._extract_concepts(question)
        
        # Learn from success
        if success:
            self._learn_from_success(job_id, question, sql, tables_used, concepts, tool_calls, now)
        else:
            self._learn_from_failure(job_id, question, sql, tables_used, concepts, error, retry_count, now)
        
        # Save after learning
        self._save_lessons()
    
    def _extract_tables_from_sql(self, sql: str) -> List[str]:
        """Extract table names from SQL"""
        import re
        tables = set()
        # Match FROM and JOIN clauses
        patterns = [
            r'\bFROM\s+([`"]?)(\w+)\1',
            r'\bJOIN\s+([`"]?)(\w+)\1',
        ]
        for pattern in patterns:
            matches = re.finditer(pattern, sql, re.IGNORECASE)
            for match in matches:
                tables.add(match.group(2).lower())
        return list(tables)
    
    def _extract_concepts(self, question: str) -> List[str]:
        """Extract key concepts from natural language question"""
        # Simple keyword extraction (could be enhanced with NLP)
        question_lower = question.lower()
        
        # Common data-related terms
        concepts = []
        keywords = [
            'happiness', 'corruption', 'pollution', 'air quality', 'democracy',
            'freedom', 'gdp', 'population', 'country', 'year', 'score', 'index',
            'ranking', 'perception', 'pm2.5', 'pm10', 'emissions'
        ]
        
        for keyword in keywords:
            if keyword in question_lower:
                concepts.append(keyword)
        
        return concepts
    
    def _learn_from_success(self, job_id: str, question: str, sql: str,
                           tables_used: List[str], concepts: List[str],
                           tool_calls: Optional[List[Dict]], now: str):
        """Learn from a successful query"""
        # Learn query patterns
        for concept in concepts:
            key = concept.lower().replace(' ', '_')
            if key not in self.knowledge_base.queries:
                self.knowledge_base.queries[key] = QueryLesson(
                    query_pattern=concept,
                    mapped_tables=tables_used,
                    mapped_fields=[],
                    synonyms=[],
                    failed_attempts=[],
                    success_examples=[],
                    metadata=LessonMetadata(
                        created_at=now,
                        modified_at=now,
                        source_job_ids=[job_id],
                        confidence='confirmed'
                    )
                )
            else:
                lesson = self.knowledge_base.queries[key]
                # Update tables
                for table in tables_used:
                    if table not in lesson.mapped_tables:
                        lesson.mapped_tables.append(table)
                # Add success example
                lesson.success_examples.append({
                    'question': question,
                    'sql': sql,
                    'job_id': job_id
                })
                # Keep only last 5 examples
                lesson.success_examples = lesson.success_examples[-5:]
                lesson.metadata.modified_at = now
                lesson.metadata.source_job_ids.append(job_id)
                lesson.metadata.confidence = 'confirmed'
        
        # Learn table patterns
        for table in tables_used:
            if table not in self.knowledge_base.tables:
                self.knowledge_base.tables[table] = TableLesson(
                    table_name=table,
                    alternative_names=[],
                    key_columns_hints={},
                    common_queries=[question],
                    join_requirements=[],
                    distinct_required_when=[],
                    synonyms={},
                    what_we_dont_know=[],
                    metadata=LessonMetadata(
                        created_at=now,
                        modified_at=now,
                        source_job_ids=[job_id],
                        confidence='confirmed'
                    )
                )
            else:
                lesson = self.knowledge_base.tables[table]
                if question not in lesson.common_queries:
                    lesson.common_queries.append(question)
                    lesson.common_queries = lesson.common_queries[-10:]  # Keep last 10
                lesson.metadata.modified_at = now
                lesson.metadata.source_job_ids.append(job_id)
                lesson.metadata.confidence = 'confirmed'
        
        # Learn join patterns
        if len(tables_used) > 1:
            join_key = "_".join(sorted(tables_used))
            if join_key not in self.knowledge_base.database:
                self.knowledge_base.database[join_key] = DatabaseLesson(
                    relationship_type="common_join",
                    tables_involved=tables_used,
                    join_pattern=sql,
                    when_to_use=f"When querying: {question}",
                    common_mistakes=[],
                    metadata=LessonMetadata(
                        created_at=now,
                        modified_at=now,
                        source_job_ids=[job_id],
                        confidence='confirmed'
                    )
                )
            else:
                lesson = self.knowledge_base.database[join_key]
                lesson.metadata.modified_at = now
                lesson.metadata.source_job_ids.append(job_id)
                lesson.metadata.confidence = 'confirmed'
    
    def _learn_from_failure(self, job_id: str, question: str, sql: str,
                           tables_used: List[str], concepts: List[str],
                           error: Optional[str], retry_count: int, now: str):
        """Learn from a failed query"""
        # Record failure patterns
        for concept in concepts:
            key = concept.lower().replace(' ', '_')
            if key not in self.knowledge_base.queries:
                self.knowledge_base.queries[key] = QueryLesson(
                    query_pattern=concept,
                    mapped_tables=[],
                    mapped_fields=[],
                    synonyms=[],
                    failed_attempts=[],
                    success_examples=[],
                    metadata=LessonMetadata(
                        created_at=now,
                        modified_at=now,
                        source_job_ids=[job_id],
                        confidence='questionable'
                    )
                )
            
            lesson = self.knowledge_base.queries[key]
            lesson.failed_attempts.append({
                'question': question,
                'sql': sql,
                'error': error or 'Unknown error',
                'job_id': job_id,
                'retry': retry_count
            })
            lesson.failed_attempts = lesson.failed_attempts[-5:]  # Keep last 5
            lesson.metadata.modified_at = now
            lesson.metadata.source_job_ids.append(job_id)
        
        # Record table-specific failures
        for table in tables_used:
            if table in self.knowledge_base.tables:
                lesson = self.knowledge_base.tables[table]
                # This indicates something might be wrong with this table usage
                lesson.metadata.confidence = 'questionable'
                lesson.metadata.modified_at = now
    
    def get_query_hints(self, question: str) -> Dict[str, Any]:
        """
        Get hints for a query based on learned lessons.
        
        Returns hints about:
        - Which tables might be relevant
        - Known synonyms
        - Common pitfalls
        - Suggested approaches
        """
        concepts = self._extract_concepts(question)
        hints = {
            'relevant_tables': set(),
            'suggested_fields': set(),
            'synonyms': {},
            'warnings': [],
            'similar_successful_queries': []
        }
        
        for concept in concepts:
            key = concept.lower().replace(' ', '_')
            if key in self.knowledge_base.queries:
                lesson = self.knowledge_base.queries[key]
                if lesson.metadata.confidence == 'confirmed':
                    hints['relevant_tables'].update(lesson.mapped_tables)
                    hints['suggested_fields'].update(lesson.mapped_fields)
                    hints['similar_successful_queries'].extend(lesson.success_examples)
                    
                    # Add warnings from failures
                    for failure in lesson.failed_attempts:
                        hints['warnings'].append({
                            'context': failure['question'],
                            'error': failure['error']
                        })
        
        # Convert sets to lists for JSON serialization
        hints['relevant_tables'] = list(hints['relevant_tables'])
        hints['suggested_fields'] = list(hints['suggested_fields'])
        
        return hints
    
    def get_table_hints(self, table_name: str) -> Optional[Dict[str, Any]]:
        """Get learned hints about a specific table"""
        if table_name in self.knowledge_base.tables:
            lesson = self.knowledge_base.tables[table_name]
            return {
                'alternative_names': lesson.alternative_names,
                'key_columns_hints': lesson.key_columns_hints,
                'common_queries': lesson.common_queries,
                'join_requirements': lesson.join_requirements,
                'distinct_required_when': lesson.distinct_required_when,
                'confidence': lesson.metadata.confidence
            }
        return None
    
    def get_join_hints(self, tables: List[str]) -> Optional[Dict[str, Any]]:
        """Get hints about joining specific tables"""
        join_key = "_".join(sorted(tables))
        if join_key in self.knowledge_base.database:
            lesson = self.knowledge_base.database[join_key]
            return {
                'join_pattern': lesson.join_pattern,
                'when_to_use': lesson.when_to_use,
                'common_mistakes': lesson.common_mistakes,
                'confidence': lesson.metadata.confidence
            }
        return None
    
    def get_knowledge_gaps(self) -> Dict[str, List[str]]:
        """Get list of identified knowledge gaps"""
        gaps = {}
        for table_name, lesson in self.knowledge_base.tables.items():
            if lesson.what_we_dont_know:
                gaps[table_name] = lesson.what_we_dont_know
        return gaps
    
    # ============================================================================
    # COMPATIBILITY METHODS FOR SQL AGENT
    # ============================================================================
    
    def record_query(self, question: str, sql_query: str, success: bool, 
                    thinking: Optional[str] = None, tables_used: Optional[List[str]] = None,
                    job_id: Optional[str] = None):
        """
        Compatibility wrapper for learn_from_query.
        Records a query execution for learning (SQL Agent interface).
        """
        # If tables not provided, extract them
        if tables_used is None:
            tables_used = self._extract_tables_from_sql(sql_query)
        
        # Call the new learn_from_query method
        self.learn_from_query(
            job_id=job_id or "UNKNOWN",
            question=question,
            sql=sql_query,
            success=success,
            error=None if success else "Query failed",
            retry_count=0,
            tool_calls=None
        )
    
    def get_relevant_context(self, question: str, max_examples: int = 2) -> Dict[str, Any]:
        """
        Compatibility wrapper for get_query_hints.
        Get relevant learned context for a question (SQL Agent interface).
        """
        hints = self.get_query_hints(question)
        
        # Format for SQL agent compatibility
        return {
            'relevant_queries': hints.get('similar_successful_queries', [])[:max_examples],
            'relevant_tables': hints.get('relevant_tables', []),
            'warnings': hints.get('warnings', []),
            'has_relevant_data': len(hints.get('relevant_tables', [])) > 0
        }
    
    def augment_prompt(self, base_prompt: str, question: str) -> str:
        """
        Augment the system prompt with learned context.
        
        Args:
            base_prompt: Original system prompt
            question: User's question
            
        Returns:
            Augmented prompt with learned hints
        """
        hints = self.get_query_hints(question)
        
        if not hints.get('relevant_tables') and not hints.get('similar_successful_queries'):
            # No relevant lessons, return original prompt
            return base_prompt
        
        # Build augmentation section
        augmentation = "\n\n" + "="*70 + "\n"
        augmentation += " LEARNED KNOWLEDGE RELEVANT TO THIS QUERY\n"
        augmentation += "="*70 + "\n\n"
        
        # Add relevant tables
        if hints.get('relevant_tables'):
            augmentation += " RELEVANT TABLES (from past queries):\n"
            for table in hints['relevant_tables']:
                augmentation += f"  - {table}"
                # Add table-specific hints if available
                table_hints = self.get_table_hints(table)
                if table_hints:
                    if table_hints.get('join_requirements'):
                        augmentation += f"   JOIN HINTS: {', '.join(table_hints['join_requirements'][:2])}"
                    if table_hints.get('distinct_required_when'):
                        augmentation += f"   DISTINCT NEEDED: {', '.join(table_hints['distinct_required_when'][:2])}"
                augmentation += "\n"
        
        # Add similar successful queries
        if hints.get('similar_successful_queries'):
            augmentation += "\n SIMILAR SUCCESSFUL QUERIES:\n"
            for idx, example in enumerate(hints['similar_successful_queries'][:2], 1):
                augmentation += f"\n  Example {idx}:\n"
                augmentation += f"    Q: {example['question']}\n"
                augmentation += f"    SQL: {example['sql'][:100]}...\n" if len(example['sql']) > 100 else f"    SQL: {example['sql']}\n"
        
        # Add warnings from past failures
        if hints.get('warnings'):
            augmentation += "\n  KNOWN ISSUES (from past failures):\n"
            for warning in hints['warnings'][:3]:
                augmentation += f"  - {warning['error']}\n"
                augmentation += f"    Context: {warning['context']}\n"
        
        # Add knowledge gaps
        gaps = self.get_knowledge_gaps()
        if gaps:
            augmentation += "\n IDENTIFIED KNOWLEDGE GAPS:\n"
            for table, gap_list in list(gaps.items())[:3]:
                augmentation += f"  {table}: {', '.join(gap_list[:2])}\n"
        
        augmentation += "\n" + "="*70 + "\n"
        augmentation += "Use this learned knowledge to improve your query generation.\n"
        augmentation += "="*70 + "\n"
        
        return base_prompt + augmentation
