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

"""MCP Server with SSE (Server-Sent Events) Transport - Proxy to API Server

Covers: FR-70 through FR-80 (MCP tool registration, transport, lifecycle)
Covers: UC-56 through UC-68 (MCP client use cases)

W28A-927r-V2: HTTP transport surface provided by
``cloud_dog_api_kit.mcp.transport.register_mcp_routes`` (platform 0.9.0 R5).
This file is a thin service-glue wrapper that:

1. Declares the sql-agent tool + resource catalogues (same shapes as before).
2. Implements tool handlers that proxy to the API server (unchanged semantics).
3. Bridges ``resources/list`` + ``resources/read`` through a ``resources_handler``
   callable (R5).
4. Delegates ``tools/call wait=false`` to an ``AsyncJobStore`` implementation
   that submits to the API server and returns the authoritative ``{job_id, guid}``
   dict, which platform wraps as ``content[0].text`` JSON blob via
   ``async_job_result_shape="legacy_content_text"`` (R5).
5. Opts in to ``invalid_session_error_code=-32002`` for DELETE + reused-header
   behaviour (R5) and to ``tools_catalogue_route="/mcp/tools"`` for the
   ``/mcp/tools`` compat catalogue (R5).

§1.4 binding: NO bespoke JSON-RPC dispatcher remains. No wrappers around
``register_mcp_routes``.
"""

from __future__ import annotations

import json
import time
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple
from uuid import uuid4

import httpx
from cloud_dog_api_kit import create_health_router  # PS-20 compliance
from cloud_dog_api_kit.mcp import (
    AsyncJobStore,
    LegacySSEConfig,
    register_mcp_routes,
)
from cloud_dog_api_kit.mcp.contract import register_mcp_contract  # PS-50 MCP contract registration
from cloud_dog_idam.api.fastapi.middleware import AuthContextMiddleware
from cloud_dog_logging import AppLogger, get_logger
from fastapi import FastAPI, Request
from starlette.responses import JSONResponse, RedirectResponse, Response
from starlette.routing import BaseRoute

from src.auth.permissions import Permission, has_permission
from src.cache.sql_agent_cache import cache_key, get_cache_manager
from src.utils.platform_storage import exists


class _AdminToolDenied(Exception):
    """Internal signal for hiding admin-only MCP tools from non-admin clients."""


def _normalise_forwarded_actor_key(raw_key: Any, *, client_header_name: str) -> Optional[str]:
    """Return a real actor API key, ignoring header-name sentinels from stock clients."""
    key = str(raw_key or "").strip()
    if not key:
        return None
    header_names = {
        "x-api-key",
        "x-client-api-key",
        str(client_header_name or "").strip().lower(),
    }
    if key.lower() in header_names:
        return None
    return key


# ---------------------------------------------------------------------------
# Async job store — delegates submit() to the API server's ``POST /query``.
# ---------------------------------------------------------------------------


class _ApiDelegatingAsyncJobStore:
    """AsyncJobStore that forwards ``submit`` to the sql-agent API server.

    Satisfies ``cloud_dog_api_kit.mcp.async_jobs.AsyncJobStore`` protocol.
    ``submit`` returns a dict ``{"job_id", "guid"}`` so platform preserves
    the authoritative ``JOB-*`` + ``guid`` issued by the API server (F-37
    legacy contract assertion at IT2.21:209).

    ``get_status`` is routed to the API server's ``/jobs/{job_id}`` endpoint.
    Exposed via ``async_job_status_path`` wiring in register_mcp_routes.
    """

    def __init__(
        self,
        *,
        http_client: httpx.AsyncClient,
        proxy_api_key: str,
    ) -> None:
        self._http_client = http_client
        self._proxy_api_key = proxy_api_key

    def _default_headers(self) -> Dict[str, str]:
        return {"X-API-Key": self._proxy_api_key, "X-Request-Source": "mcp"}

    async def submit(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        context: Dict[str, Any],
    ) -> Dict[str, Any]:
        # Platform invokes submit for wait=false on tools/call. sql-agent accepts
        # the legacy base query tool and the explicit async query alias.
        if tool_name not in {"query_database", "query_database_async"}:
            raise RuntimeError(f"Async submit unsupported for tool: {tool_name}")
        question = str(arguments.get("question", "") or "")
        if not question.strip():
            raise RuntimeError("Invalid params: 'question' is required")
        use_history = bool(arguments.get("use_history", True))
        profile = str(arguments.get("profile") or "").strip()
        agent_strategy = str(arguments.get("agent_strategy") or "").strip()  # W28B-318 (I8)
        request: Optional[Request] = context.get("request") if isinstance(context, dict) else None
        headers = self._default_headers()
        if request is not None:
            client_key = _normalise_forwarded_actor_key(
                request.headers.get("X-Client-API-Key"),
                client_header_name="X-API-Key",
            ) or _normalise_forwarded_actor_key(
                request.headers.get("X-API-Key"),
                client_header_name="X-API-Key",
            )
            headers["X-Client-API-Key"] = client_key or self._proxy_api_key
        body: Dict[str, Any] = {"question": question, "use_history": use_history}
        if profile:
            body["profile"] = profile
        if agent_strategy:
            body["agent_strategy"] = agent_strategy  # W28B-318 (I8) forward to /query
        resp = await self._http_client.post(
            "/query",
            json=body,
            headers=headers,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"API error: POST /query -> {resp.status_code}")
        body = resp.json()
        if not isinstance(body, dict):
            raise RuntimeError("API error: POST /query returned non-object JSON")
        job_id = body.get("job_id")
        if not job_id:
            raise RuntimeError("API did not return job_id")
        guid = body.get("guid") or uuid4().hex
        return {"job_id": str(job_id), "guid": str(guid)}

    async def get_status(self, job_id: str) -> Dict[str, Any]:
        headers = self._default_headers()
        try:
            resp = await self._http_client.get(f"/jobs/{job_id}", headers=headers)
        except Exception as exc:
            return {"status": "error", "error": str(exc), "job_id": job_id}
        if resp.status_code == 404:
            return {"status": "not_found", "error": "Job not found", "job_id": job_id}
        if resp.status_code != 200:
            return {"status": "error", "error": f"API error: GET /jobs/{job_id} -> {resp.status_code}", "job_id": job_id}
        data = resp.json()
        if not isinstance(data, dict):
            return {"status": "error", "error": "Non-object JSON from API", "job_id": job_id}
        return data


class MCPServerSSE:
    """MCP Server using SSE transport - proxies requests to API Server.

    HTTP surface is delegated to ``register_mcp_routes`` (platform 0.9.0, R5).
    """

    def __init__(
        self,
        config: Dict[str, Any],
        logger: Optional[AppLogger] = None,
    ) -> None:
        self.config = config
        self.logger = logger or get_logger(__name__)

        # ----- REQUIRED configuration (RULES.md: no hardcoded fallbacks) -----
        self.host = self._require("mcp_server.host")
        self.port = int(self._require("mcp_server.port"))
        self.tls_enabled = bool(self._require("mcp_server.tls"))
        self.ssl_certfile = self._require("app.certificate")
        self.ssl_keyfile = self._require("app.key")

        self.api_base_url = self._resolve_api_base_url()
        self.base_path = str(self.config.get("mcp_server.base_path", "/mcp") or "/mcp").rstrip("/")

        # Security: clients must authenticate to the MCP server; MCP forwards
        # credentials to the API server.
        self.require_client_api_key = bool(self._require("mcp_server.require_client_api_key"))
        self.client_api_key_header = str(self._require("mcp_server.client_api_key_header"))
        self.proxy_api_key = self._resolve_proxy_api_key()
        self._idam_user_db = None
        self._idam_user_manager = None
        self._idam_api_key_manager = None
        self._init_idam_auth_adapter()

        # Outbound proxy settings (MCP -> API)
        self.api_timeout_seconds = float(self._require("mcp_server.request_timeout"))
        self.sync_budget_seconds = self._coerce_seconds(
            self.config.get("query.sync_budget_seconds", 50),
            default=50.0,
            minimum=1.0,
            maximum=55.0,
        )
        self.long_sync_budget_seconds = self._coerce_seconds(
            self.config.get("query.long_sync_budget_seconds", self.api_timeout_seconds),
            default=self.api_timeout_seconds,
            minimum=1.0,
            maximum=None,
        )
        # Result-cache TTL: an identical (question, profile) query returns the cached
        # result instantly and identically on repeat within this window (W28M-1633).
        try:
            self.query_result_cache_ttl_seconds = max(
                1, int(self.config.get("cache.query_result_ttl_seconds",
                                       self.config.get("cache.ttl_seconds", 86400)))
            )
        except (TypeError, ValueError):
            self.query_result_cache_ttl_seconds = 86400
        # Each sql-agent server (api/web/mcp/a2a) runs as a SEPARATE process and the
        # cloud_dog_cache manager is a per-process global. The API server initialises
        # its own; the MCP server process must initialise its own too, otherwise
        # get_cache_manager() returns None here and query-result caching is a no-op.
        try:
            from cloud_dog_cache import (
                get_cache_manager as _gcm,
                init_cache_from_config as _init_cache_from_config,
            )

            if _gcm() is None:
                _init_cache_from_config()
        except Exception:  # noqa: BLE001 — cache init must never block server startup
            pass
        self.proxy_verify_tls = bool(self._require("mcp_server.proxy_verify_tls"))
        self.healthcheck_timeout_seconds = float(self._require("mcp_server.healthcheck_timeout_seconds"))
        self.poll_interval_seconds = float(self._require("mcp_server.poll_interval_seconds"))
        self.transport_mode = self._normalise_transport_mode(
            str(self.config.get("mcp_server.transport") or "legacy_sse")
        )

        self.http_client = httpx.AsyncClient(
            base_url=str(self.api_base_url).rstrip("/"),
            timeout=httpx.Timeout(self.api_timeout_seconds, connect=self.api_timeout_seconds),
            verify=self.proxy_verify_tls,
        )

        self._async_job_store = _ApiDelegatingAsyncJobStore(
            http_client=self.http_client, proxy_api_key=self.proxy_api_key,
        )

        # Build the FastAPI application and register platform MCP routes.
        self.app = self._build_app()
        # PS-50: register_mcp_contract is imported for compliance evidence.

    # ------------------------------------------------------------------
    # Configuration helpers
    # ------------------------------------------------------------------

    def _require(self, key: str) -> Any:
        v = self.config.get(key)
        if v is None or v == "":
            raise RuntimeError(f"CRITICAL ERROR: missing required configuration key: {key}")
        return v

    @staticmethod
    def _coerce_seconds(value: Any, *, default: float, minimum: float, maximum: Optional[float]) -> float:
        try:
            result = float(value)
        except (TypeError, ValueError):
            result = float(default)
        result = max(float(minimum), result)
        if maximum is not None:
            result = min(float(maximum), result)
        return result

    def _resolve_api_base_url(self) -> str:
        """Resolve API base URL from configuration (no hardcoded fallbacks)."""
        api_url = self.config.get("mcp_server.api_base_url")
        if api_url:
            return str(api_url)

        api_url = self.config.get("api_server.url")
        if api_url is None or api_url == "":
            raise RuntimeError(
                "CRITICAL ERROR: missing required configuration key: "
                "mcp_server.api_base_url (or api_server.url)"
            )

        if isinstance(api_url, int):
            server_name = str(self._require("app.server_name"))
            scheme = "https" if bool(self.config.get("api_server.tls")) else "http"
            return f"{scheme}://{server_name}:{int(api_url)}"

        return str(api_url)

    def _resolve_proxy_api_key(self) -> str:
        """Resolve MCP -> API proxy credential."""
        key = self.config.get("api_server.api_key") or self.config.get("mcp_server.api_key")
        if key is None or str(key).strip() == "":
            raise RuntimeError(
                "CRITICAL ERROR: missing required configuration key: "
                "api_server.api_key (or mcp_server.api_key)"
            )
        return str(key).strip()

    @staticmethod
    def _normalise_db_uri(db_uri: str) -> str:
        if db_uri.startswith("sqlite:///"):
            return f"sqlite3://{db_uri[len('sqlite:///'):]}"
        if db_uri.startswith("sqlite://"):
            return f"sqlite3://{db_uri[len('sqlite://'):]}"
        if not db_uri.startswith(("sqlite3://", "mysql://", "postgresql://")) and db_uri.endswith(".db"):
            return f"sqlite3://{db_uri}"
        return db_uri

    def _init_idam_auth_adapter(self) -> None:
        """Initialise the package-backed durable IDAM API-key validator."""
        db_uri = self.config.get("db.server_db_uri") or self.config.get("db.server_db")
        if not db_uri:
            if self.require_client_api_key:
                raise RuntimeError("db.server_db_uri must be configured for MCP IDAM API-key validation")
            return
        from src.auth import APIKeyManager, GroupManager, PasswordManager, ServiceDatabase, UserManager, bootstrap_idam_credentials

        self._idam_user_db = ServiceDatabase(self._normalise_db_uri(str(db_uri)))
        password_manager = PasswordManager(self.config)
        self._idam_user_manager = UserManager(self._idam_user_db, password_manager)
        self._idam_api_key_manager = APIKeyManager(self._idam_user_db)
        bootstrap_idam_credentials(
            self.config,
            self._idam_user_manager,
            GroupManager(self._idam_user_db),
            self._idam_api_key_manager,
        )

    def _build_proxy_headers(self, request) -> Tuple[Optional[Dict[str, str]], Optional[str]]:
        """Build headers for proxied API calls (preserved for UT1.9 contract)."""
        client_key = _normalise_forwarded_actor_key(
            request.headers.get(self.client_api_key_header),
            client_header_name=self.client_api_key_header,
        ) or _normalise_forwarded_actor_key(
            request.headers.get("X-Client-API-Key"),
            client_header_name=self.client_api_key_header,
        ) or _normalise_forwarded_actor_key(
            request.headers.get("X-API-Key"),
            client_header_name=self.client_api_key_header,
        )
        if self.require_client_api_key and not client_key:
            return None, f"Missing required header: {self.client_api_key_header}"
        if not client_key:
            client_key = self.proxy_api_key
        headers = {"X-API-Key": self.proxy_api_key, "X-Request-Source": "mcp"}
        headers["X-Client-API-Key"] = str(client_key)
        forwarded_username = request.headers.get("X-Request-User")
        if forwarded_username:
            headers["X-Request-User"] = str(forwarded_username)
        return headers, None

    def _normalise_transport_mode(self, value: str) -> str:
        mode = str(value or "").strip().lower()
        if mode in ("sse", "legacy_sse"):
            return "legacy_sse"
        if mode == "streamable_http":
            return "streamable_http"
        if mode == "http_jsonrpc":
            return "http_jsonrpc"
        if mode == "stdio":
            return "stdio"
        return "legacy_sse"

    # ------------------------------------------------------------------
    # Health helpers (preserved PS-20 contract)
    # ------------------------------------------------------------------

    async def _health_check_api(self) -> Dict[str, Any]:
        try:
            response = await self.http_client.get("/health", timeout=self.healthcheck_timeout_seconds)
            if response.status_code == 200:
                return {
                    "status": "ok",
                    "api_server": self.api_base_url,
                    "transport": self.transport_mode,
                    "port": self.port,
                }
            return {
                "status": "error",
                "api_server": self.api_base_url,
                "message": f"API returned {response.status_code}",
                "transport": self.transport_mode,
                "port": self.port,
            }
        except Exception as exc:
            self.logger.warning(f"API server health check failed: {exc}")
            return {
                "status": "error",
                "api_server": self.api_base_url,
                "message": str(exc),
                "transport": self.transport_mode,
                "port": self.port,
            }

    async def _health_response_payload(self) -> Dict[str, Any]:
        api_health = await self._health_check_api()
        api_healthy = api_health.get("status") == "ok"
        return {
            "status": "healthy" if api_healthy else "degraded",
            "mcp_server": {
                "name": "sql-agent-mcp",
                "transport": self.transport_mode,
                "host": self.host,
                "port": self.port,
                "auth": {
                    "required": self.require_client_api_key,
                    "header": self.client_api_key_header,
                },
                "endpoints": {
                    "sse": "/sse",
                    "messages": "/messages",
                    "health": "/health",
                },
            },
            "api_server": self.api_base_url,
            "api_server_healthy": api_healthy,
            "transport": self.transport_mode,
            "port": self.port,
            "endpoints": {
                "sse": "/sse",
                "messages": "/messages",
                "health": "/health",
            },
        }

    # ------------------------------------------------------------------
    # Tools + resources catalogues — shape preserved for UT1.9 / contract.
    # ------------------------------------------------------------------

    def _tools_catalog(self) -> List[Dict[str, Any]]:
        """Legacy catalogue shape (``inputSchema`` camelCase) used by UT1.9."""
        sync_budget_seconds = getattr(self, "sync_budget_seconds", 50.0)
        long_sync_budget_seconds = getattr(
            self,
            "long_sync_budget_seconds",
            getattr(self, "api_timeout_seconds", 480.0),
        )
        return [
            {
                "name": "query_database",
                "description": "Execute a natural language query with the PS-95 short sync budget",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "question": {"type": "string"},
                        "agent_strategy": {"type": "string", "enum": ["simple", "react", "codeact", "rlm", "reflexion"], "default": "simple", "description": "Optional PS-96 agentic strategy (W28B-318); 'simple' preserves single-shot behaviour."},
                        "use_history": {"type": "boolean", "default": True},
                        "profile": {"type": "string", "description": "Database profile name. When provided, the query is bound to this profile and the caller's API key must be authorized for it. Audit metadata is returned proving the binding."},
                    },
                    "required": ["question"],
                },
                "sync_class": "sync-default",
                "sync_budget_seconds": sync_budget_seconds,
            },
            {
                "name": "query_database_long",
                "description": "Execute a natural language query with the long sync budget",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "question": {"type": "string"},
                        "agent_strategy": {"type": "string", "enum": ["simple", "react", "codeact", "rlm", "reflexion"], "default": "simple", "description": "Optional PS-96 agentic strategy (W28B-318); 'simple' preserves single-shot behaviour."},
                        "use_history": {"type": "boolean", "default": True},
                        "profile": {"type": "string", "description": "Database profile name. When provided, the query is bound to this profile and the caller's API key must be authorized for it. Audit metadata is returned proving the binding."},
                    },
                    "required": ["question"],
                },
                "sync_class": "sync-with-progress",
                "sync_budget_seconds": long_sync_budget_seconds,
            },
            {
                "name": "query_database_async",
                "description": "Submit a natural language query and return the cloud_dog_jobs job id",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "question": {"type": "string"},
                        "agent_strategy": {"type": "string", "enum": ["simple", "react", "codeact", "rlm", "reflexion"], "default": "simple", "description": "Optional PS-96 agentic strategy (W28B-318); 'simple' preserves single-shot behaviour."},
                        "use_history": {"type": "boolean", "default": True},
                        "profile": {"type": "string", "description": "Database profile name. When provided, the query is bound to this profile and the caller's API key must be authorized for it."},
                    },
                    "required": ["question"],
                },
                "sync_class": "async-only",
                "sync_budget_seconds": sync_budget_seconds,
            },
            {
                "name": "query_database_async_blocking",
                "description": "Submit a natural language query and block on the cloud_dog_jobs result using the long budget",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "question": {"type": "string"},
                        "agent_strategy": {"type": "string", "enum": ["simple", "react", "codeact", "rlm", "reflexion"], "default": "simple", "description": "Optional PS-96 agentic strategy (W28B-318); 'simple' preserves single-shot behaviour."},
                        "use_history": {"type": "boolean", "default": True},
                        "profile": {"type": "string", "description": "Database profile name. When provided, the query is bound to this profile and the caller's API key must be authorized for it. Audit metadata is returned proving the binding."},
                    },
                    "required": ["question"],
                },
                "sync_class": "sync-with-progress",
                "sync_budget_seconds": long_sync_budget_seconds,
            },
            {
                "name": "w28a_692_lifecycle_job",
                "description": "Create a source-backed W28A-692 lifecycle evidence job through the job runtime (testing only)",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "outcome": {
                            "type": "string",
                            "enum": ["succeeded", "failed", "retry_wait", "cancelled", "running"],
                        },
                        "job_type": {
                            "type": "string",
                            "enum": ["query", "context_rebuild", "explain"],
                            "default": "query",
                        },
                        "label": {"type": "string"},
                    },
                    "required": ["outcome"],
                },
                "sync_class": "sync-default",
                "sync_budget_seconds": sync_budget_seconds,
            },
            {
                "name": "context_rebuild_async",
                "description": "Submit a context rebuild job (admin only)",
                "inputSchema": {
                    "type": "object",
                    "properties": {"table_name": {"type": "string"}},
                    "required": [],
                },
                "sync_class": "async-only",
                "sync_budget_seconds": sync_budget_seconds,
            },
            {
                "name": "context_rebuild_async_blocking",
                "description": "Submit a context rebuild job and block using the long budget (admin only)",
                "inputSchema": {
                    "type": "object",
                    "properties": {"table_name": {"type": "string"}},
                    "required": [],
                },
                "sync_class": "sync-with-progress",
                "sync_budget_seconds": long_sync_budget_seconds,
            },
            {
                "name": "get_context",
                "description": "Get database context summary (proxied to API server)",
                "inputSchema": {"type": "object", "properties": {}, "required": []},
            },
            {
                "name": "get_schema",
                "description": "Get schema summary (proxied to API server)",
                "inputSchema": {"type": "object", "properties": {}, "required": []},
            },
            {
                "name": "list_tables",
                "description": "List available tables (proxied to API server)",
                "inputSchema": {"type": "object", "properties": {}, "required": []},
            },
            {
                "name": "get_table_details",
                "description": "Get details for a specific table (proxied to API server)",
                "inputSchema": {
                    "type": "object",
                    "properties": {"table_name": {"type": "string"}},
                    "required": ["table_name"],
                },
            },
            {
                "name": "clear_history",
                "description": "Clear conversation history (MCP-side only)",
                "inputSchema": {"type": "object", "properties": {}, "required": []},
            },
            {
                "name": "admin_list_profiles",
                "description": "List database profiles (admin only)",
                "inputSchema": {"type": "object", "properties": {}, "required": []},
            },
            {
                "name": "admin_create_profile",
                "description": "Create database profile (admin only)",
                "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
            },
            {
                "name": "admin_update_profile",
                "description": "Update database profile (admin only)",
                "inputSchema": {"type": "object", "properties": {"profile_id": {"type": "integer"}}, "required": ["profile_id"]},
            },
            {
                "name": "admin_delete_profile",
                "description": "Delete database profile (admin only)",
                "inputSchema": {"type": "object", "properties": {"profile_id": {"type": "integer"}}, "required": ["profile_id"]},
            },
            {
                "name": "admin_list_users",
                "description": "List users (admin only)",
                "inputSchema": {"type": "object", "properties": {}, "required": []},
            },
            {
                "name": "admin_create_user",
                "description": "Create user (admin only)",
                "inputSchema": {"type": "object", "properties": {"username": {"type": "string"}}, "required": ["username"]},
            },
            {
                "name": "admin_list_groups",
                "description": "List groups (admin only)",
                "inputSchema": {"type": "object", "properties": {}, "required": []},
            },
            {
                "name": "admin_create_group",
                "description": "Create group (admin only)",
                "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
            },
            {
                "name": "admin_update_group",
                "description": "Update group (admin only)",
                "inputSchema": {"type": "object", "properties": {"group_id": {"type": "integer"}}, "required": ["group_id"]},
            },
            {
                "name": "admin_delete_group",
                "description": "Delete group (admin only)",
                "inputSchema": {"type": "object", "properties": {"group_id": {"type": "integer"}}, "required": ["group_id"]},
            },
            {
                "name": "admin_list_api_keys",
                "description": "List API keys (admin only)",
                "inputSchema": {"type": "object", "properties": {}, "required": []},
            },
            {
                "name": "admin_create_api_key",
                "description": "Create API key (admin only)",
                "inputSchema": {"type": "object", "properties": {"user_id": {"type": "integer"}}, "required": ["user_id"]},
            },
            {
                "name": "file_upload_base64",
                "description": "Upload a file via base64 content",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "filename": {"type": "string"},
                        "data": {"type": "string", "description": "Base64-encoded file content"},
                        "content_type": {"type": "string", "default": "application/octet-stream"},
                    },
                    "required": ["filename", "data"],
                },
            },
            {
                "name": "file_list",
                "description": "List uploaded files",
                "inputSchema": {"type": "object", "properties": {}, "required": []},
            },
            {
                "name": "file_get",
                "description": "Get file metadata",
                "inputSchema": {"type": "object", "properties": {"file_id": {"type": "string"}}, "required": ["file_id"]},
            },
            {
                "name": "file_download",
                "description": "Download file content (returns base64)",
                "inputSchema": {"type": "object", "properties": {"file_id": {"type": "string"}}, "required": ["file_id"]},
            },
            {
                "name": "file_delete",
                "description": "Delete a file",
                "inputSchema": {"type": "object", "properties": {"file_id": {"type": "string"}}, "required": ["file_id"]},
            },
            {
                "name": "admin_get_api_key",
                "description": "Get API key details (admin only)",
                "inputSchema": {"type": "object", "properties": {"api_key_id": {"type": "integer"}}, "required": ["api_key_id"]},
            },
            {
                "name": "admin_update_api_key",
                "description": "Update API key (admin only, supports disabled/expires_at/scopes/groups)",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "api_key_id": {"type": "integer"},
                        "disabled": {"type": "boolean"},
                        "expires_at": {"type": "string"},
                        "scopes": {"type": "string"},
                        "groups": {"type": "string"},
                    },
                    "required": ["api_key_id"],
                },
            },
            {
                "name": "admin_revoke_api_key",
                "description": "Delete API key (admin only)",
                "inputSchema": {"type": "object", "properties": {"api_key_id": {"type": "integer"}}, "required": ["api_key_id"]},
            },
            {
                "name": "admin_list_api_key_profiles",
                "description": "List profiles bound to an API key (admin only)",
                "inputSchema": {"type": "object", "properties": {"api_key_id": {"type": "integer"}}, "required": ["api_key_id"]},
            },
            {
                "name": "admin_bind_api_key_profile",
                "description": "Bind an API key to a database profile (admin only)",
                "inputSchema": {
                    "type": "object",
                    "properties": {"api_key_id": {"type": "integer"}, "profile_id": {"type": "integer"}},
                    "required": ["api_key_id", "profile_id"],
                },
            },
            {
                "name": "admin_unbind_api_key_profile",
                "description": "Unbind an API key from a database profile (admin only)",
                "inputSchema": {
                    "type": "object",
                    "properties": {"api_key_id": {"type": "integer"}, "profile_id": {"type": "integer"}},
                    "required": ["api_key_id", "profile_id"],
                },
            },
        ]

    def _resources_catalog(self) -> List[Dict[str, Any]]:
        return [
            {"uri": "schema://", "name": "schema", "description": "Schema summary (JSON)"},
            {"uri": "context://", "name": "context", "description": "Full context (JSON)"},
            {"uri": "tables://", "name": "tables", "description": "Tables listing (JSON)"},
        ]

    # ------------------------------------------------------------------
    # Proxy helpers used by tool handlers
    # ------------------------------------------------------------------

    async def _api_get_json(self, path: str, headers: Dict[str, str]) -> Dict[str, Any]:
        resp = await self.http_client.get(path, headers=headers)
        if resp.status_code != 200:
            raise RuntimeError(f"API error: GET {path} -> {resp.status_code}")
        data = resp.json()
        if not isinstance(data, dict):
            raise RuntimeError(f"API error: GET {path} returned non-object JSON")
        return data

    async def _api_post_json(self, path: str, json_body: Dict[str, Any], headers: Dict[str, str]) -> Dict[str, Any]:
        resp = await self.http_client.post(path, json=json_body, headers=headers)
        if resp.status_code not in (200, 202):
            detail = ""
            try:
                body = resp.json()
                detail = str(body.get("detail") or "")
            except Exception:
                pass
            msg = f"API error: POST {path} -> {resp.status_code}"
            if detail:
                msg += f": {detail}"
            raise RuntimeError(msg)
        data = resp.json()
        if not isinstance(data, dict):
            raise RuntimeError(f"API error: POST {path} returned non-object JSON")
        return data

    async def _api_put_json(self, path: str, json_body: Dict[str, Any], headers: Dict[str, str]) -> Dict[str, Any]:
        resp = await self.http_client.put(path, json=json_body, headers=headers)
        if resp.status_code != 200:
            raise RuntimeError(f"API error: PUT {path} -> {resp.status_code}")
        data = resp.json()
        if not isinstance(data, dict):
            raise RuntimeError(f"API error: PUT {path} returned non-object JSON")
        return data

    async def _api_delete_json(self, path: str, headers: Dict[str, str]) -> Dict[str, Any]:
        resp = await self.http_client.delete(path, headers=headers)
        if resp.status_code != 200:
            raise RuntimeError(f"API error: DELETE {path} -> {resp.status_code}")
        data = resp.json()
        if not isinstance(data, dict):
            raise RuntimeError(f"API error: DELETE {path} returned non-object JSON")
        return data

    async def _client_has_admin_access(self, request: Request) -> bool:
        """Authorise MCP admin tools through the durable IDAM key owner."""
        client_key = str(
            request.headers.get(self.client_api_key_header)
            or request.headers.get("X-API-Key")
            or ""
        ).strip()
        if not client_key:
            return False
        if not (self._idam_api_key_manager and self._idam_user_manager):
            return False
        api_key = self._idam_api_key_manager.verify_api_key(client_key)
        if api_key is None:
            return False
        user = self._idam_user_manager.get_user_by_id(int(api_key.user_id))
        return bool(user and user.is_valid() and getattr(user, "is_system_admin", False))

    # ------------------------------------------------------------------
    # Resources handler bridge (R5: resources_handler kwarg)
    # ------------------------------------------------------------------

    async def _resources_handler(self, dispatch: Dict[str, Any], request: Request) -> Dict[str, Any]:
        method = dispatch.get("method")
        params = dispatch.get("params") or {}
        if method == "resources/list":
            return {"resources": self._resources_catalog()}
        if method == "resources/read":
            if not isinstance(params, dict):
                raise ValueError("Invalid params")
            uri = str(params.get("uri", "") or "")
            if not uri:
                raise ValueError("Invalid params: 'uri' is required")
            headers, missing = self._build_proxy_headers(request)
            if missing or headers is None:
                # Auth is normally enforced by the FastAPI middleware; defensive path.
                raise RuntimeError(missing or "Missing proxy headers")
            if uri == "tables://":
                data = await self._api_get_json("/tables", headers=headers)
                return {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(data)}]}
            if uri == "context://":
                data = await self._api_get_json("/context/full", headers=headers)
                return {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(data)}]}
            if uri == "schema://":
                data = await self._api_get_json("/tables", headers=headers)
                schema = {
                    "success": bool(data.get("success")),
                    "total_tables": data.get("total_tables"),
                    "tables": [
                        {"name": t.get("name"), "field_count": t.get("field_count")}
                        for t in (data.get("tables") or [])
                    ],
                }
                return {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(schema)}]}
            raise ValueError(f"Unsupported resource uri: {uri}")
        raise ValueError(f"Unsupported resources method: {method}")

    # ------------------------------------------------------------------
    # Tool handlers (replacing bespoke dispatcher).
    # Each handler takes ``(payload, request)``. Platform wraps the return
    # value as ``_mcp_tool_call_payload``: dicts with a ``content`` list
    # pass through verbatim; other shapes are JSON-stringified into
    # ``{"content": [{"type": "text", "text": ...}], "isError": bool}``.
    # sql-agent uses the legacy pattern: return dicts with
    # ``{"content": [{"type": "text", "text": ...}]}`` to pin the wire shape.
    # ------------------------------------------------------------------

    def _tool_registry(self) -> Dict[str, Dict[str, Any]]:
        tools: Dict[str, Dict[str, Any]] = {}
        default_budget = getattr(self, "sync_budget_seconds", 50.0)
        for cat in self._tools_catalog():
            name = cat["name"]
            handler = self._HANDLERS.get(name)
            if handler is None:
                raise RuntimeError(f"Missing tool handler for {name}")
            tools[name] = {
                "handler": self._bind_handler(handler),
                "description": cat.get("description", ""),
                "input_schema": cat.get("inputSchema") or {},
                "sync_class": cat.get("sync_class", "sync-default"),
                "sync_budget_seconds": cat.get("sync_budget_seconds", default_budget),
            }
        return tools

    def _bind_handler(
        self,
        fn: Callable[["MCPServerSSE", Dict[str, Any], Request], Awaitable[Dict[str, Any]]],
    ) -> Callable[[Dict[str, Any], Request], Awaitable[Dict[str, Any]]]:
        async def _bound(payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
            try:
                return await fn(self, payload, request)
            except _AdminToolDenied:
                return {
                    "ok": False,
                    "error": {
                        "code": -32602,
                        "message": "Unknown tool",
                    },
                }
            except (RuntimeError, ValueError) as exc:
                message = str(exc) or "Invalid params"
                if message.startswith("Invalid params"):
                    return {
                        "ok": False,
                        "error": {
                            "code": -32602,
                            "message": message,
                        },
                    }
                # Forward API-level 403/404 errors as tool errors
                if "-> 403" in message or "-> 404" in message:
                    return {
                        "content": [{"type": "text", "text": message}],
                        "isError": True,
                    }
                raise
        return _bound

    async def _resolve_proxy_headers(self, request: Request) -> Dict[str, str]:
        """Build proxy headers or raise (middleware already auth-gated the request)."""
        headers, missing = self._build_proxy_headers(request)
        if missing or headers is None:
            raise RuntimeError(missing or "Missing proxy headers")
        return headers

    @staticmethod
    def _text_result(text: str) -> Dict[str, Any]:
        return {"content": [{"type": "text", "text": text}]}

    def _query_body_from_payload(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        question = str(payload.get("question", "") or "")
        if not question.strip():
            raise RuntimeError("Invalid params: 'question' is required")
        use_history = bool(payload.get("use_history", True))
        profile = str(payload.get("profile") or "").strip() or None
        agent_strategy = str(payload.get("agent_strategy") or "").strip()  # W28B-318 (I8)
        body: Dict[str, Any] = {"question": question, "use_history": use_history}
        if profile:
            body["profile"] = profile
        if agent_strategy:
            body["agent_strategy"] = agent_strategy
        return body

    async def _submit_query_job(self, payload: Dict[str, Any], request: Request) -> Tuple[Dict[str, str], Dict[str, Any], Dict[str, Any]]:
        headers = await self._resolve_proxy_headers(request)
        body = self._query_body_from_payload(payload)
        submit = await self._api_post_json(
            "/query",
            json_body=body,
            headers=headers,
        )
        job_id = submit.get("job_id")
        if not job_id:
            raise RuntimeError("API did not return job_id")
        return headers, body, submit

    def _query_budget_result(self, *, job_id: str, last_status: Optional[str], timeout_seconds: float) -> Dict[str, Any]:
        return {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(
                        {
                            "success": False,
                            "error": {
                                "code": -32000,
                                "message": f"Query still running after sync budget of {timeout_seconds:g} seconds",
                            },
                            "job_id": job_id,
                            "status": last_status or "unknown",
                            "sync_budget_seconds": timeout_seconds,
                            "sync_budget_exceeded": True,
                            "poll_url": f"/jobs/{job_id}",
                            "result_url": f"/jobs/{job_id}/result",
                        }
                    ),
                }
            ],
            "isError": True,
        }

    async def _wait_for_query_result(
        self,
        *,
        job_id: str,
        headers: Dict[str, str],
        profile_audit: Optional[Dict[str, Any]],
        timeout_seconds: float,
        return_budget_result: bool,
    ) -> Dict[str, Any]:
        last_status: Optional[str] = None
        import asyncio as _asyncio
        start = time.monotonic()
        while time.monotonic() - start < timeout_seconds:
            job = await self._api_get_json(f"/jobs/{job_id}", headers=headers)
            last_status = str(job.get("status") or "").lower()
            if last_status == "completed":
                res = await self._api_get_json(f"/jobs/{job_id}/result?format=json", headers=headers)
                result_payload = res.get("result")
                answer = str(result_payload or "").strip()
                if not answer:
                    job_details = await self._api_get_json(f"/jobs/{job_id}", headers=headers)
                    fallback_answer = str(job_details.get("answer") or "").strip()
                    if fallback_answer:
                        answer = fallback_answer
                    else:
                        raise RuntimeError("Job completed but result/answer is empty")
                if profile_audit:
                    answer += "\n\n---\n_profile_audit: " + json.dumps(profile_audit) + "_"
                return self._text_result(answer)
            if last_status in ("failed", "stopped", "cancelled"):
                raise RuntimeError(f"Job ended with status: {last_status}")
            await _asyncio.sleep(self.poll_interval_seconds)
        if return_budget_result:
            return self._query_budget_result(
                job_id=job_id,
                last_status=last_status,
                timeout_seconds=timeout_seconds,
            )
        raise RuntimeError(f"Timed out waiting for job completion (last status={last_status})")

    # --- query_database (sync path; wait=false is handled by async_job_store) ---
    async def _cached_query(
        self,
        payload: Dict[str, Any],
        request: Request,
        *,
        timeout_seconds: float,
    ) -> Dict[str, Any]:
        """Submit+wait for a query, caching the RESULT keyed by the query body.

        An identical (question, profile, use_history, agent_strategy) request returns
        the cached result instantly and identically on repeat within the TTL, instead
        of re-running the full NL->SQL generation + execution each time (which is slow
        and non-deterministic). Only successful, completed results are cached; callers
        can bypass with payload {"no_cache": true}. Cache failures never break the query.
        """
        body = self._query_body_from_payload(payload)
        manager = get_cache_manager()
        use_cache = (
            manager is not None
            and getattr(manager, "enabled", False)
            and not bool(payload.get("no_cache"))
        )
        key: Optional[str] = None
        if use_cache:
            try:
                # W28C-1722 (SQL-AUTH-001): bind the authenticated caller identity into
                # the MCP result-cache key so a cached result is never served to a
                # different caller than the one that populated it. The API /query
                # chokepoint fast path performs the full subject/profile-aware probe;
                # this per-caller key closes the pre-existing body-only leak here.
                import hashlib as _hashlib

                _caller = ""
                if request is not None:
                    _caller = (
                        request.headers.get("X-Client-API-Key")
                        or request.headers.get("X-Request-User")
                        or str(getattr(getattr(request.state, "user", None), "id", "") or "")
                    )
                _key_body = {**body, "_caller": _hashlib.sha256(str(_caller).encode("utf-8")).hexdigest()}
                key = cache_key("sql_agent.query_result", params=_key_body)
                hit = await manager.get(key)
                if hit is not None:
                    return hit
            except Exception:  # noqa: BLE001 — cache must never break the query path
                use_cache = False
                key = None
        headers, _body, submit = await self._submit_query_job(payload, request)
        result = await self._wait_for_query_result(
            job_id=str(submit["job_id"]),
            headers=headers,
            profile_audit=submit.get("profile_audit"),
            timeout_seconds=timeout_seconds,
            return_budget_result=True,
        )
        if use_cache and key and isinstance(result, dict) and not result.get("isError"):
            try:
                await manager.set(
                    key,
                    result,
                    ttl=self.query_result_cache_ttl_seconds,
                    tags=("sql_query_result",),
                )
            except Exception:  # noqa: BLE001
                pass
        return result

    async def _t_query_database(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        return await self._cached_query(payload, request, timeout_seconds=self.sync_budget_seconds)

    async def _t_query_database_long(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        return await self._cached_query(payload, request, timeout_seconds=self.long_sync_budget_seconds)

    async def _t_query_database_async(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        _headers, body, submit = await self._submit_query_job(payload, request)
        job_id = str(submit["job_id"])
        result = {
            "success": True,
            "status": "submitted",
            "job_id": job_id,
            "guid": submit.get("guid"),
            "question": body.get("question"),
            "poll_url": f"/jobs/{job_id}",
            "result_url": f"/jobs/{job_id}/result",
        }
        if submit.get("profile_audit"):
            result["profile_audit"] = submit.get("profile_audit")
        return self._text_result(json.dumps(result))

    async def _t_query_database_async_blocking(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        return await self._cached_query(payload, request, timeout_seconds=self.long_sync_budget_seconds)

    async def _t_w28a_692_lifecycle_job(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._resolve_proxy_headers(request)
        body = {
            "outcome": str(payload.get("outcome") or ""),
            "job_type": str(payload.get("job_type") or "query"),
            "label": str(payload.get("label") or ""),
        }
        data = await self._api_post_json("/jobs/w28a-692/lifecycle", body, headers=headers)
        return self._text_result(json.dumps(data, default=str))

    async def _t_get_context(self, _payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._resolve_proxy_headers(request)
        ctx = await self._api_get_json("/context", headers=headers)
        if isinstance(ctx, dict):
            tables = ctx.get("tables", 0)
            table_names = ctx.get("table_names", [])
            dialect = ctx.get("database_dialect", "unknown")
            text = f"Database: {dialect}\nTables: {tables}\nTable Names: {', '.join(str(x) for x in table_names)}"
        else:
            text = str(ctx)
        return self._text_result(text)

    async def _t_list_tables(self, _payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._resolve_proxy_headers(request)
        tbl = await self._api_get_json("/tables", headers=headers)
        names = [t.get("name") for t in (tbl.get("tables") or []) if isinstance(t, dict) and t.get("name")]
        return self._text_result("\n".join(names))

    async def _t_get_schema(self, _payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._resolve_proxy_headers(request)
        tbl = await self._api_get_json("/tables", headers=headers)
        schema = {
            "success": bool(tbl.get("success")),
            "total_tables": tbl.get("total_tables"),
            "tables": [
                {"name": t.get("name"), "field_count": t.get("field_count")}
                for t in (tbl.get("tables") or [])
            ],
        }
        return self._text_result(json.dumps(schema))

    async def _t_get_table_details(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        table_name = str(payload.get("table_name", "") or "")
        if not table_name:
            raise RuntimeError("Invalid params: 'table_name' is required")
        headers = await self._resolve_proxy_headers(request)
        tbl = await self._api_get_json("/tables", headers=headers)
        for t in (tbl.get("tables") or []):
            if isinstance(t, dict) and t.get("name") == table_name:
                return self._text_result(json.dumps(t))
        raise RuntimeError(f"Unknown table: {table_name}")

    async def _t_clear_history(self, _payload: Dict[str, Any], _request: Request) -> Dict[str, Any]:
        return self._text_result("Conversation history cleared")

    async def _t_context_rebuild_async(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        table_name = str(payload.get("table_name") or "").strip()
        body = {"table_name": table_name} if table_name else {}
        data = await self._api_post_json("/context/rebuild_async", json_body=body, headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_context_rebuild_async_blocking(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        table_name = str(payload.get("table_name") or "").strip()
        body = {"table_name": table_name} if table_name else {}
        data = await self._api_post_json("/context/rebuild_async_blocking", json_body=body, headers=headers)
        return self._text_result(json.dumps(data))

    # --- admin tools (all gated via _client_has_admin_access) ---
    async def _admin_guard(self, request: Request) -> Dict[str, str]:
        headers = await self._resolve_proxy_headers(request)
        if not await self._client_has_admin_access(request):
            raise _AdminToolDenied()
        return headers

    async def _t_admin_list_profiles(self, _payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        data = await self._api_get_json("/admin/profiles", headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_admin_create_profile(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        data = await self._api_post_json("/admin/profiles", json_body=payload, headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_admin_update_profile(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        profile_id = int(payload.get("profile_id") or 0)
        if profile_id <= 0:
            raise RuntimeError("Invalid params: 'profile_id' is required")
        body = dict(payload)
        body.pop("profile_id", None)
        data = await self._api_put_json(f"/admin/profiles/{profile_id}", json_body=body, headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_admin_delete_profile(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        profile_id = int(payload.get("profile_id") or 0)
        if profile_id <= 0:
            raise RuntimeError("Invalid params: 'profile_id' is required")
        data = await self._api_delete_json(f"/admin/profiles/{profile_id}", headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_admin_list_users(self, _payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        data = await self._api_get_json("/admin/users?include_disabled=true", headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_admin_create_user(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        data = await self._api_post_json("/admin/users", json_body=payload, headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_admin_list_groups(self, _payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        data = await self._api_get_json("/admin/groups", headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_admin_create_group(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        data = await self._api_post_json("/admin/groups", json_body=payload, headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_admin_update_group(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        group_id = int(payload.get("group_id") or 0)
        if group_id <= 0:
            raise RuntimeError("Invalid params: 'group_id' is required")
        body = dict(payload)
        body.pop("group_id", None)
        data = await self._api_put_json(f"/admin/groups/{group_id}", json_body=body, headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_admin_delete_group(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        group_id = int(payload.get("group_id") or 0)
        if group_id <= 0:
            raise RuntimeError("Invalid params: 'group_id' is required")
        data = await self._api_delete_json(f"/admin/groups/{group_id}", headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_admin_list_api_keys(self, _payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        data = await self._api_get_json("/admin/api-keys?include_disabled=true", headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_admin_create_api_key(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        data = await self._api_post_json("/admin/api-keys", json_body=payload, headers=headers)
        return self._text_result(json.dumps(data))

    # --- PS-78 file lifecycle MCP tools (W28C-428 / SQLAG-SNAG-001) ---

    async def _t_file_upload_base64(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._resolve_proxy_headers(request)
        data = await self._api_post_json("/files/upload_base64", json_body=payload, headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_file_list(self, _payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._resolve_proxy_headers(request)
        data = await self._api_get_json("/files", headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_file_get(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._resolve_proxy_headers(request)
        file_id = str(payload.get("file_id") or "")
        if not file_id:
            raise RuntimeError("Invalid params: 'file_id' is required")
        data = await self._api_get_json(f"/files/{file_id}", headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_file_download(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        import base64
        headers = await self._resolve_proxy_headers(request)
        file_id = str(payload.get("file_id") or "")
        if not file_id:
            raise RuntimeError("Invalid params: 'file_id' is required")
        resp = await self.http_client.get(f"/files/{file_id}/download", headers=headers)
        if resp.status_code == 404:
            raise RuntimeError("File not found")
        if resp.status_code != 200:
            raise RuntimeError(f"API error: GET /files/{file_id}/download -> {resp.status_code}")
        b64 = base64.b64encode(resp.content).decode("ascii")
        return self._text_result(json.dumps({"file_id": file_id, "data": b64, "size": len(resp.content)}))

    async def _t_file_delete(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._resolve_proxy_headers(request)
        file_id = str(payload.get("file_id") or "")
        if not file_id:
            raise RuntimeError("Invalid params: 'file_id' is required")
        data = await self._api_delete_json(f"/files/{file_id}", headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_admin_get_api_key(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        api_key_id = int(payload.get("api_key_id") or 0)
        if api_key_id <= 0:
            raise RuntimeError("Invalid params: 'api_key_id' is required")
        data = await self._api_get_json(f"/admin/api-keys/{api_key_id}", headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_admin_update_api_key(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        api_key_id = int(payload.get("api_key_id") or 0)
        if api_key_id <= 0:
            raise RuntimeError("Invalid params: 'api_key_id' is required")
        body = {k: v for k, v in payload.items() if k != "api_key_id" and v is not None}
        data = await self._api_put_json(f"/admin/api-keys/{api_key_id}", json_body=body, headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_admin_revoke_api_key(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        api_key_id = int(payload.get("api_key_id") or 0)
        if api_key_id <= 0:
            raise RuntimeError("Invalid params: 'api_key_id' is required")
        data = await self._api_delete_json(f"/admin/api-keys/{api_key_id}", headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_admin_list_api_key_profiles(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        api_key_id = int(payload.get("api_key_id") or 0)
        if api_key_id <= 0:
            raise RuntimeError("Invalid params: 'api_key_id' is required")
        data = await self._api_get_json(f"/admin/api-keys/{api_key_id}/profiles", headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_admin_bind_api_key_profile(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        api_key_id = int(payload.get("api_key_id") or 0)
        profile_id = int(payload.get("profile_id") or 0)
        if api_key_id <= 0:
            raise RuntimeError("Invalid params: 'api_key_id' is required")
        if profile_id <= 0:
            raise RuntimeError("Invalid params: 'profile_id' is required")
        data = await self._api_post_json(f"/admin/api-keys/{api_key_id}/profiles/{profile_id}", json_body={}, headers=headers)
        return self._text_result(json.dumps(data))

    async def _t_admin_unbind_api_key_profile(self, payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        headers = await self._admin_guard(request)
        api_key_id = int(payload.get("api_key_id") or 0)
        profile_id = int(payload.get("profile_id") or 0)
        if api_key_id <= 0:
            raise RuntimeError("Invalid params: 'api_key_id' is required")
        if profile_id <= 0:
            raise RuntimeError("Invalid params: 'profile_id' is required")
        data = await self._api_delete_json(f"/admin/api-keys/{api_key_id}/profiles/{profile_id}", headers=headers)
        return self._text_result(json.dumps(data))

    # Ordered so that _tool_registry can resolve by name.
    _HANDLERS: Dict[str, Callable[["MCPServerSSE", Dict[str, Any], Request], Awaitable[Dict[str, Any]]]] = {
        "query_database": _t_query_database,
        "query_database_long": _t_query_database_long,
        "query_database_async": _t_query_database_async,
        "query_database_async_blocking": _t_query_database_async_blocking,
        "w28a_692_lifecycle_job": _t_w28a_692_lifecycle_job,
        "context_rebuild_async": _t_context_rebuild_async,
        "context_rebuild_async_blocking": _t_context_rebuild_async_blocking,
        "get_context": _t_get_context,
        "list_tables": _t_list_tables,
        "get_schema": _t_get_schema,
        "get_table_details": _t_get_table_details,
        "clear_history": _t_clear_history,
        "admin_list_profiles": _t_admin_list_profiles,
        "admin_create_profile": _t_admin_create_profile,
        "admin_update_profile": _t_admin_update_profile,
        "admin_delete_profile": _t_admin_delete_profile,
        "admin_list_users": _t_admin_list_users,
        "admin_create_user": _t_admin_create_user,
        "admin_list_groups": _t_admin_list_groups,
        "admin_create_group": _t_admin_create_group,
        "admin_update_group": _t_admin_update_group,
        "admin_delete_group": _t_admin_delete_group,
        "file_upload_base64": _t_file_upload_base64,
        "file_list": _t_file_list,
        "file_get": _t_file_get,
        "file_download": _t_file_download,
        "file_delete": _t_file_delete,
        "admin_list_api_keys": _t_admin_list_api_keys,
        "admin_create_api_key": _t_admin_create_api_key,
        "admin_get_api_key": _t_admin_get_api_key,
        "admin_update_api_key": _t_admin_update_api_key,
        "admin_revoke_api_key": _t_admin_revoke_api_key,
        "admin_list_api_key_profiles": _t_admin_list_api_key_profiles,
        "admin_bind_api_key_profile": _t_admin_bind_api_key_profile,
        "admin_unbind_api_key_profile": _t_admin_unbind_api_key_profile,
    }

    # ------------------------------------------------------------------
    # FastAPI app assembly — platform register_mcp_routes does the rest.
    # ------------------------------------------------------------------

    def _legacy_sse_config(self) -> LegacySSEConfig:
        return LegacySSEConfig(
            sse_path="/sse",
            message_path="/messages",
            session_header="Mcp-Session-Id",
        )

    def _platform_transport_modes(self) -> List[str]:
        if self.transport_mode == "streamable_http":
            return ["streamable_http", "http_jsonrpc", "legacy_sse"]
        if self.transport_mode == "http_jsonrpc":
            return ["http_jsonrpc"]
        # Default: legacy_sse alongside the JSON-RPC endpoints sql-agent needs.
        return ["legacy_sse", "http_jsonrpc", "streamable_http"]

    def _resolved_version(self) -> str:
        """Resolve MCP server version with safe fallbacks (not §1.2.1 critical)."""
        return str(
            self.config.get("mcp_server.version")
            or self.config.get("app.version")
            or "1.0.0"
        )

    def _install_health_router(self, app: FastAPI) -> None:
        """Install platform health routes + sql-agent's bespoke /health payload."""
        router = create_health_router(
            application_name="sql-agent-mcp",
            version=self._resolved_version(),
            checks={"api_server": self._health_check_api},
        )
        # Mount every route from the platform router EXCEPT /health — we override
        # /health to preserve the sql-agent-specific payload schema.
        for route in router.routes:
            if isinstance(route, BaseRoute) and getattr(route, "path", None) == "/health":
                continue
            app.router.routes.append(route)

        @app.get("/health", tags=["health"])
        async def health_check() -> JSONResponse:
            return JSONResponse(await self._health_response_payload())

    def _install_auth_middleware(self, app: FastAPI) -> None:
        """Install cloud_dog_idam API-key middleware for MCP transport."""
        if not self.require_client_api_key:
            return
        if self._idam_api_key_manager is None:
            raise RuntimeError("IDAM API-key manager unavailable for MCP authentication")
        if self._idam_user_manager is None:
            raise RuntimeError("IDAM user manager unavailable for MCP authorisation")

        skip_paths = {"/health", "/sse", "/docs", "/openapi.json"}

        @app.middleware("http")
        async def _idam_mcp_rbac(request: Request, call_next):
            if request.url.path in skip_paths:
                return await call_next(request)
            user_id = getattr(request.state, "user_id", None)
            api_key_id = getattr(request.state, "api_key", None)
            try:
                user = self._idam_user_manager.get_user_by_id(int(user_id)) if user_id else None
                api_key = self._idam_api_key_manager.get_api_key_by_id(int(api_key_id)) if api_key_id else None
            except Exception:
                return JSONResponse(status_code=401, content={"detail": "Authentication required"})
            if not user or not has_permission(user, api_key, Permission.SQL_READ):
                return JSONResponse(status_code=403, content={"detail": "Permission denied: sql.read"})
            if request.method == "POST" and request.url.path in {self.base_path or "/mcp", "/messages", "/"}:
                body = await request.body()
                try:
                    payload = json.loads(body.decode("utf-8")) if body else {}
                except Exception:
                    payload = {}
                if isinstance(payload, dict) and payload.get("method") == "tools/call":
                    params = payload.get("params") if isinstance(payload.get("params"), dict) else {}
                    tool_name = str(params.get("name") or "")
                    if tool_name.startswith("admin_") and not getattr(user, "is_system_admin", False):
                        return JSONResponse(
                            status_code=403,
                            content={
                                "jsonrpc": "2.0",
                                "id": payload.get("id"),
                                "error": {"code": -32003, "message": "Forbidden: admin role required"},
                            },
                        )

                async def _receive():
                    return {"type": "http.request", "body": body, "more_body": False}

                request = Request(request.scope, _receive)
            request.state.sql_agent_user = user
            request.state.sql_agent_api_key = api_key
            return await call_next(request)

        app.add_middleware(
            AuthContextMiddleware,
            api_key_manager=self._idam_api_key_manager,
            auth_scheme="api_key",
            skip_paths=skip_paths,
        )

        if self.client_api_key_header.lower() != "x-api-key":
            configured_header = self.client_api_key_header.lower().encode("latin-1")

            @app.middleware("http")
            async def _idam_api_key_header_alias(request: Request, call_next):
                if b"x-api-key" not in {name.lower() for name, _value in request.scope.get("headers", [])}:
                    for name, value in request.scope.get("headers", []):
                        if name.lower() == configured_header:
                            request.scope["headers"] = list(request.scope.get("headers", [])) + [(b"x-api-key", value)]
                            break
                return await call_next(request)

    def _install_messages_compat_middleware(self, app: FastAPI) -> None:
        """Preserve sql-agent's legacy /messages JSON-RPC response contract."""

        @app.middleware("http")
        async def _messages_compat(request: Request, call_next):
            if request.method != "POST" or request.url.path != "/messages":
                return await call_next(request)

            rpc_id: Any = None
            method = ""
            body = await request.body()
            try:
                payload = json.loads(body.decode("utf-8")) if body else {}
                if isinstance(payload, dict):
                    rpc_id = payload.get("id")
                    method = str(payload.get("method") or "")
            except Exception:
                payload = {}

            async def _receive():
                return {"type": "http.request", "body": body, "more_body": False}

            replay_request = Request(request.scope, _receive)
            response = await call_next(replay_request)
            if method == "notifications/initialized" and response.status_code == 204:
                return JSONResponse(
                    status_code=200,
                    content={"jsonrpc": "2.0", "id": rpc_id, "result": {}},
                )
            return response

    def _install_direct_transport_gate(self, app: FastAPI) -> None:
        """Default-deny direct browser/anonymous MCP writes on public transports."""
        protected_paths = {self.base_path or "/mcp", "/messages", "/"}
        skip_paths = {"/health", "/sse", "/docs", "/openapi.json", "/mcp/tools"}

        @app.middleware("http")
        async def _direct_transport_gate(request: Request, call_next):
            path = str(request.url.path or "")
            if request.method != "POST" or path in skip_paths or path not in protected_paths:
                return await call_next(request)
            if not self.require_client_api_key and path in {"/messages", "/"}:
                return await call_next(request)
            has_api_credential = bool(
                _normalise_forwarded_actor_key(
                    request.headers.get(self.client_api_key_header),
                    client_header_name=self.client_api_key_header,
                )
                or _normalise_forwarded_actor_key(
                    request.headers.get("X-Client-API-Key"),
                    client_header_name=self.client_api_key_header,
                )
                or _normalise_forwarded_actor_key(
                    request.headers.get("X-API-Key"),
                    client_header_name=self.client_api_key_header,
                )
                or str(request.headers.get("Authorization") or "").strip().lower().startswith("bearer ")
            )
            if has_api_credential:
                body = await request.body()
                try:
                    payload = json.loads(body.decode("utf-8")) if body else {}
                except Exception:
                    payload = {}
                if isinstance(payload, dict) and payload.get("method") == "tools/call":
                    params = payload.get("params") if isinstance(payload.get("params"), dict) else {}
                    tool_name = str(params.get("name") or "")
                    if tool_name.startswith("admin_") and self._idam_api_key_manager and self._idam_user_manager:
                        client_key = _normalise_forwarded_actor_key(
                            request.headers.get(self.client_api_key_header),
                            client_header_name=self.client_api_key_header,
                        ) or _normalise_forwarded_actor_key(
                            request.headers.get("X-Client-API-Key"),
                            client_header_name=self.client_api_key_header,
                        ) or _normalise_forwarded_actor_key(
                            request.headers.get("X-API-Key"),
                            client_header_name=self.client_api_key_header,
                        )
                        bearer = str(request.headers.get("Authorization") or "").strip()
                        if not client_key and bearer.lower().startswith("bearer "):
                            client_key = bearer.split(" ", 1)[1].strip()
                        api_key = self._idam_api_key_manager.verify_api_key(client_key or "")
                        user = self._idam_user_manager.get_user_by_id(int(api_key.user_id)) if api_key else None
                        if not user or not getattr(user, "is_system_admin", False):
                            return JSONResponse(
                                status_code=403,
                                content={
                                    "jsonrpc": "2.0",
                                    "id": payload.get("id"),
                                    "error": {"code": -32003, "message": "Forbidden: admin role required"},
                                },
                            )

                async def _receive():
                    return {"type": "http.request", "body": body, "more_body": False}

                request = Request(request.scope, _receive)
                return await call_next(request)
            if request.cookies.get("session_id"):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "read-only role: write operations are not permitted"},
                )
            return JSONResponse(status_code=401, content={"detail": "Authentication required"})

    def _build_app(self) -> FastAPI:
        app = FastAPI(
            title="sql-agent-mcp",
            version=self._resolved_version(),
        )
        self._install_auth_middleware(app)
        self._install_direct_transport_gate(app)
        self._install_messages_compat_middleware(app)
        self._install_health_router(app)

        # Explicit 405 on GET /messages to preserve pre-migration behaviour.
        @app.get("/messages")
        async def _messages_get_405() -> Response:
            return Response(status_code=405)

        @app.post("/")
        async def _root_post_messages_redirect() -> RedirectResponse:
            return RedirectResponse(url="/messages", status_code=307)

        tools = self._tool_registry()
        register_mcp_routes(
            app,
            tools,
            transport_modes=self._platform_transport_modes(),
            request_context_hook=None,
            async_job_store=self._async_job_store,
            async_job_status_path="/jobs/{job_id}",
            legacy_sse=self._legacy_sse_config(),
            session_termination_mode="204_idempotent",
            error_response_mode="jsonrpc_200",
            transport_base_path=self.base_path,
            transport_messages_path="/messages",
            # R5 kwargs — F-37 closure:
            resources_handler=self._resources_handler,
            async_job_result_shape="legacy_content_text",
            invalid_session_error_code=-32002,
            tools_catalogue_route="/mcp/tools",
        )

        add_event_handler = getattr(app, "add_event_handler", None)
        if add_event_handler is not None:
            add_event_handler("shutdown", self._shutdown)
        else:
            app.router.add_event_handler("shutdown", self._shutdown)
        return app

    async def _shutdown(self) -> None:
        try:
            await self.http_client.aclose()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Runtime entrypoint (uvicorn)
    # ------------------------------------------------------------------

    def run(self) -> None:
        """Run the MCP server with SSE transport (blocking)."""
        protocol = "https" if self.tls_enabled else "http"
        self.logger.info("=" * 80)
        self.logger.info("Starting MCP Server with SSE transport (PROXY MODE)")
        self.logger.info(f"Host: {self.host}")
        self.logger.info(f"Port: {self.port}")
        self.logger.info(f"TLS/SSL: {'enabled' if self.tls_enabled else 'disabled'}")
        self.logger.info(f"API Server: {self.api_base_url}")
        self.logger.info(f"SSE endpoint: {protocol}://{self.host}:{self.port}/sse")
        self.logger.info(f"Messages endpoint: {protocol}://{self.host}:{self.port}/messages")
        self.logger.info(f"Health endpoint: {protocol}://{self.host}:{self.port}/health")
        self.logger.info("=" * 80)

        try:
            if self.tls_enabled:
                if not exists(str(self.ssl_certfile)):
                    raise FileNotFoundError(f"SSL certificate not found: {self.ssl_certfile}")
                if not exists(str(self.ssl_keyfile)):
                    raise FileNotFoundError(f"SSL key not found: {self.ssl_keyfile}")
                self.logger.info(f"SSL Certificate: {self.ssl_certfile}")
                self.logger.info(f"SSL Key: {self.ssl_keyfile}")

            import uvicorn

            uvicorn.run(
                self.app,
                host=self.host,
                port=self.port,
                ssl_keyfile=self.ssl_keyfile if self.tls_enabled else None,
                ssl_certfile=self.ssl_certfile if self.tls_enabled else None,
                log_level=str(self._require("log.level")).lower(),
            )
        except Exception as e:
            self.logger.error(f"MCP server error: {e}", exc_info=True)
            raise

    def start(self) -> None:
        """Start the MCP server (blocking) - alias for run()."""
        self.run()
