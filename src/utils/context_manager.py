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
Context file management with rotation and backup system
"""

import os
from datetime import datetime, timedelta
from typing import List, Optional

from cloud_dog_logging import AppLogger, get_logger
from src.utils.platform_storage import copy_path, delete_path, ensure_dir, exists, list_dir, resolve_path


class ContextManager:
    """Manages context file rotation and backups with N-day retention"""
    
    def __init__(self, cache_folder: str, retention_days: int = 7, logger: Optional[AppLogger] = None):
        """
        Initialize context manager
        
        Args:
            cache_folder: Folder where context files are stored
            retention_days: Number of days to retain backup files
            logger: Logger instance
        """
        self.cache_folder = ensure_dir(str(cache_folder))
        self.retention_days = retention_days
        self.logger = logger or get_logger(__name__)
        self.backup_dir = self.cache_folder
        # CRITICAL: ContextStore is the only allowed IO boundary for context data
        from src.context.context_store import ContextStore
        self._store = ContextStore(cache_dir=self.cache_folder, logger=self.logger)
        
    def get_context_path(self) -> str:
        """Get path to current context file"""
        return self._store.paths.context_json
    
    def save_context(self, context_data: dict) -> bool:
        """
        Save context with automatic backup rotation
        
        Args:
            context_data: Context dictionary to save
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Save new context (ONLY via ContextStore)
            self._store.save_context_to_disk(context_data, incremental=False, also_checkpoint=False)
            # Create a checkpoint backup from in-memory data (no disk reads)
            self._store.save_context_to_disk(context_data, incremental=True, stage="rotation_backup", also_checkpoint=True)
            
            # Clean up old backups
            self._cleanup_old_backups()
            
            context_path = self.get_context_path()
            self.logger.info(f"Context saved: {context_path}")
            return True
            
        except Exception as e:
            self.logger.error(f"Error saving context: {e}")
            return False
    
    def load_context(self) -> Optional[dict]:
        """
        Load current context file
        
        Returns:
            Context dictionary or None if not found
        """
        try:
            return self._store.get_context()
                
        except Exception as e:
            self.logger.error(f"Error loading context: {e}")
            return None
    
    def _cleanup_old_backups(self) -> None:
        """Remove backup files older than retention period"""
        try:
            cutoff_time = datetime.now() - timedelta(days=self.retention_days)
            
            for backup_file in list_dir(self.backup_dir):
                if not backup_file.rsplit("/", 1)[-1].startswith("context_") or not backup_file.endswith(".json"):
                    continue
                file_time = datetime.fromtimestamp(os.stat(resolve_path(backup_file)).st_mtime)
                if file_time < cutoff_time:
                    delete_path(backup_file, missing_ok=True)
                    self.logger.debug(f"Deleted old backup: {backup_file}")
                    
        except Exception as e:
            self.logger.warning(f"Error cleaning up old backups: {e}")
    
    def get_backup_history(self) -> List[dict]:
        """
        Get list of available backups
        
        Returns:
            List of backup file info (name, size, timestamp)
        """
        backups = []
        try:
            for backup_file in sorted(
                (
                    path for path in list_dir(self.backup_dir)
                    if path.rsplit("/", 1)[-1].startswith("context_") and path.endswith(".json")
                ),
                reverse=True,
            ):
                file_stat = os.stat(resolve_path(backup_file))
                backups.append({
                    'filename': backup_file.rsplit("/", 1)[-1],
                    'size': file_stat.st_size,
                    'created': datetime.fromtimestamp(file_stat.st_mtime).isoformat(),
                    'path': str(backup_file)
                })
        except Exception as e:
            self.logger.error(f"Error getting backup history: {e}")
        
        return backups
    
    def restore_backup(self, backup_name: str) -> bool:
        """
        Restore a context from backup
        
        Args:
            backup_name: Filename of backup to restore
            
        Returns:
            True if successful
        """
        try:
            backup_path = resolve_path(backup_name, base=self.backup_dir)
            if not exists(backup_path):
                self.logger.error(f"Backup not found: {backup_name}")
                return False
            
            context_path = self.get_context_path()
            copy_path(backup_path, context_path, overwrite=True)
            self.logger.info(f"Restored context from backup: {backup_name}")
            return True
            
        except Exception as e:
            self.logger.error(f"Error restoring backup: {e}")
            return False
