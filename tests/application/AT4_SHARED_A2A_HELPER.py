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
Shared helpers for A2A (AT4.x / IT2.2) tests.

RULES.md alignment:
- No hardcoded URLs/ports/keys; all passed in via pytest fixtures (from --env).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

import asyncio
import inspect
import json
import websockets


@dataclass
class A2ASession:
    ws_url: str
    api_key_header: str
    api_key: str


def _ws_connect_headers_kw(headers: Dict[str, str]) -> Dict[str, Any]:
    """Return websocket header kwargs compatible across websockets versions."""
    try:
        sig = inspect.signature(websockets.connect)
        if "additional_headers" in sig.parameters:
            return {"additional_headers": headers}
    except Exception:
        pass
    return {"extra_headers": headers}


async def a2a_send_recv(
    session: A2ASession,
    message: Dict[str, Any],
    *,
    timeout_s: float,
) -> Dict[str, Any]:
    async with websockets.connect(
        session.ws_url,
        **_ws_connect_headers_kw({session.api_key_header: session.api_key}),
        ping_interval=None,
        max_size=None,
        open_timeout=10,
        close_timeout=10,
    ) as ws:
        await ws.send(json.dumps(message))
        raw = await asyncio.wait_for(ws.recv(), timeout=timeout_s)
        return json.loads(raw)


async def a2a_connect_unauth(ws_url: str):
    return await websockets.connect(
        ws_url,
        ping_interval=None,
        max_size=None,
        open_timeout=10,
        close_timeout=10,
    )
