"""Bootstrap project auth records through cloud_dog_idam-compatible flows.

Covers: FR-30, FR-31 (authentication and authorization)
Covers: CFG-08 through CFG-10 (auth configuration)
"""

from __future__ import annotations

from cloud_dog_logging import get_logger
from typing import Any

from sqlalchemy.exc import IntegrityError

from .web_flat_roles import ADMIN_ROLE, READ_ONLY_ROLE, READ_WRITE_ROLE


logger = get_logger(__name__)


def _ensure_group(group_manager, name: str, description: str, *, is_default: bool = False):
    group = group_manager.get_group_by_name(name)
    if group is not None:
        return group, False
    try:
        return group_manager.create_group(name, description, is_default=is_default), True
    except IntegrityError:
        group = group_manager.get_group_by_name(name)
        if group is not None:
            return group, False
        raise


def _ensure_password_user(
    *,
    user_manager,
    group_manager,
    username: str,
    password: str,
    role: str,
    email: str,
    is_system_admin: bool = False,
) -> tuple[object, str]:
    user = user_manager.get_user_by_username(username)
    changed = "unchanged"
    if user is None:
        try:
            user = user_manager.create_user(
                username=username,
                name=username,
                email=email,
                password=password,
                is_system_admin=is_system_admin,
                groups=[role],
                enforce_password_policy=False,
            )
            changed = "created"
        except IntegrityError:
            user = user_manager.get_user_by_username(username)
            if user is None:
                raise
    else:
        update_required = False
        if bool(getattr(user, "is_system_admin", False)) != bool(is_system_admin):
            user.is_system_admin = bool(is_system_admin)
            update_required = True
        password_hash = getattr(user, "password_hash", None)
        password_matches = bool(password_hash) and user_manager.password_manager.password_matches(
            password,
            password_hash,
        )
        if not password_matches:
            user_manager.change_password(
                int(user.id),
                password,
                enforce_password_policy=False,
            )
            changed = "updated"
        if update_required:
            user_manager.update_user(user)
            changed = "updated"
        user = user_manager.get_user_by_username(username)

    group = group_manager.get_group_by_name(role)
    if user is not None and group is not None:
        group_manager.add_user_to_group(int(user.id), int(group.id), is_admin=False)
    return user, changed


def bootstrap_idam_credentials(
    config: dict[str, Any],
    user_manager,
    group_manager,
    api_key_manager,
) -> dict[str, int]:
    """
    Ensure the configured Web UI admin and API service key exist in auth storage.

    This removes the need for direct credential bypasses in API/Web startup while
    keeping the current storage schema stable for this migration step.
    """

    results = {
        "groups_created": 0,
        "users_created": 0,
        "users_updated": 0,
        "api_keys_created": 0,
        "api_keys_updated": 0,
    }

    default_group = group_manager.ensure_default_group()
    if default_group and getattr(default_group, "id", None):
        results["groups_created"] += 0

    for role, description, is_default in (
        (ADMIN_ROLE, "Flat admin role for Thread-a WebUI login", False),
        (READ_WRITE_ROLE, "Flat read-write role for Thread-a WebUI login", False),
        (READ_ONLY_ROLE, "Flat read-only role for Thread-a WebUI login", False),
    ):
        _, created = _ensure_group(group_manager, role, description, is_default=is_default)
        if created:
            results["groups_created"] += 1

    admin_username = str(config.get("web_server.username") or "").strip()
    admin_password = str(config.get("web_server.password") or "").strip()
    read_write_username = str(config.get("web_server.read_write_username") or "read-write").strip()
    read_write_password = str(config.get("web_server.read_write_password") or admin_password).strip()
    read_only_username = str(config.get("web_server.read_only_username") or "read-only").strip()
    read_only_password = str(config.get("web_server.read_only_password") or admin_password).strip()
    system_api_key = str(config.get("api_server.api_key") or "").strip()

    if not admin_username or not admin_password:
        raise RuntimeError("web_server.username and web_server.password must be configured for IDAM bootstrap")
    if not read_write_username or not read_write_password:
        raise RuntimeError("web_server.read_write_username/password must be configured for IDAM bootstrap")
    if not read_only_username or not read_only_password:
        raise RuntimeError("web_server.read_only_username/password must be configured for IDAM bootstrap")
    if not system_api_key:
        raise RuntimeError("api_server.api_key must be configured for IDAM bootstrap")

    for user, status in (
        _ensure_password_user(
            user_manager=user_manager,
            group_manager=group_manager,
            username=admin_username,
            password=admin_password,
            role=ADMIN_ROLE,
            email=f"{admin_username}@local",
            is_system_admin=True,
        ),
        _ensure_password_user(
            user_manager=user_manager,
            group_manager=group_manager,
            username=read_write_username,
            password=read_write_password,
            role=READ_WRITE_ROLE,
            email=f"{read_write_username}@local",
        ),
        _ensure_password_user(
            user_manager=user_manager,
            group_manager=group_manager,
            username=read_only_username,
            password=read_only_password,
            role=READ_ONLY_ROLE,
            email=f"{read_only_username}@local",
        ),
    ):
        if status == "created":
            results["users_created"] += 1
        elif status == "updated":
            results["users_updated"] += 1

    system_user = user_manager.get_user_by_username("system")
    if system_user is None:
        try:
            system_user = user_manager.create_user(
                username="system",
                name="System",
                email="system@local",
                password=None,
                is_system_user=True,
                is_system_admin=True,
                groups=["default"],
            )
            results["users_created"] += 1
        except IntegrityError:
            system_user = user_manager.get_user_by_username("system")
            if system_user is None:
                raise
    elif not bool(getattr(system_user, "is_system_admin", False)):
        system_user.is_system_admin = True
        system_user = user_manager.update_user(system_user)
        results["users_updated"] += 1

    key_result = api_key_manager.ensure_api_key(
        int(system_user.id),
        system_api_key,
        name="system-bootstrap",
        groups=["default"],
    )
    if key_result == "created":
        results["api_keys_created"] += 1
    elif key_result == "updated":
        results["api_keys_updated"] += 1

    logger.info(
        "IDAM bootstrap complete: users_created=%s users_updated=%s api_keys_created=%s api_keys_updated=%s",
        results["users_created"],
        results["users_updated"],
        results["api_keys_created"],
        results["api_keys_updated"],
    )
    return results
