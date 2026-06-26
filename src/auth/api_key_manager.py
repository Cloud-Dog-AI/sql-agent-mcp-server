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

"""API Key Manager - Handles API key database operations"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import ceil
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from cloud_dog_idam.api_keys.hashing import hash_api_key, key_matches
from cloud_dog_idam.api_keys.manager import APIKeyManager as PlatformAPIKeyManager
from cloud_dog_idam.domain.models import ApiKey as PlatformApiKey
from cloud_dog_logging import Actor, Target, get_audit_logger, get_logger

from .api_key import APIKey
from .idam_audit import emit_idam_event
from .storage_models import APIKeyGroupRecord, APIKeyRecord, GroupRecord, to_api_key_model, to_group_model

logger = get_logger(__name__)
audit_logger = get_audit_logger()


# Covers: FR-30
# Covers: FR-31
# Covers: FR-32
class APIKeyManager:
    """Manages API key database operations"""

    def __init__(self, user_db):
        self.user_db = user_db
        self._platform_manager = PlatformAPIKeyManager(
            default_prefix=APIKey.PREFIX,
            overlap_seconds=0,
        )

    @staticmethod
    def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    @staticmethod
    def _as_storage_time(value: Optional[datetime]) -> Optional[datetime]:
        if value is None:
            return None
        value_utc = APIKeyManager._as_utc(value)
        if value_utc is None:
            return None
        return value_utc.replace(tzinfo=None)

    def _generate_platform_key(
        self,
        user_id: int,
        *,
        name: Optional[str],
        expires_at: Optional[datetime],
    ) -> APIKey:
        ttl_days = None
        expires_utc = self._as_utc(expires_at)
        if expires_utc is not None:
            delta = expires_utc - datetime.now(timezone.utc)
            if delta.total_seconds() > 0:
                ttl_days = max(1, ceil(delta.total_seconds() / 86400))

        plain_key, metadata = self._platform_manager.generate(
            str(user_id),
            ttl_days=ttl_days,
            key_prefix=APIKey.PREFIX,
        )
        api_key = APIKey(
            user_id=int(user_id),
            key_hash=hash_api_key(plain_key),
            key_prefix=plain_key[:10],
            name=name,
            created_at=self._as_storage_time(metadata.created_at) or datetime.now(),
            expires_at=self._as_storage_time(expires_at),
            plain_key=plain_key,
        )
        return api_key

    def _to_platform_api_key(self, api_key: APIKey) -> PlatformApiKey:
        return PlatformApiKey(
            api_key_id=str(api_key.id or ""),
            owner_user_id=str(api_key.user_id),
            key_prefix=str(api_key.key_prefix or APIKey.PREFIX),
            key_hash=str(api_key.key_hash or ""),
            status="revoked" if bool(api_key.disabled) else "active",
            expires_at=self._as_utc(api_key.expires_at),
        )
    
    def create_api_key(
        self,
        user_id: int,
        name: Optional[str] = None,
        groups: Optional[List[str]] = None,
        expires_at: Optional[datetime] = None
    ) -> APIKey:
        """
        Create a new API key
        
        Args:
            user_id: User ID that will own this key
            name: Optional user-friendly name
            groups: List of group names to assign to key
            expires_at: Optional expiration date
            
        Returns:
            APIKey instance with plain_key set
        """
        api_key = self._generate_platform_key(
            int(user_id),
            name=name,
            expires_at=expires_at,
        )
        
        try:
            with self.user_db.session() as session:
                record = APIKeyRecord(
                    user_id=int(user_id),
                    key_hash=str(api_key.key_hash),
                    key_prefix=str(api_key.key_prefix),
                    name=name,
                    expires_at=api_key.expires_at,
                    created_at=datetime.now(),
                )
                session.add(record)
                session.flush()
                api_key.id = int(record.id)
                for group_name in groups or []:
                    group = session.scalar(select(GroupRecord).where(GroupRecord.name == str(group_name)))
                    if group is None:
                        continue
                    session.add(APIKeyGroupRecord(api_key_id=int(record.id), group_id=int(group.id)))
                    api_key.groups.append(to_group_model(group))
            emit_idam_event(action="api_key.created", target=str(api_key.key_prefix), details={"user_id": user_id, "api_key_id": api_key.id})
            return api_key
        except Exception as e:
            logger.error(
                "api_key_creation_failed",
                extra={
                    "user_id": user_id,
                    "api_key_name": name,
                    "group_names": list(groups or []),
                    "error": str(e),
                },
            )
            try:
                audit_logger.log_security(
                    actor=Actor(type="service", id="api_key_manager"),
                    action="api_key_create",
                    target=Target(type="api_key", id=str(user_id)),
                    outcome="error",
                    user_id=user_id,
                    api_key_name=name,
                    group_names=list(groups or []),
                    error=str(e),
                )
            except Exception:
                logger.debug("Audit emission failed for api_key_creation_failed", exc_info=True)
            raise
    
    def get_api_key_by_hash(self, key_hash: str) -> Optional[APIKey]:
        """Get API key by hash"""
        with self.user_db.session() as session:
            record = session.scalar(select(APIKeyRecord).where(APIKeyRecord.key_hash == key_hash))
            if record is None:
                return None
            return self._record_to_api_key(session, record)
    
    def verify_api_key(self, plain_key: str) -> Optional[APIKey]:
        """
        Verify and get API key from plain text key
        
        Args:
            plain_key: Plain text API key
            
        Returns:
            APIKey if valid, None otherwise
        """
        # Hash the key
        key_hash = hash_api_key(plain_key)
        
        # Look up key
        api_key = self.get_api_key_by_hash(key_hash)
        if not api_key:
            return None
        
        # Verify it matches
        if not key_matches(plain_key, api_key.key_hash):
            return None
        
        # Check if valid
        if not api_key.is_valid():
            return None
        
        # Update last used
        self._update_last_used(api_key.id)

        return api_key

    def validate(self, raw_key: str) -> Optional[PlatformApiKey]:
        """cloud_dog_idam AuthContextMiddleware-compatible durable validator."""
        api_key = self.verify_api_key(raw_key)
        if api_key is None:
            return None
        return self._to_platform_api_key(api_key)

    def ensure_api_key(
        self,
        user_id: int,
        plain_key: str,
        *,
        name: Optional[str] = None,
        groups: Optional[List[str]] = None,
    ) -> str:
        """
        Upsert a specific plaintext API key into auth storage.

        Returns:
            "created", "updated", or "unchanged"
        """
        key_hash = hash_api_key(plain_key)
        key_prefix = plain_key[:10]
        existing = self.get_api_key_by_hash(key_hash)
        if existing:
            changed = False
            if int(existing.user_id) != int(user_id):
                self._reassign_api_key_owner(int(existing.id), int(user_id))
                changed = True
            if name and existing.name != name:
                self._update_api_key_name(int(existing.id), name)
                changed = True
            if groups:
                self._sync_groups(int(existing.id), groups)
                changed = True
            return "updated" if changed else "unchanged"

        try:
            with self.user_db.session() as session:
                record = APIKeyRecord(
                    user_id=int(user_id),
                    key_hash=key_hash,
                    key_prefix=key_prefix,
                    name=name,
                    disabled=False,
                    created_at=datetime.now(),
                )
                session.add(record)
                session.flush()
                api_key_id = int(record.id)
        except IntegrityError:
            existing = self.get_api_key_by_hash(key_hash)
            if not existing:
                raise
            changed = False
            if int(existing.user_id) != int(user_id):
                self._reassign_api_key_owner(int(existing.id), int(user_id))
                changed = True
            if name and existing.name != name:
                self._update_api_key_name(int(existing.id), name)
                changed = True
            if groups:
                self._sync_groups(int(existing.id), groups)
                changed = True
            return "updated" if changed else "unchanged"

        if groups:
            self._sync_groups(int(api_key_id), groups)
        return "created"

    def _record_to_api_key(self, session, record: APIKeyRecord) -> APIKey:
        rows = session.execute(
            select(GroupRecord)
            .join(APIKeyGroupRecord, GroupRecord.id == APIKeyGroupRecord.group_id)
            .where(APIKeyGroupRecord.api_key_id == int(record.id))
            .order_by(GroupRecord.name)
        ).scalars().all()
        return to_api_key_model(record, groups=[to_group_model(group) for group in rows])
    
    def _update_last_used(self, api_key_id: int):
        """Update last used timestamp"""
        with self.user_db.session() as session:
            record = session.get(APIKeyRecord, int(api_key_id))
            if record is None:
                return
            record.last_used_at = datetime.now()

    def _reassign_api_key_owner(self, api_key_id: int, user_id: int) -> None:
        with self.user_db.session() as session:
            record = session.get(APIKeyRecord, int(api_key_id))
            if record is not None:
                record.user_id = int(user_id)

    def _update_api_key_name(self, api_key_id: int, name: str) -> None:
        with self.user_db.session() as session:
            record = session.get(APIKeyRecord, int(api_key_id))
            if record is not None:
                record.name = name

    def _sync_groups(self, api_key_id: int, groups: List[str]) -> None:
        from .group_manager import GroupManager

        group_manager = GroupManager(self.user_db)
        self._clear_groups(api_key_id)
        for group_name in groups:
            group = group_manager.get_group_by_name(str(group_name))
            if group:
                self.assign_group_to_key(api_key_id, int(group.id))

    def _clear_groups(self, api_key_id: int) -> None:
        with self.user_db.session() as session:
            rows = session.scalars(select(APIKeyGroupRecord).where(APIKeyGroupRecord.api_key_id == int(api_key_id))).all()
            for row in rows:
                session.delete(row)

    def get_api_key_by_id(self, api_key_id: int) -> Optional[APIKey]:
        """Get API key by ID."""
        with self.user_db.session() as session:
            record = session.get(APIKeyRecord, int(api_key_id))
            if record is None:
                return None
            return self._record_to_api_key(session, record)

    def list_api_keys(self, include_disabled: bool = True) -> List[APIKey]:
        """List all API keys."""
        with self.user_db.session() as session:
            stmt = select(APIKeyRecord).order_by(APIKeyRecord.created_at.desc())
            if not include_disabled:
                stmt = stmt.where(APIKeyRecord.disabled.is_(False))
            return [self._record_to_api_key(session, record) for record in session.scalars(stmt).all()]

    def update_api_key(
        self,
        api_key_id: int,
        *,
        name: Optional[str] = None,
        disabled: Optional[bool] = None,
        expires_at: Optional[datetime] = None,
        groups: Optional[List[str]] = None,
    ) -> Optional[APIKey]:
        """Update API key metadata."""
        existing = self.get_api_key_by_id(api_key_id)
        if existing is None:
            return None
        next_name = existing.name if name is None else name
        next_disabled = existing.disabled if disabled is None else bool(disabled)
        next_expires_at = existing.expires_at if expires_at is None else expires_at
        with self.user_db.session() as session:
            record = session.get(APIKeyRecord, int(api_key_id))
            if record is None:
                return None
            record.name = next_name
            record.disabled = next_disabled
            record.expires_at = next_expires_at

        if groups is not None:
            self._sync_groups(int(api_key_id), list(groups))
        return self.get_api_key_by_id(api_key_id)

    def rotate_api_key(
        self,
        api_key_id: int,
        *,
        name: Optional[str] = None,
        expires_at: Optional[datetime] = None,
    ) -> Optional[APIKey]:
        """Rotate an API key using cloud_dog_idam key lifecycle semantics."""
        existing = self.get_api_key_by_id(api_key_id)
        if existing is None:
            return None
        groups = [str(group.name) for group in existing.groups]
        rotated = self.create_api_key(
            int(existing.user_id),
            name=name if name is not None else existing.name,
            groups=groups,
            expires_at=expires_at if expires_at is not None else existing.expires_at,
        )
        self.revoke_api_key(int(api_key_id))
        emit_idam_event(
            action="api_key.rotated",
            target=str(existing.key_prefix),
            details={"old_api_key_id": api_key_id, "new_api_key_id": rotated.id},
        )
        return rotated

    def revoke_api_key(self, api_key_id: int) -> bool:
        """Revoke a key while retaining the durable lifecycle record."""
        with self.user_db.session() as session:
            record = session.get(APIKeyRecord, int(api_key_id))
            if record is None:
                return False
            record.disabled = True
            key_prefix = str(record.key_prefix)
        emit_idam_event(action="api_key.revoked", target=key_prefix, details={"api_key_id": api_key_id})
        return True

    def expire_api_key(self, api_key_id: int, *, expires_at: Optional[datetime] = None) -> Optional[APIKey]:
        """Force expiry for lifecycle validation evidence."""
        expiry = expires_at or (datetime.now(timezone.utc) - timedelta(seconds=1))
        return self.update_api_key(int(api_key_id), expires_at=self._as_storage_time(expiry))

    def get_user_api_keys(self, user_id: int) -> List[APIKey]:
        """Get all API keys for a user"""
        with self.user_db.session() as session:
            stmt = select(APIKeyRecord).where(APIKeyRecord.user_id == int(user_id)).order_by(APIKeyRecord.created_at.desc())
            return [self._record_to_api_key(session, record) for record in session.scalars(stmt).all()]
    
    def assign_group_to_key(self, api_key_id: int, group_id: int) -> bool:
        """Assign group to API key"""
        try:
            with self.user_db.session() as session:
                link = session.get(APIKeyGroupRecord, {"api_key_id": int(api_key_id), "group_id": int(group_id)})
                if link is None:
                    session.add(APIKeyGroupRecord(api_key_id=int(api_key_id), group_id=int(group_id)))
        except IntegrityError:
            return True
        return True
    
    def remove_group_from_key(self, api_key_id: int, group_id: int) -> bool:
        """Remove group from API key"""
        with self.user_db.session() as session:
            link = session.get(APIKeyGroupRecord, {"api_key_id": int(api_key_id), "group_id": int(group_id)})
            if link is None:
                return False
            session.delete(link)
        return True
    
    def disable_api_key(self, api_key_id: int) -> bool:
        """Disable API key"""
        with self.user_db.session() as session:
            record = session.get(APIKeyRecord, int(api_key_id))
            if record is None:
                return False
            record.disabled = True
        return True
    
    def enable_api_key(self, api_key_id: int) -> bool:
        """Enable API key"""
        with self.user_db.session() as session:
            record = session.get(APIKeyRecord, int(api_key_id))
            if record is None:
                return False
            record.disabled = False
        return True
    
    def delete_api_key(self, api_key_id: int) -> bool:
        """Delete API key"""
        with self.user_db.session() as session:
            record = session.get(APIKeyRecord, int(api_key_id))
            if record is None:
                return False
            key_prefix = str(record.key_prefix)
            session.delete(record)
        emit_idam_event(action="api_key.revoked", target=key_prefix, details={"api_key_id": api_key_id})
        return True
