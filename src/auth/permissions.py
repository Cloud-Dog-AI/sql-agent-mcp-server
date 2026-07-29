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

"""Permission System - Defines permissions and authorization decorators"""

from enum import Enum
from functools import wraps
from typing import Callable, List, Optional

from cloud_dog_idam.domain.enums import UserStatus
from cloud_dog_idam.domain.models import User as IDAMUser
from cloud_dog_idam.rbac.engine import RBACEngine
from cloud_dog_idam.rbac.policy_extensions import (
    authorise_with_extensions,
    register_policy_evaluator,
)
from fastapi import HTTPException, Request

from .api_key import APIKey
from .user import User
from .web_flat_roles import (
    ADMIN_ROLE,
    FLAT_ROLE_PERMISSIONS,
    READ_ONLY_ROLE,
    READ_WRITE_ROLE,
    normalise_flat_role,
)

logger = None  # Will be set by module using this


SQL_AGENT_RESOURCES = ("profile", "table", "context", "job")
SQL_AGENT_PERMISSIONS = ("sql.read", "sql.write", "context.read", "job.dispatch", "admin")
SQL_AGENT_ROLE_PERMISSIONS = {
    ADMIN_ROLE: set(FLAT_ROLE_PERMISSIONS[ADMIN_ROLE]),
    READ_WRITE_ROLE: set(FLAT_ROLE_PERMISSIONS[READ_WRITE_ROLE]),
    READ_ONLY_ROLE: set(FLAT_ROLE_PERMISSIONS[READ_ONLY_ROLE]),
    # Backward-compatible persisted group names normalise into the flat model.
    "data_steward": set(FLAT_ROLE_PERMISSIONS[READ_WRITE_ROLE]),
    "developer": set(FLAT_ROLE_PERMISSIONS[READ_WRITE_ROLE]),
    "analyst": set(FLAT_ROLE_PERMISSIONS[READ_ONLY_ROLE]),
    "auditor": set(FLAT_ROLE_PERMISSIONS[READ_ONLY_ROLE]),
}
_ROLE_PERMISSIONS = SQL_AGENT_ROLE_PERMISSIONS
_ROLE_NAMES = frozenset(SQL_AGENT_ROLE_PERMISSIONS)
_GROUP_SCOPED_PERMISSIONS = {"sql.read", "sql.write", "context.read", "job.dispatch"}


def _register_sql_agent_policy_extension() -> None:
    def _group_guard(user: IDAMUser, permission: str, context: dict) -> bool:
        if str(user.role or "") == "admin":
            return True
        if permission in _GROUP_SCOPED_PERMISSIONS:
            return bool(context.get("groups"))
        return True

    register_policy_evaluator("sql_agent_group_guard", _group_guard, replace=True)


_register_sql_agent_policy_extension()


class Permission(Enum):
    """Permission constants"""
    # W28A-695 canonical SQL-agent permissions
    SQL_READ = "sql.read"
    SQL_WRITE = "sql.write"
    CONTEXT_READ = "context.read"
    JOB_DISPATCH = "job.dispatch"
    ADMIN = "admin"

    # Backward-compatible aliases retained for existing route names/tests.
    QUERY_EXECUTE = "job.dispatch"
    QUERY_VIEW_OWN = "sql.read"
    QUERY_VIEW_ALL = "sql.read"
    
    # Context permissions
    CONTEXT_VIEW = "context.read"
    CONTEXT_MANAGE = "sql.write"
    
    # User management permissions
    USER_VIEW = "admin"
    USER_CREATE = "admin"
    USER_UPDATE = "admin"
    USER_DELETE = "admin"
    USER_MANAGE_GROUPS = "admin"
    
    # Group management permissions
    GROUP_VIEW = "admin"
    GROUP_CREATE = "admin"
    GROUP_UPDATE = "admin"
    GROUP_DELETE = "admin"
    
    # API key management permissions
    API_KEY_VIEW = "admin"
    API_KEY_CREATE = "admin"
    API_KEY_DELETE = "admin"
    
    # System permissions
    SYSTEM_ADMIN = "admin"
    VALIDATION_ACCESS = "sql.read"
    TEST_ACCESS = "sql.read"
    
    # Audit permissions
    AUDIT_VIEW = "admin"


def _is_system_string_user(user: object) -> bool:
    return isinstance(user, str) and str(user).strip().lower() == "system"


def _role_names_from_groups(groups: List[str]) -> set[str]:
    roles: set[str] = set()
    for group in groups:
        raw = str(group or "").strip().lower().replace("_", "-")
        if not raw:
            continue
        flat = normalise_flat_role(raw)
        if raw in {
            ADMIN_ROLE,
            "system-admin",
            "system-admins",
            "owner",
            "superuser",
            "super-admin",
            READ_WRITE_ROLE,
            "readwrite",
            "writer",
            "editor",
            "user",
            "member",
            "developer",
            "data-steward",
            "default",
            READ_ONLY_ROLE,
            "analyst",
            "auditor",
        }:
            # The persisted legacy "default" group is the established
            # read-write operator baseline. Keep that explicit compatibility
            # alias without extending the grant to arbitrary group names.
            roles.add(READ_WRITE_ROLE if raw == "default" else flat)
    roles.discard(ADMIN_ROLE)
    # Unknown groups are tenant/resource membership labels, not SQL-agent
    # roles. They must never acquire an execution role by merely being
    # non-empty; only the explicit role catalogue above grants permissions.
    return roles


def get_user_permissions(user: Optional[User | str], api_key: Optional[APIKey] = None) -> List[Permission]:
    """
    Get permissions for a user or API key
    
    Args:
        user: User object (if authenticated as user)
        api_key: APIKey object (if authenticated via API key)
        
    Returns:
        List of Permission enums
    """
    principal_id = None
    role_names = set()
    user_groups = get_user_groups(user, None)
    api_key_groups = get_user_groups(None, api_key)

    if user:
        if isinstance(user, str):
            principal_id = f"user:{user.strip() or 'anonymous'}"
            if _is_system_string_user(user):
                role_names.add("admin")
            else:
                role_names.update(_role_names_from_groups(user_groups))
        else:
            principal_id = f"user:{getattr(user, 'id', None) or getattr(user, 'username', None)}"
            if bool(getattr(user, "is_system_admin", False)):
                role_names.add("admin")
            else:
                role_names.update(_role_names_from_groups(user_groups))
                if getattr(user, "group_admin_for", None):
                    role_names.add(READ_WRITE_ROLE)
    if api_key and "admin" not in role_names:
        principal_id = principal_id or f"api_key:{getattr(api_key, 'id', None) or getattr(api_key, 'key_prefix', None)}"
        role_names.update(_role_names_from_groups(api_key_groups))

    if not principal_id or not role_names:
        return []

    try:
        engine = RBACEngine(role_overlay=_ROLE_PERMISSIONS)
    except TypeError:
        engine = RBACEngine(role_permissions=_ROLE_PERMISSIONS)
    for role_name in role_names:
        engine.assign_role_to_user(principal_id, role_name)

    out: list[Permission] = []
    perms = engine.get_effective_permissions(principal_id)
    for permission in Permission:
        if permission.value in perms or "*" in perms:
            out.append(permission)
    return out


def has_permission(user: Optional[User | str], api_key: Optional[APIKey], permission: Permission) -> bool:
    """
    Check if user/API key has a specific permission
    
    Args:
        user: User object
        api_key: APIKey object
        permission: Permission to check
        
    Returns:
        True if user has permission
        
    Raises:
        ValueError: If both user and api_key are None
    """
    if not user and not api_key:
        raise ValueError("Cannot check permission: both user and api_key are None. Authentication required.")
    
    principal = user or api_key
    if principal is None:
        raise ValueError("Cannot check permission: both user and api_key are None. Authentication required.")

    permissions = get_user_permissions(user, api_key)
    if not permissions:
        return False

    groups = get_user_groups(user, api_key)
    is_admin = bool((user and getattr(user, "is_system_admin", False)) or _is_system_string_user(user))
    role_names = sorted(_role_names_from_groups(groups))
    primary_role = ADMIN_ROLE if is_admin else (role_names[0] if role_names else READ_ONLY_ROLE)
    principal_id = str(
        getattr(principal, "id", "")
        or getattr(principal, "key_prefix", "")
        or (principal.strip() if isinstance(principal, str) else "")
        or "anonymous"
    )
    principal_name = str(
        getattr(principal, "username", "")
        or getattr(principal, "key_prefix", "")
        or (principal.strip() if isinstance(principal, str) else "")
        or "anonymous"
    )
    idam_user = IDAMUser(
        user_id=principal_id,
        username=principal_name,
        role=primary_role,
        status=UserStatus.ACTIVE,
        is_system_user=bool(getattr(principal, "is_system_user", False) or isinstance(principal, str)),
        email=str(getattr(principal, "email", "") or ""),
    )
    return authorise_with_extensions(
        permission in permissions,
        idam_user,
        permission.value,
        context={"groups": groups, "roles": role_names, "is_system_admin": is_admin},
    )


def require_permission(permission: Permission):
    """
    Decorator to require a specific permission
    
    Usage:
        @require_permission(Permission.USER_CREATE)
        async def create_user(http_request: Request, ...):
            ...
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            def _is_request_like(value: object) -> bool:
                return isinstance(value, Request) or (
                    hasattr(value, "state")
                    and hasattr(value, "url")
                    and hasattr(value, "method")
                )

            # Get user from request context
            # FastAPI will inject Request, so look for it in args or kwargs
            request = None
            
            # Check args first
            for arg in args:
                if _is_request_like(arg):
                    request = arg
                    break
            
            # Check kwargs
            if not request:
                for key in ("http_request", "request"):
                    candidate = kwargs.get(key)
                    if _is_request_like(candidate):
                        request = candidate
                        break
            
            if not request:
                raise HTTPException(status_code=500, detail="Request not found in function arguments")
            
            user = getattr(request.state, 'user', None)
            api_key = getattr(request.state, 'api_key', None)
            
            if not user and not api_key:
                raise HTTPException(status_code=401, detail="Authentication required")
            
            if not has_permission(user, api_key, permission):
                raise HTTPException(status_code=403, detail=f"Permission denied: {permission.value}")
            
            return await func(*args, **kwargs)
        return wrapper
    return decorator


def get_user_groups(user: Optional[User | str], api_key: Optional[APIKey] = None) -> List[str]:
    """
    Get list of group names for user/API key
    
    Args:
        user: User object
        api_key: APIKey object
        
    Returns:
        List of group names
    """
    values: list[str] = []
    if user:
        if not isinstance(user, str):
            values.extend(
                [
                    str(getattr(group, "name", "")).strip()
                    for group in (getattr(user, "groups", None) or [])
                    if str(getattr(group, "name", "")).strip()
                ]
            )
    if api_key:
        values.extend(
            [
                str(getattr(group, "name", "")).strip()
                for group in (getattr(api_key, "groups", None) or [])
                if str(getattr(group, "name", "")).strip()
            ]
        )
    return sorted(set(values))


def can_access_group(user: Optional[User], api_key: Optional[APIKey], group_name: str) -> bool:
    """
    Check if user/API key can access a specific group
    
    Args:
        user: User object
        api_key: APIKey object
        group_name: Group name to check
        
    Returns:
        True if user can access group
    """
    if user and user.is_system_admin:
        return True  # System admins can access all groups
    
    groups = get_user_groups(user, api_key)
    return group_name in groups
