#!/usr/bin/env python3
# Copyright (c) 2025 Viewdeck Engineering Limited
# Licensed under Cloud-dog License
#
# SQL Agent MCP Server
#
"""
Web Server Startup Script
"""
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.servers.web import WebServer
from src.config import get_config
from src.utils import setup_logging
from src.utils.env_loader import parse_multiple_env_args, resolve_env_files
from src.platform_adoption_signals import bootstrap_platform_packages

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


if __name__ == "__main__":
    # Parse command-line args to get --env parameters
    env_files = parse_multiple_env_args()
    config_env_files = resolve_env_files(env_files)

    # Resolve configuration from the explicit env-file chain.
    config = get_config(env_file=config_env_files, reload=True)
    
    # Setup logging with explicit parameters like start_context_api.py
    web_server_log = config.get('log.web_server_log', './logs/web_server.log')
    logger = setup_logging(
        log_level=config.get('log.level', 'INFO'),
        log_file=web_server_log,
        log_console=True,
        app_name='web_server',
        server_id=config.get('app.server_id', config.get('log.service_instance', 'sql-agent-local')),
        instance_id=config.get('log.instance_id', config.get('log.service_instance', 'sql-agent-local')),
    )
    _platform_state = bootstrap_platform_packages(
        service_name="sql-agent-web",
        env_files=config_env_files,
        logger=logger,
    )
    logger.info("Platform package bootstrap status: %s", _platform_state)
    
    try:
        server = WebServer(config, logger=logger)
        server.start()  # WebServer.start() already logs startup message
    except KeyboardInterrupt:
        logger.info("Web Server stopped by user")
    except Exception as e:
        logger.error(f"Web Server failed: {e}", exc_info=True)
        sys.exit(1)
