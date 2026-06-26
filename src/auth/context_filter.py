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

"""Context Filter - Filters database context based on user groups"""

from cloud_dog_logging import get_logger
from typing import Any, Dict, List, Optional

from .api_key import APIKey
from .user import User

logger = get_logger(__name__)


class ContextFilter:
    """Filters database context based on user/API key group membership"""
    
    def __init__(self, user: Optional[User] = None, api_key: Optional[APIKey] = None):
        """
        Initialize ContextFilter
        
        Args:
            user: User object (if authenticated as user)
            api_key: APIKey object (if authenticated via API key)
        """
        self.user = user
        self.api_key = api_key
        
        # Get user groups
        if user:
            self.groups = [g.name for g in user.groups]
            self.is_system_admin = user.is_system_admin
        elif api_key:
            self.groups = [g.name for g in api_key.groups]
            self.is_system_admin = False
        else:
            self.groups = []
            self.is_system_admin = False
    
    def filter_context(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Filter context to only include tables accessible by user groups
        
        Args:
            context: Full database context
            
        Returns:
            Filtered context
        """
        # System admin gets full access
        if self.is_system_admin:
            return context
        
        # If no groups, return empty context (no access)
        if not self.groups:
            logger.warning("User/API key has no groups - returning empty context")
            return {
                'table_count': 0,
                'tables': [],
                'database': context.get('database', {})
            }
        
        # Filter tables based on groups
        # For now, we'll filter by table name patterns or metadata
        # In the future, tables can be assigned to groups via metadata
        filtered_tables = []
        tables = context.get('tables', [])
        
        if isinstance(tables, list):
            for table in tables:
                table_name = table.get('name', '')
                # For now, all tables are accessible if user has any group
                # In Phase 4, we'll add table-to-group mapping
                # For now, we'll allow access to all tables if user has groups
                filtered_tables.append(table)
        elif isinstance(tables, dict):
            # Old format - convert to list
            for table_name, table_data in tables.items():
                if isinstance(table_data, dict):
                    table_data['name'] = table_name
                    filtered_tables.append(table_data)
        
        return {
            'table_count': len(filtered_tables),
            'tables': filtered_tables,
            'database': context.get('database', {}),
            'metadata': context.get('metadata', {}),
            'filtered_by_groups': self.groups
        }
    
    def can_access_table(self, table_name: str) -> bool:
        """
        Check if user can access a specific table
        
        Args:
            table_name: Table name to check
            
        Returns:
            True if user can access table
        """
        # System admin can access all tables
        if self.is_system_admin:
            return True
        
        # For now, if user has any group, they can access all tables
        # In Phase 4, we'll add table-to-group mapping
        return len(self.groups) > 0
    
    def get_accessible_table_names(self, all_tables: List[str]) -> List[str]:
        """
        Get list of table names accessible by user
        
        Args:
            all_tables: List of all table names
            
        Returns:
            List of accessible table names
        """
        if self.is_system_admin:
            return all_tables
        
        # For now, return all tables if user has groups
        # In Phase 4, we'll filter based on table-to-group mapping
        if self.groups:
            return all_tables
        
        return []
