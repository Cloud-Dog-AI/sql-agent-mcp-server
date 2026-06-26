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

"""Flat WebUI roles for the SQL Agent Thread-a login.

License: Apache 2.0
Ownership: Cloud-Dog, Viewdeck Engineering Limited
Description: Names and resolves the flat admin/read-write/read-only role
  catalogue through the shared ``cloud_dog_idam.RBACEngine``.
Requirements: W28A-733-R5 Thread-a flat-login template
Tasks: W28A-733-R5
Architecture: SQL Agent Web/Auth surfaces
Tests: UT1.733 flat-role tests
Recent Change History:
- 2026-06-11: Added Thread-a flat role catalogue and read-only write gate.
"""

from __future__ import annotations

from cloud_dog_idam import RBACEngine  # type: ignore[import-untyped]
from cloud_dog_idam.rbac import role_catalog as _role_catalog  # type: ignore[import-untyped]


WILDCARD_PERMISSION: str = getattr(_role_catalog, "WILDCARD_PERMISSION", "*")

ADMIN_ROLE = "admin"
READ_WRITE_ROLE = "read-write"
READ_ONLY_ROLE = "read-only"
FLAT_ROLES: tuple[str, ...] = (ADMIN_ROLE, READ_WRITE_ROLE, READ_ONLY_ROLE)


def _shared_user_baseline() -> set[str]:
    """Return the shared IDAM baseline user grant, with a view-only floor."""
    explicit = getattr(_role_catalog, "USER_BASELINE_PERMISSIONS", None)
    if explicit:
        return set(explicit)
    baseline = getattr(_role_catalog, "BASELINE_ROLE_PERMISSIONS", {}) or {}
    user_grant = baseline.get("user")
    if user_grant:
        return set(user_grant)
    return {"resources:read"}


def _shared_write_permissions() -> set[str]:
    """Return shared write-grant strings when the installed catalog exposes them."""
    out: set[str] = set()
    for name in ("CONFIG_WRITE", "PROFILES_WRITE"):
        value = getattr(_role_catalog, name, None)
        if isinstance(value, str) and value:
            out.add(value)
    return out


_SQL_AGENT_READ_PERMISSIONS: set[str] = {"sql.read", "context.read"}
_SQL_AGENT_WRITE_PERMISSIONS: set[str] = {"sql.write", "job.dispatch"}


FLAT_ROLE_PERMISSIONS: dict[str, set[str]] = {
    ADMIN_ROLE: {WILDCARD_PERMISSION},
    READ_WRITE_ROLE: (
        _shared_user_baseline()
        | _shared_write_permissions()
        | _SQL_AGENT_READ_PERMISSIONS
        | _SQL_AGENT_WRITE_PERMISSIONS
    ),
    READ_ONLY_ROLE: _shared_user_baseline() | _SQL_AGENT_READ_PERMISSIONS,
}


def normalise_flat_role(role: str | None) -> str:
    """Map arbitrary persisted role/group names onto the three flat roles."""
    raw = str(role or "").strip().lower().replace("_", "-")
    if raw in {ADMIN_ROLE, "system-admin", "system-admins", "owner", "superuser", "super-admin"}:
        return ADMIN_ROLE
    if raw in {READ_WRITE_ROLE, "readwrite", "writer", "editor", "user", "member", "developer", "data-steward"}:
        return READ_WRITE_ROLE
    return READ_ONLY_ROLE


def build_flat_rbac_engine() -> RBACEngine:
    """Return the shared RBAC engine loaded with the local flat catalogue."""
    role_permissions = {role: set(perms) for role, perms in FLAT_ROLE_PERMISSIONS.items()}
    try:
        return RBACEngine(role_overlay=role_permissions)
    except TypeError:
        return RBACEngine(role_permissions=role_permissions)


def permissions_for_role(role: str | None) -> list[str]:
    """Return sorted effective permissions for a flat role via the shared engine."""
    flat = normalise_flat_role(role)
    engine = build_flat_rbac_engine()
    principal_id = f"flat:{flat}"
    engine.assign_role_to_user(principal_id, flat)
    return sorted(engine.get_effective_permissions(principal_id))


def role_can_write(role: str | None) -> bool:
    """True when the flat role may perform mutation/write operations."""
    return normalise_flat_role(role) in {ADMIN_ROLE, READ_WRITE_ROLE}


def role_is_admin(role: str | None) -> bool:
    """True when the flat role has full admin privileges."""
    return normalise_flat_role(role) == ADMIN_ROLE


def is_write_gated_data_path(path: str | None) -> bool:
    """Return True for data surfaces where read-only writes must be denied."""
    value = str(path or "")
    if not value.startswith("/"):
        return False
    if value in {"/auth", "/auth/login", "/auth/logout", "/login", "/logout"}:
        return False
    if value in {"/health", "/ready", "/live", "/status"} or value.endswith("/health"):
        return False
    gated_prefixes = (
        "/api",
        "/web/api",
        "/webapi",
        "/mcp",
        "/web/mcp",
        "/web/api/mcp",
        "/a2a",
        "/web/api/a2a",
        "/weba2a",
        "/messages",
        "/admin",
        "/jobs",
        "/context",
        "/tables",
        "/query",
        "/query-sync",
    )
    return value == "/" or any(value == prefix or value.startswith(f"{prefix}/") for prefix in gated_prefixes)
