"""ORM models for sql-agent auth and admin profile persistence."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Iterable

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from cloud_dog_db import PlatformBase

from src.auth.api_key import APIKey
from src.auth.group import Group
from src.auth.user import User
from src.config.database_profile import DatabaseProfile


def _now() -> datetime:
    return datetime.now()


class AuthUserRecord(PlatformBase):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_system_user: Mapped[bool] = mapped_column(Boolean, default=False)
    is_system_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)
    force_password_renewal: Mapped[bool] = mapped_column(Boolean, default=False)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    last_login: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    failed_login_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class GroupRecord(PlatformBase):
    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class UserGroupRecord(PlatformBase):
    __tablename__ = "user_groups"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)


class APIKeyRecord(PlatformBase):
    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    key_hash: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    key_prefix: Mapped[str] = mapped_column(String(10), nullable=False)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class APIKeyGroupRecord(PlatformBase):
    __tablename__ = "api_key_groups"

    api_key_id: Mapped[int] = mapped_column(ForeignKey("api_keys.id", ondelete="CASCADE"), primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True)


class PasswordHistoryRecord(PlatformBase):
    __tablename__ = "password_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class AccessLogRecord(PlatformBase):
    __tablename__ = "access_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    api_key_id: Mapped[int | None] = mapped_column(ForeignKey("api_keys.id", ondelete="SET NULL"), nullable=True, index=True)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    access_type: Mapped[str] = mapped_column(String(50), nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    endpoint: Mapped[str | None] = mapped_column(String(255), nullable=True)
    method: Mapped[str | None] = mapped_column(String(10), nullable=True)
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now, index=True)


class DBProfileRecord(PlatformBase):
    __tablename__ = "db_profiles"
    __table_args__ = (UniqueConstraint("name", name="uq_db_profiles_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    database_target: Mapped[str | None] = mapped_column(String(255), nullable=True)
    connection_uri: Mapped[str | None] = mapped_column(Text, nullable=True)
    allowed_schemas: Mapped[str | None] = mapped_column(Text, nullable=True)
    allowed_tables: Mapped[str | None] = mapped_column(Text, nullable=True)
    read_only: Mapped[bool] = mapped_column(Boolean, default=True)
    query_timeout: Mapped[int] = mapped_column(Integer, default=300)
    max_result_rows: Mapped[int] = mapped_column(Integer, default=1000)
    llm_model_override: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class APIKeyProfileRecord(PlatformBase):
    """Junction table binding API keys to authorized database profiles."""
    __tablename__ = "api_key_profiles"

    api_key_id: Mapped[int] = mapped_column(ForeignKey("api_keys.id", ondelete="CASCADE"), primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("db_profiles.id", ondelete="CASCADE"), primary_key=True)


AUTH_TABLES = (
    AuthUserRecord.__table__,
    GroupRecord.__table__,
    UserGroupRecord.__table__,
    APIKeyRecord.__table__,
    APIKeyGroupRecord.__table__,
    PasswordHistoryRecord.__table__,
    AccessLogRecord.__table__,
    DBProfileRecord.__table__,
    APIKeyProfileRecord.__table__,
)


def encode_json_list(values: Iterable[object] | None) -> str:
    return json.dumps([str(item) for item in (values or []) if str(item or "").strip()])


def decode_json_list(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        decoded = json.loads(value)
    except Exception:
        return []
    if not isinstance(decoded, list):
        return []
    return [str(item) for item in decoded if str(item or "").strip()]


def to_group_model(record: GroupRecord) -> Group:
    return Group(
        id=record.id,
        name=record.name,
        description=record.description,
        is_default=bool(record.is_default),
        created_at=record.created_at,
    )


def to_user_model(
    record: AuthUserRecord,
    *,
    groups: Iterable[Group] = (),
    admin_groups: Iterable[Group] = (),
) -> User:
    user = User(
        id=record.id,
        username=record.username,
        name=record.name,
        email=record.email,
        password_hash=record.password_hash,
        is_system_user=bool(record.is_system_user),
        is_system_admin=bool(record.is_system_admin),
        disabled=bool(record.disabled),
        force_password_renewal=bool(record.force_password_renewal),
        valid_until=record.valid_until,
        created_at=record.created_at,
        updated_at=record.updated_at,
        last_login=record.last_login,
        failed_login_attempts=int(record.failed_login_attempts or 0),
        locked_until=record.locked_until,
    )
    user.groups = list(groups)
    user.group_admin_for = list(admin_groups)
    return user


def to_api_key_model(record: APIKeyRecord, *, groups: Iterable[Group] = ()) -> APIKey:
    api_key = APIKey(
        id=record.id,
        user_id=int(record.user_id),
        key_hash=record.key_hash,
        key_prefix=record.key_prefix,
        name=record.name,
        disabled=bool(record.disabled),
        created_at=record.created_at,
        last_used_at=record.last_used_at,
        expires_at=record.expires_at,
    )
    api_key.groups = list(groups)
    return api_key


def to_profile_model(record: DBProfileRecord) -> DatabaseProfile:
    return DatabaseProfile(
        id=record.id,
        name=record.name,
        description=record.description,
        database_target=record.database_target,
        connection_uri=record.connection_uri,
        allowed_schemas=decode_json_list(record.allowed_schemas),
        allowed_tables=decode_json_list(record.allowed_tables),
        read_only=bool(record.read_only),
        query_timeout=int(record.query_timeout or 300),
        max_result_rows=int(record.max_result_rows or 1000),
        llm_model_override=record.llm_model_override,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )
