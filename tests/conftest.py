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
Pytest configuration and fixtures for SQL Agent MCP Server tests

Provides:
- Configuration loading from env files (--env parameter)
- Proper configuration hierarchy: os.environ -> env file -> config.yaml -> defaults.yaml
- Test fixtures for API base URL, API key, etc.
"""

import pytest
import os
import sys
from pathlib import Path
from typing import Iterable, Optional

import requests

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.config import get_config as get_runtime_config
from src.utils.env_loader import resolve_env_files


def normalize_env_option(raw_env: object) -> str:
    """
    Normalize pytest --env option into a single env file path string.

    Supports:
    - cloud_dog_config plugin shape: list[str] (action=append)
    - legacy local shape: str (action=store)
    - comma-separated values (first value used)
    """
    if raw_env is None:
        return ""

    def _split_value(value: object) -> Iterable[str]:
        text = str(value or "").strip()
        if not text:
            return []
        return [part.strip() for part in text.split(",") if str(part).strip()]

    if isinstance(raw_env, (list, tuple)):
        flattened = []
        for item in raw_env:
            flattened.extend(_split_value(item))
        return flattened[0] if flattened else ""

    values = list(_split_value(raw_env))
    return values[0] if values else ""


def resolve_env_file_path(raw_env: object) -> str:
    """
    Resolve the effective runtime env file from --env.
    """
    env_file = normalize_env_option(raw_env)
    if not env_file:
        return ""

    env_path = Path(env_file)
    if not env_path.exists():
        return ""
    return str(env_path)


def _tier_from_env_file(env_file: str) -> str:
    """Map canonical env profile names to pytest tier markers."""
    name = Path(env_file).name.strip().lower()
    if name == "env-qt":
        return "quality"
    if name == "env-ut":
        return "unit"
    if name == "env-st":
        return "system"
    if name in {"env-it", "env-it-tier1", "env-it-granite"}:
        return "integration"
    if name == "env-at":
        return "application"
    return ""


def _tier_from_item(item: pytest.Item) -> str:
    """Resolve a test item's tier from markers, falling back to its path."""
    for marker_name in ("quality", "unit", "system", "integration", "application"):
        if item.get_closest_marker(marker_name):
            return marker_name

    path_text = str(getattr(item, "fspath", "") or "")
    if "/tests/quality/" in path_text:
        return "quality"
    if "/tests/unit/" in path_text:
        return "unit"
    if "/tests/system/" in path_text:
        return "system"
    if "/tests/integration/" in path_text:
        return "integration"
    if "/tests/application/" in path_text:
        return "application"
    return ""


def _should_scope_by_env(config: pytest.Config) -> bool:
    """
    Only apply env-tier deselection for broad suite invocations.

    Targeted runs such as `pytest tests/application/... --env tests/env-IT-tier1`
    are intentional and should be allowed to execute under an explicit runtime
    profile without being force-deselected by the broad tier guard.

    Marker-driven cross-tier runs are also intentional. Example:
    `pytest tests/ --env tests/env-IT-granite -m "llm and not heavy ..."`
    should be allowed to span tiers, because the marker expression is the
    primary selector rather than the env-tier profile.
    """
    env_file = resolve_env_file_path(config.getoption("--env"))
    env_name = Path(env_file).name.strip().lower() if env_file else ""
    markexpr = str(getattr(config.option, "markexpr", "") or "").strip()
    if markexpr:
        # Granite marker runs intentionally span tiers for LLM-specific probes.
        if env_name.startswith("env-it-granite"):
            return False
        # Standard tier env files should remain tier-scoped even when a marker
        # expression is present, otherwise commands like
        # `pytest tests/ --env tests/env-UT -m "not llm and not heavy"` spill
        # into unrelated IT/AT coverage.
        return True

    args = [str(arg).strip() for arg in (getattr(config, "args", None) or []) if str(arg).strip()]
    if not args:
        return True

    broad_targets = {"tests", "tests/", "."}
    return any(arg in broad_targets for arg in args)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """
    Scope broad `pytest tests/ --env tests/env-<TIER>` runs to the intended tier.

    Repo docs define `tests/env-UT`, `tests/env-ST`, `tests/env-IT`, and
    `tests/env-AT` as tier-specific profiles. When callers invoke pytest from
    the `tests/` root with one of those env files, only that tier should run.
    """
    env_file = resolve_env_file_path(config.getoption("--env"))
    expected_tier = _tier_from_env_file(env_file)
    if not expected_tier or not _should_scope_by_env(config):
        return

    kept: list[pytest.Item] = []
    deselected: list[pytest.Item] = []
    for item in items:
        item_tier = _tier_from_item(item)
        if item_tier and item_tier != expected_tier:
            deselected.append(item)
        else:
            kept.append(item)

    if deselected:
        config.hook.pytest_deselected(items=deselected)
        items[:] = kept


def _as_bool(value: object, default: bool = False) -> bool:
    """Parse common boolean representations from config/env values."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "y", "on"}:
        return True
    if text in {"0", "false", "no", "n", "off"}:
        return False
    return default


@pytest.fixture(scope="session")
def test_config(request):
    """
    Load test configuration using proper hierarchy:
    1. os.environ (highest priority)
    2. env file (from --env parameter or CLOUD_DOG__APP__ENV_FILE)
    3. config.yaml
    4. defaults.yaml (lowest priority)

    Returns ConfigManager-compatible instance
    """
    # RULES.md: tests MUST FAIL HARD if --env is not provided
    env_value = request.config.getoption("--env")
    env_file = resolve_env_file_path(env_value)
    if not env_file:
        pytest.fail("CRITICAL ERROR: --env parameter is REQUIRED (no fallbacks permitted). Example: --env private/env-tb3")
    if not Path(env_file).exists():
        pytest.fail(f"CRITICAL ERROR: --env file not found: {env_file}")
    runtime_env_files = resolve_env_files([env_file])
    return get_runtime_config(env_file=runtime_env_files or [env_file], reload=True)


@pytest.fixture(scope="session")
def api_base_url(test_config):
    """Get API base URL from configuration"""
    api_base = test_config.get("api_server.base_url")
    if api_base:
        return str(api_base).rstrip("/")
    api_url = test_config.get('api_server.url')
    if isinstance(api_url, int):
        return f"http://localhost:{api_url}"
    if api_url:
        return str(api_url).rstrip("/")

    # Fallback for profiles that provide host/port but no explicit URL.
    port = test_config.get('api_server.port')
    if port is not None:
        return f"http://localhost:{int(port)}"

    pytest.fail("CRITICAL ERROR: api_server.url or api_server.port must be configured")
@pytest.fixture(scope="session")
def api_key(test_config):
    """Get API key from configuration"""
    key = test_config.get('api_server.api_key')
    if not key:
        pytest.fail("CRITICAL ERROR: api_server.api_key is not configured in --env file")
    return str(key)


@pytest.fixture(scope="session")
def web_base_url(test_config):
    """Get Web UI base URL from configuration"""
    web_base = test_config.get("web_server.base_url")
    if web_base:
        return str(web_base).rstrip("/")
    # Prefer an explicit URL if configured
    web_url = test_config.get('web_server.url')
    if web_url:
        return str(web_url).rstrip("/")

    port = test_config.get('web_server.port')
    if port is None:
        pytest.fail("CRITICAL ERROR: web_server.port is not configured")
    return f"http://localhost:{int(port)}"


@pytest.fixture(scope="session")
def web_username(test_config):
    """Get Web UI username from configuration"""
    username = test_config.get('web_server.username')
    if not username:
        pytest.fail("CRITICAL ERROR: web_server.username is not configured")
    return str(username)


@pytest.fixture(scope="session")
def web_password(test_config):
    """Get Web UI password from configuration (plain, for bootstrap login)"""
    password = test_config.get('web_server.password')
    if not password:
        pytest.fail("CRITICAL ERROR: web_server.password is not configured")
    return str(password)


@pytest.fixture(scope="session")
def test_timeout(test_config):
    """Get test timeout from configuration"""
    timeout = test_config.get("test.timeout")
    if timeout is None:
        pytest.fail("CRITICAL ERROR: test.timeout is not configured")
    return timeout


@pytest.fixture(scope="session")
def mcp_base_url(test_config):
    """Get MCP base URL from configuration (client-facing)."""
    mcp_base = test_config.get("mcp_server.base_url")
    if mcp_base:
        return str(mcp_base).rstrip("/")
    # Prefer explicit URL if configured
    mcp_url = test_config.get("mcp_server.url")
    if mcp_url:
        return str(mcp_url).rstrip("/")

    port = test_config.get("mcp_server.port")
    if port is None:
        pytest.fail("CRITICAL ERROR: mcp_server.port is not configured")

    server_name = test_config.get("app.server_name")
    if not server_name:
        pytest.fail("CRITICAL ERROR: app.server_name is not configured")

    tls_enabled = bool(test_config.get("mcp_server.tls"))
    scheme = "https" if tls_enabled else "http"
    return f"{scheme}://{str(server_name)}:{int(port)}"


@pytest.fixture(scope="session")
def mcp_client_api_key_header(test_config):
    """Header name required by MCP server for client auth."""
    header_name = test_config.get("mcp_server.client_api_key_header")
    if not header_name:
        pytest.fail("CRITICAL ERROR: mcp_server.client_api_key_header is not configured")
    return str(header_name)


@pytest.fixture(scope="session")
def mcp_require_client_api_key(test_config):
    """Whether MCP requires client authentication header."""
    v = test_config.get("mcp_server.require_client_api_key")
    if v is None:
        pytest.fail("CRITICAL ERROR: mcp_server.require_client_api_key is not configured")
    return bool(v)


@pytest.fixture(scope="session")
def a2a_ws_url(test_config):
    """Get A2A WebSocket URL from configuration (client-facing)."""
    external = test_config.get("a2a_server.external_url")
    if external:
        return str(external)
    ws_url = test_config.get("a2a_server.ws_url")
    if ws_url:
        return str(ws_url)
    url = test_config.get("a2a_server.url")
    if url:
        return str(url)

    port = test_config.get("a2a_server.port")
    if port is None:
        pytest.fail("CRITICAL ERROR: a2a_server.port is not configured")

    server_name = test_config.get("app.server_name")
    if not server_name:
        pytest.fail("CRITICAL ERROR: app.server_name is not configured")

    tls_enabled = bool(test_config.get("a2a_server.tls"))
    scheme = "wss" if tls_enabled else "ws"
    return f"{scheme}://{str(server_name)}:{int(port)}"


@pytest.fixture(scope="session")
def a2a_client_api_key_header(test_config):
    """Header name required by A2A server for client auth."""
    header_name = test_config.get("a2a_server.client_api_key_header")
    if not header_name:
        pytest.fail("CRITICAL ERROR: a2a_server.client_api_key_header is not configured")
    return str(header_name)


@pytest.fixture(scope="session")
def a2a_require_client_api_key(test_config):
    """Whether A2A requires client authentication header."""
    v = test_config.get("a2a_server.require_client_api_key")
    if v is None:
        pytest.fail("CRITICAL ERROR: a2a_server.require_client_api_key is not configured")
    return bool(v)


@pytest.fixture(scope="session")
def log_lines(test_config):
    """Get log lines count from configuration"""
    lines = test_config.get("test.log_lines")
    if lines is None:
        pytest.fail("CRITICAL ERROR: test.log_lines is not configured")
    return lines


@pytest.fixture(scope="session")
def query_responses_folder(test_config):
    """Get query responses folder from configuration"""
    folder = test_config.get('query.responses_folder')
    if not folder:
        pytest.fail("CRITICAL ERROR: query.responses_folder is not configured")
    return Path(str(folder))


@pytest.fixture(scope="session", autouse=True)
def _ensure_env_loaded_for_all_tests(test_config):
    """
    Ensure the env file selected via --env is loaded for ALL tests.

    Some integration tests directly call `from src.config import get_config` without using
    fixtures; this autouse fixture forces `test_config` to initialise first so those tests
    see the correct configuration (and API keys) derived from --env.
    """
    return None


@pytest.fixture(scope="session", autouse=True)
def _sanitize_invalid_tls_env_paths():
    """
    Remove broken TLS path env vars that can leak in from docker-oriented profiles.

    Some env profiles set SSL_CERT_FILE/REQUESTS_CA_BUNDLE/CURL_CA_BUNDLE paths that
    only exist inside containers (for example /app/certificates/...).
    When those paths do not exist on the local pytest host, httpx/requests can fail
    before any test logic runs.
    """
    for key in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"):
        value = os.environ.get(key)
        if value and not Path(value).exists():
            os.environ.pop(key, None)
    return None


@pytest.fixture(scope="session", autouse=True)
def _validate_llm_profile_against_endpoint(test_config):
    """
    Optional fail-fast guard to prevent wrong model/server pairings.

    Enable via env/config:
    - test.llm.validate_model_available=true
    """
    if not _as_bool(test_config.get("test.llm.validate_model_available"), default=False):
        return None

    base_url = str(test_config.get("test.llm.base_url") or test_config.get("llm.base_url") or "").strip().rstrip("/")
    model = str(test_config.get("test.llm.model") or test_config.get("llm.model") or "").strip()
    timeout = float(test_config.get("test.llm.validate_model_timeout") or 20)

    if not base_url or not model:
        pytest.fail(
            "CRITICAL ERROR: llm.base_url and llm.model (or test.llm.* overrides) "
            "must be configured when test.llm.validate_model_available=true"
        )

    tags_url = f"{base_url}/api/tags"
    try:
        resp = requests.get(tags_url, timeout=timeout)
    except Exception as exc:
        pytest.fail(f"CRITICAL ERROR: LLM profile validation failed calling {tags_url}: {exc}")

    if resp.status_code != 200:
        pytest.fail(
            f"CRITICAL ERROR: LLM profile validation got HTTP {resp.status_code} from {tags_url}"
        )

    try:
        payload = resp.json()
    except Exception as exc:
        pytest.fail(f"CRITICAL ERROR: LLM profile validation could not parse JSON from {tags_url}: {exc}")

    available = []
    for item in payload.get("models", []) if isinstance(payload, dict) else []:
        if isinstance(item, dict):
            name = str(item.get("name") or "").strip()
            if name:
                available.append(name)

    if model not in available:
        preview = ", ".join(available[:12]) if available else "<none>"
        pytest.fail(
            "CRITICAL ERROR: Configured llm.model is not present on configured llm.base_url. "
            f"model='{model}', base_url='{base_url}', available=[{preview}]"
        )

    return None


@pytest.fixture(scope="session", autouse=True)
def _validate_model_override_prompt_mapping(test_config):
    """Fail fast on cross-model prompt mapping mistakes in active profile."""
    model = str(test_config.get("llm.model") or "").strip().lower()

    qwen14_sql = str(
        test_config.get("agent.model_overrides.qwen3_14b.json_sql_generation_prompt_filename") or ""
    ).strip()
    qwen14_discovery = str(
        test_config.get("agent.model_overrides.qwen3_14b.json_discovery_prompt_filename") or ""
    ).strip()

    if model == "qwen3:14b":
        if "qwen3_5_9b" in qwen14_sql or "qwen3_5_9b" in qwen14_discovery:
            pytest.fail(
                "CRITICAL ERROR: qwen3:14b profile is mapped to qwen3.5:9b prompt override path. "
                f"sql='{qwen14_sql}', discovery='{qwen14_discovery}'"
            )

    return None


@pytest.fixture(scope="session")
def resolved_env_file(request):
    """
    Canonical env file path selected by --env, normalised across pytest plugins.
    """
    env_file = resolve_env_file_path(request.config.getoption("--env"))
    if not env_file:
        pytest.fail("CRITICAL ERROR: --env parameter is REQUIRED and must resolve to an existing env file")
    return env_file


# --- PS-REQ-TEST-TRACE marker enforcement (added by rtt-2026-06-12 Instruction 3 uplift) ---
# See PS-REQ-TEST-TRACE v1.0 §6.2 — fails session if any test lacks tier + surface + req() markers.

import sys

_PS_REQ_TIER_MARKERS = {"QT", "UT", "ST", "IT", "AT"}
_PS_REQ_SURFACE_MARKERS = {"api", "mcp", "a2a", "webui", "cli", "internal"}


def pytest_collection_modifyitems(config, items):
    """PS-REQ-TEST-TRACE marker enforcement."""
    failures = []
    for item in items:
        marker_names = {m.name for m in item.iter_markers()}
        if not (marker_names & _PS_REQ_TIER_MARKERS):
            failures.append(f"{item.nodeid}: missing @pytest.mark.<tier> per PS-REQ-TEST-TRACE §6")
        if not (marker_names & _PS_REQ_SURFACE_MARKERS):
            failures.append(f"{item.nodeid}: missing @pytest.mark.<surface> per PS-REQ-TEST-TRACE §6")
        req_marker = item.get_closest_marker("req")
        if req_marker is None or not req_marker.args:
            failures.append(f"{item.nodeid}: missing @pytest.mark.req('FR-NNN') per PS-REQ-TEST-TRACE §6")
    if failures:
        msg = "PS-REQ-TEST-TRACE marker enforcement failed for " + str(len(failures)) + " test(s):\n  " + "\n  ".join(failures[:20])
        if len(failures) > 20:
            msg += f"\n  ... and {len(failures) - 20} more"
        print(msg, file=sys.stderr)
        import pytest
        pytest.exit(msg, returncode=2)
