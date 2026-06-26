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

"""
UT1.132 - Authenticated-non-admin -> 403 regression guard (W28A-889-B-R2 / W28A-890).

Proves the LIVE served module (start_api_server.py) no longer synthesises a
system-admin from web_server.username. The W28A-889-B-R2 fix removed the
config-credential -> admin fallback from BOTH `_require_system_admin` and
`_require_query_execute_permission`, so:

  - a forwarded webui username that equals web_server.username but does NOT map
    to a real IDAM system-admin is DENIED (403 admin / 401 query), where it used
    to be granted a phantom is_system_admin=True;
  - a forwarded webui user that maps to a real non-admin IDAM user is DENIED;
  - a forwarded webui user that maps to a real IDAM system-admin is ALLOWED
    (the legitimate admin, seeded by bootstrap_idam_credentials, still works).

Related Tasks: W28A-889-B-R2, W28A-890
Recent Changes:
- 2026-06-09: W28A-889-B-R2 - initial authed-non-admin negative-auth guard.
"""

from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.requests import Request

# The live module runs heavy module-level startup (argparse + config + app
# bootstrap). Neutralise argv so the import does not choke on pytest's argv, then
# import the live served file whose auth gate this test pins.
sys.argv = ["start_api_server.py", "--env", "tests/env-UT"]
import start_api_server as sas  # noqa: E402

pytestmark = [pytest.mark.unit, pytest.mark.security, pytest.mark.fast]

WEB_ADMIN = "admin"  # == web_server.username in the patched config below


class _StubConfig:
    def get(self, key, default=None):
        if key == "web_server.username":
            return WEB_ADMIN
        return default


class _StubUserManager:
    """Resolve usernames to IDAM users for the test cases."""

    def __init__(self, mapping):
        self._mapping = mapping

    def get_user_by_username(self, username):
        return self._mapping.get(username)


def _request(headers: dict[str, str], state: dict | None = None) -> Request:
    raw = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/admin/users",
        "query_string": b"",
        "headers": raw,
    }
    if state is not None:
        scope["state"] = dict(state)
    return Request(scope)


@pytest.fixture()
def patched(monkeypatch):
    monkeypatch.setattr(sas, "config", _StubConfig(), raising=False)
    yield monkeypatch


def _set_user_manager(monkeypatch, mapping):
    monkeypatch.setattr(sas, "user_manager", _StubUserManager(mapping), raising=False)


def _admin_user(username):
    return SimpleNamespace(id=username, username=username, is_system_admin=True, groups=[], group_admin_for=[])


def _nonadmin_user(username):
    return SimpleNamespace(id=username, username=username, is_system_admin=False, groups=[], group_admin_for=[])


# ---------------------------------------------------------------------------
# _require_system_admin
# ---------------------------------------------------------------------------
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-093")

def test_forwarded_webadmin_username_without_real_admin_is_denied(patched):
    """The removed phantom path: X-Request-User == web_server.username but no real
    IDAM system-admin -> 403 (was a synthesised is_system_admin=True)."""
    _set_user_manager(patched, {})  # no IDAM user named "admin"
    req = _request({"X-Request-Source": "webui", "X-Request-User": WEB_ADMIN})
    with pytest.raises(HTTPException) as exc:
        sas._require_system_admin(req)
    assert exc.value.status_code == 403, exc.value.detail
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-093")


def test_forwarded_nonadmin_user_is_denied(patched):
    _set_user_manager(patched, {"analyst": _nonadmin_user("analyst")})
    req = _request({"X-Request-Source": "webui", "X-Request-User": "analyst"})
    with pytest.raises(HTTPException) as exc:
        sas._require_system_admin(req)
    assert exc.value.status_code == 403, exc.value.detail
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-093")


def test_forwarded_real_system_admin_is_allowed(patched):
    """The legitimate admin (a real seeded IDAM system-admin) still passes."""
    _set_user_manager(patched, {WEB_ADMIN: _admin_user(WEB_ADMIN)})
    req = _request({"X-Request-Source": "webui", "X-Request-User": WEB_ADMIN})
    # Must NOT raise.
    sas._require_system_admin(req)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-093")


def test_api_key_principal_system_admin_is_allowed(patched):
    """Direct api-key principal that is a real system-admin still passes."""
    _set_user_manager(patched, {})
    req = _request({}, state={"user": _admin_user("system")})
    sas._require_system_admin(req)


# ---------------------------------------------------------------------------
# _require_query_execute_permission
# ---------------------------------------------------------------------------
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-093")

def test_query_execute_forwarded_webadmin_without_real_user_is_denied(patched):
    """The removed phantom path in the query gate: unknown forwarded web user ->
    401, never a synthesised system-admin."""
    _set_user_manager(patched, {})  # "admin" not a real IDAM user
    req = _request({"X-Request-Source": "webui", "X-Request-User": WEB_ADMIN})
    with pytest.raises(HTTPException) as exc:
        sas._require_query_execute_permission(req)
    assert exc.value.status_code == 401, exc.value.detail
    assert not getattr(getattr(req.state, "user", None), "is_system_admin", False)
