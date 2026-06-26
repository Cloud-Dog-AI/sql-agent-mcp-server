#!/usr/bin/env python3

from __future__ import annotations

from unittest.mock import patch

from src.auth import APIKeyManager, GroupManager, PasswordManager, UserDB, UserManager, bootstrap_idam_credentials
import pytest
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_idam_bootstrap_seeds_admin_and_system_api_key(tmp_path):
    db_path = tmp_path / "auth.db"
    cfg = {
        "web_server.username": "admin",
        "web_server.password": "StrongPass!234A",
        "api_server.api_key": "sk_test_seeded_key",
    }

    user_db = UserDB(f"sqlite3://{db_path}")
    user_manager = UserManager(user_db, PasswordManager(cfg))
    group_manager = GroupManager(user_db)
    api_key_manager = APIKeyManager(user_db)

    result = bootstrap_idam_credentials(cfg, user_manager, group_manager, api_key_manager)

    assert result["users_created"] >= 2

    admin = user_manager.verify_password("admin", "StrongPass!234A")
    assert admin is not None
    assert admin.is_system_admin is True

    system_key = api_key_manager.verify_api_key("sk_test_seeded_key")
    assert system_key is not None
    assert any(group.name == "default" for group in system_key.groups)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_idam_bootstrap_reuses_existing_admin_without_login_side_effects(tmp_path):
    db_path = tmp_path / "auth.db"
    cfg = {
        "web_server.username": "admin",
        "web_server.password": "StrongPass!234A",
        "api_server.api_key": "sk_test_seeded_key",
    }

    user_db = UserDB(f"sqlite3://{db_path}")
    user_manager = UserManager(user_db, PasswordManager(cfg))
    group_manager = GroupManager(user_db)
    api_key_manager = APIKeyManager(user_db)

    bootstrap_idam_credentials(cfg, user_manager, group_manager, api_key_manager)
    admin_before = user_manager.get_user_by_username("admin")
    assert admin_before is not None
    assert admin_before.last_login is None
    assert admin_before.failed_login_attempts == 0

    with patch.object(user_manager, "verify_password", side_effect=AssertionError("bootstrap should not use login verifier")):
        result = bootstrap_idam_credentials(cfg, user_manager, group_manager, api_key_manager)

    admin_after = user_manager.get_user_by_username("admin")
    assert admin_after is not None
    assert admin_after.last_login is None
    assert admin_after.failed_login_attempts == 0
    assert result["users_updated"] == 0
