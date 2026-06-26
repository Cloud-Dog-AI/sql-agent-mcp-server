"""Focused tests for W28D-442B: profile selector and API key authorization."""

import pytest
from unittest.mock import MagicMock, patch
from types import SimpleNamespace

from src.auth.storage_models import APIKeyProfileRecord, DBProfileRecord, AUTH_TABLES


class TestAPIKeyProfileRecord:
    """Verify the junction table model exists and is registered."""
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")

    def test_table_name(self):
        assert APIKeyProfileRecord.__tablename__ == "api_key_profiles"
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")

    def test_primary_keys(self):
        cols = {c.name for c in APIKeyProfileRecord.__table__.primary_key.columns}
        assert cols == {"api_key_id", "profile_id"}
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")

    def test_registered_in_auth_tables(self):
        table_names = [t.name for t in AUTH_TABLES]
        assert "api_key_profiles" in table_names


class TestProfileManagerGetByName:
    """Verify get_profile_by_name method."""
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")

    def test_has_get_profile_by_name(self):
        from src.config.profile_manager import ProfileManager
        assert hasattr(ProfileManager, "get_profile_by_name")


class TestQueryDatabaseSchemaProfile:
    """Verify query_database MCP tool schema includes profile."""
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")

    def test_tools_catalog_has_profile(self):
        from src.servers.mcp.mcp_server_sse import MCPServerSSE
        config = MagicMock()
        config.get = MagicMock(return_value=None)
        logger = MagicMock()

        # MCPServerSSE.__init__ needs proxy_api_key; patch to avoid config
        with patch.object(MCPServerSSE, "__init__", lambda self, *a, **kw: None):
            server = MCPServerSSE.__new__(MCPServerSSE)
            catalog = MCPServerSSE._tools_catalog(server)

        qdb = next((t for t in catalog if t["name"] == "query_database"), None)
        assert qdb is not None, "query_database tool not found"
        props = qdb["inputSchema"]["properties"]
        assert "profile" in props, "profile property not in schema"
        assert props["profile"]["type"] == "string"
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")

    def test_admin_profile_tools_exist(self):
        from src.servers.mcp.mcp_server_sse import MCPServerSSE

        with patch.object(MCPServerSSE, "__init__", lambda self, *a, **kw: None):
            server = MCPServerSSE.__new__(MCPServerSSE)
            catalog = MCPServerSSE._tools_catalog(server)

        tool_names = [t["name"] for t in catalog]
        assert "admin_list_api_key_profiles" in tool_names
        assert "admin_bind_api_key_profile" in tool_names
        assert "admin_unbind_api_key_profile" in tool_names
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")

    def test_handlers_registered(self):
        from src.servers.mcp.mcp_server_sse import MCPServerSSE
        handlers = MCPServerSSE._HANDLERS
        assert "admin_list_api_key_profiles" in handlers
        assert "admin_bind_api_key_profile" in handlers
        assert "admin_unbind_api_key_profile" in handlers
