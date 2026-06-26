# Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
#
# Licensed under the Apache License, Version 2.0

"""SQL Agent adapter for shared IDAM resource bindings.

This module is the sql-agent side of the W28A-741 effective-grants wiring. It
keeps the service-local identity tables intact while using the shared
``cloud_dog_idam`` RBACBinding resolver for group -> SQL resource grants.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable
from uuid import uuid4

from sqlalchemy import select

from cloud_dog_idam.rbac.grants import allowed_resource_ids, authorise
from cloud_dog_idam.rbac.membership import MembershipResolver
from cloud_dog_idam.storage.sqlalchemy.models import RBACBindingORM
from cloud_dog_idam.storage.sqlalchemy.repositories import RBACBindingRepository

from src.auth.storage_models import UserGroupRecord
from src.auth.web_flat_roles import ADMIN_ROLE, FLAT_ROLE_PERMISSIONS


PROJECT = "sql-agent"
RESOURCE_DATABASE_PROFILE = "database_profile"
RESOURCE_CONTEXT = "context"
RESOURCE_JOB = "job"

PERMISSION_SQL_READ = "sql.read"
PERMISSION_SQL_WRITE = "sql.write"
PERMISSION_CONTEXT_READ = "context.read"
PERMISSION_JOB_DISPATCH = "job.dispatch"

SQL_AGENT_RESOURCE_TYPES: dict[str, tuple[str, ...]] = {
    RESOURCE_DATABASE_PROFILE: (PERMISSION_SQL_READ, PERMISSION_SQL_WRITE),
    RESOURCE_CONTEXT: (PERMISSION_CONTEXT_READ,),
    RESOURCE_JOB: (PERMISSION_JOB_DISPATCH,),
}


@dataclass(slots=True)
class SqlAgentMembershipResolver(MembershipResolver):
    """Resolve group ids from sql-agent's local ``user_groups`` table."""

    session: object

    def groups_of(self, user_id: str) -> set[str]:
        rows = self.session.scalars(
            select(UserGroupRecord.group_id).where(UserGroupRecord.user_id == int(user_id))
        )
        return {str(group_id) for group_id in rows}


def _role_overlay(extra_roles: dict[str, Iterable[str]] | None = None) -> dict[str, set[str]]:
    roles = {name: set(perms) for name, perms in FLAT_ROLE_PERMISSIONS.items()}
    if extra_roles:
        for name, perms in extra_roles.items():
            roles[str(name)] = {str(perm) for perm in perms}
    return roles


def build_sql_resource_rbac_engine(
    role_names: Iterable[str] = (),
    *,
    principal_id: str,
    extra_roles: dict[str, Iterable[str]] | None = None,
):
    """Return a shared RBACEngine assigned with this principal's service roles."""
    from cloud_dog_idam import RBACEngine

    try:
        engine = RBACEngine(role_overlay=_role_overlay(extra_roles))
    except TypeError:
        engine = RBACEngine(role_permissions=_role_overlay(extra_roles))
    for role_name in role_names:
        engine.assign_role_to_user(principal_id, str(role_name))
    return engine


def create_group_resource_binding(
    session,
    *,
    group_id: int | str,
    resource_type: str,
    resource_id: int | str,
    permission: str,
    granted_by: str = "system",
) -> RBACBindingORM:
    """Create a group-scoped RBACBinding row in the service database."""
    binding = RBACBindingORM(
        binding_id=f"sqlrb-{uuid4().hex}",
        subject_type="group",
        subject_id=str(group_id),
        project=PROJECT,
        resource_type=str(resource_type),
        resource_id=str(resource_id),
        permission=str(permission),
        granted_by=str(granted_by),
    )
    session.add(binding)
    session.commit()
    return binding


def delete_binding(session, binding_id: str) -> bool:
    """Delete a binding row by id."""
    binding = session.get(RBACBindingORM, binding_id)
    if binding is None:
        return False
    session.delete(binding)
    session.commit()
    return True


def authorise_sql_resource(
    session,
    *,
    user_id: int | str,
    permission: str,
    resource_type: str,
    resource_id: int | str,
    role_names: Iterable[str] = (),
    extra_roles: dict[str, Iterable[str]] | None = None,
) -> bool:
    """Authorise a user against a SQL resource using shared IDAM bindings."""
    principal_id = str(user_id)
    engine = build_sql_resource_rbac_engine(
        role_names,
        principal_id=principal_id,
        extra_roles=extra_roles,
    )
    return authorise(
        principal_id,
        permission=str(permission),
        resource_type=str(resource_type),
        resource_id=str(resource_id),
        engine=engine,
        binding_repo=RBACBindingRepository(session),
        membership=SqlAgentMembershipResolver(session),
    )


def allowed_sql_resource_ids(
    session,
    *,
    user_id: int | str,
    resource_type: str,
    permission: str,
    role_names: Iterable[str] = (),
    extra_roles: dict[str, Iterable[str]] | None = None,
) -> set[str]:
    """Return SQL resource ids visible to a user for list filtering."""
    principal_id = str(user_id)
    engine = build_sql_resource_rbac_engine(
        role_names,
        principal_id=principal_id,
        extra_roles=extra_roles,
    )
    return allowed_resource_ids(
        principal_id,
        str(resource_type),
        str(permission),
        engine=engine,
        binding_repo=RBACBindingRepository(session),
        membership=SqlAgentMembershipResolver(session),
    )


def admin_can_access_all_sql_resources(
    session,
    *,
    user_id: int | str,
    resource_type: str = RESOURCE_DATABASE_PROFILE,
    permission: str = PERMISSION_SQL_READ,
) -> bool:
    """Return True when the shared admin wildcard grants all SQL resources."""
    return "*" in allowed_sql_resource_ids(
        session,
        user_id=user_id,
        resource_type=resource_type,
        permission=permission,
        role_names=(ADMIN_ROLE,),
    )
