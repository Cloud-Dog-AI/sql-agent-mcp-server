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

"""Group Manager - Handles group database operations"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy import select

from cloud_dog_logging import get_logger

from .group import Group
from .idam_audit import emit_idam_event
from .storage_models import AuthUserRecord, GroupRecord, UserGroupRecord, to_group_model
from .user import User

logger = get_logger(__name__)


class GroupManager:
    """Manages group database operations"""

    def __init__(self, user_db):
        self.user_db = user_db
    
    def create_group(self, name: str, description: Optional[str] = None, is_default: bool = False) -> Group:
        """Create a new group"""
        with self.user_db.session() as session:
            record = GroupRecord(
                name=name,
                description=description,
                is_default=bool(is_default),
                created_at=datetime.now(),
            )
            session.add(record)
            session.flush()
            group_id = int(record.id)
        emit_idam_event(action="group.created", target=name, details={"group_id": group_id})
        return self.get_group_by_id(group_id)

    def get_group_by_id(self, group_id: int) -> Optional[Group]:
        """Get group by ID"""
        with self.user_db.session() as session:
            record = session.get(GroupRecord, int(group_id))
            return to_group_model(record) if record is not None else None
    
    def get_group_by_name(self, name: str) -> Optional[Group]:
        """Get group by name"""
        with self.user_db.session() as session:
            record = session.scalar(select(GroupRecord).where(GroupRecord.name == name))
            return to_group_model(record) if record is not None else None
    
    def get_default_group(self) -> Optional[Group]:
        """Get the default group"""
        with self.user_db.session() as session:
            record = session.scalar(select(GroupRecord).where(GroupRecord.is_default.is_(True)).limit(1))
            return to_group_model(record) if record is not None else None
    
    def list_groups(self) -> List[Group]:
        """List all groups"""
        with self.user_db.session() as session:
            return [to_group_model(record) for record in session.scalars(select(GroupRecord).order_by(GroupRecord.name)).all()]

    def update_group(
        self,
        group_id: int,
        *,
        name: Optional[str] = None,
        description: Optional[str] = None,
        is_default: Optional[bool] = None,
    ) -> Optional[Group]:
        """Update group metadata and return the refreshed record."""
        group = self.get_group_by_id(group_id)
        if group is None:
            return None

        next_name = str(name if name is not None else group.name).strip()
        if not next_name:
            raise ValueError("Group name cannot be empty")
        next_description = description if description is not None else group.description
        next_is_default = bool(group.is_default if is_default is None else is_default)

        with self.user_db.session() as session:
            record = session.get(GroupRecord, int(group_id))
            if record is None:
                return None
            record.name = next_name
            record.description = next_description
            record.is_default = next_is_default
        return self.get_group_by_id(group_id)

    def sync_group_members(self, group_id: int, user_ids: List[int], admin_user_ids: Optional[List[int]] = None) -> None:
        """Replace group membership/admin flags with the provided user lists."""
        desired = {int(user_id) for user_id in (user_ids or [])}
        admin_desired = {int(user_id) for user_id in (admin_user_ids or [])}
        current_members, current_admins = self.get_group_members(group_id)
        current_member_ids = {int(user.id) for user in current_members if user.id is not None}
        current_admin_ids = {int(user.id) for user in current_admins if user.id is not None}

        for user_id in sorted(current_member_ids - desired):
            self.remove_user_from_group(int(user_id), int(group_id))

        for user_id in sorted(desired):
            is_admin = int(user_id) in admin_desired
            if user_id not in current_member_ids or is_admin != (user_id in current_admin_ids):
                self.add_user_to_group(int(user_id), int(group_id), is_admin=is_admin)

    def add_user_to_group(self, user_id: int, group_id: int, is_admin: bool = False) -> bool:
        """Add user to group"""
        with self.user_db.session() as session:
            link = session.get(UserGroupRecord, {"user_id": int(user_id), "group_id": int(group_id)})
            if link is None:
                session.add(UserGroupRecord(user_id=int(user_id), group_id=int(group_id), is_admin=bool(is_admin)))
            else:
                link.is_admin = bool(is_admin)
        emit_idam_event(action="group.member_added", target=str(group_id), details={"user_id": user_id})
        return True

    def remove_user_from_group(self, user_id: int, group_id: int) -> bool:
        """Remove user from group"""
        with self.user_db.session() as session:
            link = session.get(UserGroupRecord, {"user_id": int(user_id), "group_id": int(group_id)})
            if link is None:
                return False
            session.delete(link)
        emit_idam_event(action="group.member_removed", target=str(group_id), details={"user_id": user_id})
        return True
    
    def get_user_groups(self, user_id: int) -> Tuple[List[Group], List[Group]]:
        """
        Get user's groups
        
        Returns:
            Tuple of (all_groups, admin_groups)
        """
        with self.user_db.session() as session:
            rows = session.execute(
                select(GroupRecord, UserGroupRecord.is_admin)
                .join(UserGroupRecord, GroupRecord.id == UserGroupRecord.group_id)
                .where(UserGroupRecord.user_id == int(user_id))
                .order_by(GroupRecord.name)
            ).all()
            all_groups = []
            admin_groups = []
            for record, is_admin in rows:
                group = to_group_model(record)
                all_groups.append(group)
                if is_admin:
                    admin_groups.append(group)
            return all_groups, admin_groups
    
    def get_group_members(self, group_id: int) -> Tuple[List[User], List[User]]:
        """
        Get group members
        
        Returns:
            Tuple of (all_members, admin_members)
        """
        from .user_manager import UserManager

        user_manager = UserManager(self.user_db, None)
        with self.user_db.session() as session:
            rows = session.execute(
                select(AuthUserRecord, UserGroupRecord.is_admin)
                .join(UserGroupRecord, AuthUserRecord.id == UserGroupRecord.user_id)
                .where(UserGroupRecord.group_id == int(group_id))
                .order_by(AuthUserRecord.username)
            ).all()
            all_members = []
            admin_members = []
            for record, is_admin in rows:
                user = user_manager._record_to_user(session, record)
                all_members.append(user)
                if is_admin:
                    admin_members.append(user)
            return all_members, admin_members
    
    def ensure_default_group(self) -> Group:
        """Ensure default group exists, create if not"""
        default_group = self.get_default_group()
        if default_group:
            return default_group
        
        # Create default group
        return self.create_group("default", "Default group for all users", is_default=True)
    
    def delete_group(self, group_id: int) -> bool:
        """Delete group (cannot delete default group)"""
        group = self.get_group_by_id(group_id)
        if group and group.is_default:
            raise ValueError("Cannot delete default group")
        
        with self.user_db.session() as session:
            record = session.get(GroupRecord, int(group_id))
            if record is None:
                return False
            group_name = str(record.name)
            session.delete(record)
        emit_idam_event(action="group.deleted", target=group_name, details={"group_id": group_id})
        return True
