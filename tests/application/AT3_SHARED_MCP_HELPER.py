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
Shared helpers for MCP (AT3.x) tests.

RULES.md alignment:
- No hardcoded URLs/ports/keys; all passed in via pytest fixtures (from --env).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

import httpx


@dataclass
class McpSession:
    client: httpx.AsyncClient
    base_url: str
    api_key_header: str
    api_key: str


async def mcp_jsonrpc(
    session: McpSession,
    *,
    method: str,
    params: Optional[Dict[str, Any]] = None,
    req_id: int = 1,
) -> Dict[str, Any]:
    payload = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
    r = await session.client.post(
        f"{session.base_url}/messages",
        json=payload,
        headers={session.api_key_header: session.api_key, "Content-Type": "application/json"},
        follow_redirects=True,
    )
    r.raise_for_status()
    data = r.json()
    if not isinstance(data, dict):
        raise AssertionError("MCP JSON-RPC response must be an object")
    return data


def jsonrpc_text_content(resp: Dict[str, Any]) -> str:
    result = resp.get("result") or {}
    content = result.get("content") or []
    if not isinstance(content, list) or not content:
        return ""
    first = content[0] if isinstance(content[0], dict) else {}
    return str(first.get("text") or "")


def assert_does_not_leak_value(text: str, value: str, *, label: str) -> None:
    if not value:
        return
    if value in (text or ""):
        raise AssertionError(f"Response leaked sensitive value: {label}")
