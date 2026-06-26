from __future__ import annotations

from types import SimpleNamespace

import pytest

from src.auth.permissions import Permission, get_user_permissions, has_permission
from src.utils.audit_logger import actor_from_request


pytestmark = [pytest.mark.unit, pytest.mark.fast]


class _RequestState:
    def __init__(self, user):
        self.user = user
        self.api_key = None


class _Request:
    def __init__(self, user):
        self.state = _RequestState(user)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_system_string_principal_keeps_query_execute_permission() -> None:
    permissions = get_user_permissions("system", None)
    assert Permission.QUERY_EXECUTE in permissions
    assert has_permission("system", None, Permission.QUERY_EXECUTE) is True
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_config_admin_fallback_principal_keeps_query_execute_permission() -> None:
    user = SimpleNamespace(
        id="admin",
        username="admin",
        is_system_admin=True,
        groups=[],
        group_admin_for=[],
    )

    permissions = get_user_permissions(user, None)
    assert Permission.QUERY_EXECUTE in permissions
    assert has_permission(user, None, Permission.QUERY_EXECUTE) is True
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_actor_from_request_preserves_system_string_identity() -> None:
    actor = actor_from_request(_Request("system"))
    assert actor.type == "system"
    assert actor.id == "system"
