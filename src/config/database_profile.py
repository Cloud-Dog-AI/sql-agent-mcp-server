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

"""Database profile model used by config CRUD admin surfaces."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional


class DatabaseProfile:
    """Persisted database profile for admin-managed query/runtime policy."""

    def __init__(
        self,
        *,
        id: Optional[int] = None,
        name: str,
        description: Optional[str] = None,
        database_target: Optional[str] = None,
        connection_uri: Optional[str] = None,
        allowed_schemas: Optional[List[str]] = None,
        allowed_tables: Optional[List[str]] = None,
        read_only: bool = True,
        query_timeout: int = 300,
        max_result_rows: int = 1000,
        llm_model_override: Optional[str] = None,
        created_at: Optional[datetime] = None,
        updated_at: Optional[datetime] = None,
    ) -> None:
        self.id = id
        self.name = str(name or "").strip()
        self.description = description
        self.database_target = database_target
        self.connection_uri = connection_uri
        self.allowed_schemas = list(allowed_schemas or [])
        self.allowed_tables = list(allowed_tables or [])
        self.read_only = bool(read_only)
        self.query_timeout = int(query_timeout)
        self.max_result_rows = int(max_result_rows)
        self.llm_model_override = llm_model_override
        self.created_at = created_at
        self.updated_at = updated_at

    @staticmethod
    def mask_connection_uri(value: Optional[str]) -> Optional[str]:
        """Return a redacted connection string suitable for admin UI/API display."""
        if not value:
            return value
        text = str(value)
        if "@" not in text or "://" not in text:
            if len(text) <= 8:
                return "***"
            return text[:4] + "***" + text[-4:]
        scheme, rest = text.split("://", 1)
        if "@" not in rest:
            return scheme + "://" + DatabaseProfile.mask_connection_uri(rest)
        creds, suffix = rest.split("@", 1)
        user = creds.split(":", 1)[0] if creds else "user"
        return f"{scheme}://{user}:***@{suffix}"

    def to_dict(self, *, include_secrets: bool = False) -> dict:
        payload = {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "database_target": self.database_target,
            "allowed_schemas": list(self.allowed_schemas),
            "allowed_tables": list(self.allowed_tables),
            "read_only": self.read_only,
            "query_timeout": self.query_timeout,
            "max_result_rows": self.max_result_rows,
            "llm_model_override": self.llm_model_override,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "has_connection_uri": bool(self.connection_uri),
            "connection_uri_masked": self.mask_connection_uri(self.connection_uri),
        }
        if include_secrets:
            payload["connection_uri"] = self.connection_uri
        return payload
