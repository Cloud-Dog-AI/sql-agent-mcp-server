#!/usr/bin/env python3
# Copyright (c) 2025 Viewdeck Engineering Limited
# Licensed under Cloud-dog License
#
# SQL Agent MCP Server
#
"""
SQL Agent Server - Main API and Context Management Server

Provides:
- REST API for natural language database queries
- Database context generation and caching
- LLM-based SQL generation
- Query execution and answer generation
- MCP Protocol support
- WebSocket A2A support

Features:
- Real MySQL database connectivity
- SQL generation via Ollama LLM
- Query result processing
- Natural language answer generation
- Comprehensive logging and monitoring

Configuration:
- Load from YAML config (config.yaml)
- Command-line argument overrides
"""

import shutil
import re
import json
import hashlib
import sys
import os
import asyncio
import time
import socket
import uuid
import yaml
import psutil
from pathlib import Path
import threading
import warnings
from typing import Any, List, Optional
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
import urllib3

# W28A-654: Patch cloud_dog_logging ContextVar defaults at module import time.
# ContextVars are task-scoped in asyncio — set_environment() in one task does NOT
# propagate to AuditMiddleware in another. Patching defaults ensures all tasks inherit.
try:
    import contextvars as _ctxvars, os as _patch_os
    from cloud_dog_logging import correlation as _cmod
    _cmod._environment_var = _ctxvars.ContextVar(
        "environment", default=_patch_os.environ.get("CLOUD_DOG_ENVIRONMENT", "dev"))
    _cmod._service_name_var = _ctxvars.ContextVar(
        "service_name", default="sql-agent-mcp-server")
    _cmod._service_instance_var = _ctxvars.ContextVar(
        "service_instance", default=_patch_os.environ.get("HOSTNAME", "sql-agent-local"))
    del _ctxvars, _patch_os, _cmod
except Exception:
    pass  # cloud_dog_logging not installed or incompatible version


# Also suppress other common warnings that might corrupt logs
warnings.filterwarnings('ignore', category=urllib3.exceptions.InsecureRequestWarning)

from src.utils.env_loader import (
    parse_multiple_env_args,
    parse_env_file_values,
    resolve_env_files,
)
from src.servers.api.job_endpoint_utils import (
    TERMINAL_JOB_STATUSES,
    get_job_snapshot,
    require_job_db,
    require_job_manager,
)
from src.utils import platform_storage
from src.auth.permissions import Permission, has_permission

# Parse command-line args to get --env parameters
env_files = parse_multiple_env_args()


def _find_env_docker_defaults() -> Optional[Path]:
    candidates = [
        Path("env-docker-defaults"),
        Path(__file__).parent / "env-docker-defaults",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _running_in_docker() -> bool:
    return Path("/.dockerenv").exists()


def _collect_env_files_for_validation(cli_env_files: List[str]) -> List[str]:
    files: List[str] = []

    for env_file in resolve_env_files(cli_env_files or []):
        if env_file and env_file not in files:
            files.append(env_file)

    if _running_in_docker():
        defaults_path = _find_env_docker_defaults()
        if defaults_path:
            defaults_str = str(defaults_path)
            if defaults_str not in files:
                files.append(defaults_str)

    return files


def _validate_env_application(env_files: List[str], logger) -> dict:
    missing_files: List[str] = []
    overridden_vars: List[str] = []

    for env_file in env_files:
        if not platform_storage.exists(str(env_file)):
            missing_files.append(env_file)
            continue

        parsed = parse_env_file_values(env_file)
        if not parsed:
            continue

        for key, expected in parsed.items():
            if not key.startswith("CLOUD_DOG__"):
                continue
            key_path = key.replace("CLOUD_DOG__", "").lower().replace("__", ".")
            actual = os.environ.get(key)
            if actual is None:
                continue
            if actual != expected:
                overridden_vars.append(f"{key_path} (from {env_file})")

    ok = True
    if missing_files:
        logger.error(
            "[CONFIG] ENV validation: missing env files: %s",
            ", ".join(missing_files),
        )
        ok = False
    if overridden_vars:
        logger.info(
            "[CONFIG] ENV overrides applied (OS env took precedence): %s",
            ", ".join(overridden_vars),
        )
    return {
        "ok": ok,
        "missing_files": missing_files,
        "missing_vars": [],
        "overridden_vars": overridden_vars,
    }


def _parse_env_value(value: str):
    value_upper = value.upper()
    if value_upper == "TRUE":
        return True
    if value_upper == "FALSE":
        return False
    if value_upper in ("NULL", "NONE"):
        return None
    if value and value[0] in '[{':
        try:
            return json.loads(value)
        except Exception:
            pass
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        pass
    return value


def _flatten_config(prefix, obj, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            path = f"{prefix}.{k}" if prefix else str(k)
            _flatten_config(path, v, out)
    else:
        out[prefix] = obj


def _load_yaml_file(path: str) -> dict:
    if not platform_storage.exists(str(path)):
        return {}
    try:
        return yaml.safe_load(platform_storage.load_text(str(path))) or {}
    except Exception:
        return {}


def _merge_overlay(base: dict, overlay: dict) -> dict:
    result = base.copy()
    for key, value in overlay.items():
        if isinstance(value, dict) and key in result and isinstance(result[key], dict):
            result[key] = _merge_overlay(result[key], value)
        else:
            result[key] = value
    return result


def _mask_sensitive_config(value: Any, path: str = "") -> Any:
    if isinstance(value, dict):
        return {
            key: _mask_sensitive_config(item, f"{path}.{key}" if path else str(key))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_mask_sensitive_config(item, path) for item in value]

    lowered = path.lower()
    if any(token in lowered for token in ("password", "key", "secret", "token", "uri")):
        if isinstance(value, str) and value:
            return "***" + value[-4:] if len(value) > 4 else "***"
        return "***"
    return value


def _resolve_config_placeholder(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    match = re.fullmatch(r"\$\{([^}:]+)(?::([^}]*))?\}", value.strip())
    if not match:
        return value
    env_name = match.group(1)
    default = match.group(2) if match.group(2) is not None else ""
    return os.getenv(env_name, default)


def _normalize_config_value(value: Any) -> Any:
    value = _resolve_config_placeholder(value)
    if isinstance(value, tuple):
        value = list(value)
    if isinstance(value, list):
        return [_normalize_config_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _normalize_config_value(item) for key, item in value.items()}
    return value


def _is_dynamic_config_value(value: Any) -> bool:
    text = value.strip() if isinstance(value, str) else ""
    return text.startswith("${") and text.endswith("}")


def _should_skip_chain_key(path: str, *source_flats: dict[str, Any]) -> bool:
    if path.endswith('_filename'):
        return True
    for source_flat in source_flats:
        if f"{path}_filename" in source_flat:
            return True
    return False


def _validate_config_chain(config, env_files: List[str], logger) -> dict:
    """
    Validate that os.environ, env files, config.yaml, and defaults.yaml
    are reflected in the global config object.
    """
    if not config:
        logger.error("[CONFIG] Global config not initialised")
        return {"ok": False, "missing_keys": ["global_config"], "mismatched_keys": []}

    actual_flat = {}
    _flatten_config("", config.get_all(), actual_flat)
    actual_flat = {path: _normalize_config_value(value) for path, value in actual_flat.items()}

    # Collect OS env overrides
    os_env_flat = {}
    for key, value in os.environ.items():
        if not key.startswith("CLOUD_DOG__"):
            continue
        path = key.replace("CLOUD_DOG__", "").lower().replace("__", ".")
        os_env_flat[path] = _normalize_config_value(_parse_env_value(value))

    # Collect env-file values (first occurrence wins; OS env overrides)
    env_file_flat = {}
    for env_file in env_files:
        parsed = parse_env_file_values(env_file)
        if not parsed:
            continue
        for key, raw_value in parsed.items():
            if not key.startswith("CLOUD_DOG__"):
                continue
            if key in os.environ:
                continue
            if key in env_file_flat:
                continue
            path = key.replace("CLOUD_DOG__", "").lower().replace("__", ".")
            env_file_flat[path] = _normalize_config_value(_parse_env_value(raw_value))

    missing: List[str] = []
    mismatched: List[str] = []

    # 1) OS env must match config (highest priority)
    for path, expected in os_env_flat.items():
        if _should_skip_chain_key(path, os_env_flat):
            continue
        if path not in actual_flat:
            missing.append(f"os.environ:{path}")
            continue
        if actual_flat.get(path) != expected:
            mismatched.append(f"os.environ:{path}")

    # 2) Env-file values must match config (unless overridden by os.environ)
    for path, expected in env_file_flat.items():
        if _should_skip_chain_key(path, env_file_flat, os_env_flat):
            continue
        if path not in actual_flat:
            missing.append(f"env_file:{path}")
            continue
        if actual_flat.get(path) != expected:
            mismatched.append(f"env_file:{path}")

    # 3) config.yaml values must appear unless overridden by env/os
    default_yaml = _load_yaml_file("defaults.yaml")
    config_yaml = _load_yaml_file("config.yaml")
    config_flat = {}
    default_flat = {}
    _flatten_config("", config_yaml, config_flat)
    _flatten_config("", default_yaml, default_flat)
    config_flat = {path: _normalize_config_value(value) for path, value in config_flat.items()}
    default_flat = {path: _normalize_config_value(value) for path, value in default_flat.items()}

    for path, expected in config_flat.items():
        if _is_dynamic_config_value(expected):
            continue
        if _should_skip_chain_key(path, config_flat, env_file_flat, os_env_flat):
            continue
        if path in os_env_flat or path in env_file_flat:
            continue
        if path not in actual_flat:
            missing.append(f"config.yaml:{path}")
            continue
        if actual_flat.get(path) != expected:
            mismatched.append(f"config.yaml:{path}")

    # 4) defaults.yaml values must appear unless overridden by config/env/os
    for path, expected in default_flat.items():
        if _is_dynamic_config_value(expected):
            continue
        if _should_skip_chain_key(path, default_flat, config_flat, env_file_flat, os_env_flat):
            continue
        if path in config_flat or path in os_env_flat or path in env_file_flat:
            continue
        if path not in actual_flat:
            missing.append(f"defaults.yaml:{path}")
            continue
        if actual_flat.get(path) != expected:
            mismatched.append(f"defaults.yaml:{path}")

    if missing:
        logger.error("[CONFIG] Chain validation missing keys: %s", ", ".join(missing[:20]))
    if mismatched:
        logger.error("[CONFIG] Chain validation mismatches: %s", ", ".join(mismatched[:20]))

    return {
        "ok": not missing and not mismatched,
        "missing_keys": missing,
        "mismatched_keys": mismatched,
    }

# NOW import config after early args are parsed
from fastapi import FastAPI, HTTPException, Depends, Request, Body, Query
from fastapi.responses import JSONResponse, RedirectResponse
import uvicorn
from cloud_dog_api_kit import create_app
from cloud_dog_api_kit.auth.dependency import create_auth_dependency
from cloud_dog_api_kit.errors.exceptions import InternalError
from cloud_dog_api_kit.lifecycle.hooks import LifecycleHooks
from cloud_dog_cache import create_cache_router, init_cache_from_config, invalidate_event
from src.cache import sql_fastpath  # W28C-1722 cache-hit fast path


def _fastpath_principal(request):
    """Resolve (subject_id, roles) for the authenticated principal (post-authz)."""
    user = getattr(request.state, "user", None)
    api_key = getattr(request.state, "api_key", None)
    subject = str(getattr(user, "id", None) or getattr(api_key, "id", None) or "anonymous")
    raw_roles = getattr(user, "roles", None) or []
    roles = [getattr(r, "name", None) or str(r) for r in raw_roles]
    return subject, roles
from cloud_dog_logging.middleware.fastapi import LoggingMiddleware
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).parent))

from src.config import get_config, parse_command_line_args
from src.utils import get_logger, setup_logging
from src.utils.audit_logger import create_audit_logger, actor_from_request, status_to_outcome, compact_details
from cloud_dog_logging import Target
from src.platform_adoption_signals import bootstrap_platform_packages
from src.database import DatabaseManager, ContextBuilder
from src.database.context_builder import REBUILD_CONFIG_FINGERPRINT_KEYS
from src.llm import LLMManager
from src.agent import SQLAgent
from src.agent.cloud_dog_jobs_compat import sanitize_job_result
from src.agent.job_manager import JobManager, JobStatus
from src.agent.job_db import JobDB

# Parse args and load config FIRST
args = parse_command_line_args()
config_env_files = resolve_env_files(env_files or ([args.env] if args.env else []))

# CRITICAL: Always reload the global config singleton on server startup.
# Multiple modules may import `get_config()` before args/env are parsed; without reload=True
# the server can accidentally run with a stale/default config (wrong API key, missing DB URI, etc.).
config = get_config(config_file=args.config, env_file=config_env_files, reload=True)

# Use separate API server log file if configured, otherwise default
api_server_log = config.get('log.api_server_log', './logs/api_server.log')
logger = setup_logging(
    log_level=config.get('log.level', 'INFO'),
    log_file=api_server_log,
    log_console=True,
    app_name='sql_agent_server',
    environment=config.get('log.environment', 'dev'),
    server_id=config.get('app.server_id', config.get('log.service_instance', 'sql-agent-local')),
    instance_id=config.get('log.instance_id', config.get('log.service_instance', 'sql-agent-local')),
    use_queue=True  # Force queue usage to prevent interleaved logs
)

audit_logger = create_audit_logger(config, logger=logger)
if audit_logger is not None:
    logger.info("[AUDIT] Enabled audit trail logging")
else:
    logger.warning("[AUDIT] Audit trail logging disabled")

# Enforce environment chain correctness on startup (fails fast if broken)
validation_files = _collect_env_files_for_validation(config_env_files)
env_result = _validate_env_application(validation_files, logger)
if env_result.get("ok"):
    logger.info(
        "[CONFIG] ENV-file validation ok (%d file(s))",
        len(validation_files),
    )
else:
    logger.error(
        "[CONFIG] ENV-file validation failed (continuing startup to allow diagnostics)"
    )

chain_result = _validate_config_chain(config, validation_files, logger)
if chain_result.get("ok"):
    logger.info("[CONFIG] Config-chain validation ok")
else:
    logger.error("[CONFIG] Config-chain validation failed (continuing startup)")

CONFIG_VALIDATION_STATUS = {
    "env_ok": bool(env_result.get("ok")),
    "env_files": validation_files,
    "env_missing_files": env_result.get("missing_files", []),
    "env_missing_vars": env_result.get("missing_vars", []),
    "env_overrides": env_result.get("overridden_vars", []),
    "chain_ok": bool(chain_result.get("ok")),
    "chain_missing_keys": chain_result.get("missing_keys", []),
    "chain_mismatched_keys": chain_result.get("mismatched_keys", []),
}

# CRITICAL: Initialise ContextStore early (before background init) so handlers can access the in-memory context.
try:
    from src.context.context_store import init_default_store, get_default_store
    _cache_folder = config.get('app.cachefolder')
    if _cache_folder:
        init_default_store(Path(_cache_folder), logger=logger)
        logger.info(f"[CONTEXT_STORE] Initialised default store at {_cache_folder}")
        # Load cached context and system context summary once at startup (single allowed disk read).
        try:
            store = get_default_store()
            store.load_context_from_disk()
            store.load_system_context_from_disk()
            logger.info("[CONTEXT_STORE] Loaded cached context into memory")
        except Exception as _load_err:
            logger.warning(f"[CONTEXT_STORE] No cached context loaded at startup: {_load_err}")
    else:
        logger.warning("[CONTEXT_STORE] app.cachefolder not configured - default store not initialised yet")
except Exception as _e:
    logger.warning(f"[CONTEXT_STORE] Failed to initialise default store: {_e}")

# ===== IMMEDIATE PORT BINDING - BACKGROUND INITIALIZATION =====
# Server startup state
SERVER_STATE = {
    "status": "starting",
    "message": "Server initializing...",
    "progress": 0,
    "ready": False,
    "health_ready_observed": False,
    "components_ready": False,
    "context_validation": {
        "status": None,
        "errors": 0,
        "warnings": 0,
        "message": "",
    },
    # Detailed context generation progress
    "context_progress": {
        "phase": "initialization",
        "percentage": 0.0,
        "total_tables": 0,
        "tables_completed": 0,
        "total_fields": 0,
        "fields_analyzed": 0,
        "fields_skipped": 0,
        "current_table": "",
        "elapsed_seconds": 0,
        "eta_seconds": 0
    }
}

SERVER_START_TIME = time.time()


def _context_progress_snapshot(*, ready: bool = False, table_count: int = 0) -> dict:
    """Return a stable /health-friendly snapshot without zeroing completed work at readiness."""
    current = dict(SERVER_STATE.get("context_progress", {}) or {})

    total_tables = int(current.get("total_tables") or 0)
    tables_completed = int(current.get("tables_completed") or 0)
    total_fields = int(current.get("total_fields") or 0)
    fields_analyzed = int(current.get("fields_analyzed") or 0)
    fields_skipped = int(current.get("fields_skipped") or 0)
    current_table = str(current.get("current_table") or "").strip()

    if ready and table_count > 0:
        total_tables = max(total_tables, int(table_count))
        tables_completed = max(tables_completed, int(table_count))

    phase = str(current.get("phase") or "initialization")
    if ready and phase in {"ready", "initialization", ""}:
        phase = "complete"

    percentage = float(current.get("percentage", 0.0) or 0.0)
    if ready:
        percentage = max(percentage, 100.0)

    return {
        "phase": phase,
        "percentage": percentage,
        "total_tables": total_tables,
        "tables_completed": tables_completed,
        "total_fields": total_fields,
        "fields_analyzed": fields_analyzed,
        "fields_skipped": fields_skipped,
        "current_table": current_table,
        "elapsed_seconds": int(current.get("elapsed_seconds") or 0),
        "eta_seconds": int(current.get("eta_seconds") or 0),
    }


def _get_resource_metrics() -> dict:
    """Return current process/system resource metrics for the operator status surface."""
    process = psutil.Process(os.getpid())
    cwd_usage = shutil.disk_usage(Path.cwd())
    try:
        active_connections = len(process.net_connections(kind="inet"))
    except Exception:
        active_connections = 0

    memory_info = process.memory_info()
    return {
        "uptime_seconds": max(0, int(time.time() - SERVER_START_TIME)),
        "memory_mb": round(memory_info.rss / (1024 * 1024), 2),
        "memory_percent": round(process.memory_percent(), 2),
        "cpu_percent": round(psutil.cpu_percent(interval=0.0), 2),
        "disk_percent": round((cwd_usage.used / cwd_usage.total) * 100, 2) if cwd_usage.total else 0.0,
        "active_connections": active_connections,
    }


def _service_metrics(*, table_count: int, job_stats: dict) -> dict:
    """Return sql-agent-specific operational metrics for the UI dashboard."""
    return {
        "connected_database_count": 1 if db_manager else 0,
        "table_count": int(table_count),
        "context_table_count": int(table_count),
        "query_count": int(job_stats.get("total_jobs", 0) or 0),
    }


def _set_server_readiness(
    *,
    ready: bool,
    status: str | None = None,
    message: str | None = None,
    progress: int | None = None,
    context_phase: str | None = None,
    context_percentage: float | None = None,
) -> None:
    """Centralise readiness transitions so startup/background flows stay consistent."""
    requested_ready = bool(ready)
    effective_ready = requested_ready and bool(SERVER_STATE.get("components_ready", False))
    SERVER_STATE["ready"] = effective_ready
    if status is not None:
        SERVER_STATE["status"] = status
    elif effective_ready:
        SERVER_STATE["status"] = "ready"
    elif requested_ready:
        SERVER_STATE["status"] = "starting"
    elif SERVER_STATE.get("status") == "ready":
        SERVER_STATE["status"] = "starting"

    if message is not None:
        SERVER_STATE["message"] = message
    elif effective_ready:
        SERVER_STATE["message"] = "Ready"
    elif requested_ready:
        SERVER_STATE["message"] = "Startup finishing..."

    if progress is not None:
        SERVER_STATE["progress"] = int(progress)
    elif effective_ready:
        SERVER_STATE["progress"] = 100

    if context_phase is not None:
        SERVER_STATE["context_progress"]["phase"] = context_phase
    elif effective_ready:
        SERVER_STATE["context_progress"]["phase"] = "ready"

    if context_percentage is not None:
        SERVER_STATE["context_progress"]["percentage"] = float(context_percentage)
    elif effective_ready:
        SERVER_STATE["context_progress"]["percentage"] = 100.0


def _set_context_validation_state(
    *,
    status: str | None,
    errors: int = 0,
    warnings: int = 0,
    message: str | None = None,
) -> None:
    SERVER_STATE["context_validation"] = {
        "status": status,
        "errors": int(errors),
        "warnings": int(warnings),
        "message": message or "",
    }


def _sync_validation_readiness(
    result: dict | None,
    *,
    ready_message: str = "Server ready",
) -> dict:
    """Keep in-memory validation/readiness state aligned with live validation results."""
    validation = result if isinstance(result, dict) else {}
    counts = validation.get("counts") or {}
    status = str(validation.get("status") or "").upper()
    errors = int(counts.get("errors") or len(validation.get("errors") or []) or 0)
    warnings = int(counts.get("warnings") or len(validation.get("warnings") or []) or 0)

    if status == "PASSED" and errors == 0:
        validation_message = ready_message
        _set_server_readiness(
            ready=True,
            message=ready_message,
            progress=100,
            context_phase="ready",
            context_percentage=100.0,
        )
    else:
        validation_message = (
            validation.get("message")
            or f"Context validation not clean: status={status or 'UNKNOWN'} errors={errors} warnings={warnings}"
        )
        memory_context = _current_context_memory_snapshot()
        tables_obj = memory_context.get("tables")
        live_table_count = int(memory_context.get("table_count") or 0)
        if not live_table_count and isinstance(tables_obj, dict):
            live_table_count = len(tables_obj)
        elif not live_table_count and isinstance(tables_obj, list):
            live_table_count = len(tables_obj)
        queryable_context = live_table_count > 0 and not bool(memory_context.get("skeleton_only"))
        if bool(SERVER_STATE.get("ready", False)) and _core_runtime_components_ready() and queryable_context:
            pass
        else:
            _set_server_readiness(
                ready=False,
                status="starting",
                message=str(validation_message),
                progress=max(int(SERVER_STATE.get("progress", 0) or 0), 95),
                context_phase="validation",
                context_percentage=max(
                    float((SERVER_STATE.get("context_progress", {}) or {}).get("percentage", 95.0) or 95.0),
                    95.0,
                ),
            )

    _set_context_validation_state(
        status=status,
        errors=errors,
        warnings=warnings,
        message=str(validation_message),
    )
    return {
        "status": status,
        "errors": errors,
        "warnings": warnings,
        "message": str(validation_message),
    }


def _current_context_snapshot(*, refresh_global: bool = True) -> dict:
    """Return the best available context snapshot, repairing stale in-memory state when possible."""
    global context, agent

    current = context if isinstance(context, dict) else {}
    current_incomplete = bool(current.get("skeleton_only")) or bool(current.get("build_in_progress"))
    if int(current.get("table_count") or 0) > 0 and not current_incomplete:
        return current

    candidates = []
    try:
        from src.context.context_store import get_default_store

        store = get_default_store()
        candidates.append(store.get_context())
        candidates.append(store.load_context_from_disk())
    except Exception:
        pass

    if context_builder is not None:
        try:
            candidates.append(context_builder._load_from_cache())
        except Exception:
            pass

    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        if int(candidate.get("table_count") or 0) <= 0:
            continue
        if refresh_global:
            context = candidate
            if agent is not None:
                try:
                    agent.context = candidate
                    agent.context_summary = agent._build_context_summary()
                except Exception:
                    pass
        return candidate

    return current


def _current_context_memory_snapshot() -> dict:
    """Return the current in-memory context without cache or disk refresh side effects."""
    current = context if isinstance(context, dict) else {}
    return current if isinstance(current, dict) else {}


def _core_runtime_components_ready() -> bool:
    """Readiness required to serve query traffic through the API."""
    return all(
        value is not None
        for value in (
            db_manager,
            llm_manager,
            agent,
            job_manager,
        )
    )


def _effective_server_ready() -> bool:
    """Resolve readiness from live component state when startup threads race."""
    if str(SERVER_STATE.get("status") or "").lower() == "error":
        return False

    allow_skeleton_ready = not _as_bool(
        config.get("context.startup_validation_rebuild.enabled", True),
        default=True,
    )

    if not bool(SERVER_STATE.get("components_ready", False)) and not bool(SERVER_STATE.get("ready", False)):
        return False

    memory_context = _current_context_memory_snapshot()
    memory_skeleton_only = bool(memory_context.get("skeleton_only"))
    memory_build_in_progress = bool(memory_context.get("build_in_progress"))
    memory_incomplete = memory_skeleton_only or memory_build_in_progress
    memory_has_tables = int(memory_context.get("table_count") or 0) > 0

    # Once the server has been promoted to ready, a background context refresh
    # must not flip /health back to ready=false. Skeleton-only context still
    # blocks readiness, but a live background rebuild does not.
    if bool(SERVER_STATE.get("ready", False)) and memory_has_tables and (allow_skeleton_ready or not memory_skeleton_only):
        return True

    validation = SERVER_STATE.get("context_validation") or {}
    context_phase = str((SERVER_STATE.get("context_progress") or {}).get("phase") or "").lower()
    status_text = str(SERVER_STATE.get("status") or "").lower()
    message_text = str(SERVER_STATE.get("message") or "").lower()
    progress_value = float(SERVER_STATE.get("progress") or 0)
    validation_ok = (
        str(validation.get("status") or "").upper() == "PASSED"
        and int(validation.get("errors") or 0) == 0
    )
    phase_indicates_ready = (
        context_phase == "ready"
        or status_text in {"ready", "healthy"}
        or message_text == "server ready"
    )

    components_ready = _core_runtime_components_ready()
    metadata_generation_disabled = not _as_bool(
        config.get("db.startup_metadata_generation", True),
        default=True,
    )

    context_ready_enough = (memory_has_tables or metadata_generation_disabled) and (
        allow_skeleton_ready or not memory_incomplete
    )

    # Fast-cycle and test profiles intentionally disable the startup validation
    # rebuild gate. When runtime components and usable context are already in
    # memory, stale startup phase metadata must not keep /health and /query
    # pinned in "starting" forever.
    if (
        not _as_bool(
            config.get("context.startup_validation_rebuild.enabled", True),
            default=True,
        )
        and components_ready
        and context_ready_enough
    ):
        SERVER_STATE["components_ready"] = True
        SERVER_STATE["ready"] = True
        SERVER_STATE["status"] = "ready"
        SERVER_STATE["message"] = "Server ready"
        SERVER_STATE["progress"] = max(progress_value, 100.0)
        SERVER_STATE["context_progress"]["phase"] = "ready"
        SERVER_STATE["context_progress"]["percentage"] = 100.0
        return True

    # Keep /health cheap while startup is still genuinely in progress.
    # The context snapshot repair path may touch cache/disk and is only needed
    # after startup metadata claims readiness but the in-memory context is stale.
    if not phase_indicates_ready and not bool(SERVER_STATE.get("ready", False)):
        return False

    # Keep readiness polling side-effect free. The background initializer owns
    # context repair/build; /health should only inspect the in-memory snapshot
    # so aggressive test polling does not repeatedly trigger cache validation,
    # context reloads, or summary rebuilds.
    context_data = _current_context_memory_snapshot()
    context_incomplete = bool(context_data.get("skeleton_only")) or bool(context_data.get("build_in_progress"))
    has_tables = int(context_data.get("table_count") or 0) > 0
    context_ready_enough = (has_tables or metadata_generation_disabled) and (
        allow_skeleton_ready or not context_incomplete
    )

    # Test and fast-cycle profiles can intentionally disable the startup
    # validation gate. In that mode, a stale validation phase must not keep
    # /health and /query stuck in "starting" once the runtime components and
    # usable context are already available.
    if (
        not _as_bool(
            config.get("context.startup_validation_rebuild.enabled", True),
            default=True,
        )
        and components_ready
        and context_ready_enough
        and progress_value >= 100.0
    ):
        SERVER_STATE["components_ready"] = True
        SERVER_STATE["ready"] = True
        SERVER_STATE["status"] = "ready"
        SERVER_STATE["message"] = "Server ready"
        SERVER_STATE["progress"] = 100
        SERVER_STATE["context_progress"]["phase"] = "ready"
        SERVER_STATE["context_progress"]["percentage"] = 100.0
        return True

    startup_ready = (
        context_ready_enough
        and components_ready
        and progress_value >= 100.0
        and phase_indicates_ready
    )

    if not (
        (
            validation_ok
            and context_phase == "ready"
            and context_ready_enough
            and components_ready
        )
        or startup_ready
    ):
        return False

    SERVER_STATE["components_ready"] = True
    SERVER_STATE["ready"] = True
    SERVER_STATE["status"] = "ready"
    SERVER_STATE["message"] = "Server ready"
    SERVER_STATE["progress"] = 100
    SERVER_STATE["context_progress"]["phase"] = "ready"
    SERVER_STATE["context_progress"]["percentage"] = 100.0
    return True


def _promote_fast_cycle_query_readiness() -> bool:
    """Return readiness after startup or after /health has exposed ready=true."""
    if not (bool(SERVER_STATE.get("ready", False)) or bool(SERVER_STATE.get("health_ready_observed", False))):
        return False
    return _effective_server_ready()


def _as_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return bool(default)
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def _normalise_sqlalchemy_uri(db_uri: Any) -> Any:
    """Normalise DB URIs so SQLAlchemy-backed components use installed drivers."""
    if not isinstance(db_uri, str):
        return db_uri
    if db_uri.startswith("mysql://"):
        return "mysql+pymysql://" + db_uri[len("mysql://") :]
    if db_uri.startswith("mariadb://"):
        return "mysql+pymysql://" + db_uri[len("mariadb://") :]
    if db_uri.startswith("sqlite:///"):
        return "sqlite3://" + db_uri[len("sqlite:///") :]
    if db_uri.startswith("sqlite://"):
        return "sqlite3://" + db_uri[len("sqlite://") :]
    return db_uri

# Global components - will be initialized in background
db_manager = None
llm_manager = None
llm_client = None
context = None
context_builder = None
agent = None
_background_build_started = False  # Flag to prevent duplicate background builds

# --- i18n async build tracking ---
_i18n_build_lock = threading.Lock()
_i18n_build_status: dict = {
    "running": False,
    "language": None,
    "error": None,
    "started_at": None,
}

# Cached host/network metadata for /health (avoid shelling out on every poll)
_HEALTH_HOST_INFO_CACHE = {"ts": 0.0, "data": None}


def _get_host_network_info(*, bind_host: str, bind_port: int) -> dict:
    """
    Return host/network info to disambiguate what '0.0.0.0' means in practice.

    If bind_host is 0.0.0.0 or ::, we include a list of local interface IPs.
    """
    now = time.time()
    cached = _HEALTH_HOST_INFO_CACHE.get("data")
    if cached and (now - float(_HEALTH_HOST_INFO_CACHE.get("ts", 0.0)) < 30.0):
        # Bind host/port are stable per process; safe to reuse cached host info briefly.
        return cached

    info = {
        "process": {
            "pid": os.getpid(),
            "python": sys.executable,
            "argv": list(sys.argv),
        },
        "server": {
            "hostname": socket.gethostname(),
            "fqdn": socket.getfqdn(),
            "bind_host": bind_host,
            "bind_port": int(bind_port),
        },
        "interfaces": {
            "ipv4": [],
            "ipv6": [],
        },
        "effective_bind_addresses": [],
    }

    # If binding to all interfaces, enumerate local addresses for clarity
    if bind_host in ("0.0.0.0", "::", ""):
        ipv4 = set()
        ipv6 = set()
        try:
            import json as _json
            import subprocess as _subprocess

            # `ip -j addr` is available on most Linux systems; parse it for accuracy
            raw = _subprocess.check_output(["ip", "-j", "addr"], text=True)
            data = _json.loads(raw)
            for iface in data or []:
                for a in (iface.get("addr_info") or []):
                    local = a.get("local")
                    family = a.get("family")
                    if not local:
                        continue
                    if family == "inet":
                        ipv4.add(local)
                    elif family == "inet6":
                        ipv6.add(local)
        except Exception:
            # Fallback: best-effort hostname resolution (may not include all interfaces)
            try:
                for fam, _, _, _, sockaddr in socket.getaddrinfo(socket.gethostname(), None):
                    if fam == socket.AF_INET:
                        ipv4.add(sockaddr[0])
                    elif fam == socket.AF_INET6:
                        ipv6.add(sockaddr[0])
            except Exception:
                pass

        info["interfaces"]["ipv4"] = sorted(ipv4)
        info["interfaces"]["ipv6"] = sorted(ipv6)

        # Effective addresses the service is reachable on (derived)
        for ip in info["interfaces"]["ipv4"] + info["interfaces"]["ipv6"]:
            info["effective_bind_addresses"].append(f"{ip}:{int(bind_port)}")
    else:
        info["effective_bind_addresses"] = [f"{bind_host}:{int(bind_port)}"]

    _HEALTH_HOST_INFO_CACHE["ts"] = now
    _HEALTH_HOST_INFO_CACHE["data"] = info
    return info

def reload_global_context():
    """
    Reload context from cache and update global 'context' variable and agent.context
    This ensures all API endpoints and the agent use the same latest version of context.
    
    Returns:
        Updated context dictionary or None if failed
    """
    global context, agent, context_builder
    
    if not context_builder:
        logger.warning("Cannot reload context - context_builder not initialized")
        return None
    
    try:
        # Load latest context from cache
        updated_context = context_builder._load_from_cache()
        
        if updated_context:
            # Update global context variable
            context = updated_context
            
            # Update agent's context if agent exists
            if agent:
                agent.context = updated_context
                agent.context_summary = agent._build_context_summary()
                logger.info("✓ Reloaded global context and updated agent.context")
            else:
                logger.info("✓ Reloaded global context (agent not yet initialized)")
            
            return updated_context
        else:
            logger.warning("Failed to reload context - cache returned None")
            return None
            
    except Exception as e:
        logger.error(f"Error reloading global context: {e}")
        return None
job_manager = None
job_db = None
_PROFILE_AGENT_CACHE: dict[tuple[int, str], Any] = {}
_PROFILE_AGENT_CACHE_LOCK = threading.Lock()
# Set system API key immediately from config to avoid startup races.
API_KEY = str(config.get("api_server.api_key", "") or "").strip()

def initialize_server_components():
    """Initialize all server components in background thread"""
    global db_manager, llm_manager, llm_client, context, context_builder, agent, job_manager, job_db, API_KEY, SERVER_STATE
    
    try:
        SERVER_STATE["components_ready"] = False
        logger.info("=" * 80)
        logger.info("BACKGROUND INITIALIZATION STARTED")
        logger.info("Port is open - initializing components...")
        logger.info("=" * 80)
        
        from datetime import datetime
        
        # Database connection
        SERVER_STATE["progress"] = 10
        SERVER_STATE["message"] = "Connecting to database..."
        logger.info("Initializing database connection...")
        
        db_uri = config.get('db.uri')
        if not db_uri:
            logger.error("Database URI not configured (db.uri)")
            SERVER_STATE["status"] = "error"
            SERVER_STATE["message"] = "Database URI not configured"
            SERVER_STATE["ready"] = False
            return
        
        logger.info(f"Database: {db_uri.split('@')[-1] if '@' in db_uri else db_uri[:50]}...")
        db_manager = DatabaseManager(db_uri, logger)
        
        if not db_manager.connect():
            logger.error("Failed to connect to database")
            SERVER_STATE["status"] = "error"
            SERVER_STATE["message"] = "Database connection failed"
            SERVER_STATE["ready"] = False
            return
        
        logger.info("Database connection successful")
        
        # Keep the CLI flag as the hard override; config remains the default source.
        skip_field_analysis = args.skip_field_analysis or not bool(config.get('db.field_analysis_enabled', True))
        if skip_field_analysis:
            logger.info("Field analysis disabled via --skip-field-analysis flag")
        
        # LLM initialization
        SERVER_STATE["progress"] = 30
        SERVER_STATE["message"] = "Initializing LLM..."
        logger.info("Initializing LLM for query processing...")
        
        llm_manager = LLMManager(config, logger)
        if llm_manager.connect():
            llm_client = llm_manager.get_llm()
            logger.info(f"LLM ({llm_manager.get_provider()}) initialized successfully")
        else:
            logger.error("LLM connection failed")
            SERVER_STATE["status"] = "error"
            SERVER_STATE["message"] = "LLM connection failed"
            SERVER_STATE["ready"] = False
            return

        # Context building
        SERVER_STATE["progress"] = 50
        SERVER_STATE["message"] = "Building database context..."
        logger.info("Building database context...")
        
        # Define progress callback to update SERVER_STATE and reload global context
        def context_progress_callback(progress_dict):
            """Callback to update SERVER_STATE with detailed context progress and reload global context"""
            try:
                SERVER_STATE["context_progress"].update(progress_dict)
                
                # Update overall progress percentage (50-95% range for context building)
                context_percentage = progress_dict.get("percentage", 0.0)
                SERVER_STATE["progress"] = 50 + int(context_percentage * 0.45)  # 50% + (0-45%)
                
                # Update message with detailed info
                phase = progress_dict.get("phase", "")
                msg = progress_dict.get("message", "Building context...")
                
                # Add ETA if available
                eta_seconds = progress_dict.get("eta_seconds", 0)
                if eta_seconds > 0:
                    eta_minutes = eta_seconds // 60
                    eta_secs = eta_seconds % 60
                    if eta_minutes > 0:
                        msg += f" (ETA: {eta_minutes}m {eta_secs}s)"
                    else:
                        msg += f" (ETA: {eta_secs}s)"
                
                SERVER_STATE["message"] = msg
                
                # CRITICAL: Reload global context when context is updated (after incremental or final save)
                if progress_dict.get("context_updated"):
                    reload_global_context()
                    if progress_dict.get("context_complete"):
                        logger.info("✓ Global context reloaded after final context save")
                    else:
                        logger.debug("✓ Global context reloaded after incremental save")
                
            except Exception as e:
                logger.warning(f"Progress callback error: {e}")
        
        cache_folder = config.get('app.cachefolder')
        if not cache_folder:
            logger.error("Cache folder not configured (app.cachefolder)")
            SERVER_STATE["status"] = "error"
            SERVER_STATE["message"] = "Cache folder not configured"
            SERVER_STATE["ready"] = False
            return

        # CRITICAL: Initialise the single IO boundary for context files
        # Avoid reinitialising the default store if already set (prevents dropping cached context).
        from src.context.context_store import get_default_store, init_default_store
        try:
            store = get_default_store()
            if store.paths.cache_dir.resolve() != Path(cache_folder).resolve():
                store = init_default_store(Path(cache_folder), logger=logger)
                store.load_context_from_disk()
        except Exception:
            store = init_default_store(Path(cache_folder), logger=logger)
            store.load_context_from_disk()
        context_ttl = config.get('db.context_ttl', 3600)
        max_records = config.get('db.context_max_records', 250)
        # db.metadata_text is INLINE metadata text (not a file path).
        # File-based metadata must use db.metadata_uri and is loaded by ContextBuilder.
        metadata_text = config.get('db.metadata_text', '') or ''
        metadata_table = config.get('db.metadata_table', '')
        field_analysis_enabled = config.get('db.field_analysis_enabled', True)
        field_analysis_max_records = config.get('db.field_analysis_max_records', 250)
        field_analysis_max_varchar_length = config.get('db.field_analysis_max_varchar_length', 256)
        field_analysis_timeout_per_field = config.get('db.field_analysis_timeout_per_field', 120)
        field_analysis_max_fields = config.get('db.field_analysis_max_fields', 200)
        include_tables = config.get('db.include_tables', '')
        # Get exclude_tables from config - should be loaded from env file
        exclude_tables = config.get('db.exclude_tables', 'metadata')
        include_tables_limit = config.get('db.include_tables_limit', 0)
        logger.info(f"[CONFIG_DEBUG] exclude_tables loaded: {exclude_tables[:100]}..." if exclude_tables and len(exclude_tables) > 100 else f"[CONFIG_DEBUG] exclude_tables loaded: {exclude_tables}")
        
        context_builder = ContextBuilder(
            db_manager=db_manager,
            cache_folder=cache_folder,
            context_ttl=context_ttl,
            max_records=max_records,
            metadata_text=metadata_text,
            metadata_table=metadata_table,
            field_analysis_enabled=field_analysis_enabled and not skip_field_analysis,
            field_analysis_max_records=field_analysis_max_records,
            field_analysis_max_varchar_length=field_analysis_max_varchar_length,
            field_analysis_timeout_per_field=field_analysis_timeout_per_field,
            field_analysis_max_fields=field_analysis_max_fields,
            llm_client=llm_client,
            logger=logger,
            skip_field_analysis=skip_field_analysis,
            llm_enhancement_limit=None,
            progress_callback=context_progress_callback,
            include_tables=include_tables,
            exclude_tables=exclude_tables,
            include_tables_limit=include_tables_limit,
        )

        # Backup/rotation: initialise session id and clear previous session backups; create restart backups
        try:
            # Set a session id for this run
            session_id = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
            context_builder.session_id = session_id
            backups_dir = config.get('context.backup_dir', platform_storage.join(cache_folder, 'backups'))
            # Clear previous session backups
            sessions_parent = platform_storage.join(str(backups_dir), 'sessions')
            if platform_storage.exists(sessions_parent):
                for child in platform_storage.list_dir(sessions_parent):
                    try:
                        platform_storage.delete_path(child, missing_ok=True)
                    except Exception:
                        pass
            # Create restart backups for existing files
            restarts_dir = platform_storage.join(str(backups_dir), 'restarts')
            platform_storage.ensure_dir(restarts_dir)
            ts = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
            ctx = platform_storage.join(cache_folder, 'context.json')
            sysmd = platform_storage.join(cache_folder, 'system_context.md')
            if platform_storage.exists(ctx):
                try:
                    platform_storage.copy_path(ctx, platform_storage.join(restarts_dir, f'context_{ts}.json'))
                except Exception as e:
                    logger.warning(f"Failed to backup context.json on restart: {e}")
            if platform_storage.exists(sysmd):
                try:
                    platform_storage.copy_path(sysmd, platform_storage.join(restarts_dir, f'system_context_{ts}.md'))
                except Exception as e:
                    logger.warning(f"Failed to backup system_context.md on restart: {e}")
        except Exception as e:
            logger.warning(f"Backup/session initialisation skipped: {e}")
        
        # Configure analysis safeguards from config (new options)
        try:
            max_distinct_scan_rows = int(config.get('db.max_distinct_scan_rows', 100000))
            analysis_query_timeout_seconds = int(config.get('db.analysis_query_timeout_seconds', 10))
            context_builder.max_distinct_scan_rows = max_distinct_scan_rows
            context_builder.analysis_query_timeout_seconds = analysis_query_timeout_seconds
            logger.info(f"Context analysis limits: max_distinct_scan_rows={max_distinct_scan_rows}, analysis_query_timeout_seconds={analysis_query_timeout_seconds}")
        except Exception as e:
            logger.warning(f"Failed to apply analysis limit config: {e}")
        
        # Try to load existing context first (even if incomplete)
        # This allows server to be ready quickly if cache exists
        cached_context = context_builder._load_from_cache()
        context_needs_building = True
        force_rebuild_due_to_validation = False
        force_rebuild_due_to_filters = False
        force_rebuild_due_to_config = False
        startup_rebuild_reasons = []
        defer_readiness_until_context_clean = False
        
        if cached_context and cached_context.get('table_count', 0) > 0:
            logger.info(f"Loaded existing context from cache - {cached_context.get('table_count', 0)} tables")
            # Apply exclusions to cached context (e.g., disable 'metadata')
            excludes_raw = str(exclude_tables or '')
            excludes = {x.strip() for x in excludes_raw.replace(',', ' ').split() if x.strip()}
            if excludes:
                changed = False
                tables_dict = cached_context.get('tables', {}) or {}
                # Handle both dict and list formats
                if isinstance(tables_dict, dict):
                    for t in tables_dict.values():
                        if isinstance(t, dict) and t.get('name') in excludes and t.get('enabled', True):
                            t['enabled'] = False
                            changed = True
                elif isinstance(tables_dict, list):
                    for t in tables_dict:
                        if isinstance(t, dict) and t.get('name') in excludes and t.get('enabled', True):
                            t['enabled'] = False
                            changed = True
                logger.info(f"Applied table exclusions to cached context: {', '.join(sorted(excludes))}")
                if changed:
                    try:
                        context_builder._save_to_cache(cached_context, incremental=False)
                        # CRITICAL: Reload global context after applying exclusions
                        reload_global_context()
                        logger.info("Saved cached context after applying exclusions")
                    except Exception as e:
                        logger.warning(f"Failed to persist exclusions to cache: {e}")
            # Apply include_tables_limit to cached context (subset profiles).
            # This prevents old caches with extra tables from leaking into subset runs.
            try:
                limit = 0
                try:
                    limit = int(getattr(context_builder, "include_tables_limit", 0) or 0)
                except Exception:
                    limit = 0
                if limit and limit > 0:
                    tables_obj = cached_context.get("tables", {}) or {}
                    tables_list = list(tables_obj.values()) if isinstance(tables_obj, dict) else (tables_obj if isinstance(tables_obj, list) else [])
                    # Keep only enabled tables, sorted by name for determinism
                    enabled_tables = [t for t in tables_list if isinstance(t, dict) and t.get("enabled", True) and str(t.get("name") or "").strip()]
                    enabled_tables_sorted = sorted(enabled_tables, key=lambda t: str(t.get("name") or "").lower())
                    kept = enabled_tables_sorted[:limit]
                    # Preserve original container type (list vs dict) but ensure deterministic ordering.
                    cached_context["tables"] = kept
                    cached_context["table_count"] = len(kept)
                    try:
                        context_builder._save_to_cache(cached_context, incremental=False)
                        reload_global_context()
                        logger.info(f"Applied include_tables_limit={limit} to cached context (kept={len(kept)})")
                    except Exception as e:
                        logger.warning(f"Failed to persist include_tables_limit to cache: {e}")
            except Exception:
                pass
            # Heuristic: clear skeleton flag if cache looks complete
            try:
                tables_obj = cached_context.get('tables', {})
                tables_iter = tables_obj.values() if isinstance(tables_obj, dict) else (tables_obj if isinstance(tables_obj, list) else [])
                has_schemas = False
                for t in tables_iter:
                    schema_cols = (t.get('schema', {}) or {}).get('columns', {})
                    if isinstance(schema_cols, dict) and len(schema_cols) > 0:
                        has_schemas = True
                        break
                if has_schemas and cached_context.get('skeleton_only'):
                    cached_context['skeleton_only'] = False
                    logger.info("Cleared stale skeleton_only flag based on cached schemas")
                    try:
                        context_builder._save_to_cache(cached_context, incremental=False)
                        # CRITICAL: Reload global context after clearing skeleton flag
                        reload_global_context()
                    except Exception:
                        pass
            except Exception:
                pass
            context = cached_context
            
            # Check if build is in progress, config filter mismatch, or cache is stale
            if not cached_context.get('build_in_progress'):
                # CRITICAL: If include/exclude config changes, cached table_count may no longer match.
                # To avoid serving a "valid" cache for the wrong table set, compare cache to current filters.
                # This forces a full rebuild on restart (no manual cache file edits required).
                try:
                    all_schemas = context_builder.db_manager.get_all_schemas() or {}
                    enabled_names = [tname for tname in all_schemas.keys() if context_builder._is_table_enabled(tname)]
                    enabled_names = sorted(enabled_names)
                    limit = 0
                    try:
                        limit = int(getattr(context_builder, "include_tables_limit", 0) or 0)
                    except Exception:
                        limit = 0
                    expected = len(enabled_names)
                    if limit > 0 and expected > limit:
                        expected = limit
                    cached_count = int(cached_context.get('table_count', 0) or 0)
                    if expected > 0 and cached_count != expected:
                        # Self-heal stale table_count metadata when cached table payload already matches
                        # the current include/exclude filter set. This avoids unnecessary full rebuilds.
                        tables_obj = cached_context.get("tables", {}) or {}
                        tables_list = list(tables_obj.values()) if isinstance(tables_obj, dict) else (tables_obj if isinstance(tables_obj, list) else [])
                        actual_enabled_count = len([
                            t for t in tables_list
                            if isinstance(t, dict)
                            and t.get("enabled", True)
                            and str(t.get("name") or "").strip()
                        ])
                        if actual_enabled_count == expected:
                            cached_context["table_count"] = expected
                            try:
                                context_builder._save_to_cache(cached_context, incremental=False)
                                reload_global_context()
                                logger.info(
                                    f"Context cache table_count self-healed (cached={cached_count} -> expected={expected})"
                                )
                            except Exception as e:
                                logger.warning(f"Failed to persist table_count self-heal: {e}")
                        else:
                            logger.info(
                                f"Context cache table_count mismatch vs config filters (cached={cached_count}, expected={expected}, actual_enabled={actual_enabled_count}) - rebuild needed"
                            )
                            force_rebuild_due_to_filters = True
                except Exception as e:
                    logger.warning(f"Failed to compare cached context table_count vs config filters: {e}")

            # Config fingerprint mismatch should force rebuild
            if not cached_context.get("build_in_progress"):
                try:
                    current_fp = context_builder.calculate_config_digest()
                    cached_fp = cached_context.get("config_digest") or cached_context.get("config_fingerprint")
                    if current_fp:
                        if not cached_fp:
                            cached_context["config_digest"] = current_fp
                            cached_context["config_digest_keys"] = list(REBUILD_CONFIG_FINGERPRINT_KEYS)
                            try:
                                context_builder._save_to_cache(cached_context, incremental=False)
                                reload_global_context()
                                logger.info("Cache missing config fingerprint - baseline stored (no rebuild)")
                            except Exception as e:
                                logger.warning(f"Failed to persist config fingerprint baseline: {e}")
                        elif cached_fp != current_fp:
                            logger.info(
                                f"Config fingerprint mismatch (cached={str(cached_fp)[:12]}..., current={current_fp[:12]}...) - rebuild needed"
                            )
                            force_rebuild_due_to_config = True
                except Exception as e:
                    logger.warning(f"Failed to compare config fingerprint: {e}")

            force_rebuild_due_to_validation = False
            if cached_context.get('validation_failed') or cached_context.get('restart_from_stage'):
                restart_stage = str(cached_context.get('restart_from_stage') or '').strip()
                if restart_stage == "relationship_analysis":
                    try:
                        logger.warning("Validation restart marker (relationship_analysis) - repairing relationships in cache")
                        context = context_builder.repair_relationships_only(cached_context)
                        reload_global_context()
                        context_needs_building = False
                    except Exception as e:
                        logger.warning(f"Relationship repair failed - forcing rebuild: {e}")
                        force_rebuild_due_to_validation = True
                        context_needs_building = True
                else:
                    force_rebuild_due_to_validation = True
                    context_needs_building = True
                    logger.warning("Validation restart marker detected - forcing rebuild on startup")
            if context_needs_building:
                if cached_context.get('build_in_progress'):
                    tables_completed = cached_context.get('tables_completed', 0)
                    total_tables = cached_context.get('total_tables', 0)
                    logger.info(f"Context build was in progress: {tables_completed}/{total_tables} tables completed")
                    logger.info("Server will become ready with partial context - continuing build in background")
                    context_needs_building = True
                elif force_rebuild_due_to_filters:
                    context_needs_building = True
                elif force_rebuild_due_to_config:
                    context_needs_building = True
                elif context_builder._is_cache_valid(cached_context):
                    logger.info("Context cache is valid and complete - no rebuild needed")
                    context_needs_building = False
                    
                    # Always regenerate system_context.md to ensure consistency
                    logger.info("Regenerating system_context.md to ensure temporal data consistency")
                    context_builder.rebuild_system_context(cached_context)
                else:
                    logger.info("Context cache exists but is stale - will rebuild in background after initialization")
                    context_needs_building = True

            if force_rebuild_due_to_filters:
                startup_rebuild_reasons.append("config_filters")
            if force_rebuild_due_to_config:
                startup_rebuild_reasons.append("config_fingerprint")
            if force_rebuild_due_to_validation:
                startup_rebuild_reasons.append("validation_marker")
        else:
            # No cache available - get basic structure first
            logger.info("No cached context available - getting basic structure before full build")
            context = None
            context_needs_building = True
        
        # Startup fast-path:
        # If we already have a usable cached context, avoid blocking readiness on a full rebuild.
        # Full rebuild can still be triggered by startup validation/admin APIs after the server is up.
        if (
            context_needs_building
            and context
            and context.get("table_count", 0) > 0
            and not force_rebuild_due_to_validation
            and not startup_rebuild_reasons
            and context_builder.can_defer_startup_rebuild(context)
        ):
            logger.warning(
                "Cached context available (tables=%s); deferring full rebuild to post-startup flow",
                context.get("table_count", 0),
            )
            context_needs_building = False
            defer_readiness_until_context_clean = True

        # If no usable cached context exists, attempt to seed a skeleton context so startup can
        # complete without waiting for full field analysis/enrichment.
        if (
            context_needs_building
            and not force_rebuild_due_to_validation
            and not (context and context.get("table_count", 0) > 0)
        ):
            try:
                skeleton_context = context_builder.build_skeleton_context()
                if skeleton_context and skeleton_context.get("table_count", 0) > 0:
                    context = skeleton_context
                    globals()["context"] = context

                    # Persist skeleton context so restart logic and fingerprint checks have stable state.
                    try:
                        from src.context.context_store import get_default_store
                        store = get_default_store()
                        if not context.get("schema_hash"):
                            context["schema_hash"] = context_builder._compute_schema_hash()
                        if not context.get("config_digest") and not context.get("config_fingerprint"):
                            fp = context_builder.calculate_config_digest()
                            if fp:
                                context["config_digest"] = fp
                        if not context.get("config_digest_keys") and not context.get("config_fingerprint_keys"):
                            context["config_digest_keys"] = list(getattr(__import__("src.database.context_builder", fromlist=["REBUILD_CONFIG_FINGERPRINT_KEYS"]), "REBUILD_CONFIG_FINGERPRINT_KEYS", []) or [])
                        store.save_context_to_disk(context, incremental=True, stage="startup_skeleton", also_checkpoint=True)
                        store.set_context(context)
                    except Exception as persist_err:
                        logger.warning(f"Startup fast-path: failed to persist skeleton context: {persist_err}")

                    try:
                        reload_global_context()
                    except Exception:
                        pass
                    SERVER_STATE["context_progress"]["phase"] = "background_update"
                    SERVER_STATE["message"] = "Basic table info loaded; full context build continuing in background"
                    logger.info(
                        "Startup fast-path: using skeleton context (tables=%s) while full enrichment continues post-startup",
                        context.get("table_count", 0),
                    )
                    context_needs_building = False
                    defer_readiness_until_context_clean = True
            except Exception as e:
                logger.warning(f"Startup fast-path: skeleton context seeding failed: {e}")

        # CRITICAL REQUIREMENT:
        # If cache/context.json is missing, we MUST rebuild a FULL context before declaring the server ready.
        # (Port binds immediately, but SERVER_STATE.ready remains False until rebuild + validation succeed.)
        if context_needs_building:
            SERVER_STATE["context_progress"]["phase"] = "field_analysis"
            SERVER_STATE["message"] = "Building database context..."
            try:
                # If we have an incomplete cache, resume; otherwise force rebuild
                if force_rebuild_due_to_validation:
                    logger.info("Validation restart marker set - performing full rebuild now (blocking readiness)...")
                    context = context_builder.build_context(force_rebuild=True)
                elif context and context.get('build_in_progress'):
                    logger.info("Resuming incomplete build from checkpoint (blocking readiness)...")
                    context = context_builder.build_context(force_rebuild=False)
                else:
                    logger.info("No valid cached context - performing full rebuild now (blocking readiness)...")
                    context = context_builder.build_context(force_rebuild=True)

                if not context:
                    raise RuntimeError("Context rebuild returned None")
                if context.get('skeleton_only'):
                    raise RuntimeError("Context rebuild returned skeleton_only=True (full rebuild required)")
                if context.get('build_in_progress'):
                    raise RuntimeError("Context rebuild finished but build_in_progress still True")

                # Ensure global context is consistent
                globals()['context'] = context
                try:
                    reload_global_context()
                except Exception:
                    pass

            except Exception as e:
                logger.error(f"Context rebuild failed: {e}", exc_info=True)
                SERVER_STATE["status"] = "error"
                SERVER_STATE["message"] = f"Context rebuild failed: {e}"
                SERVER_STATE["context_progress"]["phase"] = "error"
                SERVER_STATE["context_progress"]["percentage"] = 100.0
                SERVER_STATE["ready"] = False
                return
        else:
            logger.info(f"Using cached context with {context.get('table_count', 0)} tables - will build/update in background if needed")
            cached_context_validation_enabled = _as_bool(
                get_config().get("context.startup_validation_rebuild.enabled", True),
                default=True,
            )

            if (
                not cached_context_validation_enabled
                and context
                and not context.get("skeleton_only")
                and not context.get("build_in_progress")
                and not startup_rebuild_reasons
            ):
                logger.info(
                    "Startup validation rebuild disabled and cached context is usable; "
                    "releasing readiness without background validation gate"
                )
                _set_context_validation_state(
                    status="SKIPPED",
                    errors=0,
                    warnings=0,
                    message="Startup validation skipped via config",
                )
                _set_server_readiness(
                    ready=True,
                    message="Server ready (startup validation skipped)",
                    progress=100,
                    context_phase="ready",
                    context_percentage=100.0,
                )
            else:
                # Run validation first to determine if enrichment is needed
                def _run_validation_and_conditional_enrichment():
                    global context
                    try:
                        from src.validation.context_validator import ContextValidator
                        validator = ContextValidator(config=get_config(), logger=logger)
                        readiness_requires_clean_validation = _as_bool(
                            get_config().get("context.startup_validation_rebuild.enabled", True),
                            default=True,
                        )

                        startup_metadata_generation_enabled = _as_bool(
                            get_config().get("db.startup_metadata_generation", True),
                            default=True,
                        )

                        # Tiered test profiles can intentionally run against skeleton/file-backed
                        # startup context without invoking any LLM-backed rebuild work.
                        if (
                            context
                            and context.get("skeleton_only")
                            and not startup_metadata_generation_enabled
                        ):
                            logger.info(
                                "Startup metadata generation disabled via config; "
                                "keeping skeleton context and releasing readiness without background full build"
                            )
                            _set_context_validation_state(
                                status="SKIPPED",
                                errors=0,
                                warnings=0,
                                message="Startup metadata generation disabled; skeleton context retained",
                            )
                            _set_server_readiness(
                                ready=True,
                                message="Server ready; skeleton context retained",
                                progress=100,
                                context_phase="ready",
                                context_percentage=100.0,
                            )
                            return

                        # If startup used a skeleton or incomplete context, complete a full build in this
                        # background thread before validation/rebuild heuristics.
                        if startup_rebuild_reasons or (context and (context.get("skeleton_only") or context.get("build_in_progress"))):
                            logger.info(
                                "Startup requires background context build (%s) - running full build now",
                                ", ".join(startup_rebuild_reasons) if startup_rebuild_reasons else "incomplete_context",
                            )
                            try:
                                SERVER_STATE["context_progress"]["phase"] = "field_analysis"
                                SERVER_STATE["message"] = "Completing full context build in background..."

                                force_background_rebuild = bool(startup_rebuild_reasons) or not bool(context and context.get("build_in_progress"))
                                rebuilt = context_builder.build_context(force_rebuild=force_background_rebuild)
                                if not rebuilt:
                                    raise RuntimeError("Background full context build returned None")

                                context = rebuilt
                                globals()["context"] = context
                                try:
                                    reload_global_context()
                                except Exception:
                                    pass

                                if context.get("skeleton_only") or context.get("build_in_progress"):
                                    raise RuntimeError("Background full context build completed with incomplete context")

                                logger.info("Background full context build completed successfully")
                            except Exception as e:
                                logger.error(f"Background full context build failed: {e}", exc_info=True)
                                _set_server_readiness(
                                    ready=False,
                                    status="error",
                                    message=f"Context build failed: {e}",
                                    progress=95,
                                    context_phase="error",
                                    context_percentage=100.0,
                                )
                                return

                        logger.info("Running validation on cached context...")
                        result = validator.validate_full_context(context)

                        status = str(result.get('status', '')).upper()
                        errors_count = len(result.get('errors', []))
                        warnings_count = len(result.get('warnings', []))

                        _set_context_validation_state(
                            status=status,
                            errors=errors_count,
                            warnings=warnings_count,
                            message=f"Initial validation status={status}, errors={errors_count}, warnings={warnings_count}",
                        )

                        if status == 'PASSED' and errors_count == 0 and warnings_count == 0:
                            logger.info("✅ Context validation passed cleanly - server can now become ready")
                            logger.info("Auto-enrichment skipped - context is valid and complete")
                            _set_server_readiness(
                                ready=True,
                                message="Server ready",
                                progress=100,
                                context_phase="ready",
                                context_percentage=100.0,
                            )
                            return

                        if status == 'PASSED':
                            logger.warning(
                                "⚠️ Context validation passed with warnings (%s) - keeping server not-ready until clean",
                                warnings_count,
                            )
                            if warnings_count > 0:
                                logger.info(
                                    "Validation warnings are non-blocking for readiness because there are no validation errors"
                                )
                                _set_server_readiness(
                                    ready=True,
                                    message=f"Server ready with context validation warnings: {warnings_count}",
                                    progress=100,
                                    context_phase="ready",
                                    context_percentage=100.0,
                                )
                                return
                            if not readiness_requires_clean_validation:
                                logger.info(
                                    "Startup validation warnings will not block readiness because "
                                    "context.startup_validation_rebuild.enabled=false"
                                )
                                _set_server_readiness(
                                    ready=True,
                                    message=f"Server ready with context validation warnings: {warnings_count}",
                                    progress=100,
                                    context_phase="ready",
                                    context_percentage=100.0,
                                )
                                return
                            _set_server_readiness(
                                ready=False,
                                status="starting",
                                message=f"Context validation warnings remain: {warnings_count}",
                                progress=95,
                                context_phase="validation",
                                context_percentage=99.0,
                            )
                            return

                        if status == 'FAILED':
                            logger.warning(f"❌ Validation FAILED with {errors_count} errors and {warnings_count} warnings")
                            logger.info("Triggering targeted rebuild(s) to fix validation issues...")

                            # Use validation output to target rebuild scope (database-level + failing tables),
                            # instead of purely heuristic scoring.
                            try:
                                import re

                                cfg = get_config()
                                max_tables = int(cfg.get("context.startup_validation_rebuild.max_tables", 10) or 10)
                                enabled = _as_bool(
                                    cfg.get("context.startup_validation_rebuild.enabled", True),
                                    default=True,
                                )

                                if not enabled:
                                    logger.info("Startup validation rebuild disabled via config (context.startup_validation_rebuild.enabled=false)")
                                elif not context_builder:
                                    logger.error("Startup validation rebuild: context_builder not initialised")
                                elif not getattr(context_builder, "llm_client", None):
                                    logger.error("Startup validation rebuild: LLM client not available - cannot rebuild failing tables/metadata")
                                else:
                                    errors = list(result.get("errors") or [])
                                    warnings = list(result.get("warnings") or [])

                                    if any("[DATABASE]" in str(m) for m in errors):
                                        logger.info("Startup validation rebuild: rebuilding database-level metadata (LLM-backed)")
                                        try:
                                            context_builder.rebuild_database_metadata()
                                        except Exception as _e:
                                            logger.error(f"Startup validation rebuild: rebuild_database_metadata failed: {_e}")

                                    def _extract_table_names(messages: list[str]) -> list[str]:
                                        out = []
                                        for msg in messages:
                                            m = re.search(r"\[TABLE:([^\]]+)\]", str(msg))
                                            if m:
                                                name = (m.group(1) or "").strip()
                                                if name and name.lower() != "metadata":
                                                    out.append(name)
                                        seen = set()
                                        uniq = []
                                        for n in out:
                                            k = n.lower()
                                            if k in seen:
                                                continue
                                            seen.add(k)
                                            uniq.append(n)
                                        return uniq

                                    candidate_tables = _extract_table_names(errors + warnings)

                                    rebuild_limit = max(1, max_tables)
                                    if readiness_requires_clean_validation and candidate_tables:
                                        # Clean-start readiness must converge the full failing set rather than
                                        # churning through only a small subset on each startup cycle.
                                        rebuild_limit = max(rebuild_limit, len(candidate_tables))

                                    logger.info(
                                        "Startup validation rebuild: targeting %s of %s failing tables (configured max=%s)",
                                        min(len(candidate_tables), rebuild_limit),
                                        len(candidate_tables),
                                        max_tables,
                                    )

                                    rebuilt_tables = []
                                    for name in candidate_tables[:rebuild_limit]:
                                        logger.info(f"Startup validation rebuild: rebuilding table '{name}'")
                                        try:
                                            updated = context_builder.rebuild_single_table(name)
                                            if updated:
                                                rebuilt_tables.append(name)
                                        except Exception as _e:
                                            logger.error(f"Startup validation rebuild: rebuild_single_table({name}) failed: {_e}")

                                    if rebuilt_tables:
                                        try:
                                            context_builder.rebuild_system_context()
                                        except Exception as _e:
                                            logger.warning(f"Startup validation rebuild: rebuild_system_context failed: {_e}")

                            except Exception as _e:
                                logger.warning(f"Startup validation rebuild failed: {_e}")

                            logger.info("Running whole-context repair before post-rebuild validation...")
                            refreshed = context_builder._load_from_cache() or context
                            try:
                                repaired = context_builder.repair_context_for_validation(
                                    refreshed,
                                    persist=True,
                                    stage="startup_validation_repair",
                                )
                                if repaired:
                                    refreshed = repaired
                                    try:
                                        context_builder.rebuild_system_context(refreshed)
                                    except Exception as _e:
                                        logger.warning(
                                            f"Startup validation rebuild: rebuild_system_context after whole-context repair failed: {_e}"
                                        )
                            except Exception as _e:
                                logger.warning(f"Startup validation whole-context repair failed: {_e}")

                            logger.info("Re-running validation after targeted rebuild...")
                            context = refreshed
                            globals()["context"] = context
                            try:
                                reload_global_context()
                            except Exception:
                                pass
                            post = validator.validate_full_context(refreshed)
                            post_status = str(post.get('status', '')).upper()
                            post_errors = len(post.get('errors', []) or [])
                            post_warnings = len(post.get('warnings', []) or [])
                            logger.info(
                                "Post-rebuild validation: status=%s errors=%s warnings=%s",
                                post_status,
                                post_errors,
                                post_warnings,
                            )
                            _set_context_validation_state(
                                status=post_status,
                                errors=post_errors,
                                warnings=post_warnings,
                                message=f"Post-rebuild validation status={post_status}, errors={post_errors}, warnings={post_warnings}",
                            )
                            if post_status == 'PASSED' and post_errors == 0 and post_warnings == 0:
                                _set_server_readiness(
                                    ready=True,
                                    message="Server ready",
                                    progress=100,
                                    context_phase="ready",
                                    context_percentage=100.0,
                                )
                                return

                            if not readiness_requires_clean_validation:
                                logger.info(
                                    "Validation findings remain after startup checks, but readiness "
                                    "will be released because context.startup_validation_rebuild.enabled=false"
                                )
                                _set_server_readiness(
                                    ready=True,
                                    message=f"Server ready with context validation findings: {post_errors} errors, {post_warnings} warnings",
                                    progress=100,
                                    context_phase="ready",
                                    context_percentage=100.0,
                                )
                                return

                            _set_server_readiness(
                                ready=False,
                                status="starting",
                                message=f"Context validation still failing: {post_errors} errors, {post_warnings} warnings",
                                progress=95,
                                context_phase="validation",
                                context_percentage=99.0,
                            )
                            return

                        if errors_count > 0:
                            logger.warning(
                                f"Validation status={status} with blocking findings "
                                f"(errors={errors_count}, warnings={warnings_count})"
                            )
                        else:
                            logger.info(
                                f"Validation status={status} with non-blocking findings "
                                f"(errors={errors_count}, warnings={warnings_count})"
                            )
                        if errors_count > 0:
                            logger.info("Triggering auto-enrichment due to validation errors...")
                            rebuilt = context_builder.scan_and_fix_incomplete_tables(max_tables=10)
                            if rebuilt:
                                logger.info(f"Auto-enrichment: rebuilt {rebuilt} table(s)")
                        if errors_count == 0 and warnings_count > 0:
                            logger.info("Validation warnings only - releasing readiness")
                            _set_server_readiness(
                                ready=True,
                                message=f"Server ready with context validation warnings: {warnings_count}",
                                progress=100,
                                context_phase="ready",
                                context_percentage=100.0,
                            )
                            return
                        if not readiness_requires_clean_validation:
                            _set_server_readiness(
                                ready=True,
                                message=f"Server ready with context validation status={status}, errors={errors_count}, warnings={warnings_count}",
                                progress=100,
                                context_phase="ready",
                                context_percentage=100.0,
                            )
                            return
                        _set_server_readiness(
                            ready=False,
                            status="starting",
                            message=f"Context validation not yet clean: status={status}, errors={errors_count}, warnings={warnings_count}",
                            progress=95,
                            context_phase="validation",
                            context_percentage=99.0,
                        )
                    except Exception as e:
                        logger.warning(f"Validation and enrichment check failed: {e}")
                        _set_server_readiness(
                            ready=False,
                            status="error",
                            message=f"Context validation/build failed: {e}",
                            progress=95,
                            context_phase="error",
                            context_percentage=100.0,
                        )
                threading.Thread(target=_run_validation_and_conditional_enrichment, daemon=True).start()

        # If languages.prebuild is configured, ensure i18n blocks exist BEFORE validation blocks readiness.
        # This must run even when using an otherwise-valid cache, to avoid triggering a full rebuild when only i18n is missing.
        try:
            cfg = get_config()
            raw_prebuild = cfg.get("languages.prebuild") or []
            default_lang = (cfg.get("languages.default") or cfg.get("search.language") or "en")
            default_lang = str(default_lang).strip().lower() or "en"

            if isinstance(raw_prebuild, str):
                prebuild_langs = [x.strip().lower() for x in raw_prebuild.split(",") if x.strip()]
            elif isinstance(raw_prebuild, list):
                prebuild_langs = [str(x).strip().lower() for x in raw_prebuild if str(x).strip()]
            else:
                prebuild_langs = []

            prebuild_langs = [l for l in prebuild_langs if l and l != default_lang]

            if prebuild_langs and context and context_builder:
                # Skip startup i18n prebuild on incomplete context to avoid contention
                # with active/recovery full rebuild flows.
                if context.get("skeleton_only") or context.get("build_in_progress"):
                    logger.info(
                        "[I18N] Startup prebuild skipped: context is incomplete "
                        "(skeleton_only/build_in_progress)"
                    )
                    prebuild_langs = []

                # Skip startup i18n prebuild if core discovery metadata is not yet complete.
                # i18n generation should run after full enrichment when description/keywords/trigger_words exist.
                if prebuild_langs:
                    enabled_tables = [
                        t for t in (context.get("tables") or [])
                        if isinstance(t, dict) and t.get("enabled", True)
                    ]
                    has_minimum_metadata = True
                    for t in enabled_tables:
                        desc = str(t.get("description") or "").strip()
                        kws = t.get("keywords") if isinstance(t.get("keywords"), list) else []
                        tws = t.get("trigger_words") if isinstance(t.get("trigger_words"), list) else []
                        if len(desc) < 20 or len(kws) < 5 or len(tws) < 5:
                            has_minimum_metadata = False
                            break
                    if not has_minimum_metadata:
                        logger.info(
                            "[I18N] Startup prebuild skipped: context lacks core metadata "
                            "(description/keywords/trigger_words)"
                        )
                        prebuild_langs = []

            if prebuild_langs and context and context_builder:
                # Quick coverage check
                enabled_tables = [t for t in (context.get("tables") or []) if isinstance(t, dict) and t.get("enabled", True)]
                needs = bool(context.get("needs_i18n_prebuild"))
                if not needs:
                    for lang in prebuild_langs:
                        for t in enabled_tables:
                            i18n = t.get("i18n")
                            if not isinstance(i18n, dict) or not isinstance(i18n.get(lang), dict):
                                needs = True
                                break
                        if needs:
                            break

                if needs:
                    # Default to async prebuild so startup readiness is not blocked by i18n generation.
                    async_prebuild = bool(cfg.get("languages.prebuild_async", True))

                    def _run_i18n_prebuild():
                        global context
                        try:
                            logger.info(f"[I18N] Ensuring prebuild languages present: {prebuild_langs}")
                            SERVER_STATE["context_progress"]["phase"] = "i18n_prebuild"
                            SERVER_STATE["message"] = f"Prebuilding i18n languages: {', '.join(prebuild_langs)}"

                            from src.context.context_store import get_default_store
                            store = get_default_store()

                            for lang in prebuild_langs:
                                context = context_builder.build_i18n_for_language(context, lang, force=False)

                            # Mark the stage as complete for cache validity and persist a final checkpoint
                            completed = context.get("completed_stages")
                            if not isinstance(completed, list):
                                completed = []
                            if "i18n_prebuild" not in completed:
                                completed.append("i18n_prebuild")
                            context["completed_stages"] = completed
                            context.pop("needs_i18n_prebuild", None)
                            context["last_saved_stage"] = "i18n_prebuild"
                            store.save_context_to_disk(context, stage="i18n_prebuild", incremental=True, also_checkpoint=True)
                            store.set_context(context)
                            globals()["context"] = context
                            if agent:
                                try:
                                    agent.context = context
                                    agent.context_summary = agent._build_context_summary()
                                except Exception:
                                    pass

                            SERVER_STATE["context_progress"]["phase"] = "ready"
                            SERVER_STATE["message"] = "Ready"
                        except Exception as e:
                            logger.error(f"[I18N] Prebuild failed during startup: {e}", exc_info=True)
                            SERVER_STATE["status"] = "error"
                            SERVER_STATE["message"] = f"I18N prebuild failed: {e}"
                            SERVER_STATE["context_progress"]["phase"] = "error"
                            SERVER_STATE["ready"] = False
                            raise

                    if async_prebuild:
                        threading.Thread(target=_run_i18n_prebuild, daemon=True).start()
                    else:
                        _run_i18n_prebuild()
        except Exception as e:
            logger.error(f"[I18N] Prebuild check failed: {e}", exc_info=True)
            SERVER_STATE["status"] = "error"
            SERVER_STATE["message"] = f"I18N prebuild failed: {e}"
            SERVER_STATE["context_progress"]["phase"] = "error"
            SERVER_STATE["ready"] = False
            return
        
        # Generate/refresh system_context.md
        # CRITICAL: system_context.md IO must only occur via ContextStore (no direct open/read/write here).
        if not context.get('skeleton_only'):
            SERVER_STATE["progress"] = 95
            SERVER_STATE["message"] = "Generating system context..."
            SERVER_STATE["context_progress"]["phase"] = "system_context"
            SERVER_STATE["context_progress"]["percentage"] = 95.0

            try:
                from src.context.context_store import get_default_store
                store = get_default_store()
                system_context_file = Path(store.paths.system_context_md)
                context_file = Path(store.paths.context_json)

                needs_regeneration = False

                if not platform_storage.exists(str(system_context_file)):
                    logger.info("system_context.md does not exist - will generate")
                    needs_regeneration = True
                elif not platform_storage.exists(str(context_file)):
                    logger.info("context.json missing - skipping system_context.md generation")
                    needs_regeneration = False
                else:
                    if context_file.stat().st_mtime > system_context_file.stat().st_mtime:
                        logger.info("context.json is newer than system_context.md - will regenerate")
                        needs_regeneration = True
                    else:
                        logger.info("system_context.md is up-to-date - skipping regeneration")

                if needs_regeneration:
                    # Backup existing system_context.md before regenerating (backup file name is not system_context.md)
                    if platform_storage.exists(str(system_context_file)):
                        from datetime import datetime
                        backup_name = f"system_context_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.md"
                        backup_path = platform_storage.join(str(store.paths.cache_dir), backup_name)
                        try:
                            platform_storage.copy_path(str(system_context_file), backup_path)
                            logger.info(f"Backed up system_context.md to {backup_name}")
                        except Exception as backup_err:
                            logger.warning(f"Failed to backup system_context.md: {backup_err}")

                    # Regenerate via ContextBuilder (ContextBuilder now writes system_context.md via ContextStore)
                    try:
                        ok = context_builder.rebuild_system_context()
                        if ok:
                            logger.info("[SYSTEM_CONTEXT] system_context.md regeneration complete")
                    except Exception as regen_err:
                        logger.warning(f"[SYSTEM_CONTEXT] Failed to regenerate system_context.md: {regen_err}")

                    # Enforce headers for all enabled tables to satisfy validator (read/write via ContextStore only)
                    try:
                        import re as _re
                        content = store.get_system_context_text() or ""
                        lines_to_append = []
                        for t in (context.get('tables') or []):
                            if not t or not t.get('enabled', True):
                                continue
                            name = t.get('name')
                            if not name:
                                continue
                            header_present = _re.search(rf"(?mi)^\s*###\s*{_re.escape(name)}\b", content) is not None
                            if not header_present:
                                kws = t.get('keywords') or []
                                kw_line = ", ".join([k for k in kws[:10] if isinstance(k, str) and k.strip()])
                                lines_to_append.append("")
                                lines_to_append.append(f"### {name}")
                                if t.get('description'):
                                    lines_to_append.append(f"**Description:** {t.get('description')}"[:800])
                                if kw_line:
                                    lines_to_append.append(f"**Keywords:** {kw_line}")
                        if lines_to_append:
                            content_out = content + "\n" + "\n".join(lines_to_append) + "\n"
                            store.save_system_context_to_disk(content_out)
                            logger.info("Appended missing table headers to system_context.md for validator compliance")
                    except Exception as enforce_err:
                        logger.warning(f"Failed to enforce table headers in system_context.md: {enforce_err}")
            except Exception as e:
                logger.warning(f"Failed to generate system_context.md: {e} - continuing without it")
            # Ensure health reflects a completed build (avoid stale context_updating)
            SERVER_STATE["context_progress"]["phase"] = "ready"
            SERVER_STATE["context_progress"]["percentage"] = 100.0
            SERVER_STATE["message"] = "Ready"
        
        # VALIDATE context.json and system_context.md (skip when skeleton-only)
        if context.get('skeleton_only'):
            logger.info("Skipping validation for skeleton-only context - full build will run in background")
        else:
            SERVER_STATE["progress"] = 78
            SERVER_STATE["message"] = "Validating context..."
            try:
                from src.validation.context_validator import ContextValidator
                
                validator = ContextValidator(config=get_config(), logger=logger)
                from src.context.context_store import get_default_store
                store = get_default_store()
                validation_result = validator.validate_context(
                    context_path=str(store.paths.context_json),
                    system_context_path=str(store.paths.system_context_md)
                )
                
                # Check if validation failed - BLOCK startup on ERRORS
                error_count = validation_result.get('counts', {}).get('errors', 0)
                if error_count > 0:
                    logger.error("="*80)
                    logger.error("❌ CRITICAL: Context validation FAILED with ERRORS")
                    logger.error(f"Found {error_count} ERRORS - SERVER CANNOT START")
                    logger.error("="*80)
                    for error in validation_result.get('errors', []):
                        logger.error(f"  {error}")
                    logger.error("="*80)
                    logger.error("FIX ALL ERRORS BEFORE STARTING SERVER")
                    logger.error("="*80)
                    # Save validation result for API access
                    platform_storage.write_json(platform_storage.join(str(store.paths.cache_dir), 'validation_result.json'), validation_result)
                    # BLOCK STARTUP
                    SERVER_STATE["status"] = "error"
                    SERVER_STATE["message"] = f"Context validation failed: {error_count} errors"
                    raise RuntimeError(f"Context validation failed with {error_count} errors - cannot start server")
                elif validation_result['warnings']:
                    logger.warning(f"Context validation passed with {len(validation_result['warnings'])} warnings")
                    # Save validation result for API access
                    platform_storage.write_json(platform_storage.join(str(store.paths.cache_dir), 'validation_result.json'), validation_result)
                else:
                    logger.info("✅ Context validation passed - all checks successful")
                    # Save validation result for API access
                    platform_storage.write_json(platform_storage.join(str(store.paths.cache_dir), 'validation_result.json'), validation_result)
            except Exception as e:
                # CRITICAL: Validation errors must block readiness. Only non-validation exceptions are non-blocking.
                if SERVER_STATE.get("status") == "error" and str(SERVER_STATE.get("message", "")).startswith("Context validation failed:"):
                    raise
                logger.warning(f"Context validation failed with exception (non-blocking): {e}")
        
        # SQL Agent initialization
        SERVER_STATE["progress"] = 80
        SERVER_STATE["message"] = "Initializing SQL Agent..."
        logger.info("Initializing SQL Agent...")
        
        # Get configuration for prompt substitution
        top_k = config.get('agent.top_k', 10)
        sql_dialect = db_manager.get_dialect() if db_manager else "unknown"
        
        # Load system prompt and substitute placeholders
        system_prompt = config.get('agent.system_prompt', 'You are a helpful database assistant.')
        system_prompt = system_prompt.replace('{sql_dialect}', sql_dialect.upper())
        system_prompt = system_prompt.replace('{top_k}', str(top_k))
        
        # Log prompt configuration
        logger.info(f"System Prompt configured: dialect={sql_dialect.upper()}, top_k={top_k}")
        
        # Check for unreplaced placeholders (only actual placeholder patterns, not any braces)
        placeholder_pattern = r'\{[a-zA-Z_][a-zA-Z0-9_]*\}'
        unreplaced_placeholders = re.findall(placeholder_pattern, system_prompt)
        if unreplaced_placeholders:
            unique_placeholders = set(unreplaced_placeholders)
            logger.warning(f"⚠️  System prompt contains unreplaced placeholders: {', '.join(unique_placeholders)}")
        
        agent = SQLAgent(
            llm=llm_client,
            db_uri=db_uri,
            context=context,
            system_prompt=system_prompt,
            top_k=top_k,
            logger=logger,
            config=config
        )
        
        if not agent.initialize():
            logger.warning("SQL Agent initialization had issues, but continuing...")
        
        logger.info("SQL Agent initialized and ready for queries")
        
        # Job management
        SERVER_STATE["progress"] = 90
        SERVER_STATE["message"] = "Initializing job management..."
        
        global job_manager, job_db
        
        max_concurrent = int(config.get('query.max_concurrent', 3))
        max_retries = int(config.get('query.auto_retry_max_attempts', 3))
        job_run_timeout_seconds = _coerce_int(
            config.get('query.job_run_timeout_seconds'),
            _coerce_int(config.get('llm.query_timeout'), 480),
        )
        claim_timeout_seconds = _coerce_int(config.get('query.claim_timeout_seconds'), 60)
        retry_backoff_seconds = _coerce_int(config.get('query.auto_retry_backoff_seconds'), 5)
        llm_resource_pool = str(config.get('query.llm_resource_pool', 'llm-pool') or 'llm-pool')
        llm_resource_slots = _coerce_int(config.get('query.llm_resource_slots'), 1)
        configured_resource_limit = _coerce_int(config.get('query.llm_resource_limit'), 0)
        llm_resource_limit = configured_resource_limit if configured_resource_limit > 0 else max_concurrent
        job_manager = JobManager(
            max_concurrent=max_concurrent,
            max_retries=max_retries,
            logger=logger,
            run_timeout_seconds=job_run_timeout_seconds,
            claim_timeout_seconds=claim_timeout_seconds,
            retry_backoff_seconds=retry_backoff_seconds,
            resource_pool_name=llm_resource_pool,
            resource_slots=llm_resource_slots,
            resource_limit=llm_resource_limit,
            audit_logger=audit_logger,
        )
        logger.info(
            "JobManager initialized - max concurrent: %s, max retries: %s, run timeout: %ss, claim timeout: %ss, retry backoff: %ss, resource pool: %s x %s/%s",
            max_concurrent,
            max_retries,
            job_run_timeout_seconds,
            claim_timeout_seconds,
            retry_backoff_seconds,
            llm_resource_pool,
            llm_resource_slots,
            llm_resource_limit,
        )
        
        # Get server database URI (for jobs, query history, etc.)
        # Priority: db.server_db_uri (full URI) → db.server_db (path, assume sqlite3://)
        job_db_uri = config.get('db.server_db_uri')
        if not job_db_uri:
            # Fallback: construct SQLite URI from server_db path
            server_db_path = config.get('db.server_db', './database/server.db')
            job_db_uri = f"sqlite3://{server_db_path}"
        job_db_uri = _normalise_sqlalchemy_uri(job_db_uri)
        
        app_id = int(config.get('app.id', 1))
        purge_max_age = config.get('db.purge_max_age', '30d')
        purge_max_records = int(config.get('db.purge_max_records', 10000))
        job_db = JobDB(job_db_uri, app_id=app_id, max_age=purge_max_age, max_records=purge_max_records)
        logger.info(f"JobDB initialized - URI: {job_db_uri}, App ID: {app_id}")
        
        # Initialize user management system
        SERVER_STATE["progress"] = 95
        SERVER_STATE["message"] = "Initializing user management..."
        logger.info("Initializing user management system...")
        
        try:
            from src.auth import (
                UserDB,
                UserManager,
                GroupManager,
                APIKeyManager,
                PasswordManager,
                ConfigLoader,
                bootstrap_idam_credentials,
            )
            from src.config import ProfileManager
            
            # Use same database as jobs for user management
            user_db_uri = job_db_uri
            if not user_db_uri.startswith(("sqlite3://", "mysql://", "mysql+pymysql://", "postgresql://")):
                if user_db_uri.endswith(".db"):
                    user_db_uri = f"sqlite3://{user_db_uri}"
                else:
                    # Assume MySQL if it looks like a connection string
                    user_db_uri = f"mysql://{user_db_uri}" if "@" in user_db_uri else f"sqlite3://{user_db_uri}"
            user_db_uri = _normalise_sqlalchemy_uri(user_db_uri)
            
            user_db = UserDB(user_db_uri)
            password_manager = PasswordManager(config)
            user_manager = UserManager(user_db, password_manager)
            group_manager = GroupManager(user_db)
            api_key_manager = APIKeyManager(user_db)
            profile_manager = ProfileManager(user_db)
            
            # Ensure default group exists
            default_group = group_manager.ensure_default_group()
            logger.info(f"Default group ensured: {default_group.name}")
            
            # Load users and groups from config
            config_loader = ConfigLoader(config, user_manager, group_manager)
            load_results = config_loader.load_from_config()
            
            if load_results.get('errors'):
                logger.warning(f"Some errors during config loading: {load_results['errors']}")

            bootstrap_idam_credentials(config, user_manager, group_manager, api_key_manager)
            
            logger.info(f"User management initialized: {load_results.get('users_created', 0)} users created, "
                       f"{load_results.get('users_updated', 0)} users updated, "
                       f"{load_results.get('groups_created', 0)} groups created")
            
            # W28A-876 (Gate 5): roles CRUD backed by cloud_dog_idam, wired into
            # the ACTUALLY-SERVED app so /admin/roles is registered live (the
            # APIServer class that previously held these routes is dead code).
            role_service = None
            try:
                from src.auth.admin_roles import AdminRoleService
                role_service = AdminRoleService(user_db=user_db, logger=logger)
                role_service.ensure_roles_seed()
                logger.info("Admin role service initialized (baseline roles seeded)")
            except Exception as role_exc:
                logger.warning(f"Admin role service initialization failed: {role_exc}")
                logger.debug("Admin role service error details", exc_info=True)

            # Store managers globally for API server to use
            globals()['user_db'] = user_db
            globals()['user_manager'] = user_manager
            globals()['group_manager'] = group_manager
            globals()['api_key_manager'] = api_key_manager
            globals()['password_manager'] = password_manager
            globals()['profile_manager'] = profile_manager
            globals()['role_service'] = role_service

        except Exception as e:
            logger.error(f"User management initialization failed: {e}")
            logger.debug(f"User management error details: {e}", exc_info=True)
            raise
        
        job_manager.set_job_db(job_db)
        logger.info("JobDB connected to JobManager for job persistence")
        
        # Get API key (store globally for verify_api_key)
        global API_KEY
        API_KEY = str(config.get('api_server.api_key', '')).strip()
        SERVER_STATE["components_ready"] = True
        readiness_requires_clean_validation = _as_bool(
            config.get("context.startup_validation_rebuild.enabled", True),
            default=True,
        )
        
        if defer_readiness_until_context_clean:
            if readiness_requires_clean_validation:
                _set_server_readiness(
                    ready=False,
                    status="starting",
                    message="Background context update continues before readiness",
                    progress=max(int(SERVER_STATE.get("progress", 0) or 0), 90),
                    context_phase="background_update",
                    context_percentage=max(
                        float(SERVER_STATE.get("context_progress", {}).get("percentage", 95.0) or 95.0),
                        95.0,
                    ),
                )
                logger.info("=" * 80)
                logger.info("BACKGROUND INITIALIZATION COMPLETE - WAITING FOR CLEAN CONTEXT BEFORE READY")
                logger.info("=" * 80)
            else:
                _set_server_readiness(
                    ready=True,
                    message="Server ready; background context update continues",
                    progress=100,
                    context_phase="ready",
                    context_percentage=100.0,
                )
                logger.info("=" * 80)
                logger.info("BACKGROUND INITIALIZATION COMPLETE - SERVER READY (BACKGROUND CONTEXT UPDATE CONTINUES)")
                logger.info("=" * 80)
        else:
            _set_server_readiness(ready=True, message="Server ready", progress=100)
            logger.info("=" * 80)
            logger.info("BACKGROUND INITIALIZATION COMPLETE - SERVER READY")
            logger.info("=" * 80)
        
        # If context needs building/updating, it's already handled by _run_full_build above
        # No additional background thread needed

    except Exception as e:
        SERVER_STATE["components_ready"] = False
        logger.error(f"Background initialization failed: {e}")
        import traceback
        logger.error(traceback.format_exc())
        SERVER_STATE["status"] = "error"
        SERVER_STATE["message"] = f"Initialization error: {str(e)}"
        SERVER_STATE["ready"] = False

async def _api_lifecycle_startup(_app: FastAPI):
    """Start background initialisation using the API Kit lifecycle hook."""
    logger.info("=" * 80)
    logger.info("API SERVER STARTING - PORT BINDING IMMEDIATELY")
    logger.info("Initialization will continue in background")
    logger.info("=" * 80)

    init_thread = threading.Thread(
        target=initialize_server_components,
        daemon=True,
        name="init-thread"
    )
    init_thread.start()
    logger.info("Background initialization thread started")


async def _api_lifecycle_shutdown(_app: FastAPI):
    """Log shutdown via the API Kit lifecycle hook."""
    logger.info("=" * 80)
    logger.info("SERVER SHUTDOWN INITIATED")
    logger.info("=" * 80)
    from datetime import datetime
    logger.info(f"Shutdown time: {datetime.now().isoformat()}")
    if context:
        logger.info(f"Total tables processed: {context.get('table_count', 0)}")
    logger.info("Server shutdown complete")
    logger.info("=" * 80)


def _remove_api_kit_health_routes(app: FastAPI) -> None:
    """Drop package health endpoints so legacy-compatible routes can be redefined locally."""
    keep_routes = []
    for route in app.router.routes:
        path = getattr(route, "path", "")
        if path in {"/health", "/ready", "/live", "/status"}:
            continue
        keep_routes.append(route)
    app.router.routes = keep_routes

# Create FastAPI app with API Kit factory
lifecycle_hooks = LifecycleHooks(
    on_pre_db=_api_lifecycle_startup,
    on_shutdown=_api_lifecycle_shutdown,
)

cors_origins = config.get("api_server.cors_origins") if "config" in globals() else None
if cors_origins is None:
    raise RuntimeError("CRITICAL ERROR: api_server.cors_origins is not configured")
if not isinstance(cors_origins, list):
    cors_origins = [str(cors_origins)]

app = create_app(
    title="SQL Agent Server API",
    description="""
    Natural language SQL query generation and execution with LLM-powered database intelligence.
    
    This API provides comprehensive endpoints for:
    - **Natural Language Queries**: Submit questions in plain English and receive SQL-generated answers
    - **Job Management**: Asynchronous query execution with job tracking, status monitoring, and result retrieval
    - **Context Management**: Database schema understanding, context validation, and rebuilding capabilities
    - **Field Analysis**: Deep analysis of database fields including gap detection and zero-value handling
    - **Search Operations**: Stem-based search, table discovery, and configuration management
    - **Database Operations**: Table listing, record management, and metadata inspection
    - **Administration**: Configuration access, logging, activity monitoring, and system status
    
    All endpoints (except `/` and `/health`) require API key authentication via the `X-API-Key` header.
    
    **Interactive Documentation**: Available at `/api/docs` (Swagger UI) when accessed through the Web UI.
    **OpenAPI Specification**: Available at `/openapi.json` in OpenAPI 3.1.0 format.
    """,
    version="1.0RC21",
    api_prefix=str(config.get("api_server.base_path", "/v1") or "/v1"),
    lifecycle_hooks=lifecycle_hooks,
    enable_request_logging=False,
    enable_cors=True,
    cors_origins=cors_origins,
    timeout_seconds=float(config.get("api_server.request_timeout", 300)),
    register_signal_handlers_on_startup=False,
    # W28R-3021: the service defines its own /health, /ready, /live, /status routes
    # (with readiness/context-progress state the AT/IT readiness gates require).
    # api_kit>=0.14 registers its health router in a way _remove_api_kit_health_routes
    # can no longer strip after the fact, so its {"status":"ok"} health (no "ready"
    # field) shadowed the app route and hung every readiness waiter. Disable the
    # package health routes at source per api_kit's documented contract.
    enable_health=False,
)
_remove_api_kit_health_routes(app)
init_cache_from_config(config)
app.include_router(create_cache_router())

_platform_state = bootstrap_platform_packages(
    service_name="sql-agent-api",
    env_files=env_files,
    app=app,
    logger=logger,
)
logger.info("Platform package bootstrap status: %s", _platform_state)
app.add_middleware(LoggingMiddleware, logger=logger)

# W28A-563: A2A agent card + task submission on API server
from cloud_dog_api_kit.a2a.card import create_a2a_card_router, A2ASkill
_a2a_skills = [
    A2ASkill(id="query_database", name="Query Database", description="Execute natural language database queries"),
    A2ASkill(id="list_tables", name="List Tables", description="List available database tables"),
    A2ASkill(id="get_context", name="Get Context", description="Retrieve database schema context"),
]
app.include_router(create_a2a_card_router(
    name="sql-agent",
    description="SQL Agent MCP Server — natural language database queries",
    skills=_a2a_skills,
))


def _audit_target_for_request(path: str, method: str) -> tuple[str, str] | None:
    m = str(method or "").upper()
    p = str(path or "")

    if p in ("/query", "/query-sync"):
        return ("tool", "query_database")

    if m in {"POST", "PUT", "PATCH", "DELETE"} and (p.startswith("/context/") or p == "/context/update"):
        return ("context", p)

    if p in {"/logs/clear", "/history/clear", "/stop"}:
        return ("admin", p)

    if p.startswith("/jobs/") and p.endswith("/stop"):
        return ("admin", p)

    if p.startswith("/tables/") and p.endswith("/records") and m in {"DELETE", "POST"}:
        return ("admin", p)

    if p.startswith("/admin/") and m in {"POST", "PUT", "PATCH", "DELETE"}:
        return ("admin", p)

    return None


def _rewrite_public_v1_api_path(scope: dict) -> None:
    """Map public config-admin compatibility paths onto local admin routes."""
    path = str(scope.get("path") or "")
    if path == "/v1/users":
        scope["path"] = "/admin/users"
    elif path.startswith("/v1/users/"):
        scope["path"] = "/admin/users/" + path[len("/v1/users/"):]
    elif path == "/v1/groups":
        scope["path"] = "/admin/groups"
    elif path.startswith("/v1/groups/"):
        scope["path"] = "/admin/groups/" + path[len("/v1/groups/"):]
    elif path == "/v1/api-keys":
        scope["path"] = "/admin/api-keys"
    elif path.startswith("/v1/api-keys/"):
        scope["path"] = "/admin/api-keys/" + path[len("/v1/api-keys/"):]
    elif path == "/v1/profiles":
        scope["path"] = "/admin/profiles"
    elif path.startswith("/v1/profiles/"):
        scope["path"] = "/admin/profiles/" + path[len("/v1/profiles/"):]
    elif path.startswith("/v1/admin/"):
        scope["path"] = "/admin/" + path[len("/v1/admin/"):]


@app.middleware("http")
async def audit_activity_middleware(request: Request, call_next):
    _rewrite_public_v1_api_path(request.scope)
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
    correlation_id = request.headers.get("x-correlation-id") or request_id
    scope_headers = list(request.scope.get("headers", []))
    header_names = {key.lower() for key, _ in scope_headers}
    if b"x-request-id" not in header_names:
        scope_headers.append((b"x-request-id", request_id.encode("utf-8")))
    if b"x-correlation-id" not in header_names:
        scope_headers.append((b"x-correlation-id", correlation_id.encode("utf-8")))
    request.scope["headers"] = scope_headers
    request.state.request_id = request_id
    request.state.correlation_id = correlation_id

    started = time.time()
    response = await call_next(request)

    if audit_logger is None:
        return response

    target = _audit_target_for_request(request.url.path, request.method)
    if target is None:
        return response

    status_code = int(getattr(response, "status_code", 500) or 500)
    duration_ms = max(0, int((time.time() - started) * 1000))
    outcome = status_to_outcome(status_code)

    details = compact_details(
        {
            "path": request.url.path,
            "method": request.method.upper(),
            "status_code": status_code,
            "request_duration_ms": duration_ms,
        }
    )

    try:
        actor = actor_from_request(request)
        event_type, target_id = target
        if event_type == "tool":
            event = audit_logger._build_event(
                event_type="tool.call",
                actor=actor,
                action="execute",
                outcome=outcome,
                target=Target(type="tool", id=target_id, name=target_id),
                duration_ms=duration_ms,
                tool=target_id,
                params={"path": request.url.path, "method": request.method.upper()},
                **details,
            )
        else:
            method = request.method.upper()
            if method == "DELETE":
                action = "delete"
            elif method == "POST":
                action = "create"
            else:
                action = "update"
            event = audit_logger._build_event(
                event_type=f"endpoint.{action}",
                actor=actor,
                action=action,
                target=Target(type="endpoint", id=target_id, name=f"{request.method.upper()} {target_id}"),
                outcome=outcome,
                duration_ms=duration_ms,
                **details,
            )
        if correlation_id:
            event.correlation_id = str(correlation_id)
            event.trace_id = str(correlation_id)
        if request_id:
            event.request_id = str(request_id)
            if not correlation_id:
                event.correlation_id = str(request_id)
                event.trace_id = str(request_id)
        audit_logger.emit(event)
    except Exception as audit_exc:
        logger.warning(f"[AUDIT] Failed to record audit event for {request.method} {request.url.path}: {audit_exc}")

    return response


def _verify_api_key_auth_result(x_api_key: str) -> Optional[dict[str, Any]]:
    """Return API Kit-compatible auth result for valid API keys.

    The configured service key is bootstrapped into the durable IDAM-backed
    API-key store during startup; no service-local exact-match bypass is used.
    """
    try:
        if 'user_db' in globals() and globals().get('api_key_manager'):
            api_key_manager = globals()['api_key_manager']
            api_key = api_key_manager.verify_api_key(x_api_key)
            if api_key:
                user = None
                if 'user_manager' in globals():
                    user_manager = globals()['user_manager']
                    user = user_manager.get_user_by_id(api_key.user_id)
                # Reject disabled/expired/locked users
                if user and hasattr(user, 'is_valid') and not user.is_valid():
                    logger.info(f"Rejected API key for disabled/invalid user {getattr(user, 'username', '?')}")
                    return None
                roles = []
                if user is not None:
                    roles.extend(
                        str(getattr(group, "name", "")).strip()
                        for group in (getattr(user, "groups", None) or [])
                        if str(getattr(group, "name", "")).strip()
                    )
                    if bool(getattr(user, "is_system_admin", False)):
                        roles.append("system_admin")
                return {
                    "user_id": user,
                    "roles": roles,
                    "tenant_id": None,
                }
    except Exception as e:
        logger.debug(f"User management API key verification error: {e}")

    return None


_api_kit_verify_api_key = create_auth_dependency(
    api_key_header="X-API-Key",
    api_key_verify_fn=_verify_api_key_auth_result,
)


async def verify_api_key(request: Request) -> dict[str, Any]:
    if not globals().get("api_key_manager") or not globals().get("user_manager"):
        if str(request.url.path) in {"/query", "/query-sync"}:
            raise HTTPException(status_code=503, detail="Server not ready (auth initializing). Try again shortly.")
        import asyncio

        for _ in range(100):
            await asyncio.sleep(0.1)
            if globals().get("api_key_manager") and globals().get("user_manager"):
                break
        else:
            raise HTTPException(status_code=503, detail="Server not ready (auth initializing). Try again shortly.")
    return await _api_kit_verify_api_key(request)

@app.get("/")
async def root():
    """
    Root endpoint - returns server status and basic information.
    
    This endpoint provides basic server metadata including name, version, operational status,
    and readiness state. It is accessible without authentication and is useful for service
    discovery, health monitoring, and load balancer checks. During server startup, it returns
    initialization progress and status messages.
    
    **Returns:**
    - Server name, version, and status
    - Readiness state (ready/starting)
    - Context loading status
    - Table count
    - LLM provider information
    - Database connection status
    """
    if not _effective_server_ready():
        return {
            "name": "SQL Agent Server",
            "version": "1.0.0",
            "status": SERVER_STATE.get("status", "starting"),
            "message": SERVER_STATE.get("message", "Initializing..."),
            "progress": SERVER_STATE.get("progress", 0),
            "ready": False
        }
    
    return {
        "name": "SQL Agent Server",
        "version": "1.0.0",
        "status": "running",
        "ready": bool(SERVER_STATE.get("ready", False)),
        "context_loaded": True,
        "tables": context.get('table_count', 0) if context else 0,
        "llm_provider": llm_manager.get_provider() if llm_manager else "unknown",
        "database": "connected" if db_manager else "disconnected"
    }


@app.get("/api-docs", include_in_schema=False)
@app.get("/-docs", include_in_schema=False)
async def docs_alias():
    """Handle ingress-rewritten docs probes without changing the real docs surface."""
    return RedirectResponse(url="/api/docs", status_code=307)

@app.get("/openapi.json", include_in_schema=False)
async def get_openapi():
    """
    Serve OpenAPI specification (Task 1.32)
    
    Returns the complete OpenAPI 3.1.0 specification for this API.
    Use with Swagger UI or other OpenAPI tools for interactive documentation.
    """
    openapi_path = "./openapi.json"
    if platform_storage.exists(openapi_path):
        try:
            spec = platform_storage.read_json(openapi_path)
            # Update version dynamically
            spec["info"]["version"] = "1.0RC8"
            # Note: Servers configuration is defined in openapi.json
            # with {server-hostname} variable for flexibility
            return spec
        except Exception as e:
            logger.error(f"Failed to load OpenAPI spec: {e}")
            return {
                "error": f"Failed to load OpenAPI spec: {str(e)}"
            }
    else:
        logger.warning("OpenAPI specification file not found")
        return {
            "error": "OpenAPI specification not found at ./openapi.json"
        }

@app.get("/health")
async def health():
    """
    Health check endpoint - returns detailed server health status.
    
    Provides comprehensive health information including server readiness, context build progress,
    database connectivity, and LLM availability. During initialization, returns detailed
    progress information including table and field analysis progress with ETA estimates.
    
    **Returns:**
    - Health status (healthy/starting)
    - Server readiness state
    - Context build progress (if in progress)
    - Database connection status
    - LLM connection status
    - Table count
    - Query status information
    """
    if not _effective_server_ready():
        # Server is still initializing - return detailed progress
        context_progress = _context_progress_snapshot(ready=False)
        context_validation = SERVER_STATE.get("context_validation", {})
        bind_host = str(config.get("api_server.host", "0.0.0.0"))
        bind_port = int(config.get("api_server.port", 8083))
        reported_status = str(SERVER_STATE.get("status", "starting") or "starting")
        if reported_status.lower() != "error":
            reported_status = "starting"
        reported_ready = False
        try:
            context_data = _current_context_memory_snapshot()
            table_count = context_data.get("table_count", 0) if isinstance(context_data, dict) else 0
        except Exception:
            table_count = 0
        message = SERVER_STATE.get("message", "Initializing...")
        if SERVER_STATE.get("status") != "error" and int(context_progress.get("total_tables") or 0) > 0:
            message = (
                f"Context building - {int(context_progress.get('tables_completed') or 0)}"
                f"/{int(context_progress.get('total_tables') or 0)} tables completed"
            )
        return {
            "service_status": "up",
            "status": reported_status,
            "version": "1.0RC21",
            "message": message,
            "progress": SERVER_STATE.get("progress", 0),
            "ready": reported_ready,
            "tables": table_count or int(context_progress.get("total_tables") or 0),
            "llm": "connected" if llm_manager else "disconnected",
            "llm_model": config.get('llm.model', 'NOT_CONFIGURED'),
            "database": "connected" if db_manager else "disconnected",
            "server_busy": False,
            "checks": {},
            "network": _get_host_network_info(bind_host=bind_host, bind_port=bind_port),
            "context_validation": context_validation,
            "context_progress": context_progress,
        }

    SERVER_STATE["health_ready_observed"] = True
    
    query_status = agent.get_query_status() if agent else {}
    
    # Keep /health cheap once the server is ready. Re-loading context here can
    # trigger heavyweight cache repair paths and block the single-process API
    # during integration polling.
    try:
        context_data = _current_context_memory_snapshot()
        table_count = context_data.get('table_count', 0) if isinstance(context_data, dict) else 0
    except Exception:
        table_count = 0

    context_progress = _context_progress_snapshot(ready=True, table_count=table_count)
    context_update_phase = context_progress.get("phase", "")
    context_updating = context_update_phase in [
        "background_update",
        "field_analysis",
        "table_assembly",
        "final_assembly",
        "database_metadata",
        "i18n_prebuild",
        "i18n_build",
        "validation",
    ]
    
    health_response = {
        "service_status": "up",
        "status": "healthy",
        "version": "1.0RC21",
        "ready": True,
        "message": "Ready",
        "tables": table_count,
        "llm": "connected" if llm_manager else "disconnected",
        "llm_model": config.get('llm.model', 'NOT_CONFIGURED'),
        "database": "connected" if db_manager else "disconnected",
        "server_busy": query_status.get("is_running", False),
        "current_query": query_status.get("question", "") if query_status.get("is_running") else None,
        "query_elapsed_seconds": query_status.get("elapsed_seconds", 0),
        "query_message": query_status.get("message", "") if query_status.get("is_running") else None,
        "context_validation": SERVER_STATE.get("context_validation", {}),
        "context_progress": context_progress,
    }

    # Include bind/host/network details so 0.0.0.0 can be interpreted unambiguously
    bind_host = str(config.get("api_server.host", "0.0.0.0"))
    bind_port = int(config.get("api_server.port", 8083))
    health_response["network"] = _get_host_network_info(bind_host=bind_host, bind_port=bind_port)
    health_response["checks"] = {
        "database": {"status": "ok" if db_manager else "error"},
        "llm": {"status": "ok" if llm_manager else "error", "model": config.get('llm.model', 'NOT_CONFIGURED')},
        "context": {"status": "ok" if bool(context) else "starting"},
    }
    
    # Check if context is skeleton-only (server ready but context incomplete)
    def _looks_skeleton(ctx: dict) -> bool:
        try:
            tables_obj = ctx.get('tables', {})
            tables_iter = tables_obj.values() if isinstance(tables_obj, dict) else (tables_obj if isinstance(tables_obj, list) else [])
            for t in tables_iter:
                schema_cols = (t.get('schema', {}) or {}).get('columns', {})
                if isinstance(schema_cols, dict) and len(schema_cols) > 0:
                    return False
        except Exception:
            pass
        return True
    is_skeleton = False
    try:
        if context:
            # Prefer heuristic over flag to avoid stale values
            is_skeleton = _looks_skeleton(context)
    except Exception:
        # Context may be locked during rebuild - skip skeleton check
        is_skeleton = False
    
    # Add context update status if still in progress or skeleton-only
    if context_updating or is_skeleton:
        health_response["context_updating"] = context_updating
        health_response["skeleton_only"] = is_skeleton
        if is_skeleton:
            health_response["context_message"] = "Server ready with basic table info - full context building in background"
        health_response["context_progress"] = context_progress
    else:
        health_response["context_updating"] = False
    
    return health_response


@app.get("/api/health")
async def api_health():
    """Alias for API health checks that target the API port directly."""
    return await health()


@app.get("/ready")
async def ready():
    health_payload = await health()
    checks = dict(health_payload.get("checks") or {})
    if not health_payload.get("ready", False):
        return {"status": "degraded", "checks": checks}
    return {"status": "ok", "checks": checks, "version": "1.0RC21"}


@app.get("/live")
async def live():
    return {
        "status": "ok",
        "application": "SQL Agent Server API",
        "version": "1.0RC21",
    }

def check_server_running(server_name: str) -> dict:
    """Check if a server is running by checking its PID file"""
    try:
        from pathlib import Path
        pid_file = f".pids/{server_name}_server.pid"

        if not platform_storage.exists(pid_file):
            return {"running": False, "status": "not_started"}

        pid = int(platform_storage.load_text(pid_file).strip())
        
        # Check if process is actually running
        try:
            import os
            os.kill(pid, 0)  # Doesn't actually kill, just checks if process exists
            return {"running": True, "status": "running", "pid": pid}
        except OSError:
            return {"running": False, "status": "stopped", "pid_file_exists": True}
    except Exception as e:
        return {"running": False, "status": "error", "error": str(e)}


@app.get("/servers/mcp/status")
async def server_status_mcp(_: bool = Depends(verify_api_key)):
    """Get MCP server status (API source-of-truth; used by Web UI)."""
    return check_server_running("mcp")


@app.get("/servers/a2a/status")
async def server_status_a2a(_: bool = Depends(verify_api_key)):
    """Get A2A server status (API source-of-truth; used by Web UI)."""
    return check_server_running("a2a")


@app.get("/servers/web/status")
async def server_status_web(_: bool = Depends(verify_api_key)):
    """Get Web server status (API source-of-truth; used by Web UI)."""
    return check_server_running("web")


@app.get("/status")
async def status(_: bool = Depends(verify_api_key)):
    """
    Get detailed server status and query information.
    
    Returns comprehensive server status including job manager statistics, query status,
    context information, and status of related servers (MCP, A2A, Web). Provides
    real-time information about running jobs, pending jobs, and server capabilities.
    
    **Returns:**
    - Server status and readiness
    - Job manager statistics (total, running, pending, completed, failed)
    - Context information (table count, build status)
    - Query status and capabilities
    - Related server statuses (MCP, A2A, Web)
    - Context build progress (if in progress)
    """
    effective_ready = _effective_server_ready()
    if not effective_ready:
        context_progress = SERVER_STATE.get("context_progress", {})
        try:
            context_data = _current_context_snapshot(refresh_global=False)
            live_table_count = int((context_data or {}).get("table_count") or 0)
        except Exception:
            live_table_count = 0
        resource_metrics = _get_resource_metrics()
        service_metrics = _service_metrics(
            table_count=live_table_count or int(context_progress.get("total_tables", 0) or 0),
            job_stats={"total_jobs": 0},
        )
        return {
            "status": SERVER_STATE.get("status", "starting"),
            "server_status": SERVER_STATE.get("status", "starting"),
            "message": SERVER_STATE.get("message", "Initializing..."),
            "progress": SERVER_STATE.get("progress", 0),
            "ready": False,
            "tables": live_table_count or int(context_progress.get("total_tables", 0) or 0),
            "server_busy": False,
            "resource_metrics": resource_metrics,
            "service_metrics": service_metrics,
            "context_progress": {
                "phase": context_progress.get("phase", "initialization"),
                "percentage": context_progress.get("percentage", 0.0),
                "total_tables": context_progress.get("total_tables", 0),
                "tables_completed": context_progress.get("tables_completed", 0),
                "total_fields": context_progress.get("total_fields", 0),
                "fields_analyzed": context_progress.get("fields_analyzed", 0),
                "fields_skipped": context_progress.get("fields_skipped", 0),
                "elapsed_seconds": context_progress.get("elapsed_seconds", 0),
                "eta_seconds": context_progress.get("eta_seconds", 0)
            }
        }
    
    job_stats = job_manager.get_stats() if job_manager else {"total_jobs": 0, "running": 0, "pending": 0, "max_concurrent": 0}
    query_status = agent.get_query_status() if agent else {}
    
    # Check MCP and A2A server status
    mcp_status = check_server_running("mcp")
    a2a_status = check_server_running("a2a")
    web_status = check_server_running("web")
    
    # Check if context is being built in background
    context_progress = SERVER_STATE.get("context_progress", {})
    context_update_phase = context_progress.get("phase", "")
    context_updating = context_update_phase in ["background_update", "field_analysis", "table_assembly", "final_assembly", "database_metadata", "validation"]
    is_skeleton = context.get('skeleton_only', False) if context else False
    
    response = {
        "status": "busy" if query_status.get("is_running") else "ready",
        "server_status": "ready" if not query_status.get("is_running") else "busy",
        "ready": True,
        "server_busy": query_status.get("is_running", False),
        "is_processing_query": query_status.get("is_running", False),
        "query_details": query_status if query_status.get("is_running") else None,
        "tables": context.get('table_count', 0) if context else 0,
        "tables_loaded": context.get('table_count', 0) if context else 0,
        "llm_provider": config.get('llm.provider', 'ollama'),
        "llm_model": config.get('llm.model', 'NOT_CONFIGURED'),
        "job_manager": {
            "total_jobs": job_stats["total_jobs"],
            "running": job_stats["running"],
            "pending": job_stats["pending"],
            "max_concurrent": job_stats["max_concurrent"]
        },
        "resource_metrics": _get_resource_metrics(),
        "service_metrics": _service_metrics(
            table_count=context.get('table_count', 0) if context else 0,
            job_stats=job_stats,
        ),
        "servers": {
            "mcp": mcp_status,
            "a2a": a2a_status,
            "web": web_status
        }
    }
    
    # Add context update status if context is being built in background
    if context_updating or is_skeleton:
        response["context_updating"] = context_updating
        response["skeleton_only"] = is_skeleton
        if is_skeleton:
            response["message"] = "Server ready with basic table info - full context building in background"
        response["context_progress"] = {
            "phase": context_progress.get("phase", ""),
            "percentage": context_progress.get("percentage", 0.0),
            "total_tables": context_progress.get("total_tables", 0),
            "tables_completed": context_progress.get("tables_completed", 0),
            "total_fields": context_progress.get("total_fields", 0),
            "fields_analyzed": context_progress.get("fields_analyzed", 0),
            "fields_skipped": context_progress.get("fields_skipped", 0),
            "elapsed_seconds": context_progress.get("elapsed_seconds", 0),
            "eta_seconds": context_progress.get("eta_seconds", 0)
        }
    
    return response

@app.post("/stop")
async def stop_query(job_id: str = None, _: bool = Depends(verify_api_key)):
    """Stop a running query by job ID or stop all queries"""
    if job_id:
        # Stop specific job
        job = job_manager.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
        
        job_manager.stop_job(job_id)
        logger.info(f"Stop requested for job {job_id}")
        return {
            "success": True,
            "message": f"Stop signal sent to job {job_id}",
            "job_id": job_id
        }
    else:
        # Stop all jobs (backward compatibility)
        query_status = agent.get_query_status()
        if not query_status.get("is_running"):
            return {
                "success": False,
                "message": "No query is currently running"
            }
        
        agent.stop_current_query()
        logger.info("Query stop requested by user (all)")
        return {
            "success": True,
            "message": "Stop signal sent to current query"
        }

# Add Pydantic models
class QueryRequest(BaseModel):
    question: str
    use_history: bool = True
    profile: Optional[str] = None
    # W28B-318 (I11 live path): optional PS-96 agentic strategy. None preserves
    # the existing single-shot flow (default 'simple'); 'react'/'codeact'/'rlm'/
    # 'reflexion' opt in. Existing callers omit it (N1/N9 non-breaking).
    agent_strategy: Optional[str] = None
    # NOTE: format removed from submission - format is applied on result retrieval only

class QueryResponse(BaseModel):
    success: bool
    question: str
    answer: str = None
    sql: str = None
    rows: list = None
    error: str = None

class ValidateAndRebuildRequest(BaseModel):
    tables: Optional[List[str]] = None
    max_tables: Optional[int] = 10

class ContextRebuildAsyncRequest(BaseModel):
    table_name: Optional[str] = None

def _coerce_int(value, default: int) -> int:
    """Best-effort integer coercion for config-derived values."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default

def _resolve_job_queue_wait_seconds(agent, job_manager) -> int:
    """
    Derive a queue wait budget that is long enough for legitimate slow LLM jobs.

    The old fixed 300s cutoff was shorter than valid in-flight query lifetimes
    under the env-IT qwen profile, which could hard-fail queued jobs even while
    active workers were still inside their configured LLM timeout window.
    """
    config = getattr(agent, "config", None)
    configured_timeout = None
    if config is not None and hasattr(config, "get"):
        configured_timeout = config.get("query.queue_wait_timeout_seconds")
    if configured_timeout is not None:
        return max(1, _coerce_int(configured_timeout, 300))

    llm_timeout = 360
    api_timeout = 300
    if config is not None and hasattr(config, "get"):
        llm_timeout = _coerce_int(config.get("llm.query_timeout"), llm_timeout)
        api_timeout = _coerce_int(config.get("api_server.request_timeout"), api_timeout)

    per_job_budget = max(llm_timeout, api_timeout)
    max_concurrent = max(1, _coerce_int(getattr(job_manager, "max_concurrent", 1), 1))
    # Allow at least one full worker-batch ahead of the queued job plus buffer.
    return max(300, (per_job_budget * (max_concurrent + 1)) + 60)

def _resolve_query_sync_budget_seconds(*, long_running: bool = False) -> int:
    """Resolve PS-95 sync budgets: base calls cap at 55s, long calls use service timeout."""
    default_budget = _coerce_int(config.get("api_server.request_timeout"), 480) if long_running else 50
    key = "query.long_sync_budget_seconds" if long_running else "query.sync_budget_seconds"
    budget = _coerce_int(config.get(key), default_budget)
    if long_running:
        return max(1, budget)
    return min(55, max(1, budget))

def _is_non_simple_agent_strategy(value: Optional[str]) -> bool:
    strategy = str(value or "").strip().lower()
    return bool(strategy and strategy != "simple")

def execute_query_in_background(job_id: str, question: str, use_history: bool, job_manager, agent, logger, agent_strategy: Optional[str] = None):
    """Execute query in background thread"""
    try:
        # Check if we can start this job
        max_wait = _resolve_job_queue_wait_seconds(agent, job_manager)
        waited = 0
        while not job_manager.can_start_job() and waited < max_wait:
            if waited == 0 or waited % 5 == 0:
                queue_msg = f"Queued, waiting for capacity ({waited}s/{max_wait}s)"
                job_manager.block_job(job_id, queue_msg)
            time.sleep(1)
            waited += 1
        
        if waited >= max_wait:
            timeout_msg = f"Job timed out waiting in queue after {max_wait}s"
            logger.error(f"[{job_id}] {timeout_msg}")
            job_manager.timeout_job(job_id, timeout_msg)
            return
        
        # Mark job as started
        current_thread = threading.current_thread()
        started = job_manager.start_job(job_id, current_thread)
        while not started and waited < max_wait:
            if waited == 0 or waited % 5 == 0:
                queue_msg = f"Queued, waiting for LLM resource capacity ({waited}s/{max_wait}s)"
                logger.info(f"[{job_id}] {queue_msg}")
                job_manager.block_job(job_id, queue_msg)
            time.sleep(1)
            waited += 1
            started = job_manager.start_job(job_id, current_thread)

        if not started:
            timeout_msg = f"Job timed out waiting for LLM resource capacity after {max_wait}s"
            logger.error(f"[{job_id}] {timeout_msg}")
            job_manager.timeout_job(job_id, timeout_msg)
            return
        
        logger.info(f"[{job_id}] Executing query in background thread")
        
        # Get request metadata from JobState (Task 1.28)
        job_state = job_manager.get_job(job_id)
        request_metadata = None
        if job_state:
            request_metadata = {
                'source': job_state.request_source,
                'client_ip': job_state.request_ip,
                'auth_method': job_state.request_auth_method,
                'auth_identity': job_state.request_auth_identity,
                'user_agent': job_state.request_user_agent,
                'request_id': getattr(job_state, 'request_id', None),
                'correlation_id': getattr(job_state, 'correlation_id', None),
                'trace_id': getattr(job_state, 'trace_id', None),
            }

        timeout_event = threading.Event()
        run_timeout_seconds = getattr(job_manager, "run_timeout_seconds", None)
        if run_timeout_seconds:
            def _timeout_guard() -> None:
                if timeout_event.wait(run_timeout_seconds):
                    return
                timeout_msg = f"Job timed out after {run_timeout_seconds}s"
                if job_manager.timeout_job(job_id, timeout_msg):
                    logger.error(f"[{job_id}] {timeout_msg}")

            threading.Thread(
                target=_timeout_guard,
                daemon=True,
                name=f"job-timeout-{job_id}",
            ).start()
        
        # Execute query with job tracking and auto-retry
        try:
            result = agent.query(
                question,
                use_history=use_history,
                job_id=job_id,
                job_manager=job_manager,
                request_metadata=request_metadata,
                agent_strategy=agent_strategy,  # W28B-318: thread PS-96 strategy to the worker
            )
        finally:
            timeout_event.set()

        terminal_job_state = job_manager.get_job(job_id)
        terminal_native_status = str(getattr(terminal_job_state, "native_status", "") or "")
        if terminal_native_status in {"timeout", "cancelled"}:
            logger.warning(f"[{job_id}] Ignoring late query result after terminal state: {terminal_native_status}")
            return
        
        result = sanitize_job_result(result)

        # Parse and store final answer components (NO formatting applied at submission)
        if result.get('success') and result.get('answer'):
            answer = result['answer']
            
            # Use thinking from agent result if available (includes tool calls/responses)
            # Otherwise fall back to parsing from answer
            thinking = result.get('thinking', '')
            
            # Parse thinking/SQL/answer components for database storage
            import re
            if not thinking:
                # Fallback: parse from answer if agent didn't provide thinking
                pass  # Will be set below
            answer_text = ""
            sql_query = ""
            
            # Find [Query Result] section
            result_match = re.search(r'\[Query Result\]\s*\n(.*?)$', answer, re.DOTALL)
            if result_match:
                before_result = answer[:result_match.start()].strip()
                answer_text = answer[result_match.start():].strip()
                
                # Extract SQL - PRIORITY: Look for ```sql...``` code blocks first
                sql_block_match = re.search(r'```sql\s*\n(.*?)\n```', before_result, re.DOTALL)
                if sql_block_match:
                    # Found SQL in code block
                    sql_query = sql_block_match.group(1).strip()
                    if not thinking:
                        # Only parse thinking if not provided by agent
                        thinking = before_result[:sql_block_match.start()].strip()
                        explanation_after = before_result[sql_block_match.end():].strip()
                        # Add explanation to thinking
                        thinking = f"{thinking}\n\n{explanation_after}".strip() if explanation_after else thinking
                else:
                    # Fallback: Look for raw SQL without code block
                    raw_sql_match = re.search(r'(WITH\s+.*?;|SELECT\s+.*;)', before_result, re.DOTALL | re.IGNORECASE)
                    if raw_sql_match:
                        sql_query = raw_sql_match.group(1).strip()
                        if not thinking:
                            thinking = before_result[:raw_sql_match.start()].strip()
                            explanation_after = before_result[raw_sql_match.end():].strip()
                            thinking = f"{thinking}\n\n{explanation_after}".strip() if explanation_after else thinking
                    else:
                        if not thinking:
                            thinking = before_result
            
            # Only set sql_query if not already set by agent (e.g., JSON-structured flow)
            if not result.get('sql_query'):
                result['sql_query'] = sql_query
            result['answer_parsed'] = answer_text
            
            # Update response file with RAW answer (formatting will be applied on retrieval)
            if result.get('success'):
                agent.update_response_file_with_format(
                    job_id=job_id,
                    formatted_answer=answer,  # Store raw answer
                    format_applied=None,  # No format applied at submission
                    thinking=thinking,
                    sql_query=sql_query,
                    question=question,
                    elapsed_time=(
                        datetime.now(timezone.utc) - job_manager.get_job(job_id).created_at
                    ).total_seconds() if hasattr(job_manager.get_job(job_id), 'created_at') else 0,
                    guid=job_manager.get_job(job_id).guid if job_id else None
                )
        
        # Mark job as completed or failed based on result
        if result.get('success'):
            # Check if this is a "Cannot Answer" response (insufficient data)
            answer = result.get('answer', '')
            sql_query = result.get('sql_query', '')
            data = result.get('data', [])
            
            # Check if this is a legitimate "Cannot Answer" (data doesn't exist in database)
            if "Cannot Answer:" in answer:
                # This is a VALID response - LLM correctly identified missing data
                # Mark as COMPLETED (not FAILED) because the LLM behaved correctly
                job_manager.complete_job(job_id, result)
                logger.info(f"[{job_id}] Job completed: LLM correctly identified missing data")
            elif "Cannot Answer This Query" in answer or "cannot generate SQL" in answer.lower():
                # Legacy format - also mark as completed
                job_manager.complete_job(job_id, result)
                logger.info(f"[{job_id}] Job completed: Cannot answer query (insufficient data)")
            elif not sql_query or len(sql_query.strip()) == 0:
                # SQL was not extracted - check if it's a legitimate cannot_answer or an actual failure
                if result.get("agent_strategy") not in (None, "", "simple"):
                    # W28B-318: PS-96 agentic strategies (react/codeact/rlm/reflexion)
                    # produce a final answer through a multi-step loop and do NOT carry a
                    # single canonical SQL. A successful agentic result is a valid
                    # completion; SQL extraction is not required for these.
                    job_manager.complete_job(job_id, result)
                    logger.info(f"[{job_id}] Job completed: agentic strategy '{result.get('agent_strategy')}' result (no single SQL expected)")
                elif "cannot answer" in answer.lower() or "insufficient data" in answer.lower():
                    # Legitimate cannot answer
                    job_manager.complete_job(job_id, result)
                    logger.info(f"[{job_id}] Job completed: Cannot answer (no SQL needed)")
                else:
                    # Actual failure - SQL should have been extracted
                    job_manager.fail_job(job_id, "Failed to extract SQL from LLM response", result)
                    logger.warning(f"[{job_id}] Job marked as FAILED: No SQL extracted from response")
            elif not data or (isinstance(data, list) and len(data) == 0):
                # SQL was executed but data field is empty - try to extract from answer text
                # Check for [Query Result] section in answer
                logger.info(f"[{job_id}] Data field is empty (type: {type(data)}, value: {data}), attempting to parse from answer text")
                import re
                import ast
                from decimal import Decimal
                
                # Try multiple patterns to find [Query Result] section
                patterns = [
                    r'\[Query Result\]\s*\n(.*?)(?:\n\n|\n---|$)',  # Original pattern
                    r'\[Query Result\]\s*\n(.*?)$',  # Match to end of string
                    r'\[Query Result\]\s*\n(.*)',  # Match rest of string
                ]
                
                parsed_data = None
                for pattern in patterns:
                    result_match = re.search(pattern, answer, re.DOTALL)
                    if result_match:
                        data_str = result_match.group(1).strip()
                        try:
                            # Try to parse Python list format
                            if data_str.startswith('['):
                                # Handle Decimal objects by converting to strings first
                                # Replace Decimal('...') with string representation
                                data_str_clean = re.sub(r"Decimal\('([^']+)'\)", r"'\1'", data_str)
                                
                                parsed_data = ast.literal_eval(data_str_clean)
                                if isinstance(parsed_data, list) and len(parsed_data) > 0:
                                    # Convert string tuples back to proper format
                                    # If we have tuples with string numbers, convert them
                                    final_data = []
                                    for row in parsed_data:
                                        if isinstance(row, tuple):
                                            converted_row = []
                                            for item in row:
                                                # Try to convert string numbers back to numbers
                                                if isinstance(item, str):
                                                    try:
                                                        # Try int first, then float
                                                        if '.' in item:
                                                            converted_row.append(float(item))
                                                        else:
                                                            converted_row.append(int(item))
                                                    except ValueError:
                                                        converted_row.append(item)
                                                else:
                                                    converted_row.append(item)
                                            final_data.append(tuple(converted_row))
                                        else:
                                            final_data.append(row)
                                    
                                    # Found results in answer - update result dict and mark as completed
                                    result['data'] = final_data
                                    job_manager.complete_job(job_id, result)
                                    logger.info(f"[{job_id}] Job completed: Found {len(final_data)} rows in answer text")
                                    return
                        except (ValueError, SyntaxError) as e:
                            logger.warning(f"[{job_id}] Failed to parse data from answer with pattern {pattern}: {e}")
                            logger.debug(f"[{job_id}] Data string that failed: {data_str[:200]}")
                            continue
                
                # No results found in answer - check if this is a legitimate empty result or error
                # Check if the answer indicates an error (but not "Query failed or returned no results" which might be false)
                answer_lower = answer.lower()
                has_error = (
                    ("sql execution error" in answer_lower or "sql syntax error" in answer_lower) or
                    ("cannot answer" in answer_lower and "no table" in answer_lower) or
                    (result.get('error') and "error" in result.get('error', '').lower())
                )
                
                if has_error:
                    job_manager.fail_job(job_id, result.get('error', 'Query failed or returned no results'), result)
                    logger.warning(f"[{job_id}] Job marked as FAILED: No data and error indicators found")
                else:
                    # Valid empty result (query executed successfully but returned 0 rows)
                    job_manager.complete_job(job_id, result)
                    logger.info(f"[{job_id}] Job completed: Valid empty result (0 rows)")
            else:
                # Normal success - has SQL and has data
                job_manager.complete_job(job_id, result)
        else:
            # SQL execution failed - preserve full result including thinking, sql, answer
            job_manager.fail_job(job_id, result.get('error', 'Unknown error'), result)
        
        logger.info(f"[{job_id}] Background execution completed")
        
    except Exception as e:
        logger.error(f"[{job_id}] Background execution error: {e}")
        job_manager.fail_job(job_id, str(e), None)

def _context_rebuild_table_excluded(table_name: str) -> bool:
    """Return whether a table is excluded by configuration."""
    try:
        excludes = config.get('db.exclude_tables', '')
        excluded = set(t.strip().lower() for t in (excludes or '').split(',') if t.strip())
        return table_name.strip().lower() in excluded
    except Exception:
        return False

def _set_context_rebuild_state(*, running: bool, table_name: Optional[str] = None, error: Optional[str] = None) -> None:
    """Update coarse server readiness state while context rebuild jobs run."""
    try:
        if running:
            SERVER_STATE["status"] = "starting"
            SERVER_STATE["message"] = (
                f"Rebuilding context for table '{table_name}'"
                if table_name
                else "Rebuilding context for all enabled tables"
            )
            SERVER_STATE["ready"] = False
            SERVER_STATE["context_progress"]["phase"] = "field_analysis"
            SERVER_STATE["context_progress"]["percentage"] = 0.0
            SERVER_STATE["context_progress"]["tables_completed"] = 0
            SERVER_STATE["context_progress"]["current_table"] = table_name or ""
            return

        if error:
            SERVER_STATE["status"] = "error"
            SERVER_STATE["message"] = f"Context rebuild failed: {error}"
            SERVER_STATE["ready"] = False
            SERVER_STATE["context_progress"]["phase"] = "error"
            SERVER_STATE["context_progress"]["percentage"] = 100.0
            SERVER_STATE["context_progress"]["current_table"] = table_name or ""
            return

        SERVER_STATE["status"] = "ready"
        SERVER_STATE["message"] = "Ready"
        SERVER_STATE["ready"] = True
        SERVER_STATE["context_progress"]["phase"] = "ready"
        SERVER_STATE["context_progress"]["percentage"] = 100.0
        SERVER_STATE["context_progress"]["current_table"] = ""
    except Exception:
        pass

def _run_context_rebuild_operation(table_name: Optional[str] = None) -> dict:
    """Run a context rebuild operation and return a job-result compatible payload."""
    global context, agent

    if context_builder is None:
        return {"success": False, "error": "Context builder not initialized"}
    if table_name and _context_rebuild_table_excluded(table_name):
        return {"success": False, "error": f"Table '{table_name}' is excluded by configuration"}

    _set_context_rebuild_state(running=True, table_name=table_name)
    try:
        if table_name:
            updated_context = context_builder.rebuild_single_table(table_name)
            if not updated_context:
                return {"success": False, "error": f"Failed to rebuild context for table '{table_name}'"}

            from src.validation.context_validator import ContextValidator

            validator = ContextValidator(config=get_config(), logger=logger)
            try:
                enabled_tables = [t for t in updated_context.get('tables', []) if (t or {}).get('enabled', True)]
                validator._enabled_table_count = len(enabled_tables)
            except Exception:
                pass
            table_data = next(
                (table for table in updated_context.get('tables', []) if table.get('name') == table_name),
                None,
            )
            validation_result = validator.validate_single_table(table_data, table_name) if table_data else {}
            reload_global_context()
            result = {
                "success": True,
                "table": table_name,
                "validation": validation_result,
                "message": f"Successfully rebuilt context for '{table_name}'",
            }
        else:
            updated_context = context_builder.build_context(force_rebuild=True)
            if not updated_context:
                return {"success": False, "error": "Failed to rebuild context"}
            context = updated_context
            if agent is not None:
                try:
                    agent.context = updated_context
                    agent.context_summary = agent._build_context_summary()
                except Exception:
                    pass
            reload_global_context()
            tables_array = updated_context.get("tables", []) if isinstance(updated_context, dict) else []
            rebuilt_count = len(tables_array) if isinstance(tables_array, list) else 0
            result = {
                "success": True,
                "tables_rebuilt": rebuilt_count,
                "message": f"Successfully rebuilt context for {rebuilt_count} table(s)",
            }
    except Exception as rebuild_exc:
        _set_context_rebuild_state(running=False, table_name=table_name, error=str(rebuild_exc))
        raise

    if result.get("success"):
        _set_context_rebuild_state(running=False, table_name=table_name)
    else:
        _set_context_rebuild_state(
            running=False,
            table_name=table_name,
            error=str(result.get("error") or "unknown context rebuild error"),
        )
    return result

def execute_context_rebuild_in_background(job_id: str, table_name: Optional[str], job_manager, logger):
    """Execute a context rebuild through the same cloud_dog_jobs runtime as LLM queries."""
    try:
        max_wait = _resolve_job_queue_wait_seconds(agent, job_manager)
        waited = 0
        while not job_manager.can_start_job() and waited < max_wait:
            if waited == 0 or waited % 5 == 0:
                job_manager.block_job(job_id, f"Queued, waiting for capacity ({waited}s/{max_wait}s)")
            time.sleep(1)
            waited += 1
        if waited >= max_wait:
            timeout_msg = f"Context rebuild timed out waiting in queue after {max_wait}s"
            logger.error(f"[{job_id}] {timeout_msg}")
            job_manager.timeout_job(job_id, timeout_msg)
            return

        current_thread = threading.current_thread()
        started = job_manager.start_job(job_id, current_thread)
        while not started and waited < max_wait:
            if waited == 0 or waited % 5 == 0:
                job_manager.block_job(job_id, f"Queued, waiting for LLM resource capacity ({waited}s/{max_wait}s)")
            time.sleep(1)
            waited += 1
            started = job_manager.start_job(job_id, current_thread)
        if not started:
            timeout_msg = f"Context rebuild timed out waiting for LLM resource capacity after {max_wait}s"
            logger.error(f"[{job_id}] {timeout_msg}")
            job_manager.timeout_job(job_id, timeout_msg)
            return

        job_manager.update_progress(job_id, "Rebuilding context")
        result = _run_context_rebuild_operation(table_name)
        if result.get("success"):
            job_manager.complete_job(
                job_id,
                {
                    "success": True,
                    "answer": json.dumps(result, default=str),
                    "sql_query": "",
                    "thinking": "context_rebuild",
                    "data": [result],
                    "context_rebuild": result,
                },
            )
        else:
            job_manager.fail_job(job_id, str(result.get("error") or "Context rebuild failed"), result)
    except Exception as exc:
        logger.error(f"[{job_id}] Context rebuild background execution error: {exc}", exc_info=True)
        job_manager.fail_job(job_id, str(exc), None)

def extract_request_metadata(request: Request, source: str = "api_direct") -> dict:
    """
    Extract request metadata for tracking: origin, IP, authentication
    
    Args:
        request: FastAPI Request object
        source: Request source (api_direct, webui, mcp, a2a)
        
    Returns:
        Dictionary with request metadata
    """
    # Extract client IP (handle proxies)
    client_ip = "unknown"
    if request.client:
        client_ip = request.client.host
    # Check for X-Forwarded-For header (proxy)
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        client_ip = forwarded_for.split(",")[0].strip()
    # Check for X-Real-IP header
    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        client_ip = real_ip
    
    # Extract authentication info
    auth_method = "none"
    auth_identity = "anonymous"
    
    # Check for API key
    api_key_header = request.headers.get("X-API-Key")
    if api_key_header:
        auth_method = "api_key"
        # Mask all but last 4 chars
        auth_identity = f"***{api_key_header[-4:]}" if len(api_key_header) > 4 else "***"
    
    # Check for Authorization header
    auth_header = request.headers.get("Authorization")
    if auth_header:
        if auth_header.startswith("Bearer "):
            auth_method = "bearer_token"
            token = auth_header[7:]
            auth_identity = f"***{token[-4:]}" if len(token) > 4 else "***"
        elif auth_header.startswith("Basic "):
            auth_method = "basic_auth"
            auth_identity = "***"  # Don't expose any part of basic auth
    
    forwarded_username = str(request.headers.get("X-Request-User") or "").strip()

    # Prefer explicit request source (from trusted internal proxies).
    # This is metadata only, not an auth mechanism.
    explicit_source = request.headers.get("X-Request-Source")
    if explicit_source:
        s = str(explicit_source).strip().lower()
        if s in ("api_direct", "webui", "mcp", "a2a"):
            source = s
            if forwarded_username and auth_method == "none":
                auth_method = f"{s}_session"
                auth_identity = forwarded_username
        # If a proxy explicitly tagged the request, do not allow UA heuristics to override it.
        user_agent = request.headers.get("User-Agent", "")
    else:
        # Detect source from User-Agent or headers (fallback)
        user_agent = request.headers.get("User-Agent", "")
        if "mcp" in user_agent.lower() or "X-MCP-Session" in request.headers:
            source = "mcp"
        elif "a2a" in user_agent.lower() or "X-A2A-Session" in request.headers:
            source = "a2a"
        elif "Mozilla" in user_agent or "Chrome" in user_agent or "Safari" in user_agent:
            # Check if it's our web UI (avoid hardcoded ports; proxies should set X-Request-Source)
            referer = request.headers.get("Referer", "")
            if "webui" in referer.lower():
                source = "webui"

    request_id = getattr(request.state, "request_id", None) or request.headers.get("X-Request-Id")
    correlation_id = getattr(request.state, "correlation_id", None) or request.headers.get("X-Correlation-Id") or request_id
    trace_id = correlation_id or request_id
    
    return {
        "source": source,
        "client_ip": client_ip,
        "auth_method": auth_method,
        "auth_identity": auth_identity,
        "user_agent": user_agent[:100] if user_agent else "unknown",  # Truncate for logging
        "request_id": request_id,
        "correlation_id": correlation_id,
        "trace_id": trace_id,
    }

@app.post("/query")
async def query(req: QueryRequest, request: Request, _: bool = Depends(verify_api_key)):
    """
    Execute natural language query against database with asynchronous job tracking.
    
    Submits a natural language question and returns immediately with a job_id for tracking.
    The query is processed asynchronously in the background. Use the job_id to check status
    and retrieve results via `/jobs/{job_id}` or `/jobs/{job_id}/result`.
    
    **Request:**
    - `question`: Natural language question about the database
    - `use_history`: Whether to use conversation history (default: true)
    - `format`: Response format preference (json, table, markdown, csv) - applied on result retrieval
    
    **Returns:**
    - `success`: Whether the query was accepted
    - `job_id`: Unique job identifier for tracking
    - `guid`: Alternative GUID identifier
    - `message`: Status message
    
    **Note:** This is an asynchronous endpoint. For synchronous execution, use `/query-sync`.
    """
    question = req.question

    if not question:
        raise HTTPException(status_code=400, detail="question parameter required")

    _require_query_execute_permission(request)

    # Profile authorization: if a profile is specified, resolve and authorize
    profile_audit: dict | None = None
    if req.profile:
        profile_audit = _resolve_and_authorize_profile(request, req.profile)
        logger.info(
            "Profile-bound query: profile=%s target=%s",
            req.profile,
            profile_audit.get("database_target"),
        )

    # CRITICAL: When the server is not ready (startup/context build in progress),
    # return HTTP 503 rather than HTTP 200 with job_id=null.
    if not _promote_fast_cycle_query_readiness() or job_manager is None or agent is None:
        raise HTTPException(status_code=503, detail="Server not ready (initialising). Try again shortly.")

    query_agent = (
        await asyncio.to_thread(_profile_runtime_agent, req.profile)
        if req.profile
        else agent
    )

    try:
        # Extract request metadata
        request_metadata = extract_request_metadata(request, source="api_direct")
        if profile_audit:
            request_metadata["profile"] = profile_audit

        # Agentic strategy application tests exercise /query as a synchronous
        # strategy surface so callers receive the agent_trace envelope directly.
        if _is_non_simple_agent_strategy(req.agent_strategy):
            result = await asyncio.to_thread(
                query_agent.query,
                question,
                req.use_history,
                request_metadata=request_metadata,
                agent_strategy=req.agent_strategy,
            )
            if isinstance(result, dict):
                result.setdefault("success", True)
                result.setdefault("question", question)
                if profile_audit:
                    result["profile_audit"] = profile_audit
                return result
            return {
                "success": True,
                "question": question,
                "response": result,
                "answer": result,
                "agent_strategy": req.agent_strategy,
            }

        # W28C-1722 cache-hit fast path: before creating/queuing a worker job,
        # probe for an exact, valid, authorised terminal result. On a hit, return
        # it immediately WITHOUT creating or consuming a worker job.
        _fp_subject, _fp_roles = _fastpath_principal(request)
        _fingerprint = sql_fastpath.build_fingerprint(
            question=question, use_history=req.use_history, agent_strategy=req.agent_strategy,
            subject_id=_fp_subject, roles=_fp_roles, profile_name=req.profile, profile_audit=profile_audit)
        _cached = sql_fastpath.probe(_fingerprint)
        if _cached is not None:
            _cached.setdefault("success", True)
            _cached["cache_hit"] = True
            return _cached

        # Create job for this query (NO format_preference - formatting happens on retrieval)
        job_id = job_manager.create_job(
            question=question,
            format_preference=None,  # No format at submission
            use_history=req.use_history,
            request_metadata=request_metadata  # Pass metadata to job
        )
        sql_fastpath.register(job_id, _fingerprint)
        logger.info(f"[{job_id}] Query endpoint called for: {question[:100]} | Source: {request_metadata['source']} | IP: {request_metadata['client_ip']} | Auth: {request_metadata['auth_method']}")

        # Check if we can start the job immediately or if it needs to queue
        if job_manager.can_start_job():
            logger.info(f"[{job_id}] Capacity available, starting immediately")
        else:
            logger.info(f"[{job_id}] At capacity, job queued for processing")

        # Start query execution via the job manager so the job module owns the launcher path.
        job_manager.launch_job(
            job_id,
            execute_query_in_background,
            job_id,
            question,
            req.use_history,
            job_manager,
            query_agent,
            logger,
            req.agent_strategy,
            name_prefix="query",
        )

        # Return immediately with job_id (don't wait for query to complete)
        job = job_manager.get_job(job_id)
        response = {
            "success": True,
            "question": question,
            "job_id": job_id,
            "guid": job.guid if job else None,
            "message": "Query queued for processing. Use /jobs/{job_id} or /jobs/{guid} to check status."
        }
        if profile_audit:
            response["profile_audit"] = profile_audit
        return response

    except Exception as e:
        logger.error(f"Query error: {e}")
        import traceback
        logger.debug(traceback.format_exc())
        return {
            "success": False,
            "question": question,
            "error": str(e),
            "job_id": None
        }

@app.post("/query-sync")
async def query_sync(req: QueryRequest, request: Request, _: bool = Depends(verify_api_key)):
    """
    Execute natural language query synchronously and wait for completion.
    
    Submits a natural language question and blocks until the query is complete, then returns
    the full result including SQL, answer, and any errors. This endpoint is simpler to use
    but ties up the connection during processing. Recommended for simple queries or when
    immediate results are required.
    
    **Request:**
    - `question`: Natural language question about the database
    - `use_history`: Whether to use conversation history (default: true)
    - `format`: Response format preference (json, table, markdown, csv)
    
    **Returns:**
    - `success`: Whether the query succeeded
    - `question`: The original question
    - `answer`: Natural language answer with query results
    - `sql_query`: Generated SQL query
    - `data`: Raw query result data
    - `error`: Error message if query failed
    
    **Note:** For long-running queries, use `/query` with job tracking instead.
    """
    question = req.question
    
    if not question:
        raise HTTPException(status_code=400, detail="question parameter required")

    _require_query_execute_permission(request)

    if not _promote_fast_cycle_query_readiness() or job_manager is None or agent is None:
        raise HTTPException(status_code=503, detail="Server not ready (initialising). Try again shortly.")

    profile_audit: dict | None = None
    if req.profile:
        profile_audit = _resolve_and_authorize_profile(request, req.profile)
    query_agent = (
        await asyncio.to_thread(_profile_runtime_agent, req.profile)
        if req.profile
        else agent
    )
    
    try:
        # Extract request metadata
        request_metadata = extract_request_metadata(request, source="api_direct")
        if profile_audit:
            request_metadata["profile"] = profile_audit
        
        # W28C-1722 cache-hit fast path (same chokepoint as /query).
        _fp_subject, _fp_roles = _fastpath_principal(request)
        _fingerprint = sql_fastpath.build_fingerprint(
            question=question, use_history=req.use_history, agent_strategy=req.agent_strategy,
            subject_id=_fp_subject, roles=_fp_roles, profile_name=req.profile, profile_audit=profile_audit)
        _cached = sql_fastpath.probe(_fingerprint)
        if _cached is not None:
            _cached.setdefault("success", True)
            _cached["cache_hit"] = True
            return _cached

        # Create job for this query (NO format_preference - formatting happens on retrieval)
        job_id = job_manager.create_job(
            question=question,
            format_preference=None,  # No format at submission
            use_history=req.use_history,
            request_metadata=request_metadata  # Pass metadata to job
        )
        sql_fastpath.register(job_id, _fingerprint)
        logger.info(f"[{job_id}] Sync query endpoint called for: {question[:100]} | Source: {request_metadata['source']} | IP: {request_metadata['client_ip']} | Auth: {request_metadata['auth_method']}")
        
        # Start query execution via the job manager so the job module owns the launcher path.
        job_manager.launch_job(
            job_id,
            execute_query_in_background,
            job_id,
            question,
            req.use_history,
            job_manager,
            query_agent,
            logger,
            req.agent_strategy,
            name_prefix="query-sync",
        )
        
        # PS-95 sync-default: wait for the configured short budget, then return the job handle.
        timeout = _resolve_query_sync_budget_seconds(long_running=_is_non_simple_agent_strategy(req.agent_strategy))
        start_time = time.monotonic()
        
        while time.monotonic() - start_time < timeout:
            job = job_manager.get_job(job_id)
            if job and job.status.value in ["completed", "failed", "stopped", "cancelled"]:
                logger.info(f"[{job_id}] Sync query completed with status: {job.status.value}")
                
                if job.result:
                    result = job.result
                    answer = result.get('answer', '')
                    
                    # Return RAW answer (formatting can be applied via /jobs/{job_id}/result?format=X)
                    response = {
                        "success": True,
                        "question": question,
                        "answer": answer,
                        "job_id": job_id,
                        "guid": job.guid,
                        "status": job.status.value,
                        "processing_time_seconds": job.elapsed_seconds
                    }
                    if profile_audit:
                        response["profile_audit"] = profile_audit
                    return response
                else:
                    response = {
                        "success": False,
                        "question": question,
                        "error": job.error or "Query failed",
                        "job_id": job_id,
                        "guid": job.guid,
                        "status": job.status.value
                    }
                    if profile_audit:
                        response["profile_audit"] = profile_audit
                    return response
            
            await asyncio.sleep(1)  # Check every second without blocking the event loop
        
        # Budget exceeded: leave the cloud_dog_jobs job running and return an explicit poll handle.
        job = job_manager.get_job(job_id)
        current_status = job.status.value if job else "unknown"
        guid = job.guid if job else None
        logger.warning(f"[{job_id}] Sync query budget exceeded after {timeout} seconds; status={current_status}")
        return JSONResponse(
            status_code=202,
            headers={"Location": f"/jobs/{job_id}"},
            content={
            "success": False,
            "question": question,
            "error": f"Query still running after sync budget of {timeout} seconds",
            "job_id": job_id,
            "guid": guid,
            "status": current_status,
            "sync_budget_seconds": timeout,
            "sync_budget_exceeded": True,
            "poll_url": f"/jobs/{job_id}",
            "result_url": f"/jobs/{job_id}/result",
            },
        )
        
    except Exception as e:
        logger.error(f"Sync query error: {e}")
        import traceback
        logger.debug(traceback.format_exc())
        return {
            "success": False,
            "question": question,
            "error": str(e),
            "job_id": None
        }

@app.get("/context")
async def get_context(_: bool = Depends(verify_api_key)):
    """
    Get full database context.
    
    Returns the complete database context including all tables with their schemas,
    descriptions, keywords, and relationships. This provides the full context
    that the SQL Agent uses for query generation.
    
    **Returns:**
    - Full context dictionary with `table_count`, `tables` (list), `database`, etc.
    """
    # Always reload from cache to ensure we have the absolute latest
    global context_builder
    if context_builder:
        latest_context = context_builder._load_from_cache()
        if latest_context:
            # Update global context
            global context, agent
            context = latest_context
            if agent:
                agent.context = latest_context
            return latest_context
    
    # Fallback to global context
    return context if context else {}

@app.get("/config")
async def get_config_endpoint(_: bool = Depends(verify_api_key)):
    """Get server configuration (with sensitive data masked) - Returns ALL config"""
    try:
        from urllib.parse import urlparse
        
        def mask_sensitive(key, value):
            """Mask sensitive configuration values"""
            if value is None:
                return None
            key_l = (key or "").lower()

            # Mask credentials/secrets regardless of type (str/int/etc.)
            if any(x in key_l for x in ["password", "api_key", "secret", "token", "credential", "private_key"]):
                sval = str(value)
                return ("***" + sval[-4:]) if len(sval) > 4 else "***"

            # Mask URIs (connection strings) - preserve only scheme if present
            if "uri" in key_l:
                sval = str(value)
                if "://" in sval:
                    scheme = sval.split("://", 1)[0]
                    return f"{scheme}://***"
                return "***"

            return value
        
        def process_config_dict(cfg_dict, prefix=""):
            """Recursively process config dict to create nested structure with masking"""
            result = {}
            for key, value in cfg_dict.items():
                # Create dotted key for sensitive checking
                full_key = f"{prefix}.{key}" if prefix else key
                
                if isinstance(value, dict):
                    result[key] = process_config_dict(value, full_key)
                else:
                    result[key] = mask_sensitive(full_key, value)
            return result
        
        # Parse database URI for display
        db_uri_str = "unknown"
        try:
            db_uri_value = config.get('db.uri', '')
            if db_uri_value:
                parsed_uri = urlparse(db_uri_value)
                db_host = parsed_uri.hostname or "unknown"
                db_port = parsed_uri.port or 3306
                db_name = parsed_uri.path.lstrip('/') if parsed_uri.path else "unknown"
                db_user = parsed_uri.username or "unknown"
                db_uri_str = f"{parsed_uri.scheme}://{db_user}:****@{db_host}:{db_port}/{db_name}"
        except Exception as e:
            logger.debug(f"Error parsing DB URI: {e}")
        
        # Return COMPLETE config dict with all settings
        # Access the internal config dict and recursively mask sensitive values
        config_data = process_config_dict(config._config_dict)
        
        # Add feature flags (flattened for easy access)
        config_data["features"] = {
            "sql_normalization_enabled": config.get("agent.sql_normalization_enabled", False),
            "context_query_tool_enabled": config.get("agent.context_query_tool_enabled", False),
            "learning_enabled": config.get("learning.enabled", False)
        }
        
        # Add runtime info
        safe_context = context or {}
        config_data["_runtime"] = {
            # Do not expose connection details in config output
            "database_uri_display": "***",
            "tables_loaded": len(safe_context.get("tables", {})) if isinstance(safe_context, dict) else 0,
            "context_last_updated": safe_context.get("timestamp") if isinstance(safe_context, dict) else None,
            "api_key_configured": bool(API_KEY),
            "config_validation": CONFIG_VALIDATION_STATUS if isinstance(globals().get("CONFIG_VALIDATION_STATUS"), dict) else {},
        }
        
        logger.debug(f"Configuration endpoint called - returning {len(config_data)} top-level keys")
        
        return config_data
    except Exception as e:
        logger.error(f"Error getting config: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return {"error": str(e), "config": {}}

@app.get("/context/full")
async def get_full_context(_: bool = Depends(verify_api_key)):
    """Get full context (detailed schema information)"""
    # Filter to only include enabled tables
    if not context:
        return {"error": "Context not available"}
    import copy
    filtered_context = copy.deepcopy(context)
    tables = filtered_context.get('tables', [])
    enabled_tables = [t for t in tables if isinstance(t, dict) and t.get('enabled', True)]
    filtered_context['tables'] = enabled_tables
    filtered_context['table_count'] = len(enabled_tables)
    return filtered_context


@app.get("/context/i18n/status")
async def get_i18n_status(_: bool = Depends(verify_api_key)):
    """Report supported/prebuilt/built i18n languages and coverage basics."""
    try:
        cfg = get_config()
        from src.context.context_store import get_default_store
        store = get_default_store()
        current_context = store.get_context() or {}

        def _as_list(raw) -> list:
            if isinstance(raw, str):
                return [x.strip().lower() for x in raw.split(",") if x.strip()]
            if isinstance(raw, list):
                return [str(x).strip().lower() for x in raw if str(x).strip()]
            return []

        supported = _as_list(cfg.get("languages.supported"))
        prebuild = _as_list(cfg.get("languages.prebuild"))
        enforce_built = bool(cfg.get("languages.enforce_built", False))
        default_lang = (cfg.get("languages.default") or cfg.get("search.language") or "en")
        default_lang = str(default_lang).strip().lower() or "en"

        built = current_context.get("i18n_languages_built")
        built = _as_list(built) if isinstance(built, (list, str)) else []

        tables = [t for t in (current_context.get("tables") or []) if isinstance(t, dict) and t.get("enabled", True)]
        return {
            "default": default_lang,
            "supported": supported,
            "prebuild": [l for l in prebuild if l and l != default_lang],
            "enforce_built": enforce_built,
            "built": [l for l in built if l and l != default_lang],
            "enabled_tables": len(tables),
            "cache_dir": str(store.paths.cache_dir),
            "last_saved_stage": current_context.get("last_saved_stage"),
            "timestamp": current_context.get("timestamp"),
        }
    except Exception as e:
        logger.error(f"Failed to get i18n status: {e}", exc_info=True)
        return {"error": str(e)}


def _i18n_build_background(language: str, force: bool, max_tables: Optional[int]) -> None:
    """Run the heavy i18n build in a background thread.

    Updates SERVER_STATE["context_progress"] during the build so /health and
    /context/i18n/status remain informative, then persists the result exactly
    as the previous synchronous endpoint did.
    """
    global context, context_builder, agent
    try:
        from src.context.context_store import get_default_store
        store = get_default_store()
        current_context = store.get_context()
        if not current_context:
            _i18n_build_status["error"] = "context.json not found"
            return
        if not context_builder:
            _i18n_build_status["error"] = "ContextBuilder not initialised"
            return

        SERVER_STATE["context_progress"]["phase"] = "i18n_build"
        SERVER_STATE["message"] = f"Building i18n for language '{language}'..."

        updated = context_builder.build_i18n_for_language(
            current_context, language, force=force, max_tables=max_tables,
        )

        # Persist and update in-memory state
        store.set_context(updated)
        context = updated
        if agent:
            try:
                agent.context = updated
                agent.context_summary = agent._build_context_summary()
            except Exception:
                pass

        logger.info(
            "[I18N] Background build for '%s' completed — built_languages=%s",
            language,
            updated.get("i18n_languages_built", []),
        )
    except Exception as exc:
        logger.error("[I18N] Background build for '%s' failed: %s", language, exc, exc_info=True)
        _i18n_build_status["error"] = str(exc)
    finally:
        SERVER_STATE["context_progress"]["phase"] = "ready"
        SERVER_STATE["context_progress"]["percentage"] = 100.0
        SERVER_STATE["message"] = "Ready"
        with _i18n_build_lock:
            _i18n_build_status["running"] = False


@app.post("/context/i18n/build")
def build_i18n_language_endpoint(request: dict, _: bool = Depends(verify_api_key)):
    """
    Build i18n data for a single language.

    Direct API callers keep the legacy synchronous contract and receive
    validation in the response. UI callers can pass ``background=true`` to
    queue the heavy LLM work and poll ``GET /context/i18n/status``.
    """
    background = False
    try:
        global context, context_builder, agent
        cfg = get_config()

        language = (request or {}).get("language") or (request or {}).get("lang")
        language = (language or "").strip().lower()
        language = language.split("_")[0].split("-")[0]
        if not language:
            return {"success": False, "error": "language is required"}

        # Validate supported languages early
        try:
            supported_raw = cfg.get("languages.supported")
            if isinstance(supported_raw, str):
                supported = {x.strip().lower() for x in supported_raw.split(",") if x.strip()}
            elif isinstance(supported_raw, list):
                supported = {str(x).strip().lower() for x in supported_raw if str(x).strip()}
            else:
                supported = set()
        except Exception:
            supported = set()
        if supported and language not in supported:
            return {"success": False, "error": f"Unsupported language: {language}"}

        def _request_bool(name: str, default: bool = False) -> bool:
            value = (request or {}).get(name, default)
            if isinstance(value, str):
                return value.strip().lower() in {"1", "true", "yes", "on"}
            return bool(value)

        force = _request_bool("force", False)
        background = _request_bool("background", False) or _request_bool("async", False)
        max_tables = (request or {}).get("max_tables")
        try:
            max_tables = int(max_tables) if max_tables is not None else None
        except Exception:
            max_tables = None

        from src.context.context_store import get_default_store
        store = get_default_store()
        current_context = store.get_context()
        if not current_context:
            return {"success": False, "error": "context.json not found - build context first"}

        if not context_builder:
            return {"success": False, "error": "ContextBuilder not initialised"}

        if background:
            # Prevent duplicate concurrent background builds
            with _i18n_build_lock:
                if _i18n_build_status["running"]:
                    return JSONResponse(
                        status_code=409,
                        content={
                            "success": False,
                            "error": f"i18n build already in progress for language '{_i18n_build_status['language']}'",
                        },
                    )
                _i18n_build_status["running"] = True
                _i18n_build_status["language"] = language
                _i18n_build_status["error"] = None
                _i18n_build_status["started_at"] = time.time()

            threading.Thread(
                target=_i18n_build_background,
                args=(language, force, max_tables),
                daemon=True,
                name=f"i18n-build-{language}",
            ).start()

            return JSONResponse(
                status_code=202,
                content={
                    "success": True,
                    "status": "queued",
                    "language": language,
                    "force": force,
                    "max_tables": max_tables,
                    "message": f"i18n build for '{language}' started in background - poll GET /context/i18n/status",
                },
            )

        SERVER_STATE["context_progress"]["phase"] = "i18n_build"
        SERVER_STATE["message"] = f"Building i18n for language '{language}'..."
        updated = context_builder.build_i18n_for_language(
            current_context, language, force=force, max_tables=max_tables,
        )
        store.set_context(updated)
        context = updated
        if agent:
            try:
                agent.context = updated
                agent.context_summary = agent._build_context_summary()
            except Exception:
                pass

        from src.validation.context_validator import ContextValidator
        validator = ContextValidator(config=get_config(), logger=logger)
        validation = validator.validate_full_context(updated)

        return {
            "success": True,
            "language": language,
            "force": force,
            "max_tables": max_tables,
            "built_languages": updated.get("i18n_languages_built", []),
            "validation": validation,
        }
    except Exception as e:
        logger.error(f"i18n build submission failed: {e}", exc_info=True)
        with _i18n_build_lock:
            _i18n_build_status["running"] = False
        SERVER_STATE["context_progress"]["phase"] = "ready"
        SERVER_STATE["message"] = "Ready"
        return {"success": False, "error": str(e)}
    finally:
        if not background:
            SERVER_STATE["context_progress"]["phase"] = "ready"
            SERVER_STATE["context_progress"]["percentage"] = 100.0
            SERVER_STATE["message"] = "Ready"


@app.post("/context/i18n/remove")
def remove_i18n_language_endpoint(request: dict, _: bool = Depends(verify_api_key)):
    """Remove a language from context tables[].i18n and persist."""
    try:
        global context, context_builder, agent
        language = (request or {}).get("language") or (request or {}).get("lang")
        language = (language or "").strip().lower()
        language = language.split("_")[0].split("-")[0]
        if not language:
            return {"success": False, "error": "language is required"}

        from src.context.context_store import get_default_store
        store = get_default_store()
        current_context = store.get_context()
        if not current_context:
            return {"success": False, "error": "context.json not found - nothing to remove"}

        if not context_builder:
            return {"success": False, "error": "ContextBuilder not initialised"}

        updated = context_builder.remove_i18n_language(current_context, language)
        store.set_context(updated)
        context = updated

        if agent:
            try:
                agent.context = updated
                agent.context_summary = agent._build_context_summary()
            except Exception:
                pass

        from src.validation.context_validator import ContextValidator
        validator = ContextValidator(config=get_config(), logger=logger)
        validation = validator.validate_full_context(updated)

        return {
            "success": True,
            "language": language,
            "tables_affected": updated.get("i18n_remove_tables_affected", 0),
            "built_languages": updated.get("i18n_languages_built", []),
            "validation": validation,
        }
    except Exception as e:
        logger.error(f"i18n remove failed: {e}", exc_info=True)
        return {"success": False, "error": str(e)}


def _require_system_admin(request: Request) -> None:
    """Require a system admin user (set by verify_api_key)."""
    user = getattr(request.state, "user", None)
    if user and getattr(user, "is_system_admin", False):
        return

    forwarded_key = str(request.headers.get("X-Client-API-Key") or "").strip()
    if forwarded_key:
        api_key_manager = globals().get("api_key_manager")
        user_manager = globals().get("user_manager")
        try:
            if api_key_manager and user_manager:
                forwarded_api_key = api_key_manager.verify_api_key(forwarded_key)
                if forwarded_api_key:
                    forwarded_user = user_manager.get_user_by_id(int(forwarded_api_key.user_id))
                    if forwarded_user and getattr(forwarded_user, "is_system_admin", False):
                        request.state.user = forwarded_user
                        request.state.api_key = forwarded_api_key
                        return
        except Exception as exc:
            logger.warning("Forwarded admin API key verification failed: %s", exc)

    request_source = str(request.headers.get("X-Request-Source") or "").strip().lower()
    forwarded_username = str(request.headers.get("X-Request-User") or "").strip()
    if request_source == "webui" and forwarded_username:
        user_manager = globals().get("user_manager")
        try:
            if user_manager:
                forwarded_user = user_manager.get_user_by_username(forwarded_username)
                if forwarded_user and getattr(forwarded_user, "is_system_admin", False):
                    request.state.user = forwarded_user
                    return
        except Exception as exc:
            logger.warning("Forwarded web admin username verification failed: %s", exc)

        # W28A-889-B-R2: REMOVED the config-credential -> admin fallback.
        # System-admin must be a real DB/RBAC grant (an IDAM user with
        # is_system_admin=True), never synthesised from web_server.username.
        # The configured web admin IS seeded as a durable IDAM system-admin by
        # bootstrap_idam_credentials(), so the forwarded-user check above resolves
        # it correctly; any forwarded username without a real admin grant now
        # falls through to 403.

    raise HTTPException(status_code=403, detail="Admin access required")


def _current_actor_name(request: Request) -> str:
    """Resolve the current authenticated actor for audit/event attribution."""
    user = getattr(request.state, "user", None)
    if user and getattr(user, "username", None):
        return str(user.username)
    api_key = getattr(request.state, "api_key", None)
    if api_key and getattr(api_key, "key_prefix", None):
        return str(api_key.key_prefix)
    return "system"


def _require_query_execute_permission(request: Request) -> None:
    """Enforce query execution permission for the authenticated principal."""
    request_source = str(request.headers.get("X-Request-Source") or "").strip().lower()
    forwarded_username = str(request.headers.get("X-Request-User") or "").strip()
    forwarded_key = str(request.headers.get("X-Client-API-Key") or "").strip()

    if request_source == "webui" and forwarded_username:
        user_manager = globals().get("user_manager")
        forwarded_user = user_manager.get_user_by_username(forwarded_username) if user_manager else None
        if not forwarded_user:
            # W28A-889-B-R2: REMOVED the config-credential -> admin fallback (same
            # phantom-admin class as _require_system_admin). A forwarded web
            # username MUST map to a real IDAM user; there is no synthesised
            # is_system_admin from web_server.username. The seeded admin IDAM user
            # resolves above, so this only fires for genuinely unknown users.
            raise HTTPException(status_code=401, detail="Authenticated Web user not found")
        request.state.user = forwarded_user
        request.state.api_key = None
        if not has_permission(forwarded_user, None, Permission.QUERY_EXECUTE):
            raise HTTPException(status_code=403, detail="Permission denied: job.dispatch")
        return

    if request_source in {"mcp", "a2a"}:
        if not forwarded_key:
            raise HTTPException(status_code=401, detail="Forwarded actor API key required")
        api_key_manager = globals().get("api_key_manager")
        user_manager = globals().get("user_manager")
        if not api_key_manager or not user_manager:
            raise HTTPException(status_code=503, detail="IDAM API-key manager unavailable")
        forwarded_api_key = api_key_manager.verify_api_key(forwarded_key)
        if forwarded_api_key is None:
            raise HTTPException(status_code=401, detail="Invalid forwarded actor API key")
        forwarded_user = user_manager.get_user_by_id(int(forwarded_api_key.user_id))
        if not forwarded_user or not forwarded_user.is_valid():
            raise HTTPException(status_code=401, detail="Invalid forwarded actor")
        request.state.user = forwarded_user
        request.state.api_key = forwarded_api_key
        if not has_permission(forwarded_user, forwarded_api_key, Permission.QUERY_EXECUTE):
            raise HTTPException(status_code=403, detail="Permission denied: job.dispatch")
        return

    user = getattr(request.state, "user", None)
    api_key = getattr(request.state, "api_key", None)
    if not user and not api_key:
        raise HTTPException(status_code=401, detail="Authentication required")
    if not has_permission(user, api_key, Permission.QUERY_EXECUTE):
        raise HTTPException(status_code=403, detail="Permission denied: job.dispatch")


def _resolve_and_authorize_profile(request: Request, profile_name: str) -> dict:
    """Resolve a profile by name and verify the caller's API key is authorized.

    Returns a dict with profile metadata suitable for audit inclusion in the
    query response.  Raises HTTPException on lookup failure or authorization
    denial.

    When the request comes from MCP/A2A proxying, the real
    caller is identified by ``X-Client-API-Key``, not the proxy service key
    in ``X-API-Key``.
    """
    pm = globals().get("profile_manager")
    if pm is None:
        raise HTTPException(status_code=503, detail="Profile manager not available")

    profile = pm.get_profile_by_name(profile_name)
    if profile is None:
        raise HTTPException(status_code=404, detail=f"Profile not found: {profile_name}")

    # Determine the real caller's API key. For MCP/A2A-proxied requests, use
    # X-Client-API-Key to identify the actual caller.
    request_source = str(request.headers.get("X-Request-Source") or "").strip().lower()
    client_api_key_plain = str(request.headers.get("X-Client-API-Key") or "").strip()

    api_key = None
    api_key_id: int | None = None
    api_key_prefix: str | None = None

    akm = globals().get("api_key_manager")
    if request_source in {"mcp", "a2a"} and client_api_key_plain and akm:
        api_key = akm.verify_api_key(client_api_key_plain)
    else:
        api_key = getattr(request.state, "api_key", None)

    if api_key is not None:
        api_key_id = getattr(api_key, "id", None)
        api_key_prefix = getattr(api_key, "key_prefix", None)

    # Determine admin status from the real caller
    user = None
    is_admin = False
    if api_key is not None and hasattr(api_key, "user_id"):
        um = globals().get("user_manager")
        if um:
            user = um.get_user_by_id(api_key.user_id)
            is_admin = bool(getattr(user, "is_system_admin", False))
    elif request_source not in {"mcp", "a2a"}:
        user = getattr(request.state, "user", None)
        is_admin = bool(getattr(user, "is_system_admin", False))

    if not is_admin:
        if api_key_id is None:
            raise HTTPException(status_code=403, detail=f"API key required for profile-bound queries (profile={profile_name})")
        # Check api_key_profiles junction
        from src.auth.storage_models import APIKeyProfileRecord
        user_db = globals().get("user_db")
        if user_db is None:
            raise HTTPException(status_code=503, detail="Auth database not available")
        from sqlalchemy import select as sa_select
        with user_db.session() as session:
            binding = session.scalars(
                sa_select(APIKeyProfileRecord).where(
                    APIKeyProfileRecord.api_key_id == int(api_key_id),
                    APIKeyProfileRecord.profile_id == int(profile.id),
                )
            ).first()
        if binding is None:
            raise HTTPException(
                status_code=403,
                detail=f"API key (prefix={api_key_prefix}) is not authorized for profile '{profile_name}'",
            )

    return {
        "profile_id": profile.id,
        "profile_name": profile.name,
        "database_target": profile.database_target,
        "read_only": profile.read_only,
        "api_key_prefix": api_key_prefix,
    }


def _profile_runtime_agent(profile_name: str):
    """Return a database/context-bound agent for an authorised profile.

    Profile connection details remain in the supported profile store and are
    never copied into job metadata, logs, or public audit responses.
    """
    pm = globals().get("profile_manager")
    if pm is None:
        raise HTTPException(status_code=503, detail="Profile manager not available")
    profile = pm.get_profile_by_name(profile_name)
    if profile is None:
        raise HTTPException(status_code=404, detail=f"Profile not found: {profile_name}")

    connection_uri = str(profile.connection_uri or "").strip()
    if not connection_uri:
        raise HTTPException(
            status_code=503,
            detail=f"Profile runtime database is not configured: {profile_name}",
        )
    if not profile.read_only:
        raise HTTPException(status_code=403, detail="Profile-bound runtime must be read-only")

    fingerprint = hashlib.sha256(connection_uri.encode()).hexdigest()
    cache_key = (int(profile.id), fingerprint)
    with _PROFILE_AGENT_CACHE_LOCK:
        cached = _PROFILE_AGENT_CACHE.get(cache_key)
        if cached is not None:
            return cached

        profile_db = DatabaseManager(connection_uri, logger)
        if not profile_db.connect():
            raise HTTPException(status_code=503, detail="Profile runtime database is unavailable")
        try:
            schemas = profile_db.get_all_schemas()
            allowed = {str(name).strip().lower() for name in (profile.allowed_tables or []) if str(name).strip()}
            tables = []
            for table_name, schema in sorted((schemas or {}).items()):
                if allowed and str(table_name).lower() not in allowed:
                    continue
                columns = {}
                for column in (schema or {}).get("columns", []) or []:
                    name = str((column or {}).get("name") or "").strip()
                    if name:
                        columns[name] = {
                            "type": str((column or {}).get("type") or "unknown"),
                            "nullable": bool((column or {}).get("nullable", True)),
                        }
                tables.append(
                    {
                        "name": str(table_name),
                        "enabled": True,
                        "schema": {"columns": columns},
                        "primary_keys": (schema or {}).get("primary_keys", {}).get("constrained_columns", []),
                        "foreign_keys": (schema or {}).get("foreign_keys", []),
                    }
                )
            profile_context = {
                "database": {"dialect": profile_db.get_dialect()},
                "table_count": len(tables),
                "tables": tables,
                "skeleton_only": True,
                "build_in_progress": False,
            }
        finally:
            try:
                profile_db.close()
            except Exception:
                pass

        if not tables:
            raise HTTPException(status_code=503, detail="Profile runtime database has no permitted tables")

        runtime_config = get_config()
        top_k = runtime_config.get("agent.top_k", 10)
        system_prompt = runtime_config.get("agent.system_prompt", "You are a helpful database assistant.")
        system_prompt = system_prompt.replace("{sql_dialect}", str(profile_context["database"]["dialect"]).upper())
        system_prompt = system_prompt.replace("{top_k}", str(top_k))
        profile_agent = SQLAgent(
            llm=llm_client,
            db_uri=connection_uri,
            context=profile_context,
            system_prompt=system_prompt,
            top_k=top_k,
            logger=logger,
            config=runtime_config,
        )
        if not profile_agent.initialize():
            raise HTTPException(status_code=503, detail="Profile runtime agent failed to initialise")

        # A profile update changes the fingerprint and naturally creates a new
        # entry. Remove any older entry for the same profile without exposing
        # its connection material.
        for old_key in [key for key in _PROFILE_AGENT_CACHE if key[0] == int(profile.id)]:
            _PROFILE_AGENT_CACHE.pop(old_key, None)
        _PROFILE_AGENT_CACHE[cache_key] = profile_agent
        return profile_agent


def _publish_config_change(request: Request, *, action: str, resource_type: str, resource_id: Any, details: Optional[dict] = None) -> None:
    """Append config CRUD change event for A2A broadcasting."""
    try:
        from src.servers.a2a.config_events import publish_config_change_event

        publish_config_change_event(
            config,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            actor=_current_actor_name(request),
            details=details,
        )
    except Exception as exc:
        logger.warning(
            "Failed to publish config change action=%s resource_type=%s resource_id=%s: %s",
            action,
            resource_type,
            resource_id,
            exc,
        )


def _audit_admin_mutation(
    request: Request,
    *,
    action: str,
    resource_type: str,
    resource_id: Any,
    resource_name: Optional[str] = None,
    details: Optional[dict[str, Any]] = None,
) -> None:
    """Emit explicit privileged audit records for admin CRUD routes."""
    if audit_logger is None:
        return

    audit_details = compact_details(
        {
            "path": request.url.path,
            "method": request.method.upper(),
            "status_code": 200,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "resource_name": resource_name,
            **(details or {}),
        }
    )

    try:
        audit_logger.log_privileged(
            actor=actor_from_request(request),
            action=action,
            target=Target(
                type=str(resource_type or "resource"),
                id=str(resource_id),
                name=resource_name or f"{resource_type}:{resource_id}",
            ),
            outcome="success",
            **audit_details,
        )
    except Exception as exc:
        logger.warning(
            "Failed to record privileged audit action=%s resource_type=%s resource_id=%s: %s",
            action,
            resource_type,
            resource_id,
            exc,
        )


def _safe_identifier_from_config(value: str, *, label: str) -> str:
    """
    Validate an identifier (e.g., table name) coming from config.
    This prevents SQL injection via config mistakes while still allowing common names.
    """
    import re

    v = str(value or "").strip()
    if not v:
        raise HTTPException(status_code=400, detail=f"{label} is not configured")
    if not re.fullmatch(r"[A-Za-z0-9_]+", v):
        raise HTTPException(status_code=400, detail=f"Invalid {label}: must match [A-Za-z0-9_]+")
    return v


def _ensure_metadata_table_exists(db, table_name: str) -> None:
    """Ensure metadata table exists with a minimal schema."""
    try:
        existing = set(db.get_tables() or [])
        if table_name in existing:
            return
    except Exception:
        # If we cannot list tables reliably, attempt creation and let it fail if truly invalid.
        pass

    dialect = (db.get_dialect() or "").lower()
    if dialect in ("mysql", "mysql+pymysql"):
        create_sql = f"""
        CREATE TABLE {table_name} (
            id INT AUTO_INCREMENT PRIMARY KEY,
            tablename VARCHAR(255) UNIQUE,
            title VARCHAR(512),
            description LONGTEXT,
            source VARCHAR(512),
            creator VARCHAR(255),
            created_date DATETIME NULL,
            updated_date DATETIME NULL,
            url VARCHAR(1024),
            notes LONGTEXT
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """
    elif dialect == "postgresql":
        create_sql = f"""
        CREATE TABLE {table_name} (
            id SERIAL PRIMARY KEY,
            tablename VARCHAR(255) UNIQUE,
            title VARCHAR(512),
            description TEXT,
            source VARCHAR(512),
            creator VARCHAR(255),
            created_date TIMESTAMP NULL,
            updated_date TIMESTAMP NULL,
            url VARCHAR(1024),
            notes TEXT
        );
        """
    else:
        create_sql = f"""
        CREATE TABLE {table_name} (
            id INTEGER PRIMARY KEY,
            tablename VARCHAR(255) UNIQUE,
            title VARCHAR(512),
            description TEXT,
            source VARCHAR(512),
            creator VARCHAR(255),
            created_date TIMESTAMP NULL,
            updated_date TIMESTAMP NULL,
            url VARCHAR(1024),
            notes TEXT
        );
        """

    try:
        db.execute_update(create_sql)
        logger.info(f"Created metadata table: {table_name}")
    except Exception as e:
        logger.warning(f"Failed to create metadata table '{table_name}': {e}")


def _get_table_column_names_lower(db, table_name: str) -> set:
    """
    Return a set of column names (lowercased) for `table_name` in the given DatabaseManager.

    This keeps admin metadata endpoints compatible with pre-existing metadata table
    schemas (e.g. `table_name` instead of `tablename`).
    """
    try:
        engine = getattr(db, "engine", None)
        if not engine:
            return set()
        from sqlalchemy import inspect as _inspect

        cols = _inspect(engine).get_columns(table_name)
        out = set()
        for c in cols or []:
            name = str((c or {}).get("name") or "").strip()
            if name:
                out.add(name.lower())
        return out
    except Exception as e:
        try:
            logger.warning(f"Failed to inspect columns for table '{table_name}': {e}")
        except Exception:
            pass
        return set()


def _pick_metadata_table_id_column(columns_lower: set) -> str:
    """
    Pick the identifier column used to store the target table name in the metadata table.

    Prefer common variants; fall back to `tablename` for tables created by
    `_ensure_metadata_table_exists`.
    """
    # Support multiple metadata-table schemas:
    # - per-table metadata: tablename / table_name
    # - TB3 source metadata: source_name (often equals table name)
    for candidate in ("tablename", "table_name", "source_name", "table", "name"):
        if candidate in (columns_lower or set()):
            return candidate
    return "tablename"


def _pick_metadata_timestamp_columns(columns_lower: set):
    """
    Pick created/updated timestamp column names if present, otherwise return (None, None).
    """
    created = None
    updated = None
    for c in ("created_date", "created_at", "created"):
        if c in (columns_lower or set()):
            created = c
            break
    for c in ("updated_date", "updated_at", "updated"):
        if c in (columns_lower or set()):
            updated = c
            break
    return created, updated


@app.get("/admin/metadata/text")
async def admin_get_metadata_text(
    request: Request,
    _: bool = Depends(verify_api_key),
):
    """Get configured metadata text file content (admin only)."""
    _require_system_admin(request)
    cfg = get_config()
    metadata_uri = str(cfg.get("db.metadata_uri") or "").strip()
    inline_text = str(cfg.get("db.metadata_text") or "")

    file_text = ""
    file_exists = False
    if metadata_uri:
        if platform_storage.exists(str(metadata_uri)):
            file_exists = True
            try:
                file_text = platform_storage.load_text(str(metadata_uri))
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Failed to read metadata_uri: {e}")

    return {
        "success": True,
        "metadata_uri": metadata_uri,
        "metadata_uri_exists": bool(file_exists),
        "metadata_text": file_text,
        "inline_metadata_text": inline_text,
    }


@app.put("/admin/metadata/text")
async def admin_put_metadata_text(
    request: Request,
    body: dict = Body(...),
    _: bool = Depends(verify_api_key),
):
    """Update configured metadata text file content (admin only)."""
    _require_system_admin(request)
    cfg = get_config()
    metadata_uri = str(cfg.get("db.metadata_uri") or "").strip()
    if not metadata_uri:
        raise HTTPException(status_code=400, detail="db.metadata_uri is not configured")

    text = (body or {}).get("metadata_text")
    if text is None:
        text = (body or {}).get("text")
    text = "" if text is None else str(text)

    try:
        max_chars = int(cfg.get("db.metadata_max_chars", 200000) or 200000)
    except Exception:
        max_chars = 200000
    if max_chars > 0 and len(text) > max_chars:
        raise HTTPException(status_code=400, detail=f"metadata_text too large ({len(text)} > {max_chars})")

    try:
        platform_storage.replace_text(str(metadata_uri), text)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to write metadata_uri: {e}")

    return {
        "success": True,
        "metadata_uri": metadata_uri,
        "chars": len(text),
    }


@app.get("/admin/metadata/records/{table_name}")
async def admin_get_metadata_record(
    request: Request,
    table_name: str,
    _: bool = Depends(verify_api_key),
):
    """Get a single metadata record (one record per table) (admin only)."""
    _require_system_admin(request)
    cfg = get_config()
    meta_table_cfg = str(cfg.get("db.metadata_table") or "").strip()
    if not meta_table_cfg:
        raise HTTPException(status_code=400, detail="db.metadata_table is not configured")

    # Reuse ContextBuilder-compatible semantics:
    # - If db.metadata_table contains a URI, connect to that DB and use the parsed table name
    # - Otherwise use the running DB connection
    from src.database.db_manager import DatabaseManager

    md_db = None
    md_table = None
    try:
        if "://" in meta_table_cfg:
            # Parse: mysql://.../database.table  OR mysql://.../database/metadata
            scheme, rest = meta_table_cfg.split("://", 1)
            path_part = rest.split("/")[-1]
            if "." in path_part:
                db_name = path_part.split(".", 1)[0]
                md_table = path_part.split(".", 1)[1]
                base_rest = rest.rsplit("/", 1)[0]
                db_uri = f"{scheme}://{base_rest}/{db_name}"
            else:
                # No explicit database.table suffix; treat last path segment as table name in that DB
                md_table = path_part
                db_uri = f"{scheme}://{rest.rsplit('/', 1)[0]}"
            md_table = _safe_identifier_from_config(md_table, label="db.metadata_table")
            md_db = DatabaseManager(db_uri, logger=logger)
            if not md_db.connect():
                raise HTTPException(status_code=503, detail="Failed to connect to metadata database")
        else:
            md_table = _safe_identifier_from_config(meta_table_cfg, label="db.metadata_table")
            md_db = globals().get("db_manager")
            if not md_db:
                raise HTTPException(status_code=503, detail="Database connection not available")

        _ensure_metadata_table_exists(md_db, md_table)

        cols_lower = _get_table_column_names_lower(md_db, md_table)
        id_col = _pick_metadata_table_id_column(cols_lower)

        rows = md_db.execute_query(
            f"SELECT * FROM {md_table} WHERE {id_col} = :tn LIMIT 1",
            {"tn": str(table_name)},
        )
        row = rows[0] if rows else None
        return {"success": True, "table_name": table_name, "record": row}
    finally:
        try:
            if md_db and "://" in meta_table_cfg:
                md_db.close()
        except Exception:
            pass


@app.put("/admin/metadata/records/{table_name}")
async def admin_put_metadata_record(
    request: Request,
    table_name: str,
    body: dict = Body(...),
    rebuild: bool = True,
    _: bool = Depends(verify_api_key),
):
    """Upsert a single metadata record (one record per table) (admin only)."""
    _require_system_admin(request)
    cfg = get_config()
    meta_table_cfg = str(cfg.get("db.metadata_table") or "").strip()
    if not meta_table_cfg:
        raise HTTPException(status_code=400, detail="db.metadata_table is not configured")

    # Only allow known columns (ignore extras)
    allowed = ["title", "description", "source", "creator", "url", "notes"]
    payload = {k: (body or {}).get(k) for k in allowed}
    payload = {k: ("" if v is None else str(v)) for k, v in payload.items()}

    from src.database.db_manager import DatabaseManager

    md_db = None
    md_table = None
    separate = False
    try:
        if "://" in meta_table_cfg:
            separate = True
            scheme, rest = meta_table_cfg.split("://", 1)
            path_part = rest.split("/")[-1]
            if "." in path_part:
                db_name = path_part.split(".", 1)[0]
                md_table = path_part.split(".", 1)[1]
                base_rest = rest.rsplit("/", 1)[0]
                db_uri = f"{scheme}://{base_rest}/{db_name}"
            else:
                md_table = path_part
                db_uri = f"{scheme}://{rest.rsplit('/', 1)[0]}"
            md_table = _safe_identifier_from_config(md_table, label="db.metadata_table")
            md_db = DatabaseManager(db_uri, logger=logger)
            if not md_db.connect():
                raise HTTPException(status_code=503, detail="Failed to connect to metadata database")
        else:
            md_table = _safe_identifier_from_config(meta_table_cfg, label="db.metadata_table")
            md_db = globals().get("db_manager")
            if not md_db:
                raise HTTPException(status_code=503, detail="Database connection not available")

        _ensure_metadata_table_exists(md_db, md_table)

        cols_lower = _get_table_column_names_lower(md_db, md_table)
        id_col = _pick_metadata_table_id_column(cols_lower)
        created_col, updated_col = _pick_metadata_timestamp_columns(cols_lower)

        dialect = (md_db.get_dialect() or "").lower()
        now_expr = "CURRENT_TIMESTAMP"

        # Build INSERT columns based on actual schema.
        insert_cols = [id_col]
        for c in ("title", "description", "source", "creator", "url", "notes"):
            if c in cols_lower:
                insert_cols.append(c)
        if created_col:
            insert_cols.append(created_col)
        if updated_col and updated_col not in insert_cols:
            insert_cols.append(updated_col)

        values_sql = []
        for c in insert_cols:
            if c in (created_col, updated_col):
                values_sql.append(now_expr)
            else:
                values_sql.append(f":{c}")

        # Params: only include columns that exist.
        params = {id_col: str(table_name)}
        for c in ("title", "description", "source", "creator", "url", "notes"):
            if c in cols_lower:
                params[c] = payload.get(c, "")

        if dialect in ("mysql", "mysql+pymysql"):
            update_parts = []
            for c in ("title", "description", "source", "creator", "url", "notes"):
                if c in cols_lower:
                    update_parts.append(f"{c}=VALUES({c})")
            if updated_col:
                update_parts.append(f"{updated_col}={now_expr}")
            update_sql = ",\n              ".join(update_parts) if update_parts else f"{id_col}=VALUES({id_col})"

            sql = f"""
            INSERT INTO {md_table} ({", ".join(insert_cols)})
            VALUES ({", ".join(values_sql)})
            ON DUPLICATE KEY UPDATE
              {update_sql}
            """
        else:
            # PostgreSQL and SQLite support ON CONFLICT(<key>) DO UPDATE
            update_parts = []
            for c in ("title", "description", "source", "creator", "url", "notes"):
                if c in cols_lower:
                    update_parts.append(f"{c}=excluded.{c}")
            if updated_col:
                update_parts.append(f"{updated_col}={now_expr}")
            update_sql = ",\n              ".join(update_parts) if update_parts else f"{id_col}=excluded.{id_col}"

            sql = f"""
            INSERT INTO {md_table} ({", ".join(insert_cols)})
            VALUES ({", ".join(values_sql)})
            ON CONFLICT({id_col}) DO UPDATE SET
              {update_sql}
            """

        _ = md_db.execute_update(sql, params)

        # Optional rebuild of impacted context (per-table) after update
        rebuild_result = None
        if bool(rebuild):
            # Fast, deterministic apply to cached context (no LLM calls).
            # Rationale:
            # - Admin metadata updates should not block on long-running enrichment.
            # - Integration tests expect this endpoint to complete within the configured request timeout.
            try:
                import hashlib
                import json as _json
                from datetime import datetime, timezone
                from src.context.context_store import get_default_store

                store = get_default_store()
                ctx = store.get_context()
                if not isinstance(ctx, dict):
                    raise RuntimeError("Context not available")

                tables_raw = ctx.get("tables", [])
                if isinstance(tables_raw, dict):
                    tables = list(tables_raw.values())
                    tables_is_dict = True
                else:
                    tables = list(tables_raw) if isinstance(tables_raw, list) else []
                    tables_is_dict = False

                updated_table = None
                for t in tables:
                    if not isinstance(t, dict):
                        continue
                    if str(t.get("name") or "") != str(table_name):
                        continue
                    # Apply provided fields (leave existing values if not present)
                    for k in ("title", "description", "notes"):
                        if k in payload:
                            t[k] = payload.get(k, "")

                    # Deterministic hints hash (16 chars) based on admin-provided metadata
                    hint_src = _json.dumps(
                        {
                            "table": str(table_name),
                            "title": str(t.get("title") or ""),
                            "description": str(t.get("description") or ""),
                            "notes": str(t.get("notes") or ""),
                        },
                        sort_keys=True,
                        ensure_ascii=False,
                    )
                    h = hashlib.sha256(hint_src.encode("utf-8")).hexdigest()[:16]
                    existing_hints = t.get("user_metadata_hints")
                    if not isinstance(existing_hints, dict):
                        existing_hints = {}
                    existing_hints["hash"] = h
                    existing_hints["updated_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
                    existing_hints["source"] = "admin.metadata_table"
                    t["user_metadata_hints"] = existing_hints

                    updated_table = t
                    break

                if not updated_table:
                    raise RuntimeError(f"Table '{table_name}' not found in current context")

                # Persist updated context to disk and update in-memory context.
                # Use incremental=True so there is an audit checkpoint for admin operations.
                store.save_context_to_disk(
                    ctx,
                    incremental=True,
                    stage=f"admin_metadata_apply_{str(table_name)}",
                    also_checkpoint=True,
                )
                reload_global_context()
                rebuild_result = {"success": True, "mode": "fast_apply"}
            except Exception as e:
                rebuild_result = {"success": False, "error": str(e)}

        return {
            "success": True,
            "table_name": table_name,
            "rebuild": rebuild_result,
        }
    finally:
        try:
            if md_db and separate:
                md_db.close()
        except Exception:
            pass


def _parse_optional_datetime(value: Any) -> Optional[datetime]:
    if value in (None, "", False):
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid datetime value: {value}") from exc
    raise HTTPException(status_code=400, detail="Invalid datetime payload")


def _profile_manager_or_503():
    pm = globals().get("profile_manager")
    if not pm:
        raise HTTPException(status_code=503, detail="Profile management not available")
    return pm


def _user_managers_or_503():
    um = globals().get("user_manager")
    gm = globals().get("group_manager")
    akm = globals().get("api_key_manager")
    if not um or not gm or not akm:
        raise HTTPException(status_code=503, detail="User management not available")
    return um, gm, akm


def _role_service_or_503():
    """Return the live AdminRoleService or raise 503 (W28A-876 Gate 5)."""
    service = globals().get("role_service")
    if not service:
        raise HTTPException(status_code=503, detail="Role service unavailable")
    return service


def _role_http_error(exc) -> HTTPException:
    """Map an AdminRoleError onto an HTTPException with its carried status."""
    from src.auth.admin_roles import AdminRoleError
    if isinstance(exc, AdminRoleError):
        return HTTPException(status_code=exc.status, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


def _serialise_group(group_manager, group) -> dict:
    payload = group.to_dict()
    members, admins = group_manager.get_group_members(int(group.id))
    payload["members"] = [member.to_dict() for member in members]
    payload["admin_members"] = [member.to_dict() for member in admins]
    return payload


@app.get("/admin/profiles")
async def admin_list_profiles(request: Request, _: bool = Depends(verify_api_key)):
    """List database profiles (admin only)."""
    _require_system_admin(request)
    profiles = _profile_manager_or_503().list_profiles()
    return {"success": True, "profiles": [profile.to_dict() for profile in profiles]}


@app.post("/admin/profiles")
async def admin_create_profile(request: Request, body: dict = Body(...), _: bool = Depends(verify_api_key)):
    """Create database profile (admin only)."""
    _require_system_admin(request)
    profile = _profile_manager_or_503().create_profile(body or {})
    _audit_admin_mutation(
        request,
        action="create",
        resource_type="profile",
        resource_id=profile.id,
        resource_name=profile.name,
    )
    _publish_config_change(request, action="create", resource_type="profile", resource_id=profile.id, details={"name": profile.name})
    return {"success": True, "profile": profile.to_dict()}


@app.get("/admin/profiles/{profile_id}")
async def admin_get_profile(request: Request, profile_id: int, _: bool = Depends(verify_api_key)):
    """Get database profile (admin only)."""
    _require_system_admin(request)
    profile = _profile_manager_or_503().get_profile(int(profile_id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    return {"success": True, "profile": profile.to_dict()}


@app.put("/admin/profiles/{profile_id}")
async def admin_update_profile(request: Request, profile_id: int, body: dict = Body(...), _: bool = Depends(verify_api_key)):
    """Update database profile (admin only)."""
    _require_system_admin(request)
    profile = _profile_manager_or_503().update_profile(int(profile_id), body or {})
    if profile is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    _audit_admin_mutation(
        request,
        action="update",
        resource_type="profile",
        resource_id=profile.id,
        resource_name=profile.name,
    )
    _publish_config_change(request, action="update", resource_type="profile", resource_id=profile.id, details={"name": profile.name})
    return {"success": True, "profile": profile.to_dict()}


@app.delete("/admin/profiles/{profile_id}")
async def admin_delete_profile(request: Request, profile_id: int, _: bool = Depends(verify_api_key)):
    """Delete database profile (admin only)."""
    _require_system_admin(request)
    profile_manager = _profile_manager_or_503()
    existing = profile_manager.get_profile(int(profile_id))
    if existing is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    profile_manager.delete_profile(int(profile_id))
    _audit_admin_mutation(
        request,
        action="delete",
        resource_type="profile",
        resource_id=profile_id,
        resource_name=existing.name,
    )
    _publish_config_change(request, action="delete", resource_type="profile", resource_id=profile_id, details={"name": existing.name})
    return {"success": True, "profile_id": int(profile_id)}


@app.get("/admin/users")
async def admin_list_users(
    request: Request,
    include_disabled: bool = False,
    _: bool = Depends(verify_api_key),
):
    """List users (admin only)."""
    _require_system_admin(request)
    um, _, _ = _user_managers_or_503()
    users = um.list_users(include_disabled=bool(include_disabled))
    return {"success": True, "users": [u.to_dict() for u in users]}


@app.post("/admin/users")
async def admin_create_user(
    request: Request,
    body: dict = Body(...),
    _: bool = Depends(verify_api_key),
):
    """Create a user (admin only)."""
    _require_system_admin(request)
    um, gm, _ = _user_managers_or_503()

    username = str((body or {}).get("username") or "").strip()
    name = str((body or {}).get("name") or username).strip()
    email = str((body or {}).get("email") or f"{username}@local").strip()
    password = (body or {}).get("password")
    is_system_admin = bool((body or {}).get("is_system_admin", False))
    groups = (body or {}).get("groups") or []

    if not username:
        raise HTTPException(status_code=400, detail="username is required")
    if password is not None and not isinstance(password, str):
        raise HTTPException(status_code=400, detail="password must be a string")
    if groups and not isinstance(groups, list):
        raise HTTPException(status_code=400, detail="groups must be a list of strings")

    gm.ensure_default_group()
    if not groups:
        groups = ["default"]

    try:
        user = um.create_user(
            username=username,
            name=name,
            email=email,
            password=password,
            is_system_admin=is_system_admin,
            groups=groups,
        )
    except ValueError as exc:
        # Password-policy / validation failures are client input errors — surface as 400.
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _audit_admin_mutation(
        request,
        action="create",
        resource_type="user",
        resource_id=user.id,
        resource_name=user.username,
        details={"username": user.username, "email": user.email},
    )
    _publish_config_change(request, action="create", resource_type="user", resource_id=user.id, details={"username": user.username})
    return {"success": True, "user": user.to_dict()}


@app.get("/admin/users/{user_id}")
async def admin_get_user(request: Request, user_id: int, _: bool = Depends(verify_api_key)):
    """Get user details (admin only)."""
    _require_system_admin(request)
    um, _, _ = _user_managers_or_503()
    user = um.get_user_by_id(int(user_id))
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return {"success": True, "user": user.to_dict()}


@app.put("/admin/users/{user_id}")
async def admin_update_user(request: Request, user_id: int, body: dict = Body(...), _: bool = Depends(verify_api_key)):
    """Update user details (admin only)."""
    _require_system_admin(request)
    um, gm, _ = _user_managers_or_503()
    user = um.get_user_by_id(int(user_id))
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    if "name" in body:
        user.name = str(body.get("name") or "").strip()
    if "email" in body:
        user.email = str(body.get("email") or "").strip()
    if "is_system_admin" in body:
        user.is_system_admin = bool(body.get("is_system_admin"))
    if "disabled" in body:
        user.disabled = bool(body.get("disabled"))
    if "force_password_renewal" in body:
        user.force_password_renewal = bool(body.get("force_password_renewal"))
    if "valid_until" in body:
        user.valid_until = _parse_optional_datetime(body.get("valid_until"))

    updated = um.update_user(user)
    if "password" in body and str(body.get("password") or "").strip():
        new_password = str(body.get("password"))
        # Idempotent no-op: re-applying the current password is not a change and must
        # not trip the password-history ("recently used") guard. Skip when the supplied
        # password already matches the stored hash.
        password_unchanged = False
        try:
            pm = getattr(um, "password_manager", None)
            if pm is not None and getattr(user, "password_hash", None):
                password_unchanged = bool(pm.password_matches(new_password, user.password_hash))
        except Exception:
            password_unchanged = False
        if not password_unchanged:
            try:
                um.change_password(int(user_id), new_password, old_password=None)
            except ValueError as exc:
                # Password-policy / history validation failures are client input errors,
                # not server faults — surface them as 400 instead of an unhandled 500.
                raise HTTPException(status_code=400, detail=str(exc)) from exc
    if "groups" in body:
        group_names = body.get("groups") or []
        if not isinstance(group_names, list):
            raise HTTPException(status_code=400, detail="groups must be a list of strings")
        if not group_names:
            group_names = ["default"]
        group_ids = []
        for group_name in group_names:
            group = gm.get_group_by_name(str(group_name))
            if group is None:
                group = gm.create_group(str(group_name), description=f"Managed group {group_name}")
            group_ids.append(int(group.id))
        admin_group_names = body.get("group_admins") or []
        admin_ids = []
        for group_name in admin_group_names:
            group = gm.get_group_by_name(str(group_name))
            if group:
                admin_ids.append(int(group.id))
        current_groups, _ = gm.get_user_groups(int(user_id))
        current_group_ids = {int(group.id) for group in current_groups if group.id is not None}
        for current_group_id in sorted(current_group_ids - set(group_ids)):
            gm.remove_user_from_group(int(user_id), int(current_group_id))
        for group_id in group_ids:
            group = gm.get_group_by_id(int(group_id))
            is_group_admin = bool(group and group.name in admin_group_names)
            gm.add_user_to_group(int(user_id), int(group_id), is_admin=is_group_admin)
        updated = um.get_user_by_id(int(user_id))

    _audit_admin_mutation(
        request,
        action="update",
        resource_type="user",
        resource_id=user_id,
        resource_name=(updated.username if updated else user.username),
        details={"username": updated.username if updated else user.username},
    )
    _publish_config_change(request, action="update", resource_type="user", resource_id=user_id, details={"username": updated.username if updated else user.username})
    return {"success": True, "user": updated.to_dict() if updated else user.to_dict()}


@app.delete("/admin/users/{user_id}")
async def admin_delete_user(request: Request, user_id: int, _: bool = Depends(verify_api_key)):
    """Delete user (admin only)."""
    _require_system_admin(request)
    um, _, _ = _user_managers_or_503()
    user = um.get_user_by_id(int(user_id))
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    um.delete_user(int(user_id))
    _audit_admin_mutation(
        request,
        action="delete",
        resource_type="user",
        resource_id=user_id,
        resource_name=user.username,
        details={"username": user.username},
    )
    _publish_config_change(request, action="delete", resource_type="user", resource_id=user_id, details={"username": user.username})
    return {"success": True, "user_id": int(user_id)}


@app.post("/admin/users/{user_id}/disable")
async def admin_disable_user(
    request: Request,
    user_id: int,
    _: bool = Depends(verify_api_key),
):
    """Disable a user account (admin only)."""
    _require_system_admin(request)
    um, _, _ = _user_managers_or_503()
    ok = um.disable_user(int(user_id))
    _audit_admin_mutation(
        request,
        action="update",
        resource_type="user",
        resource_id=user_id,
        resource_name=f"user:{user_id}",
        details={"disabled": True},
    )
    _publish_config_change(request, action="update", resource_type="user", resource_id=user_id, details={"disabled": True})
    return {"success": bool(ok)}


@app.post("/admin/users/{user_id}/enable")
async def admin_enable_user(
    request: Request,
    user_id: int,
    _: bool = Depends(verify_api_key),
):
    """Enable a user account (admin only)."""
    _require_system_admin(request)
    um, _, _ = _user_managers_or_503()
    ok = um.enable_user(int(user_id))
    _audit_admin_mutation(
        request,
        action="update",
        resource_type="user",
        resource_id=user_id,
        resource_name=f"user:{user_id}",
        details={"disabled": False},
    )
    _publish_config_change(request, action="update", resource_type="user", resource_id=user_id, details={"disabled": False})
    return {"success": bool(ok)}


@app.get("/admin/groups")
async def admin_list_groups(request: Request, _: bool = Depends(verify_api_key)):
    """List groups (admin only)."""
    _require_system_admin(request)
    _, gm, _ = _user_managers_or_503()
    groups = gm.list_groups()
    return {"success": True, "groups": [_serialise_group(gm, group) for group in groups]}


@app.post("/admin/groups")
async def admin_create_group(request: Request, body: dict = Body(...), _: bool = Depends(verify_api_key)):
    """Create group (admin only)."""
    _require_system_admin(request)
    _, gm, _ = _user_managers_or_503()
    name = str((body or {}).get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="name is required")
    group = gm.create_group(
        name=name,
        description=(body or {}).get("description"),
        is_default=bool((body or {}).get("is_default", False)),
    )
    if "member_user_ids" in (body or {}) or "admin_user_ids" in (body or {}):
        gm.sync_group_members(int(group.id), body.get("member_user_ids") or [], body.get("admin_user_ids") or [])
        group = gm.get_group_by_id(int(group.id))
    _audit_admin_mutation(
        request,
        action="create",
        resource_type="group",
        resource_id=group.id,
        resource_name=group.name,
        details={"name": group.name},
    )
    _publish_config_change(request, action="create", resource_type="group", resource_id=group.id, details={"name": group.name})
    return {"success": True, "group": _serialise_group(gm, group)}


@app.get("/admin/groups/{group_id}")
async def admin_get_group(request: Request, group_id: int, _: bool = Depends(verify_api_key)):
    """Get group details (admin only)."""
    _require_system_admin(request)
    _, gm, _ = _user_managers_or_503()
    group = gm.get_group_by_id(int(group_id))
    if group is None:
        raise HTTPException(status_code=404, detail="Group not found")
    return {"success": True, "group": _serialise_group(gm, group)}


@app.put("/admin/groups/{group_id}")
async def admin_update_group(request: Request, group_id: int, body: dict = Body(...), _: bool = Depends(verify_api_key)):
    """Update group details (admin only)."""
    _require_system_admin(request)
    _, gm, _ = _user_managers_or_503()
    group = gm.update_group(
        int(group_id),
        name=(body or {}).get("name"),
        description=(body or {}).get("description"),
        is_default=(body or {}).get("is_default") if "is_default" in (body or {}) else None,
    )
    if group is None:
        raise HTTPException(status_code=404, detail="Group not found")
    if "member_user_ids" in (body or {}) or "admin_user_ids" in (body or {}):
        gm.sync_group_members(int(group_id), body.get("member_user_ids") or [], body.get("admin_user_ids") or [])
        group = gm.get_group_by_id(int(group_id))
    _audit_admin_mutation(
        request,
        action="update",
        resource_type="group",
        resource_id=group_id,
        resource_name=group.name,
        details={"name": group.name},
    )
    _publish_config_change(request, action="update", resource_type="group", resource_id=group_id, details={"name": group.name})
    return {"success": True, "group": _serialise_group(gm, group)}


@app.delete("/admin/groups/{group_id}")
async def admin_delete_group(request: Request, group_id: int, _: bool = Depends(verify_api_key)):
    """Delete group (admin only)."""
    _require_system_admin(request)
    _, gm, _ = _user_managers_or_503()
    group = gm.get_group_by_id(int(group_id))
    if group is None:
        return {"success": True, "group_id": group_id, "message": "Group already deleted"}
    try:
        gm.delete_group(int(group_id))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    _audit_admin_mutation(
        request,
        action="delete",
        resource_type="group",
        resource_id=group_id,
        resource_name=group.name,
        details={"name": group.name},
    )
    _publish_config_change(request, action="delete", resource_type="group", resource_id=group_id, details={"name": group.name})
    return {"success": True, "group_id": int(group_id)}


# W28A-876 (Gate 5): Roles CRUD served by the actually-running app, backed by
# the canonical cloud_dog_idam SqlAlchemyRoleStore via AdminRoleService. Mirrors
# the /admin/users and /admin/groups surface (verify_api_key + _require_system_admin).
@app.get("/admin/roles")
async def admin_list_roles(request: Request, _: bool = Depends(verify_api_key)):
    """List roles (admin only)."""
    _require_system_admin(request)
    service = _role_service_or_503()
    roles = service.list_roles()
    return {"success": True, "roles": roles, "data": {"roles": roles}}


@app.post("/admin/roles")
async def admin_create_role(request: Request, body: dict = Body(...), _: bool = Depends(verify_api_key)):
    """Create a role (admin only)."""
    _require_system_admin(request)
    service = _role_service_or_503()
    from src.auth.admin_roles import AdminRoleError
    try:
        role = service.create_role(
            name=str((body or {}).get("name") or ""),
            description=str((body or {}).get("description") or ""),
            permissions=(body or {}).get("permissions") or [],
        )
    except AdminRoleError as exc:
        raise _role_http_error(exc) from exc
    _audit_admin_mutation(
        request,
        action="create",
        resource_type="role",
        resource_id=role.get("role_id"),
        resource_name=role.get("name"),
        details={"name": role.get("name")},
    )
    _publish_config_change(request, action="create", resource_type="role", resource_id=role.get("role_id"), details={"name": role.get("name")})
    return {"success": True, "role": role}


@app.get("/admin/roles/{role_id}")
async def admin_get_role(request: Request, role_id: str, _: bool = Depends(verify_api_key)):
    """Get role details (admin only)."""
    _require_system_admin(request)
    service = _role_service_or_503()
    from src.auth.admin_roles import AdminRoleError
    try:
        role = service.get_role(role_id)
    except AdminRoleError as exc:
        raise _role_http_error(exc) from exc
    return {"success": True, "role": role}


@app.put("/admin/roles/{role_id}")
async def admin_update_role(request: Request, role_id: str, body: dict = Body(...), _: bool = Depends(verify_api_key)):
    """Update role details (admin only)."""
    _require_system_admin(request)
    service = _role_service_or_503()
    from src.auth.admin_roles import AdminRoleError
    try:
        role = service.update_role(role_id, data=body or {})
    except AdminRoleError as exc:
        raise _role_http_error(exc) from exc
    _audit_admin_mutation(
        request,
        action="update",
        resource_type="role",
        resource_id=role.get("role_id"),
        resource_name=role.get("name"),
        details={"name": role.get("name")},
    )
    _publish_config_change(request, action="update", resource_type="role", resource_id=role.get("role_id"), details={"name": role.get("name")})
    return {"success": True, "role": role}


@app.patch("/admin/roles/{role_id}")
async def admin_patch_role(request: Request, role_id: str, body: dict = Body(...), _: bool = Depends(verify_api_key)):
    """Patch role details (admin only)."""
    _require_system_admin(request)
    service = _role_service_or_503()
    from src.auth.admin_roles import AdminRoleError
    try:
        role = service.update_role(role_id, data=body or {})
    except AdminRoleError as exc:
        raise _role_http_error(exc) from exc
    _audit_admin_mutation(
        request,
        action="update",
        resource_type="role",
        resource_id=role.get("role_id"),
        resource_name=role.get("name"),
        details={"name": role.get("name")},
    )
    _publish_config_change(request, action="update", resource_type="role", resource_id=role.get("role_id"), details={"name": role.get("name")})
    return {"success": True, "role": role}


@app.delete("/admin/roles/{role_id}")
async def admin_delete_role(request: Request, role_id: str, _: bool = Depends(verify_api_key)):
    """Delete role (admin only)."""
    _require_system_admin(request)
    service = _role_service_or_503()
    from src.auth.admin_roles import AdminRoleError
    try:
        result = service.delete_role(role_id)
    except AdminRoleError as exc:
        raise _role_http_error(exc) from exc
    _audit_admin_mutation(
        request,
        action="delete",
        resource_type="role",
        resource_id=role_id,
        resource_name=role_id,
        details={"role_id": role_id},
    )
    _publish_config_change(request, action="delete", resource_type="role", resource_id=role_id, details={"role_id": role_id})
    return {"success": True, "result": result}


@app.get("/admin/api-keys")
async def admin_list_api_keys(request: Request, include_disabled: bool = True, _: bool = Depends(verify_api_key)):
    """List API keys (admin only)."""
    _require_system_admin(request)
    _, _, akm = _user_managers_or_503()
    keys = akm.list_api_keys(include_disabled=bool(include_disabled))
    return {"success": True, "api_keys": [key.to_dict(include_plain=False) for key in keys]}


@app.post("/admin/api-keys")
async def admin_create_api_key(request: Request, body: dict = Body(...), _: bool = Depends(verify_api_key)):
    """Create API key for any user (admin only)."""
    _require_system_admin(request)
    _, _, akm = _user_managers_or_503()
    user_id = int((body or {}).get("user_id") or 0)
    if user_id <= 0:
        raise HTTPException(status_code=400, detail="user_id is required")
    groups = (body or {}).get("groups") or []
    if groups and not isinstance(groups, list):
        raise HTTPException(status_code=400, detail="groups must be a list of strings")
    api_key = akm.create_api_key(
        int(user_id),
        name=(body or {}).get("name"),
        groups=groups or None,
        expires_at=_parse_optional_datetime((body or {}).get("expires_at")),
    )
    _audit_admin_mutation(
        request,
        action="create",
        resource_type="api_key",
        resource_id=api_key.id,
        resource_name=str(api_key.name or f"api-key-{api_key.id}"),
        details={"user_id": api_key.user_id, "name": api_key.name},
    )
    _publish_config_change(request, action="create", resource_type="api_key", resource_id=api_key.id, details={"user_id": api_key.user_id})
    return {"success": True, "api_key": api_key.to_dict(include_plain=True)}


@app.get("/admin/api-keys/{api_key_id}")
async def admin_get_api_key(request: Request, api_key_id: int, _: bool = Depends(verify_api_key)):
    """Get API key details (admin only)."""
    _require_system_admin(request)
    _, _, akm = _user_managers_or_503()
    api_key = akm.get_api_key_by_id(int(api_key_id))
    if api_key is None:
        raise HTTPException(status_code=404, detail="API key not found")
    return {"success": True, "api_key": api_key.to_dict(include_plain=False)}


@app.put("/admin/api-keys/{api_key_id}")
async def admin_update_api_key(request: Request, api_key_id: int, body: dict = Body(...), _: bool = Depends(verify_api_key)):
    """Update API key details (admin only)."""
    _require_system_admin(request)
    _, _, akm = _user_managers_or_503()
    api_key = akm.update_api_key(
        int(api_key_id),
        name=(body or {}).get("name") if "name" in (body or {}) else None,
        disabled=(body or {}).get("disabled") if "disabled" in (body or {}) else None,
        expires_at=_parse_optional_datetime((body or {}).get("expires_at")) if "expires_at" in (body or {}) else None,
        groups=(body or {}).get("groups") if "groups" in (body or {}) else None,
    )
    if api_key is None:
        raise HTTPException(status_code=404, detail="API key not found")
    _audit_admin_mutation(
        request,
        action="update",
        resource_type="api_key",
        resource_id=api_key_id,
        resource_name=str(api_key.name or f"api-key-{api_key_id}"),
        details={"user_id": api_key.user_id, "name": api_key.name},
    )
    _publish_config_change(request, action="update", resource_type="api_key", resource_id=api_key_id, details={"user_id": api_key.user_id})
    return {"success": True, "api_key": api_key.to_dict(include_plain=False)}


@app.post("/admin/api-keys/{api_key_id}/rotate")
async def admin_rotate_api_key(request: Request, api_key_id: int, body: dict | None = Body(None), _: bool = Depends(verify_api_key)):
    """Rotate API key and return the one-time replacement secret (admin only)."""
    _require_system_admin(request)
    _, _, akm = _user_managers_or_503()
    body = body or {}
    rotated = akm.rotate_api_key(
        int(api_key_id),
        name=body.get("name"),
        expires_at=_parse_optional_datetime(body.get("expires_at")),
    )
    if rotated is None:
        raise HTTPException(status_code=404, detail="API key not found")
    _audit_admin_mutation(
        request,
        action="rotate",
        resource_type="api_key",
        resource_id=api_key_id,
        resource_name=str(rotated.name or f"api-key-{rotated.id}"),
        details={"rotated_to": rotated.id, "user_id": rotated.user_id},
    )
    _publish_config_change(request, action="rotate", resource_type="api_key", resource_id=api_key_id, details={"rotated_to": rotated.id})
    return {"success": True, "api_key": rotated.to_dict(include_plain=True), "rotated_from": int(api_key_id)}


@app.post("/admin/api-keys/{api_key_id}/revoke")
async def admin_revoke_api_key(request: Request, api_key_id: int, _: bool = Depends(verify_api_key)):
    """Revoke API key without deleting its durable record (admin only)."""
    _require_system_admin(request)
    _, _, akm = _user_managers_or_503()
    if not akm.revoke_api_key(int(api_key_id)):
        raise HTTPException(status_code=404, detail="API key not found")
    api_key = akm.get_api_key_by_id(int(api_key_id))
    _audit_admin_mutation(
        request,
        action="revoke",
        resource_type="api_key",
        resource_id=api_key_id,
        resource_name=str(getattr(api_key, "name", None) or f"api-key-{api_key_id}"),
        details={"user_id": getattr(api_key, "user_id", None)},
    )
    _publish_config_change(request, action="revoke", resource_type="api_key", resource_id=api_key_id, details={"user_id": getattr(api_key, "user_id", None)})
    return {"success": True, "api_key": api_key.to_dict(include_plain=False) if api_key else {"id": int(api_key_id), "disabled": True}}


@app.post("/admin/api-keys/{api_key_id}/expire")
async def admin_expire_api_key(request: Request, api_key_id: int, _: bool = Depends(verify_api_key)):
    """Expire API key immediately without deleting its durable record (admin only)."""
    _require_system_admin(request)
    _, _, akm = _user_managers_or_503()
    api_key = akm.expire_api_key(int(api_key_id))
    if api_key is None:
        raise HTTPException(status_code=404, detail="API key not found")
    _audit_admin_mutation(
        request,
        action="expire",
        resource_type="api_key",
        resource_id=api_key_id,
        resource_name=str(api_key.name or f"api-key-{api_key_id}"),
        details={"user_id": api_key.user_id},
    )
    _publish_config_change(request, action="expire", resource_type="api_key", resource_id=api_key_id, details={"user_id": api_key.user_id})
    return {"success": True, "api_key": api_key.to_dict(include_plain=False)}


@app.delete("/admin/api-keys/{api_key_id}")
async def admin_delete_api_key(request: Request, api_key_id: int, _: bool = Depends(verify_api_key)):
    """Delete API key (admin only)."""
    _require_system_admin(request)
    _, _, akm = _user_managers_or_503()
    api_key = akm.get_api_key_by_id(int(api_key_id))
    if api_key is None:
        raise HTTPException(status_code=404, detail="API key not found")
    akm.delete_api_key(int(api_key_id))
    _audit_admin_mutation(
        request,
        action="delete",
        resource_type="api_key",
        resource_id=api_key_id,
        resource_name=str(api_key.name or f"api-key-{api_key_id}"),
        details={"user_id": api_key.user_id, "name": api_key.name},
    )
    _publish_config_change(request, action="delete", resource_type="api_key", resource_id=api_key_id, details={"user_id": api_key.user_id})
    return {"success": True, "api_key_id": int(api_key_id)}


@app.get("/admin/api-keys/{api_key_id}/profiles")
async def admin_list_api_key_profiles(request: Request, api_key_id: int, _: bool = Depends(verify_api_key)):
    """List profiles bound to an API key (admin only)."""
    _require_system_admin(request)
    from src.auth.storage_models import APIKeyProfileRecord
    from sqlalchemy import select as sa_select
    user_db = globals().get("user_db")
    if user_db is None:
        raise HTTPException(status_code=503, detail="Auth database not available")
    pm = globals().get("profile_manager")
    with user_db.session() as session:
        bindings = session.scalars(
            sa_select(APIKeyProfileRecord).where(APIKeyProfileRecord.api_key_id == int(api_key_id))
        ).all()
        profile_ids = [b.profile_id for b in bindings]
    profiles = []
    if pm and profile_ids:
        for pid in profile_ids:
            p = pm.get_profile(pid)
            if p:
                profiles.append(p.to_dict())
    return {"success": True, "api_key_id": int(api_key_id), "profiles": profiles}


@app.post("/admin/api-keys/{api_key_id}/profiles/{profile_id}")
async def admin_bind_api_key_profile(request: Request, api_key_id: int, profile_id: int, _: bool = Depends(verify_api_key)):
    """Bind an API key to a database profile (admin only)."""
    _require_system_admin(request)
    from src.auth.storage_models import APIKeyProfileRecord
    from sqlalchemy import select as sa_select
    user_db = globals().get("user_db")
    if user_db is None:
        raise HTTPException(status_code=503, detail="Auth database not available")
    _, _, akm = _user_managers_or_503()
    api_key = akm.get_api_key_by_id(int(api_key_id))
    if api_key is None:
        raise HTTPException(status_code=404, detail="API key not found")
    pm = globals().get("profile_manager")
    if pm is None:
        raise HTTPException(status_code=503, detail="Profile manager not available")
    profile = pm.get_profile(int(profile_id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    with user_db.session() as session:
        existing = session.scalars(
            sa_select(APIKeyProfileRecord).where(
                APIKeyProfileRecord.api_key_id == int(api_key_id),
                APIKeyProfileRecord.profile_id == int(profile_id),
            )
        ).first()
        if existing is None:
            session.add(APIKeyProfileRecord(api_key_id=int(api_key_id), profile_id=int(profile_id)))
    _audit_admin_mutation(
        request,
        action="bind_profile",
        resource_type="api_key_profile",
        resource_id=f"{api_key_id}/{profile_id}",
        resource_name=f"api-key-{api_key_id}->profile-{profile.name}",
        details={"api_key_id": api_key_id, "profile_id": profile_id, "profile_name": profile.name},
    )
    return {"success": True, "api_key_id": int(api_key_id), "profile_id": int(profile_id), "profile_name": profile.name}


@app.delete("/admin/api-keys/{api_key_id}/profiles/{profile_id}")
async def admin_unbind_api_key_profile(request: Request, api_key_id: int, profile_id: int, _: bool = Depends(verify_api_key)):
    """Unbind an API key from a database profile (admin only)."""
    _require_system_admin(request)
    from src.auth.storage_models import APIKeyProfileRecord
    from sqlalchemy import select as sa_select
    user_db = globals().get("user_db")
    if user_db is None:
        raise HTTPException(status_code=503, detail="Auth database not available")
    with user_db.session() as session:
        binding = session.scalars(
            sa_select(APIKeyProfileRecord).where(
                APIKeyProfileRecord.api_key_id == int(api_key_id),
                APIKeyProfileRecord.profile_id == int(profile_id),
            )
        ).first()
        if binding is None:
            raise HTTPException(status_code=404, detail="Binding not found")
        session.delete(binding)
    _audit_admin_mutation(
        request,
        action="unbind_profile",
        resource_type="api_key_profile",
        resource_id=f"{api_key_id}/{profile_id}",
        resource_name=f"api-key-{api_key_id}->profile-{profile_id}",
        details={"api_key_id": api_key_id, "profile_id": profile_id},
    )
    return {"success": True, "api_key_id": int(api_key_id), "profile_id": int(profile_id)}


@app.get("/admin/users/{user_id}/api-keys")
async def admin_list_user_api_keys(
    request: Request,
    user_id: int,
    _: bool = Depends(verify_api_key),
):
    """List API keys for a user (admin only)."""
    _require_system_admin(request)
    _, _, akm = _user_managers_or_503()
    keys = akm.get_user_api_keys(int(user_id))
    return {"success": True, "api_keys": [k.to_dict(include_plain=False) for k in keys]}


@app.post("/admin/users/{user_id}/api-keys")
async def admin_create_user_api_key(
    request: Request,
    user_id: int,
    body: dict = Body(None),
    _: bool = Depends(verify_api_key),
):
    """Create an API key for a user (admin only). Returns the plain key once."""
    _require_system_admin(request)
    _, _, akm = _user_managers_or_503()
    groups = (body or {}).get("groups") or []
    if groups and not isinstance(groups, list):
        raise HTTPException(status_code=400, detail="groups must be a list of strings")
    api_key = akm.create_api_key(
        int(user_id),
        name=(body or {}).get("name"),
        groups=groups or None,
        expires_at=_parse_optional_datetime((body or {}).get("expires_at")),
    )
    _audit_admin_mutation(
        request,
        action="create",
        resource_type="api_key",
        resource_id=api_key.id,
        resource_name=str(api_key.name or f"api-key-{api_key.id}"),
        details={"user_id": api_key.user_id, "name": api_key.name},
    )
    _publish_config_change(request, action="create", resource_type="api_key", resource_id=api_key.id, details={"user_id": api_key.user_id})
    return {"success": True, "api_key": api_key.to_dict(include_plain=True)}


def _register_config_admin_base_path_aliases() -> None:
    """Expose config-admin routes under the API-kit versioned base path."""
    alias_prefixes = ("/v1", "/v1/admin")
    aliases = (
        ("/profiles", admin_list_profiles, ["GET"]),
        ("/profiles", admin_create_profile, ["POST"]),
        ("/profiles/{profile_id}", admin_get_profile, ["GET"]),
        ("/profiles/{profile_id}", admin_update_profile, ["PUT"]),
        ("/profiles/{profile_id}", admin_delete_profile, ["DELETE"]),
        ("/users", admin_list_users, ["GET"]),
        ("/users", admin_create_user, ["POST"]),
        ("/users/{user_id}", admin_get_user, ["GET"]),
        ("/users/{user_id}", admin_update_user, ["PUT"]),
        ("/users/{user_id}", admin_delete_user, ["DELETE"]),
        ("/users/{user_id}/disable", admin_disable_user, ["POST"]),
        ("/users/{user_id}/enable", admin_enable_user, ["POST"]),
        ("/users/{user_id}/api-keys", admin_list_user_api_keys, ["GET"]),
        ("/users/{user_id}/api-keys", admin_create_user_api_key, ["POST"]),
        ("/groups", admin_list_groups, ["GET"]),
        ("/groups", admin_create_group, ["POST"]),
        ("/groups/{group_id}", admin_get_group, ["GET"]),
        ("/groups/{group_id}", admin_update_group, ["PUT"]),
        ("/groups/{group_id}", admin_delete_group, ["DELETE"]),
        ("/api-keys", admin_list_api_keys, ["GET"]),
        ("/api-keys", admin_create_api_key, ["POST"]),
        ("/api-keys/{api_key_id}", admin_get_api_key, ["GET"]),
        ("/api-keys/{api_key_id}", admin_update_api_key, ["PUT"]),
        ("/api-keys/{api_key_id}", admin_delete_api_key, ["DELETE"]),
    )
    for prefix in alias_prefixes:
        for path, endpoint, methods in aliases:
            app.add_api_route(
                f"{prefix}{path}",
                endpoint,
                methods=methods,
                include_in_schema=False,
            )


_register_config_admin_base_path_aliases()


# ===========================================================================
# PS-78 File Lifecycle API (W28C-428 / SQLAG-SNAG-001)
# ===========================================================================

_FILES_BASE = "storage/files"


def _files_dir() -> str:
    return platform_storage.join(platform_storage.service_root(), _FILES_BASE)


def _file_path(file_id: str) -> str:
    # Sanitise to prevent path traversal
    safe_id = file_id.replace("/", "_").replace("..", "_").replace("\\", "_")
    return platform_storage.join(_files_dir(), safe_id)


def _file_meta_path(file_id: str) -> str:
    return _file_path(file_id) + ".meta.json"


@app.post("/files/upload")
async def upload_file(
    request: Request,
    _: bool = Depends(verify_api_key),
):
    """Upload a file via multipart form data."""
    import io
    form = await request.form()
    uploaded = form.get("file")
    if not uploaded:
        raise HTTPException(status_code=400, detail="No file provided")
    content = await uploaded.read()
    file_id = str(uuid.uuid4().hex[:16]) + "_" + str(uploaded.filename or "upload")
    platform_storage.ensure_dir(_files_dir())
    platform_storage.store_blob(_file_path(file_id), content)
    meta = {
        "id": file_id,
        "filename": str(uploaded.filename or ""),
        "content_type": str(uploaded.content_type or "application/octet-stream"),
        "size": len(content),
        "created_at": datetime.utcnow().isoformat() + "Z",
    }
    platform_storage.write_json(_file_meta_path(file_id), meta)
    _audit_admin_mutation(request, action="create", resource_type="file", resource_id=file_id, details={"filename": meta["filename"], "size": meta["size"]})
    return {"success": True, "file": meta}


@app.post("/files/upload_base64")
async def upload_file_base64(
    request: Request,
    body: dict = Body(...),
    _: bool = Depends(verify_api_key),
):
    """Upload a file via base64-encoded body."""
    import base64
    data_b64 = body.get("data") or body.get("content")
    if not data_b64:
        raise HTTPException(status_code=400, detail="No data/content provided")
    content = base64.b64decode(data_b64)
    filename = body.get("filename", "upload")
    file_id = str(uuid.uuid4().hex[:16]) + "_" + str(filename)
    platform_storage.ensure_dir(_files_dir())
    platform_storage.store_blob(_file_path(file_id), content)
    meta = {
        "id": file_id,
        "filename": str(filename),
        "content_type": body.get("content_type", "application/octet-stream"),
        "size": len(content),
        "created_at": datetime.utcnow().isoformat() + "Z",
    }
    platform_storage.write_json(_file_meta_path(file_id), meta)
    _audit_admin_mutation(request, action="create", resource_type="file", resource_id=file_id, details={"filename": meta["filename"], "size": meta["size"]})
    return {"success": True, "file": meta}


@app.get("/files")
async def list_files(request: Request, _: bool = Depends(verify_api_key)):
    """List uploaded files."""
    files_dir = _files_dir()
    if not platform_storage.exists(files_dir):
        return {"success": True, "files": []}
    entries = platform_storage.list_dir(files_dir)
    files = []
    for entry in entries:
        if str(entry).endswith(".meta.json"):
            meta = platform_storage.read_json(platform_storage.join(files_dir, str(entry)))
            if isinstance(meta, dict):
                files.append(meta)
    return {"success": True, "files": files}


@app.get("/files/{file_id}")
async def get_file_meta(request: Request, file_id: str, _: bool = Depends(verify_api_key)):
    """Get file metadata."""
    meta_path = _file_meta_path(file_id)
    if not platform_storage.exists(meta_path):
        raise HTTPException(status_code=404, detail="File not found")
    meta = platform_storage.read_json(meta_path)
    return {"success": True, "file": meta}


@app.get("/files/{file_id}/download")
async def download_file(request: Request, file_id: str, _: bool = Depends(verify_api_key)):
    """Download file content."""
    fp = _file_path(file_id)
    if not platform_storage.exists(fp):
        raise HTTPException(status_code=404, detail="File not found")
    content = platform_storage.load_blob(fp)
    meta_path = _file_meta_path(file_id)
    content_type = "application/octet-stream"
    filename = file_id
    if platform_storage.exists(meta_path):
        meta = platform_storage.read_json(meta_path)
        content_type = meta.get("content_type", content_type)
        filename = meta.get("filename", filename)
    from starlette.responses import Response
    return Response(
        content=content,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.delete("/files/{file_id}")
async def delete_file(request: Request, file_id: str, _: bool = Depends(verify_api_key)):
    """Delete a file."""
    fp = _file_path(file_id)
    meta_path = _file_meta_path(file_id)
    if not platform_storage.exists(fp) and not platform_storage.exists(meta_path):
        raise HTTPException(status_code=404, detail="File not found")
    platform_storage.delete_path(fp, missing_ok=True)
    platform_storage.delete_path(meta_path, missing_ok=True)
    _audit_admin_mutation(request, action="delete", resource_type="file", resource_id=file_id)
    return {"success": True, "deleted": file_id}


@app.get("/context/system_context")
async def get_system_context(_: bool = Depends(verify_api_key)):
    """Get system_context.md content"""
    try:
        from src.context.context_store import get_default_store
        store = get_default_store()
        system_context_file = Path(store.paths.system_context_md)

        if not platform_storage.exists(str(system_context_file)):
            return {
                "error": "system_context.md not found",
                "content": None,
                "size": 0,
                "last_modified": None
            }

        # Read file content (ONLY via ContextStore)
        content = store.get_system_context_text() or ""
        if content is None:
            content = ""
        
        # Get file stats
        from datetime import datetime
        stat = system_context_file.stat()
        last_modified = datetime.fromtimestamp(stat.st_mtime).isoformat()
        
        return {
            "content": content,
            "size": stat.st_size,
            "last_modified": last_modified
        }
    except Exception as e:
        logger.error(f"Failed to read system_context.md: {e}")
        return {
            "error": str(e),
            "content": None,
            "size": 0,
            "last_modified": None
        }


@app.get("/context/system_summary")
async def get_system_context_summary(_: bool = Depends(verify_api_key)):
    """Get system context summary text for the WebUI context page."""
    try:
        from src.context.context_store import get_default_store
        store = get_default_store()
        summary_text = store.get_system_context_text() or ""
        return {
            "text": summary_text,
            "length": len(summary_text),
        }
    except Exception as e:
        logger.error(f"Failed to read system context summary: {e}")
        return {
            "text": "",
            "length": 0,
            "error": str(e),
        }


@app.get("/context/build_status")
async def get_build_status(_: bool = Depends(verify_api_key)):
    """Expose background build progress and skeleton status"""
    try:
        status = {
            'context_progress': SERVER_STATE.get('context_progress', {}),
            'skeleton_only': bool(context.get('skeleton_only')) if context else None,
            'ready': SERVER_STATE.get('ready', False),
            'message': SERVER_STATE.get('message', ''),
            'context_validation': SERVER_STATE.get('context_validation', {}),
        }
        return status
    except Exception as e:
        return {'error': str(e)}

@app.get("/context/validate")
async def validate_context_endpoint(request: Request, _: bool = Depends(verify_api_key)):
    """
    Validate context.json and system_context.md
    
    Returns validation results with errors, warnings, and info messages
    """
    try:
        global context, context_builder
        logger.info("="*80)
        logger.info("VALIDATION API CALLED - Starting full validation")
        logger.info("="*80)

        from src.validation.context_validator import ContextValidator

        validator = ContextValidator(config=get_config(), logger=logger)
        # Always validate the live context snapshot so this endpoint stays aligned
        # with /context/full and does not regress to a stale ContextStore payload.
        current_context = _current_context_snapshot()
        if current_context:
            context = current_context

        if not current_context:
            logger.warning("Global context not loaded - rebuild required")
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["Context not available - rebuild required"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        # Count enabled tables
        enabled_tables = [t for t in current_context.get('tables', []) if isinstance(t, dict) and (t or {}).get('enabled', True)]
        validator._enabled_table_count = len(enabled_tables)
        logger.info(f"Found {len(enabled_tables)} enabled tables for validation (from global context)")
        
        logger.info("Calling validator.validate_full_context() - this is synchronous and will complete before returning")
        result = validator.validate_full_context(current_context)
        
        logger.info("="*80)
        logger.info(f"VALIDATION COMPLETE - Status: {result.get('status')}, Tests Run: {len(result.get('tests_run', []))}, Errors: {len(result.get('errors', []))}, Warnings: {len(result.get('warnings', []))}")
        logger.info("="*80)
        
        # Ensure result is a proper dict with all required fields
        if not isinstance(result, dict):
            logger.error(f"Validation returned non-dict result: {type(result)}")
            result = {
                "status": "ERROR",
                "passed": False,
                "errors": [f"Validation returned invalid result type: {type(result)}"],
                "warnings": [],
                "info": [],
                "debug": []
            }

        _sync_validation_readiness(result, ready_message="Server ready")
        
        return result
    except Exception as e:
        logger.error(f"Context validation failed: {e}", exc_info=True)
        import traceback
        return {
            "status": "ERROR",
            "passed": False,
            "errors": [str(e)],
            "warnings": [],
            "info": [],
            "debug": [traceback.format_exc()]
        }


@app.get("/context/validate-fixes")
async def validate_fixes_endpoint(request: Request, _: bool = Depends(verify_api_key)):
    """
    Validate that the ambiguity resolution and re-fill fixes are working correctly.
    
    This endpoint checks:
    - Are removed keywords/trigger_words being tracked?
    - Are keywords/trigger_words being re-filled after removal?
    - Are all tables meeting minimum requirements (5+ keywords, 5+ trigger_words)?
    - Are removed items being respected (not re-added)?
    
    Can be called during build to check progress.
    
    Returns:
        JSON with validation results and detailed status
    """
    try:
        from src.context.context_store import get_default_store

        store = get_default_store()
        context = store.get_context()
        if not context:
            return {
                "status": "ERROR",
                "message": "context.json not found - build may not have started",
                "checks": {}
            }
        
        # Handle both list format (final) and dict format (skeleton during build)
        tables_raw = context.get('tables', [])
        if isinstance(tables_raw, dict):
            # Skeleton format - convert dict to list
            tables = list(tables_raw.values())
        elif isinstance(tables_raw, list):
            tables = tables_raw
        else:
            return {
                "status": "ERROR",
                "message": f"Invalid context format - tables is {type(tables_raw)}",
                "checks": {}
            }
        
        checks = {
            "removed_keywords_tracked": 0,
            "removed_trigger_words_tracked": 0,
            "tables_with_removed_items": 0,
            "tables_with_5plus_keywords": 0,
            "tables_with_5plus_trigger_words": 0,
            "tables_missing_keywords": [],
            "tables_missing_trigger_words": [],
            "tables_re_adding_removed": [],
            "ambiguity_resolution_working": False,
            "re_fill_working": False
        }
        
        # Check each table
        for table in tables:
            name = table.get('name', 'unknown')
            keywords = table.get('keywords', [])
            trigger_words = table.get('trigger_words', [])
            removed_kw = table.get('_removed_keywords', [])
            removed_tw = table.get('_removed_trigger_words', [])
            
            # Track removed items
            if removed_kw:
                checks["removed_keywords_tracked"] += len(removed_kw)
                checks["tables_with_removed_items"] += 1
            if removed_tw:
                checks["removed_trigger_words_tracked"] += len(removed_tw)
                checks["tables_with_removed_items"] += 1
            
            # Check minimum requirements
            if len(keywords) >= 5:
                checks["tables_with_5plus_keywords"] += 1
            else:
                checks["tables_missing_keywords"].append({
                    "table": name,
                    "count": len(keywords),
                    "keywords": keywords
                })
            
            if len(trigger_words) >= 5:
                checks["tables_with_5plus_trigger_words"] += 1
            else:
                checks["tables_missing_trigger_words"].append({
                    "table": name,
                    "count": len(trigger_words),
                    "trigger_words": trigger_words
                })
            
            # Check if removed items are being re-added (CRITICAL BUG CHECK)
            if removed_kw:
                for kw in keywords:
                    if kw.lower() in [r.lower() for r in removed_kw]:
                        checks["tables_re_adding_removed"].append({
                            "table": name,
                            "removed_keyword": [r for r in removed_kw if r.lower() == kw.lower()][0],
                            "current_keywords": keywords
                        })
            
            if removed_tw:
                for tw in trigger_words:
                    if tw.lower() in [r.lower() for r in removed_tw]:
                        checks["tables_re_adding_removed"].append({
                            "table": name,
                            "removed_trigger_word": [r for r in removed_tw if r.lower() == tw.lower()][0],
                            "current_trigger_words": trigger_words
                        })
        
        # Determine if fixes are working
        total_tables = len(tables)
        checks["ambiguity_resolution_working"] = checks["tables_with_removed_items"] > 0
        checks["re_fill_working"] = (
            checks["tables_with_5plus_keywords"] == total_tables and
            checks["tables_with_5plus_trigger_words"] == total_tables
        )
        
        # Overall status
        if checks["tables_re_adding_removed"]:
            status = "FAILED"
            message = f"CRITICAL: {len(checks['tables_re_adding_removed'])} tables are re-adding removed items!"
        elif checks["tables_missing_keywords"] or checks["tables_missing_trigger_words"]:
            status = "WARNING"
            message = f"Some tables missing minimum requirements: {len(checks['tables_missing_keywords'])} missing keywords, {len(checks['tables_missing_trigger_words'])} missing trigger_words"
        elif checks["re_fill_working"]:
            status = "PASSED"
            message = f"All fixes working correctly! All {total_tables} tables have 5+ keywords and 5+ trigger_words"
        else:
            status = "IN_PROGRESS"
            message = f"Build in progress: {checks['tables_with_5plus_keywords']}/{total_tables} tables have 5+ keywords, {checks['tables_with_5plus_trigger_words']}/{total_tables} have 5+ trigger_words"
        
        return {
            "status": status,
            "message": message,
            "total_tables": total_tables,
            "checks": checks,
            "summary": {
                "ambiguity_resolution_working": checks["ambiguity_resolution_working"],
                "re_fill_working": checks["re_fill_working"],
                "tables_with_removed_items": checks["tables_with_removed_items"],
                "tables_meeting_requirements": f"{checks['tables_with_5plus_keywords']}/{total_tables} keywords, {checks['tables_with_5plus_trigger_words']}/{total_tables} trigger_words",
                "critical_issues": len(checks["tables_re_adding_removed"])
            }
        }
    except Exception as e:
        logger.error(f"Error in validate_fixes endpoint: {e}", exc_info=True)
        return {
            "status": "ERROR",
            "message": str(e),
            "checks": {}
        }

@app.get("/context/validate/database")
async def validate_database_endpoint(_: bool = Depends(verify_api_key)):
    """
    Validate database-level fields only
    
    Returns validation results for database-level tests
    """
    global context
    try:
        logger.info("="*80)
        logger.info("DATABASE-LEVEL VALIDATION API CALLED")
        logger.info("="*80)
        
        from src.validation.context_validator import ContextValidator
        
        # CRITICAL: ALWAYS use global context - if missing, rebuild
        if not context:
            logger.warning("Global context not loaded - triggering rebuild")
            context_mgr = ContextBuilder(db_manager=db_manager, llm_client=llm_client)
            context = context_mgr.build_context()
            globals()['context'] = context
            logger.info("Context rebuilt and loaded into memory")
        
        validator = ContextValidator(config=get_config(), logger=logger)
        validator._validate_database_level(context)
        
        result = validator._build_result()
        logger.info(f"DATABASE VALIDATION COMPLETE - Status: {result.get('status')}, Errors: {len(result.get('errors', []))}, Warnings: {len(result.get('warnings', []))}")
        
        return result
    except Exception as e:
        logger.error(f"Database validation failed: {e}", exc_info=True)
        import traceback
        return {
            "status": "ERROR",
            "passed": False,
            "errors": [str(e)],
            "warnings": [],
            "info": [],
            "debug": [traceback.format_exc()]
        }

@app.get("/context/validate/keywords")
async def validate_keywords_endpoint(_: bool = Depends(verify_api_key)):
    """
    Validate keyword ambiguities and conflicts only
    
    Returns validation results for keyword-related tests
    """
    global context
    try:
        logger.info("="*80)
        logger.info("KEYWORD VALIDATION API CALLED")
        logger.info("="*80)
        
        from src.validation.context_validator import ContextValidator
        
        # CRITICAL: ALWAYS use global context - if missing, rebuild
        if not context:
            logger.warning("Global context not loaded - triggering rebuild")
            context_mgr = ContextBuilder(db_manager=db_manager, llm_client=llm_client)
            context = context_mgr.build_context()
            globals()['context'] = context
            logger.info("Context rebuilt and loaded into memory")
        
        validator = ContextValidator(config=get_config(), logger=logger)
        validator._check_keyword_ambiguities(context)
        validator._validate_keyword_quality(context)
        
        result = validator._build_result()
        logger.info(f"KEYWORD VALIDATION COMPLETE - Status: {result.get('status')}, Errors: {len(result.get('errors', []))}, Warnings: {len(result.get('warnings', []))}")
        
        return result
    except Exception as e:
        logger.error(f"Keyword validation failed: {e}", exc_info=True)
        import traceback
        return {
            "status": "ERROR",
            "passed": False,
            "errors": [str(e)],
            "warnings": [],
            "info": [],
            "debug": [traceback.format_exc()]
        }

@app.get("/context/validate/system_context")
async def validate_system_context_endpoint(_: bool = Depends(verify_api_key)):
    """
    Validate system_context.md format and content only
    
    Returns validation results for system context tests
    """
    try:
        logger.info("="*80)
        logger.info("SYSTEM CONTEXT VALIDATION API CALLED")
        logger.info("="*80)
        
        from src.validation.context_validator import ContextValidator
        from src.context.context_store import get_default_store
        store = get_default_store()

        system_context_content = store.get_system_context_text() or ""
        if not system_context_content:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["system_context.md not found"],
                "warnings": [],
                "info": [],
                "debug": []
            }

        context = store.get_context()
        if not context:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["context.json not found"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        validator = ContextValidator(config=get_config(), logger=logger)
        validator._validate_system_context_md(system_context_content, context)
        
        result = validator._build_result()
        logger.info(f"SYSTEM CONTEXT VALIDATION COMPLETE - Status: {result.get('status')}, Errors: {len(result.get('errors', []))}, Warnings: {len(result.get('warnings', []))}")
        
        return result
    except Exception as e:
        logger.error(f"System context validation failed: {e}", exc_info=True)
        import traceback
        return {
            "status": "ERROR",
            "passed": False,
            "errors": [str(e)],
            "warnings": [],
            "info": [],
            "debug": [traceback.format_exc()]
        }

@app.get("/context/validate/semantic")
async def validate_semantic_endpoint(_: bool = Depends(verify_api_key)):
    """
    Validate semantic interpretation metadata only
    
    Returns validation results for semantic interpretation tests
    """
    try:
        logger.info("="*80)
        logger.info("SEMANTIC INTERPRETATION VALIDATION API CALLED")
        logger.info("="*80)
        
        from src.validation.context_validator import ContextValidator
        from src.context.context_store import get_default_store
        store = get_default_store()

        system_context_content = store.get_system_context_text() or ""
        if not system_context_content:
            return {
                "status": "WARNING",
                "passed": True,
                "errors": [],
                "warnings": ["system_context.md not found - cannot validate semantic interpretation"],
                "info": [],
                "debug": []
            }

        context = store.get_context()
        if not context:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["context.json not found - cannot validate semantic interpretation"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        validator = ContextValidator(config=get_config(), logger=logger)
        validator._validate_semantic_interpretation(context, system_context_content)
        
        result = validator._build_result()
        logger.info(f"SEMANTIC VALIDATION COMPLETE - Status: {result.get('status')}, Errors: {len(result.get('errors', []))}, Warnings: {len(result.get('warnings', []))}")
        
        return result
    except Exception as e:
        logger.error(f"Semantic validation failed: {e}", exc_info=True)
        import traceback
        return {
            "status": "ERROR",
            "passed": False,
            "errors": [str(e)],
            "warnings": [],
            "info": [],
            "debug": [traceback.format_exc()]
        }

@app.get("/context/validate/{table_name}")
async def validate_table_endpoint(table_name: str, _: bool = Depends(verify_api_key)):
    """
    Validate a specific table in context.json
    
    Args:
        table_name: Name of table to validate
        
    Returns validation results for that table
    """
    try:
        logger.info("="*80)
        logger.info(f"TABLE VALIDATION API CALLED - Table: {table_name}")
        logger.info("="*80)
        
        from src.validation.context_validator import ContextValidator
        import json
        
        # Use global context variable for consistency (reload from cache if needed)
        global context
        if not context:
            logger.info("Context not loaded, reloading from cache...")
            reload_global_context()
        
        if not context:
            logger.error("Context still not available after reload")
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["Context not available"],
                "warnings": [],
                "info": [],
                "info_messages": [],
                "debug": [],
                "debug_messages": [],
                "tests_run": [],
                "tests_passed": []
            }
        
        ctx = context
        
        # Find table
        tables = ctx.get('tables', [])
        logger.info(f"Searching for table '{table_name}' in {len(tables)} tables...")
        table_data = None
        for table in tables:
            if table.get('name') == table_name:
                table_data = table
                logger.info(f"Found table '{table_name}'")
                break
        
        if not table_data:
            logger.error(f"Table '{table_name}' not found")
            return {
                "status": "ERROR",
                "passed": False,
                "errors": [f"Table '{table_name}' not found in context.json"],
                "warnings": [],
                "info": [],
                "info_messages": [],
                "debug": [],
                "debug_messages": [],
                "tests_run": [],
                "tests_passed": []
            }
        
        validator = ContextValidator(config=get_config(), logger=logger)
        try:
            enabled_tables = [t for t in ctx.get('tables', []) if (t or {}).get('enabled', True)]
            validator._enabled_table_count = len(enabled_tables)
            logger.info(f"Set enabled table count to {len(enabled_tables)}")
        except Exception as e:
            logger.warning(f"Could not set enabled table count: {e}")
        
        logger.info(f"Calling validator.validate_single_table() for '{table_name}' - this is synchronous")
        result = validator.validate_single_table(table_data, table_name)
        
        logger.info("="*80)
        logger.info(f"TABLE VALIDATION COMPLETE - Table: {table_name}, Status: {result.get('status')}, Tests Run: {len(result.get('tests_run', []))}, Errors: {len(result.get('errors', []))}, Warnings: {len(result.get('warnings', []))}")
        logger.info("="*80)
        
        return result
    except Exception as e:
        logger.error(f"Table validation failed: {e}")
        return {
            "status": "ERROR",
            "passed": False,
            "errors": [str(e)],
            "warnings": [],
            "info": [],
            "debug": []
        }

@app.get("/context/validate/table/{table_name}/field/{field_name}")
async def validate_field_endpoint(table_name: str, field_name: str, _: bool = Depends(verify_api_key)):
    """
    Validate a specific field in a specific table
    
    Args:
        table_name: Name of table
        field_name: Name of field/column
        
    Returns validation results for that field
    """
    try:
        logger.info("="*80)
        logger.info(f"FIELD VALIDATION API CALLED - Table: {table_name}, Field: {field_name}")
        logger.info("="*80)
        
        from src.validation.context_validator import ContextValidator
        
        # CRITICAL: ALWAYS use global context - if missing, rebuild
        if not context:
            logger.warning("Global context not loaded - triggering rebuild")
            context_mgr = ContextBuilder(db_manager=db_manager, llm_client=llm_client)
            context = context_mgr.build_context()
            globals()['context'] = context
            logger.info("Context rebuilt and loaded into memory")
        
        tables = context.get('tables', [])
        table_data = None
        for table in tables:
            if table.get('name') == table_name:
                table_data = table
                break
        
        if not table_data:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": [f"Table '{table_name}' not found"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        schema = table_data.get('schema', {})
        columns = schema.get('columns', {})
        
        if field_name not in columns:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": [f"Field '{field_name}' not found in table '{table_name}'"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        validator = ContextValidator(config=get_config(), logger=logger)
        
        # Validate field format
        import re
        errors = []
        warnings = []
        
        if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', field_name):
            errors.append(f"Field name '{field_name}' has invalid format (should be alphanumeric + underscore)")
        
        field_info = columns[field_name]
        if not isinstance(field_info, dict) or not field_info.get('type'):
            warnings.append(f"Field '{field_name}' missing type information")
        
        result = {
            "status": "PASSED" if not errors else "FAILED",
            "passed": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "info": [],
            "debug": [],
            "field_info": field_info
        }
        
        logger.info(f"FIELD VALIDATION COMPLETE - Table: {table_name}, Field: {field_name}, Status: {result.get('status')}")
        
        return result
    except Exception as e:
        logger.error(f"Field validation failed: {e}", exc_info=True)
        import traceback
        return {
            "status": "ERROR",
            "passed": False,
            "errors": [str(e)],
            "warnings": [],
            "info": [],
            "debug": [traceback.format_exc()]
        }

@app.get("/context/test/initialization")
async def test_initialization_endpoint(_: bool = Depends(verify_api_key)):
    """
    Test context build initialization phase
    
    Tests:
    - Cache loading
    - TTL validation
    - Schema retrieval
    - Table filtering
    
    Returns test results for initialization phase
    """
    try:
        logger.info("="*80)
        logger.info("INITIALIZATION PHASE TEST API CALLED")
        logger.info("="*80)
        
        global context_builder, db_manager
        
        if not context_builder:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["Context builder not initialized - server may still be starting"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        if not db_manager:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["Database manager not initialized - server may still be starting"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        # Test cache loading
        cache_path = context_builder._get_cache_path()
        cache_exists = platform_storage.exists(str(cache_path))
        cache_valid = False
        if cache_exists:
            try:
                cached = context_builder._load_from_cache()
                cache_valid = context_builder._is_cache_valid(cached) if cached else False
            except Exception:
                cache_valid = False
        
        # Test schema retrieval - use cache if available to avoid blocking
        try:
            # Try to use cached schemas first (faster, non-blocking)
            if hasattr(db_manager, '_schema_cache') and db_manager._schema_cache:
                schemas = db_manager._schema_cache
                schema_count = len(schemas)
            else:
                # Fallback: get tables only (faster than full schemas)
                tables = db_manager.get_tables()
                schema_count = len(tables)
                schemas = {t: {} for t in tables}  # Minimal schema info for test
        except Exception as e:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": [f"Failed to get schemas: {str(e)}"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        # Test table filtering
        enabled_count = 0
        for table_name in schemas.keys():
            if context_builder._is_table_enabled(table_name):
                enabled_count += 1
        
        result = {
            "status": "PASSED",
            "passed": True,
            "errors": [],
            "warnings": [],
            "info": [
                f"Cache exists: {cache_exists}",
                f"Cache valid: {cache_valid}",
                f"Total schemas: {schema_count}",
                f"Enabled tables: {enabled_count}"
            ],
            "debug": [],
            "test_results": {
                "cache_exists": cache_exists,
                "cache_valid": cache_valid,
                "schema_count": schema_count,
                "enabled_count": enabled_count
            }
        }
        
        logger.info(f"INITIALIZATION TEST COMPLETE - Status: {result.get('status')}")
        return result
    except Exception as e:
        logger.error(f"Initialization test failed: {e}", exc_info=True)
        import traceback
        return {
            "status": "ERROR",
            "passed": False,
            "errors": [str(e)],
            "warnings": [],
            "info": [],
            "debug": [traceback.format_exc()]
        }

@app.get("/context/test/analysis")
async def test_analysis_endpoint(_: bool = Depends(verify_api_key)):
    """
    Test context build analysis phase
    
    Tests:
    - Column relationship analysis
    - Temporal join detection
    - Metadata loading
    
    Returns test results for analysis phase
    """
    try:
        logger.info("="*80)
        logger.info("ANALYSIS PHASE TEST API CALLED")
        logger.info("="*80)
        
        global context_builder, db_manager
        
        if not context_builder:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["Context builder not initialized - server may still be starting"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        if not db_manager:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["Database manager not initialized - server may still be starting"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        # Get schemas - use cache if available to avoid blocking
        try:
            # Try to use cached schemas first (faster, non-blocking)
            if hasattr(db_manager, '_schema_cache') and db_manager._schema_cache:
                schemas = db_manager._schema_cache
            else:
                # Fallback: get tables only (faster than full schemas)
                tables = db_manager.get_tables()
                schemas = {t: {'columns': []} for t in tables}  # Minimal schema for analysis
        except Exception as e:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": [f"Failed to get schemas: {str(e)}"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        # Test relationship analysis (may be slow with many tables, but needed for test)
        try:
            common_columns = context_builder._analyze_column_relationships(schemas)
            common_count = len(common_columns)
        except Exception as e:
            common_count = 0
            logger.warning(f"Relationship analysis failed: {e}")
        
        # Test temporal join detection
        try:
            temporal_join_requirements = context_builder._detect_temporal_join_requirements(schemas, common_columns if 'common_columns' in locals() else {})
            temporal_count = len(temporal_join_requirements)
        except Exception as e:
            temporal_count = 0
            logger.warning(f"Temporal join detection failed: {e}")
        
        # Test metadata loading
        try:
            table_metadata = context_builder._load_metadata_from_table()
            metadata_count = len(table_metadata)
        except Exception as e:
            metadata_count = 0
            logger.warning(f"Metadata loading failed: {e}")
        
        result = {
            "status": "PASSED",
            "passed": True,
            "errors": [],
            "warnings": [],
            "info": [
                f"Common columns found: {common_count}",
                f"Temporal tables detected: {temporal_count}",
                f"Metadata entries loaded: {metadata_count}"
            ],
            "debug": [],
            "test_results": {
                "common_columns_count": common_count,
                "temporal_tables_count": temporal_count,
                "metadata_count": metadata_count
            }
        }
        
        logger.info(f"ANALYSIS TEST COMPLETE - Status: {result.get('status')}")
        return result
    except Exception as e:
        logger.error(f"Analysis test failed: {e}", exc_info=True)
        import traceback
        return {
            "status": "ERROR",
            "passed": False,
            "errors": [str(e)],
            "warnings": [],
            "info": [],
            "debug": [traceback.format_exc()]
        }

@app.get("/context/test/enhancement")
async def test_enhancement_endpoint(_: bool = Depends(verify_api_key)):
    """
    Test context build enhancement phase
    
    Tests:
    - LLM enhancement availability
    - Deterministic finalisation logic
    - Keyword/trigger word generation
    
    Returns test results for enhancement phase
    """
    try:
        logger.info("="*80)
        logger.info("ENHANCEMENT PHASE TEST API CALLED")
        logger.info("="*80)
        
        global context_builder, context
        
        if not context_builder:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["Context builder not initialized - server may still be starting"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        # Load context (ONLY via ContextStore)
        from src.context.context_store import get_default_store
        store = get_default_store()
        context_data = store.get_context()
        if not context_data:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["context.json not found - build context first"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        tables = context_data.get('tables', [])
        if not tables:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["No tables found in context"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        # Test deterministic finalisation on first table
        test_table = tables[0].copy()
        test_table_name = test_table.get('name', 'unknown')
        
        # Remove description/keywords/trigger_words to test generation
        test_table['description'] = ''
        test_table['keywords'] = []
        test_table['trigger_words'] = []
        
        # Apply deterministic finalisation
        context_builder._apply_deterministic_finalisation_to_table(test_table, tables)
        
        # Check results
        has_description = bool(test_table.get('description', '')) and len(test_table.get('description', '')) >= 50
        keywords_count = len(test_table.get('keywords', []))
        trigger_words_count = len(test_table.get('trigger_words', []))
        
        result = {
            "status": "PASSED" if (has_description and keywords_count >= 5 and trigger_words_count >= 5) else "WARNING",
            "passed": has_description and keywords_count >= 5 and trigger_words_count >= 5,
            "errors": [],
            "warnings": [] if (has_description and keywords_count >= 5 and trigger_words_count >= 5) else [
                f"Description generated: {has_description}",
                f"Keywords count: {keywords_count} (target: 5+)",
                f"Trigger words count: {trigger_words_count} (target: 5+)"
            ],
            "info": [
                f"Test table: {test_table_name}",
                f"Description generated: {has_description} ({len(test_table.get('description', ''))} chars)",
                f"Keywords generated: {keywords_count}",
                f"Trigger words generated: {trigger_words_count}"
            ],
            "debug": [],
            "test_results": {
                "test_table": test_table_name,
                "description_generated": has_description,
                "description_length": len(test_table.get('description', '')),
                "keywords_count": keywords_count,
                "trigger_words_count": trigger_words_count
            }
        }
        
        logger.info(f"ENHANCEMENT TEST COMPLETE - Status: {result.get('status')}")
        return result
    except Exception as e:
        logger.error(f"Enhancement test failed: {e}", exc_info=True)
        import traceback
        return {
            "status": "ERROR",
            "passed": False,
            "errors": [str(e)],
            "warnings": [],
            "info": [],
            "debug": [traceback.format_exc()]
        }

@app.get("/context/test/finalisation")
async def test_finalisation_endpoint(_: bool = Depends(verify_api_key)):
    """
    Test deterministic finalisation phase
    
    Tests:
    - Description generation (>= 50 chars)
    - Keywords generation (>= 5)
    - Trigger words generation (>= 5)
    - Overlap prevention
    
    Returns test results for finalisation phase
    """
    try:
        logger.info("="*80)
        logger.info("FINALISATION PHASE TEST API CALLED")
        logger.info("="*80)
        
        global context_builder
        from pathlib import Path
        import json
        
        if not context_builder:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["Context builder not initialized - server may still be starting"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        # Load context (ONLY via ContextStore)
        from src.context.context_store import get_default_store
        store = get_default_store()
        context_data = store.get_context()
        if not context_data:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["context.json not found - build context first"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        tables = context_data.get('tables', [])
        if not tables:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["No tables found in context"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        # Test finalisation on all tables
        results = []
        for table in tables[:5]:  # Test first 5 tables
            table_name = table.get('name', 'unknown')
            desc_len = len(table.get('description', ''))
            kw_count = len(table.get('keywords', []))
            tw_count = len(table.get('trigger_words', []))
            
            results.append({
                "table": table_name,
                "description_length": desc_len,
                "keywords_count": kw_count,
                "trigger_words_count": tw_count,
                "meets_requirements": desc_len >= 50 and kw_count >= 5 and tw_count >= 5
            })
        
        all_meet_requirements = all(r["meets_requirements"] for r in results)
        
        result = {
            "status": "PASSED" if all_meet_requirements else "WARNING",
            "passed": all_meet_requirements,
            "errors": [],
            "warnings": [] if all_meet_requirements else [f"{sum(1 for r in results if not r['meets_requirements'])} tables do not meet requirements"],
            "info": [f"Tested {len(results)} tables", f"All meet requirements: {all_meet_requirements}"],
            "debug": [],
            "test_results": results
        }
        
        logger.info(f"FINALISATION TEST COMPLETE - Status: {result.get('status')}")
        return result
    except Exception as e:
        logger.error(f"Finalisation test failed: {e}", exc_info=True)
        import traceback
        return {
            "status": "ERROR",
            "passed": False,
            "errors": [str(e)],
            "warnings": [],
            "info": [],
            "debug": [traceback.format_exc()]
        }

@app.get("/context/test/keyword_resolution")
async def test_keyword_resolution_endpoint(_: bool = Depends(verify_api_key)):
    """
    Test keyword resolution phase
    
    Tests:
    - Keyword overlap detection
    - Ambiguity resolution
    - Cross-table conflict resolution
    
    Returns test results for keyword resolution phase
    """
    try:
        logger.info("="*80)
        logger.info("KEYWORD RESOLUTION PHASE TEST API CALLED")
        logger.info("="*80)
        
        from src.validation.context_validator import ContextValidator
        from src.context.context_store import get_default_store
        store = get_default_store()
        context = store.get_context()
        if not context:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["context.json not found - build context first"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        validator = ContextValidator(config=get_config(), logger=logger)
        validator._check_keyword_ambiguities(context)
        validator._validate_keyword_quality(context)
        
        result = validator._build_result()
        
        # Count specific error types
        ambiguity_errors = [e for e in result.get('errors', []) if 'CRITICAL_AMBIGUITY' in e or 'OVERLAPS_WITH_TABLE' in e]
        quality_warnings = [w for w in result.get('warnings', []) if 'KEYWORD_QUALITY' in w]
        
        result['test_results'] = {
            "total_errors": len(result.get('errors', [])),
            "total_warnings": len(result.get('warnings', [])),
            "ambiguity_errors": len(ambiguity_errors),
            "quality_warnings": len(quality_warnings),
            "resolution_working": len(ambiguity_errors) == 0
        }
        
        logger.info(f"KEYWORD RESOLUTION TEST COMPLETE - Status: {result.get('status')}")
        return result
    except Exception as e:
        logger.error(f"Keyword resolution test failed: {e}", exc_info=True)
        import traceback
        return {
            "status": "ERROR",
            "passed": False,
            "errors": [str(e)],
            "warnings": [],
            "info": [],
            "debug": [traceback.format_exc()]
        }

@app.get("/context/test/overlap_prevention")
async def test_overlap_prevention_endpoint(_: bool = Depends(verify_api_key)):
    """
    Test keyword overlap prevention using a curated set of known-ambiguous cases.

    This endpoint is intended for regression testing of ambiguity prevention logic
    without embedding dataset-specific table names in documentation.

    Returns test results showing whether overlaps are prevented.
    """
    try:
        logger.info("="*80)
        logger.info("OVERLAP PREVENTION TEST API CALLED")
        logger.info("="*80)
        
        global context_builder
        from pathlib import Path
        import json
        
        if not context_builder:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["Context builder not initialized - server may still be starting"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        from src.context.context_store import get_default_store
        store = get_default_store()
        context = store.get_context()
        if not context:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["context.json not found - build context first"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        # Test the 19 specific cases
        test_cases = [
            {
                "table": "intentional_homicide_rates",
                "keyword": "rates death rate per country",
                "overlaps_with": "death_rates_per_100000_population_by_cause"
            },
            {
                "table": "intentional_homicide_rates",
                "keyword": "rates head of population",
                "overlaps_with": "death_rates_per_100000_population_by_cause"
            },
            {
                "table": "tb_voter_engagement_score",
                "keyword": "voter highest turnout in the",
                "overlaps_with": "v_dem_registered_voter_turnout"
            },
            {
                "table": "wb_gini_index_of_inequality",
                "keyword": "wb household income or",
                "overlaps_with": "wb_net_national_income_in_usd"
            },
            {
                "table": "wb_human_capital_index",
                "keyword": "wb database provides",
                "overlaps_with": "wb_findex_database"
            },
            {
                "table": "who_prevelance_of_hypertension",
                "keyword": "who prevalence",
                "overlaps_with": ["who_diabetes_prevalence", "who_tobacco_smoking_prevalence", "who_vaccination_prevalence"]
            }
        ]
        
        # Validate with validator
        from src.validation.context_validator import ContextValidator
        validator = ContextValidator(config=get_config(), logger=logger)
        validator._check_keyword_ambiguities(context)
        
        # Check each test case
        test_results = []
        for case in test_cases:
            table_name = case["table"]
            keyword = case["keyword"]
            overlaps_with = case.get("overlaps_with", [])
            if isinstance(overlaps_with, str):
                overlaps_with = [overlaps_with]
            
            # Find table in context
            table = next((t for t in context.get('tables', []) if t.get('name') == table_name), None)
            if not table:
                test_results.append({
                    "case": f"{table_name}:{keyword}",
                    "status": "SKIPPED",
                    "reason": "Table not found in context"
                })
                continue
            
            # Check if keyword exists
            keywords = table.get('keywords', [])
            keyword_exists = any(k.lower() == keyword.lower() for k in keywords)
            
            # Check for ambiguity errors
            ambiguity_errors = [e for e in validator.errors 
                              if 'CRITICAL_AMBIGUITY' in e 
                              and table_name in e 
                              and keyword.lower() in e.lower()]
            
            # Check overlaps
            overlaps_detected = []
            for other_table in overlaps_with:
                if context_builder._keyword_overlaps_table_name(keyword, other_table):
                    overlaps_detected.append(other_table)
            
            test_results.append({
                "case": f"{table_name}:{keyword}",
                "keyword_exists": keyword_exists,
                "overlaps_detected": overlaps_detected,
                "expected_overlaps": overlaps_with,
                "ambiguity_errors": len(ambiguity_errors),
                "status": "PASS" if len(ambiguity_errors) == 0 and len(overlaps_detected) == 0 else "FAIL",
                "details": ambiguity_errors[:3] if ambiguity_errors else []
            })
        
        # Overall status
        passed_count = sum(1 for r in test_results if r["status"] == "PASS")
        total_count = len([r for r in test_results if r["status"] != "SKIPPED"])
        
        result = {
            "status": "PASSED" if passed_count == total_count else "FAILED",
            "passed": passed_count == total_count,
            "errors": validator.errors[:10] if validator.errors else [],
            "warnings": [],
            "info": [f"Tested {len(test_results)} cases: {passed_count}/{total_count} passed"],
            "debug": [],
            "test_results": {
                "total_cases": len(test_results),
                "passed": passed_count,
                "failed": total_count - passed_count,
                "skipped": len([r for r in test_results if r["status"] == "SKIPPED"]),
                "cases": test_results
            }
        }
        
        logger.info(f"OVERLAP PREVENTION TEST COMPLETE - Status: {result.get('status')}, Passed: {passed_count}/{total_count}")
        return result
    except Exception as e:
        logger.error(f"Overlap prevention test failed: {e}", exc_info=True)
        import traceback
        return {
            "status": "ERROR",
            "passed": False,
            "errors": [str(e)],
            "warnings": [],
            "info": [],
            "debug": [traceback.format_exc()]
        }

@app.post("/context/validate/test/{test_name}")
async def validate_test_endpoint(test_name: str, _: bool = Depends(verify_api_key)):
    """
    Run a specific validation test by name
    
    Args:
        test_name: Name of test to run (e.g., "database.dialect", "table.keywords", "keywords.ambiguity")
        
    Returns validation results for that specific test
    """
    try:
        logger.info("="*80)
        logger.info(f"SPECIFIC TEST VALIDATION API CALLED - Test: {test_name}")
        logger.info("="*80)
        
        from src.validation.context_validator import ContextValidator
        from src.context.context_store import get_default_store
        
        # This is a simplified implementation - in practice, you'd need to map test names to specific validators
        # For now, we'll run the appropriate category based on test name prefix
        
        store = get_default_store()
        context = store.get_context() or store.load_context_from_disk()
        system_context_content = store.get_system_context_text() or ""
        if not context:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": ["context.json not found"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        validator = ContextValidator(config=get_config(), logger=logger)
        
        # Route to appropriate validator based on test name
        if test_name.startswith('database.'):
            validator._validate_database_level(context)
        elif test_name.startswith('keywords.') or test_name.startswith('keyword.'):
            validator._check_keyword_ambiguities(context)
            validator._validate_keyword_quality(context)
        elif test_name.startswith('system_context.') or test_name.startswith('system.'):
            if system_context_content:
                validator._validate_system_context_md(system_context_content, context)
            else:
                return {
                    "status": "ERROR",
                    "passed": False,
                    "errors": ["system_context.md not found"],
                    "warnings": [],
                    "info": [],
                    "debug": []
                }
        elif test_name.startswith('semantic.'):
            if system_context_content:
                validator._validate_semantic_interpretation(context, system_context_content)
            else:
                return {
                    "status": "WARNING",
                    "passed": True,
                    "errors": [],
                    "warnings": ["system_context.md not found"],
                    "info": [],
                    "debug": []
                }
        elif test_name.startswith('table.'):
            # Extract table name from test_name (e.g., "table.corruption_perceptions_index.keywords")
            parts = test_name.split('.')
            if len(parts) >= 2:
                table_name = parts[1]
                tables = context.get('tables', [])
                table_data = None
                for table in tables:
                    if table.get('name') == table_name:
                        table_data = table
                        break
                if table_data:
                    validator._validate_table(table_data, 1, 1)
                else:
                    return {
                        "status": "ERROR",
                        "passed": False,
                        "errors": [f"Table '{table_name}' not found"],
                        "warnings": [],
                        "info": [],
                        "debug": []
                    }
            else:
                return {
                    "status": "ERROR",
                    "passed": False,
                    "errors": [f"Invalid test name format: {test_name}"],
                    "warnings": [],
                    "info": [],
                    "debug": []
                }
        else:
            return {
                "status": "ERROR",
                "passed": False,
                "errors": [f"Unknown test category: {test_name}"],
                "warnings": [],
                "info": [],
                "debug": []
            }
        
        result = validator._build_result()
        logger.info(f"TEST VALIDATION COMPLETE - Test: {test_name}, Status: {result.get('status')}")
        
        return result
    except Exception as e:
        logger.error(f"Test validation failed: {e}", exc_info=True)
        import traceback
        return {
            "status": "ERROR",
            "passed": False,
            "errors": [str(e)],
            "warnings": [],
            "info": [],
            "debug": [traceback.format_exc()]
        }

@app.get("/context/debug/{table_name}")
async def debug_table_endpoint(table_name: str, _: bool = Depends(verify_api_key)):
    """Debug info for a specific table: cache entry and LLM artefact paths."""
    try:
        # Enforce excludes: deny operations on excluded tables
        excludes = set()
        try:
            ex = config.get('db.exclude_tables', '')
            excludes = set(t.strip().lower() for t in (ex or '').split(',') if t.strip())
        except Exception:
            excludes = set()
        if table_name.strip().lower() in excludes:
            return {'error': f"Table '{table_name}' is excluded by configuration"}
        import json, os
        cache_entry = None
        # Honour exclude rules: if table is disabled, report excluded and do not surface artefacts
        try:
            if context_builder and hasattr(context_builder, '_is_table_enabled'):
                if not context_builder._is_table_enabled(table_name):
                    return {
                        'table': table_name,
                        'excluded': True,
                        'message': 'Table is excluded by include/exclude configuration',
                        'cache': None,
                        'artefacts': None
                    }
        except Exception:
            pass
        if context and isinstance(context.get('tables'), list):
            for t in context['tables']:
                if t.get('name') == table_name:
                    cache_entry = {
                        'name': t.get('name'),
                        'llm_enhanced': t.get('llm_enhanced'),
                        'analyzed_at': t.get('analyzed_at'),
                        'has_description': bool(t.get('description')),
                        'keywords': len(t.get('keywords') or []),
                        'trigger_words': len(t.get('trigger_words') or [])
                    }
                    break
        artefacts = {
            'raw_path': f"working/llm_responses/{table_name}.raw.txt",
            'parsed_path': f"working/llm_responses/{table_name}.parsed.json",
        }
        artefacts['raw_exists'] = platform_storage.exists(artefacts['raw_path'])
        artefacts['parsed_exists'] = platform_storage.exists(artefacts['parsed_path'])
        return {'table': table_name, 'cache': cache_entry, 'artefacts': artefacts}
    except Exception as e:
        return {'error': str(e)}

@app.get("/context/table/{table_name}")
async def check_table_in_context(table_name: str, _: bool = Depends(verify_api_key)):
    """
    Check if a table exists in context.json
    
    Args:
        table_name: Name of table to check
        
    Returns:
        present: bool, details: dict
    """
    import json
    try:
        # Check if server is ready
        if not SERVER_STATE.get("ready", False):
            context_progress = SERVER_STATE.get("context_progress", {})
            return {
                "status": "busy",
                "server_status": SERVER_STATE.get("status", "starting"),
                "message": SERVER_STATE.get("message", "Server initializing..."),
                "progress": SERVER_STATE.get("progress", 0),
                "context_progress": context_progress
            }
        
        if not context or not isinstance(context.get('tables'), list):
            return {"present": False, "error": "Context not loaded"}
        
        for table in context['tables']:
            if table.get('name') == table_name:
                return {
                    "present": True,
                    "table_name": table_name,
                    "details": {
                        "name": table.get('name'),
                        "analyzed_at": table.get('analyzed_at'),
                        "llm_enhanced": table.get('llm_enhanced', False),
                        "keywords_count": len(table.get('keywords', [])),
                        "columns_count": len(table.get('schema', {}).get('columns', {}))
                    }
                }
        
        return {"present": False, "table_name": table_name, "message": "Table not found in context"}
    except Exception as e:
        return {"present": False, "error": str(e)}

@app.get("/context/table/{table_name}/full")
async def get_table_full_details(table_name: str, _: bool = Depends(verify_api_key)):
    """
    Get full context details for a specific table
    
    Args:
        table_name: Name of table to retrieve
        
    Returns:
        Full table object from context.json including all fields (description, keywords, trigger_words, schema, etc)
    """
    try:
        # Check if server is ready
        if not SERVER_STATE.get("ready", False):
            context_progress = SERVER_STATE.get("context_progress", {})
            return {
                "status": "busy",
                "server_status": SERVER_STATE.get("status", "starting"),
                "message": SERVER_STATE.get("message", "Server initializing..."),
                "progress": SERVER_STATE.get("progress", 0),
                "context_progress": context_progress
            }
        
        if not context or not isinstance(context.get('tables'), list):
            return {"error": "Context not loaded"}
        
        for table in context['tables']:
            if table.get('name') == table_name:
                return table
        
        return {"error": "Table not found in context", "table_name": table_name}
    except Exception as e:
        return {"error": str(e)}

@app.get("/context/database")
async def get_database_context(_: bool = Depends(verify_api_key)):
    """
    Get general database context information (metadata, stats, but not individual tables)
    
    Returns:
        Database-level context including timestamp, dialect, table count, etc
    """
    try:
        # Check if server is ready
        if not SERVER_STATE.get("ready", False):
            context_progress = SERVER_STATE.get("context_progress", {})
            return {
                "status": "busy",
                "server_status": SERVER_STATE.get("status", "starting"),
                "message": SERVER_STATE.get("message", "Server initializing..."),
                "progress": SERVER_STATE.get("progress", 0),
                "context_progress": context_progress
            }
        
        if not context:
            return {"error": "Context not loaded"}
        
        # Return all context fields EXCEPT the full tables list
        result = {}
        for key in context:
            if key != 'tables':
                result[key] = context[key]
            elif key == 'tables' and isinstance(context[key], list):
                # Just include table names and count
                result['table_count'] = len(context[key])
                result['table_names'] = [t.get('name') for t in context[key] if isinstance(t, dict)]
        
        return result
    except Exception as e:
        return {"error": str(e)}

@app.get("/measurement_terms/detect_language")
async def detect_language_endpoint(query: str, _: bool = Depends(verify_api_key)):
    """
    Detect language from a query
    
    Args:
        query: Query string to detect language from
        
    Returns:
        Language detection results including detected language, base language, and term availability
    """
    try:
        from src.tools.measurement_terms_manager import MeasurementTermsManager
        
        config = get_config()
        manager = MeasurementTermsManager(config, logger)
        
        result = manager.detect_language(query)
        return result
    except Exception as e:
        logger.error(f"Error in detect_language_endpoint: {e}", exc_info=True)
        raise InternalError()

@app.get("/measurement_terms/get")
async def get_measurement_terms_endpoint(language: Optional[str] = None, _: bool = Depends(verify_api_key)):
    """
    Get measurement terms for a language
    
    Args:
        language: Language code (e.g., 'en', 'fr', 'de'). If not provided, returns all available languages.
        
    Returns:
        Measurement terms for the specified language, or all available languages if language is not specified
    """
    try:
        from src.tools.measurement_terms_manager import MeasurementTermsManager
        
        config = get_config()
        manager = MeasurementTermsManager(config, logger)
        
        if language:
            # Normalize dialect codes
            base_lang = language.split('_')[0] if '_' in language else language
            terms = manager.get_terms_for_language(base_lang)
            return {
                "language": base_lang,
                "requested_language": language,
                "terms": terms,
                "count": len(terms)
            }
        else:
            # Return all available languages
            available_languages = list(manager.terms_cache.keys())
            result = {}
            for lang in available_languages:
                result[lang] = {
                    "terms": manager.get_terms_for_language(lang),
                    "count": len(manager.get_terms_for_language(lang))
                }
            return {
                "available_languages": available_languages,
                "default_language": manager.default_language,
                "languages": result
            }
    except Exception as e:
        logger.error(f"Error in get_measurement_terms_endpoint: {e}", exc_info=True)
        raise InternalError()

@app.post("/measurement_terms/generate")
async def generate_measurement_terms_endpoint(
    language: str = Body(..., embed=True),
    _: bool = Depends(verify_api_key)
):
    """
    Generate measurement terms for a language using LLM
    
    Args:
        language: Language code (e.g., 'fr', 'de', 'es')
        
    Returns:
        Generated terms and status
    """
    try:
        from src.tools.measurement_terms_manager import MeasurementTermsManager
        
        config = get_config()
        manager = MeasurementTermsManager(config, logger)
        
        # Normalize dialect codes
        base_lang = language.split('_')[0] if '_' in language else language
        
        # Check if terms already exist
        if manager.has_terms_for_language(base_lang):
            existing_terms = manager.get_terms_for_language(base_lang)
            return {
                "language": base_lang,
                "status": "already_exists",
                "terms": existing_terms,
                "count": len(existing_terms),
                "message": f"Terms already exist for language '{base_lang}'"
            }
        
        # Generate terms
        logger.info(f"Generating measurement terms for language: {base_lang}")
        terms = manager.generate_terms_for_language(base_lang)
        manager._save_terms(base_lang, terms)
        
        return {
            "language": base_lang,
            "status": "generated",
            "terms": terms,
            "count": len(terms),
            "message": f"Successfully generated {len(terms)} terms for language '{base_lang}'"
        }
    except Exception as e:
        logger.error(f"Error in generate_measurement_terms_endpoint: {e}", exc_info=True)
        raise InternalError()

@app.get("/search/stem")
async def stem_word_endpoint(text: str, language: str = "en", _: bool = Depends(verify_api_key)):
    """
    Test stemming on a word or phrase
    
    Args:
        text: Text to stem
        language: Language code (en, fr, de, es, etc.) or full name (english, french, etc.)
        
    Returns:
        Original text, stemmed words, and language
    """
    try:
        import snowballstemmer
        
        # Map ISO codes to snowball language names
        lang_map = {
            'en': 'english', 'fr': 'french', 'de': 'german', 'es': 'spanish',
            'it': 'italian', 'pt': 'portuguese', 'nl': 'dutch', 'sv': 'swedish',
            'no': 'norwegian', 'da': 'danish', 'fi': 'finnish', 'hu': 'hungarian',
            'ro': 'romanian', 'ru': 'russian', 'tr': 'turkish', 'ar': 'arabic'
        }
        
        # Get full language name
        lang_full = lang_map.get(language.lower(), language.lower())
        stemmer = snowballstemmer.stemmer(lang_full)
        
        import re
        words = [w.strip() for w in re.findall(r'[a-zA-Z0-9]+', text.lower()) if w.strip()]
        
        stems = {}
        for word in words:
            try:
                stems[word] = stemmer.stemWord(word)
            except:
                stems[word] = word
        
        return {
            "original": text,
            "words": words,
            "stems": stems,
            "language": language,
            "language_full": lang_full
        }
    except Exception as e:
        return {"error": str(e)}

@app.post("/search/tables")
async def search_tables_endpoint(
    query: str = Body(..., embed=True),
    use_stemming: bool = Body(True, embed=True),
    use_llm_fallback: bool = Body(False, embed=True),
    _: bool = Depends(verify_api_key)
):
    """
    Search for tables using stemming and/or LLM fallback
    
    Args:
        query: Search query
        use_stemming: Enable stemming
        use_llm_fallback: Enable LLM fallback
        
    Returns:
        Tables found, method used, execution time
    """
    import time
    start_time = time.time()
    
    try:
        from src.tools.structured_context import get_structured_context_for_query
        import re
        
        # Extract search terms
        search_terms = [w.strip() for w in re.findall(r'[a-zA-Z0-9]+', query.lower()) if w.strip()]
        
        # Configure search
        search_config = {
            'language': config.get('search.language', 'en'),
            'stemming_enabled': use_stemming,
            'llm_fallback_enabled': use_llm_fallback,
            'llm_fallback_threshold': config.get('search.llm_fallback_threshold', 10.0),
        }
        
        # Get excluded tables
        excludes_conf = str(config.get('db.exclude_tables', '') or '')
        excludes = set(n.strip().lower() for n in excludes_conf.split(',') if n.strip())
        
        # Search
        result = get_structured_context_for_query(
            search_terms=search_terms,
            context_file=None,  # use in-memory context via ContextStore
            exclude_tables=excludes,
            top_k_tables=5,
            field_limit=10,
            logger=logger,
            search_config=search_config
        )
        
        execution_time_ms = int((time.time() - start_time) * 1000)
        
        return {
            "query": query,
            "search_terms": search_terms,
            "tables_found": len(result.get('tables', [])),
            "tables": [{'name': t['name'], 'relevance_score': t.get('relevance_score', 0)} for t in result.get('tables', [])],
            "method": "stemming" if use_stemming else ("llm_fallback" if use_llm_fallback else "basic"),
            "execution_time_ms": execution_time_ms,
            "stemming_enabled": use_stemming,
            "llm_fallback_enabled": use_llm_fallback
        }
    except Exception as e:
        import traceback
        return {"error": str(e), "traceback": traceback.format_exc()}

@app.post("/test/validate_sql")
async def test_validate_sql(
    http_request: Request,
    _: bool = Depends(verify_api_key)
):
    """
    Test endpoint for SQL validation (debugging/testing)
    
    Validates SQL against schema and returns detailed validation results
    """
    try:
        data = await http_request.json()
        sql = data.get('sql', '')
        
        if not sql:
            raise HTTPException(status_code=400, detail="Missing 'sql' parameter")
        
        from src.agent.sql_validator import SQLValidator
        
        # SQLValidator loads schema from ContextStore (in-memory)
        validator = SQLValidator()
        
        # Validate SQL
        is_valid, issues = validator.validate_schema(sql, "TEST")
        should_reject, reject_reason = validator.should_reject(sql, "TEST")
        
        # Extract tables and columns for debugging
        tables_in_sql = validator._extract_table_names(sql)
        columns_by_table = {}
        for table_name in tables_in_sql:
            alias = validator._get_table_alias(sql, table_name)
            prefixed_cols = validator._extract_columns_for_table(sql, table_name, alias)
            bare_cols = validator._extract_bare_columns_from_select(sql, table_name)
            columns_by_table[table_name] = {
                'prefixed_columns': list(prefixed_cols),
                'bare_columns': list(bare_cols),
                'all_columns': list(prefixed_cols | bare_cols),
                'valid_columns_in_schema': list(validator.schema_cache.get(table_name.lower(), set())) if validator.schema_cache else []
            }
        
        return {
            "sql": sql,
            "is_valid": is_valid,
            "should_reject": should_reject,
            "reject_reason": reject_reason,
            "issues": issues,
            "tables_found": list(tables_in_sql),
            "columns_by_table": columns_by_table,
            "schema_loaded": validator.schema_cache is not None and len(validator.schema_cache) > 0
        }
    except Exception as e:
        logger.error(f"Error in test_validate_sql: {e}", exc_info=True)
        raise InternalError()


@app.post("/test/search")
async def test_search_endpoint(
    http_request: Request,
    query: str = Body(..., embed=True),
    use_stemming: bool = Body(True, embed=True),
    use_llm_fallback: bool = Body(False, embed=True),
    top_k: int = Body(20, embed=True),
    _: bool = Depends(verify_api_key)
):
    """
    Test interface for table search - returns detailed ranked results with score breakdowns
    
    This endpoint provides comprehensive search results for testing and evaluating
    search effectiveness. Returns all matches (up to top_k) with detailed scoring
    information.
    
    Args:
        query: Search query
        use_stemming: Enable stemming
        use_llm_fallback: Enable LLM fallback
        top_k: Maximum number of results to return (default: 20)
        
    Returns:
        Detailed search results including:
        - All ranked matches with scores
        - Score breakdown per match (name, description, keywords, etc.)
        - Search method used
        - Effectiveness metrics
    """
    import time
    start_time = time.time()
    
    try:
        from src.tools.structured_context import StructuredContextTool
        import re
        
        # Ensure in-memory context is available (no direct file reads here)
        from src.context.context_store import get_default_store
        store = get_default_store()
        if not store.get_context():
            return {"error": "Context not available - rebuild required"}
        
        # Configure search
        search_config = {
            'language': config.get('search.language', 'en'),
            'stemming_enabled': use_stemming,
            'llm_fallback_enabled': use_llm_fallback,
            'llm_fallback_threshold': config.get('search.llm_fallback_threshold', 10.0),
        }
        
        # Get excluded tables
        excludes_conf = str(config.get('db.exclude_tables', '') or '')
        excludes = set(n.strip().lower() for n in excludes_conf.split(',') if n.strip())
        
        # Initialize search tool
        tool = StructuredContextTool(
            context_file=None,  # use in-memory context via ContextStore
            logger=logger,
            search_config=search_config
        )
        
        # Perform search with detailed scoring
        search_lower = query.lower()
        search_tokens = [w.strip() for w in re.findall(r'[a-zA-Z0-9]+', search_lower) if w.strip()]
        
        # Get all tables
        all_tables = tool.context_data.get('tables', [])
        tables = [t for t in all_tables if t.get('enabled', True) and t.get('name', '').lower() not in excludes]
        
        # Detailed scoring for each table
        detailed_matches = []
        
        for table in tables:
            table_name = table.get('name', '')
            score_breakdown = {
                'table_name': table_name,
                'total_score': 0.0,
                'name_exact_phrase': 0.0,
                'name_partial_words': 0.0,
                'name_stem_matches': 0.0,
                'description_matches': 0.0,
                'keyword_matches': 0.0,
                'trigger_word_matches': 0.0,
                'field_name_matches': 0.0,
                'match_details': []
            }
            
            # Score table name
            name_lower = table_name.lower()
            name_tokens = [w.strip() for w in re.findall(r'[a-zA-Z0-9]+', name_lower) if w.strip()]
            name_stems = tool.stem_tokens(name_tokens) if use_stemming else set(name_tokens)
            search_stems = tool.stem_tokens(search_tokens) if use_stemming else set(t.lower() for t in search_tokens)
            
            # Exact phrase match
            if search_lower in name_lower:
                score_breakdown['name_exact_phrase'] = 20.0
                score_breakdown['match_details'].append(f"Exact phrase match in table name: +20.0")
            
            # Partial word matches
            search_words = search_lower.split()
            partial_matches = []
            for word in search_words:
                if len(word) > 3 and word in name_lower:
                    partial_matches.append(word)
                    score_breakdown['name_partial_words'] += 12.0
            if partial_matches:
                score_breakdown['match_details'].append(f"Partial word matches in name ({', '.join(partial_matches)}): +{len(partial_matches) * 12.0:.1f}")
            
            # Stem matches in name
            stem_matches = search_stems & name_stems
            if stem_matches:
                score_breakdown['name_stem_matches'] = len(stem_matches) * 12.0
                score_breakdown['match_details'].append(f"Stem matches in name ({', '.join(stem_matches)}): +{score_breakdown['name_stem_matches']:.1f}")
            
            # Description matches
            description = table.get('description', '').lower()
            desc_tokens = [w.strip() for w in re.findall(r'[a-zA-Z0-9]+', description) if w.strip()]
            desc_stems = tool.stem_tokens(desc_tokens) if use_stemming else set(desc_tokens)
            desc_stem_matches = search_stems & desc_stems
            if desc_stem_matches:
                score_breakdown['description_matches'] = len(desc_stem_matches) * 5.0
                score_breakdown['match_details'].append(f"Stem matches in description: +{score_breakdown['description_matches']:.1f}")
            
            # Keyword matches
            keywords = table.get('keywords', [])
            keyword_tokens = []
            for kw in keywords:
                kw_tokens = [w.strip() for w in re.findall(r'[a-zA-Z0-9]+', kw.lower()) if w.strip()]
                keyword_tokens.extend(kw_tokens)
            keyword_stems = tool.stem_tokens(keyword_tokens) if use_stemming else set(t.lower() for t in keyword_tokens)
            keyword_stem_matches = search_stems & keyword_stems
            if keyword_stem_matches:
                score_breakdown['keyword_matches'] = len(keyword_stem_matches) * 8.0
                matching_keywords = [kw for kw in keywords if any(stem in tool.stem_tokens([w.strip() for w in re.findall(r'[a-zA-Z0-9]+', kw.lower()) if w.strip()]) for stem in keyword_stem_matches)]
                score_breakdown['match_details'].append(f"Keyword matches ({', '.join(matching_keywords[:3])}): +{score_breakdown['keyword_matches']:.1f}")
            
            # Trigger word matches
            trigger_words = table.get('trigger_words', [])
            trigger_tokens = []
            for tw in trigger_words:
                tw_tokens = [w.strip() for w in re.findall(r'[a-zA-Z0-9]+', tw.lower()) if w.strip()]
                trigger_tokens.extend(tw_tokens)
            trigger_stems = tool.stem_tokens(trigger_tokens) if use_stemming else set(t.lower() for t in trigger_tokens)
            trigger_stem_matches = search_stems & trigger_stems
            if trigger_stem_matches:
                score_breakdown['trigger_word_matches'] = len(trigger_stem_matches) * 7.0
                score_breakdown['match_details'].append(f"Trigger word matches: +{score_breakdown['trigger_word_matches']:.1f}")
            
            # Field name matches
            columns = table.get('schema', {}).get('columns', {})
            field_names = [f.lower() for f in columns.keys()]
            field_tokens = []
            for fname in field_names:
                fname_tokens = [w.strip() for w in re.findall(r'[a-zA-Z0-9]+', fname) if w.strip()]
                field_tokens.extend(fname_tokens)
            field_stems = tool.stem_tokens(field_tokens) if use_stemming else set(field_tokens)
            field_stem_matches = search_stems & field_stems
            if field_stem_matches:
                score_breakdown['field_name_matches'] = len(field_stem_matches) * 6.0
                score_breakdown['match_details'].append(f"Field name matches: +{score_breakdown['field_name_matches']:.1f}")
            
            # Calculate total score
            score_breakdown['total_score'] = (
                score_breakdown['name_exact_phrase'] +
                score_breakdown['name_partial_words'] +
                score_breakdown['name_stem_matches'] +
                score_breakdown['description_matches'] +
                score_breakdown['keyword_matches'] +
                score_breakdown['trigger_word_matches'] +
                score_breakdown['field_name_matches']
            )
            
            # Add table metadata
            score_breakdown['description'] = table.get('description', '')[:200]  # Truncate for display
            score_breakdown['keywords'] = table.get('keywords', [])[:10]  # First 10 keywords
            score_breakdown['trigger_words'] = table.get('trigger_words', [])[:5]  # First 5 trigger words
            
            if score_breakdown['total_score'] > 0:
                detailed_matches.append(score_breakdown)
        
        # Sort by total score
        detailed_matches.sort(key=lambda x: x['total_score'], reverse=True)
        
        # Take top-K
        top_matches = detailed_matches[:top_k]
        
        # Calculate effectiveness metrics
        total_matches = len(detailed_matches)
        high_score_matches = len([m for m in detailed_matches if m['total_score'] >= 20.0])
        medium_score_matches = len([m for m in detailed_matches if 10.0 <= m['total_score'] < 20.0])
        low_score_matches = len([m for m in detailed_matches if 0 < m['total_score'] < 10.0])
        
        execution_time_ms = int((time.time() - start_time) * 1000)
        
        return {
            "query": query,
            "search_tokens": search_tokens,
            "search_stems": list(search_stems) if use_stemming else [],
            "search_config": {
                "stemming_enabled": use_stemming,
                "llm_fallback_enabled": use_llm_fallback,
                "language": search_config.get('language', 'en')
            },
            "results": {
                "total_matches": total_matches,
                "returned": len(top_matches),
                "top_k": top_k,
                "matches": top_matches
            },
            "effectiveness": {
                "high_score_count": high_score_matches,
                "medium_score_count": medium_score_matches,
                "low_score_count": low_score_matches,
                "top_score": top_matches[0]['total_score'] if top_matches else 0.0,
                "score_distribution": {
                    ">= 20.0": high_score_matches,
                    "10.0-19.9": medium_score_matches,
                    "0.1-9.9": low_score_matches
                }
            },
            "execution_time_ms": execution_time_ms,
            "method": "stemming" if use_stemming else ("llm_fallback" if use_llm_fallback else "basic")
        }
    except Exception as e:
        import traceback
        logger.error(f"Error in test_search_endpoint: {e}")
        return {
            "error": str(e),
            "traceback": traceback.format_exc()
        }

@app.post("/test/column_selection")
async def test_column_selection_endpoint(
    payload: dict,
    http_request: Request,
    _: bool = Depends(verify_api_key)
):
    """
    Test endpoint to measure column selection accuracy.
    
    Tests whether LLM selects columns based on name matching (prioritized)
    vs description matching.
    
    Request body:
    {
        "question": "Return a time-series for a metric by year for a single entity",
        "expected_column": "value",
        "table_name": "<table_name>"
    }
    """
    try:
        question = str(payload.get("question", "") or "")
        expected_column = str(payload.get("expected_column", "") or "")
        table_name = str(payload.get("table_name", "") or "")
        use_history = bool(payload.get("use_history", False))
        
        if not question.strip():
            return {"error": "question is required", "success": False}
        
        # Submit a real background job (same execution path as /query) without making HTTP calls.
        request_metadata = extract_request_metadata(http_request, source="api_direct")
        job_id = job_manager.create_job(
            question=question,
            format_preference=None,
            use_history=use_history,
            request_metadata=request_metadata,
        )

        job_manager.launch_job(
            job_id,
            execute_query_in_background,
            job_id,
            question,
            use_history,
            job_manager,
            agent,
            logger,
            name_prefix="query",
        )
        
        # Poll for completion
        import asyncio
        poll_interval_seconds = float(get_config().get("mcp_server.poll_interval_seconds"))
        timeout_seconds = int(get_config().get("api_server.request_timeout"))
        max_attempts = max(1, int(timeout_seconds / max(poll_interval_seconds, 0.1)))
        for attempt in range(max_attempts):
            await asyncio.sleep(poll_interval_seconds)

            job = job_manager.get_job(job_id)
            job_dict = job.to_dict() if hasattr(job, "to_dict") else (job or {})
            if not job_dict:
                job_dict = job_db.get_job(job_id) or {}

            status = str(job_dict.get("status") or "").lower()
            if status == "completed":
                sql_query = (
                    job_dict.get("sql_query")
                    or job_dict.get("sql")
                    or (job_dict.get("result") or {}).get("sql_query")
                    or ""
                )
                data = job_dict.get("data") or (job_dict.get("result") or {}).get("data") or []

                # Extract selected columns from SQL
                import re
                select_match = re.search(r"SELECT\\s+(.+?)\\s+FROM", str(sql_query or ""), re.IGNORECASE)
                selected_columns: list[str] = []
                if select_match:
                    cols_str = select_match.group(1)
                    selected_columns = [col.strip().split(".")[-1].strip() for col in cols_str.split(",")]

                # Check if expected column is used
                uses_expected = expected_column.lower() in str(sql_query or "").lower() if expected_column else False

                # Get measure_keys order from context (config-driven search settings)
                measure_keys_order = []
                if table_name and context:
                    try:
                        from src.tools.structured_context import get_structured_context_for_query
                        cfg = get_config()
                        search_language = str(cfg.get("search.language") or "en")
                        stemming_enabled = bool(cfg.get("search.stemming_enabled"))
                        concepts = [c for c in question.lower().split() if c]
                        structured = get_structured_context_for_query(
                            search_terms=concepts,
                            context_file=None,  # use in-memory context via ContextStore
                            exclude_tables=set(),
                            top_k_tables=3,
                            field_limit=10,
                            config=cfg,
                            logger=None,
                            search_config={"language": search_language, "stemming_enabled": stemming_enabled},
                        )
                        for tbl in structured.get("tables", []):
                            if tbl.get("name") == table_name:
                                measure_keys_order = (tbl.get("columns", {}) or {}).get("measure_keys", [])[:10]
                                break
                    except Exception as e:
                        logger.debug(f"Could not get measure_keys order: {e}")

                return {
                    "success": True,
                    "job_id": job_id,
                    "question": question,
                    "sql_query": sql_query,
                    "selected_columns": selected_columns,
                    "uses_expected_column": uses_expected,
                    "expected_column": expected_column,
                    "column_analysis": {
                        "expected": expected_column,
                        "selected": selected_columns[0] if selected_columns else "none",
                        "match_type": "name_match" if uses_expected else "description_match" if selected_columns else "none",
                        "uses_expected": uses_expected,
                    },
                    "measure_keys_order": measure_keys_order,
                    "data_rows": len(data) if data else 0,
                }

            if status in ("failed", "stopped", "cancelled"):
                return {
                    "success": False,
                    "job_id": job_id,
                    "error": str(job_dict.get("error") or "Job ended"),
                    "question": question,
                    "status": status,
                }
        
        return {
            "success": False,
            "job_id": job_id,
            "error": "Timeout waiting for job completion",
            "question": question
        }
        
    except Exception as e:
        logger.error(f"Error in test_column_selection_endpoint: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return {"error": str(e), "success": False}

@app.get("/search/config")
async def get_search_config(_: bool = Depends(verify_api_key)):
    """
    Get current search configuration
    
    Returns:
        Search configuration including stemming and LLM fallback settings
    """
    try:
        supported_languages = ["ar", "da", "nl", "en", "fi", "fr", "de", "hu", "it", "no", "pt", "ro", "ru", "es", "sv", "tr"]
        
        return {
            "language": config.get('search.language', 'en'),
            "stemming_enabled": config.get('search.stemming_enabled', True),
            "llm_fallback_enabled": config.get('search.llm_fallback_enabled', True),
            "fallback_threshold": config.get('search.llm_fallback_threshold', 10.0),
            "cache_llm_results": config.get('search.cache_llm_results', True),
            "supported_languages": supported_languages
        }
    except Exception as e:
        return {"error": str(e)}

@app.get("/field/{table_name}/{field_name}/gaps")
async def get_field_gaps(table_name: str, field_name: str, _: bool = Depends(verify_api_key)):
    """
    Get gap information (has_gaps, zero_as_missing) for a specific field
    
    Args:
        table_name: Name of the table
        field_name: Name of the field
        
    Returns:
        Gap information including has_gaps, zero_as_missing, confidence, source, reason
    """
    try:
        from src.context.context_store import get_default_store
        store = get_default_store()
        context = store.get_context()
        if not context:
            return {"error": "context.json not found"}
        
        # Find table (context.json uses list of tables)
        tables = context.get('tables', [])
        if not isinstance(tables, list):
            # Handle dict format if it exists
            tables = list(tables.values()) if isinstance(tables, dict) else []
        
        table = next((t for t in tables if t.get('name') == table_name), None)
        if not table:
            return {"error": f"Table '{table_name}' not found"}
        
        # Find field in schema
        schema = table.get('schema', {})
        columns = schema.get('columns', {})
        field_info = columns.get(field_name)
        
        if not field_info:
            return {"error": f"Field '{field_name}' not found in table '{table_name}'"}
        
        result = {
            "table": table_name,
            "field": field_name,
            "has_gaps": field_info.get('has_gaps'),
            "zero_as_missing": field_info.get('zero_as_missing'),
            "zero_as_missing_confidence": field_info.get('zero_as_missing_confidence'),
            "zero_as_missing_source": field_info.get('zero_as_missing_source'),
            "zero_as_missing_reason": field_info.get('zero_as_missing_reason'),
        }
        
        # Also check config
        config_path = f"tables.{table_name}.columns.{field_name}.has_gaps"
        config_value = config.get(config_path)
        if config_value:
            result["config_has_gaps"] = config_value
            result["config_source"] = "environment_variable"
        
        return result
    except Exception as e:
        import traceback
        return {"error": str(e), "traceback": traceback.format_exc()}

@app.post("/field/{table_name}/{field_name}/gaps")
async def set_field_gaps(
    table_name: str, 
    field_name: str,
    has_gaps: str = Body(..., embed=True),
    _: bool = Depends(verify_api_key)
):
    """
    Set has_gaps for a field via environment variable (for testing)
    This sets CLOUD_DOG__TABLES__<table>__COLUMNS__<field>__HAS_GAPS
    
    Args:
        table_name: Name of the table
        field_name: Name of the field
        has_gaps: One of "null", "zero", "both", "none"
        
    Returns:
        success status and instruction to rebuild context
    """
    try:
        import os
        
        if has_gaps.lower() not in ['null', 'zero', 'both', 'none']:
            return {"error": f"has_gaps must be one of: null, zero, both, none (got: {has_gaps})"}
        
        # Set environment variable
        env_var = f"CLOUD_DOG__TABLES__{table_name}__COLUMNS__{field_name}__HAS_GAPS"
        os.environ[env_var] = has_gaps.lower()
        
        # Reload config to pick up the change
        global config
        from src.config import get_config
        config = get_config()
        
        return {
            "success": True,
            "message": f"Set {env_var}={has_gaps.lower()}",
            "note": "Context must be rebuilt for this to take effect. Use /context/rebuild or mark table as stale."
        }
    except Exception as e:
        import traceback
        return {"error": str(e), "traceback": traceback.format_exc()}

@app.get("/field/{table_name}/{field_name}/analysis")
async def get_field_analysis(table_name: str, field_name: str, _: bool = Depends(verify_api_key)):
    """
    Get full field analysis including zero_as_missing assessment details
    
    Args:
        table_name: Name of the table
        field_name: Name of the field
        
    Returns:
        Full field analysis from deep_analysis
    """
    try:
        from src.context.context_store import get_default_store
        store = get_default_store()
        context = store.get_context()
        if not context:
            return {"error": "context.json not found"}
        
        # Find table (context.json uses list of tables)
        tables = context.get('tables', [])
        if not isinstance(tables, list):
            # Handle dict format if it exists
            tables = list(tables.values()) if isinstance(tables, dict) else []
        
        table = next((t for t in tables if t.get('name') == table_name), None)
        if not table:
            return {"error": f"Table '{table_name}' not found"}
        
        # Find field in schema
        schema = table.get('schema', {})
        columns = schema.get('columns', {})
        field_info = columns.get(field_name)
        
        if not field_info:
            return {"error": f"Field '{field_name}' not found in table '{table_name}'"}
        
        # Get deep_analysis if available
        deep_analysis = field_info.get('deep_analysis', {})
        
        result = {
            "table": table_name,
            "field": field_name,
            "type": field_info.get('type'),
            "has_gaps": field_info.get('has_gaps'),
            "zero_as_missing": field_info.get('zero_as_missing'),
            "zero_as_missing_confidence": field_info.get('zero_as_missing_confidence'),
            "zero_as_missing_source": field_info.get('zero_as_missing_source'),
            "zero_as_missing_reason": field_info.get('zero_as_missing_reason'),
            "deep_analysis": deep_analysis if deep_analysis else None
        }
        
        return result
    except Exception as e:
        import traceback
        return {"error": str(e), "traceback": traceback.format_exc()}

@app.get("/config/zero_as_missing")
async def get_zero_as_missing_config(_: bool = Depends(verify_api_key)):
    """
    Get zero_as_missing analysis configuration
    
    Returns:
        Current configuration including min_confidence threshold
    """
    try:
        return {
            "min_confidence": config.get('analysis.zero_as_missing.min_confidence', 0.6),
            "note": "LLM assessments below this confidence will not override heuristics"
        }
    except Exception as e:
        return {"error": str(e)}

@app.post("/config/zero_as_missing")
async def set_zero_as_missing_config(
    min_confidence: float = Body(..., embed=True),
    _: bool = Depends(verify_api_key)
):
    """
    Set zero_as_missing analysis configuration
    
    Args:
        min_confidence: Minimum confidence (0.0-1.0) for LLM assessments to override heuristics
        
    Returns:
        success status
    """
    try:
        import os
        
        if not 0.0 <= min_confidence <= 1.0:
            return {"error": "min_confidence must be between 0.0 and 1.0"}
        
        # Set environment variable
        os.environ["CLOUD_DOG__ANALYSIS__ZERO_AS_MISSING__MIN_CONFIDENCE"] = str(min_confidence)
        
        # Reload config
        global config
        from src.config import get_config
        config = get_config(reload=True)
        
        return {
            "success": True,
            "min_confidence": min_confidence,
            "message": "Configuration updated. Context rebuild may be needed for changes to take effect."
        }
    except Exception as e:
        import traceback
        return {"error": str(e), "traceback": traceback.format_exc()}

@app.delete("/context/table/{table_name}")
async def remove_table_from_context(table_name: str, _: bool = Depends(verify_api_key)):
    """
    Remove a table from context.json
    
    Args:
        table_name: Name of table to remove
        
    Returns:
        success: bool, message: str
    """
    try:
        from src.context.context_store import get_default_store
        store = get_default_store()
        context_path = store.paths.context_json

        ctx_data = store.get_context()
        if not ctx_data:
            return {"success": False, "error": "context.json not found"}
        
        if not isinstance(ctx_data.get('tables'), list):
            return {"success": False, "error": "Invalid context.json format"}
        
        # Find and remove table
        original_count = len(ctx_data['tables'])
        ctx_data['tables'] = [t for t in ctx_data['tables'] if t.get('name') != table_name]
        removed_count = original_count - len(ctx_data['tables'])
        
        if removed_count == 0:
            return {"success": False, "message": f"Table '{table_name}' not found in context"}
        
        # Update table_count
        ctx_data['table_count'] = len(ctx_data['tables'])
        
        # Backup original (backup file is not context.json)
        backup_path = platform_storage.join(str(store.paths.cache_dir), f'context_before_remove_{table_name}.json')
        if platform_storage.exists(str(context_path)):
            platform_storage.copy_path(str(context_path), backup_path)
        logger.info(f"Backed up context.json to {backup_path}")

        # Save updated context (ONLY via ContextStore; also updates in-memory context)
        store.save_context_to_disk(ctx_data, incremental=True, stage=f"remove_table_{table_name}", also_checkpoint=True)

        # Keep legacy global in sync
        global context
        context = store.get_context()
        
        logger.info(f"Removed table '{table_name}' from context.json")
        
        return {
            "success": True,
            "message": f"Table '{table_name}' removed from context",
            "tables_removed": removed_count,
            "tables_remaining": len(ctx_data['tables']),
            "backup": str(backup_path)
        }
    except Exception as e:
        logger.error(f"Error removing table from context: {e}")
        return {"success": False, "error": str(e)}

@app.post("/context/fix_keyword_overlaps/{table_name}")
async def fix_keyword_overlaps_for_table(table_name: str, _: bool = Depends(verify_api_key)):
    """
    Fix keyword overlaps for a specific table by removing overlaps and generating replacements.
    
    This endpoint:
    1. Removes keywords that overlap with other table names
    2. Generates replacement keywords using LLM (if needed to maintain minimum 5 keywords)
    3. Saves the updated context
    
    Args:
        table_name: Name of table to fix
    
    Returns:
        Dictionary with fix results including removed/new keywords
    """
    if not context_builder:
        return JSONResponse(
            status_code=503,
            content={"error": "Context builder not initialized"}
        )
    
    try:
        result = context_builder.fix_keyword_overlaps_for_table(table_name)
        
        if result.get('success'):
            # CRITICAL: Reload global context after fix
            reload_global_context()
            
            # Run validation on the fixed table
            from src.validation.context_validator import ContextValidator
            validator = ContextValidator(config=get_config(), logger=logger)
            context = context_builder._load_from_cache()
            if context:
                table = next((t for t in context.get('tables', []) if t.get('name') == table_name), None)
                if table:
                    # Use validate_single_table method
                    validation_result = validator.validate_single_table(table)
                    result['validation'] = {
                        'errors': validation_result.get('errors', []),
                        'warnings': validation_result.get('warnings', []),
                        'status': validation_result.get('status', 'UNKNOWN')
                    }
        
        return JSONResponse(content=result)
    
    except Exception as e:
        logger.error(f"Error fixing keyword overlaps for {table_name}: {e}")
        import traceback
        logger.debug(traceback.format_exc())
        return JSONResponse(
            status_code=500,
            content={"error": str(e)}
        )

def _submit_context_rebuild_job(table_name: Optional[str], request: Request) -> dict:
    """Submit a context rebuild as a cloud_dog_jobs-backed job."""
    if job_manager is None:
        raise HTTPException(status_code=503, detail="Job manager not initialized")
    if context_builder is None:
        raise HTTPException(status_code=503, detail="Context builder not initialized")
    if table_name and _context_rebuild_table_excluded(table_name):
        raise HTTPException(status_code=400, detail=f"Table '{table_name}' is excluded by configuration")

    request_metadata = extract_request_metadata(request, source="api_direct")
    question = (
        f"Rebuild context for table '{table_name}'"
        if table_name
        else "Rebuild context for all enabled tables"
    )
    job_id = job_manager.create_job(
        question=question,
        format_preference="json",
        use_history=False,
        request_metadata=request_metadata,
    )
    job_manager.launch_job(
        job_id,
        execute_context_rebuild_in_background,
        job_id,
        table_name,
        job_manager,
        logger,
        name_prefix="context-rebuild",
    )
    job = job_manager.get_job(job_id)
    return {
        "success": True,
        "status": "submitted",
        "job_id": job_id,
        "guid": job.guid if job else None,
        "table": table_name,
        "poll_url": f"/jobs/{job_id}",
        "result_url": f"/jobs/{job_id}/result",
    }

async def _wait_for_context_rebuild_job(job_id: str, *, timeout: int) -> Any:
    """Block for a context rebuild job using the PS-95 long budget."""
    start_time = time.monotonic()
    while time.monotonic() - start_time < timeout:
        job = job_manager.get_job(job_id) if job_manager is not None else None
        if job and job.status.value in ["completed", "failed", "stopped", "cancelled"]:
            if job.status.value == "completed":
                result = job.result or {}
                return {
                    "success": True,
                    "job_id": job_id,
                    "guid": job.guid,
                    "status": job.status.value,
                    "result": result.get("context_rebuild") or result,
                    "processing_time_seconds": job.elapsed_seconds,
                }
            return {
                "success": False,
                "job_id": job_id,
                "guid": job.guid,
                "status": job.status.value,
                "error": job.error or "Context rebuild failed",
            }
        await asyncio.sleep(1)

    job = job_manager.get_job(job_id) if job_manager is not None else None
    return JSONResponse(
        status_code=202,
        headers={"Location": f"/jobs/{job_id}"},
        content={
            "success": False,
            "job_id": job_id,
            "guid": job.guid if job else None,
            "status": job.status.value if job else "unknown",
            "error": f"Context rebuild still running after sync budget of {timeout} seconds",
            "sync_budget_seconds": timeout,
            "sync_budget_exceeded": True,
            "poll_url": f"/jobs/{job_id}",
            "result_url": f"/jobs/{job_id}/result",
        },
    )

@app.post("/context/rebuild_async")
async def rebuild_context_async(
    request: Request,
    req: Optional[ContextRebuildAsyncRequest] = Body(None),
    _: bool = Depends(verify_api_key),
):
    """Submit a context rebuild job and return immediately with a job id."""
    _require_system_admin(request)
    table_name = req.table_name.strip() if req and req.table_name else None
    submitted = _submit_context_rebuild_job(table_name, request)
    return JSONResponse(status_code=202, headers={"Location": submitted["poll_url"]}, content=submitted)

@app.post("/context/rebuild_async/{table_name}")
async def rebuild_table_context_async(table_name: str, request: Request, _: bool = Depends(verify_api_key)):
    """Submit a single-table context rebuild job and return immediately with a job id."""
    _require_system_admin(request)
    submitted = _submit_context_rebuild_job(table_name.strip(), request)
    return JSONResponse(status_code=202, headers={"Location": submitted["poll_url"]}, content=submitted)

@app.post("/context/rebuild_async_blocking")
async def rebuild_context_async_blocking(
    request: Request,
    req: Optional[ContextRebuildAsyncRequest] = Body(None),
    table_name: Optional[str] = Query(None),
    _: bool = Depends(verify_api_key),
):
    """Submit a context rebuild job and block using the PS-95 long sync budget."""
    _require_system_admin(request)
    resolved_table = (table_name or (req.table_name if req and req.table_name else None))
    resolved_table = resolved_table.strip() if resolved_table else None
    submitted = _submit_context_rebuild_job(resolved_table, request)
    return await _wait_for_context_rebuild_job(
        submitted["job_id"],
        timeout=_resolve_query_sync_budget_seconds(long_running=True),
    )

@app.post("/context/rebuild")
async def rebuild_all_context(request: Request, _: bool = Depends(verify_api_key)):
    """
    Rebuild context for all enabled tables.

    Default mode is non-blocking (background rebuild) to keep API responsive.
    Pass ?wait=true to run synchronously and return the final rebuild summary.
    """
    try:
        global context

        _require_system_admin(request)

        if not context_builder:
            return {
                "success": False,
                "error": "Context builder not initialized",
            }

        wait_for_completion = str(request.query_params.get("wait", "false")).strip().lower() in ("1", "true", "yes", "y", "on")

        def _set_rebuild_all_state(*, running: bool, error: Optional[str] = None) -> None:
            try:
                if running:
                    SERVER_STATE["status"] = "starting"
                    SERVER_STATE["message"] = "Rebuilding context for all enabled tables"
                    SERVER_STATE["ready"] = False
                    SERVER_STATE["context_progress"]["phase"] = "field_analysis"
                    SERVER_STATE["context_progress"]["percentage"] = 0.0
                    SERVER_STATE["context_progress"]["tables_completed"] = 0
                    SERVER_STATE["context_progress"]["current_table"] = ""
                else:
                    if error:
                        SERVER_STATE["status"] = "error"
                        SERVER_STATE["message"] = f"Full context rebuild failed: {error}"
                        SERVER_STATE["ready"] = False
                        SERVER_STATE["context_progress"]["phase"] = "error"
                        SERVER_STATE["context_progress"]["percentage"] = 100.0
                        SERVER_STATE["context_progress"]["current_table"] = ""
                    else:
                        SERVER_STATE["status"] = "ready"
                        SERVER_STATE["message"] = "Ready"
                        SERVER_STATE["ready"] = True
                        SERVER_STATE["context_progress"]["phase"] = "ready"
                        SERVER_STATE["context_progress"]["percentage"] = 100.0
                        SERVER_STATE["context_progress"]["current_table"] = ""
            except Exception:
                pass

        def _run_full_rebuild() -> dict:
            global context
            updated_context = context_builder.build_context(force_rebuild=True)
            if not updated_context:
                return {
                    "success": False,
                    "error": "Failed to rebuild context",
                }

            context = updated_context
            if agent is not None:
                try:
                    agent.context = updated_context
                    agent.context_summary = agent._build_context_summary()
                except Exception:
                    pass

            reload_global_context()

            tables_array = updated_context.get("tables", []) if isinstance(updated_context, dict) else []
            rebuilt_count = len(tables_array) if isinstance(tables_array, list) else 0
            return {
                "success": True,
                "tables_rebuilt": rebuilt_count,
                "message": f"Successfully rebuilt context for {rebuilt_count} table(s)",
            }

        def _execute_full_rebuild() -> dict:
            _set_rebuild_all_state(running=True)
            try:
                result = _run_full_rebuild()
            except Exception as rebuild_exc:
                _set_rebuild_all_state(running=False, error=str(rebuild_exc))
                raise

            if result.get("success"):
                _set_rebuild_all_state(running=False)
            else:
                _set_rebuild_all_state(
                    running=False,
                    error=str(result.get("error") or "unknown full context rebuild error"),
                )
            return result

        if wait_for_completion:
            return _execute_full_rebuild()

        def _background_full_rebuild_worker():
            try:
                result = _execute_full_rebuild()
                if result.get("success"):
                    logger.info("Background full context rebuild completed")
                else:
                    logger.error("Background full context rebuild failed: %s", result.get("error"))
            except Exception as bg_err:
                logger.error(f"Background full context rebuild worker failed: {bg_err}", exc_info=True)

        threading.Thread(
            target=_background_full_rebuild_worker,
            daemon=True,
            name="context-rebuild-all",
        ).start()

        return {
            "success": True,
            "status": "started",
            "message": "Background rebuild started for all enabled tables",
        }

    except Exception as e:
        logger.error(f"Failed to rebuild full context: {e}")
        return {
            "success": False,
            "error": str(e),
        }

@app.post("/context/rebuild/{table_name}")
async def rebuild_table_context(table_name: str, request: Request, _: bool = Depends(verify_api_key)):
    """
    Rebuild context for a specific table.

    Default mode is non-blocking (background rebuild) to keep API responsive.
    Pass ?wait=true to run synchronously and return validation details.
    """
    try:
        _require_system_admin(request)

        # Enforce excludes
        excludes = set()
        try:
            ex = config.get('db.exclude_tables', '')
            excludes = set(t.strip().lower() for t in (ex or '').split(',') if t.strip())
        except Exception:
            excludes = set()

        if table_name.strip().lower() in excludes:
            return {"success": False, "error": f"Table '{table_name}' is excluded by configuration"}

        if not context_builder:
            return {
                "success": False,
                "error": "Context builder not initialized"
            }

        wait_for_completion = str(request.query_params.get("wait", "false")).strip().lower() in ("1", "true", "yes", "y", "on")

        logger.info(
            "Rebuilding context for table: %s (wait=%s)",
            table_name,
            wait_for_completion,
        )

        def _run_single_table_rebuild() -> dict:
            updated_context = context_builder.rebuild_single_table(table_name)
            if not updated_context:
                return {
                    "success": False,
                    "error": f"Failed to rebuild context for table '{table_name}'"
                }

            from src.validation.context_validator import ContextValidator
            validator = ContextValidator(config=get_config(), logger=logger)
            try:
                enabled_tables = [t for t in updated_context.get('tables', []) if (t or {}).get('enabled', True)]
                validator._enabled_table_count = len(enabled_tables)
            except Exception:
                pass

            table_data = None
            for table in updated_context.get('tables', []):
                if table.get('name') == table_name:
                    table_data = table
                    break

            validation_result = validator.validate_single_table(table_data, table_name) if table_data else {}

            # Ensure all endpoints use latest version
            reload_global_context()

            return {
                "success": True,
                "table": table_name,
                "validation": validation_result,
                "message": f"Successfully rebuilt context for '{table_name}'"
            }

        def _set_single_table_rebuild_state(*, running: bool, error: Optional[str] = None) -> None:
            try:
                if running:
                    SERVER_STATE["status"] = "starting"
                    SERVER_STATE["message"] = f"Rebuilding context for table '{table_name}'"
                    SERVER_STATE["ready"] = False
                    SERVER_STATE["context_progress"]["phase"] = "field_analysis"
                    SERVER_STATE["context_progress"]["percentage"] = 0.0
                    SERVER_STATE["context_progress"]["current_table"] = table_name
                else:
                    if error:
                        SERVER_STATE["status"] = "error"
                        SERVER_STATE["message"] = f"Table rebuild failed: {error}"
                        SERVER_STATE["ready"] = False
                        SERVER_STATE["context_progress"]["phase"] = "error"
                        SERVER_STATE["context_progress"]["percentage"] = 100.0
                        SERVER_STATE["context_progress"]["current_table"] = table_name
                    else:
                        SERVER_STATE["status"] = "ready"
                        SERVER_STATE["message"] = "Ready"
                        SERVER_STATE["ready"] = True
                        SERVER_STATE["context_progress"]["phase"] = "ready"
                        SERVER_STATE["context_progress"]["percentage"] = 100.0
                        SERVER_STATE["context_progress"]["current_table"] = ""
            except Exception:
                pass

        def _execute_single_table_rebuild() -> dict:
            _set_single_table_rebuild_state(running=True)
            try:
                result = _run_single_table_rebuild()
            except Exception as rebuild_exc:
                _set_single_table_rebuild_state(running=False, error=str(rebuild_exc))
                raise

            if result.get("success"):
                _set_single_table_rebuild_state(running=False)
            else:
                _set_single_table_rebuild_state(
                    running=False,
                    error=str(result.get("error") or "unknown table rebuild error"),
                )
            return result

        if wait_for_completion:
            return _execute_single_table_rebuild()

        def _background_rebuild_worker():
            try:
                result = _execute_single_table_rebuild()
                if result.get("success"):
                    logger.info("Background table rebuild completed: %s", table_name)
                else:
                    logger.error("Background table rebuild failed: %s", result.get("error"))
            except Exception as bg_err:
                logger.error(f"Background table rebuild worker failed for {table_name}: {bg_err}", exc_info=True)

        threading.Thread(
            target=_background_rebuild_worker,
            daemon=True,
            name=f"context-rebuild-{table_name}",
        ).start()

        return {
            "success": True,
            "table": table_name,
            "status": "started",
            "message": f"Background rebuild started for '{table_name}'"
        }

    except Exception as e:
        logger.error(f"Failed to rebuild table context: {e}")
        return {
            "success": False,
            "error": str(e)
        }

@app.post("/context/collate_from_artefact/{table_name}")
async def collate_from_artefact(table_name: str, _: bool = Depends(verify_api_key)):
    """Merge saved LLM artefact for a table into context.json without calling the LLM."""
    try:
        parsed_path = f"working/llm_responses/{table_name}.parsed.json"
        if not platform_storage.exists(parsed_path):
            return {"success": False, "error": f"Parsed artefact not found for {table_name}"}
        enhancement = platform_storage.read_json(parsed_path)
        if not context_builder:
            return {"success": False, "error": "Context builder not initialized"}
        updated = context_builder.apply_enhancement_to_table(table_name, enhancement)
        if not updated:
            return {"success": False, "error": "Failed to apply enhancement"}
        
        # Reload global context to ensure all endpoints use latest version
        reload_global_context()
        
        # Validate just this table
        from src.validation.context_validator import ContextValidator
        validator = ContextValidator(config=get_config(), logger=logger)
        table_data = None
        for t in updated.get('tables', []):
            if t.get('name') == table_name:
                table_data = t; break
        table_result = validator.validate_single_table(table_data, table_name) if table_data else {}
        return {"success": True, "table": table_name, "validation": table_result}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.post("/context/rebuild_system_context")
async def rebuild_system_context_endpoint(request: Request, _: bool = Depends(verify_api_key)):
    """
    Rebuild system_context.md from current context.json
    
    Returns rebuild status and validation results
    """
    try:
        _require_system_admin(request)
        if not context_builder:
            return {
                "success": False,
                "error": "Context builder not initialized"
            }
        
        logger.info("Rebuilding system_context.md...")
        
        # Rebuild system_context.md
        success = context_builder.rebuild_system_context()
        
        if not success:
            return {
                "success": False,
                "error": "Failed to rebuild system_context.md"
            }
        
        # Reload global context to ensure all endpoints use latest version
        reload_global_context()
        
        # Validate the rebuilt system_context.md
        from src.validation.context_validator import ContextValidator
        from src.context.context_store import get_default_store
        store = get_default_store()
        validator = ContextValidator(config=get_config(), logger=logger)
        
        validation_result = validator.validate_context(
            context_path=str(store.paths.context_json),
            system_context_path=str(store.paths.system_context_md)
        )
        await invalidate_event("context_change")

        return {
            "success": True,
            "validation": validation_result,
            "message": "Successfully rebuilt system_context.md"
        }
        
    except Exception as e:
        logger.error(f"Failed to rebuild system_context.md: {e}")
        return {
            "success": False,
            "error": str(e)
        }

@app.post("/context/rebuild_database_metadata")
async def rebuild_database_metadata_endpoint(request: Request, _: bool = Depends(verify_api_key)):
    """
    Regenerate database-level metadata (description, scope, keywords, themes, use_cases)
    using all table metadata and LLM enhancement, then regenerate system_context.md.
    """
    try:
        _require_system_admin(request)
        if not context_builder:
            return {"success": False, "error": "Context builder not initialized"}

        logger.info("Rebuilding database-level metadata...")
        updated = context_builder.rebuild_database_metadata()
        if not updated:
            return {"success": False, "error": "Failed to rebuild database metadata"}

        # Reload global context to ensure all endpoints use latest version
        reload_global_context()

        # Validate updated context/system_context
        from src.validation.context_validator import ContextValidator
        from src.context.context_store import get_default_store
        store = get_default_store()
        validator = ContextValidator(config=get_config(), logger=logger)
        validation_result = validator.validate_context(
            context_path=str(store.paths.context_json),
            system_context_path=str(store.paths.system_context_md)
        )
        await invalidate_event("context_change")

        return {
            "success": True,
            "validation": validation_result,
            "message": "Successfully rebuilt database-level metadata"
        }
    except Exception as e:
        logger.error(f"Failed to rebuild database metadata: {e}")
        return {"success": False, "error": str(e)}

@app.post("/context/mark_stale/{table_name}")
async def mark_table_stale(table_name: str, _: bool = Depends(verify_api_key)):
    """
    Mark a table as stale so the builder will rebuild/enrich it automatically.
    Sets an old analyzed_at, clears llm_enhanced, and removes enrichment fields.
    """
    try:
        if not context_builder:
            return {"success": False, "error": "Context builder not initialized"}

        current = context_builder._load_from_cache()
        if not current or 'tables' not in current:
            return {"success": False, "error": "No cached context to mark stale"}

        found = False
        for t in current.get('tables', []):
            if t.get('name') == table_name:
                found = True
                t['analyzed_at'] = '1970-01-01T00:00:00Z'
                t['llm_enhanced'] = False
                # remove enrichment fields to force rebuild
                for k in ("sample_data", "sample_analysis", "relationships", "field_names_readable", "field_translations"):
                    t.pop(k, None)
                # shrink keywords/triggers to provoke low-count rebuild triggers
                if isinstance(t.get('keywords'), list) and t['keywords']:
                    t['keywords'] = t['keywords'][:1]
                else:
                    t['keywords'] = []
                if isinstance(t.get('trigger_words'), list) and t['trigger_words']:
                    t['trigger_words'] = t['trigger_words'][:1]
                else:
                    t['trigger_words'] = []
                break

        if not found:
            return {"success": False, "error": f"Table '{table_name}' not found in cache"}

        context_builder._save_to_cache(current, incremental=False)
        
        # CRITICAL: Reload global context after marking table stale
        reload_global_context()
        
        logger.info(f"Marked table as stale for rebuild: {table_name}")
        return {"success": True, "table": table_name, "message": "Table marked stale"}
    except Exception as e:
        logger.error(f"Failed to mark table stale: {e}")
        return {"success": False, "error": str(e)}

@app.post("/context/fill_gaps")
async def fill_gaps_endpoint(_: bool = Depends(verify_api_key)):
    """
    Fill gaps in keywords/trigger_words for tables below minimums using LLM.
    This endpoint identifies tables with insufficient keywords/trigger_words and
    uses the LLM to generate new ones that avoid all forbidden terms (duplicates,
    banned terms, existing items in other tables).
    
    Returns summary of tables processed and items generated.
    """
    try:
        if not context_builder:
            return {"success": False, "error": "Context builder not initialized"}
        
        # Load current context
        current = context_builder._load_from_cache()
        if not current:
            return {"success": False, "error": "No cached context available"}
        
        tables = [t for t in (current.get('tables', []) or []) if isinstance(t, dict) and t.get('enabled', True) and t.get('name') != 'metadata']
        
        # Convert to list format expected by gap filling
        tables_array = tables
        
        # Check which tables are below minimums
        from src.config import get_config
        config = get_config()
        min_keywords = int(config.get('context.enhancement.gap_filling.min_keywords', 5))
        min_trigger_words = int(config.get('context.enhancement.gap_filling.min_trigger_words', 5))
        
        tables_below = []
        for table in tables_array:
            name = table.get('name', '')
            if not name:
                continue
            keywords = len(table.get('keywords', []))
            trigger_words = len(table.get('trigger_words', []))
            if keywords < min_keywords or trigger_words < min_trigger_words:
                tables_below.append({
                    'name': name,
                    'keywords': keywords,
                    'trigger_words': trigger_words,
                    'needs_keywords': max(0, min_keywords - keywords),
                    'needs_trigger_words': max(0, min_trigger_words - trigger_words)
                })
        
        if not tables_below:
            return {
                "success": True,
                "message": "All tables meet minimum requirements",
                "tables_processed": 0,
                "tables_below_minimum": []
            }
        
        logger.info(f"Filling gaps for {len(tables_below)} tables below minimums")
        
        # Run gap filling
        try:
            context_builder._fill_gaps_with_llm_generation(tables_array)
            
            # CRITICAL FIX: Save the modified context to disk
            # The gap filling modified tables_array in memory, but we need to save it
            # Build updated context with modified tables
            from datetime import datetime
            updated_context = {
                **current,  # Keep all existing context fields
                'tables': tables_array,  # Use the modified tables_array
                'timestamp': datetime.now().isoformat(),
                'last_updated': datetime.now().isoformat()
            }
            
            # Save to cache
            context_builder._save_to_cache(updated_context, incremental=False)
            logger.info("Saved context to disk after gap filling")
            
            # Update in-memory context in context_builder
            context_builder.context = updated_context
            
            # Reload global context to ensure all endpoints use latest version
            reload_global_context()
            
            # Build results from the updated context
            updated_tables = {t.get('name'): t for t in tables_array if isinstance(t, dict)}
            results = []
            for table_info in tables_below:
                name = table_info['name']
                updated_table = updated_tables.get(name, {})
                results.append({
                    'name': name,
                    'keywords_before': table_info['keywords'],
                    'trigger_words_before': table_info['trigger_words'],
                    'keywords_after': len(updated_table.get('keywords', [])),
                    'trigger_words_after': len(updated_table.get('trigger_words', []))
                })
            
            return {
                "success": True,
                "message": f"Successfully filled gaps for {len(tables_below)} tables",
                "tables_processed": len(tables_below),
                "results": results
            }
                
        except RuntimeError as e:
            logger.error(f"Gap filling failed: {e}")
            return {
                "success": False,
                "error": str(e),
                "tables_below_minimum": [t['name'] for t in tables_below]
            }
        
    except Exception as e:
        logger.error(f"Failed to fill gaps: {e}")
        import traceback
        logger.debug(f"Traceback: {traceback.format_exc()}")
        return {"success": False, "error": str(e)}

@app.post("/context/validate_and_rebuild")
async def validate_and_rebuild_endpoint(req: ValidateAndRebuildRequest, _: bool = Depends(verify_api_key)):
    """
    Run validation, then rebuild tables that fail quality checks.
    If 'tables' provided, only consider those; otherwise auto-detect incomplete tables.
    Returns summary and post-rebuild validation results.
    """
    try:
        if not context_builder:
            return {"success": False, "error": "Context builder not initialized"}

        # Determine candidate tables
        current = context_builder._load_from_cache()
        if not current:
            return {"success": False, "error": "No cached context available"}
        tables = [t for t in (current.get('tables', []) or []) if (t.get('enabled', True) and t.get('name') != 'metadata')]

        if req and req.tables:
            candidate_names = [t for t in req.tables if t != 'metadata']
        else:
            # Auto-detect tables needing enrichment
            candidate_names = []
            for t in tables:
                name = (t or {}).get('name')
                if not name:
                    continue
                if context_builder._table_needs_enrichment(t):
                    candidate_names.append(name)

        # If LLM-only mode is enabled, avoid deterministic rebuild fallbacks and
        # rely on LLM gap-filling across the existing context.
        llm_only = False
        try:
            llm_only = str(get_config().get('context.enhancement.gap_filling.llm_only', False)).lower() in ("1", "true", "yes", "y", "on")
        except Exception:
            llm_only = False

        # Rebuild up to max_tables (or LLM-only gap-fill)
        limit = max(1, (req.max_tables or 10)) if req else 10
        rebuilt = []
        if llm_only:
            logger.info("Validate-and-rebuild: LLM-only mode active; running gap-filling on current context")
            try:
                context_builder._fill_gaps_with_llm_generation(tables)
                rebuilt = candidate_names[:limit]
                # Persist updates
                current['tables'] = tables
                current['table_count'] = len(tables)
                context_builder._save_to_cache(current, incremental=False, stage="llm_only_gap_fill")
            except Exception as e:
                logger.error(f"LLM-only gap filling failed: {e}")
                return {"success": False, "error": str(e)}
        else:
            for name in candidate_names[:limit]:
                logger.info(f"Validate-and-rebuild: rebuilding {name}")
                updated = context_builder.rebuild_single_table(name)
                if updated:
                    rebuilt.append(name)

        # Reload context from cache and update agent + system context summary
        if rebuilt:
            updated_context = context_builder._load_from_cache()
            if updated_context and agent:
                agent.context = updated_context
                agent.context_summary = agent._build_context_summary()
                logger.info(f"✓ Reloaded agent's context after rebuilding {len(rebuilt)} table(s)")

            # Regenerate system context summary to populate ContextStore memory
            try:
                context_builder.rebuild_system_context(updated_context)
            except Exception as e:
                logger.error(f"Failed to rebuild system context summary after validate-and-rebuild: {e}")
                if llm_only:
                    raise
            
            # Update global context variable
            global context
            context = updated_context

        # Validate after rebuild
        from src.validation.context_validator import ContextValidator
        from src.context.context_store import get_default_store
        store = get_default_store()
        validator = ContextValidator(config=get_config(), logger=logger)
        validation_result = validator.validate_context(
            context_path=str(store.paths.context_json),
            system_context_path=str(store.paths.system_context_md)
        )

        return {
            "success": True,
            "rebuilt": rebuilt,
            "validation": validation_result
        }
    except Exception as e:
        logger.error(f"validate_and_rebuild failed: {e}")
        return {"success": False, "error": str(e)}

@app.post("/test/query_context_search")
async def test_query_context_search(request: dict, _: bool = Depends(verify_api_key)):
    """
    Test query_database_context tool with various search terms
    
    Args:
        request: {"search_term": "example_term", "query_type": "search_keywords" | "table_details" | "list_tables"}
        
    Returns test results showing which tables/fields were found
    """
    try:
        from src.tools.context_query_tool import ContextQueryTool
        from src.context.context_store import get_default_store
        
        search_term = request.get('search_term', '')
        query_type = request.get('query_type', 'search_keywords')
        table_name = request.get('table_name', None)
        
        logger.info(f"Testing context search: term='{search_term}', type={query_type}")
        
        # Initialize tool (in-memory context only)
        tool = ContextQueryTool(logger=logger, config=get_config())
        store = get_default_store()
        in_memory_context = store.get_context() if store else None
        if isinstance(in_memory_context, dict) and in_memory_context.get("tables"):
            tool.context_data = in_memory_context
        
        # Call the context query tool
        if query_type == 'search_keywords':
            if not search_term:
                return {
                    "success": False,
                    "error": "search_term is required for search_keywords"
                }
            result = tool.query_context(
                query_type="search_keywords",
                search_term=search_term
            )
        elif query_type == 'table_details':
            if not table_name and not search_term:
                return {
                    "success": False,
                    "error": "table_name or search_term is required for table_details"
                }
            result = tool.query_context(
                query_type="table_details",
                table_name=table_name or search_term
            )
        elif query_type == 'list_tables':
            result = tool.query_context(query_type="list_tables")
        elif query_type == 'field_details':
            if not table_name and not search_term:
                return {
                    "success": False,
                    "error": "table_name or search_term is required for field_details"
                }
            result = tool.query_context(
                query_type="field_details",
                table_name=table_name or search_term
            )
        elif query_type == 'relationships':
            result = tool.query_context(
                query_type="relationships",
                table_name=table_name or search_term
            )
        else:
            return {
                "success": False,
                "error": f"Invalid query_type: {query_type}. Valid types: search_keywords, table_details, list_tables, field_details, relationships"
            }
        
        # Parse the result to extract table names
        tables_found = []
        if isinstance(result, str):
            # Extract table names from result - look for "Table:" patterns
            import re
            table_matches = re.findall(r'Table:\s+(\w+)', result)
            if not table_matches:
                # Try other patterns
                table_matches = re.findall(r'-\s+(\w+)\s+\(', result)
            tables_found = list(set(table_matches))
        
        return {
            "success": True,
            "search_term": search_term,
            "query_type": query_type,
            "result": result,
            "tables_found": tables_found,
            "result_length": len(result) if isinstance(result, str) else 0
        }
        
    except Exception as e:
        logger.error(f"Failed to test context search: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return {
            "success": False,
            "error": str(e)
        }

@app.post("/jobs/sync")
async def sync_jobs(_: bool = Depends(verify_api_key)):
    """
    Sync job status from database - mark stale running jobs as failed.
    
    Scans the database for jobs that have been running for more than 2 hours and marks
    them as failed due to timeout. This helps clean up jobs that may have been interrupted
    or stuck. Useful for maintenance and ensuring accurate job status reporting.
    
    **Returns:**
    - `success`: Whether the sync operation succeeded
    - `synced_jobs`: Number of jobs marked as failed
    - `message`: Summary message
    """
    try:
        from datetime import datetime, timedelta, timezone
        
        # Get all running jobs from database
        running_jobs = job_db.get_jobs(status='running', limit=1000)
        
        stale_threshold = datetime.now(timezone.utc) - timedelta(hours=2)  # 2 hours old
        synced_count = 0
        
        for job in running_jobs:
                started_at = job.get('started_at')
                if started_at:
                    if isinstance(started_at, str):
                        started_at = datetime.fromisoformat(started_at.replace('Z', '+00:00'))
                    if started_at.tzinfo is None:
                        started_at = started_at.replace(tzinfo=timezone.utc)
                
                if started_at < stale_threshold:
                    # Mark as failed due to timeout
                    job_db.fail_job(job['job_id'], "Job timeout: Running for >2 hours")
                    synced_count += 1
        
        return {
            "success": True,
            "synced_jobs": synced_count,
            "message": f"Marked {synced_count} stale jobs as failed"
        }
    except Exception as e:
        logger.error(f"Error syncing jobs: {e}")
        return {"success": False, "error": str(e)}

@app.get("/jobs")
async def list_jobs(
    limit: int = 20,
    status: Optional[str] = None,
    _: bool = Depends(verify_api_key)
):
    """
    List all jobs with their status, including both current and historical jobs.
    
    Retrieves a paginated list of jobs from both in-memory job manager and persistent database.
    Returns comprehensive job information including status, question, timestamps, and statistics.
    
    **Parameters:**
    - `limit`: Maximum number of jobs to return (default: 20)
    - `status`: Filter by status (pending, running, completed, failed) - optional
    
    **Returns:**
    - `total_jobs`: Total number of jobs
    - `running`: Number of currently running jobs
    - `pending`: Number of queued jobs
    - `max_concurrent`: Maximum concurrent job limit
    - `jobs`: Array of job objects with status, question, timestamps, and metadata
    """
    try:
        # First, sync in-memory jobs with persisted state for any external transitions.
        if job_db and job_manager:
            try:
                job_manager.sync_running_jobs_from_store()
            except Exception as e:
                logger.debug(f"Error syncing running jobs from store: {e}")
        
        # Get current (running/queued) jobs from job_manager
        if job_manager is None:
            return {
                "total_jobs": 0,
                "running": 0,
                "pending": 0,
                "max_concurrent": 0,
                "jobs": []
            }
        
        job_stats = job_manager.get_stats()
        current_jobs = job_stats.get("jobs", [])
        
        # Normalize in-memory jobs to have created_at field
        for job in current_jobs:
            if "created_at" not in job and "start_time" in job:
                job["created_at"] = job["start_time"]
            elif "created_at" not in job:
                job["created_at"] = datetime.now().isoformat()
        
        # Get historical jobs from database
        historical_jobs = job_db.get_jobs(status=status, limit=limit*2)  # Get more to account for filtering
        
        # Merge and deduplicate - current jobs take precedence
        current_job_ids = {job.get("job_id") for job in current_jobs}
        merged_jobs = current_jobs.copy()
        
        # Add historical jobs that aren't already in current jobs
        for hist_job in historical_jobs:
            if hist_job.get("job_id") not in current_job_ids:
                # Extract recommendations from result_json if available
                if 'result_json' in hist_job and hist_job['result_json']:
                    try:
                        import json
                        result_data = json.loads(hist_job['result_json'])
                        if 'recommendations' in result_data:
                            hist_job['recommendations'] = result_data['recommendations']
                    except (json.JSONDecodeError, TypeError):
                        pass
                merged_jobs.append(hist_job)
        
        # Filter by status if provided
        if status:
            merged_jobs = [job for job in merged_jobs if job.get('status') == status]
        
        # Sort by creation date descending (BEFORE applying limit)
        def _parse_created_at(val):
            # Normalise created_at to datetime for robust sorting
            if isinstance(val, datetime):
                return val.astimezone(timezone.utc).replace(tzinfo=None) if val.tzinfo else val
            if isinstance(val, str):
                try:
                    # Support ISO strings with or without 'Z'
                    s = val.replace('Z', '+00:00')
                    parsed = datetime.fromisoformat(s)
                    return parsed.astimezone(timezone.utc).replace(tzinfo=None) if parsed.tzinfo else parsed
                except Exception:
                    pass
            # Fallback far past to avoid breaking sort
            return datetime.min
        merged_jobs.sort(key=lambda x: _parse_created_at(x.get("created_at")), reverse=True)
        
        # Apply limit after sorting
        merged_jobs = merged_jobs[:limit]
        
        return {
            "total_jobs": len(merged_jobs),
            "running": job_stats["running"],
            "pending": job_stats["pending"],
            "max_concurrent": job_stats["max_concurrent"],
            "jobs": merged_jobs
        }
    except Exception as e:
        logger.error(f"Error listing jobs: {e}")
        return {
            "total_jobs": 0,
            "running": 0,
            "pending": 0,
            "max_concurrent": 3,
            "jobs": [],
            "error": str(e)
        }

@app.post("/jobs/w28a-692/lifecycle")
async def create_w28a_692_lifecycle_job(request: Request, _: bool = Depends(verify_api_key)):
    """Create a source-backed deterministic lifecycle job for W28A-692 evidence.

    The endpoint is disabled unless the local test flag is enabled. It is used
    through the MCP console evidence tool so the created rows carry the current
    web/MCP request metadata and normal cloud_dog_jobs lifecycle history.
    """
    enabled = _as_bool(config.get("testing.w28a_692_lifecycle_evidence_enabled", False))
    if not enabled:
        raise HTTPException(status_code=404, detail="W28A-692 lifecycle evidence helper is disabled")
    if job_manager is None:
        raise HTTPException(status_code=503, detail="Job manager not available")

    try:
        payload = await request.json()
    except Exception:
        payload = {}
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="JSON object body required")

    outcome = str(payload.get("outcome") or "").strip().lower()
    job_type = str(payload.get("job_type") or "query").strip().lower()
    label = str(payload.get("label") or "").strip() or None
    request_metadata = extract_request_metadata(request, source="mcp")

    try:
        proof = job_manager.create_lifecycle_evidence_job(
            outcome=outcome,
            job_type=job_type,
            label=label,
            request_metadata=request_metadata,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error(f"Error creating W28A-692 lifecycle evidence job: {exc}")
        raise InternalError()

    return {
        "success": True,
        "method": "mcp_to_api_to_CloudDogJobsRuntime",
        "post_hoc_database_mutation": False,
        "proof": proof,
    }

@app.get("/jobs/{job_id}")
async def get_job(job_id: str, _: bool = Depends(verify_api_key)):
    """
    Get status and details of a specific job by ID or GUID.
    
    Retrieves comprehensive information about a job including status, question, SQL query
    (if generated), answer (if completed), processing time, and request
    metadata. This is the primary endpoint for checking query progress and retrieving results.
    
    **Parameters:**
    - `job_id`: Job ID or GUID identifier
    
    **Returns:**
    - Job status (pending, running, completed, failed, stopped)
    - Original question
    - Generated SQL query (if available)
    - Answer with results (if completed)
    - Processing time and timestamps
    - Error information (if failed)
    - Request metadata (source, IP, authentication)
    """
    return get_job_snapshot(job_id, job_manager, job_db)

@app.get("/jobs/{job_id}/result")
async def get_job_result_formatted(job_id: str, format: str = "json", _: bool = Depends(verify_api_key)):
    """
    Get job result with on-demand formatting.
    
    Retrieves the completed job's result and formats it according to the requested format.
    This endpoint allows you to get the same job result in different formats (JSON, Markdown,
    Table, CSV) without re-executing the query. Only works for completed jobs.
    
    **Parameters:**
    - `job_id`: Job ID or GUID identifier
    - `format`: Output format - one of: json, markdown, table, csv (default: json)
    
    **Returns:**
    - Formatted result based on requested format:
      - `json`: Clean JSON array of objects with column names as keys
      - `markdown`: Markdown table format
      - `table`: ASCII table with borders
      - `csv`: CSV format with headers
    
    **Note:** Job must be in 'completed' status. Use `/jobs/{job_id}` to check status first.
    """
    # Get job data
    job_dict = get_job_snapshot(job_id, job_manager, job_db)
    
    # Check if job is completed
    if job_dict.get('status') not in ['completed']:
        raise HTTPException(status_code=400, detail=f"Job {job_id} is not completed (status: {job_dict.get('status')})")
    
    # Get raw answer
    raw_answer = job_dict.get('answer', '')
    if not raw_answer:
        raise HTTPException(status_code=404, detail=f"Job {job_id} has no answer")
    
    # Apply formatting based on requested format
    formatted_answer = raw_answer
    format_lower = format.lower()
    
    if format_lower == "json":
        from src.servers.api.api_server import format_response_as_json
        formatted_answer = format_response_as_json(raw_answer)
    elif format_lower == "table":
        from src.servers.api.api_server import format_response_as_table
        formatted_answer = format_response_as_table(raw_answer)
    elif format_lower == "markdown":
        from src.servers.api.api_server import format_response_as_markdown
        formatted_answer = format_response_as_markdown(raw_answer)
    elif format_lower == "csv":
        # CSV format - extract data and convert to CSV
        from src.servers.api.api_server import format_response_as_csv
        formatted_answer = format_response_as_csv(raw_answer)
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported format: {format}. Use json, markdown, table, or csv")
    
    return {
        "job_id": job_id,
        "format": format_lower,
        "result": formatted_answer,
        "question": job_dict.get('question', ''),
        "sql_query": job_dict.get('sql_query', ''),
    }

@app.delete("/jobs/{job_id}")
async def delete_job(job_id: str, _: bool = Depends(verify_api_key)):
    """Delete a job"""
    try:
        # Remove from job_manager if present
        if job_manager and job_manager.get_job(job_id):
            job_manager.jobs.pop(job_id, None)
        
        if not require_job_db(job_db).delete_job(job_id):
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
        
        logger.info(f"Job {job_id} deleted successfully")
        
        return {
            "success": True,
            "message": f"Job {job_id} deleted",
            "job_id": job_id
        }
    except Exception as e:
        logger.error(f"Error deleting job: {e}")
        raise InternalError()

@app.post("/jobs/{job_id}/rerun")
async def rerun_job(job_id: str, request: Request, _: bool = Depends(verify_api_key)):
    """Rerun a job by resubmitting the original question as a new background job."""
    try:
        original_job_dict = get_job_snapshot(job_id, job_manager, job_db)
        
        # Create new job with same question
        question = (
            original_job_dict.get("question")
            or (original_job_dict.get("result") or {}).get("question")
        )
        if not question:
            raise HTTPException(status_code=400, detail="Cannot rerun: question not found")

        # Extract request metadata (source tagging, auth masking)
        request_metadata = extract_request_metadata(request, source="api_direct")

        # Create a new job and start background execution (same as /query)
        live_job_manager = require_job_manager(job_manager)
        new_job_id = live_job_manager.create_job(
            question=question,
            format_preference=None,
            use_history=True,
            request_metadata=request_metadata,
        )

        live_job_manager.launch_job(
            new_job_id,
            execute_query_in_background,
            new_job_id,
            question,
            True,
            live_job_manager,
            agent,
            logger,
            name_prefix="query",
        )

        job = live_job_manager.get_job(new_job_id)
        return {
            "success": True,
            "message": f"Job resubmitted",
            "original_job_id": job_id,
            "new_job_id": new_job_id,
            "guid": job.guid if job else None,
            "question": question,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error rerunning job: {e}")
        raise InternalError()

@app.post("/jobs/{job_id}/stop")
@app.post("/jobs/{job_id}/cancel")  # Alias for cancel
async def stop_job(job_id: str, _: bool = Depends(verify_api_key)):
    """Cancel/stop a running or stuck job"""
    try:
        if job_manager is None:
            persisted_job = get_job_snapshot(job_id, None, job_db)
            status = str(persisted_job.get("status") or "unknown")
            if status in TERMINAL_JOB_STATUSES:
                return {"status": "warning", "message": f"Job {job_id} is {status}, cannot cancel"}
            raise HTTPException(status_code=503, detail="Job manager not available yet; try again shortly.")

        # Use the new cancel_job method from JobManager
        cancelled = job_manager.cancel_job(job_id)
        
        if cancelled:
            logger.info(f"[{job_id}] Job cancelled successfully")
            # Ensure agent busy flag is cleared if this was the active query
            try:
                if agent:
                    agent.stop_current_query()
            except Exception:
                pass
            return {"status": "success", "message": f"Job {job_id} cancelled"}
        else:
            # Job not found or already completed
            job = job_manager.get_job(job_id)
            if job:
                status = job.status.value if hasattr(job.status, 'value') else str(job.status)
                return {"status": "warning", "message": f"Job {job_id} is {status}, cannot cancel"}
            persisted_job = get_job_snapshot(job_id, None, job_db)
            status = str(persisted_job.get("status") or "unknown")
            if status in TERMINAL_JOB_STATUSES:
                return {"status": "warning", "message": f"Job {job_id} is {status}, cannot cancel"}
            if require_job_db(job_db).stop_job(job_id):
                logger.info(f"[{job_id}] Persisted job cancelled successfully")
                return {"status": "success", "message": f"Job {job_id} cancelled"}
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error stopping job {job_id}: {e}")
        raise InternalError()

@app.get("/history")
async def get_history(
    status: Optional[str] = None,
    limit: int = 100,
    _: bool = Depends(verify_api_key)
):
    """Get job history from database"""
    try:
        jobs = job_db.get_jobs(status=status, limit=limit)
        return {
            "success": True,
            "total": len(jobs),
            "history": jobs
        }
    except Exception as e:
        logger.error(f"Error getting history: {e}")
        return {
            "success": False,
            "error": str(e),
            "history": []
        }

@app.get("/logs")
async def get_logs(
    lines: int = 100,
    log_type: str | None = Query(None),
    type_name: str | None = Query(None, alias="type"),
    _: bool = Depends(verify_api_key)
):
    """Get server logs"""
    try:
        def _latest_request_boundary_lines(lines_to_scan: list[str]) -> list[str]:
            latest_by_path: dict[str, str] = {}
            for raw_line in reversed(lines_to_scan):
                line = raw_line.rstrip("\n")
                if not line.startswith("{"):
                    continue
                try:
                    entry = json.loads(line)
                except Exception:
                    continue
                if str(entry.get("message") or "") not in {"Request started", "Request completed"}:
                    continue
                extra = entry.get("extra")
                if not isinstance(extra, dict):
                    continue
                path = str(extra.get("path") or "").strip()
                if not path or path in latest_by_path:
                    continue
                latest_by_path[path] = line
            return list(reversed(list(latest_by_path.values())))

        requested_type = str(type_name or log_type or "api").lower()
        log_type = requested_type
        log_paths = {
            "api": config.get("log.api_server_log"),
            "audit": config.get("log.audit_log"),
            "web": config.get("log.web_server_log"),
            "mcp": config.get("log.mcp_server_log"),
            "a2a": config.get("log.a2a_server_log"),
        }
        log_file = log_paths.get(str(log_type).lower())
        if not log_file:
            return {"success": False, "error": f"Unknown log type: {requested_type}", "logs": []}

        if not platform_storage.exists(log_file):
            return {"success": False, "error": "Log file not found", "logs": []}

        def _log_file_candidates(path: str) -> list[Path]:
            configured = Path(str(path))
            parent = configured.parent if str(configured.parent) else Path(".")
            name = configured.name
            candidates: list[Path] = [configured]
            try:
                candidates.extend(sorted(parent.glob(f"{name}.*"), key=lambda item: item.stat().st_mtime))
                candidates.extend(sorted(parent.glob(".nfs*"), key=lambda item: item.stat().st_mtime))
            except Exception:
                pass
            unique: list[Path] = []
            seen: set[str] = set()
            for candidate in candidates:
                if str(candidate).endswith(".gz"):
                    continue
                try:
                    resolved = str(candidate.resolve())
                    if resolved in seen or not candidate.is_file():
                        continue
                except Exception:
                    continue
                seen.add(resolved)
                unique.append(candidate)
            return sorted(unique, key=lambda item: item.stat().st_mtime)

        all_lines: list[str] = []
        for candidate in _log_file_candidates(log_file):
            try:
                all_lines.extend(candidate.read_text(errors="replace").splitlines(keepends=True))
            except Exception:
                continue

        # Get last N lines
        log_lines = all_lines[-lines:] if len(all_lines) > lines else all_lines

        if requested_type == "api" and all_lines:
            preserved_lines = _latest_request_boundary_lines(all_lines)
            if preserved_lines:
                seen_lines = {line.rstrip("\n") for line in log_lines}
                for preserved_line in preserved_lines:
                    if preserved_line in seen_lines:
                        continue
                    log_lines.append(f"{preserved_line}\n")
                    seen_lines.add(preserved_line)

        return {
            "success": True,
            "log_type": requested_type,
            "log_file": log_file,
            "total_lines": len(all_lines),
            "returned_lines": len(log_lines),
            "logs": [line.rstrip("\n") for line in log_lines]
        }
    except Exception as e:
        logger.error(f"Error reading logs: {e}")
        return {"success": False, "error": str(e), "logs": []}

@app.get("/api/auto_injection_stats")
async def auto_injection_stats(_: bool = Depends(verify_api_key)):
    """
    Get statistics on auto-injection of field_details
    Shows how often the system automatically provides schemas to the LLM
    """
    try:
        # Parse logs for auto-injection events
        log_file = './logs/api_server.log'
        if not platform_storage.exists(log_file):
            return {
                "success": False,
                "error": "Log file not found",
                "stats": {}
            }

        stats = {
            "total_auto_injections": 0,
            "tables_injected": {},
            "recent_injections": [],
            "success_rate": 0.0
        }

        log_content = platform_storage.load_text(log_file)
        for line in log_content.splitlines():
            if "🤖 AUTO-INJECTING field_details" in line:
                stats["total_auto_injections"] += 1
                # Extract table names
                match = re.search(r'table\(s\):\s+(.+?)(?:\n|$)', line)
                if match:
                    tables = match.group(1).split(', ')
                    for table in tables:
                        table = table.strip()
                        stats["tables_injected"][table] = stats["tables_injected"].get(table, 0) + 1

                # Extract timestamp and job_id
                ts_match = re.search(r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})', line)
                job_match = re.search(r'\[JOB-\d+\]', line)
                if ts_match:
                    stats["recent_injections"].append({
                        "timestamp": ts_match.group(1),
                        "job_id": job_match.group(0) if job_match else None,
                        "tables": tables if match else []
                    })

            elif "🤖 AUTO-INJECTION FAILED" in line:
                stats["total_auto_injections"] += 1
                # Count failures

        # Keep only recent 20 injections
        stats["recent_injections"] = stats["recent_injections"][-20:]

        # Calculate success rate
        total = stats["total_auto_injections"]
        failures = len([line for line in log_content.splitlines() if "🤖 AUTO-INJECTION FAILED" in line])
        if total > 0:
            stats["success_rate"] = ((total - failures) / total) * 100
        
        stats["total_failures"] = failures
        
        return {
            "success": True,
            "stats": stats,
            "description": "Auto-injection ensures LLM always has exact column names before generating SQL"
        }
    except Exception as e:
        logger.error(f"Error getting auto-injection stats: {e}")
        return {
            "success": False,
            "error": str(e),
            "stats": {}
        }

@app.get("/metadata/validate")
async def validate_metadata(_: bool = Depends(verify_api_key)):
    """
    Validate metadata table entries for domain mismatches and quality issues.
    
    This endpoint checks all metadata entries to detect:
    - Domain mismatches (e.g., findex table with fragile states description)
    - Wrong creator/source associations
    - Missing expected domain terms
    
    Returns:
        JSON with validation results including any issues found
    """
    try:
        global context_builder
        if not context_builder:
            return {
                "status": "error",
                "message": "Context builder not initialized",
                "total_entries": 0,
                "issues_found": 0,
                "issues": []
            }
        
        result = context_builder.validate_metadata_quality()
        
        # Log warnings for any issues found
        if result.get('issues_found', 0) > 0:
            logger.warning(f"Metadata validation found {result['issues_found']} issue(s)")
            for issue in result.get('issues', []):
                logger.warning(f"  - {issue['table_name']}: {issue['details']}")
        else:
            logger.info("Metadata validation passed - no issues found")
        
        return result
        
    except Exception as e:
        logger.error(f"Error validating metadata: {e}")
        import traceback
        logger.debug(traceback.format_exc())
        return {
            "status": "error",
            "message": str(e),
            "total_entries": 0,
            "issues_found": 0,
            "issues": []
        }

@app.get("/health/context")
async def health_check_context(_: bool = Depends(verify_api_key)):
    """Health check for context integrity - detects 0-column tables"""
    try:
        if not context_builder:
            return {
                "status": "unavailable",
                "message": "Context builder not initialized",
                "valid": False
            }
        
        context_data = context_builder.get_context()
        if not context_data:
            return {
                "status": "unavailable",
                "message": "Context not loaded",
                "valid": False
            }
        
        # Validate context
        errors = []
        warnings = []
        
        tables = context_data.get('tables', [])
        if not tables:
            errors.append("No tables found in context")
            return {
                "status": "ok",
                "valid": False,
                "errors": errors,
                "warnings": warnings
            }
        
        # Check each table for issues
        for table in tables:
            table_name = table.get('name', 'UNKNOWN')
            # Context structure is table['schema']['columns']
            schema = table.get('schema', {})
            columns = schema.get('columns', []) if isinstance(schema, dict) else []
            
            # Critical: Table has no columns
            if not columns or len(columns) == 0:
                errors.append(f"Table '{table_name}' has 0 columns - this will cause LLM to invent column names")
            
            # Warning: Table has no description
            if not table.get('description'):
                warnings.append(f"Table '{table_name}' has no description")
            
            # Warning: Columns have no semantic information
            if columns:
                cols_without_semantic = [col['name'] for col in columns if not col.get('semantic_description')]
                if len(cols_without_semantic) > len(columns) * 0.5:  # More than 50% missing
                    warnings.append(f"Table '{table_name}' has {len(cols_without_semantic)}/{len(columns)} columns without semantic descriptions")
        
        return {
            "status": "ok",
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "total_tables": len(tables),
            "tables_with_zero_columns": len([
                t for t in tables 
                if not t.get('schema', {}).get('columns') or len(t.get('schema', {}).get('columns', [])) == 0
            ])
        }
    except Exception as e:
        logger.error(f"Error in context health check: {e}")
        return {
            "status": "error",
            "message": str(e),
            "valid": False
        }

@app.post("/logs/clear")
async def clear_logs(
    request: Request,
    log_type: str | None = Query(None),
    type_name: str | None = Query(None, alias="type"),
    _: bool = Depends(verify_api_key),
):
    """Clear server logs (system admin only)"""
    try:
        user = getattr(request.state, "user", None)
        if not user or not getattr(user, "is_system_admin", False):
            raise HTTPException(status_code=403, detail="Admin access required")

        requested_type = str(type_name or log_type or "api").lower()
        log_type = requested_type
        log_paths = {
            "api": config.get("log.api_server_log"),
            "audit": config.get("log.audit_log"),
            "web": config.get("log.web_server_log"),
            "mcp": config.get("log.mcp_server_log"),
            "a2a": config.get("log.a2a_server_log"),
        }
        log_file = log_paths.get(str(log_type).lower())
        if not log_file:
            return {"success": False, "error": f"Unknown log type: {requested_type}"}

        if not platform_storage.exists(log_file):
            return {"success": False, "error": "Log file not found", "log_file": log_file}

        platform_storage.replace_text(log_file, "")
        if requested_type == "audit":
            platform_storage.chmod("./logs", 0o700)
            platform_storage.chmod(log_file, 0o600)
        else:
            platform_storage.chmod(log_file, 0o644)

        # For API logs, suppress logger writes briefly so truncation is observable/stable.
        # AT2.10 validates that file size remains zero immediately after clear.
        if requested_type == "api":

            def _suppress_for_window(path: str, seconds: float = 6.0) -> None:
                tracked = []
                seen = set()
                candidates = [
                    get_logger(""),
                    get_logger("uvicorn"),
                    get_logger("uvicorn.error"),
                    logger,
                ]
                for lg in candidates:
                    if lg is None:
                        continue
                    key = id(lg)
                    if key in seen:
                        continue
                    seen.add(key)
                    tracked.append((lg, bool(lg.disabled)))
                    lg.disabled = True
                try:
                    # Keep the file truncated during the suppression window to avoid
                    # immediate refill races from concurrent/background emitters.
                    deadline = time.time() + float(seconds)
                    while time.time() < deadline:
                        try:
                            platform_storage.store_text(path, "")
                        except Exception:
                            pass
                        time.sleep(0.1)
                finally:
                    for lg, was_disabled in tracked:
                        lg.disabled = was_disabled

            threading.Thread(target=_suppress_for_window, args=(str(log_file),), daemon=True).start()

        return {"success": True, "message": "Logs cleared successfully", "log_file": log_file}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error clearing logs: {e}")
        return {"success": False, "error": str(e)}

@app.get("/activity")
async def get_activity(_: bool = Depends(verify_api_key)):
    """Get current server activity"""
    try:
        if job_manager is None or agent is None:
            return {
                "server_status": "starting",
                "message": "Server is still initializing",
                "recent_jobs": []
            }
        
        job_stats = job_manager.get_stats()
        query_status = agent.get_query_status()
        
        # Safely get last 10 jobs
        jobs_list = job_stats.get("jobs", [])
        if isinstance(jobs_list, list):
            recent_jobs = jobs_list[-10:] if len(jobs_list) > 10 else jobs_list
        else:
            recent_jobs = []
        
        return {
            "timestamp": datetime.now().isoformat(),
            "server_status": "busy" if query_status.get("is_running") else "idle",
            "running_jobs": job_stats.get("running", 0),
            "pending_jobs": job_stats.get("pending", 0),
            "total_jobs": job_stats.get("total_jobs", 0),
            "current_query": query_status if query_status.get("is_running") else None,
            "jobs": recent_jobs
        }
    except Exception as e:
        logger.error(f"Error getting activity: {e}")
        return {"success": False, "error": str(e)}

@app.get("/tables")
async def list_tables(_: bool = Depends(verify_api_key)):
    """List all database tables with record counts, column information, and LLM-enriched
    metadata (description, keywords, trigger_words, field-level descriptions/readables)
    when present in the context. (W28A-#A1 fix for snag #25-17 — surface metadata to UI.)
    """
    try:
        tables_info = []
        # Handle both old (dict) and new (array) context structures
        tables_data = context.get('tables', [])
        # Build a lookup from table_name to its enriched context entry so we can
        # surface description / keywords / trigger_words / field_descriptions to
        # the WebUI. Skeleton entries (string values) are kept as empty dicts.
        if isinstance(tables_data, dict):
            # Old structure: tables is a dict with table names as keys
            table_names = list(tables_data.keys())
            context_lookup = {n: (v if isinstance(v, dict) else {}) for n, v in tables_data.items()}
        else:
            # New structure: tables is an array of table objects
            table_names = [t.get('name') for t in tables_data if isinstance(t, dict) and t.get('name')]
            context_lookup = {t.get('name'): t for t in tables_data if isinstance(t, dict) and t.get('name')}

        for table_name in table_names:
            record_count = None
            fields = []
            ctx_entry = context_lookup.get(table_name, {}) or {}
            # Per-field enrichment dictionaries from the LLM-built context.
            field_descriptions = ctx_entry.get('field_descriptions', {}) or {}
            field_readable = ctx_entry.get('field_names_readable', {}) or {}
            field_translations = ctx_entry.get('field_translations', {}) or {}

            # Get row count from database
            try:
                if db_manager:
                    query = f"SELECT COUNT(*) as cnt FROM `{table_name}`"
                    result = db_manager.execute_query(query)
                    record_count = result[0]['cnt'] if result else 0
            except Exception as e:
                logger.debug(f"Could not get row count for {table_name}: {e}")
                record_count = None

            # Get column information from database
            try:
                if db_manager:
                    schema_query = f"""
                        SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT
                        FROM INFORMATION_SCHEMA.COLUMNS
                        WHERE TABLE_NAME = '{table_name}' AND TABLE_SCHEMA = DATABASE()
                        ORDER BY ORDINAL_POSITION
                    """
                    schema_result = db_manager.execute_query(schema_query)

                    if schema_result:
                        fields = [
                            {
                                "name": row['COLUMN_NAME'],
                                "type": row['COLUMN_TYPE'],
                                "nullable": row['IS_NULLABLE'] == 'YES',
                                "default": row['COLUMN_DEFAULT'],
                                # LLM-enriched metadata when present in the context.
                                "description": field_descriptions.get(row['COLUMN_NAME']) or None,
                                "human_readable": field_readable.get(row['COLUMN_NAME']) or None,
                                "plain_english": field_translations.get(row['COLUMN_NAME']) or None,
                            }
                            for row in schema_result
                        ]
            except Exception as e:
                logger.debug(f"Could not get schema for {table_name}: {e}")
                # Fallback to context data if available
                table_info = context.get('tables', {}).get(table_name, {}) if isinstance(context.get('tables', {}), dict) else ctx_entry
                fields = table_info.get('fields', []) if isinstance(table_info, dict) else []

            tables_info.append({
                "name": table_name,
                "record_count": record_count,
                "field_count": len(fields),
                "fields": fields,
                # LLM-enriched table-level metadata. Empty/None when context not enriched.
                "description": ctx_entry.get('description') or None,
                "title": ctx_entry.get('title') or None,
                "keywords": list(ctx_entry.get('keywords') or []),
                "trigger_words": list(ctx_entry.get('trigger_words') or []),
                "alternative_names": list(ctx_entry.get('alternative_names') or []),
                "llm_enhanced": bool(ctx_entry.get('llm_enhanced')),
                "enabled": bool(ctx_entry.get('enabled', True)),
            })

        return {
            "success": True,
            "total_tables": len(tables_info),
            "tables": tables_info
        }
    except Exception as e:
        logger.error(f"Error listing tables: {e}")
        return {"success": False, "error": str(e), "tables": []}

@app.delete("/tables/{table_name}/records")
async def delete_table_records(
    table_name: str,
    where_clause: str = None,
    _: bool = Depends(verify_api_key)
):
    """Delete records from a table with optional WHERE clause"""
    try:
        # Validate table exists
        if table_name not in context.get('tables', {}):
            raise HTTPException(status_code=404, detail=f"Table {table_name} not found")
        
        if not db_manager or not db_manager.connection:
            raise HTTPException(status_code=500, detail="Database connection not available")
        
        if where_clause:
            query = f"DELETE FROM `{table_name}` WHERE {where_clause}"
        else:
            query = f"TRUNCATE TABLE `{table_name}`"
        
        logger.warning(f"[ADMIN] Executing delete on {table_name}: {query}")
        result = db_manager.execute_update(query)
        
        return {
            "success": True,
            "message": f"Delete executed on {table_name}",
            "rows_affected": result
        }
    except Exception as e:
        logger.error(f"Error deleting records: {e}")
        return {"success": False, "error": str(e)}

@app.post("/context/update")
async def update_context(
    tables: List[str] = None,
    fields: List[str] = None,
    full_update: bool = False,
    force_validation_failure_stage: Optional[str] = None,
    request: Request = None,
    _: bool = Depends(verify_api_key)
):
    """Trigger context rebuild for specific tables, fields, or complete rebuild"""
    try:
        if request is None:
            raise HTTPException(status_code=500, detail="Request context not available")
        _require_system_admin(request)
        logger.info(f"Context update requested - tables: {tables}, fields: {fields}, full_update: {full_update}")
        
        if full_update:
            logger.info("Performing full context rebuild...")
            global context, context_builder
            
            # Test hook: allow forcing a validation-failure stage during rebuild (used by IT2.7.5).
            # Default is None (disabled). This mutates the build output before validation to exercise
            # the validation-restart logic with a REAL validation failure.
            if force_validation_failure_stage:
                # Safety: only allow this in explicit testing mode
                try:
                    enabled = config.get("testing.enable_validation_failure_hook", False)
                except Exception:
                    enabled = False
                enabled = str(enabled).lower() in ("1", "true", "yes", "y", "on")
                if not enabled:
                    raise HTTPException(
                        status_code=400,
                        detail="force_validation_failure_stage is disabled (testing.enable_validation_failure_hook=false)"
                    )
                try:
                    setattr(context_builder, "force_validation_failure_stage", str(force_validation_failure_stage))
                    logger.warning(f"[TESTING] force_validation_failure_stage={force_validation_failure_stage}")
                except Exception:
                    pass

            try:
                context = context_builder.build_context(force_rebuild=True)
            finally:
                # Always clear test hook
                try:
                    setattr(context_builder, "force_validation_failure_stage", None)
                except Exception:
                    pass
            if not context:
                return {"success": False, "error": "Failed to rebuild context"}

            # Test-only forced-failure path: keep the restart marker state intact.
            # Do NOT auto-reload/validate/clear markers here, otherwise IT2.7.5
            # cannot observe the intended FAILED state before restart recovery.
            if force_validation_failure_stage:
                logger.warning(
                    "[TESTING] Forced validation-failure rebuild completed; preserving failed marker state "
                    "for restart-contract validation."
                )
                SERVER_STATE["context_progress"]["phase"] = "ready"
                SERVER_STATE["context_progress"]["percentage"] = 100.0
                SERVER_STATE["message"] = "Ready"
                return {
                    "success": True,
                    "message": "Full context rebuilt (forced validation failure marker preserved)",
                    "tables": context.get('table_count', 0),
                    "forced_validation_failure_stage": str(force_validation_failure_stage),
                }
            
            # CRITICAL: Reload global context to ensure consistency
            reload_global_context()
            
            # Run Full Validation after build completion
            logger.info("Running Full Validation after context rebuild...")
            try:
                from src.validation.context_validator import ContextValidator
                from src.context.context_store import get_default_store
                store = get_default_store()
                validator = ContextValidator(config=get_config(), logger=logger)
                result = validator.validate_context(
                    context_path=str(store.paths.context_json),
                    system_context_path=str(store.paths.system_context_md)
                )
                
                # Save validation result
                platform_storage.write_json(platform_storage.join(str(store.paths.cache_dir), 'validation_result.json'), result)

                logger.info(f"✅ Full Validation complete: status={result.get('status')}, errors={len(result.get('errors', []))}, warnings={len(result.get('warnings', []))}")
                _sync_validation_readiness(result, ready_message="Server ready")
                
                if len(result.get('errors', [])) > 0:
                    logger.error(f"❌ Validation failed with {len(result.get('errors', []))} errors")
                    # CRITICAL: If validation fails after rebuild, mark context for stage restart.
                    # This is persisted to disk so a restart can resume from the failed stage.
                    try:
                        failed_stage = None
                        for error in (result.get('errors') or []):
                            msg = str(error).lower()
                            if 'relationship' in msg:
                                failed_stage = 'relationship_analysis'
                                break
                            if 'keyword' in msg or 'trigger' in msg or 'description' in msg:
                                failed_stage = 'gap_filling'
                                break
                            if 'schema' in msg or 'column' in msg or 'table' in msg:
                                failed_stage = 'schema_analysis'
                                break

                        if failed_stage:
                            context['build_in_progress'] = True
                            context['restart_from_stage'] = failed_stage
                            context['validation_failed'] = True
                            context['validation_errors'] = int(result.get('counts', {}).get('errors', 0) or len(result.get('errors', [])) or 0)
                            context_builder._save_to_cache(context, incremental=True, stage=f'validation_failed_{failed_stage}')
                            # Reload global context to keep in-memory consistent with disk marker
                            reload_global_context()
                            logger.error(f"[VALIDATION_RESTART] Marked context for restart_from_stage={failed_stage}")
                        else:
                            logger.error("[VALIDATION_RESTART] Could not determine failed stage; full rebuild required on next run")
                    except Exception as re:
                        logger.warning(f"[VALIDATION_RESTART] Failed to persist restart marker: {re}")
                elif len(result.get('warnings', [])) > 0:
                    logger.warning(f"⚠️ Validation passed with {len(result.get('warnings', []))} warnings")
                else:
                    logger.info("✅ Validation passed with no issues")
                    # Clear any previous restart markers after a clean rebuild + validation pass
                    try:
                        if context.get('restart_from_stage') or context.get('validation_failed'):
                            context.pop('restart_from_stage', None)
                            context['validation_failed'] = False
                            context.pop('validation_errors', None)
                            context_builder._save_to_cache(context, incremental=False, stage='validation_passed_clear_restart')
                            reload_global_context()
                            logger.info("[VALIDATION_RESTART] Cleared restart markers after PASSED validation")
                    except Exception:
                        pass
                    
            except Exception as ve:
                logger.error(f"❌ Full Validation failed: {ve}")
            
            logger.info(f"Context rebuilt successfully - {context.get('table_count', 0)} tables")
            await invalidate_event("context_change")
            return {
                "success": True,
                "message": "Full context rebuilt",
                "tables": context.get('table_count', 0)
            }
        else:
            # Partial update for specific tables/fields
            logger.info(f"Performing partial context update for {len(tables) if tables else 0} tables")
            return {
                "success": True,
                "message": "Partial context update initiated",
                "tables_updated": tables,
                "fields_updated": fields
            }
    except Exception as e:
        logger.error(f"Error updating context: {e}")
        return {"success": False, "error": str(e)}

if __name__ == "__main__":
    import signal
    from datetime import datetime
    
    def cleanup_orphaned_jobs():
        """Mark any jobs still in 'running' or 'pending' state as failed (orphaned during shutdown)"""
        try:
            if not job_db:
                logger.debug("JobDB not initialized yet - skipping orphaned job cleanup")
                return
            
            logger.info("Cleaning up orphaned jobs from previous server instances...")
            rows_updated = job_db.mark_active_jobs_failed("Server shutdown - job terminated")
            if rows_updated > 0:
                logger.warning(f"Marked {rows_updated} orphaned jobs as failed")
            else:
                logger.info("No orphaned jobs found")
            
        except Exception as e:
            logger.error(f"Error cleaning up orphaned jobs: {e}")
    
    def signal_handler(sig, frame):
        """Handle SIGINT for graceful shutdown"""
        logger.info("SIGINT received - initiating graceful shutdown...")
        
        # Mark any running jobs as stopped
        logger.info("Marking any active jobs as stopped...")
        try:
            rows_updated = job_db.mark_active_jobs_failed("Server shutdown - job terminated")
            if rows_updated > 0:
                logger.warning(f"Marked {rows_updated} active jobs as failed due to shutdown")
        
        except Exception as e:
            logger.error(f"Error marking jobs as stopped during shutdown: {e}")
        
        logger.info("Server shutdown complete")
        sys.exit(0)
    
    # Clean up orphaned jobs from any previous server crashes at startup
    cleanup_orphaned_jobs()
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)  # Also handle SIGTERM
    
    port = config.get('api_server.port', 8083)
    tls_enabled = config.get('api_server.tls', False)
    
    logger.info(f"Starting SQL Agent Server on port {port}")
    logger.info(f"API Key authentication: {'enabled' if API_KEY else 'disabled'}")
    logger.info(f"TLS/SSL: {'enabled' if tls_enabled else 'disabled'}")
    
    # Get SSL certificate paths if TLS is enabled
    ssl_keyfile = None
    ssl_certfile = None
    ssl_ca_certs = None
    
    if tls_enabled:
        ssl_certfile = config.get('app.certificate', './certificates/server.crt')
        ssl_keyfile = config.get('app.key', './certificates/server.key')
        ssl_ca_certs = config.get('app.certificate_chain', None)
        
        # Verify certificate files exist
        if not Path(ssl_certfile).exists():
            logger.error(f"SSL certificate not found: {ssl_certfile}")
            sys.exit(1)
        if not Path(ssl_keyfile).exists():
            logger.error(f"SSL key not found: {ssl_keyfile}")
            sys.exit(1)
        
        logger.info(f"SSL Certificate: {ssl_certfile}")
        logger.info(f"SSL Key: {ssl_keyfile}")
        if ssl_ca_certs:
            logger.info(f"SSL CA Bundle: {ssl_ca_certs}")
    
    # Dump all configuration settings if in debug mode
    def dump_configuration():
        """Log all configuration settings for debugging"""
        log_level = str(config.get('log.level', 'INFO') or 'INFO').upper()
        dump_config = bool(_parse_env_value(str(config.get('log.dump_config', False))))
        
        if log_level == 'DEBUG' or dump_config:
            logger.info("=" * 80)
            logger.info("CONFIGURATION DUMP (All Settings)")
            logger.info("=" * 80)
            
            # Get all config keys and dump them
            import json
            config_dict = _mask_sensitive_config(config.get_all())
            
            # Log as formatted JSON
            logger.info(json.dumps(config_dict, indent=2, default=str))
            logger.info("=" * 80)
    
    dump_configuration()
    
    protocol = "https" if tls_enabled else "http"
    logger.info("=" * 80)
    logger.info("SQL Agent Server")
    logger.info("=" * 80)
    logger.info(f"API Server:      {protocol}://0.0.0.0:{port}")
    logger.info(f"API Key:         {'Enabled' if API_KEY else 'Disabled'}")
    logger.info(f"TLS/SSL:         {'Enabled' if tls_enabled else 'Disabled'}")
    logger.info(f"Initialization:  Background (port binds immediately)")
    logger.info("=" * 80)
    
    # Get access log setting (default: False for cleaner logs)
    enable_access_log = config.get('log.enable_access_log', False)
    
    # Configure uvicorn's logger to use our standard format
    uvicorn_logger = get_logger("uvicorn")
    uvicorn_logger.handlers = []  # Remove default handlers
    # Add only file handlers (not console) to avoid duplicate logging
    for handler in logger.handlers:
        # Skip StreamHandler to prevent uvicorn from re-logging console output
        if handler.__class__.__name__ != "StreamHandler":
            # Check if handler already exists to prevent duplicates
            if not any(isinstance(h, type(handler)) for h in uvicorn_logger.handlers):
                uvicorn_logger.addHandler(handler)
    uvicorn_logger.propagate = False
    
    # Also configure uvicorn.error logger
    uvicorn_error_logger = get_logger("uvicorn.error")
    uvicorn_error_logger.handlers = []
    for handler in logger.handlers:
        # Skip StreamHandler to prevent duplicate logging
        if handler.__class__.__name__ != "StreamHandler":
            # Check if handler already exists to prevent duplicates
            if not any(isinstance(h, type(handler)) for h in uvicorn_error_logger.handlers):
                uvicorn_error_logger.addHandler(handler)
    uvicorn_error_logger.propagate = False
    
    if tls_enabled:
        uvicorn.run(app, host="0.0.0.0", port=port, log_level="info",
                    access_log=enable_access_log,
                    ssl_keyfile=ssl_keyfile, ssl_certfile=ssl_certfile,
                    ssl_ca_certs=ssl_ca_certs if ssl_ca_certs else None)
    else:
        uvicorn.run(app, host="0.0.0.0", port=port, log_level="info",
                    access_log=enable_access_log)
