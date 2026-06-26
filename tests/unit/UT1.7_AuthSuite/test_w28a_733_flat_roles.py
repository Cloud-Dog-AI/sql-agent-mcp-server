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

"""W28A-733-R5 flat-login/RBAC guards for SQL Agent."""

from __future__ import annotations

from src.auth import APIKeyManager, GroupManager, PasswordManager, UserDB, UserManager, bootstrap_idam_credentials
from src.auth.web_flat_roles import (
    ADMIN_ROLE,
    READ_ONLY_ROLE,
    READ_WRITE_ROLE,
    build_flat_rbac_engine,
    is_write_gated_data_path,
    normalise_flat_role,
    permissions_for_role,
    role_can_write,
)
import pytest
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-095")


def test_flat_role_catalogue_uses_shared_rbac_engine():
    engine = build_flat_rbac_engine()
    engine.assign_role_to_user("user:admin", ADMIN_ROLE)
    engine.assign_role_to_user("user:writer", READ_WRITE_ROLE)
    engine.assign_role_to_user("user:reader", READ_ONLY_ROLE)

    assert "*" in engine.get_effective_permissions("user:admin")
    assert "sql.write" in engine.get_effective_permissions("user:writer")
    assert "job.dispatch" in engine.get_effective_permissions("user:writer")
    assert "sql.write" not in engine.get_effective_permissions("user:reader")
    assert "sql.read" in engine.get_effective_permissions("user:reader")
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-095")


def test_flat_role_normalisation_and_write_capability():
    assert normalise_flat_role("admin") == ADMIN_ROLE
    assert normalise_flat_role("data_steward") == READ_WRITE_ROLE
    assert normalise_flat_role("developer") == READ_WRITE_ROLE
    assert normalise_flat_role("analyst") == READ_ONLY_ROLE
    assert normalise_flat_role("unknown") == READ_ONLY_ROLE

    assert role_can_write(ADMIN_ROLE) is True
    assert role_can_write(READ_WRITE_ROLE) is True
    assert role_can_write(READ_ONLY_ROLE) is False
    assert "sql.write" not in permissions_for_role(READ_ONLY_ROLE)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-095")


def test_read_only_write_gate_covers_thread_a_data_paths():
    for path in ("/api/query", "/webapi/query", "/mcp", "/weba2a/tasks", "/web/api/a2a/send"):
        assert is_write_gated_data_path(path) is True

    for path in ("/auth/login", "/auth/logout", "/health", "/ready"):
        assert is_write_gated_data_path(path) is False
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-095")


def test_idam_bootstrap_seeds_three_flat_login_users(tmp_path):
    db_path = tmp_path / "auth.db"
    cfg = {
        "web_server.username": "admin",
        "web_server.password": "StrongPass!733A",
        "web_server.read_write_username": "read-write",
        "web_server.read_write_password": "StrongPass!733B",
        "web_server.read_only_username": "read-only",
        "web_server.read_only_password": "StrongPass!733C",
        "api_server.api_key": "sk_test_seeded_key",
    }

    user_db = UserDB(f"sqlite3://{db_path}")
    user_manager = UserManager(user_db, PasswordManager(cfg))
    group_manager = GroupManager(user_db)
    api_key_manager = APIKeyManager(user_db)

    result = bootstrap_idam_credentials(cfg, user_manager, group_manager, api_key_manager)
    assert result["users_created"] >= 4

    admin = user_manager.verify_password("admin", "StrongPass!733A")
    read_write = user_manager.verify_password("read-write", "StrongPass!733B")
    read_only = user_manager.verify_password("read-only", "StrongPass!733C")

    assert admin is not None and admin.is_system_admin is True
    assert read_write is not None
    assert read_only is not None
    assert {group.name for group in read_write.groups} == {READ_WRITE_ROLE}
    assert {group.name for group in read_only.groups} == {READ_ONLY_ROLE}
    assert group_manager.get_group_by_name(ADMIN_ROLE) is not None
    assert group_manager.get_group_by_name(READ_WRITE_ROLE) is not None
    assert group_manager.get_group_by_name(READ_ONLY_ROLE) is not None
