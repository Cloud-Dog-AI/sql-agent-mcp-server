#!/usr/bin/env python3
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

"""Unit coverage for config CRUD profile persistence."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

from src.config.profile_manager import ProfileManager

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.fast]


_USER_DB_PATH = Path(__file__).resolve().parents[3] / "src" / "auth" / "user_db.py"
_USER_DB_SPEC = spec_from_file_location("sql_agent_user_db", _USER_DB_PATH)
assert _USER_DB_SPEC and _USER_DB_SPEC.loader
_USER_DB_MODULE = module_from_spec(_USER_DB_SPEC)
_USER_DB_SPEC.loader.exec_module(_USER_DB_MODULE)
UserDB = _USER_DB_MODULE.UserDB


def _manager(tmp_path: Path) -> ProfileManager:
    db_path = tmp_path / "profiles.db"
    return ProfileManager(UserDB(f"sqlite3://{db_path}"))
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_profile_manager_create_list_update_delete_roundtrip(tmp_path: Path):
    manager = _manager(tmp_path)

    created = manager.create_profile(
        {
            "name": "analytics",
            "description": "Analytics warehouse",
            "database_target": "warehouse",
            "connection_uri": "postgresql://<user>:<redacted>@db.example/warehouse",
            "allowed_schemas": ["public", "analytics"],
            "allowed_tables": ["countries", "facts"],
            "read_only": True,
            "query_timeout": 123,
            "max_result_rows": 456,
            "llm_model_override": "qwen3:14b",
        }
    )

    assert created.id
    assert created.name == "analytics"
    assert created.allowed_schemas == ["public", "analytics"]
    assert created.to_dict()["connection_uri_masked"].startswith("postgresql://<user>:<redacted>@")

    listed = manager.list_profiles()
    assert len(listed) == 1
    assert listed[0].name == "analytics"

    updated = manager.update_profile(
        int(created.id),
        {
            "description": "Analytics warehouse updated",
            "allowed_tables": ["countries"],
            "max_result_rows": 999,
            "connection_uri": "",
        },
    )
    assert updated is not None
    assert updated.description == "Analytics warehouse updated"
    assert updated.allowed_tables == ["countries"]
    assert updated.max_result_rows == 999
    assert updated.connection_uri == "postgresql://<user>:<redacted>@db.example/warehouse"

    fetched = manager.get_profile(int(created.id))
    assert fetched is not None
    assert fetched.name == "analytics"

    assert manager.delete_profile(int(created.id)) is True
    assert manager.get_profile(int(created.id)) is None
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_profile_manager_requires_name(tmp_path: Path):
    manager = _manager(tmp_path)
    with pytest.raises(ValueError):
        manager.create_profile({"description": "missing name"})
