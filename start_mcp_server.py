#!/usr/bin/env python3
# Copyright (c) 2025 Viewdeck Engineering Limited
# Licensed under Cloud-dog License
#
# SQL Agent MCP Server
#
"""
MCP Server Startup Script

Note: Requires 'mcp' module to be installed:
    pip install mcp
"""
import sys
import os
import threading
import time
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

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


try:
    from src.servers.mcp import MCPServer, MCPServerSSE
    from src.config import get_config
    from src.utils import setup_logging
    from src.utils.env_loader import parse_multiple_env_args, resolve_env_files
    from src.platform_adoption_signals import bootstrap_platform_packages
    
    if __name__ == "__main__":
        # Parse command-line args to get --env parameters
        env_files = parse_multiple_env_args()
        config_env_files = resolve_env_files(env_files)

        # Resolve configuration from the explicit env-file chain.
        config = get_config(env_file=config_env_files, reload=True)

        # Resolve transport early so stdio mode can keep stdout clean for MCP frames.
        mcp_transport = str(config.get('mcp_server.transport', 'legacy_sse')).strip().lower()

        # Setup logging with explicit parameters
        mcp_server_log = config.get('log.mcp_server_log', './logs/mcp_server.log')
        logger = setup_logging(
            log_level=config.get('log.level', 'INFO'),
            log_file=mcp_server_log,
            log_console=(mcp_transport != 'stdio'),
            app_name='mcp_server',
            server_id=config.get('app.server_id', config.get('log.service_instance', 'sql-agent-local')),
            instance_id=config.get('log.instance_id', config.get('log.service_instance', 'sql-agent-local')),
        )
        _platform_state = bootstrap_platform_packages(
            service_name="sql-agent-mcp",
            env_files=config_env_files,
            logger=logger,
        )
        logger.info("Platform package bootstrap status: %s", _platform_state)

        if mcp_transport == 'stdio':
            logger.info('STDIO transport selected: console logging disabled to preserve MCP frame integrity')
        
        # ===== IMMEDIATE STARTUP - BACKGROUND INITIALIZATION =====
        # Server state tracking
        SERVER_STATE = {
            "status": "starting",
            "message": "MCP Server initializing...",
            "progress": 0,
            "ready": False
        }
        
        # Global components (MCP is lightweight proxy - no heavy initialization)
        server = None
        
        def initialize_mcp_components():
            """Initialize MCP server (lightweight proxy - no DB/LLM/Agent)"""
            global server, SERVER_STATE
            
            try:
                logger.info("=" * 80)
                logger.info("MCP SERVER INITIALIZATION (PROXY MODE)")
                logger.info("MCP will forward requests to API server")
                logger.info("=" * 80)
                
                # MCP Server initialization (lightweight proxy)
                SERVER_STATE["progress"] = 50
                SERVER_STATE["message"] = "Starting MCP Server..."
                
                # Transport selection:
                # - stdio: local process transport
                # - legacy_sse/sse/http_jsonrpc/streamable_http: HTTP transport variants
                transport = mcp_transport
                logger.info(f"Starting MCP Server with {transport.upper()} transport (proxy mode)...")
                
                if transport == 'stdio':
                    server = MCPServer(config, logger)
                else:
                    server = MCPServerSSE(config, logger)
                
                # Mark as ready
                SERVER_STATE["status"] = "ready"
                SERVER_STATE["message"] = "MCP Server ready"
                SERVER_STATE["progress"] = 100
                SERVER_STATE["ready"] = True
                
                logger.info("=" * 80)
                logger.info("MCP SERVER READY - PROXY MODE")
                api_target = config.get('mcp_server.api_base_url') or config.get('api_server.url')
                logger.info(f"Forwarding to API: {api_target}")
                logger.info("=" * 80)
                
                # Start the MCP server (this will block)
                server.start()
                
            except Exception as e:
                logger.error(f"MCP server initialization failed: {e}", exc_info=True)
                SERVER_STATE["status"] = "error"
                SERVER_STATE["message"] = f"Initialization error: {str(e)}"
                SERVER_STATE["ready"] = False
                sys.exit(1)
        
        try:
            logger.info("=" * 80)
            logger.info("MCP SERVER STARTING")
            logger.info("Initialization will run in background")
            logger.info("=" * 80)
            
            # Start background initialization (which also starts the MCP server)
            # Note: MCP server runs on stdio, not a network port
            # We run initialization in main thread since MCP server.start() needs to block
            
            # For MCP, we'll run initialization directly (not in a thread)
            # because the MCP server.start() needs to run in the main thread
            initialize_mcp_components()
            
        except KeyboardInterrupt:
            logger.info("MCP Server stopped by user")
        except Exception as e:
            logger.error(f"MCP Server failed: {e}", exc_info=True)
            sys.exit(1)
            
except ImportError as e:
    from cloud_dog_logging import get_logger as platform_get_logger

    logger = platform_get_logger(__name__)
    logger.error("=" * 80)
    logger.error("ERROR: MCP Server requires the 'mcp' module to be installed")
    logger.error("=" * 80)
    logger.error("")
    logger.error("To install the required module, run:")
    logger.error("    pip install mcp")
    logger.error("")
    logger.error(f"Import error: {e}")
    logger.error("=" * 80)
    sys.exit(1)
