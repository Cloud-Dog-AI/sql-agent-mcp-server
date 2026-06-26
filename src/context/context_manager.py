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
Enhanced Database Context Manager

Covers: FR-11 through FR-20 (context generation, schema discovery,
        metadata enrichment, context CRUD)
Covers: UC-30 through UC-42 (context and metadata management)

Provides intelligent context generation with:
- Automatic schema change detection
- LLM-enhanced descriptions
- Incremental updates
- Backup rotation
- Interruption recovery
"""

import hashlib
import json
import posixpath
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from cloud_dog_logging import AppLogger, get_logger
from src.utils.platform_storage import delete_path, ensure_dir, exists, list_dir, load_text, read_json, resolve_path, stat, write_json


class ContextManager:
    """
    Manages intelligent database context generation with LLM enhancement
    """
    
    def __init__(self, config: Dict[str, Any], logger: Optional[AppLogger] = None):
        """
        Initialize Context Manager
        
        Args:
            config: Configuration dictionary with context settings
            logger: Optional logger instance
        """
        self.config = config
        self.logger = logger or get_logger(__name__)

        # CRITICAL ARCHITECTURE:
        # - Context and system context summary I/O must ONLY happen via ContextStore.
        from src.context.context_store import ContextStore
        
        # Extract context configuration
        context_config = config.get('context', {})
        self.enabled = context_config.get('enabled', True)

        # Determine cache directory from config (NO hardcoded defaults allowed)
        cache_dir = None
        try:
            # Support ConfigManager-style dotted gets (if config implements it)
            cache_dir = config.get('app.cachefolder')  # type: ignore[attr-defined]
        except Exception:
            cache_dir = None
        if not cache_dir and isinstance(config.get('app', {}), dict):
            cache_dir = (config.get('app', {}) or {}).get('cachefolder')
        if not cache_dir:
            # Fallback: derive from configured context file path (still config-driven)
            context_file_cfg = context_config.get('file')
            if context_file_cfg:
                cache_dir = posixpath.dirname(str(context_file_cfg))

        if not cache_dir:
            raise ValueError("ContextManager requires configured cache directory (app.cachefolder or context.file)")

        cache_dir = ensure_dir(str(cache_dir))
        self._store = ContextStore(cache_dir=cache_dir, logger=self.logger)
        self.context_file = self._store.paths.context_json

        # Backups rotate within cache_dir based on ContextStore checkpoint files
        self.backup_dir = cache_dir

        state_file_cfg = context_config.get('state_file')
        if not state_file_cfg:
            raise ValueError("ContextManager requires context.state_file to be configured (no hardcoded defaults)")
        self.state_file = resolve_path(str(state_file_cfg))
        self.backup_retention_days = context_config.get('backup_retention_days', 200)
        self.backup_keep_minimum = context_config.get('backup_keep_minimum', 5)
        
        # Enhancement settings
        enhancement_config = context_config.get('enhancement', {})
        self.sample_rows = enhancement_config.get('sample_rows', 10)
        self.target_size_tokens = enhancement_config.get('target_size_tokens', 4096)
        
        db_config = config.get('db', {})
        self.metadata_uri = db_config.get('metadata_uri', '')
        self.metadata_text = db_config.get('metadata_text', '')
        self.metadata_table = db_config.get('metadata_table', '')
        
        # Ensure directories exist
        self.context_data = None
        self.state_data = None
    
    def _filter_ambiguous_keywords(self, keywords: List[str], current_table: str, all_tables: List[str]) -> List[str]:
        """
        Filter out keywords that create ambiguity with other table names
        
        Args:
            keywords: List of keywords to filter
            current_table: The table these keywords belong to
            all_tables: List of all table names in the database
            
        Returns:
            Filtered list of keywords without ambiguous ones
        """
        if not keywords:
            return []
        
        filtered_keywords = []
        removed_count = 0
        
        for keyword in keywords:
            # Normalize keyword for comparison
            keyword_lower = keyword.lower().strip()
            keyword_words = set(re.findall(r'\b\w+\b', keyword_lower))
            
            is_ambiguous = False
            
            # Check against all OTHER tables
            for other_table in all_tables:
                if other_table == current_table:
                    continue
                
                # Normalize other table name
                other_table_lower = other_table.lower().replace('_', ' ')
                other_table_words = set(re.findall(r'\b\w+\b', other_table_lower))
                
                # If keyword has 2+ words overlapping with another table name, it's ambiguous
                overlap = keyword_words.intersection(other_table_words)
                if len(overlap) >= 2:
                    self.logger.info(f"Filtering ambiguous keyword '{keyword}' from '{current_table}' (conflicts with '{other_table}')")
                    is_ambiguous = True
                    removed_count += 1
                    break
            
            if not is_ambiguous:
                filtered_keywords.append(keyword)
        
        if removed_count > 0:
            self.logger.info(f"Removed {removed_count} ambiguous keyword(s) from '{current_table}'")
        
        return filtered_keywords
        
    def load_context(self) -> Optional[Dict[str, Any]]:
        """
        Load existing context from in-memory store
        
        Returns:
            Context dictionary or None if doesn't exist
        """
        try:
            self.context_data = self._store.get_context()
            if not self.context_data:
                self.logger.info("No in-memory context available")
                return None
            self.logger.info("Loaded context from in-memory store")
            return self.context_data
        except Exception as e:
            self.logger.error(f"Failed to load context file: {e}")
            return None
    
    def save_context(self, context_data: Dict[str, Any], create_backup: bool = True) -> bool:
        """
        Save context to file and optionally create backup
        
        Args:
            context_data: Context dictionary to save
            create_backup: Whether to create timestamped backup
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Update timestamps
            context_data['last_updated'] = datetime.utcnow().isoformat() + 'Z'
            
            # Save to main file (ONLY via ContextStore)
            self._store.save_context_to_disk(context_data, incremental=False, also_checkpoint=False)
            
            self.logger.info(f"Saved context to {self.context_file}")
            
            # Create backup if requested
            if create_backup:
                self._create_backup()
                self._rotate_backups()
            
            self.context_data = context_data
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to save context: {e}")
            return False
    
    def _create_backup(self) -> bool:
        """
        Create timestamped backup of current context
        
        Returns:
            True if successful, False otherwise
        """
        try:
            # Use ContextStore incremental checkpoint as backup (single I/O boundary)
            ctx = self.context_data or self._store.get_context() or {}
            if not ctx:
                return False
            self._store.save_context_to_disk(ctx, incremental=True, stage="manual_backup", also_checkpoint=True)
            self.logger.info("Created backup checkpoint via ContextStore")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to create backup: {e}")
            return False
    
    def _rotate_backups(self) -> None:
        """
        Rotate backup files according to retention policy

        Keeps:
        - Last N backups (backup_keep_minimum)
        - Any backups older than retention_days
        """
        try:
            backup_dir_str = str(self.backup_dir)
            if not exists(backup_dir_str):
                return
            all_entries = list_dir(backup_dir_str)
            backup_paths = [p for p in all_entries if p.endswith(".json") and "/context_" in p]

            if len(backup_paths) <= self.backup_keep_minimum:
                return  # Nothing to rotate

            # Sort by modification time (newest first) via platform stat
            def _mtime(path: str) -> float:
                try:
                    return stat(path).modified_at.timestamp()
                except Exception:
                    return 0.0

            backup_paths.sort(key=_mtime, reverse=True)

            cutoff_date = datetime.now() - timedelta(days=self.backup_retention_days)

            keep_set: set[str] = set()
            keep_set.update(backup_paths[: self.backup_keep_minimum])
            for bp in backup_paths:
                file_time = datetime.fromtimestamp(_mtime(bp))
                if file_time < cutoff_date:
                    keep_set.add(bp)

            deleted_count = 0
            for bp in backup_paths:
                if bp not in keep_set:
                    delete_path(bp, missing_ok=True)
                    deleted_count += 1

            if deleted_count > 0:
                self.logger.info(f"Rotated backups: deleted {deleted_count}, kept {len(keep_set)}")

        except Exception as e:
            self.logger.error(f"Failed to rotate backups: {e}")
    
    def calculate_schema_hash(self, schema: Dict[str, Any]) -> str:
        """
        Calculate hash of schema for change detection
        
        Args:
            schema: Schema dictionary
            
        Returns:
            SHA256 hash string
        """
        # Convert schema to stable JSON string
        schema_str = json.dumps(schema, sort_keys=True)
        return hashlib.sha256(schema_str.encode()).hexdigest()
    
    def calculate_metadata_checksum(self, metadata_content: str) -> str:
        """
        Calculate checksum of metadata content
        
        Args:
            metadata_content: Metadata text
            
        Returns:
            SHA256 checksum string
        """
        return hashlib.sha256(metadata_content.encode()).hexdigest()
    
    def load_metadata(self) -> str:
        """
        Load metadata from URI or use inline text
        
        Returns:
            Metadata content string
        """
        # Use inline text if provided
        if self.metadata_text:
            return self.metadata_text
        
        # Try to load from URI if provided
        if self.metadata_uri:
            try:
                metadata_path = resolve_path(str(self.metadata_uri))
                if exists(metadata_path):
                    content = load_text(metadata_path)
                    self.logger.info(f"Loaded metadata from {metadata_path}")
                    return content
                else:
                    self.logger.warning(f"Metadata URI not found: {metadata_path}")
            except Exception as e:
                self.logger.error(f"Failed to load metadata from URI: {e}")
        
        return ""
    
    def compare_schemas(
        self, 
        stored_schema: Dict[str, Any], 
        current_schema: Dict[str, Any]
    ) -> bool:
        """
        Compare stored and current schemas
        
        Args:
            stored_schema: Previously stored schema
            current_schema: Current database schema
            
        Returns:
            True if schemas match, False if different
        """
        stored_hash = self.calculate_schema_hash(stored_schema)
        current_hash = self.calculate_schema_hash(current_schema)
        return stored_hash == current_hash
    
    def mark_table_unclean(self, table_name: str) -> None:
        """
        Mark a table as needing context regeneration
        
        Args:
            table_name: Name of table to mark
        """
        if not self.context_data:
            return
            
        tables = self.context_data.get('tables', [])
        for table in tables:
            if table.get('name') == table_name:
                table['status'] = 'unclean'
                table['last_modified'] = datetime.utcnow().isoformat() + 'Z'
                self.logger.info(f"Marked table '{table_name}' as unclean")
                break
    
    def mark_table_clean(self, table_name: str) -> None:
        """
        Mark a table as having up-to-date context
        
        Args:
            table_name: Name of table to mark
        """
        if not self.context_data:
            return
            
        tables = self.context_data.get('tables', [])
        for table in tables:
            if table.get('name') == table_name:
                table['status'] = 'clean'
                table['last_modified'] = datetime.utcnow().isoformat() + 'Z'
                self.logger.info(f"Marked table '{table_name}' as clean")
                break
    
    def get_unclean_tables(self) -> List[str]:
        """
        Get list of tables marked as unclean
        
        Returns:
            List of table names
        """
        if not self.context_data:
            return []
            
        tables = self.context_data.get('tables', [])
        return [t['name'] for t in tables if t.get('status') == 'unclean']
    
    def save_state(self, state_data: Dict[str, Any]) -> bool:
        """
        Save processing state for interruption recovery
        
        Args:
            state_data: State dictionary to save
            
        Returns:
            True if successful, False otherwise
        """
        try:
            state_data['timestamp'] = datetime.utcnow().isoformat() + 'Z'
            write_json(self.state_file, state_data)
            
            self.logger.debug(f"Saved state to {self.state_file}")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to save state: {e}")
            return False
    
    def load_state(self) -> Optional[Dict[str, Any]]:
        """
        Load processing state for interruption recovery
        
        Returns:
            State dictionary or None if doesn't exist or too old
        """
        if not exists(self.state_file):
            return None
            
        try:
            state_data = read_json(self.state_file)
            
            # Check if state is recent (< 1 hour old)
            timestamp_str = state_data.get('timestamp', '')
            if timestamp_str:
                timestamp = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
                age = datetime.now(timestamp.tzinfo) - timestamp
                
                if age.total_seconds() > 3600:  # 1 hour
                    self.logger.info(f"State file too old ({age}), ignoring")
                    return None
            
            self.logger.info(f"Loaded state from {self.state_file}")
            self.state_data = state_data
            return state_data
            
        except Exception as e:
            self.logger.error(f"Failed to load state: {e}")
            return None
    
    def clear_state(self) -> bool:
        """
        Clear processing state file
        
        Returns:
            True if successful, False otherwise
        """
        try:
            if self.state_file.exists():
                self.state_file.unlink()
                self.logger.info(f"Cleared state file {self.state_file}")
            self.state_data = None
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to clear state: {e}")
            return False
    
    def initialize_context(
        self, 
        database_uri: str, 
        tables: List[str]
    ) -> Dict[str, Any]:
        """
        Initialize new context structure
        
        Args:
            database_uri: Database connection URI
            tables: List of table names
            
        Returns:
            New context dictionary
        """
        now = datetime.utcnow().isoformat() + 'Z'
        
        context_data = {
            'version': '1.0',
            'created_at': now,
            'last_updated': now,
            'database_uri_hash': self.calculate_schema_hash({'uri': database_uri}),
            'metadata_checksum': '',
            'general': {
                'last_modified': now,
                'description': '',
                'scope': '',
                'scale': '',
                'additional': '',
                'keywords': []
            },
            'tables': [
                {
                    'name': table_name,
                    'last_modified': now,
                    'status': 'unclean',
                    'schema_hash': '',
                    'schema': {},
                    'description': '',
                    'keywords': [],
                    'trigger_words': [],
                    'field_descriptions': {},
                    'sample_data_summary': '',
                    'relationships': [],
                    'additional': ''
                }
                for table_name in tables
            ]
        }
        
        self.logger.info(f"Initialized new context with {len(tables)} tables")
        return context_data
    
    def update_table_context(
        self,
        table_name: str,
        schema: Dict[str, Any],
        description: str,
        keywords: List[str],
        trigger_words: List[str],
        field_descriptions: Dict[str, str],
        sample_data_summary: str,
        relationships: List[str],
        additional: str = '',
        field_names_readable: Optional[Dict[str, str]] = None,
        field_translations: Optional[Dict[str, str]] = None,
        indexes: Optional[List[Dict[str, Any]]] = None,
        foreign_keys: Optional[List[Dict[str, Any]]] = None
    ) -> bool:
        """
        Update context for a specific table
        
        Args:
            table_name: Name of table
            schema: Table schema dictionary
            description: LLM-generated description
            keywords: Primary keywords
            trigger_words: Natural language trigger phrases
            field_descriptions: Field-level descriptions
            sample_data_summary: Summary of sample data
            relationships: Relationships to other tables
            additional: Additional context
            field_names_readable: Human-readable field names (Title Case)
            field_translations: Plain English field explanations
            
        Returns:
            True if successful, False otherwise
        """
        if not self.context_data:
            self.logger.error("No context data loaded")
            return False
            
        tables = self.context_data.get('tables', [])
        for table in tables:
            if table.get('name') == table_name:
                # Get all table names for ambiguity filtering
                all_tables = [t.get('name') for t in tables if t.get('name')]
                
                # Filter ambiguous keywords
                filtered_keywords = self._filter_ambiguous_keywords(keywords, table_name, all_tables)
                
                table['last_modified'] = datetime.utcnow().isoformat() + 'Z'
                table['schema_hash'] = self.calculate_schema_hash(schema)
                table['schema'] = schema
                table['description'] = description
                table['keywords'] = filtered_keywords
                table['trigger_words'] = trigger_words
                table['field_descriptions'] = field_descriptions
                table['sample_data_summary'] = sample_data_summary
                table['relationships'] = relationships
                table['additional'] = additional
                table['status'] = 'clean'
                
                # Add new human-readable fields
                if field_names_readable:
                    table['field_names_readable'] = field_names_readable
                if field_translations:
                    table['field_translations'] = field_translations
                
                # Add indexes and foreign keys for better understanding
                if indexes:
                    table['indexes'] = indexes
                if foreign_keys:
                    table['foreign_keys'] = foreign_keys
                
                self.logger.info(f"Updated context for table '{table_name}'")
                return True
        
        self.logger.error(f"Table '{table_name}' not found in context")
        return False
    
    def update_general_context(
        self,
        description: str,
        scope: str,
        scale: str,
        keywords: List[str],
        additional: str = ''
    ) -> bool:
        """
        Update general database context
        
        Args:
            description: Overall database description
            scope: What questions can be answered
            scale: Size and complexity metrics
            keywords: High-level keywords
            additional: Additional context
            
        Returns:
            True if successful, False otherwise
        """
        if not self.context_data:
            self.logger.error("No context data loaded")
            return False
            
        general = self.context_data.get('general', {})
        general['last_modified'] = datetime.utcnow().isoformat() + 'Z'
        general['description'] = description
        general['scope'] = scope
        general['scale'] = scale
        general['keywords'] = keywords
        general['additional'] = additional
        
        self.context_data['general'] = general
        self.logger.info("Updated general context")
        return True
    
    def get_table_context(self, table_name: str) -> Optional[Dict[str, Any]]:
        """
        Get context for a specific table
        
        Args:
            table_name: Name of table
            
        Returns:
            Table context dictionary or None if not found
        """
        if not self.context_data:
            return None
            
        tables = self.context_data.get('tables', [])
        for table in tables:
            if table.get('name') == table_name:
                return table
        
        return None
    
    def export_to_markdown(self) -> str:
        """
        Export context to markdown format (without LLM refinement)
        
        Returns:
            Markdown string
        """
        if not self.context_data:
            return "# No Context Available\n"
        
        md_parts = []
        
        # Header
        md_parts.append("# Database Context\n")
        md_parts.append(f"**Last Updated:** {self.context_data.get('last_updated', 'Unknown')}\n")
        md_parts.append(f"**Version:** {self.context_data.get('version', '1.0')}\n\n")
        
        # General section
        general = self.context_data.get('general', {})
        if general.get('description'):
            md_parts.append("## Overview\n")
            md_parts.append(f"{general.get('description', '')}\n\n")
        
        if general.get('scope'):
            md_parts.append("### Scope\n")
            md_parts.append(f"{general.get('scope', '')}\n\n")
        
        if general.get('keywords'):
            md_parts.append("### Keywords\n")
            md_parts.append(", ".join(general.get('keywords', [])) + "\n\n")
        
        # Tables section
        tables = self.context_data.get('tables', [])
        if tables:
            md_parts.append("## Tables\n\n")
            
            for table in tables:
                name = table.get('name', 'Unknown')
                md_parts.append(f"### {name}\n")
                
                if table.get('description'):
                    md_parts.append(f"{table.get('description', '')}\n\n")
                
                if table.get('keywords'):
                    md_parts.append(f"**Keywords:** {', '.join(table.get('keywords', []))}\n\n")
                
                if table.get('trigger_words'):
                    md_parts.append(f"**Trigger Words:** {', '.join(table.get('trigger_words', []))}\n\n")
                
                # Schema
                schema = table.get('schema', {})
                columns = schema.get('columns', [])
                if columns:
                    md_parts.append("**Columns:**\n")
                    for col in columns:
                        col_name = col.get('name', '')
                        col_type = col.get('type', '')
                        field_desc = table.get('field_descriptions', {}).get(col_name, '')
                        if field_desc:
                            md_parts.append(f"- `{col_name}` ({col_type}): {field_desc}\n")
                        else:
                            md_parts.append(f"- `{col_name}` ({col_type})\n")
                    md_parts.append("\n")
                
                if table.get('relationships'):
                    md_parts.append("**Relationships:**\n")
                    for rel in table.get('relationships', []):
                        md_parts.append(f"- {rel}\n")
                    md_parts.append("\n")
        
        return "".join(md_parts)
