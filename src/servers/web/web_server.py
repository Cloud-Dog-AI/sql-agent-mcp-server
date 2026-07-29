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

"""Web/GUI Server implementation using FastAPI

Covers: FR-52 through FR-63 (web UI panels: query, jobs, context,
        configuration, status, admin)
Covers: UC-43 through UC-55 (web UI use cases)
"""

import asyncio
import inspect
import json
import posixpath
import ssl
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import httpx
import uvicorn
import websockets
from cloud_dog_api_kit.correlation.context import (
    get_correlation_id as get_proxy_correlation_id,
    get_request_id,
)
from cloud_dog_api_kit import create_app, create_health_router
from cloud_dog_api_kit.errors.exceptions import InternalError
from cloud_dog_api_kit.web.proxy import WebApiProxy
from cloud_dog_idam.tokens.session_extensions import (
    apply_session_extensions,
    load_session_extensions,
    register_session_extension,
)
from cloud_dog_idam.tokens.sessions import SessionManager
from cloud_dog_logging import Actor, AppLogger, Target, get_audit_logger, get_logger
from cloud_dog_logging.middleware.fastapi import LoggingMiddleware
from src.utils.platform_storage import chmod, ensure_dir, exists, join, load_text, resolve_path, service_root, store_text
from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from src import __version__
from src.auth.web_flat_roles import (
    ADMIN_ROLE as FLAT_ADMIN_ROLE,
    FLAT_ROLE_PERMISSIONS,
    READ_ONLY_ROLE as FLAT_READ_ONLY_ROLE,
    READ_WRITE_ROLE as FLAT_READ_WRITE_ROLE,
    is_write_gated_data_path,
    normalise_flat_role,
    permissions_for_role,
    role_can_write,
    role_is_admin,
)
from src.auth.permissions import Permission

_SESSION_EXTENSION_NAME = "sql_agent_web_session"


def _register_sql_agent_session_extension() -> None:
    def _serialise(value: Any) -> dict[str, Any]:
        return dict(value or {})

    def _deserialise(value: dict[str, Any]) -> dict[str, Any]:
        return dict(value or {})

    try:
        register_session_extension(_SESSION_EXTENSION_NAME, _serialise, _deserialise)
    except ValueError as exc:
        if "already registered" not in str(exc):
            raise

# Covers: FR-28
# Covers: FR-29
# Covers: FR-31
# Covers: FR-33
# Covers: FR-46
# Covers: FR-52
# Covers: FR-53
# Covers: FR-54
# Covers: FR-55
# Covers: FR-56
# Covers: FR-57
# Covers: FR-58
# Covers: FR-59
# Covers: FR-60
# Covers: FR-61
# Covers: FR-62
# Covers: FR-63
class WebServer:
    """Web/GUI Server for SQL Agent"""
    
    def __init__(
        self,
        config: Dict[str, Any],
        logger: Optional[AppLogger] = None
    ):
        """
        Initialize Web Server
        
        Args:
            config: Server configuration
            logger: Logger instance
        """
        self.config = config
        self.logger = logger or get_logger(__name__)
        # Configuration-driven settings (no hardcoded fallbacks in code; defaults come from defaults.yaml)
        self.port = int(config.get('web_server.port'))
        self.username = str(config.get('web_server.username') or "")
        self.password = str(config.get('web_server.password') or "")
        self.read_write_username = str(config.get("web_server.read_write_username") or "read-write").strip() or "read-write"
        self.read_only_username = str(config.get("web_server.read_only_username") or "read-only").strip() or "read-only"
        self.api_key = str(config.get('api_server.api_key') or "")
        self.api_base_url = str(config.get('web_server.api_base_url') or "")
        self.base_path = str(config.get('web_server.base_path', '') or '')

        # Standard WebApiProxy for API and MCP server-to-server calls
        self._api_proxy = WebApiProxy(
            api_base_url=self.api_base_url,
            api_key=self.api_key,
            api_key_header="X-API-Key",
            verify_tls=bool(config.get("web_server.proxy_verify_tls") if config.get("web_server.proxy_verify_tls") is not None else True),
            timeout=float(config.get("web_server.proxy_timeout_seconds") or config.get("api_server.request_timeout") or 30.0),
        )
        # W28A-241: Limit concurrent proxy calls to prevent event loop saturation.
        # Same pattern as Expert Agent W28A-223 fix.
        import asyncio
        self._proxy_semaphore = asyncio.Semaphore(
            int(config.get("web_server.max_concurrent_proxy") or 5)
        )
        self.session_timeout = int(config.get('web_server.session_timeout'))

        # Web UI -> A2A proxy settings (config-driven; no hardcoded defaults)
        self.a2a_proxy_url = str(config.get("web_server.a2a_proxy_url") or "")
        self.a2a_proxy_verify_tls = config.get("web_server.a2a_proxy_verify_tls")
        self.a2a_require_client_api_key = bool(config.get("a2a_server.require_client_api_key"))
        self.a2a_client_api_key_header = str(config.get("a2a_server.client_api_key_header") or "")
        self.a2a_proxy_api_key = str(config.get("web_server.a2a_proxy_api_key") or config.get("api_server.api_key") or "")
        self.a2a_http_base_url = self._a2a_http_base_url_from_ws(self.a2a_proxy_url)

        # Web UI -> MCP proxy settings (config-driven; no hardcoded defaults)
        self.mcp_proxy_url = str(config.get("web_server.mcp_proxy_url") or "")
        self.mcp_proxy_verify_tls = config.get("web_server.mcp_proxy_verify_tls")
        self.mcp_proxy_timeout_seconds = config.get("web_server.mcp_proxy_timeout_seconds")
        self.mcp_require_client_api_key = bool(config.get("mcp_server.require_client_api_key"))
        self.mcp_client_api_key_header = str(config.get("mcp_server.client_api_key_header") or "")
        self.mcp_proxy_api_key = str(config.get("web_server.mcp_proxy_api_key") or config.get("api_server.api_key") or "")

        if not self.username or not self.password:
            raise RuntimeError("web_server.username and web_server.password must be configured")
        if not self.api_key:
            raise RuntimeError("api_server.api_key must be configured for Web UI API proxy")
        if not self.api_base_url:
            raise RuntimeError("web_server.api_base_url must be configured for Web UI API proxy")
        if not self.a2a_proxy_url:
            raise RuntimeError("web_server.a2a_proxy_url must be configured for Web UI A2A WebSocket proxy")
        if self.a2a_proxy_verify_tls is None:
            raise RuntimeError("web_server.a2a_proxy_verify_tls must be configured for Web UI A2A WebSocket proxy")
        if self.a2a_require_client_api_key and not self.a2a_client_api_key_header:
            raise RuntimeError("a2a_server.client_api_key_header must be configured for A2A auth")
        if self.a2a_require_client_api_key and not self.a2a_proxy_api_key:
            raise RuntimeError("web_server.a2a_proxy_api_key (or api_server.api_key) must be configured for A2A auth")
        if not self.mcp_proxy_url:
            raise RuntimeError("web_server.mcp_proxy_url must be configured for Web UI MCP proxy")
        if self.mcp_proxy_verify_tls is None:
            raise RuntimeError("web_server.mcp_proxy_verify_tls must be configured for Web UI MCP proxy")
        if self.mcp_proxy_timeout_seconds is None:
            raise RuntimeError("web_server.mcp_proxy_timeout_seconds must be configured for Web UI MCP proxy")
        if self.mcp_require_client_api_key and not self.mcp_client_api_key_header:
            raise RuntimeError("mcp_server.client_api_key_header must be configured for MCP auth")
        if self.mcp_require_client_api_key and not self.mcp_proxy_api_key:
            raise RuntimeError("web_server.mcp_proxy_api_key (or api_server.api_key) must be configured for MCP auth")

        self._mcp_proxy = WebApiProxy(
            api_base_url=self.mcp_proxy_url,
            api_key=self.mcp_proxy_api_key if self.mcp_require_client_api_key else "",
            api_key_header=self.mcp_client_api_key_header or "X-API-Key",
            verify_tls=bool(self.mcp_proxy_verify_tls),
            timeout=float(self.mcp_proxy_timeout_seconds),
        )
        self._a2a_proxy = WebApiProxy(
            api_base_url=self.a2a_http_base_url,
            api_key=self.a2a_proxy_api_key if self.a2a_require_client_api_key else "",
            api_key_header=self.a2a_client_api_key_header or "X-API-Key",
            verify_tls=bool(self.a2a_proxy_verify_tls),
            timeout=float(config.get("web_server.proxy_timeout_seconds") or config.get("api_server.request_timeout") or 30.0),
        )
        
        # Initialize user management (if database URI is available)
        self.user_db = None
        self.user_manager = None
        self.password_manager = None
        try:
            db_uri = config.get('db.server_db_uri') or config.get('db.server_db')
            if db_uri:
                # Convert to full URI if needed
                if db_uri.startswith("sqlite:///"):
                    db_uri = f"sqlite3://{db_uri[len('sqlite:///'):]}"
                elif db_uri.startswith("sqlite://"):
                    db_uri = f"sqlite3://{db_uri[len('sqlite://'):]}"
                elif not db_uri.startswith(("sqlite3://", "mysql://", "postgresql://")):
                    if db_uri.endswith(".db"):
                        db_uri = f"sqlite3://{db_uri}"
                from src.auth import PasswordManager, ServiceDatabase, UserManager, GroupManager, APIKeyManager, bootstrap_idam_credentials
                self.user_db = ServiceDatabase(db_uri)
                self.password_manager = PasswordManager(config)
                self.user_manager = UserManager(self.user_db, self.password_manager)
                bootstrap_idam_credentials(
                    config,
                    self.user_manager,
                    GroupManager(self.user_db),
                    APIKeyManager(self.user_db),
                )
                self.logger.info("User management system initialized")
        except Exception as e:
            raise RuntimeError(f"User management initialization failed: {e}") from e
        _register_sql_agent_session_extension()
        self.idam_session_manager = SessionManager()
        self.tls_enabled = config.get('web_server.tls', False)
        self.ssl_certfile = config.get('web_server.ssl_certfile', None)
        self.ssl_keyfile = config.get('web_server.ssl_keyfile', None)
        self.ssl_ca_certs = config.get('web_server.ssl_ca_certs', None)
        self.audit_logger = get_audit_logger()
        # Secure cookie flag: explicit config > auto-detect from URL scheme > tls_enabled
        _secure_cookies_cfg = config.get('web_server.secure_cookies', None)
        if _secure_cookies_cfg is not None:
            self.secure_cookies = bool(_secure_cookies_cfg)
        else:
            _web_url = str(config.get('web_server.url', '') or '')
            self.secure_cookies = _web_url.startswith('https://') or bool(self.tls_enabled)
        
        # Create FastAPI app
        self.app = create_app(
            title="SQL Agent Web Interface",
            version="1.0.0",
            description="Browser-authenticated proxy and Web UI for SQL Agent",
            api_prefix="/api",
            enable_request_logging=False,
            enable_cors=False,
            enable_docs=False,
            timeout_seconds=float(config.get("api_server.request_timeout", 300)),
        )
        keep_routes = []
        for route in self.app.router.routes:
            path = getattr(route, "path", "")
            if path in {"/health", "/ready", "/live", "/status"}:
                continue
            keep_routes.append(route)
        self.app.router.routes = keep_routes
        self.app.include_router(create_health_router(
            application_name="sql-agent-mcp-server",
            version="1.0.0",
        ))
        # W28A-876: serve the canonical SHARED cloud_dog_idam idam_v1_router (resource-registry +
        # rbac-bindings) directly on the web tier at /web/api. The web middleware rewrites
        # /web/api/v1/idam/v1/* -> /web/api/idam/v1/*, which this mount matches — so the RBAC page
        # resolves without an api round-trip. ONE estate-wide implementation.
        try:
            from cloud_dog_idam.api.fastapi.router import idam_v1_router as _idam_v1_router
            self.app.include_router(_idam_v1_router, prefix="/web/api", include_in_schema=False)
        except Exception:
            pass
        keep_routes = []
        for route in self.app.router.routes:
            path = getattr(route, "path", "")
            if path in {"/health", "/ready", "/live", "/status"}:
                continue
            keep_routes.append(route)
        self.app.router.routes = keep_routes

        @self.app.middleware("http")
        async def _rewrite_logical_web_api_version_paths(request: Request, call_next):
            # The browser SPA uses the logical /api/v1/* contract while this
            # Web tier publishes proxy handlers under /api/* and /web/api/*.
            # Rewrite versioned logical paths before routing so the Web-tier
            # proxy surface matches the UI/runtime contract across methods.
            path = str(request.scope.get("path") or "")
            if path == "/api/v1":
                request.scope["path"] = "/api"
            elif path.startswith("/api/v1/"):
                request.scope["path"] = "/api/" + path[len("/api/v1/"):]
            elif path == "/web/api/v1":
                request.scope["path"] = "/web/api"
            elif path.startswith("/web/api/v1/"):
                request.scope["path"] = "/web/api/" + path[len("/web/api/v1/"):]
            return await call_next(request)

        self.app.add_middleware(LoggingMiddleware, logger=self.logger)
        self.access_logger = self.logger
        
        # Add session middleware (for login sessions)
        # max_age controls cookie lifetime (when browser should delete it)
        # session_timeout (used in _check_auth) controls server-side inactivity timeout
        session_max_age = int(config.get('web_server.session_max_age'))
        self.app.add_middleware(
            SessionMiddleware, 
            secret_key=self._generate_session_secret(),
            session_cookie="session_id",
            max_age=session_max_age,  # Cookie lifetime in seconds
            same_site="lax",
            https_only=self.secure_cookies,  # Secure flag: explicit config or auto-detected from URL/TLS
            domain=None,  # Allow all domains on localhost
        )
        
        # Add CORS middleware (config-driven allow-list)
        cors_origins = config.get('web_server.cors_origins') or []
        if not isinstance(cors_origins, list):
            cors_origins = [str(cors_origins)]
        self.app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
        
        # Setup logging for requests (will be done in uvicorn.run with access_log)
        
        self.spa_dist_dir = self._resolve_spa_dist_dir()
        self.spa_index_path = join(self.spa_dist_dir, "index.html")
        spa_assets_path = join(self.spa_dist_dir, "assets")
        if exists(spa_assets_path):
            self.app.mount("/assets", StaticFiles(directory=str(spa_assets_path)), name="assets")
            self.logger.info(f"SPA assets mounted at /assets from {spa_assets_path}")
        else:
            self.logger.warning(f"SPA assets directory missing: {spa_assets_path}")
        
        self._setup_routes()
    
    def _generate_session_secret(self) -> str:
        """
        Generates or loads a persistent session secret key.
        
        The secret key is stored in a file and persists across server restarts.
        This allows users to remain logged in even after server reboots.
        """
        import secrets
        
        # Path to store the session secret
        cache_dir = self.config.get("app.cachefolder")
        if not cache_dir:
            raise RuntimeError("app.cachefolder is not configured (required for session secret persistence)")
        secret_file = resolve_path(".session_secret", base=ensure_dir(str(cache_dir)))
        
        # Try to load existing secret
        if exists(secret_file):
            try:
                secret = load_text(secret_file).strip()
                if secret and len(secret) >= 32:  # Validate minimum length
                    self.logger.info(f"Loaded persistent session secret from {secret_file}")
                    return secret
            except Exception as e:
                self.logger.warning(f"Failed to load session secret: {e}, generating new one")
        
        # Generate new secret if none exists or failed to load
        secret = secrets.token_hex(32)  # 64 character hex string
        
        try:
            store_text(secret_file, secret)
            # Set restrictive permissions (owner read/write only)
            chmod(secret_file, 0o600)
            self.logger.info(f"Generated new persistent session secret and saved to {secret_file}")
        except Exception as e:
            self.logger.error(f"Failed to save session secret: {e}")
        
        return secret

    def _resolve_spa_dist_dir(self) -> str:
        """Resolve the built monorepo SPA dist directory."""
        repo_root = service_root()
        configured = str(self.config.get("web_server.spa_dist_dir") or "").strip()

        candidates: list[str] = []
        if configured:
            configured_path = resolve_path(configured, base=repo_root)
            candidates.append(configured_path)

        candidates.extend(
            [
                join(posixpath.dirname(repo_root), "cloud-dog-ai-ui-monorepo", "apps", "sql-agent", "dist"),
                join(repo_root, "dist"),
            ]
        )

        for candidate in candidates:
            if exists(join(candidate, "index.html")):
                return candidate

        return candidates[0]

    def _iter_spa_index_candidates(self) -> list[str]:
        """Return current and fallback SPA index candidates in resolution order."""
        repo_root = service_root()
        configured = str(self.config.get("web_server.spa_dist_dir") or "").strip()
        candidates: list[str] = []

        if getattr(self, "spa_index_path", None):
            candidates.append(str(self.spa_index_path))

        if configured:
            configured_path = resolve_path(configured, base=repo_root)
            candidates.append(join(configured_path, "index.html"))

        candidates.extend(
            [
                join(posixpath.dirname(repo_root), "cloud-dog-ai-ui-monorepo", "apps", "sql-agent", "dist", "index.html"),
                join(repo_root, "dist", "index.html"),
            ]
        )

        deduped: list[str] = []
        seen: set[str] = set()
        for candidate in candidates:
            key = str(candidate)
            if key not in seen:
                seen.add(key)
                deduped.append(candidate)
        return deduped

    def _get_spa_index_html(self) -> str:
        # The dist directory can be refreshed while the long-running local stack
        # is serving requests. Re-resolve and retry before surfacing a 503.
        last_error: Optional[Exception] = None
        for _attempt in range(3):
            self.spa_dist_dir = self._resolve_spa_dist_dir()
            self.spa_index_path = join(self.spa_dist_dir, "index.html")

            for candidate in self._iter_spa_index_candidates():
                try:
                    if exists(candidate):
                        return load_text(candidate)
                except FileNotFoundError as exc:
                    last_error = exc
                    continue
                except OSError as exc:
                    last_error = exc
                    continue

            time.sleep(0.1)

        searched = ", ".join(str(path) for path in self._iter_spa_index_candidates())
        if last_error is not None:
            raise RuntimeError(f"SPA index not found after retry: {searched}; last_error={last_error}")
        raise RuntimeError(f"SPA index not found after retry: {searched}")

    @staticmethod
    def _git_head_commit() -> str:
        """Best-effort git HEAD for dev/source runs (empty string if unavailable).

        Mirrors the deployed chart-mcp / file-mcp reference so a local/source run
        still populates the WebUI About page when no container build-identity ENV
        is present. W28E-1863 fix-wave-d (WSC-014).
        """
        try:
            import subprocess
            from pathlib import Path

            repo_root = Path(__file__).resolve().parents[3]
            out = subprocess.run(
                ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
            if out.returncode == 0:
                return out.stdout.strip()
        except Exception:  # noqa: BLE001 - build identity must never crash a request
            return ""
        return ""

    def _build_identity(self) -> Dict[str, str]:
        """Return build/deploy identity for WSC-014 / PS-30 UI-R7.3.

        Source of truth is the container build: ``docker-build.sh`` stamps the
        image OCI ``org.opencontainers.image.revision`` label AND injects the
        matching runtime ENV, which ``cloud_dog_config`` surfaces as
        ``build.source_commit`` / ``build.source_branch`` / ``build.build_date`` /
        ``build.container_digest`` (env keys ``CLOUD_DOG__BUILD__SOURCE_COMMIT`` …
        routed through cloud_dog_config, NOT direct os.environ — RULES §1.4.1).
        For a dev/source run (no container ENV) ``source_commit`` falls back to
        the working-tree git HEAD so the About page is still populated locally.
        Modelled on the deployed chart-mcp reference. W28E-1863 fix-wave-d.
        """
        commit = str(self.config.get("build.source_commit", "") or "").strip()
        if not commit or commit == "unknown":
            commit = self._git_head_commit()
        branch = str(self.config.get("build.source_branch", "") or "").strip()
        if branch == "unknown":
            branch = ""
        build_date = str(self.config.get("build.build_date", "") or "").strip()
        digest = str(self.config.get("build.container_digest", "") or "").strip()
        env_name = str(self.config.get("log.environment", "") or "").strip()
        return {
            "source_commit": commit,
            "source_branch": branch,
            "build_date": build_date,
            "container_digest": digest,
            "environment": env_name,
        }

    def _build_runtime_config(self, request: Request) -> Dict[str, Any]:
        base_url = str(request.base_url).rstrip("/")
        browser_proxy_base = f"{base_url}/web"
        environment = str(self.config.get("log.environment") or "dev")
        return {
            "API_BASE_URL": browser_proxy_base,
            "MCP_BASE_URL": f"{browser_proxy_base}/api/mcp/messages",
            "A2A_BASE_URL": f"{base_url}/web/api/a2a/ws",
            "AUTH_MODE": "cookie",
            "ENV": environment,
            "SESSION_TIMEOUT_MINUTES": max(1, int(self.session_timeout / 60)),
            "APP_VERSION": __version__,
        }

    def _build_runtime_config_js(self, request: Request) -> str:
        config = self._build_runtime_config(request)
        environment = config.get("ENV", "dev")
        auth_mode = config.get("AUTH_MODE", "cookie")
        return (
            "const __origin = window.location.origin;\n"
            "window.__RUNTIME_CONFIG__ = Object.freeze({\n"
            f'  "API_BASE_URL": `${{__origin}}/web`,\n'
            f'  "MCP_BASE_URL": `${{__origin}}/web/api/mcp/messages`,\n'
            f'  "A2A_BASE_URL": `${{__origin}}/web/api/a2a/ws`,\n'
            f'  "AUTH_MODE": "{auth_mode}",\n'
            f'  "ENV": "{environment}",\n'
            f'  "SESSION_TIMEOUT_MINUTES": {int(config.get("SESSION_TIMEOUT_MINUTES", 30))},\n'
            f'  "APP_VERSION": "{config.get("APP_VERSION", __version__)}",\n'
            "});\n"
        )

    def _session_context_from_mapping(self, session_mapping: Dict[str, Any]) -> Dict[str, Any]:
        data = session_mapping.get("idam_session_data") or {}
        if not isinstance(data, dict):
            return {}
        extensions = load_session_extensions(data)
        context = extensions.get(_SESSION_EXTENSION_NAME)
        return dict(context) if isinstance(context, dict) else {}

    def _session_context_from_request(self, request: Request) -> Dict[str, Any]:
        return self._session_context_from_mapping(dict(request.session))

    def _establish_idam_session(self, request: Request, user) -> Dict[str, Any]:
        groups = [str(group.name) for group in getattr(user, "groups", [])]
        flat_role = FLAT_ADMIN_ROLE if bool(getattr(user, "is_system_admin", False)) else FLAT_READ_ONLY_ROLE
        for group in groups:
            candidate = normalise_flat_role(group)
            if candidate == FLAT_READ_WRITE_ROLE:
                flat_role = FLAT_READ_WRITE_ROLE
                break
            if candidate == FLAT_ADMIN_ROLE:
                flat_role = FLAT_ADMIN_ROLE
                break
        context = {
            "user_id": int(user.id),
            "username": str(user.username),
            "is_system_admin": bool(user.is_system_admin),
            "groups": groups,
            "flat_role": flat_role,
            "last_activity": time.time(),
        }
        session = self.idam_session_manager.create(str(user.id), ttl_seconds=int(self.session_timeout))
        session.data = apply_session_extensions(
            {
                "auth_type": "local_password",
                "session_timeout_seconds": int(self.session_timeout),
            },
            {_SESSION_EXTENSION_NAME: context},
        )
        request.session.clear()
        request.session["idam_session_id"] = session.session_id
        request.session["idam_session_data"] = session.data
        return context

    def _build_auth_user(self, request: Request, username: str) -> Dict[str, Any]:
        context = self._session_context_from_request(request)
        user_id = context.get("user_id")
        flat_role = normalise_flat_role(context.get("flat_role") or (FLAT_ADMIN_ROLE if str(username) == self.username else None))
        is_admin = role_is_admin(flat_role) or bool(context.get("is_system_admin", False)) or (str(username) == self.username)
        groups = context.get("groups") or []
        if not isinstance(groups, list):
            groups = [str(groups)]
        roles = [flat_role]
        permissions = sorted(permissions_for_role(flat_role))
        return {
            "id": str(user_id or username),
            "displayName": str(username),
            "email": f"{username}@local",
            "roles": roles,
            "permissions": permissions,
        }

    def _build_auth_status_payload(self, request: Request, username: str) -> Dict[str, Any]:
        context = self._session_context_from_request(request)
        flat_role = normalise_flat_role(context.get("flat_role") or (FLAT_ADMIN_ROLE if str(username) == self.username else None))
        is_admin = role_is_admin(flat_role) or bool(context.get("is_system_admin", False)) or (str(username) == self.username)
        return {
            "success": True,
            "username": str(username),
            "authenticated": True,
            "is_system_admin": is_admin,
            "role": flat_role,
            "roles": [flat_role],
            "session_timeout_seconds": int(self.session_timeout),
            "user": self._build_auth_user(request, username),
        }

    async def _parse_login_credentials(self, request: Request) -> tuple[str, str]:
        try:
            content_type = request.headers.get("content-type", "").lower()
            if "application/json" in content_type:
                data = await request.json()
                return str(data.get("username", "")).strip(), str(data.get("password", ""))
            form_data = await request.form()
            return str(form_data.get("username", "")).strip(), str(form_data.get("password", ""))
        except Exception as e:
            self.logger.error(f"Error parsing login request: {e}")
            raise HTTPException(status_code=400, detail="Invalid request format") from e

    async def _perform_login(self, request: Request) -> Dict[str, Any]:
        username, password = await self._parse_login_credentials(request)
        client_ip = request.client.host if request.client else "unknown"
        user_agent = request.headers.get("user-agent", "unknown")
        login_path = str(request.url.path or "/auth/login")

        try:
            user = self.user_manager.authenticate_local_user(username, password) if self.user_manager else None
            if user and user.is_valid():
                context = self._establish_idam_session(request, user)

                if user.force_password_renewal:
                    context["force_password_renewal"] = True
                    request.session["idam_session_data"] = apply_session_extensions(
                        dict(request.session.get("idam_session_data") or {}),
                        {_SESSION_EXTENSION_NAME: context},
                    )
                    idam_session = self.idam_session_manager.get(str(request.session.get("idam_session_id")))
                    if idam_session is not None:
                        idam_session.data = dict(request.session.get("idam_session_data") or {})
                    self._log_access(
                        user.id,
                        request.session.get("idam_session_id"),
                        "login",
                        client_ip,
                        user_agent,
                        login_path,
                        "POST",
                        200,
                        username=username,
                        password_renewal_required=True,
                    )
                    return {
                        "success": True,
                        "message": "Logged in - password renewal required",
                        "force_password_renewal": True,
                        "session_timeout": self.session_timeout,
                        "user": self._build_auth_user(request, username),
                    }

                self._log_access(
                    user.id,
                    request.session.get("idam_session_id"),
                    "login",
                    client_ip,
                    user_agent,
                    login_path,
                    "POST",
                    200,
                    username=username,
                )
                return {
                    "success": True,
                    "message": "Logged in",
                    "session_timeout": self.session_timeout,
                    "authenticated": True,
                    "user": self._build_auth_user(request, username),
                }
        except HTTPException:
            raise
        except Exception as e:
            self.logger.error(f"Error in user authentication: {e}")

        self._log_access(
            None,
            request.session.get("idam_session_id"),
            "login_failed",
            client_ip,
            user_agent,
            login_path,
            "POST",
            401,
            username=username,
        )
        raise HTTPException(status_code=401, detail="Invalid credentials")

    def _clear_session(self, request: Request) -> None:
        session_id = request.session.get("idam_session_id")
        if session_id:
            self.idam_session_manager.end(str(session_id))
        request.session.clear()

    def _serve_spa_shell(self) -> HTMLResponse:
        try:
            content = self._get_spa_index_html()
        except Exception as e:
            self.logger.error(f"Error loading SPA index: {e}")
            return HTMLResponse(
                content=f"<html><body><h1>SPA bundle missing</h1><p>{e}</p></body></html>",
                status_code=503,
            )

        return HTMLResponse(
            content=content,
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )
    
    def _check_auth(self, request: Request):
        """
        Check if user is authenticated via session and session is not expired.
        Optionally validates user via UserManager if available.
        
        Returns:
            str: Username if authenticated and valid, None otherwise
        """
        session_id = request.session.get("idam_session_id")
        context = self._session_context_from_request(request)
        if not session_id or not context:
            return None

        idam_session = self.idam_session_manager.get(str(session_id))
        if idam_session is not None:
            if idam_session.state != "active":
                request.session.clear()
                return None
            if idam_session.expires_at <= datetime.now(timezone.utc):
                self.idam_session_manager.end(str(session_id))
                request.session.clear()
                return None
        
        # Check session timeout (inactivity)
        last_activity = context.get("last_activity")
        if last_activity:
            elapsed = time.time() - last_activity
            if elapsed > self.session_timeout:
                # Session expired due to inactivity - auto-logout
                self.idam_session_manager.end(str(session_id))
                request.session.clear()
                return None
        
        # Update last activity timestamp on every request (refresh session)
        context["last_activity"] = time.time()
        data = apply_session_extensions(
            dict(request.session.get("idam_session_data") or {}),
            {_SESSION_EXTENSION_NAME: context},
        )
        request.session["idam_session_data"] = data
        if idam_session is not None:
            idam_session.data = data
        
        username = context.get("username")
        
        # Optionally validate user via UserManager if available
        if self.user_manager and username:
            try:
                user_id = context.get("user_id")
                if user_id:
                    # Try to get user from database to verify they still exist and are valid
                    user = self.user_manager.get_user_by_id(user_id)
                    if not user or not user.is_valid():
                        # User no longer exists or is invalid - clear session
                        self.logger.warning(f"Session user {username} (ID: {user_id}) is no longer valid - clearing session")
                        request.session.clear()
                        return None
            except Exception as e:
                # If user validation fails, log but don't fail the request
                # Fall back to basic session check
                self.logger.debug(f"User validation error (non-critical): {e}")
        
        return username

    def _check_auth_ws(self, websocket: WebSocket):
        """Check WebSocket session auth (cookie-based)."""
        session = getattr(websocket, "session", None)
        if session is None:
            session = websocket.scope.get("session", {})

        if not session:
            return None
        context = self._session_context_from_mapping(dict(session))
        if not context:
            return None

        last_activity = context.get("last_activity")
        if last_activity:
            elapsed = time.time() - last_activity
            if elapsed > self.session_timeout:
                return None

        return context.get("username")

    def _build_ws_ssl_context(self, *, verify_tls: bool) -> Optional[ssl.SSLContext]:
        if verify_tls:
            return ssl.create_default_context()
        return ssl._create_unverified_context()

    @staticmethod
    def _a2a_http_base_url_from_ws(ws_url: str) -> str:
        base_url = str(ws_url or "").strip()
        if base_url.startswith("wss://"):
            base_url = "https://" + base_url[len("wss://"):]
        elif base_url.startswith("ws://"):
            base_url = "http://" + base_url[len("ws://"):]
        return base_url.rstrip("/")

    def _open_upstream_ws(self, url: str, headers: Dict[str, str], ssl_context):
        """Open outbound websocket with runtime-compatible header argument."""
        connect_sig = inspect.signature(websockets.connect)
        if "additional_headers" in connect_sig.parameters:
            return websockets.connect(
                url,
                additional_headers=headers,
                ssl=ssl_context,
            )
        return websockets.connect(
            url,
            extra_headers=headers,
            ssl=ssl_context,
        )
    
    def _log_access(self, user_id, session_id, action, client_ip, user_agent, endpoint, method, status_code, **kwargs):
        """
        Log access events for audit purposes.
        
        Args:
            user_id: User ID (if available)
            session_id: Session ID (if available)
            action: Action name (e.g., 'login', 'login_failed')
            client_ip: Client IP address
            user_agent: User agent string
            endpoint: Endpoint path
            method: HTTP method
            status_code: HTTP status code
            **kwargs: Additional fields (e.g., username)
        """
        username = kwargs.get('username', 'unknown')
        status_code_int = int(status_code)
        outcome = "success" if status_code_int < 400 else "error"
        log_extra = {
            "event_type": f"security.{str(action or 'access')}",
            "action": str(action or "access"),
            "outcome": outcome,
            "user_id": user_id,
            "username": str(username or "unknown"),
            "session_id": session_id,
            "client_ip": str(client_ip or "unknown"),
            "user_agent": str(user_agent or ""),
            "endpoint": str(endpoint or "/"),
            "method": str(method or "GET"),
            "status_code": status_code_int,
        }
        for key, value in kwargs.items():
            if key == "username":
                continue
            if value is not None:
                log_extra[key] = value
        self.access_logger.info("web_access_event", extra=log_extra)
        try:
            actor_id = str(username or user_id or session_id or "anonymous")
            actor_type = "user" if actor_id not in {"unknown", "anonymous"} else "service"
            self.audit_logger.log_security(
                actor=Actor(type=actor_type, id=actor_id),
                action=str(action or "access"),
                target=Target(type="web_endpoint", id=str(endpoint or "/")),
                outcome=outcome,
                method=str(method or "GET"),
                status_code=status_code_int,
                client_ip=str(client_ip or "unknown"),
                user_agent=str(user_agent or ""),
            )
        except Exception:
            self.logger.debug("Audit emission failed for web access event", exc_info=True)
    
    async def _proxy_request(
        self,
        endpoint: str,
        method: str = "GET",
        data: Optional[Dict] = None,
        *,
        username: Optional[str] = None,
    ):
        """Proxy request to API server via WebApiProxy (cloud_dog_api_kit)."""
        extra: Dict[str, str] = {"X-Request-Source": "webui"}
        if username:
            extra["X-Request-User"] = str(username)
        request_id = get_request_id()
        if request_id:
            extra["X-Request-Id"] = request_id
        correlation_id = get_proxy_correlation_id()
        if correlation_id:
            extra["X-Correlation-Id"] = correlation_id

        async with self._proxy_semaphore:
            result = await self._api_proxy.request(method, endpoint, json=data, headers=extra)
        self.access_logger.debug(f"PROXY - {method} {endpoint} -> {result.status_code}")

        if result.error and result.status_code == 502:
            raise HTTPException(status_code=503, detail=f"API server unavailable at {self.api_base_url}. Is it running?")
        if result.error and result.status_code == 504:
            raise HTTPException(status_code=504, detail="API server request timed out")

        import json as _json
        response_data = result.data
        endpoint_path = endpoint.split("?", 1)[0].rstrip("/")
        if result.status_code == 403 and endpoint_path in {"/query", "/query-sync"}:
            if isinstance(response_data, dict):
                detail = response_data.get("detail")
                if isinstance(detail, str) and "Permission denied: job.dispatch" in detail:
                    response_data = {**response_data, "detail": detail.replace("job.dispatch", "query.execute")}
        body = _json.dumps(response_data) if isinstance(response_data, (dict, list)) else str(response_data or "")
        content_type = result.headers.get("content-type", "application/json")
        media_type = content_type.split(";")[0].strip() if content_type else "application/json"
        return Response(content=body.encode(), status_code=result.status_code, media_type=media_type)

    async def _proxy_mcp_request(
        self,
        endpoint: str,
        method: str = "GET",
        data: Optional[Dict] = None,
        *,
        username: Optional[str] = None,
        override_key: Optional[str] = None,
    ):
        """Proxy request to MCP server via WebApiProxy (cloud_dog_api_kit).

        PS-72 v2 §7: the console lets an operator supply an API-key override so the
        request is evaluated under a *different* identity's RBAC (e.g. a viewer key to
        prove denial). When provided, forward it as the MCP client key so the MCP tier
        applies that key's permissions; otherwise fall back to the server proxy key.
        """
        extra: Dict[str, str] = {"X-Request-Source": "webui"}
        override_key = (override_key or "").strip()
        client_key = override_key or self.mcp_proxy_api_key
        if client_key:
            extra[self.mcp_client_api_key_header or "X-API-Key"] = client_key
        if username:
            extra["X-Request-User"] = str(username)
        request_id = get_request_id()
        if request_id:
            extra["X-Request-Id"] = request_id
        correlation_id = get_proxy_correlation_id()
        if correlation_id:
            extra["X-Correlation-Id"] = correlation_id

        result = await self._mcp_proxy.request(method, endpoint, json=data, headers=extra)
        self.access_logger.debug(f"MCP PROXY - {method} {endpoint} -> {result.status_code}")

        if result.error and result.status_code == 502:
            raise HTTPException(status_code=503, detail=f"MCP server unavailable at {self.mcp_proxy_url}. Is it running?")
        if result.error and result.status_code == 504:
            raise HTTPException(status_code=504, detail="MCP server request timed out")

        import json as _json
        body = _json.dumps(result.data) if isinstance(result.data, (dict, list)) else str(result.data or "")
        content_type = result.headers.get("content-type", "application/json")
        media_type = content_type.split(";")[0].strip() if content_type else "application/json"
        return Response(content=body.encode(), status_code=result.status_code, media_type=media_type)

    async def _proxy_a2a_request(
        self,
        endpoint: str,
        method: str = "GET",
        data: Optional[Dict] = None,
        *,
        username: Optional[str] = None,
    ):
        """Proxy request to the A2A sidecar HTTP surface."""
        extra: Dict[str, str] = {"X-Request-Source": "webui"}
        if self.a2a_proxy_api_key:
            extra[self.a2a_client_api_key_header or "X-API-Key"] = self.a2a_proxy_api_key
        if username:
            extra["X-Request-User"] = str(username)
        request_id = get_request_id()
        if request_id:
            extra["X-Request-Id"] = request_id
        correlation_id = get_proxy_correlation_id()
        if correlation_id:
            extra["X-Correlation-Id"] = correlation_id

        result = await self._a2a_proxy.request(method, endpoint, json=data, headers=extra)
        self.access_logger.debug(f"A2A PROXY - {method} {endpoint} -> {result.status_code}")

        if result.error and result.status_code == 502:
            raise HTTPException(status_code=503, detail=f"A2A server unavailable at {self.a2a_http_base_url}. Is it running?")
        if result.error and result.status_code == 504:
            raise HTTPException(status_code=504, detail="A2A server request timed out")

        import json as _json
        body = _json.dumps(result.data) if isinstance(result.data, (dict, list)) else str(result.data or "")
        content_type = result.headers.get("content-type", "application/json")
        media_type = content_type.split(";")[0].strip() if content_type else "application/json"
        return Response(content=body.encode(), status_code=result.status_code, media_type=media_type)
    
    def _setup_routes(self):
        """Setup web routes"""

        async def _request_payload(request: Request) -> Optional[Dict[str, Any]]:
            if request.method.upper() not in {"POST", "PUT", "PATCH"}:
                return None
            raw_body = await request.body()
            if not raw_body:
                return None
            content_type = request.headers.get("content-type", "").lower()
            if "application/json" in content_type:
                return await request.json()
            return None

        def _with_query(endpoint: str, request: Request) -> str:
            query = str(request.url.query or "").strip()
            if not query:
                return endpoint
            separator = "&" if "?" in endpoint else "?"
            return f"{endpoint}{separator}{query}"

        def _console_override_key(request: Request) -> Optional[str]:
            """PS-72 v2 §7 console API-key override.

            The browser MCP/A2A console attaches ``X-API-Key`` only when the operator
            types an override into the console's API-key field; a plain cookie-authed
            request carries no such header. Extract it so the proxy can evaluate the
            call under that key's RBAC instead of the server proxy key.
            """
            for header_name in ("X-API-Key", self.mcp_client_api_key_header or "", self.a2a_client_api_key_header or ""):
                if not header_name:
                    continue
                value = request.headers.get(header_name)
                if value and value.strip():
                    return value.strip()
            return None

        def _canonical_redirect(request: Request, target: str) -> RedirectResponse:
            return RedirectResponse(url=_with_query(target, request), status_code=308)

        def _session_is_admin(request: Request, username: str) -> bool:
            context = self._session_context_from_request(request)
            return (
                role_is_admin(context.get("flat_role"))
                or bool(context.get("is_system_admin", False))
                or str(username) == self.username
            )

        def _session_flat_role(request: Request, username: str) -> str:
            context = self._session_context_from_request(request)
            if str(username) == self.username:
                return FLAT_ADMIN_ROLE
            return normalise_flat_role(context.get("flat_role"))

        def _deny_read_only_write_if_needed(request: Request, username: str) -> None:
            if request.method.upper() not in {"POST", "PUT", "PATCH", "DELETE"}:
                return
            path = str(request.url.path or "").rstrip("/")
            if path.endswith("/query") or path.endswith("/query-sync"):
                return
            flat_role = _session_flat_role(request, username)
            if role_can_write(flat_role):
                return
            if not is_write_gated_data_path(path):
                return
            raise HTTPException(
                status_code=403,
                detail={
                    "detail": "read-only role: write operations are not permitted",
                    "role": FLAT_READ_ONLY_ROLE,
                },
            )

        def _session_principals(request: Request, username: str) -> set[str]:
            values = {str(username)}
            user_id = self._session_context_from_request(request).get("user_id")
            if user_id is not None:
                values.add(str(user_id))
            return {value for value in values if value}

        def _job_actor(job: Dict[str, Any]) -> str:
            for key in ("actor", "request_auth_identity", "submitted_by", "username", "user_id"):
                value = job.get(key)
                if value is not None and str(value).strip():
                    return str(value).strip()
            return ""

        def _decode_proxy_json(response: Response) -> Any:
            raw = getattr(response, "body", b"") or b""
            if isinstance(raw, str):
                raw_text = raw
            else:
                raw_text = raw.decode("utf-8", errors="replace")
            return json.loads(raw_text) if raw_text else None

        def _json_response_like(response: Response, payload: Any) -> Response:
            return Response(
                content=json.dumps(payload, default=str).encode("utf-8"),
                status_code=response.status_code,
                media_type="application/json",
            )

        def _require_job_visibility(job: Dict[str, Any], request: Request, username: str) -> None:
            if _session_is_admin(request, username):
                return
            actor = _job_actor(job)
            if actor and actor in _session_principals(request, username):
                return
            raise HTTPException(status_code=403, detail="403 Forbidden: job belongs to another actor")

        async def _get_authorized_job(job_id: str, request: Request, username: str) -> Dict[str, Any]:
            response = await self._proxy_request(f"/jobs/{job_id}", username=username)
            if response.status_code >= 400:
                raise HTTPException(status_code=response.status_code, detail=_decode_proxy_json(response))
            job = _decode_proxy_json(response)
            if not isinstance(job, dict):
                raise HTTPException(status_code=502, detail="Invalid job response from API server")
            _require_job_visibility(job, request, username)
            return job

        def _filter_jobs_payload(payload: Any, request: Request, username: str) -> Any:
            if _session_is_admin(request, username) or not isinstance(payload, dict):
                return payload
            jobs = payload.get("jobs")
            if not isinstance(jobs, list):
                return payload
            principals = _session_principals(request, username)
            visible_jobs = [
                job
                for job in jobs
                if isinstance(job, dict) and (_job_actor(job) in principals)
            ]
            next_payload = dict(payload)
            next_payload["jobs"] = visible_jobs
            next_payload["total_jobs"] = len(visible_jobs)
            next_payload["running"] = sum(
                1
                for job in visible_jobs
                if str(job.get("native_status") or job.get("status") or "").lower() in {"running", "dispatched"}
            )
            next_payload["pending"] = sum(
                1
                for job in visible_jobs
                if str(job.get("native_status") or job.get("status") or "").lower() in {"created", "validated", "queued", "scheduled"}
            )
            return next_payload

        async def _proxy_jobs_request(path: str, request: Request, username: str) -> Response:
            logical_path = str(path or "jobs").strip("/")
            method = request.method.upper()

            if logical_path == "jobs" and method == "GET":
                response = await self._proxy_request(_with_query("/jobs", request), username=username)
                if response.status_code >= 400:
                    return response
                return _json_response_like(response, _filter_jobs_payload(_decode_proxy_json(response), request, username))

            if logical_path == "jobs/sync" and method == "POST":
                return await self._proxy_request("/jobs/sync", method="POST", username=username)

            parts = logical_path.split("/")
            if len(parts) < 2 or parts[0] != "jobs":
                payload = await _request_payload(request)
                return await self._proxy_request(_with_query(f"/{logical_path}", request), method=method, data=payload, username=username)

            job_id = parts[1]
            if method == "GET" and len(parts) == 2:
                response = await self._proxy_request(f"/jobs/{job_id}", username=username)
                if response.status_code >= 400:
                    return response
                job = _decode_proxy_json(response)
                if isinstance(job, dict):
                    _require_job_visibility(job, request, username)
                return response

            if method == "GET" and len(parts) == 3 and parts[2] == "result":
                await _get_authorized_job(job_id, request, username)
                return await self._proxy_request(_with_query(f"/jobs/{job_id}/result", request), username=username)

            if method == "DELETE" and len(parts) == 2:
                if not _session_is_admin(request, username):
                    raise HTTPException(status_code=403, detail="Forbidden: delete requires admin")
                response = await self._proxy_request(f"/jobs/{job_id}", method="DELETE", username=username)
                context = self._session_context_from_request(request)
                self._log_access(
                    context.get("user_id"),
                    request.session.get("idam_session_id"),
                    "job_delete",
                    request.client.host if request.client else "unknown",
                    request.headers.get("user-agent", "unknown"),
                    f"/jobs/{job_id}",
                    "DELETE",
                    response.status_code,
                    username=username,
                    job_id=job_id,
                )
                return response

            if method == "POST" and len(parts) == 3 and parts[2] in {"rerun", "stop", "cancel"}:
                await _get_authorized_job(job_id, request, username)
                action = "stop" if parts[2] == "cancel" else parts[2]
                response = await self._proxy_request(f"/jobs/{job_id}/{action}", method="POST", username=username)
                context = self._session_context_from_request(request)
                self._log_access(
                    context.get("user_id"),
                    request.session.get("idam_session_id"),
                    f"job_{action}",
                    request.client.host if request.client else "unknown",
                    request.headers.get("user-agent", "unknown"),
                    f"/jobs/{job_id}/{action}",
                    "POST",
                    response.status_code,
                    username=username,
                    job_id=job_id,
                )
                return response

            payload = await _request_payload(request)
            return await self._proxy_request(_with_query(f"/{logical_path}", request), method=method, data=payload, username=username)
        
        @self.app.get("/login", response_class=HTMLResponse)
        async def login_page():
            """Serve the monorepo SPA shell for the login route."""
            return self._serve_spa_shell()

        @self.app.post("/login")
        async def login(request: Request):
            """Legacy login endpoint retained for compatibility."""
            return await self._perform_login(request)

        @self.app.post("/auth/login")
        async def auth_login(request: Request):
            """Cookie-auth login endpoint in monorepo auth-adapter shape."""
            return await self._perform_login(request)

        @self.app.get("/auth/me")
        async def auth_me(request: Request):
            """Cookie-auth session introspection endpoint."""
            username = self._check_auth(request)
            if not username:
                raise HTTPException(status_code=401, detail="Not authenticated")
            return {"authenticated": True, "user": self._build_auth_user(request, username)}

        @self.app.post("/auth/logout")
        async def auth_logout(request: Request):
            """Cookie-auth logout endpoint."""
            context = self._session_context_from_request(request)
            username = context.get("username", "unknown")
            user_id = context.get("user_id")
            client_ip = request.client.host if request.client else "unknown"
            self._log_access(
                user_id,
                request.session.get("idam_session_id"),
                "logout",
                client_ip,
                request.headers.get("user-agent", "unknown"),
                "/auth/logout",
                "POST",
                200,
                username=username,
            )
            self._clear_session(request)
            return {"success": True}

        @self.app.get("/logout")
        async def logout(request: Request):
            """Legacy logout endpoint retained for compatibility."""
            context = self._session_context_from_request(request)
            username = context.get("username", "unknown")
            user_id = context.get("user_id")
            client_ip = request.client.host if request.client else "unknown"
            self._log_access(
                user_id,
                request.session.get("idam_session_id"),
                "logout",
                client_ip,
                request.headers.get("user-agent", "unknown"),
                "/logout",
                "GET",
                302,
                username=username,
            )
            self._clear_session(request)
            return RedirectResponse(url="/login", status_code=302)

        @self.app.get("/", response_class=HTMLResponse)
        async def root(request: Request):
            """Serve the SPA shell for the browser root entrypoint."""
            return self._serve_spa_shell()

        @self.app.get("/ui")
        async def ui_root(request: Request):
            """Serve the SPA shell for the legacy browser entrypoint."""
            return self._serve_spa_shell()

        @self.app.get("/runtime-config.js", response_class=Response)
        async def runtime_config(request: Request):
            """Runtime config consumed by the monorepo SPA."""
            return Response(
                content=self._build_runtime_config_js(request),
                media_type="application/javascript",
                headers={"Cache-Control": "no-cache, no-store, must-revalidate, max-age=0"},
            )

        @self.app.get("/home", response_class=HTMLResponse)
        async def home(request: Request):
            """Serve the SPA shell for the home route."""
            username = self._check_auth(request)
            context = self._session_context_from_request(request)
            if not username:
                self._log_access(
                    context.get("user_id"),
                    request.session.get("idam_session_id"),
                    "home_redirect_login",
                    request.client.host if request.client else "unknown",
                    request.headers.get("user-agent", "unknown"),
                    "/home",
                    "GET",
                    302,
                    username=None,
                    authenticated=False,
                    session_keys=list(dict(request.session).keys()),
                )
                return RedirectResponse(url="/login", status_code=302)
            self._log_access(
                context.get("user_id"),
                request.session.get("idam_session_id"),
                "home_access",
                request.client.host if request.client else "unknown",
                request.headers.get("user-agent", "unknown"),
                "/home",
                "GET",
                200,
                username=username,
                authenticated=bool(username),
                session_keys=list(dict(request.session).keys()),
            )
            return self._serve_spa_shell()

        async def _serve_authenticated_spa_route(request: Request, route_path: str):
            username = self._check_auth(request)
            context = self._session_context_from_request(request)
            self._log_access(
                context.get("user_id"),
                request.session.get("idam_session_id"),
                "spa_route_access",
                request.client.host if request.client else "unknown",
                request.headers.get("user-agent", "unknown"),
                route_path,
                "GET",
                200,
                username=username,
                authenticated=bool(username),
                session_keys=list(dict(request.session).keys()),
            )
            return self._serve_spa_shell()

        @self.app.get("/search", response_class=HTMLResponse)
        async def search_route(request: Request):
            return await _serve_authenticated_spa_route(request, "/search")

        @self.app.get("/query", response_class=HTMLResponse)
        async def query_alias_route(request: Request):
            return _canonical_redirect(request, "/search")

        @self.app.get("/jobs", response_class=HTMLResponse)
        async def jobs_route(request: Request):
            return _canonical_redirect(request, "/system/jobs")

        @self.app.get("/context", response_class=HTMLResponse)
        async def context_route(request: Request):
            return await _serve_authenticated_spa_route(request, "/context")

        @self.app.get("/tables", response_class=HTMLResponse)
        async def tables_route(request: Request):
            return await _serve_authenticated_spa_route(request, "/tables")

        @self.app.get("/activity", response_class=HTMLResponse)
        async def activity_route(request: Request):
            return await _serve_authenticated_spa_route(request, "/activity")

        @self.app.get("/logs", response_class=HTMLResponse)
        async def logs_route(request: Request):
            return _canonical_redirect(request, "/audit-log")

        @self.app.get("/config", response_class=HTMLResponse)
        async def config_route(request: Request):
            return await _serve_authenticated_spa_route(request, "/config")

        @self.app.get("/docs", response_class=HTMLResponse)
        async def docs_route(request: Request):
            return _canonical_redirect(request, "/developer/api-docs")

        @self.app.get("/audit-log", response_class=HTMLResponse)
        async def audit_log_route(request: Request):
            return await _serve_authenticated_spa_route(request, "/audit-log")

        @self.app.get("/developer/api-docs", response_class=HTMLResponse)
        async def developer_api_docs_route(request: Request):
            return await _serve_authenticated_spa_route(request, "/developer/api-docs")

        @self.app.get("/developer/mcp-console", response_class=HTMLResponse)
        async def developer_mcp_console_route(request: Request):
            return await _serve_authenticated_spa_route(request, "/developer/mcp-console")

        @self.app.get("/developer/a2a-console", response_class=HTMLResponse)
        async def developer_a2a_console_route(request: Request):
            return await _serve_authenticated_spa_route(request, "/developer/a2a-console")

        @self.app.get("/system/jobs", response_class=HTMLResponse)
        async def system_jobs_route(request: Request):
            return await _serve_authenticated_spa_route(request, "/system/jobs")

        @self.app.get("/system/settings", response_class=HTMLResponse)
        async def system_settings_route(request: Request):
            return await _serve_authenticated_spa_route(request, "/system/settings")

        @self.app.get("/system/about", response_class=HTMLResponse)
        async def system_about_route(request: Request):
            return await _serve_authenticated_spa_route(request, "/system/about")

        @self.app.get("/settings", response_class=HTMLResponse)
        async def settings_alias_route(request: Request):
            return _canonical_redirect(request, "/system/settings")

        @self.app.get("/about", response_class=HTMLResponse)
        async def about_alias_route(request: Request):
            return _canonical_redirect(request, "/system/about")

        @self.app.get("/admin", response_class=HTMLResponse)
        async def admin_route(request: Request):
            return await _serve_authenticated_spa_route(request, "/admin")

        @self.app.get("/admin/{subpath:path}", response_class=HTMLResponse)
        async def admin_subroute(request: Request, subpath: str):
            return await _serve_authenticated_spa_route(request, f"/admin/{subpath}")

        @self.app.get("/mcp", response_class=HTMLResponse)
        async def mcp_route(request: Request):
            return _canonical_redirect(request, "/developer/mcp-console")

        @self.app.get("/a2a", response_class=HTMLResponse)
        async def a2a_route(request: Request):
            return _canonical_redirect(request, "/developer/a2a-console")

        @self.app.get("/console/mcp", response_class=HTMLResponse)
        async def mcp_console_route(request: Request):
            return _canonical_redirect(request, "/developer/mcp-console")

        @self.app.get("/console/a2a", response_class=HTMLResponse)
        async def a2a_console_route(request: Request):
            return _canonical_redirect(request, "/developer/a2a-console")

        @self.app.get("/a2a-console", response_class=HTMLResponse)
        async def a2a_console_alias(request: Request):
            return _canonical_redirect(request, "/developer/a2a-console")

        @self.app.get("/mcp-console", response_class=HTMLResponse)
        async def mcp_console_alias(request: Request):
            return _canonical_redirect(request, "/developer/mcp-console")

        @self.app.get("/health")
        async def health():
            """Health endpoint."""
            return {"status": "healthy", "application": "SQL Agent Web Interface", "version": "1.0.0"}

        @self.app.on_event("startup")
        async def _prewarm_api_cache():
            """Pre-warm the API proxy cache so first browser request is fast."""
            try:
                import asyncio
                warmup_paths = ["/jobs?limit=1", "/admin/groups", "/admin/users?include_disabled=false"]
                for path in warmup_paths:
                    try:
                        await self._api_proxy.request("GET", path, headers={"X-API-Key": self.api_key, "X-Request-Source": "prewarm"})
                    except Exception:
                        pass
                self.logger.info(f"API cache pre-warmed for {len(warmup_paths)} paths")
            except Exception as exc:
                self.logger.warning(f"API cache pre-warm failed: {exc}")

        @self.app.get("/ready")
        async def ready():
            """Readiness endpoint"""
            return {"status": "healthy", "checks": {}, "version": "1.0.0"}

        @self.app.get("/live")
        async def live():
            """Liveness endpoint"""
            return {"status": "healthy", "application": "SQL Agent Web Interface", "version": "1.0.0"}

        @self.app.get("/status")
        async def status():
            """Status endpoint."""
            return {"status": "healthy", "application": "SQL Agent Web Interface", "version": "1.0.0"}
        
        @self.app.get("/test-auth")
        async def test_auth(request: Request):
            """Test authentication endpoint - shows current auth status"""
            username = self._check_auth(request)
            session_data = dict(request.session)
            return {
                "authenticated": username is not None,
                "username": username,
                "session_keys": list(session_data.keys()),
                "session_data": {k: str(v) for k, v in session_data.items() if k != "authenticated"},  # Convert to string for JSON
                "server_config": {
                    "username": self.username,
                    "session_timeout": self.session_timeout,
                    "api_base_url": self.api_base_url
                }
            }
        
        @self.app.post("/test-auth-login")
        async def test_auth_login(request: Request):
            """Test login endpoint - delegates to the IDAM-backed login path."""
            return await self._perform_login(request)
        
        @self.app.get("/api/docs", response_class=HTMLResponse)
        async def api_docs_page(request: Request):
            """Serve the SPA shell for the legacy API docs route."""
            return await _serve_authenticated_spa_route(request, "/api/docs")

        @self.app.get("/api-docs", response_class=HTMLResponse)
        async def api_docs_alias_page(request: Request):
            """Redirect browser API docs alias to the canonical developer route."""
            return _canonical_redirect(request, "/developer/api-docs")

        @self.app.get("/openapi", response_class=HTMLResponse)
        async def openapi_alias_page(request: Request):
            """Redirect browser OpenAPI alias to the canonical developer route."""
            return _canonical_redirect(request, "/developer/api-docs")

        @self.app.get("/idam", response_class=HTMLResponse)
        async def idam_alias_root(request: Request):
            return _canonical_redirect(request, "/admin/users")

        @self.app.get("/idam/{subpath:path}", response_class=HTMLResponse)
        async def idam_alias_subroute(request: Request, subpath: str):
            target = {
                "users": "/admin/users",
                "groups": "/admin/groups",
                "api-keys": "/admin/api-keys",
                "roles": "/admin/roles",
                "rbac": "/admin/rbac",
            }.get(str(subpath).strip("/"))
            if not target:
                raise HTTPException(status_code=404, detail="Not Found")
            return _canonical_redirect(request, target)

        @self.app.get("/test")
        async def test_page():
            """Legacy debug page retired; keep the route as a compatibility redirect."""
            return RedirectResponse(url="/home", status_code=307)
        
        # ===== PROXY ENDPOINTS =====
        # All require authentication via session
        
        async def _require_auth(request: Request):
            """Dependency to require authentication"""
            username = self._check_auth(request)
            if not username:
                raise HTTPException(status_code=401, detail="Not authenticated")
            _deny_read_only_write_if_needed(request, username)
            return username

        async def _require_admin(request: Request, username: str = Depends(_require_auth)):
            """
            Dependency to require system-admin role in the Web UI session.

            The admin flag is read from the registered cloud_dog_idam session
            extension rather than from service-local session fields.
            """
            context = self._session_context_from_request(request)
            is_admin = bool(context.get("is_system_admin", False)) or (str(username) == self.username)
            if not is_admin:
                raise HTTPException(status_code=403, detail="Admin access required")
            return username

        @self.app.get("/web/openapi.json")
        async def browser_openapi_spec(username: str = Depends(_require_auth)):
            """Browser-prefixed OpenAPI alias that stays on the Web tier."""
            return await self._proxy_request("/openapi.json", username=username)

        @self.app.get("/web/api/auth/status")
        async def browser_auth_status(request: Request, username: str = Depends(_require_auth)):
            """Browser-prefixed auth status alias served by the Web tier."""
            return self._build_auth_status_payload(request, username)

        @self.app.get("/web/api/version")
        async def browser_api_version():
            """Browser-prefixed version alias — no auth required for status bar.

            W28E-1863 fix-wave-d (WSC-014 / PS-30 UI-R7.3): also surface the
            container build's source commit + build date + deployment identity
            (config-routed via ``_build_identity``, git-HEAD dev fallback) so the
            shared @cloud-dog/shell AboutPage can render build provenance. The FE
            fetches the logical ``/api/v1/version`` contract, which the web-tier
            path-rewrite middleware maps to this unauthenticated ``/web/api/version``
            route (see ``_rewrite_logical_web_api_version_paths``).
            """
            _build = self._build_identity()
            return {
                "application": "sql-agent-mcp-server",
                "version": __version__,
                "appVersion": __version__,
                "session_timeout_seconds": int(self.session_timeout),
                "source_commit": _build["source_commit"],
                "source_branch": _build["source_branch"],
                "build_date": _build["build_date"],
                "container_digest": _build["container_digest"],
                "environment": _build["environment"],
                # legacy field name any VersionInfo consumer may already read
                "commit": _build["source_commit"],
            }

        @self.app.api_route("/web/mcp/{path:path}", methods=["GET", "POST"])
        async def browser_mcp_direct_proxy(request: Request, path: str = "", username: str = Depends(_require_auth)):
            """Direct /web/mcp proxy for MCP Console POST calls."""
            endpoint = _with_query(f"/{path}" if path else "/", request)
            payload = await _request_payload(request)
            return await self._proxy_mcp_request(
                endpoint, method=request.method, data=payload, username=username,
                override_key=_console_override_key(request),
            )

        @self.app.post("/web/mcp")
        async def browser_mcp_root_post(request: Request, username: str = Depends(_require_auth)):
            """Root MCP POST proxy for tools/list and tools/call."""
            payload = await _request_payload(request)
            return await self._proxy_mcp_request(
                "/mcp", method="POST", data=payload, username=username,
                override_key=_console_override_key(request),
            )

        @self.app.get("/web/api/mcp/health")
        async def browser_mcp_health():
            """Browser-prefixed MCP health — no auth required for status bar."""
            try:
                return await self._proxy_mcp_request("/health", username="anonymous")
            except Exception:
                return {"status": "unknown"}

        @self.app.api_route("/web/api/mcp/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
        async def browser_mcp_proxy(path: str, request: Request, username: str = Depends(_require_auth)):
            """Browser-prefixed MCP proxy that stays on the Web tier."""
            endpoint = _with_query(f"/{path}", request)
            payload = await _request_payload(request)
            return await self._proxy_mcp_request(
                endpoint, method=request.method, data=payload, username=username,
                override_key=_console_override_key(request),
            )

        @self.app.get("/web/api/a2a/ws/.well-known/agent.json")
        @self.app.get("/web/api/a2a/.well-known/agent.json")
        async def browser_a2a_agent_card(username: str = Depends(_require_auth)):
            """Browser-prefixed authenticated A2A agent card."""
            try:
                return await self._proxy_a2a_request("/.well-known/agent.json", username=username)
            except Exception:
                return {"name": "sql-agent", "skills": []}

        @self.app.get("/web/api/a2a/health")
        async def browser_a2a_health():
            """Browser-prefixed A2A health alias — no auth required for status bar."""
            try:
                return await self._proxy_a2a_request("/health", username="anonymous")
            except Exception:
                return {"status": "unknown"}

        @self.app.get("/web/api/admin/permissions")
        async def browser_admin_permissions(username: str = Depends(_require_admin)):
            """Permission catalogue used by the shared IDAM roles component."""
            permission_values = {permission.value for permission in Permission}
            for grants in FLAT_ROLE_PERMISSIONS.values():
                permission_values.update(str(grant) for grant in grants)
            permissions = sorted(permission_values)
            return {"success": True, "permissions": permissions, "data": {"permissions": permissions}}

        @self.app.api_route("/web/api/admin/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
        async def browser_admin_proxy(path: str, request: Request, username: str = Depends(_require_admin)):
            """Browser-prefixed admin proxy that stays on the Web tier."""
            endpoint = _with_query(f"/admin/{path}", request)
            payload = await _request_payload(request)
            return await self._proxy_request(endpoint, method=request.method, data=payload, username=username)

        @self.app.api_route("/web/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
        async def browser_api_proxy(path: str, request: Request, username: str = Depends(_require_auth)):
            """Browser-prefixed general API proxy that stays on the Web tier."""
            if str(path or "").strip("/").startswith("jobs"):
                return await _proxy_jobs_request(path, request, username)
            endpoint = _with_query(f"/{path}", request)
            payload = await _request_payload(request)
            return await self._proxy_request(endpoint, method=request.method, data=payload, username=username)

        @self.app.api_route("/webapi/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
        async def browser_webapi_alias(path: str, request: Request, username: str = Depends(_require_auth)):
            """Thread-a `/webapi/*` alias for the browser-authenticated Web API surface."""
            if str(path or "").strip("/").startswith("jobs"):
                return await _proxy_jobs_request(path, request, username)
            endpoint = _with_query(f"/{path}", request)
            payload = await _request_payload(request)
            return await self._proxy_request(endpoint, method=request.method, data=payload, username=username)

        @self.app.post("/mcp")
        async def browser_mcp_thread_a_root(request: Request, username: str = Depends(_require_auth)):
            """Thread-a `/mcp` browser-authenticated alias with flat read-only write-gate."""
            payload = await _request_payload(request)
            return await self._proxy_mcp_request("/mcp", method="POST", data=payload, username=username)

        @self.app.api_route("/weba2a/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
        async def browser_weba2a_alias(path: str, request: Request, username: str = Depends(_require_auth)):
            """Thread-a `/weba2a/*` alias for browser-authenticated A2A calls."""
            endpoint = _with_query(f"/{path}", request)
            payload = await _request_payload(request)
            return await self._proxy_a2a_request(endpoint, method=request.method, data=payload, username=username)

        @self.app.websocket("/web/api/a2a/ws")
        @self.app.websocket("/api/a2a/ws")
        async def a2a_ws_proxy(websocket: WebSocket):
            """Web UI WebSocket proxy to A2A server (auth injected server-side)."""
            username = self._check_auth_ws(websocket)
            if not username:
                await websocket.close(code=1008)
                return

            await websocket.accept()

            extra_headers: Dict[str, str] = {}
            if self.a2a_require_client_api_key:
                extra_headers[self.a2a_client_api_key_header] = self.a2a_proxy_api_key

            ssl_context = None
            if self.a2a_proxy_url.lower().startswith("wss://"):
                ssl_context = self._build_ws_ssl_context(verify_tls=bool(self.a2a_proxy_verify_tls))

            try:
                async with self._open_upstream_ws(self.a2a_proxy_url, extra_headers, ssl_context) as upstream:

                    async def _client_to_upstream():
                        try:
                            while True:
                                message = await websocket.receive()
                                if message.get("type") == "websocket.disconnect":
                                    break
                                if message.get("text") is not None:
                                    await upstream.send(message["text"])
                                elif message.get("bytes") is not None:
                                    await upstream.send(message["bytes"])
                        except WebSocketDisconnect:
                            return
                        except Exception:
                            return

                    async def _upstream_to_client():
                        try:
                            async for msg in upstream:
                                if isinstance(msg, (bytes, bytearray)):
                                    await websocket.send_bytes(msg)
                                else:
                                    await websocket.send_text(msg)
                        except Exception:
                            return

                    done, pending = await asyncio.wait(
                        [asyncio.create_task(_client_to_upstream()), asyncio.create_task(_upstream_to_client())],
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    for task in pending:
                        task.cancel()
            except Exception as e:
                self.logger.warning(f"A2A WS proxy error: {e}")
                try:
                    await websocket.close(code=1011)
                except Exception:
                    return

        @self.app.get("/api/mcp/health")
        async def mcp_health(username: str = Depends(_require_auth)):
            """Proxy: MCP server health"""
            return await self._proxy_mcp_request("/health", username=username)

        @self.app.get("/api/a2a/health")
        async def a2a_health(username: str = Depends(_require_auth)):
            """Proxy: A2A server health"""
            return await self._proxy_a2a_request("/health", username=username)

        @self.app.post("/api/mcp/messages")
        async def mcp_messages(request: Dict, username: str = Depends(_require_auth)):
            """Proxy: MCP JSON-RPC messages"""
            return await self._proxy_mcp_request("/messages", method="POST", data=request, username=username)

        @self.app.get("/api/auth/status")
        async def webui_auth_status(request: Request, username: str = Depends(_require_auth)):
            """
            Web UI session status (NOT proxied to API server).

            This supports UI-only behaviour (e.g., showing admin-only panels) without exposing
            the server API key to the browser.
            """
            return self._build_auth_status_payload(request, username)
        
        @self.app.get("/api/health")
        async def api_health(username: str = Depends(_require_auth)):
            """Proxy: Health check"""
            return await self._proxy_request("/health", username=username)
        
        @self.app.get("/api/status")
        async def api_status(username: str = Depends(_require_auth)):
            """Proxy: Get server status"""
            return await self._proxy_request("/status", username=username)
        
        @self.app.get("/api/servers/mcp/status")
        async def mcp_server_status(username: str = Depends(_require_auth)):
            """Proxy: MCP server status (must be via API server)."""
            return await self._proxy_request("/servers/mcp/status", username=username)
        
        @self.app.get("/api/servers/a2a/status")
        async def a2a_server_status(username: str = Depends(_require_auth)):
            """Proxy: A2A server status (must be via API server)."""
            return await self._proxy_request("/servers/a2a/status", username=username)
        
        @self.app.get("/api/context")
        async def api_context(username: str = Depends(_require_auth)):
            """Proxy: Get context"""
            return await self._proxy_request("/context", username=username)
        
        @self.app.get("/api/context/full")
        async def api_context_full(username: str = Depends(_require_auth)):
            """Proxy: Get full context"""
            return await self._proxy_request("/context/full", username=username)
        
        @self.app.get("/api/context/validate")
        async def api_context_validate(username: str = Depends(_require_auth)):
            """Proxy: Validate all tables"""
            return await self._proxy_request("/context/validate", username=username)
        
        @self.app.get("/api/context/validate/{table_name}")
        async def api_context_validate_table(table_name: str, username: str = Depends(_require_auth)):
            """Proxy: Validate specific table"""
            return await self._proxy_request(f"/context/validate/{table_name}", username=username)
        
        @self.app.get("/api/context/validate/table/{table_name}/field/{field_name}")
        async def api_context_validate_field(table_name: str, field_name: str, username: str = Depends(_require_auth)):
            """Proxy: Validate specific field in a table"""
            return await self._proxy_request(f"/context/validate/table/{table_name}/field/{field_name}", username=username)
        
        @self.app.get("/api/context/validate/database")
        async def api_context_validate_database(username: str = Depends(_require_auth)):
            """Proxy: Validate database context"""
            return await self._proxy_request("/context/validate/database", username=username)
        
        @self.app.get("/api/context/validate/keywords")
        async def api_context_validate_keywords(username: str = Depends(_require_auth)):
            """Proxy: Validate keywords"""
            return await self._proxy_request("/context/validate/keywords", username=username)
        
        @self.app.get("/api/context/validate/system_context")
        async def api_context_validate_system_context(username: str = Depends(_require_auth)):
            """Proxy: Validate system context"""
            return await self._proxy_request("/context/validate/system_context", username=username)
        
        @self.app.get("/api/context/validate/semantic")
        async def api_context_validate_semantic(username: str = Depends(_require_auth)):
            """Proxy: Validate semantic interpretation"""
            return await self._proxy_request("/context/validate/semantic", username=username)

        # ----- i18n administration (proxy) -----
        @self.app.get("/api/context/i18n/status")
        async def api_i18n_status(username: str = Depends(_require_auth)):
            """Proxy: i18n status"""
            return await self._proxy_request("/context/i18n/status", username=username)

        @self.app.post("/api/context/i18n/build")
        async def api_i18n_build(request: Dict, username: str = Depends(_require_admin)):
            """Proxy: build i18n language (admin only)"""
            return await self._proxy_request("/context/i18n/build", method="POST", data=request, username=username)

        @self.app.post("/api/context/i18n/remove")
        async def api_i18n_remove(request: Dict, username: str = Depends(_require_admin)):
            """Proxy: remove i18n language (admin only)"""
            return await self._proxy_request("/context/i18n/remove", method="POST", data=request, username=username)

        # ----- user management (proxy) -----
        @self.app.get("/api/admin/profiles")
        async def api_admin_profiles(username: str = Depends(_require_admin)):
            """Proxy: list database profiles (admin only)"""
            return await self._proxy_request("/admin/profiles", username=username)

        @self.app.post("/api/admin/profiles")
        async def api_admin_create_profile(request: Dict, username: str = Depends(_require_admin)):
            """Proxy: create database profile (admin only)"""
            return await self._proxy_request("/admin/profiles", method="POST", data=request, username=username)

        @self.app.get("/api/admin/profiles/{profile_id}")
        async def api_admin_get_profile(profile_id: int, username: str = Depends(_require_admin)):
            """Proxy: get database profile (admin only)"""
            return await self._proxy_request(f"/admin/profiles/{profile_id}", username=username)

        @self.app.put("/api/admin/profiles/{profile_id}")
        async def api_admin_update_profile(profile_id: int, request: Dict, username: str = Depends(_require_admin)):
            """Proxy: update database profile (admin only)"""
            return await self._proxy_request(f"/admin/profiles/{profile_id}", method="PUT", data=request, username=username)

        @self.app.delete("/api/admin/profiles/{profile_id}")
        async def api_admin_delete_profile(profile_id: int, username: str = Depends(_require_admin)):
            """Proxy: delete database profile (admin only)"""
            return await self._proxy_request(f"/admin/profiles/{profile_id}", method="DELETE", username=username)

        @self.app.get("/api/admin/users")
        async def api_admin_users(include_disabled: bool = False, username: str = Depends(_require_admin)):
            """Proxy: list users (admin only)"""
            endpoint = f"/admin/users?include_disabled={str(bool(include_disabled)).lower()}"
            return await self._proxy_request(endpoint, username=username)

        @self.app.post("/api/admin/users")
        async def api_admin_create_user(request: Dict, username: str = Depends(_require_admin)):
            """Proxy: create user (admin only)"""
            return await self._proxy_request("/admin/users", method="POST", data=request, username=username)

        @self.app.get("/api/admin/users/{user_id}")
        async def api_admin_get_user(user_id: int, username: str = Depends(_require_admin)):
            """Proxy: get user (admin only)"""
            return await self._proxy_request(f"/admin/users/{user_id}", username=username)

        @self.app.put("/api/admin/users/{user_id}")
        async def api_admin_update_user(user_id: int, request: Dict, username: str = Depends(_require_admin)):
            """Proxy: update user (admin only)"""
            return await self._proxy_request(f"/admin/users/{user_id}", method="PUT", data=request, username=username)

        @self.app.delete("/api/admin/users/{user_id}")
        async def api_admin_delete_user(user_id: int, username: str = Depends(_require_admin)):
            """Proxy: delete user (admin only)"""
            return await self._proxy_request(f"/admin/users/{user_id}", method="DELETE", username=username)

        @self.app.post("/api/admin/users/{user_id}/disable")
        async def api_admin_disable_user(user_id: int, username: str = Depends(_require_admin)):
            """Proxy: disable user (admin only)"""
            return await self._proxy_request(f"/admin/users/{user_id}/disable", method="POST", username=username)

        @self.app.post("/api/admin/users/{user_id}/enable")
        async def api_admin_enable_user(user_id: int, username: str = Depends(_require_admin)):
            """Proxy: enable user (admin only)"""
            return await self._proxy_request(f"/admin/users/{user_id}/enable", method="POST", username=username)

        @self.app.get("/api/admin/users/{user_id}/api-keys")
        async def api_admin_list_user_keys(user_id: int, username: str = Depends(_require_admin)):
            """Proxy: list user API keys (admin only)"""
            return await self._proxy_request(f"/admin/users/{user_id}/api-keys", username=username)

        @self.app.post("/api/admin/users/{user_id}/api-keys")
        async def api_admin_create_user_key(user_id: int, request: Dict, username: str = Depends(_require_admin)):
            """Proxy: create user API key (admin only)"""
            return await self._proxy_request(f"/admin/users/{user_id}/api-keys", method="POST", data=request, username=username)

        @self.app.get("/api/admin/groups")
        async def api_admin_groups(username: str = Depends(_require_admin)):
            """Proxy: list groups (admin only)"""
            return await self._proxy_request("/admin/groups", username=username)

        @self.app.post("/api/admin/groups")
        async def api_admin_create_group(request: Dict, username: str = Depends(_require_admin)):
            """Proxy: create group (admin only)"""
            return await self._proxy_request("/admin/groups", method="POST", data=request, username=username)

        @self.app.get("/api/admin/groups/{group_id}")
        async def api_admin_get_group(group_id: int, username: str = Depends(_require_admin)):
            """Proxy: get group (admin only)"""
            return await self._proxy_request(f"/admin/groups/{group_id}", username=username)

        @self.app.put("/api/admin/groups/{group_id}")
        async def api_admin_update_group(group_id: int, request: Dict, username: str = Depends(_require_admin)):
            """Proxy: update group (admin only)"""
            return await self._proxy_request(f"/admin/groups/{group_id}", method="PUT", data=request, username=username)

        @self.app.delete("/api/admin/groups/{group_id}")
        async def api_admin_delete_group(group_id: int, username: str = Depends(_require_admin)):
            """Proxy: delete group (admin only)"""
            return await self._proxy_request(f"/admin/groups/{group_id}", method="DELETE", username=username)

        # ----- roles administration (proxy) — W28A-876 Gate 4b -----
        @self.app.get("/api/admin/roles")
        async def api_admin_roles(username: str = Depends(_require_admin)):
            """Proxy: list roles (admin only)"""
            return await self._proxy_request("/admin/roles", username=username)

        @self.app.post("/api/admin/roles")
        async def api_admin_create_role(request: Dict, username: str = Depends(_require_admin)):
            """Proxy: create role (admin only)"""
            return await self._proxy_request("/admin/roles", method="POST", data=request, username=username)

        @self.app.get("/api/admin/roles/{role_id}")
        async def api_admin_get_role(role_id: str, username: str = Depends(_require_admin)):
            """Proxy: get role (admin only)"""
            return await self._proxy_request(f"/admin/roles/{role_id}", username=username)

        @self.app.put("/api/admin/roles/{role_id}")
        async def api_admin_update_role(role_id: str, request: Dict, username: str = Depends(_require_admin)):
            """Proxy: update role (admin only)"""
            return await self._proxy_request(f"/admin/roles/{role_id}", method="PUT", data=request, username=username)

        @self.app.patch("/api/admin/roles/{role_id}")
        async def api_admin_patch_role(role_id: str, request: Dict, username: str = Depends(_require_admin)):
            """Proxy: patch role (admin only)"""
            return await self._proxy_request(f"/admin/roles/{role_id}", method="PATCH", data=request, username=username)

        @self.app.delete("/api/admin/roles/{role_id}")
        async def api_admin_delete_role(role_id: str, username: str = Depends(_require_admin)):
            """Proxy: delete role (admin only)"""
            return await self._proxy_request(f"/admin/roles/{role_id}", method="DELETE", username=username)

        @self.app.get("/api/admin/api-keys")
        async def api_admin_api_keys(include_disabled: bool = True, username: str = Depends(_require_admin)):
            """Proxy: list API keys (admin only)"""
            endpoint = f"/admin/api-keys?include_disabled={str(bool(include_disabled)).lower()}"
            return await self._proxy_request(endpoint, username=username)

        @self.app.post("/api/admin/api-keys")
        async def api_admin_create_api_key(request: Dict, username: str = Depends(_require_admin)):
            """Proxy: create API key (admin only)"""
            return await self._proxy_request("/admin/api-keys", method="POST", data=request, username=username)

        @self.app.get("/api/admin/api-keys/{api_key_id}")
        async def api_admin_get_api_key(api_key_id: int, username: str = Depends(_require_admin)):
            """Proxy: get API key (admin only)"""
            return await self._proxy_request(f"/admin/api-keys/{api_key_id}", username=username)

        @self.app.put("/api/admin/api-keys/{api_key_id}")
        async def api_admin_update_api_key(api_key_id: int, request: Dict, username: str = Depends(_require_admin)):
            """Proxy: update API key (admin only)"""
            return await self._proxy_request(f"/admin/api-keys/{api_key_id}", method="PUT", data=request, username=username)

        @self.app.post("/api/admin/api-keys/{api_key_id}/rotate")
        async def api_admin_rotate_api_key(api_key_id: int, request: Dict | None = None, username: str = Depends(_require_admin)):
            """Proxy: rotate API key (admin only)"""
            return await self._proxy_request(f"/admin/api-keys/{api_key_id}/rotate", method="POST", data=request or {}, username=username)

        @self.app.post("/api/admin/api-keys/{api_key_id}/revoke")
        async def api_admin_revoke_api_key(api_key_id: int, username: str = Depends(_require_admin)):
            """Proxy: revoke API key (admin only)"""
            return await self._proxy_request(f"/admin/api-keys/{api_key_id}/revoke", method="POST", username=username)

        @self.app.post("/api/admin/api-keys/{api_key_id}/expire")
        async def api_admin_expire_api_key(api_key_id: int, username: str = Depends(_require_admin)):
            """Proxy: expire API key (admin only)"""
            return await self._proxy_request(f"/admin/api-keys/{api_key_id}/expire", method="POST", username=username)

        @self.app.delete("/api/admin/api-keys/{api_key_id}")
        async def api_admin_delete_api_key(api_key_id: int, username: str = Depends(_require_admin)):
            """Proxy: delete API key (admin only)"""
            return await self._proxy_request(f"/admin/api-keys/{api_key_id}", method="DELETE", username=username)

        # ----- metadata administration (proxy) -----
        @self.app.get("/api/admin/metadata/text")
        async def api_admin_metadata_text(username: str = Depends(_require_admin)):
            """Proxy: get metadata text (admin only)"""
            return await self._proxy_request("/admin/metadata/text", username=username)

        @self.app.put("/api/admin/metadata/text")
        async def api_admin_metadata_text_update(request: Dict, username: str = Depends(_require_admin)):
            """Proxy: update metadata text (admin only)"""
            return await self._proxy_request("/admin/metadata/text", method="PUT", data=request, username=username)

        @self.app.get("/api/admin/metadata/records/{table_name}")
        async def api_admin_metadata_record_get(table_name: str, username: str = Depends(_require_admin)):
            """Proxy: get a per-table metadata record (admin only)"""
            return await self._proxy_request(f"/admin/metadata/records/{table_name}", username=username)

        @self.app.put("/api/admin/metadata/records/{table_name}")
        async def api_admin_metadata_record_put(table_name: str, request: Dict, rebuild: bool = True, username: str = Depends(_require_admin)):
            """Proxy: upsert a per-table metadata record (admin only)"""
            endpoint = f"/admin/metadata/records/{table_name}?rebuild={str(bool(rebuild)).lower()}"
            return await self._proxy_request(endpoint, method="PUT", data=request, username=username)
        
        @self.app.get("/api/jobs")
        async def api_jobs(request: Request, username: str = Depends(_require_auth)):
            """Proxy: List jobs"""
            return await _proxy_jobs_request("jobs", request, username)
        
        @self.app.post("/api/jobs/sync")
        async def api_jobs_sync(request: Request, username: str = Depends(_require_auth)):
            """Proxy: Sync job status"""
            return await _proxy_jobs_request("jobs/sync", request, username)
        
        @self.app.get("/api/jobs/{job_id}")
        async def api_job_detail(job_id: str, request: Request, username: str = Depends(_require_auth)):
            """Proxy: Get job details"""
            return await _proxy_jobs_request(f"jobs/{job_id}", request, username)
        
        @self.app.get("/api/jobs/{job_id}/result")
        async def api_job_result(job_id: str, request: Request, username: str = Depends(_require_auth)):
            """Proxy: Get job result with format"""
            return await _proxy_jobs_request(f"jobs/{job_id}/result", request, username)
        
        @self.app.delete("/api/jobs/{job_id}")
        async def api_job_delete(job_id: str, request: Request, username: str = Depends(_require_auth)):
            """Proxy: Delete job"""
            return await _proxy_jobs_request(f"jobs/{job_id}", request, username)
        
        @self.app.post("/api/jobs/{job_id}/rerun")
        async def api_job_rerun(job_id: str, request: Request, username: str = Depends(_require_auth)):
            """Proxy: Rerun job"""
            return await _proxy_jobs_request(f"jobs/{job_id}/rerun", request, username)
        
        @self.app.post("/api/jobs/{job_id}/stop")
        async def api_job_stop(job_id: str, request: Request, username: str = Depends(_require_auth)):
            """Proxy: Stop running job"""
            return await _proxy_jobs_request(f"jobs/{job_id}/stop", request, username)
        
        @self.app.get("/api/history")
        async def api_history(status: Optional[str] = None, limit: int = 100, username: str = Depends(_require_auth)):
            """Proxy: Get job history"""
            endpoint = "/history"
            if status:
                endpoint += f"?status={status}&limit={limit}"
            elif limit != 100:
                endpoint += f"?limit={limit}"
            return await self._proxy_request(endpoint, username=username)
        
        @self.app.get("/api/logs")
        async def api_logs(
            lines: int = 100,
            log_type: str | None = None,
            type: str | None = None,
            username: str = Depends(_require_auth),
        ):
            """Proxy: Get logs (type-aware via API server)"""
            selected_type = type or log_type or "api"
            return await self._proxy_request(f"/logs?lines={lines}&type={selected_type}", username=username)

        @self.app.post("/api/logs/clear")
        async def api_logs_clear(
            log_type: str | None = None,
            type: str | None = None,
            username: str = Depends(_require_admin),
        ):
            """Proxy: Clear logs (admin only)"""
            selected_type = type or log_type or "api"
            return await self._proxy_request(f"/logs/clear?type={selected_type}", method="POST", username=username)
        
        @self.app.get("/api/activity")
        async def api_activity(username: str = Depends(_require_auth)):
            """Proxy: Get activity"""
            return await self._proxy_request("/activity", username=username)
        
        @self.app.get("/api/config")
        async def api_config(username: str = Depends(_require_auth)):
            """Proxy: Get server configuration"""
            return await self._proxy_request("/config", username=username)

        @self.app.get("/api/version")
        async def api_version(username: str = Depends(_require_auth)):
            """Expose service version information for the SPA shell."""
            return {
                "application": "sql-agent-mcp-server",
                "version": __version__,
                "session_timeout_seconds": int(self.session_timeout),
            }

        @self.app.get("/version")
        async def version(username: str = Depends(_require_auth)):
            """Authenticated version endpoint for the Web UI shell."""
            return {
                "application": "sql-agent-mcp-server",
                "version": __version__,
                "session_timeout_seconds": int(self.session_timeout),
            }
        
        @self.app.get("/openapi.json")
        async def openapi_spec(username: str = Depends(_require_auth)):
            """Proxy OpenAPI specification from API server"""
            return await self._proxy_request("/openapi.json", username=username)
        
        @self.app.get("/openapi.json.old", response_class=Response)
        async def openapi_spec_old_minimal(username: str = Depends(_require_auth)):
            """Old minimal OpenAPI spec (deprecated - use API server's /openapi.json)"""
            
            # Create a minimal OpenAPI spec
            openapi_spec = {
                "openapi": "3.0.0",
                "info": {
                    "title": "SQL Agent MCP Server API",
                    "description": "REST API for SQL Agent with LLM Integration",
                    "version": "1.0.0"
                },
                "servers": [
                    {
                        "url": self.api_base_url,
                        "description": "API Server"
                    }
                ],
                "paths": {
                    "/health": {
                        "get": {
                            "summary": "Health check",
                            "operationId": "health",
                            "tags": ["System"],
                            "responses": {
                                "200": {
                                    "description": "Server is healthy",
                                    "content": {
                                        "application/json": {
                                            "schema": {"type": "object"}
                                        }
                                    }
                                }
                            }
                        }
                    },
                    "/jobs": {
                        "get": {
                            "summary": "List all jobs",
                            "operationId": "list_jobs",
                            "tags": ["Jobs"],
                            "parameters": [
                                {
                                    "name": "limit",
                                    "in": "query",
                                    "schema": {"type": "integer", "default": 20}
                                },
                                {
                                    "name": "status",
                                    "in": "query",
                                    "schema": {"type": "string", "enum": ["running", "pending", "completed", "failed"]}
                                }
                            ],
                            "responses": {
                                "200": {"description": "List of jobs"}
                            }
                        }
                    },
                    "/jobs/{job_id}": {
                        "get": {
                            "summary": "Get job details",
                            "operationId": "get_job",
                            "tags": ["Jobs"],
                            "parameters": [
                                {
                                    "name": "job_id",
                                    "in": "path",
                                    "required": True,
                                    "schema": {"type": "string"}
                                }
                            ],
                            "responses": {
                                "200": {"description": "Job details"}
                            }
                        },
                        "delete": {
                            "summary": "Delete a job",
                            "operationId": "delete_job",
                            "tags": ["Jobs"],
                            "parameters": [
                                {
                                    "name": "job_id",
                                    "in": "path",
                                    "required": True,
                                    "schema": {"type": "string"}
                                }
                            ],
                            "responses": {
                                "200": {"description": "Job deleted"}
                            }
                        }
                    },
                    "/query": {
                        "post": {
                            "summary": "Submit a new query",
                            "operationId": "submit_query",
                            "tags": ["Query"],
                            "requestBody": {
                                "required": True,
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {
                                                "question": {"type": "string"}
                                            },
                                            "required": ["question"]
                                        }
                                    }
                                }
                            },
                            "responses": {
                                "201": {"description": "Query submitted, returns job ID"}
                            }
                        }
                    },
                    "/tables": {
                        "get": {
                            "summary": "List all tables",
                            "operationId": "list_tables",
                            "tags": ["Database"],
                            "responses": {
                                "200": {"description": "List of database tables"}
                            }
                        }
                    },
                    "/config": {
                        "get": {
                            "summary": "Get server configuration",
                            "operationId": "get_config",
                            "tags": ["System"],
                            "responses": {
                                "200": {"description": "Server configuration (passwords masked)"}
                            }
                        }
                    }
                }
            }
            
            import json
            return Response(
                content=json.dumps(openapi_spec),
                media_type="application/json",
                headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
            )
        
        @self.app.get("/api/tables")
        async def api_tables(username: str = Depends(_require_auth)):
            """Proxy: List tables"""
            return await self._proxy_request("/tables", username=username)
        
        @self.app.post("/api/query")
        async def api_query(request: Dict, username: str = Depends(_require_auth)):
            """Proxy: Submit query"""
            return await self._proxy_request("/query", method="POST", data=request, username=username)
        
        @self.app.post("/api/query-sync")
        async def api_query_sync(request: Dict, username: str = Depends(_require_auth)):
            """Proxy: Submit sync query"""
            return await self._proxy_request("/query-sync", method="POST", data=request, username=username)
        
        @self.app.post("/api/stop")
        async def api_stop(job_id: Optional[str] = None, username: str = Depends(_require_auth)):
            """Proxy: Stop job"""
            endpoint = f"/stop?job_id={job_id}" if job_id else "/stop"
            return await self._proxy_request(endpoint, method="POST", username=username)
        
        @self.app.post("/api/context/update")
        async def api_context_update(full_update: bool = False, username: str = Depends(_require_admin)):
            """Proxy: Update context (admin only)"""
            endpoint = f"/context/update?full_update={full_update}"
            return await self._proxy_request(endpoint, method="POST", username=username)

        @self.app.post("/api/context/rebuild/{table_name}")
        async def api_context_rebuild_table(table_name: str, username: str = Depends(_require_admin)):
            """Proxy: rebuild a single table context (admin only)"""
            return await self._proxy_request(f"/context/rebuild/{table_name}", method="POST", username=username)

        @self.app.post("/api/context/mark_stale/{table_name}")
        async def api_context_mark_stale(table_name: str, username: str = Depends(_require_admin)):
            """Proxy: mark a table stale so the backend rebuild pipeline refreshes it."""
            return await self._proxy_request(f"/context/mark_stale/{table_name}", method="POST", username=username)

        @self.app.post("/api/context/fill_gaps")
        async def api_context_fill_gaps(username: str = Depends(_require_admin)):
            """Proxy: fill keyword/trigger-word gaps through the backend context builder."""
            return await self._proxy_request("/context/fill_gaps", method="POST", username=username)

        @self.app.post("/api/context/rebuild_database_metadata")
        async def api_context_rebuild_database_metadata(username: str = Depends(_require_admin)):
            """Proxy: rebuild database-level metadata (admin only)"""
            return await self._proxy_request("/context/rebuild_database_metadata", method="POST", username=username)

        @self.app.post("/api/context/rebuild_system_context")
        async def api_context_rebuild_system_context(username: str = Depends(_require_admin)):
            """Proxy: rebuild system context summary (admin only)"""
            return await self._proxy_request("/context/rebuild_system_context", method="POST", username=username)

        @self.app.delete("/api/tables/{table_name}/records")
        async def api_delete_table_records(
            table_name: str,
            where_clause: str | None = None,
            username: str = Depends(_require_admin),
        ):
            """Proxy: delete table records or truncate the selected table (admin only)."""
            endpoint = f"/tables/{table_name}/records"
            if where_clause:
                from urllib.parse import quote
                endpoint += f"?where_clause={quote(where_clause, safe='')}"
            return await self._proxy_request(endpoint, method="DELETE", username=username)

        async def _spa_authenticated_route(request: Request):
            return self._serve_spa_shell()

        for spa_path in (
            "/jobs",
            "/context",
            "/tables",
            "/activity",
            "/logs",
            "/config",
            "/docs",
            "/console/mcp",
            "/console/a2a",
            "/mcp",
            "/a2a",
            "/admin",
        ):
            self.app.add_api_route(spa_path, _spa_authenticated_route, methods=["GET"], response_class=HTMLResponse)

        @self.app.get("/{path:path}", response_class=HTMLResponse)
        async def spa_fallback(path: str):
            """Serve the SPA shell for browser deep links without shadowing service endpoints."""
            if not path:
                return self._serve_spa_shell()

            reserved_prefixes = (
                "api/",
                "auth/",
                "health/",
                "ready/",
                "live/",
                "docs/",
                "redoc/",
                "openapi/",
                "assets/",
                "web/",
            )
            reserved_exact = {
                "api",
                "auth",
                "health",
                "ready",
                "live",
                "docs",
                "redoc",
                "openapi",
                "openapi.json",
                "assets",
                "runtime-config.js",
            }

            if path in reserved_exact or path.startswith(reserved_prefixes):
                raise HTTPException(status_code=404, detail="Not Found")

            candidate = join(self.spa_dist_dir, path)
            spa_root = str(self.spa_dist_dir).rstrip("/")
            if spa_root and candidate != spa_root and not candidate.startswith(f"{spa_root}/"):
                raise HTTPException(status_code=404, detail="Not Found")

            if "." in path:
                if exists(candidate):
                    return FileResponse(candidate)
                raise HTTPException(status_code=404, detail="Not Found")

            return self._serve_spa_shell()
    
    def start(self):
        """Start the web server (blocking)"""
        protocol = "https" if self.tls_enabled else "http"
        self.logger.info(f"Starting Web Server on port {self.port}...")
        self.logger.info(f"Username: {self.username}")
        self.logger.info(f"TLS/SSL: {'enabled' if self.tls_enabled else 'disabled'}")
        if self.tls_enabled:
            self.logger.info(f"SSL Certificate: {self.ssl_certfile}")
            self.logger.info(f"SSL Key: {self.ssl_keyfile}")
        self.logger.info(f"Access at: {protocol}://localhost:{self.port}/login")
        self.logger.info(f"Backend API: {self.api_base_url}")
        self.logger.info("Access events: emitted via application and audit logs")
        
        # Get access log setting (default: False for cleaner logs)
        enable_access_log = self.config.get('log.enable_access_log', False)

        app_logger = getattr(self.logger, "underlying_logger", None) or getattr(self.logger, "_logger", None) or self.logger
        
        # Configure uvicorn's logger to use our standard format
        uvicorn_logger = get_logger("uvicorn").underlying_logger
        uvicorn_logger.handlers = []  # Remove default handlers
        # Add our handler with standard format
        for handler in getattr(app_logger, "handlers", []):
            uvicorn_logger.addHandler(handler)
        uvicorn_logger.propagate = False
        
        # Also configure uvicorn.error logger
        uvicorn_error_logger = get_logger("uvicorn.error").underlying_logger
        uvicorn_error_logger.handlers = []
        for handler in getattr(app_logger, "handlers", []):
            uvicorn_error_logger.addHandler(handler)
        uvicorn_error_logger.propagate = False
        
        if self.tls_enabled:
            uvicorn.run(
                self.app,
                host="0.0.0.0",
                port=self.port,
                log_level="info",
                access_log=enable_access_log,
                ssl_keyfile=self.ssl_keyfile,
                ssl_certfile=self.ssl_certfile,
                ssl_ca_certs=self.ssl_ca_certs if self.ssl_ca_certs else None
            )
        else:
            uvicorn.run(
                self.app,
                host="0.0.0.0",
                port=self.port,
                log_level="info",
                access_log=enable_access_log
            )
