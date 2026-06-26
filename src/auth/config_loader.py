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

"""Configuration Loader - Loads users and groups from environment/config"""

from cloud_dog_logging import get_logger
import re
from datetime import datetime
from typing import Dict

from .group_manager import GroupManager
from .user_manager import UserManager

logger = get_logger(__name__)


class ConfigLoader:
    """Loads users and groups from configuration"""
    
    USER_PREFIX = "CLOUD_DOG__USERS__"
    GROUP_PREFIX = "CLOUD_DOG__GROUPS__"
    
    def __init__(self, config, user_manager: UserManager, group_manager: GroupManager):
        """
        Initialize ConfigLoader
        
        Args:
            config: ConfigManager instance or dict
            user_manager: UserManager instance
            group_manager: GroupManager instance
        """
        self.config = config
        self.user_manager = user_manager
        self.group_manager = group_manager
    
    def load_from_config(self) -> Dict[str, any]:
        """
        Load users and groups from configuration
        
        Returns:
            Dict with 'users_created', 'groups_created', 'errors'
        """
        results = {
            'users_created': 0,
            'users_updated': 0,
            'groups_created': 0,
            'errors': []
        }
        
        try:
            # First, ensure default group exists
            default_group = self.group_manager.ensure_default_group()
            logger.info(f"Default group ensured: {default_group.name}")
            
            # Load groups from config
            groups = self._parse_groups()
            for group_name, group_data in groups.items():
                try:
                    existing = self.group_manager.get_group_by_name(group_name)
                    if existing:
                        logger.debug(f"Group '{group_name}' already exists")
                    else:
                        self.group_manager.create_group(
                            name=group_name,
                            description=group_data.get('description'),
                            is_default=group_data.get('is_default', False)
                        )
                        results['groups_created'] += 1
                        logger.info(f"Created group from config: {group_name}")
                except Exception as e:
                    error_msg = f"Error creating group '{group_name}': {e}"
                    logger.error(error_msg)
                    results['errors'].append(error_msg)
            
            # Load users from config
            users = self._parse_users()
            for username, user_data in users.items():
                try:
                    existing = self.user_manager.get_user_by_username(username)
                    
                    # Parse groups
                    groups_str = user_data.get('groups', 'default')
                    groups_list = [g.strip() for g in groups_str.split(',') if g.strip()]
                    group_admins_str = user_data.get('group_admins', '')
                    group_admins_list = [g.strip() for g in group_admins_str.split(',') if g.strip()] if group_admins_str else []
                    
                    # Parse valid_until
                    valid_until = None
                    if user_data.get('valid_until'):
                        try:
                            valid_until = datetime.fromisoformat(user_data['valid_until'])
                        except Exception:
                            try:
                                # Try YYYY-MM-DD format
                                valid_until = datetime.strptime(user_data['valid_until'], '%Y-%m-%d')
                            except Exception:
                                logger.warning(f"Invalid valid_until format for user '{username}': {user_data.get('valid_until')}")
                    
                    if existing:
                        # Update existing user
                        existing.name = user_data.get('name', existing.name)
                        existing.email = user_data.get('email', existing.email)
                        existing.is_system_admin = user_data.get('is_system_admin', existing.is_system_admin)
                        existing.valid_until = valid_until or existing.valid_until
                        self.user_manager.update_user(existing)
                        
                        # Update groups (remove all, re-add)
                        # TODO: Implement group update logic
                        
                        results['users_updated'] += 1
                        logger.info(f"Updated user from config: {username}")
                    else:
                        # Create new user
                        password = user_data.get('password')
                        is_system_user = user_data.get('is_system_user', False)
                        
                        if not password and not is_system_user:
                            logger.warning(f"User '{username}' has no password and is not a system user - skipping")
                            results['errors'].append(f"User '{username}' missing password")
                            continue
                        
                        self.user_manager.create_user(
                            username=username,
                            name=user_data.get('name', username),
                            email=user_data.get('email', f"{username}@example.com"),
                            password=password,
                            is_system_user=is_system_user,
                            is_system_admin=user_data.get('is_system_admin', False),
                            groups=groups_list,
                            group_admins=group_admins_list,
                            valid_until=valid_until
                        )
                        results['users_created'] += 1
                        logger.info(f"Created user from config: {username}")
                        
                except Exception as e:
                    error_msg = f"Error creating/updating user '{username}': {e}"
                    logger.error(error_msg)
                    results['errors'].append(error_msg)
            
            logger.info(f"Config loading complete: {results['users_created']} users created, "
                       f"{results['users_updated']} users updated, {results['groups_created']} groups created")
            
        except Exception as e:
            error_msg = f"Error loading configuration: {e}"
            logger.error(error_msg)
            results['errors'].append(error_msg)
        
        return results
    
    def _parse_users(self) -> Dict[str, Dict[str, any]]:
        """Parse user configuration from config"""
        users = {}
        
        # Get all config keys
        if hasattr(self.config, 'get'):
            # ConfigManager or dict-like
            all_keys = []
            if hasattr(self.config, '_config_dict'):
                all_keys = list(self.config._config_dict.keys())
            elif isinstance(self.config, dict):
                all_keys = list(self.config.keys())
            else:
                # Try to get all keys via get() with a pattern
                # This is a fallback - ConfigManager should expose keys
                logger.warning("Cannot enumerate config keys - using pattern matching")
                return users
        else:
            return users
        
        # Find all user keys
        user_pattern = re.compile(rf"^{re.escape(self.USER_PREFIX)}([^_]+)__(.+)")
        
        for key in all_keys:
            match = user_pattern.match(key)
            if match:
                username = match.group(1).lower()
                field = match.group(2).lower()
                
                if username not in users:
                    users[username] = {}
                
                # Get value
                value = self.config.get(key)
                if value is not None:
                    # Convert boolean strings
                    if isinstance(value, str):
                        if value.lower() in ('true', '1', 'yes', 'on'):
                            value = True
                        elif value.lower() in ('false', '0', 'no', 'off'):
                            value = False
                    
                    users[username][field] = value
        
        return users
    
    def _parse_groups(self) -> Dict[str, Dict[str, any]]:
        """Parse group configuration from config"""
        groups = {}
        
        # Get all config keys
        if hasattr(self.config, 'get'):
            all_keys = []
            if hasattr(self.config, '_config_dict'):
                all_keys = list(self.config._config_dict.keys())
            elif isinstance(self.config, dict):
                all_keys = list(self.config.keys())
            else:
                return groups
        else:
            return groups
        
        # Find all group keys
        group_pattern = re.compile(rf"^{re.escape(self.GROUP_PREFIX)}([^_]+)__(.+)")
        
        for key in all_keys:
            match = group_pattern.match(key)
            if match:
                group_name = match.group(1).lower()
                field = match.group(2).lower()
                
                if group_name not in groups:
                    groups[group_name] = {}
                
                # Get value
                value = self.config.get(key)
                if value is not None:
                    # Convert boolean strings
                    if isinstance(value, str):
                        if value.lower() in ('true', '1', 'yes', 'on'):
                            value = True
                        elif value.lower() in ('false', '0', 'no', 'off'):
                            value = False
                    
                    groups[group_name][field] = value
        
        return groups
