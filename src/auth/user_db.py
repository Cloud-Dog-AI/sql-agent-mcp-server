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

"""User database bootstrap for auth and admin persistence."""

from __future__ import annotations

import posixpath
import time
from contextlib import AbstractContextManager
from urllib.parse import urlparse

from sqlalchemy import event, inspect as sa_inspect
from sqlalchemy.exc import OperationalError

from cloud_dog_db import SyncSessionManager, build_sync_engine
from cloud_dog_logging import get_logger

from src.auth.storage_models import AUTH_TABLES
from src.database.cloud_dog_db_compat import settings_from_db_uri
from src.utils.platform_storage import ensure_dir

logger = get_logger(__name__)


def _sqlite_target(db_uri: str) -> str:
    if db_uri.startswith("sqlite3://"):
        return db_uri[len("sqlite3://") :]
    if db_uri.startswith("sqlite://"):
        return db_uri[len("sqlite://") :]
    return db_uri


def _configure_sqlite_connection(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=30000")
    finally:
        cursor.close()


class ServiceDatabase:
    """Manage the shared service database used by auth and config CRUD."""

    SCHEMA_VERSION = 2

    def __init__(self, db_uri: str):
        self.db_uri = db_uri
        parsed = urlparse(self.db_uri)
        if parsed.scheme == "sqlite":
            if self.db_uri.startswith("sqlite:///"):
                self.db_uri = f"sqlite3://{self.db_uri[len('sqlite:///'):]}"
            else:
                self.db_uri = f"sqlite3://{self.db_uri[len('sqlite://'):]}"
            parsed = urlparse(self.db_uri)
        self.db_type = parsed.scheme or "sqlite3"

        if self.db_type == "sqlite3":
            db_path = _sqlite_target(self.db_uri)
            db_dir = posixpath.dirname(db_path)
            if db_dir:
                ensure_dir(db_dir)

        self.engine = build_sync_engine(settings_from_db_uri(self.db_uri))
        if self.db_type == "sqlite3":
            event.listen(self.engine, "connect", _configure_sqlite_connection)
        self._sessions = SyncSessionManager(self.engine)
        self._init_db()

    def _init_db(self) -> None:
        # Guard: refuse to create auth tables in a database containing analytics data
        _ANALYTICS_MARKERS = frozenset({"countries", "who_obesity", "corruption_perceptions_index"})
        try:
            existing = set(sa_inspect(self.engine).get_table_names())
            overlap = _ANALYTICS_MARKERS & existing
            if overlap:
                raise RuntimeError(
                    f"REFUSING to create auth tables: database contains analytics tables "
                    f"({overlap}). Set db.server_db_uri to a separate database."
                )
        except RuntimeError:
            raise
        except Exception:
            logger.debug("Could not inspect tables before auth init", exc_info=True)

        for attempt in range(5):
            try:
                AUTH_TABLES[0].metadata.create_all(self.engine, tables=list(AUTH_TABLES), checkfirst=True)
                break
            except OperationalError as exc:
                if "already exists" not in str(exc).lower() or attempt == 4:
                    raise
                time.sleep(0.2 * (attempt + 1))

        # W28A-876 (Gate 4b): ensure the canonical cloud_dog_idam role tables
        # exist so the PS-71 §IW3A Roles page (/api/v1/admin/roles) is backed by
        # the shared SqlAlchemyRoleStore. W28A-748 adds the resource registry and
        # RBAC binding tables used by the shared IDAM effective-grants resolver.
        try:
            from cloud_dog_idam.storage.sqlalchemy.models import (  # type: ignore[import-not-found,import-untyped]
                PermissionORM as _PermissionORM,
                RBACBindingORM as _RBACBindingORM,
                ResourceInstanceORM as _ResourceInstanceORM,
                ResourceTypeORM as _ResourceTypeORM,
                RoleORM as _RoleORM,
                RolePermissionORM as _RolePermissionORM,
            )

            _RoleORM.metadata.create_all(
                self.engine,
                checkfirst=True,
                tables=[
                    _RoleORM.__table__,
                    _PermissionORM.__table__,
                    _RolePermissionORM.__table__,
                    _ResourceTypeORM.__table__,
                    _ResourceInstanceORM.__table__,
                    _RBACBindingORM.__table__,
                ],
            )
        except Exception:
            logger.debug("Failed to create cloud_dog_idam role/resource tables", exc_info=True)

        if self.db_type == "sqlite3":
            try:
                with self.engine.begin() as conn:
                    conn.exec_driver_sql("PRAGMA journal_mode=WAL")
            except Exception:
                logger.debug("Failed to enable WAL mode for auth sqlite database", exc_info=True)
        logger.info("ServiceDatabase initialized: %s", self.db_uri)

    def session(self) -> AbstractContextManager:
        return self._sessions.session()

    def transaction(self) -> AbstractContextManager:
        return self._sessions.transaction()

    def get_connection(self):
        """Compatibility escape hatch for legacy call sites still being migrated."""
        return self.engine.raw_connection()

# Backward-compatible alias for existing imports.
UserDB = ServiceDatabase
