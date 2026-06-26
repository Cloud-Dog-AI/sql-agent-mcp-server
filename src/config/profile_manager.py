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

"""Profile persistence for config CRUD admin operations."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import select

from cloud_dog_logging import get_logger

from src.auth.storage_models import DBProfileRecord, encode_json_list, to_profile_model

from .database_profile import DatabaseProfile

logger = get_logger(__name__)


class ProfileManager:
    """CRUD manager for database access profiles."""

    def __init__(self, user_db) -> None:
        self.user_db = user_db

    def create_profile(self, payload: Dict[str, Any]) -> DatabaseProfile:
        name = str(payload.get("name") or "").strip()
        if not name:
            raise ValueError("name is required")
        with self.user_db.session() as session:
            record = DBProfileRecord(
                name=name,
                description=payload.get("description"),
                database_target=payload.get("database_target"),
                connection_uri=payload.get("connection_uri"),
                allowed_schemas=encode_json_list(payload.get("allowed_schemas")),
                allowed_tables=encode_json_list(payload.get("allowed_tables")),
                read_only=bool(payload.get("read_only", True)),
                query_timeout=int(payload.get("query_timeout") or 300),
                max_result_rows=int(payload.get("max_result_rows") or 1000),
                llm_model_override=payload.get("llm_model_override"),
                created_at=datetime.now(),
                updated_at=datetime.now(),
            )
            session.add(record)
            session.flush()
            profile_id = int(record.id)
        return self.get_profile(profile_id)

    def get_profile_by_name(self, name: str) -> Optional[DatabaseProfile]:
        with self.user_db.session() as session:
            record = session.scalars(select(DBProfileRecord).where(DBProfileRecord.name == name)).first()
            return to_profile_model(record) if record is not None else None

    def list_profiles(self) -> List[DatabaseProfile]:
        with self.user_db.session() as session:
            return [to_profile_model(record) for record in session.scalars(select(DBProfileRecord).order_by(DBProfileRecord.name)).all()]

    def get_profile(self, profile_id: int) -> Optional[DatabaseProfile]:
        with self.user_db.session() as session:
            record = session.get(DBProfileRecord, int(profile_id))
            return to_profile_model(record) if record is not None else None

    def update_profile(self, profile_id: int, payload: Dict[str, Any]) -> Optional[DatabaseProfile]:
        existing = self.get_profile(profile_id)
        if existing is None:
            return None

        merged = existing.to_dict(include_secrets=True)
        merged.update({k: v for k, v in payload.items() if v is not None})
        if "connection_uri" in payload and not str(payload.get("connection_uri") or "").strip():
            merged["connection_uri"] = existing.connection_uri

        with self.user_db.session() as session:
            record = session.get(DBProfileRecord, int(profile_id))
            if record is None:
                return None
            record.name = str(merged.get("name") or "").strip()
            record.description = merged.get("description")
            record.database_target = merged.get("database_target")
            record.connection_uri = merged.get("connection_uri")
            record.allowed_schemas = encode_json_list(merged.get("allowed_schemas"))
            record.allowed_tables = encode_json_list(merged.get("allowed_tables"))
            record.read_only = bool(merged.get("read_only", True))
            record.query_timeout = int(merged.get("query_timeout") or 300)
            record.max_result_rows = int(merged.get("max_result_rows") or 1000)
            record.llm_model_override = merged.get("llm_model_override")
            record.updated_at = datetime.now()
        return self.get_profile(profile_id)

    def delete_profile(self, profile_id: int) -> bool:
        with self.user_db.session() as session:
            record = session.get(DBProfileRecord, int(profile_id))
            if record is None:
                return False
            session.delete(record)
        return True
