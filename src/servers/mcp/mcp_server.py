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

"""MCP (Model Context Protocol) Server implementation."""

import asyncio
import json
import sys
from typing import Any, Dict, Optional

from cloud_dog_logging import AppLogger, get_logger
from mcp.types import TextContent, Tool


# Covers: FR-64
# Covers: FR-65
# Covers: FR-66
# Covers: FR-67
# Covers: FR-68
# Covers: FR-69
# Covers: FR-70
# Covers: FR-71
# Covers: FR-72
class MCPServer:
    """MCP Server for SQL Agent (stdio transport) - Proxy to API Server"""
    
    def __init__(
        self,
        config: Dict[str, Any],
        logger: Optional[AppLogger] = None
    ):
        """
        Initialize MCP Server (stdio transport proxy)
        
        Args:
            config: Server configuration
            logger: Logger instance
        """
        self.config = config
        self.logger = logger or get_logger(__name__)

        # API server connection (RULES.md: no hardcoded defaults)
        api_base_url = config.get("mcp_server.api_base_url") or config.get("api_server.url")
        if not api_base_url:
            raise RuntimeError("CRITICAL ERROR: missing required configuration key: mcp_server.api_base_url (or api_server.url)")
        if isinstance(api_base_url, int):
            server_name = config.get("app.server_name")
            if not server_name:
                raise RuntimeError("CRITICAL ERROR: missing required configuration key: app.server_name")
            scheme = "https" if bool(config.get("api_server.tls")) else "http"
            api_base_url = f"{scheme}://{server_name}:{int(api_base_url)}"
        self.api_base_url = str(api_base_url).rstrip("/")

        api_key = config.get("mcp_server.api_key") or config.get("api_server.api_key")
        if not api_key:
            raise RuntimeError("CRITICAL ERROR: missing required configuration key: mcp_server.api_key (or api_server.api_key)")
        self.api_key = str(api_key)

        timeout_s = config.get("mcp_server.request_timeout")
        if timeout_s is None:
            raise RuntimeError("CRITICAL ERROR: missing required configuration key: mcp_server.request_timeout")
        self.timeout_s = float(timeout_s)

        verify_tls = config.get("mcp_server.proxy_verify_tls")
        if verify_tls is None:
            raise RuntimeError("CRITICAL ERROR: missing required configuration key: mcp_server.proxy_verify_tls")
        self.proxy_verify_tls = bool(verify_tls)

        import httpx
        self.http_client = httpx.AsyncClient(
            base_url=self.api_base_url,
            timeout=self.timeout_s,
            verify=self.proxy_verify_tls,
            headers={
                "X-API-Key": self.api_key,
                "X-Request-Source": "mcp",
            },
        )
        self._closed = False

    async def aclose(self) -> None:
        """Close the shared MCP proxy HTTP client."""
        if self._closed:
            return
        await self.http_client.aclose()
        self._closed = True

    def close(self) -> None:
        """Synchronously close resources owned by the stdio MCP server."""
        if self._closed:
            return
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            asyncio.run(self.aclose())
            return
        raise RuntimeError("Use await aclose() to close MCPServer from an active event loop")

    def _tool_definitions(self) -> list[dict[str, Any]]:
        return [
            {
                "name": "query_database",
                "description": "Query the database using natural language",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "question": {
                            "type": "string",
                            "description": "Natural language question about the database",
                        },
                        "use_history": {
                            "type": "boolean",
                            "description": "Whether to use conversation history",
                            "default": True,
                        },
                        "agent_strategy": {
                            "type": "string",
                            "enum": ["simple", "react", "codeact", "rlm", "reflexion"],
                            "default": "simple",
                            "description": "Optional PS-96 agentic strategy (W28B-318); 'simple' preserves single-shot behaviour.",
                        },
                    },
                    "required": ["question"],
                },
            },
            {
                "name": "get_context",
                "description": "Get information about the database schema and context",
                "inputSchema": {"type": "object", "properties": {}},
            },
            {
                "name": "get_schema",
                "description": "Get schema summary",
                "inputSchema": {"type": "object", "properties": {}},
            },
            {
                "name": "list_tables",
                "description": "List available tables",
                "inputSchema": {"type": "object", "properties": {}},
            },
            {
                "name": "get_table_details",
                "description": "Get details for a specific table",
                "inputSchema": {
                    "type": "object",
                    "properties": {"table_name": {"type": "string"}},
                    "required": ["table_name"],
                },
            },
            {
                "name": "clear_history",
                "description": "Clear the conversation history (MCP-side)",
                "inputSchema": {"type": "object", "properties": {}},
            },
        ]

    def _tool_objects(self) -> list[Tool]:
        return [Tool(**tool_def) for tool_def in self._tool_definitions()]

    async def _call_tool_contents(self, name: str, arguments: dict[str, Any]) -> list[dict[str, str]]:
        try:
            if name == "query_database":
                question = arguments.get("question")
                use_history = arguments.get("use_history", True)
                if not question:
                    return [{"type": "text", "text": "Error: Question is required"}]

                _query_body: dict[str, Any] = {"question": str(question), "use_history": bool(use_history)}
                _strategy = str(arguments.get("agent_strategy") or "").strip()  # W28B-318 (I9)
                if _strategy:
                    _query_body["agent_strategy"] = _strategy
                resp = await self.http_client.post(
                    "/query-sync",
                    json=_query_body,
                )
                if resp.status_code != 200:
                    return [{"type": "text", "text": f"Error: API returned {resp.status_code}"}]
                data = resp.json()
                answer = ""
                if isinstance(data, dict):
                    answer = str(data.get("answer") or data.get("message") or "")
                else:
                    answer = str(data)
                return [{"type": "text", "text": answer}]

            if name == "get_context":
                resp = await self.http_client.get("/context")
                if resp.status_code != 200:
                    return [{"type": "text", "text": f"Error: API returned {resp.status_code}"}]
                return [{"type": "text", "text": json.dumps(resp.json())}]

            if name == "get_schema":
                resp = await self.http_client.get("/tables")
                if resp.status_code != 200:
                    return [{"type": "text", "text": f"Error: API returned {resp.status_code}"}]
                tbl = resp.json()
                schema = {
                    "success": bool(tbl.get("success")) if isinstance(tbl, dict) else False,
                    "total_tables": tbl.get("total_tables") if isinstance(tbl, dict) else None,
                    "tables": (
                        [{"name": t.get("name"), "field_count": t.get("field_count")} for t in (tbl.get("tables") or [])]
                        if isinstance(tbl, dict)
                        else []
                    ),
                }
                return [{"type": "text", "text": json.dumps(schema)}]

            if name == "list_tables":
                resp = await self.http_client.get("/tables")
                if resp.status_code != 200:
                    return [{"type": "text", "text": f"Error: API returned {resp.status_code}"}]
                tbl = resp.json()
                names = [t.get("name") for t in (tbl.get("tables") or []) if isinstance(t, dict) and t.get("name")]
                return [{"type": "text", "text": "\n".join([str(x) for x in names])}]

            if name == "get_table_details":
                table_name = str(arguments.get("table_name") or "")
                if not table_name:
                    return [{"type": "text", "text": "Error: table_name is required"}]
                resp = await self.http_client.get("/tables")
                if resp.status_code != 200:
                    return [{"type": "text", "text": f"Error: API returned {resp.status_code}"}]
                tbl = resp.json()
                match = None
                for t in (tbl.get("tables") or []):
                    if isinstance(t, dict) and t.get("name") == table_name:
                        match = t
                        break
                if match is None:
                    return [{"type": "text", "text": f"Error: Unknown table: {table_name}"}]
                return [{"type": "text", "text": json.dumps(match)}]

            if name == "clear_history":
                return [{"type": "text", "text": "Conversation history cleared"}]

            return [{"type": "text", "text": f"Unknown tool: {name}"}]
        except Exception as e:
            self.logger.error(f"Error in tool call: {e}")
            return [{"type": "text", "text": f"Error: {str(e)}"}]

    def _initialization_result(self) -> dict[str, Any]:
        return {
            "protocolVersion": "2024-11-05",
            "capabilities": {
                "tools": {},
                "resources": {},
            },
            "serverInfo": {
                "name": "sql-agent-mcp",
                "version": "1.0.0",
            },
        }

    async def _handle_stdio_message(self, payload: dict[str, Any]) -> Optional[dict[str, Any]]:
        method = str(payload.get("method") or "")
        request_id = payload.get("id")
        params = payload.get("params") or {}

        if method == "initialize":
            return {"jsonrpc": "2.0", "id": request_id, "result": self._initialization_result()}

        if method == "notifications/initialized":
            return None

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": self._tool_definitions()}}

        if method == "tools/call":
            name = str(params.get("name") or "")
            arguments = params.get("arguments") or {}
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "content": await self._call_tool_contents(name, arguments),
                },
            }

        if request_id is None:
            return None

        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {
                "code": -32601,
                "message": f"Method not found: {method}",
            },
        }

    def _run_stdio_loop(self) -> None:
        self.logger.info("Starting MCP server...")
        self.logger.info("MCP server listening on stdio...")

        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            while True:
                line = sys.stdin.readline()
                if line == "":
                    self.logger.info("MCP stdio input closed; shutting down...")
                    break

                line = line.strip()
                if not line:
                    continue

                try:
                    payload = json.loads(line)
                except Exception:
                    response = {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32700, "message": "Parse error"},
                    }
                    sys.stdout.write(json.dumps(response, separators=(",", ":")) + "\n")
                    sys.stdout.flush()
                    continue

                response = loop.run_until_complete(self._handle_stdio_message(payload))
                if response is None:
                    continue

                sys.stdout.write(json.dumps(response, separators=(",", ":")) + "\n")
                sys.stdout.flush()
        finally:
            try:
                loop.run_until_complete(self.aclose())
            finally:
                loop.close()
                asyncio.set_event_loop(None)

    def start(self):
        """Start the MCP server (blocking)"""
        try:
            self._run_stdio_loop()
        finally:
            self.close()
