from __future__ import annotations

import json
import os
import importlib.metadata
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from src.auth import APIKeyManager, GroupManager, PasswordManager, ServiceDatabase, UserManager
from src.auth.permissions import (
    Permission,
    SQL_AGENT_PERMISSIONS,
    SQL_AGENT_RESOURCES,
    SQL_AGENT_ROLE_PERMISSIONS,
    get_user_permissions,
    has_permission,
)
from src.servers.api.api_server import APIServer


pytestmark = [pytest.mark.unit, pytest.mark.fast]


EVIDENCE_ROOT = Path(
    os.environ.get(
        "W28A_723_EVIDENCE_ROOT",
        str(Path(__file__).resolve().parents[3] / "working" / "evidence" / "W28A-723-sql-agent-idam-compliance"),
    )
)


def _redact(value):
    if isinstance(value, dict):
        return {key: _redact(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_redact(item) for item in value]
    if isinstance(value, str) and value.startswith("sk_live_"):
        return f"{value[:10]}...[REDACTED]"
    return value


def _write_proof(name: str, payload: dict) -> None:
    out = EVIDENCE_ROOT / "unit" / "raw"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}.json").write_text(json.dumps(_redact(payload), indent=2, sort_keys=True) + "\n")


def _auth_stack(tmp_path):
    db = ServiceDatabase(f"sqlite3://{tmp_path / 'auth.db'}")
    password_manager = PasswordManager({"auth.password.min_length": 8})
    user_manager = UserManager(db, password_manager)
    group_manager = GroupManager(db)
    group_manager.ensure_default_group()
    user = user_manager.create_user(
        username="w28a723_user",
        name="W28A 723 User",
        email="w28a723@example.local",
        password="TestPass!723A",
        groups=["default"],
        enforce_password_policy=False,
    )
    return db, user_manager, group_manager, APIKeyManager(db), user
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_api_key_lifecycle_uses_durable_idam_adapter(tmp_path):
    db, _user_manager, _group_manager, api_key_manager, user = _auth_stack(tmp_path)

    created = api_key_manager.create_api_key(int(user.id), name="create", groups=["default"])
    assert created.plain_key and created.plain_key.startswith("sk_live_")
    assert api_key_manager.verify_api_key(created.plain_key).id == created.id

    platform_key = api_key_manager.validate(created.plain_key)
    assert platform_key is not None
    assert platform_key.owner_user_id == str(user.id)
    assert platform_key.status == "active"
    reconnected_manager = APIKeyManager(ServiceDatabase(str(db.db_uri)))
    reconnected_key = reconnected_manager.verify_api_key(created.plain_key)
    assert reconnected_key is not None and reconnected_key.id == created.id

    rotated = api_key_manager.rotate_api_key(int(created.id), name="rotated")
    assert rotated is not None and rotated.plain_key
    assert api_key_manager.verify_api_key(created.plain_key) is None
    assert api_key_manager.verify_api_key(rotated.plain_key).id == rotated.id
    new_key_valid_before_revoke = api_key_manager.verify_api_key(rotated.plain_key) is not None

    assert api_key_manager.revoke_api_key(int(rotated.id)) is True
    assert api_key_manager.verify_api_key(rotated.plain_key) is None

    expired = api_key_manager.create_api_key(
        int(user.id),
        name="expired",
        groups=["default"],
        expires_at=datetime.now(timezone.utc) - timedelta(seconds=5),
    )
    assert expired.plain_key
    assert api_key_manager.verify_api_key(expired.plain_key) is None
    _write_proof(
        "api-key-manager-lifecycle",
        {
            "created": {
                "id": created.id,
                "owner_user_id": user.id,
                "status": "active",
                "prefix": created.key_prefix,
                "validate_status": platform_key.status,
                "reconnect_survival_valid": reconnected_key is not None,
                "reconnect_survival_key_id": reconnected_key.id if reconnected_key else None,
            },
            "rotated": {
                "old_key_valid_after_rotate": api_key_manager.verify_api_key(created.plain_key) is not None,
                "new_key_id": rotated.id,
                "new_key_valid": new_key_valid_before_revoke,
            },
            "revoked": {
                "revoked_key_id": rotated.id,
                "valid_after_revoke": api_key_manager.verify_api_key(rotated.plain_key) is not None,
            },
            "expired": {
                "expired_key_id": expired.id,
                "valid_after_expiry": api_key_manager.verify_api_key(expired.plain_key) is not None,
            },
        },
    )
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_sql_agent_permission_catalogue_matches_w28a_695():
    assert SQL_AGENT_RESOURCES == ("profile", "table", "context", "job")
    assert SQL_AGENT_PERMISSIONS == ("sql.read", "sql.write", "context.read", "job.dispatch", "admin")
    assert {"admin", "read-write", "read-only"}.issubset(SQL_AGENT_ROLE_PERMISSIONS)
    assert SQL_AGENT_ROLE_PERMISSIONS["data_steward"] == SQL_AGENT_ROLE_PERMISSIONS["read-write"]
    assert SQL_AGENT_ROLE_PERMISSIONS["developer"] == SQL_AGENT_ROLE_PERMISSIONS["read-write"]
    assert SQL_AGENT_ROLE_PERMISSIONS["analyst"] == SQL_AGENT_ROLE_PERMISSIONS["read-only"]
    assert SQL_AGENT_ROLE_PERMISSIONS["auditor"] == SQL_AGENT_ROLE_PERMISSIONS["read-only"]

    user = SimpleNamespace(
        id=1,
        username="analyst",
        is_system_admin=False,
        groups=[SimpleNamespace(name="default")],
        group_admin_for=[],
    )
    permissions = get_user_permissions(user)
    assert Permission.SQL_READ in permissions
    assert Permission.CONTEXT_READ in permissions
    assert Permission.JOB_DISPATCH in permissions
    assert Permission.ADMIN not in permissions
    assert has_permission(user, None, Permission.QUERY_EXECUTE) is True

    no_group = SimpleNamespace(
        id=2,
        username="nogroup",
        is_system_admin=False,
        groups=[],
        group_admin_for=[],
    )
    assert get_user_permissions(no_group) == []
    assert has_permission(no_group, None, Permission.QUERY_EXECUTE) is False
    _write_proof(
        "w28a-695-permission-catalogue",
        {
            "resources": SQL_AGENT_RESOURCES,
            "permissions": SQL_AGENT_PERMISSIONS,
            "roles": SQL_AGENT_ROLE_PERMISSIONS,
            "read_only_effective_permissions": [permission.value for permission in permissions],
            "no_group_effective_permissions": [],
        },
    )
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_password_verification_stays_on_cloud_dog_idam_hasher():
    password_manager = PasswordManager({"auth.password.min_length": 8})
    password = "TestPass!723A"
    password_hash = password_manager.hash_password(password)

    class RejectingPasslibContext:
        def verify(self, _plain, _hashed):
            raise AssertionError("passlib verify must not be used")

    password_manager.pwd_context = RejectingPasslibContext()
    assert password_manager.password_matches(password, password_hash) is True
    _write_proof(
        "password-verification-idam-hasher",
        {
            "hash_prefix": password_hash.split("$", 2)[:2],
            "passlib_verify_called": False,
            "cloud_dog_idam_password_hasher_result": True,
        },
    )
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_auth_sources_reference_idam_primitives_without_mcp_probe_cache():
    root = Path(__file__).resolve().parents[3]
    mcp_source = (root / "src/servers/mcp/mcp_server_sse.py").read_text()
    web_source = (root / "src/servers/web/web_server.py").read_text()
    a2a_source = (root / "src/servers/a2a/a2a_server.py").read_text()
    api_source = (root / "src/servers/api/api_server.py").read_text()
    runtime_api_source = (root / "start_api_server.py").read_text()

    assert "AuthContextMiddleware" in mcp_source
    assert "_validated_keys" not in mcp_source
    assert "mcp-auth-probe" not in mcp_source
    assert "mcp-admin-probe" not in mcp_source

    assert "SessionManager" in web_source
    assert "register_session_extension" in web_source
    assert 'request.session["authenticated"]' not in web_source
    assert 'request.session["username"]' not in web_source
    assert "/api/admin/api-keys/{api_key_id}/rotate" in web_source
    assert "/api/admin/api-keys/{api_key_id}/revoke" in web_source
    assert "/api/admin/api-keys/{api_key_id}/expire" in web_source

    assert "/admin/api-keys/{api_key_id}/rotate" in api_source
    assert "/admin/api-keys/{api_key_id}/revoke" in api_source
    assert "/admin/api-keys/{api_key_id}/expire" in api_source
    assert "/admin/api-keys/{api_key_id}/rotate" in runtime_api_source
    assert "/admin/api-keys/{api_key_id}/revoke" in runtime_api_source
    assert "/admin/api-keys/{api_key_id}/expire" in runtime_api_source
    assert "AuthContextMiddleware" in a2a_source
    assert "_authorize_a2a_client_key" in a2a_source
    assert 'X-Client-API-Key' in a2a_source
    assert "configured_api_key and x_api_key == configured_api_key" not in runtime_api_source
    _write_proof(
        "source-idam-boundaries",
        {
            "mcp": {
                "AuthContextMiddleware": "AuthContextMiddleware" in mcp_source,
                "validated_keys_cache_present": "_validated_keys" in mcp_source,
                "probe_routes_present": "mcp-auth-probe" in mcp_source or "mcp-admin-probe" in mcp_source,
            },
            "web": {
                "SessionManager": "SessionManager" in web_source,
                "register_session_extension": "register_session_extension" in web_source,
                "local_authenticated_session_write_present": 'request.session["authenticated"]' in web_source,
                "api_key_lifecycle_proxy_routes": {
                    "rotate": "/api/admin/api-keys/{api_key_id}/rotate" in web_source,
                    "revoke": "/api/admin/api-keys/{api_key_id}/revoke" in web_source,
                    "expire": "/api/admin/api-keys/{api_key_id}/expire" in web_source,
                },
            },
            "api": {
                "admin_rotate_route": "/admin/api-keys/{api_key_id}/rotate" in api_source,
                "admin_revoke_route": "/admin/api-keys/{api_key_id}/revoke" in api_source,
                "admin_expire_route": "/admin/api-keys/{api_key_id}/expire" in api_source,
            },
            "runtime_api": {
                "admin_rotate_route": "/admin/api-keys/{api_key_id}/rotate" in runtime_api_source,
                "admin_revoke_route": "/admin/api-keys/{api_key_id}/revoke" in runtime_api_source,
                "admin_expire_route": "/admin/api-keys/{api_key_id}/expire" in runtime_api_source,
                "service_key_exact_match_bypass_present": "configured_api_key and x_api_key == configured_api_key" in runtime_api_source,
                "mcp_a2a_forwarded_actor_permission_path": 'request_source in {"mcp", "a2a"}' in runtime_api_source,
            },
            "a2a": {
                "AuthContextMiddleware": "AuthContextMiddleware" in a2a_source,
                "durable_actor_authorizer": "_authorize_a2a_client_key" in a2a_source,
                "forwards_real_actor_key": "X-Client-API-Key" in a2a_source,
            },
        },
    )
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_all_openapi_http_surfaces_have_deterministic_auth_boundary():
    root = Path(__file__).resolve().parents[3]
    openapi = json.loads((root / "docs/openapi.json").read_text())
    runtime_api_lines = (root / "start_api_server.py").read_text().splitlines()
    public_discovery = {"/", "/health", "/api-docs", "/-docs"}
    methods = {"get", "post", "put", "delete", "patch"}
    rows = []
    missing = []

    for surface_path, surface_methods in sorted(openapi.get("paths", {}).items()):
        for method in sorted(surface_methods):
            if method.lower() not in methods:
                continue
            decorator = f'@app.{method.lower()}("{surface_path}"'
            line_number = next((idx + 1 for idx, line in enumerate(runtime_api_lines) if decorator in line), None)
            auth_required = surface_path not in public_discovery
            has_dependency = False
            if line_number is not None:
                window = "\n".join(runtime_api_lines[line_number - 1:line_number + 20])
                has_dependency = "Depends(verify_api_key)" in window
            if auth_required and not has_dependency:
                missing.append({"method": method.upper(), "path": surface_path, "line": line_number})
            rows.append(
                {
                    "method": method.upper(),
                    "path": surface_path,
                    "line": line_number,
                    "classification": "protected" if auth_required else "public_discovery",
                    "auth_dependency": "Depends(verify_api_key)" if has_dependency else None,
                    "pass": (not auth_required) or has_dependency,
                }
            )

    assert missing == []
    _write_proof(
        "all-openapi-http-surface-auth-boundary",
        {
            "source": "start_api_server.py",
            "protected_surface_count": len([row for row in rows if row["classification"] == "protected"]),
            "public_discovery_count": len([row for row in rows if row["classification"] == "public_discovery"]),
            "missing_auth_dependency": missing,
            "rows": rows,
        },
    )


class _FakeAgent:
    def __init__(self):
        self.context = {"tables": [{"name": "orders"}], "database": {}}
        self.context_summary = "orders"

    def _build_context_summary(self):
        return self.context_summary

    def query(self, question, use_history=True, agent_strategy=None, **kwargs):
        # W28A-889-B-R2: accept agent_strategy (added by W28B-318 AGENTIC D3) and
        # any future kwargs so this RBAC-matrix stub does not 500 on the live
        # query-endpoint signature. The test asserts the auth boundary, not the
        # agent strategy.
        return {"success": True, "question": question, "answer": "ok"}
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_api_admin_routes_prove_create_use_rotate_revoke_expire(tmp_path):
    admin_key = "sk_live_w28a723_service_key"
    config = {
        "api_server.api_key": admin_key,
        "api_server.base_path": "/v1",
        "api_server.cors_origins": [],
        "db.server_db_uri": f"sqlite3://{tmp_path / 'api-auth.db'}",
        "web_server.username": "admin",
        "web_server.password": "AdminPass!723A",
    }
    server = APIServer(_FakeAgent(), config)
    client = TestClient(server.app)
    admin_headers = {"X-API-Key": admin_key}

    listed = client.get("/admin/users", headers=admin_headers)
    assert listed.status_code == 200, listed.text
    assert listed.json()["success"] is True

    created_user = client.post(
        "/admin/users",
        headers=admin_headers,
        json={
            "username": "w28a723_api_user",
            "name": "W28A 723 API User",
            "email": "w28a723-api@example.local",
            "password": "ApiUserPass!723A",
            "groups": ["default"],
        },
    )
    assert created_user.status_code == 200, created_user.text
    user_id = int(created_user.json()["user"]["id"])

    created_key = client.post(
        f"/admin/users/{user_id}/api-keys",
        headers=admin_headers,
        json={"name": "lifecycle", "groups": ["default"]},
    )
    assert created_key.status_code == 200, created_key.text
    raw_key = created_key.json()["api_key"]["key"]
    key_id = int(created_key.json()["api_key"]["id"])

    used = client.post("/query", headers={"X-API-Key": raw_key}, json={"question": "count orders"})
    assert used.status_code == 200, used.text

    rotated = client.post(f"/admin/api-keys/{key_id}/rotate", headers=admin_headers, json={"name": "rotated"})
    assert rotated.status_code == 200, rotated.text
    rotated_key = rotated.json()["api_key"]["key"]
    rotated_id = int(rotated.json()["api_key"]["id"])
    old_key_after_rotate = client.post("/query", headers={"X-API-Key": raw_key}, json={"question": "old"})
    new_key_after_rotate = client.post("/query", headers={"X-API-Key": rotated_key}, json={"question": "new"})
    assert old_key_after_rotate.status_code == 401
    assert new_key_after_rotate.status_code == 200

    revoked = client.post(f"/admin/api-keys/{rotated_id}/revoke", headers=admin_headers)
    assert revoked.status_code == 200, revoked.text
    revoked_key_use = client.post("/query", headers={"X-API-Key": rotated_key}, json={"question": "revoked"})
    assert revoked_key_use.status_code == 401

    expired = client.post(
        f"/admin/users/{user_id}/api-keys",
        headers=admin_headers,
        json={
            "name": "expired",
            "groups": ["default"],
            "expires_at": (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat(),
        },
    )
    assert expired.status_code == 200, expired.text
    expired_key = expired.json()["api_key"]["key"]
    expired_key_use = client.post("/query", headers={"X-API-Key": expired_key}, json={"question": "expired"})
    assert expired_key_use.status_code == 401
    _write_proof(
        "api-admin-create-use-rotate-revoke-expire",
        {
            "list_users_status": listed.status_code,
            "create_user_status": created_user.status_code,
            "created_user_id": user_id,
            "create_key_status": created_key.status_code,
            "created_key_id": key_id,
            "use_created_status": used.status_code,
            "rotate_status": rotated.status_code,
            "rotated_key_id": rotated_id,
            "old_key_after_rotate_status": old_key_after_rotate.status_code,
            "new_key_after_rotate_status": new_key_after_rotate.status_code,
            "revoke_status": revoked.status_code,
            "revoked_key_status": revoked_key_use.status_code,
            "expired_create_status": expired.status_code,
            "expired_key_status": expired_key_use.status_code,
        },
    )
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_api_rbac_matrix_and_group_propagation(tmp_path):
    admin_key = "sk_live_w28a723_rbac_service_key"
    config = {
        "api_server.api_key": admin_key,
        "api_server.base_path": "/v1",
        "api_server.cors_origins": [],
        "db.server_db_uri": f"sqlite3://{tmp_path / 'api-rbac.db'}",
        "web_server.username": "admin",
        "web_server.password": "AdminPass!723B",
    }
    server = APIServer(_FakeAgent(), config)
    client = TestClient(server.app)
    admin_headers = {"X-API-Key": admin_key}

    anon_query = client.post("/query", json={"question": "anonymous"})
    anon_context = client.get("/context")
    anon_admin = client.get("/admin/users")
    assert anon_query.status_code == 401
    assert anon_context.status_code == 401
    assert anon_admin.status_code == 401

    created_user = client.post(
        "/admin/users",
        headers=admin_headers,
        json={
            "username": "w28a723_rbac_user",
            "name": "W28A 723 RBAC User",
            "email": "w28a723-rbac@example.local",
            "password": "RbacUserPass!723A",
            "groups": [],
        },
    )
    assert created_user.status_code == 200, created_user.text
    user_id = int(created_user.json()["user"]["id"])

    created_key = client.post(
        f"/admin/users/{user_id}/api-keys",
        headers=admin_headers,
        json={"name": "rbac", "groups": []},
    )
    assert created_key.status_code == 200, created_key.text
    user_key = created_key.json()["api_key"]["key"]
    key_id = int(created_key.json()["api_key"]["id"])
    user_headers = {"X-API-Key": user_key}

    no_group_query = client.post("/query", headers=user_headers, json={"question": "no group"})
    no_group_context = client.get("/context", headers=user_headers)
    no_group_admin = client.get("/admin/users", headers=user_headers)
    assert no_group_query.status_code == 403
    assert no_group_context.status_code == 403
    assert no_group_admin.status_code == 403

    group = client.post(
        "/admin/groups",
        headers=admin_headers,
        json={"name": "w28a723_runtime_group", "description": "W28A-723 propagation"},
    )
    assert group.status_code == 200, group.text
    group_id = int(group.json()["group"]["id"])

    added = client.put(
        f"/admin/groups/{group_id}",
        headers=admin_headers,
        json={"user_ids": [user_id]},
    )
    assert added.status_code == 200, added.text
    with_group_query = client.post("/query", headers=user_headers, json={"question": "with group"})
    with_group_context = client.get("/context", headers=user_headers)
    admin_users = client.get("/admin/users", headers=admin_headers)
    assert with_group_query.status_code == 200
    assert with_group_context.status_code == 200
    assert admin_users.status_code == 200

    removed = client.put(
        f"/admin/groups/{group_id}",
        headers=admin_headers,
        json={"user_ids": []},
    )
    assert removed.status_code == 200, removed.text
    removed_group_query = client.post("/query", headers=user_headers, json={"question": "removed group"})
    assert removed_group_query.status_code == 403

    revoked = client.post(f"/admin/api-keys/{key_id}/revoke", headers=admin_headers)
    assert revoked.status_code == 200, revoked.text
    revoked_key_query = client.post("/query", headers=user_headers, json={"question": "revoked"})
    assert revoked_key_query.status_code == 401
    _write_proof(
        "api-rbac-matrix-and-group-propagation",
        {
            "matrix": [
                {"surface": "POST /query", "case": "A anonymous", "expected": 401, "observed": anon_query.status_code},
                {"surface": "GET /context", "case": "A anonymous", "expected": 401, "observed": anon_context.status_code},
                {"surface": "GET /admin/users", "case": "A anonymous", "expected": 401, "observed": anon_admin.status_code},
                {"surface": "POST /query", "case": "B authenticated unbound", "expected": 403, "observed": no_group_query.status_code},
                {"surface": "GET /context", "case": "B authenticated unbound", "expected": 403, "observed": no_group_context.status_code},
                {"surface": "GET /admin/users", "case": "B authenticated unbound", "expected": 403, "observed": no_group_admin.status_code},
                {"surface": "POST /query", "case": "C group bound", "expected": 200, "observed": with_group_query.status_code},
                {"surface": "GET /context", "case": "C group bound", "expected": 200, "observed": with_group_context.status_code},
                {"surface": "GET /admin/users", "case": "C admin", "expected": 200, "observed": admin_users.status_code},
                {"surface": "POST /query", "case": "D revoked key", "expected": 401, "observed": revoked_key_query.status_code},
            ],
            "group_propagation": {
                "create_group_status": group.status_code,
                "group_id": group_id,
                "add_user_status": added.status_code,
                "query_after_add_status": with_group_query.status_code,
                "context_after_add_status": with_group_context.status_code,
                "remove_user_status": removed.status_code,
                "query_after_remove_status": removed_group_query.status_code,
            },
        },
    )
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_mcp_auth_uses_idam_middleware_for_client_key(tmp_path):
    from src.servers.mcp.mcp_server_sse import MCPServerSSE

    service_key = "sk_live_w28a723_mcp_service_key"
    config = {
        "mcp_server.host": "127.0.0.1",
        "mcp_server.port": 8042,
        "mcp_server.tls": False,
        "mcp_server.api_base_url": "http://localhost:8040",
        "mcp_server.request_timeout": 5,
        "mcp_server.proxy_verify_tls": True,
        "mcp_server.healthcheck_timeout_seconds": 1,
        "mcp_server.poll_interval_seconds": 0.1,
        "mcp_server.require_client_api_key": True,
        "mcp_server.client_api_key_header": "X-API-Key",
        "mcp_server.transport": "http_jsonrpc",
        "api_server.api_key": service_key,
        "mcp_server.api_key": service_key,
        "db.server_db_uri": f"sqlite3://{tmp_path / 'mcp-auth.db'}",
        "web_server.username": "admin",
        "web_server.password": "AdminPass!723C",
        "app.certificate": "certificates/cert.pem",
        "app.key": "certificates/key.pem",
        "app.server_name": "localhost",
        "log.level": "INFO",
    }
    server = MCPServerSSE(config)
    client = TestClient(server.app)

    anonymous = client.get("/mcp/tools")
    bad_key = client.get("/mcp/tools", headers={"X-API-Key": "sk_live_bad"})
    service_key_response = client.get("/mcp/tools", headers={"X-API-Key": service_key})
    assert anonymous.status_code == 401
    assert bad_key.status_code == 401
    assert service_key_response.status_code == 200

    unbound_user = server._idam_user_manager.create_user(
        username="w28a723_mcp_unbound_user",
        name="W28A 723 MCP Unbound User",
        email="w28a723-mcp-unbound@example.local",
        password="McpUserPass!723U",
        groups=[],
        enforce_password_policy=False,
    )
    unbound_key = server._idam_api_key_manager.create_api_key(
        int(unbound_user.id),
        name="mcp unbound runtime",
        groups=[],
    )
    assert unbound_key.plain_key
    unbound_key_response = client.get("/mcp/tools", headers={"X-API-Key": unbound_key.plain_key})
    assert unbound_key_response.status_code == 403

    user = server._idam_user_manager.create_user(
        username="w28a723_mcp_user",
        name="W28A 723 MCP User",
        email="w28a723-mcp@example.local",
        password="McpUserPass!723A",
        groups=["default"],
        enforce_password_policy=False,
    )
    api_key = server._idam_api_key_manager.create_api_key(
        int(user.id),
        name="mcp runtime",
        groups=["default"],
    )
    assert api_key.plain_key
    user_key_response = client.get("/mcp/tools", headers={"X-API-Key": api_key.plain_key})
    assert user_key_response.status_code == 200
    assert server._idam_api_key_manager.revoke_api_key(int(api_key.id)) is True
    revoked_key_response = client.get("/mcp/tools", headers={"X-API-Key": api_key.plain_key})
    assert revoked_key_response.status_code == 401
    _write_proof(
        "mcp-authcontextmiddleware-rbac-matrix",
        {
            "source_control": "cloud_dog_idam.api.fastapi.middleware.AuthContextMiddleware",
            "matrix": [
                {"surface": "GET /mcp/tools", "case": "A anonymous", "expected": 401, "observed": anonymous.status_code},
                {"surface": "GET /mcp/tools", "case": "bad key", "expected": 401, "observed": bad_key.status_code},
                {"surface": "GET /mcp/tools", "case": "B authenticated unbound", "expected": 403, "observed": unbound_key_response.status_code},
                {"surface": "GET /mcp/tools", "case": "service admin", "expected": 200, "observed": service_key_response.status_code},
                {"surface": "GET /mcp/tools", "case": "C group-bound user API key", "expected": 200, "observed": user_key_response.status_code},
                {"surface": "GET /mcp/tools", "case": "D revoked key", "expected": 401, "observed": revoked_key_response.status_code},
            ],
        },
    )
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_a2a_http_and_websocket_actions_enforce_idam_actor_rbac(tmp_path):
    from src.servers.a2a.a2a_server import A2AServer

    service_key = "sk_live_w28a723_a2a_service_key"
    config = {
        "a2a_server.host": "127.0.0.1",
        "a2a_server.port": 8043,
        "a2a_server.tls": False,
        "a2a_server.api_base_url": "http://localhost:8040",
        "a2a_server.request_timeout": 5,
        "a2a_server.max_retries": 1,
        "a2a_server.proxy_verify_tls": True,
        "a2a_server.healthcheck_timeout_seconds": 1,
        "a2a_server.poll_interval_seconds": 0.1,
        "a2a_server.config_event_file": str(tmp_path / "a2a-events.jsonl"),
        "a2a_server.require_client_api_key": True,
        "a2a_server.client_api_key_header": "X-API-Key",
        "api_server.api_key": service_key,
        "db.server_db_uri": f"sqlite3://{tmp_path / 'a2a-auth.db'}",
        "web_server.username": "admin",
        "web_server.password": "AdminPass!723D",
        "app.certificate": "certificates/cert.pem",
        "app.key": "certificates/key.pem",
        "app.server_name": "localhost",
    }
    server = A2AServer(config)
    client = TestClient(server.app)

    anonymous = client.post("/a2a/tasks", json={"id": "anon", "skill_id": "health"})
    bad_key = client.post(
        "/a2a/tasks",
        headers={"X-API-Key": "sk_live_bad_a2a"},
        json={"id": "bad", "skill_id": "health"},
    )
    service_admin = client.post(
        "/a2a/tasks",
        headers={"X-API-Key": service_key},
        json={"id": "admin", "skill_id": "health"},
    )
    assert anonymous.status_code == 401
    assert bad_key.status_code == 401
    assert service_admin.status_code == 200

    unbound_user = server.user_manager.create_user(
        username="w28a723_a2a_unbound",
        name="W28A 723 A2A Unbound",
        email="w28a723-a2a-unbound@example.local",
        password="A2aUserPass!723A",
        groups=[],
        enforce_password_policy=False,
    )
    unbound_key = server.api_key_manager.create_api_key(int(unbound_user.id), name="a2a unbound", groups=[])
    unbound_response = client.post(
        "/a2a/tasks",
        headers={"X-API-Key": unbound_key.plain_key},
        json={"id": "unbound", "skill_id": "health"},
    )
    assert unbound_response.status_code == 403

    bound_user = server.user_manager.create_user(
        username="w28a723_a2a_bound",
        name="W28A 723 A2A Bound",
        email="w28a723-a2a-bound@example.local",
        password="A2aUserPass!723B",
        groups=["default"],
        enforce_password_policy=False,
    )
    bound_key = server.api_key_manager.create_api_key(int(bound_user.id), name="a2a bound", groups=["default"])
    bound_response = client.post(
        "/a2a/tasks",
        headers={"X-API-Key": bound_key.plain_key},
        json={"id": "bound", "skill_id": "health"},
    )
    assert bound_response.status_code == 200

    expired_key = server.api_key_manager.create_api_key(
        int(bound_user.id),
        name="a2a expired",
        groups=["default"],
        expires_at=datetime.now(timezone.utc) - timedelta(seconds=5),
    )
    expired_response = client.post(
        "/a2a/tasks",
        headers={"X-API-Key": expired_key.plain_key},
        json={"id": "expired", "skill_id": "health"},
    )
    assert expired_response.status_code == 401

    assert server.api_key_manager.revoke_api_key(int(bound_key.id)) is True
    revoked_response = client.post(
        "/a2a/tasks",
        headers={"X-API-Key": bound_key.plain_key},
        json={"id": "revoked", "skill_id": "health"},
    )
    assert revoked_response.status_code == 401

    with client.websocket_connect("/ws", headers={"X-API-Key": service_key}) as websocket:
        websocket.send_json({"action": "ping"})
        websocket_ok = websocket.receive_json()
    assert websocket_ok["status"] == "success"

    with client.websocket_connect("/ws", headers={"X-API-Key": unbound_key.plain_key}) as websocket:
        with pytest.raises(WebSocketDisconnect) as disconnected:
            websocket.receive_json()
    assert disconnected.value.code == 4403

    _write_proof(
        "a2a-idam-rbac-matrix",
        {
            "source_control": [
                "cloud_dog_idam.api.fastapi.middleware.AuthContextMiddleware",
                "src.auth.permissions.has_permission -> cloud_dog_idam.rbac.engine.RBACEngine",
            ],
            "matrix": [
                {"surface": "POST /a2a/tasks", "case": "A anonymous", "expected": 401, "observed": anonymous.status_code},
                {"surface": "POST /a2a/tasks", "case": "bad key", "expected": 401, "observed": bad_key.status_code},
                {"surface": "POST /a2a/tasks", "case": "B authenticated unbound", "expected": 403, "observed": unbound_response.status_code},
                {"surface": "POST /a2a/tasks", "case": "C service admin", "expected": 200, "observed": service_admin.status_code},
                {"surface": "POST /a2a/tasks", "case": "C group-bound user", "expected": 200, "observed": bound_response.status_code},
                {"surface": "POST /a2a/tasks", "case": "D expired key", "expected": 401, "observed": expired_response.status_code},
                {"surface": "POST /a2a/tasks", "case": "D revoked key", "expected": 401, "observed": revoked_response.status_code},
                {"surface": "WS /ws", "case": "C service admin ping", "expected": "success", "observed": websocket_ok["status"]},
                {"surface": "WS /ws", "case": "B authenticated unbound", "expected": 4403, "observed": disconnected.value.code},
            ],
        },
    )
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_platform_package_public_imports_and_version_metadata():
    import cloud_dog_api_kit
    import cloud_dog_idam
    from cloud_dog_api_kit.a2a.card import A2ASkill, create_a2a_card_router
    from cloud_dog_idam.api.fastapi.middleware import AuthContextMiddleware
    from cloud_dog_idam.rbac.engine import RBACEngine

    api_kit_version = importlib.metadata.version("cloud_dog_api_kit")
    idam_version = importlib.metadata.version("cloud_dog_idam")
    try:
        sql_agent_version = importlib.metadata.version("sql-agent-mcp-server")
    except importlib.metadata.PackageNotFoundError:
        pyproject_text = (Path(__file__).resolve().parents[3] / "pyproject.toml").read_text()
        sql_agent_version = re.search(r'^version = "([^"]+)"', pyproject_text, re.MULTILINE).group(1)
    assert callable(create_a2a_card_router)
    assert A2ASkill(id="health", name="Health", description="Health").id == "health"
    assert AuthContextMiddleware is not None
    assert RBACEngine(role_permissions={"analyst": {"sql.read"}}).get_effective_permissions("unknown") == set()
    _write_proof(
        "platform-package-public-imports-and-version-metadata",
        {
            "cloud_dog_api_kit": {
                "version": api_kit_version,
                "module_file": getattr(cloud_dog_api_kit, "__file__", ""),
                "public_api": "cloud_dog_api_kit.a2a.card.create_a2a_card_router",
            },
            "cloud_dog_idam": {
                "version": idam_version,
                "module_file": getattr(cloud_dog_idam, "__file__", ""),
                "public_api": "cloud_dog_idam.api.fastapi.middleware.AuthContextMiddleware",
            },
            "sql_agent_mcp_server": {
                "version": sql_agent_version,
                "public_import": "src.auth.APIKeyManager",
            },
        },
    )
