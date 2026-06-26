#!/usr/bin/env python3
"""
Simple MCP CLI test client (RULES-aligned; config-driven).

This client talks to the MCP server via JSON-RPC over HTTP:
- POST {mcp_base_url}/messages

Usage examples:
  python3 scripts/mcp_cli.py --env private/env-tb3 health
  python3 scripts/mcp_cli.py --env private/env-tb3 tools
  python3 scripts/mcp_cli.py --env private/env-tb3 resources
  python3 scripts/mcp_cli.py --env private/env-tb3 query --question "List 3 countries"
"""

import argparse
import json
from typing import Any, Dict, Optional

import httpx

from src.config import get_config


def _require(cfg, key: str) -> Any:
    v = cfg.get(key)
    if v is None or v == "":
        raise SystemExit(f"CRITICAL ERROR: missing required configuration key: {key}")
    return v


def _mcp_base_url(cfg) -> str:
    url = cfg.get("mcp_server.url")
    if url:
        return str(url).rstrip("/")
    port = int(_require(cfg, "mcp_server.port"))
    server_name = str(_require(cfg, "app.server_name"))
    tls_enabled = bool(_require(cfg, "mcp_server.tls"))
    scheme = "https" if tls_enabled else "http"
    return f"{scheme}://{server_name}:{port}"


def _jsonrpc_request(
    *,
    client: httpx.Client,
    mcp_url: str,
    header_name: str,
    api_key: str,
    method: str,
    params: Optional[Dict[str, Any]] = None,
    req_id: int = 1,
) -> Dict[str, Any]:
    payload = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
    r = client.post(
        f"{mcp_url}/messages",
        json=payload,
        headers={header_name: api_key, "Content-Type": "application/json"},
    )
    r.raise_for_status()
    return r.json()


def main() -> int:
    p = argparse.ArgumentParser(description="MCP CLI test client (JSON-RPC over HTTP)")
    p.add_argument("--env", required=True, help="Path to env file (RULES.md: required)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("health")
    sub.add_parser("tools")
    sub.add_parser("resources")

    read = sub.add_parser("read")
    read.add_argument("--uri", required=True)

    query = sub.add_parser("query")
    query.add_argument("--question", required=True)
    query.add_argument("--use-history", action="store_true")

    call = sub.add_parser("call")
    call.add_argument("--name", required=True)
    call.add_argument("--args-json", default="{}", help="JSON object string for arguments")

    args = p.parse_args()

    cfg = get_config(env_file=args.env, reload=True)
    mcp_url = _mcp_base_url(cfg)
    header_name = str(_require(cfg, "mcp_server.client_api_key_header"))
    api_key = str(_require(cfg, "api_server.api_key"))
    timeout_s = float(_require(cfg, "mcp_server.request_timeout"))

    with httpx.Client(timeout=timeout_s) as client:
        if args.cmd == "health":
            r = client.get(f"{mcp_url}/health", follow_redirects=True)
            r.raise_for_status()
            print(json.dumps(r.json(), indent=2))
            return 0

        if args.cmd == "tools":
            resp = _jsonrpc_request(client=client, mcp_url=mcp_url, header_name=header_name, api_key=api_key, method="tools/list")
            print(json.dumps(resp, indent=2))
            return 0

        if args.cmd == "resources":
            resp = _jsonrpc_request(client=client, mcp_url=mcp_url, header_name=header_name, api_key=api_key, method="resources/list")
            print(json.dumps(resp, indent=2))
            return 0

        if args.cmd == "read":
            resp = _jsonrpc_request(
                client=client,
                mcp_url=mcp_url,
                header_name=header_name,
                api_key=api_key,
                method="resources/read",
                params={"uri": args.uri},
            )
            print(json.dumps(resp, indent=2))
            return 0

        if args.cmd == "query":
            resp = _jsonrpc_request(
                client=client,
                mcp_url=mcp_url,
                header_name=header_name,
                api_key=api_key,
                method="tools/call",
                params={"name": "query_database", "arguments": {"question": args.question, "use_history": bool(args.use_history)}},
            )
            print(json.dumps(resp, indent=2))
            return 0

        if args.cmd == "call":
            try:
                tool_args = json.loads(args.args_json)
            except Exception as e:
                raise SystemExit(f"Invalid --args-json: {e}")
            if not isinstance(tool_args, dict):
                raise SystemExit("--args-json must be a JSON object")
            resp = _jsonrpc_request(
                client=client,
                mcp_url=mcp_url,
                header_name=header_name,
                api_key=api_key,
                method="tools/call",
                params={"name": args.name, "arguments": tool_args},
            )
            print(json.dumps(resp, indent=2))
            return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())

