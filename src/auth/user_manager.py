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

"""User Manager - Handles user database operations"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy import select

from cloud_dog_logging import get_logger

from .idam_audit import emit_idam_event
from .password_manager import PasswordManager
from .storage_models import AuthUserRecord, GroupRecord, PasswordHistoryRecord, UserGroupRecord, to_group_model, to_user_model
from .user import User

logger = get_logger(__name__)


# Covers: FR-28
# Covers: FR-29
# Covers: FR-33
class UserManager:
    """Manages user database operations"""

    def __init__(self, user_db, password_manager: PasswordManager | None):
        self.user_db = user_db
        self.password_manager = password_manager
    
    def create_user(
        self,
        username: str,
        name: str,
        email: str,
        password: Optional[str] = None,
        is_system_user: bool = False,
        is_system_admin: bool = False,
        groups: Optional[List[str]] = None,
        group_admins: Optional[List[str]] = None,
        valid_until: Optional[datetime] = None,
        enforce_password_policy: bool = True,
    ) -> User:
        """
        Create a new user
        
        Args:
            username: Unique username
            name: Display name
            email: Email address
            password: Plain text password (None for system users)
            is_system_user: True if system user
            is_system_admin: True if system admin
            groups: List of group names to add user to
            group_admins: List of group names where user is admin
            valid_until: Account expiration date
            
        Returns:
            Created User instance
        """
        password_hash = None
        if password and not is_system_user:
            if self.password_manager is None:
                raise RuntimeError("Password manager is required for password-based users")
            if enforce_password_policy:
                is_valid, errors = self.password_manager.validate_password_strength(password)
                if not is_valid:
                    raise ValueError(f"Password does not meet requirements: {', '.join(errors)}")
            password_hash = self.password_manager.hash_password(password)

        group_admins_set = {str(name) for name in (group_admins or [])}
        with self.user_db.session() as session:
            record = AuthUserRecord(
                username=username,
                name=name,
                email=email,
                password_hash=password_hash,
                is_system_user=is_system_user,
                is_system_admin=is_system_admin,
                valid_until=valid_until,
                created_at=datetime.now(),
                updated_at=datetime.now(),
            )
            session.add(record)
            session.flush()
            user_id = int(record.id)

            for group_name in groups or []:
                group = session.scalar(select(GroupRecord).where(GroupRecord.name == str(group_name)))
                if group is None:
                    continue
                link = session.get(UserGroupRecord, {"user_id": user_id, "group_id": int(group.id)})
                if link is None:
                    session.add(
                        UserGroupRecord(
                            user_id=user_id,
                            group_id=int(group.id),
                            is_admin=str(group_name) in group_admins_set,
                        )
                    )
                else:
                    link.is_admin = str(group_name) in group_admins_set

        created = self.get_user_by_id(user_id)
        emit_idam_event(action="user.created", target=username, details={"user_id": user_id})
        return created

    def get_user_by_id(self, user_id: int) -> Optional[User]:
        """Get user by ID"""
        with self.user_db.session() as session:
            record = session.get(AuthUserRecord, int(user_id))
            if record is None:
                return None
            return self._record_to_user(session, record)
    
    def get_user_by_username(self, username: str) -> Optional[User]:
        """Get user by username"""
        with self.user_db.session() as session:
            record = session.scalar(select(AuthUserRecord).where(AuthUserRecord.username == username))
            if record is None:
                return None
            return self._record_to_user(session, record)
    
    def get_user_by_email(self, email: str) -> Optional[User]:
        """Get user by email"""
        with self.user_db.session() as session:
            record = session.scalar(select(AuthUserRecord).where(AuthUserRecord.email == email))
            if record is None:
                return None
            return self._record_to_user(session, record)
    
    def authenticate_local_user(self, username: str, password: str) -> Optional[User]:
        """
        Verify user password
        
        Args:
            username: Username
            password: Plain text password
            
        Returns:
            User if password is correct, None otherwise
        """
        user = self.get_user_by_username(username)
        if not user:
            return None
        
        if user.is_system_user:
            return None  # System users don't have passwords
        
        if not user.password_hash:
            return None
        
        if self.password_manager is None:
            return None

        if not self.password_manager.password_matches(password, user.password_hash):
            # Increment failed login attempts
            self._increment_failed_attempts(user.id)
            return None
        
        # Reset failed attempts on successful login
        self._reset_failed_attempts(user.id)
        
        # Update last login
        self._update_last_login(user.id)
        
        return user

    def verify_password(self, username: str, password: str) -> Optional[User]:
        """Backward-compatible alias for the local-user authentication path."""
        return self.authenticate_local_user(username, password)
    
    def _record_to_user(self, session, record: AuthUserRecord) -> User:
        rows = session.execute(
            select(GroupRecord, UserGroupRecord.is_admin)
            .join(UserGroupRecord, GroupRecord.id == UserGroupRecord.group_id)
            .where(UserGroupRecord.user_id == int(record.id))
            .order_by(GroupRecord.name)
        ).all()
        groups = []
        admin_groups = []
        for group_record, is_admin in rows:
            group = to_group_model(group_record)
            groups.append(group)
            if is_admin:
                admin_groups.append(group)
        return to_user_model(record, groups=groups, admin_groups=admin_groups)
    
    def _increment_failed_attempts(self, user_id: int):
        """Increment failed login attempts"""
        with self.user_db.session() as session:
            record = session.get(AuthUserRecord, int(user_id))
            if record is None:
                return
            attempts = int(record.failed_login_attempts or 0) + 1
            record.failed_login_attempts = attempts
            record.locked_until = datetime.now().replace(microsecond=0) + timedelta(minutes=30) if attempts >= 5 else None
            record.updated_at = datetime.now()
    
    def _reset_failed_attempts(self, user_id: int):
        """Reset failed login attempts"""
        with self.user_db.session() as session:
            record = session.get(AuthUserRecord, int(user_id))
            if record is None:
                return
            record.failed_login_attempts = 0
            record.locked_until = None
            record.updated_at = datetime.now()
    
    def _update_last_login(self, user_id: int):
        """Update last login timestamp"""
        with self.user_db.session() as session:
            record = session.get(AuthUserRecord, int(user_id))
            if record is None:
                return
            now = datetime.now()
            record.last_login = now
            record.updated_at = now
    
    def list_users(self, include_disabled: bool = False) -> List[User]:
        """List all users"""
        with self.user_db.session() as session:
            stmt = select(AuthUserRecord).order_by(AuthUserRecord.username)
            if not include_disabled:
                stmt = stmt.where(AuthUserRecord.disabled.is_(False))
            return [self._record_to_user(session, record) for record in session.scalars(stmt).all()]
    
    def update_user(self, user: User) -> User:
        """Update user"""
        with self.user_db.session() as session:
            record = session.get(AuthUserRecord, int(user.id))
            if record is None:
                raise ValueError(f"User not found: {user.id}")
            record.name = user.name
            record.email = user.email
            record.is_system_admin = bool(user.is_system_admin)
            record.disabled = bool(user.disabled)
            record.force_password_renewal = bool(user.force_password_renewal)
            record.valid_until = user.valid_until
            record.updated_at = datetime.now()
        emit_idam_event(action="user.updated", target=str(user.username), details={"user_id": user.id})
        return self.get_user_by_id(int(user.id))

    def change_password(
        self,
        user_id: int,
        new_password: str,
        old_password: Optional[str] = None,
        *,
        enforce_password_policy: bool = True,
    ) -> bool:
        """
        Change user password
        
        Args:
            user_id: User ID
            new_password: New password
            old_password: Old password (required for self-service, optional for admin)
            
        Returns:
            True if successful
        """
        user = self.get_user_by_id(user_id)
        if not user:
            return False
        
        if self.password_manager is None:
            raise RuntimeError("Password manager is required for password changes")

        # Verify old password if provided
        if old_password and user.password_hash:
            if not self.password_manager.password_matches(old_password, user.password_hash):
                return False
        
        # Validate new password strength
        if enforce_password_policy:
            is_valid, errors = self.password_manager.validate_password_strength(new_password)
            if not is_valid:
                raise ValueError(f"Password does not meet requirements: {', '.join(errors)}")
        
        # Check password history
        password_history = self._get_password_history(user_id)
        if not self.password_manager.check_password_history(new_password, password_history):
            raise ValueError("Password was recently used - please choose a different password")
        
        # Hash new password
        new_hash = self.password_manager.hash_password(new_password)
        
        # Update password
        with self.user_db.session() as session:
            record = session.get(AuthUserRecord, int(user_id))
            if record is None:
                return False
            if user.password_hash:
                session.add(
                    PasswordHistoryRecord(
                        user_id=int(user_id),
                        password_hash=user.password_hash,
                        created_at=datetime.now(),
                    )
                )
            record.password_hash = new_hash
            record.force_password_renewal = False
            record.updated_at = datetime.now()
        return True
    
    def _get_password_history(self, user_id: int) -> List[str]:
        """Get password history for user"""
        with self.user_db.session() as session:
            stmt = (
                select(PasswordHistoryRecord.password_hash)
                .where(PasswordHistoryRecord.user_id == int(user_id))
                .order_by(PasswordHistoryRecord.created_at.desc())
            )
            return [value for value in session.scalars(stmt).all() if value]
    
    def disable_user(self, user_id: int) -> bool:
        """Disable user account"""
        with self.user_db.session() as session:
            record = session.get(AuthUserRecord, int(user_id))
            if record is None:
                return False
            record.disabled = True
            record.updated_at = datetime.now()
            username = str(record.username)
        emit_idam_event(action="user.disabled", target=username, details={"user_id": user_id})
        return True

    def enable_user(self, user_id: int) -> bool:
        """Enable user account"""
        with self.user_db.session() as session:
            record = session.get(AuthUserRecord, int(user_id))
            if record is None:
                return False
            record.disabled = False
            record.updated_at = datetime.now()
        return True
    
    def delete_user(self, user_id: int) -> bool:
        """Delete user account"""
        with self.user_db.session() as session:
            record = session.get(AuthUserRecord, int(user_id))
            if record is None:
                return False
            username = str(record.username)
            session.delete(record)
        emit_idam_event(action="user.deleted", target=username, details={"user_id": user_id})
        return True
