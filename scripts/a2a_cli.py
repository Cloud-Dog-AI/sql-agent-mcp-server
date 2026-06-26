#!/usr/bin/env python3
"""
Simple A2A CLI test client (RULES-aligned; config-driven).

This client talks to the A2A server via WebSockets.

Usage examples:
  python3 scripts/a2a_cli.py --env private/env-tb3 ping
  python3 scripts/a2a_cli.py --env private/env-tb3 status
  python3 scripts/a2a_cli.py --env private/env-tb3 context
  python3 scripts/a2a_cli.py --env private/env-tb3 tables
  python3 scripts/a2a_cli.py --env private/env-tb3 query --question "List 3 countries" --wait
  python3 scripts/a2a_cli.py --env private/env-tb3 get-job --job-id JOB-000001
"""

import argparse
import asyncio
import json
from typing import Any, Dict

import websockets

from src.config import get_config


def _require(cfg, key: str) -> Any:
    v = cfg.get(key)
    if v is None or v == "":
        raise SystemExit(f"CRITICAL ERROR: missing required configuration key: {key}")
    return v


def _a2a_url(cfg) -> str:
    url = cfg.get("a2a_server.url")
    if url:
        return str(url)
    port = int(_require(cfg, "a2a_server.port"))
    server_name = str(_require(cfg, "app.server_name"))
    tls_enabled = bool(_require(cfg, "a2a_server.tls"))
    scheme = "wss" if tls_enabled else "ws"
    return f"{scheme}://{server_name}:{port}"


async def _send_recv(uri: str, headers: Dict[str, str], message: Dict[str, Any], timeout_s: float) -> Dict[str, Any]:
    async with websockets.connect(uri, additional_headers=headers, ping_interval=None) as ws:
        await ws.send(json.dumps(message))
        raw = await asyncio.wait_for(ws.recv(), timeout=timeout_s)
        return json.loads(raw)


def main() -> int:
    p = argparse.ArgumentParser(description="A2A CLI test client (WebSocket)")
    p.add_argument("--env", required=True, help="Path to env file (RULES.md: required)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("ping")
    sub.add_parser("status")
    sub.add_parser("context")
    sub.add_parser("tables")

    q = sub.add_parser("query")
    q.add_argument("--question", required=True)
    q.add_argument("--use-history", action="store_true")
    q.add_argument("--wait", action="store_true")

    gj = sub.add_parser("get-job")
    gj.add_argument("--job-id", required=True)

    args = p.parse_args()
    cfg = get_config(env_file=args.env, reload=True)

    uri = _a2a_url(cfg)
    header_name = str(_require(cfg, "a2a_server.client_api_key_header"))
    api_key = str(_require(cfg, "api_server.api_key"))
    timeout_s = float(_require(cfg, "a2a_server.request_timeout"))

    headers = {header_name: api_key}

    if args.cmd == "ping":
        msg = {"action": "ping"}
    elif args.cmd == "status":
        msg = {"action": "get_status"}
    elif args.cmd == "context":
        msg = {"action": "get_context"}
    elif args.cmd == "tables":
        msg = {"action": "list_tables"}
    elif args.cmd == "query":
        msg = {
            "action": "query",
            "question": args.question,
            "use_history": bool(args.use_history),
            "wait": bool(args.wait),
        }
    elif args.cmd == "get-job":
        msg = {"action": "get_job", "job_id": args.job_id}
    else:
        raise SystemExit("Unknown command")

    resp = asyncio.run(_send_recv(uri, headers, msg, timeout_s))
    print(json.dumps(resp, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

