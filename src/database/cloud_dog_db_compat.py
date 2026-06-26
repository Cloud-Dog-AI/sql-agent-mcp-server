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

"""Compatibility helpers for migrating SQL-agent DB access to ``cloud_dog_db``."""

from __future__ import annotations

from urllib.parse import unquote, urlparse

from cloud_dog_db.config.models import DatabaseSettings


def _extract_sqlite_target(raw_uri: str, scheme: str) -> str:
    triple = f"{scheme}:///"
    double = f"{scheme}://"
    if raw_uri.startswith(triple):
        remainder = raw_uri[len(triple) :]
        if not remainder:
            return ""
        if remainder == ":memory:" or remainder.startswith(("./", "../")):
            return remainder
        return remainder if remainder.startswith("/") else f"/{remainder}"
    if raw_uri.startswith(double):
        return raw_uri[len(double) :]
    return raw_uri


def settings_from_db_uri(db_uri: str) -> DatabaseSettings:
    """Translate the project's legacy DB URI formats into ``cloud_dog_db`` settings."""

    raw_uri = str(db_uri or "").strip()
    if not raw_uri:
        raise ValueError("Database URI must not be empty")

    if raw_uri.startswith("sqlite3://"):
        sqlite_target = _extract_sqlite_target(raw_uri, "sqlite3")
        return DatabaseSettings.model_validate(
            {
                "dialect": "sqlite",
                "database": sqlite_target or ":memory:",
            }
        )

    if raw_uri.startswith("sqlite://"):
        sqlite_target = _extract_sqlite_target(raw_uri, "sqlite")
        return DatabaseSettings.model_validate(
            {
                "dialect": "sqlite",
                "database": sqlite_target or ":memory:",
            }
        )

    if "://" not in raw_uri:
        return DatabaseSettings.model_validate(
            {
                "dialect": "sqlite",
                "database": raw_uri,
            }
        )

    parsed = urlparse(raw_uri)
    scheme = (parsed.scheme or "").lower()

    dialect_map = {
        "mysql": "mysql",
        "mariadb": "mysql",
        "postgres": "postgresql",
        "postgresql": "postgresql",
    }
    dialect = dialect_map.get(scheme)
    if not dialect:
        return DatabaseSettings.model_validate({"url": raw_uri})

    database = parsed.path.lstrip("/")
    settings_data = {
        "dialect": dialect,
        "host": parsed.hostname,
        "port": parsed.port,
        "username": unquote(parsed.username or ""),
        "password": unquote(parsed.password or ""),
        "database": database,
        "query": dict(),
    }

    # PostgreSQL test hosts in this repo have a lower client ceiling than the
    # MariaDB estate. Keep the default engine pool intentionally small so the
    # managed API/Web/MCP/A2A stack can coexist during system/integration runs.
    if dialect == "postgresql":
        settings_data["pool_size"] = 2
        settings_data["max_overflow"] = 0

    return DatabaseSettings.model_validate(settings_data)
