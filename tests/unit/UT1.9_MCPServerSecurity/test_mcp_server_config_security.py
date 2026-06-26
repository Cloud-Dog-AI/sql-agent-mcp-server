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
UT1.9 - MCP Server Security Configuration Tests

Unit-level checks (no real server/network):
- MCPServerSSE exposes required tools/resources per requirements
- MCPServerSSE enforces presence of critical config keys (no hardcoded fallbacks)
- MCP -> API proxy auth always uses server-side API key
"""

import tempfile
import uuid
from pathlib import Path

import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.mcp, pytest.mark.fast]



class _Req:
    """Minimal request stub with headers mapping for unit tests."""

    def __init__(self, headers=None):
        self.headers = headers or {}


def _base_cfg():
    # Minimal config payload required to construct MCPServerSSE.
    # Values are placeholders for unit tests only.
    auth_db = Path(tempfile.gettempdir()) / f"sql_agent_ut19_auth_{uuid.uuid4().hex}.db"
    return {
        "mcp_server.host": "0.0.0.0",
        "mcp_server.port": 8042,
        "mcp_server.tls": False,
        "mcp_server.api_base_url": "http://localhost:8040",
        "mcp_server.request_timeout": 5,
        "mcp_server.proxy_verify_tls": True,
        "mcp_server.healthcheck_timeout_seconds": 1,
        "mcp_server.poll_interval_seconds": 0.1,
        "mcp_server.require_client_api_key": True,
        "mcp_server.client_api_key_header": "X-API-Key",
        "api_server.api_key": "api-key-main",
        "mcp_server.api_key": "api-key-mcp-fallback",
        "db.server_db_uri": f"sqlite3://{auth_db}",
        "web_server.username": "admin",
        "web_server.password": "AdminPass!12345",
        "app.certificate": "certificates/cert.pem",
        "app.key": "certificates/key.pem",
        "app.server_name": "localhost",
        "log.level": "INFO",
    }
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("CS-013")


def test_mcp_server_sse_tools_catalog_includes_required():
    from src.servers.mcp.mcp_server_sse import MCPServerSSE

    s = MCPServerSSE(_base_cfg())
    tools = s._tools_catalog()
    names = {t.get("name") for t in tools if isinstance(t, dict)}
    required = {"query_database", "get_context", "get_schema", "list_tables", "get_table_details", "clear_history"}
    assert required.issubset(names)
    ps95_required = {
        "query_database_long",
        "query_database_async",
        "query_database_async_blocking",
        "context_rebuild_async",
        "context_rebuild_async_blocking",
    }
    assert ps95_required.issubset(names)

    # W28A-227: query_database schema must NOT expose wait to LLM callers
    q = next(t for t in tools if isinstance(t, dict) and t.get("name") == "query_database")
    props = (q.get("inputSchema") or {}).get("properties") or {}
    assert "wait" not in props, "wait must not be in query_database schema (W28A-227)"
    assert "question" in props
    assert "use_history" in props

    q_async = next(t for t in tools if isinstance(t, dict) and t.get("name") == "query_database_async")
    assert "wait" not in ((q_async.get("inputSchema") or {}).get("properties") or {})
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("CS-014")


def test_mcp_server_sse_ps95_sync_classes_and_budgets():
    from src.servers.mcp.mcp_server_sse import MCPServerSSE

    cfg = _base_cfg()
    cfg["query.sync_budget_seconds"] = 50
    cfg["query.long_sync_budget_seconds"] = 480
    s = MCPServerSSE(cfg)
    registry = s._tool_registry()

    assert registry["query_database"]["sync_class"] == "sync-default"
    assert registry["query_database"]["sync_budget_seconds"] == 50
    assert registry["query_database_long"]["sync_class"] == "sync-with-progress"
    assert registry["query_database_long"]["sync_budget_seconds"] == 480
    assert registry["query_database_async"]["sync_class"] == "async-only"
    assert registry["context_rebuild_async"]["sync_class"] == "async-only"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("CS-015")


def test_mcp_server_sse_resources_catalog_includes_required():
    from src.servers.mcp.mcp_server_sse import MCPServerSSE

    s = MCPServerSSE(_base_cfg())
    resources = s._resources_catalog()
    uris = {r.get("uri") for r in resources if isinstance(r, dict)}
    assert {"schema://", "context://", "tables://"}.issubset(uris)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_mcp_server_sse_requires_critical_config_keys():
    from src.servers.mcp.mcp_server_sse import MCPServerSSE

    cfg = _base_cfg()
    cfg.pop("mcp_server.client_api_key_header")
    with pytest.raises(RuntimeError):
        MCPServerSSE(cfg)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_mcp_server_sse_requires_proxy_api_key():
    from src.servers.mcp.mcp_server_sse import MCPServerSSE

    cfg = _base_cfg()
    cfg["api_server.api_key"] = ""
    cfg["mcp_server.api_key"] = ""
    with pytest.raises(RuntimeError):
        MCPServerSSE(cfg)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_mcp_server_sse_proxy_headers_use_server_api_key_when_client_auth_disabled():
    from src.servers.mcp.mcp_server_sse import MCPServerSSE

    cfg = _base_cfg()
    cfg["mcp_server.require_client_api_key"] = False
    cfg["api_server.api_key"] = "server-api-key"
    cfg["mcp_server.api_key"] = "other-key"
    s = MCPServerSSE(cfg)

    headers, missing = s._build_proxy_headers(_Req(headers={}))
    assert missing is None
    assert headers["X-API-Key"] == "server-api-key"
    assert headers["X-Client-API-Key"] == "server-api-key"
    assert headers["X-Request-Source"] == "mcp"

    headers, missing = s._build_proxy_headers(_Req(headers={"X-Client-API-Key": "X-API-Key"}))
    assert missing is None
    assert headers["X-Client-API-Key"] == "server-api-key"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_mcp_server_sse_proxy_headers_require_client_key_when_enabled():
    from src.servers.mcp.mcp_server_sse import MCPServerSSE

    cfg = _base_cfg()
    cfg["mcp_server.require_client_api_key"] = True
    s = MCPServerSSE(cfg)

    headers, missing = s._build_proxy_headers(_Req(headers={}))
    assert headers is None
    assert "Missing required header" in str(missing)

    headers_ok, missing_ok = s._build_proxy_headers(_Req(headers={"X-API-Key": "client-key"}))
    assert missing_ok is None
    assert headers_ok["X-API-Key"] == "api-key-main"
    assert headers_ok["X-Client-API-Key"] == "client-key"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_mcp_server_sse_tools_catalog_includes_admin_config_tools():
    from src.servers.mcp.mcp_server_sse import MCPServerSSE

    s = MCPServerSSE(_base_cfg())
    names = {tool.get("name") for tool in s._tools_catalog() if isinstance(tool, dict)}
    required = {
        "admin_list_profiles",
        "admin_create_profile",
        "admin_update_profile",
        "admin_delete_profile",
        "admin_list_users",
        "admin_create_user",
        "admin_list_groups",
        "admin_create_group",
        "admin_update_group",
        "admin_delete_group",
        "admin_list_api_keys",
        "admin_create_api_key",
        "admin_revoke_api_key",
    }
    assert required.issubset(names)
