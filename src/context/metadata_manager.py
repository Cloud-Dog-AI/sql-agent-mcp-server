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
Metadata Manager - Centralized metadata handling with caching

Responsible for loading, caching, and managing metadata from all sources
to eliminate redundant database connections and improve performance.
"""

import re
from typing import Any, Dict, Optional

from cloud_dog_logging import AppLogger, get_logger
import mysql.connector
from mysql.connector import Error


class MetadataManager:
    """
    Centralized metadata handling with caching
    """
    
    def __init__(self, db_config: Dict[str, Any], metadata_table: Optional[str] = None, logger: Optional[AppLogger] = None):
        """
        Initialize Metadata Manager
        
        Args:
            db_config: Database configuration
            metadata_table: Optional metadata table name
            logger: Optional logger instance
        """
        self.db_config = db_config
        self.metadata_table = metadata_table
        self.logger = logger or get_logger(__name__)
        
        # Cache for metadata to avoid repeated loading
        self._metadata_cache = None
        self._cache_loaded = False

    
    
    def _safe_identifier(name: str) -> str:
        value = str(name or "")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
            raise ValueError(f"Invalid table identifier: {name!r}")
        return value

    def load_metadata(self) -> Dict[str, Any]:
        """
        Load metadata from all sources and cache it
        
        Returns:
            Dictionary containing all metadata
        """
        if self._cache_loaded:
            self.logger.debug("[METADATA_MANAGER] Using cached metadata")
            return self._metadata_cache
            
        self.logger.info("[METADATA_MANAGER] Loading metadata from database...")
        
        metadata = {}
        
        # Load from metadata table if configured
        if self.metadata_table:
            table_metadata = self._load_from_metadata_table()
            if table_metadata:
                metadata.update(table_metadata)
                self.logger.info(f"[METADATA_MANAGER] Loaded {len(table_metadata)} entries from metadata table")
        
        # Cache the results
        self._metadata_cache = metadata
        self._cache_loaded = True
        
        self.logger.info(f"[METADATA_MANAGER] Total metadata loaded: {len(metadata)} entries")
        return metadata
        
    def _load_from_metadata_table(self) -> Dict[str, Any]:
        """
        Load metadata from the metadata table
        
        Returns:
            Dictionary of metadata from table
        """
        try:
            connection = mysql.connector.connect(**self.db_config)
            cursor = connection.cursor(dictionary=True)
            
            table_name = self._safe_identifier(self.metadata_table)

            # Check if table exists
            cursor.execute("SHOW TABLES LIKE %s", (table_name,))
            if not cursor.fetchone():
                self.logger.warning(f"[METADATA_MANAGER] Metadata table '{table_name}' not found")
                cursor.close()
                connection.close()
                return {}

            # Load metadata from table
            select_sql = "SELECT * FROM `{}`".format(table_name)
            cursor.execute(select_sql)
            rows = cursor.fetchall()
            
            metadata_dict = {}
            for row in rows:
                # Normalize table name and store metadata
                table_name = row.get('tablename') or row.get('table_name') or row.get('name')
                if table_name:
                    # Remove any existing metadata entry for this table
                    normalized_name = table_name.lower().strip()
                    metadata_dict[normalized_name] = row
            
            cursor.close()
            connection.close()
            
            self.logger.info(f"[METADATA_MANAGER] Loaded {len(metadata_dict)} metadata entries from table")
            return metadata_dict
            
        except Error as e:
            self.logger.error(f"[METADATA_MANAGER] Failed to load from metadata table: {e}")
            return {}
            
    def get_metadata_for_table(self, table_name: str) -> Dict[str, Any]:
        """
        Get cached metadata for a specific table
        
        Args:
            table_name: Name of the table
            
        Returns:
            Metadata dictionary for the table
        """
        if not self._cache_loaded:
            self.load_metadata()
            
        if not self._metadata_cache:
            return {}
            
        # Normalize table name for lookup
        normalized_name = table_name.lower().strip()
        
        # Try exact match first
        if normalized_name in self._metadata_cache:
            return self._metadata_cache[normalized_name]
            
        # Try partial matches
        for key, metadata in self._metadata_cache.items():
            if key == normalized_name or key.replace('_', '') == normalized_name.replace('_', ''):
                return metadata
                
        return {}
        
    def has_metadata_for_table(self, table_name: str) -> bool:
        """
        Check if metadata exists for a table
        
        Args:
            table_name: Name of the table
            
        Returns:
            True if metadata exists, False otherwise
        """
        metadata = self.get_metadata_for_table(table_name)
        return bool(metadata)
        
    def get_metadata_statistics(self) -> Dict[str, Any]:
        """
        Get statistics about metadata loading
        
        Returns:
            Dictionary with metadata statistics
        """
        if not self._cache_loaded:
            self.load_metadata()
            
        return {
            'total_entries': len(self._metadata_cache) if self._metadata_cache else 0,
            'cache_loaded': self._cache_loaded,
            'metadata_table': self.metadata_table,
            'tables_with_metadata': list(self._metadata_cache.keys()) if self._metadata_cache else []
        }
        
    def clear_cache(self):
        """Clear the metadata cache"""
        self._metadata_cache = None
        self._cache_loaded = False
        self.logger.info("[METADATA_MANAGER] Metadata cache cleared")
        
    def refresh_metadata(self) -> Dict[str, Any]:
        """
        Force refresh of metadata from database
        
        Returns:
            Fresh metadata dictionary
        """
        self.clear_cache()
        return self.load_metadata()
        
    def validate_metadata_quality(self, table_name: str, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate the quality of metadata for a table
        
        Args:
            table_name: Name of the table
            metadata: Metadata dictionary
            
        Returns:
            Validation result with quality metrics
        """
        validation_result = {
            'table_name': table_name,
            'is_valid': True,
            'issues': [],
            'quality_score': 0,
            'has_description': False,
            'description_length': 0,
            'has_useful_content': False
        }
        
        if not metadata:
            validation_result['is_valid'] = False
            validation_result['issues'].append('No metadata found')
            return validation_result
            
        # Check description
        description = metadata.get('description', '')
        if description:
            validation_result['has_description'] = True
            validation_result['description_length'] = len(description)
            
            # Check if description is useful (not generic)
            generic_patterns = [
                'table provides', 'sourced from pages', 'generated by chatgpt',
                'no description', 'table contains', 'structured data'
            ]
            
            description_lower = description.lower()
            is_generic = any(pattern in description_lower for pattern in generic_patterns)
            
            if not is_generic and len(description) > 50:
                validation_result['has_useful_content'] = True
                validation_result['quality_score'] = min(100, len(description) // 2)
            else:
                validation_result['issues'].append('Description is too generic or short')
        else:
            validation_result['issues'].append('No description found')
            
        # Overall validity
        validation_result['is_valid'] = (
            validation_result['has_description'] and 
            validation_result['has_useful_content']
        )
        
        return validation_result
