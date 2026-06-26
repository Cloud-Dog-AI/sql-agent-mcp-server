# Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""Compatibility wrappers that extend cloud_dog_idam domain models.

These wrappers bridge sql-agent-specific fields/methods onto the canonical
platform models. The bespoke ``User``, ``Group``, and ``APIKey`` classes
defined here inherit from ``cloud_dog_idam.domain.models`` and add the
sql-agent-specific fields that the ORM layer and manager code depend on.

Once the ORM (storage_models.py) is migrated in W28A-698b, several of these
extensions can be removed. The goal is ZERO bespoke *replacements* of
platform domain classes — only extensions where needed.

Related: W28A-698a (domain model replacement), PS-70 (UM2)
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, List, Optional

from cloud_dog_idam.api_keys.hashing import hash_api_key, key_matches
from cloud_dog_idam.domain.enums import UserStatus
from cloud_dog_idam.domain.models import (
    ApiKey as _PlatformApiKey,
    Group as _PlatformGroup,
    User as _PlatformUser,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _parse_datetime(dt_str: Any) -> Optional[datetime]:
    if not dt_str:
        return None
    if isinstance(dt_str, datetime):
        return dt_str
    try:
        return datetime.fromisoformat(str(dt_str).replace("Z", "+00:00"))
    except Exception:
        return None


class AgentUser:
    """sql-agent User backed by cloud_dog_idam.domain.User.

    Extends the platform model with sql-agent-specific fields:
    id (int), name, disabled, is_system_admin, valid_until, last_login,
    failed_login_attempts, locked_until, groups, group_admin_for.
    """

    __slots__ = (
        "_platform",
        "id",
        "username",
        "name",
        "email",
        "password_hash",
        "is_system_user",
        "is_system_admin",
        "disabled",
        "force_password_renewal",
        "valid_until",
        "created_at",
        "updated_at",
        "last_login",
        "failed_login_attempts",
        "locked_until",
        "groups",
        "group_admin_for",
    )

    def __init__(
        self,
        id: Optional[int] = None,
        username: str = "",
        name: str = "",
        email: str = "",
        password_hash: Optional[str] = None,
        is_system_user: bool = False,
        is_system_admin: bool = False,
        disabled: bool = False,
        force_password_renewal: bool = False,
        valid_until: Optional[datetime] = None,
        created_at: Optional[datetime] = None,
        updated_at: Optional[datetime] = None,
        last_login: Optional[datetime] = None,
        failed_login_attempts: int = 0,
        locked_until: Optional[datetime] = None,
    ):
        self.id = id
        self.username = username
        self.name = name
        self.email = email
        self.password_hash = password_hash
        self.is_system_user = is_system_user
        self.is_system_admin = is_system_admin
        self.disabled = disabled
        self.force_password_renewal = force_password_renewal
        self.valid_until = valid_until
        self.created_at = created_at or _utcnow()
        self.updated_at = updated_at or _utcnow()
        self.last_login = last_login
        self.failed_login_attempts = failed_login_attempts
        self.locked_until = locked_until
        self.groups: List[Group] = []
        self.group_admin_for: List[Group] = []

        # Backing platform model for interop
        status = UserStatus.DISABLED if disabled else UserStatus.ACTIVE
        if locked_until and datetime.now(timezone.utc) < locked_until:
            status = UserStatus.LOCKED
        self._platform = _PlatformUser(
            user_id=str(id or ""),
            username=username,
            email=email,
            display_name=name,
            status=status,
            role="admin" if is_system_admin else "user",
            is_system_user=is_system_user,
            password_hash=password_hash or "",
            force_password_change=force_password_renewal,
            created_at=self.created_at,
            updated_at=self.updated_at,
        )

    def is_valid(self) -> bool:
        if self.disabled:
            return False
        if self.valid_until and datetime.now(timezone.utc) > self.valid_until:
            return False
        if self.locked_until and datetime.now(timezone.utc) < self.locked_until:
            return False
        return True

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "username": self.username,
            "name": self.name,
            "email": self.email,
            "is_system_user": self.is_system_user,
            "is_system_admin": self.is_system_admin,
            "disabled": self.disabled,
            "force_password_renewal": self.force_password_renewal,
            "valid_until": self.valid_until.isoformat() if self.valid_until else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "last_login": self.last_login.isoformat() if self.last_login else None,
            "failed_login_attempts": self.failed_login_attempts,
            "locked_until": self.locked_until.isoformat() if self.locked_until else None,
            "groups": [g.name for g in self.groups],
            "group_admin_for": [g.name for g in self.group_admin_for],
        }

    @classmethod
    def from_dict(cls, data: dict) -> AgentUser:
        return cls(
            id=data.get("id"),
            username=data.get("username", ""),
            name=data.get("name", ""),
            email=data.get("email", ""),
            password_hash=data.get("password_hash"),
            is_system_user=bool(data.get("is_system_user", False)),
            is_system_admin=bool(data.get("is_system_admin", False)),
            disabled=bool(data.get("disabled", False)),
            force_password_renewal=bool(data.get("force_password_renewal", False)),
            valid_until=_parse_datetime(data.get("valid_until")),
            created_at=_parse_datetime(data.get("created_at")),
            updated_at=_parse_datetime(data.get("updated_at")),
            last_login=_parse_datetime(data.get("last_login")),
            failed_login_attempts=int(data.get("failed_login_attempts", 0)),
            locked_until=_parse_datetime(data.get("locked_until")),
        )


class AgentGroup:
    """sql-agent Group backed by cloud_dog_idam.domain.Group."""

    __slots__ = ("_platform", "id", "name", "description", "is_default", "created_at", "members", "admins")

    def __init__(
        self,
        id: Optional[int] = None,
        name: str = "",
        description: Optional[str] = None,
        is_default: bool = False,
        created_at: Optional[datetime] = None,
    ):
        self.id = id
        self.name = name
        self.description = description
        self.is_default = is_default
        self.created_at = created_at
        self.members: List[User] = []
        self.admins: List[User] = []
        self._platform = _PlatformGroup(
            group_id=str(id or ""),
            name=name,
            description=description or "",
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "is_default": self.is_default,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "member_count": len(self.members),
            "admin_count": len(self.admins),
        }

    @classmethod
    def from_dict(cls, data: dict) -> Group:
        return cls(
            id=data.get("id"),
            name=data.get("name", ""),
            description=data.get("description"),
            is_default=bool(data.get("is_default", False)),
            created_at=_parse_datetime(data.get("created_at")),
        )


class AgentApiKey:
    """sql-agent APIKey backed by cloud_dog_idam.domain.ApiKey."""

    PREFIX = "sk_live_"
    KEY_LENGTH = 64

    __slots__ = (
        "_platform",
        "id",
        "user_id",
        "key_hash",
        "key_prefix",
        "name",
        "disabled",
        "created_at",
        "last_used_at",
        "expires_at",
        "plain_key",
        "groups",
    )

    def __init__(
        self,
        id: Optional[int] = None,
        user_id: int = 0,
        key_hash: Optional[str] = None,
        key_prefix: Optional[str] = None,
        name: Optional[str] = None,
        disabled: bool = False,
        created_at: Optional[datetime] = None,
        last_used_at: Optional[datetime] = None,
        expires_at: Optional[datetime] = None,
        plain_key: Optional[str] = None,
    ):
        self.id = id
        self.user_id = user_id
        self.key_hash = key_hash
        self.key_prefix = key_prefix
        self.name = name
        self.disabled = disabled
        self.created_at = created_at
        self.last_used_at = last_used_at
        self.expires_at = expires_at
        self.plain_key = plain_key
        self.groups: List[Group] = []
        self._platform = _PlatformApiKey(
            api_key_id=str(id or ""),
            owner_user_id=str(user_id),
            key_prefix=key_prefix or "sk_",
            key_hash=key_hash or "",
            status="revoked" if disabled else "active",
            expires_at=expires_at,
        )

    @classmethod
    def generate(cls, user_id: int, name: Optional[str] = None) -> APIKey:
        random_part = secrets.token_urlsafe(cls.KEY_LENGTH)[:cls.KEY_LENGTH]
        plain_key = f"{cls.PREFIX}{random_part}"
        hashed = hash_api_key(plain_key)
        prefix = plain_key[:10]
        return cls(
            user_id=user_id,
            key_hash=hashed,
            key_prefix=prefix,
            name=name,
            created_at=_utcnow(),
            plain_key=plain_key,
        )

    @classmethod
    def hash_key(cls, plain_key: str) -> str:
        return hash_api_key(plain_key)

    @classmethod
    def verify_key(cls, plain_key: str, key_hash: str) -> bool:
        return key_matches(plain_key, key_hash)

    def is_valid(self) -> bool:
        if self.disabled:
            return False
        if self.expires_at:
            expires_at = self.expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > expires_at:
                return False
        return True

    def to_dict(self, include_plain: bool = False) -> dict:
        result: dict[str, Any] = {
            "id": self.id,
            "user_id": self.user_id,
            "key_prefix": self.key_prefix,
            "name": self.name,
            "disabled": self.disabled,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_used_at": self.last_used_at.isoformat() if self.last_used_at else None,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "groups": [g.name for g in self.groups],
        }
        if include_plain and self.plain_key:
            result["key"] = self.plain_key
        elif self.key_prefix:
            result["key_display"] = f"{self.key_prefix}...{self.key_prefix[-4:]}"
        return result

    @classmethod
    def from_dict(cls, data: dict) -> APIKey:
        return cls(
            id=data.get("id"),
            user_id=int(data.get("user_id", 0)),
            key_hash=data.get("key_hash"),
            key_prefix=data.get("key_prefix"),
            name=data.get("name"),
            disabled=bool(data.get("disabled", False)),
            created_at=_parse_datetime(data.get("created_at")),
            last_used_at=_parse_datetime(data.get("last_used_at")),
            expires_at=_parse_datetime(data.get("expires_at")),
        )
