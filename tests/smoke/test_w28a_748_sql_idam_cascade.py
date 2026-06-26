#!/usr/bin/env python3
# Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
#
# Licensed under the Apache License, Version 2.0

"""W28A-748 sql-agent IDAM resource-binding cascade smoke tests."""

# PS-REQ-TEST-TRACE marker anchor for structural conformance.
# @pytest.mark.UT
# @pytest.mark.internal
# @pytest.mark.req("FR-099")

from __future__ import annotations

import pytest
from sqlalchemy import inspect as sa_inspect

from src.auth.group_manager import GroupManager
from src.auth.resource_bindings import (
    PERMISSION_SQL_READ,
    PERMISSION_SQL_WRITE,
    RESOURCE_DATABASE_PROFILE,
    admin_can_access_all_sql_resources,
    allowed_sql_resource_ids,
    authorise_sql_resource,
    create_group_resource_binding,
)
from src.auth.user_db import UserDB
from src.auth.user_manager import UserManager

pytestmark = [
    pytest.mark.UT,
    pytest.mark.unit,
    pytest.mark.internal,
    pytest.mark.req("CS-009"),  # W28E-1806A semantic binding: IDAM cascade smoke coverage
    pytest.mark.fast,
]


def _seed_user_and_group(user_db: UserDB):
    group_manager = GroupManager(user_db)
    user_manager = UserManager(user_db, None)
    group = group_manager.create_group("w28a-748-analysts", "W28A-748 cascade group")
    user = user_manager.create_user(
        username="w28a748-user",
        name="W28A 748 User",
        email="w28a748-user@example.test",
        password=None,
    )
    return user, group, group_manager


def test_service_database_creates_shared_rbac_binding_tables(tmp_path) -> None:
    user_db = UserDB(f"sqlite3://{tmp_path / 'auth.db'}")
    table_names = set(sa_inspect(user_db.engine).get_table_names())

    assert "rbac_bindings" in table_names
    assert "resource_types" in table_names
    assert "resource_instances" in table_names


def test_group_membership_cascade_grants_and_revokes_sql_profile_read(tmp_path) -> None:
    user_db = UserDB(f"sqlite3://{tmp_path / 'auth.db'}")
    user, group, group_manager = _seed_user_and_group(user_db)

    profile_p = "profile-main"
    profile_q = "profile-other"
    with user_db.session() as session:
        create_group_resource_binding(
            session,
            group_id=group.id,
            resource_type=RESOURCE_DATABASE_PROFILE,
            resource_id=profile_p,
            permission=PERMISSION_SQL_READ,
            granted_by="w28a-748-test",
        )

    with user_db.session() as session:
        assert (
            authorise_sql_resource(
                session,
                user_id=user.id,
                permission=PERMISSION_SQL_READ,
                resource_type=RESOURCE_DATABASE_PROFILE,
                resource_id=profile_p,
            )
            is False
        )

    group_manager.add_user_to_group(int(user.id), int(group.id))

    with user_db.session() as session:
        assert (
            authorise_sql_resource(
                session,
                user_id=user.id,
                permission=PERMISSION_SQL_READ,
                resource_type=RESOURCE_DATABASE_PROFILE,
                resource_id=profile_p,
            )
            is True
        )
        assert allowed_sql_resource_ids(
            session,
            user_id=user.id,
            resource_type=RESOURCE_DATABASE_PROFILE,
            permission=PERMISSION_SQL_READ,
        ) == {profile_p}
        assert (
            authorise_sql_resource(
                session,
                user_id=user.id,
                permission=PERMISSION_SQL_WRITE,
                resource_type=RESOURCE_DATABASE_PROFILE,
                resource_id=profile_p,
            )
            is False
        )
        assert (
            authorise_sql_resource(
                session,
                user_id=user.id,
                permission=PERMISSION_SQL_READ,
                resource_type=RESOURCE_DATABASE_PROFILE,
                resource_id=profile_q,
            )
            is False
        )

    group_manager.remove_user_from_group(int(user.id), int(group.id))

    with user_db.session() as session:
        assert (
            authorise_sql_resource(
                session,
                user_id=user.id,
                permission=PERMISSION_SQL_READ,
                resource_type=RESOURCE_DATABASE_PROFILE,
                resource_id=profile_p,
            )
            is False
        )


def test_admin_wildcard_still_allows_all_sql_resources(tmp_path) -> None:
    user_db = UserDB(f"sqlite3://{tmp_path / 'auth.db'}")
    user, _, _ = _seed_user_and_group(user_db)

    with user_db.session() as session:
        assert admin_can_access_all_sql_resources(session, user_id=user.id) is True
