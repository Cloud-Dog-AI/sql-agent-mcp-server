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

"""sql-agent cache integration helpers built on cloud_dog_cache."""

from __future__ import annotations

import asyncio
import json
import threading
from typing import Any, Awaitable, Callable, Dict, Optional

try:
    from cloud_dog_cache import cache_key, cached, get_cache_manager, hash_config, hash_text
except ImportError:
    def cached(**kwargs):
        """Return a no-op decorator when cloud_dog_cache is unavailable."""

        def decorator(fn):
            return fn

        return decorator

    def hash_config(value: Any) -> str:
        """Return an empty digest when the cache package is unavailable."""
        return ""

    def hash_text(value: Any) -> str:
        """Return an empty digest when the cache package is unavailable."""
        return ""

    def cache_key(*args, **kwargs) -> str:
        """Return an empty cache key when the cache package is unavailable."""
        return ""

    def get_cache_manager():
        """Return no manager when the cache package is unavailable."""
        return None

from src.utils.platform_storage import exists, load_text, resolve_path


CONTEXT_QUERY_TOOL_CACHE_TAG = "context_query_tool"
_CONTEXT_QUERY_FINGERPRINT_KEY = cache_key(
    "src.cache.sql_agent_cache.context_query_tool_fingerprint",
    params={"scope": CONTEXT_QUERY_TOOL_CACHE_TAG},
)


def _cache_ttl_seconds() -> int:
    """Return cache TTL from cloud_dog_config for process-local decorator setup."""
    raw: Any = 3600
    try:
        from src.config import get_config

        raw = get_config().get("cache.ttl_seconds", 3600)
    except Exception:
        raw = 3600
    try:
        return max(1, int(raw))
    except Exception:
        return 3600


def _stable_text(value: Any) -> str:
    """Return stable JSON text for hash generation."""
    return json.dumps(value, sort_keys=True, default=str)


def build_context_hash(payload: Any) -> str:
    """Return a stable hash for context-bearing payloads."""
    return hash_text(_stable_text(payload))


def build_model_config_hash(config: Dict[str, Any]) -> str:
    """Return a stable hash for runtime model configuration."""
    return hash_config(config)


def build_prompt_hash(prompt: Optional[str]) -> str:
    """Return a stable hash for rendered prompt text."""
    return hash_text(str(prompt or ""))


def _config_get(config: Optional[Any], path: str, default: Any = None) -> Any:
    """Read a dotted-path value from config-like objects."""
    if config is None:
        return default
    getter = getattr(config, "get", None)
    if callable(getter):
        try:
            return getter(path, default)
        except Exception:
            return default
    return default


def _context_query_system_context_text(config: Optional[Any], context_file: Optional[str] = None) -> str:
    """Return the current system_context.md text when available."""
    cache_root = (
        _config_get(config, "app.cachefolder")
        or _config_get(config, "context.cache_dir")
    )
    if not cache_root and context_file:
        try:
            from pathlib import Path

            cache_root = str(Path(str(context_file)).resolve().parent / "cache")
        except Exception:
            cache_root = None
    cache_root = str(cache_root or "./cache")
    system_context_path = resolve_path("system_context.md", base=cache_root)
    if exists(system_context_path):
        return load_text(system_context_path)
    return ""


def build_context_query_context_hash(
    *,
    config: Optional[Any],
    context_data: Any,
    context_file: Optional[str] = None,
) -> str:
    """Return the exact-match context hash for ContextQueryTool calls."""
    return build_context_hash(
        {
            "context": context_data or {},
            "system_context": _context_query_system_context_text(config, context_file=context_file),
            "context_file": str(context_file or ""),
        }
    )


def build_context_query_model_hash(config: Optional[Any]) -> str:
    """Return a stable model-settings hash for ContextQueryTool cache keys."""
    return build_model_config_hash(
        {
            "provider": _config_get(config, "llm.provider", ""),
            "base_url": _config_get(config, "llm.base_url", ""),
            "model": _config_get(config, "llm.model", ""),
            "temperature": _config_get(config, "llm.temperature", ""),
            "timeout": _config_get(config, "llm.timeout", ""),
            "query_timeout": _config_get(config, "llm.query_timeout", ""),
            "tool_calling_format": _config_get(config, "llm.tool_calling_format", ""),
        }
    )


def build_context_query_prompt_hash(config: Optional[Any]) -> str:
    """Return a stable prompt-settings hash for ContextQueryTool cache keys."""
    return hash_config(
        {
            "system_prompt": _config_get(config, "agent.system_prompt", ""),
            "json_discovery_prompt": _config_get(config, "agent.json_discovery_prompt", ""),
            "json_sql_generation_prompt": _config_get(config, "agent.json_sql_generation_prompt", ""),
            "refinement_prompt": _config_get(config, "agent.refinement_prompt", ""),
        }
    )


def build_context_query_fingerprint(
    *,
    config: Optional[Any],
    context_data: Any,
    context_file: Optional[str] = None,
) -> dict[str, str | int]:
    """Return the cache fingerprint that defines ContextQueryTool validity."""
    return {
        "version": 2,
        "context_hash": build_context_query_context_hash(
            config=config,
            context_data=context_data,
            context_file=context_file,
        ),
        "model_config_hash": build_context_query_model_hash(config),
        "prompt_hash": build_context_query_prompt_hash(config),
    }


async def ensure_context_query_cache_fingerprint(
    *,
    config: Optional[Any],
    context_data: Any,
    context_file: Optional[str] = None,
) -> dict[str, str | int]:
    """Ensure the ContextQueryTool cache matches the current fingerprint.

    When the fingerprint changes, flush all tool-cache entries through the
    platform cache backend and persist the new sentinel fingerprint.
    """
    current = build_context_query_fingerprint(
        config=config,
        context_data=context_data,
        context_file=context_file,
    )
    manager = get_cache_manager()
    if manager is None or not manager.enabled:
        return current

    previous = await manager.get(_CONTEXT_QUERY_FINGERPRINT_KEY)
    if previous != current:
        await manager.backend.flush_by_tag(CONTEXT_QUERY_TOOL_CACHE_TAG)
        await manager.set(
            _CONTEXT_QUERY_FINGERPRINT_KEY,
            current,
            ttl=_cache_ttl_seconds(),
            tags=("context_change", "config_change", "prompt_change"),
        )
    return current


def run_sync(awaitable: Awaitable[Any]) -> Any:
    """Execute an awaitable from sync code, even if a loop already exists."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(awaitable)

    result: dict[str, Any] = {}
    error: dict[str, BaseException] = {}

    def _runner() -> None:
        try:
            result["value"] = asyncio.run(awaitable)
        except BaseException as exc:  # noqa: BLE001
            error["exc"] = exc

    thread = threading.Thread(target=_runner, daemon=True)
    thread.start()
    thread.join()
    if "exc" in error:
        raise error["exc"]
    return result.get("value")


@cached(
    ttl=_cache_ttl_seconds(),
    invalidate_on=("context_change", "config_change", "prompt_change"),
    key_params=("question",),
    context_hash_param="context_hash",
    model_config_hash_param="model_config_hash",
    prompt_hash_param="prompt_hash",
)
async def cached_sql_generation(
    *,
    question: str,
    context_hash: str,
    model_config_hash: str,
    prompt_hash: str,
    generate_fn: Callable[[], str],
) -> str:
    """Cache SQL generation output for identical question/context/model inputs."""
    return generate_fn()


@cached(
    ttl=_cache_ttl_seconds(),
    invalidate_on=("context_change", "config_change", "prompt_change"),
    key_params=("enhancement_kind", "subject_name"),
    context_hash_param="context_hash",
    model_config_hash_param="model_config_hash",
    prompt_hash_param="prompt_hash",
)
async def cached_context_enhancement(
    *,
    enhancement_kind: str,
    subject_name: str,
    context_hash: str,
    model_config_hash: str,
    prompt_hash: str,
    enhance_fn: Callable[[], Dict[str, Any]],
) -> Dict[str, Any]:
    """Cache parsed context-enhancement payloads."""
    return enhance_fn()


@cached(
    ttl=_cache_ttl_seconds(),
    invalidate_on=("context_change", "config_change", "prompt_change"),
    key_params=("table_name",),
    context_hash_param="context_hash",
    model_config_hash_param="model_config_hash",
    prompt_hash_param="prompt_hash",
)
async def cached_metadata_description(
    *,
    table_name: str,
    context_hash: str,
    model_config_hash: str,
    prompt_hash: str,
    generate_fn: Callable[[], str],
) -> str:
    """Cache generated table-description text for identical schema inputs."""
    return generate_fn()


@cached(
    ttl=_cache_ttl_seconds(),
    invalidate_on=("context_change", "config_change", "prompt_change", CONTEXT_QUERY_TOOL_CACHE_TAG),
    key_params=("query_type", "table_name", "search_term"),
    context_hash_param="context_hash",
    model_config_hash_param="model_config_hash",
    prompt_hash_param="prompt_hash",
)
async def cached_context_query_result(
    *,
    query_type: str,
    table_name: Optional[str],
    search_term: Optional[str],
    context_hash: str,
    model_config_hash: str,
    prompt_hash: str,
    generate_fn: Callable[[], str],
) -> str:
    """Cache deterministic ContextQueryTool lookups via cloud_dog_cache."""
    return generate_fn()
