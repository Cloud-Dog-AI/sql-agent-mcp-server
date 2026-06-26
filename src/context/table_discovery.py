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
Table Discovery - Handle table discovery and filtering with clear responsibility

Responsible for discovering database tables and applying proper filtering
to ensure only data tables are processed (excludes metadata tables).
"""

from typing import Any, Dict, List, Optional

from cloud_dog_logging import AppLogger, get_logger
import mysql.connector
from mysql.connector import Error


class TableDiscovery:
    """
    Handle table discovery and filtering with clear responsibility
    """
    
    def __init__(self, db_config: Dict[str, Any], logger: Optional[AppLogger] = None):
        """
        Initialize Table Discovery
        
        Args:
            db_config: Database configuration (host, user, password, database)
            logger: Optional logger instance
        """
        self.db_config = db_config
        self.logger = logger or get_logger(__name__)
        
        # Define tables that should be excluded from processing
        self.excluded_tables = {
            'metadata',  # Metadata table should never be processed as data
            'schema_info', 'information_schema', 'mysql', 'performance_schema',
            'sys', 'test_tables'
        }
        
    def get_all_tables(self) -> List[str]:
        """
        Get all tables from database
        
        Returns:
            List of all table names in the database
        """
        try:
            connection = mysql.connector.connect(**self.db_config)
            cursor = connection.cursor()
            
            cursor.execute("SHOW TABLES")
            all_tables = [table[0] for table in cursor.fetchall()]
            
            cursor.close()
            connection.close()
            
            self.logger.debug(f"[TABLE_DISCOVERY] Found {len(all_tables)} total tables in database")
            return all_tables
            
        except Error as e:
            self.logger.error(f"[TABLE_DISCOVERY] Failed to get tables: {e}")
            return []
            
    def get_data_tables(self) -> List[str]:
        """
        Get only data tables (excludes metadata and system tables)
        
        Returns:
            List of data table names (should be 48)
        """
        all_tables = self.get_all_tables()
        
        # Filter out excluded tables
        data_tables = []
        for table in all_tables:
            if not self.is_metadata_table(table):
                data_tables.append(table)
                
        self.logger.info(f"[TABLE_DISCOVERY] Found {len(data_tables)} data tables (excluded {len(all_tables) - len(data_tables)} system/metadata tables)")
        
        # Verify we have the expected count
        if len(data_tables) != 48:
            self.logger.warning(f"[TABLE_DISCOVERY] Expected 48 data tables, found {len(data_tables)}. Tables: {data_tables}")
        
        return data_tables
        
    def is_metadata_table(self, table_name: str) -> bool:
        """
        Check if table is a metadata or system table that should be excluded
        
        Args:
            table_name: Name of the table to check
            
        Returns:
            True if table should be excluded, False if it's a data table
        """
        # Check against excluded list
        if table_name.lower() in self.excluded_tables:
            return True
            
        # Check for common system table patterns
        system_patterns = [
            'information_schema', 'mysql', 'performance_schema', 
            'sys', 'schema', 'metadata'
        ]
        
        table_lower = table_name.lower()
        for pattern in system_patterns:
            if pattern in table_lower:
                return True
                
        return False
        
    def validate_table_list(self, tables: List[str]) -> Dict[str, Any]:
        """
        Validate table list and provide diagnostics
        
        Args:
            tables: List of table names to validate
            
        Returns:
            Dictionary with validation results
        """
        validation_result = {
            'total_tables': len(tables),
            'expected_count': 48,
            'is_correct_count': len(tables) == 48,
            'excluded_found': [],
            'duplicates': [],
            'valid_tables': []
        }
        
        # Check for duplicates
        seen = set()
        duplicates = []
        for table in tables:
            if table in seen:
                duplicates.append(table)
            else:
                seen.add(table)
        validation_result['duplicates'] = duplicates
        
        # Check for excluded tables in the list
        for table in tables:
            if self.is_metadata_table(table):
                validation_result['excluded_found'].append(table)
            else:
                validation_result['valid_tables'].append(table)
        
        return validation_result
        
    def get_table_statistics(self) -> Dict[str, Any]:
        """
        Get statistics about table discovery
        
        Returns:
            Dictionary with table statistics
        """
        all_tables = self.get_all_tables()
        data_tables = self.get_data_tables()
        excluded_count = len(all_tables) - len(data_tables)
        
        return {
            'total_tables': len(all_tables),
            'data_tables': len(data_tables),
            'excluded_tables': excluded_count,
            'expected_data_tables': 48,
            'is_correct': len(data_tables) == 48,
            'all_table_names': all_tables,
            'data_table_names': data_tables
        }
