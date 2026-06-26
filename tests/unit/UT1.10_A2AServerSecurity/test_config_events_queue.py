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

"""Unit coverage for A2A config change queue persistence."""

import asyncio
import json
from pathlib import Path

import pytest

from src.servers.a2a.a2a_server import A2AServer
from src.servers.a2a.config_events import publish_config_change_event

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.pure, pytest.mark.fast]


class _Cfg:
    def __init__(self, path: Path):
        self._path = path

    def get(self, key: str):
        if key == "a2a_server.config_event_file":
            return str(self._path)
        return None


class _FakeWebSocket:
    def __init__(self):
        self.messages = []

    async def send(self, message):
        self.messages.append(message)


def _a2a_cfg(path: Path):
    return {
        "a2a_server.host": "0.0.0.0",
        "a2a_server.port": 8043,
        "a2a_server.tls": False,
        "a2a_server.api_base_url": "http://localhost:8040",
        "a2a_server.request_timeout": 5,
        "a2a_server.max_retries": 1,
        "a2a_server.proxy_verify_tls": True,
        "a2a_server.healthcheck_timeout_seconds": 1,
        "a2a_server.poll_interval_seconds": 0.2,
        "a2a_server.config_event_file": str(path),
        "a2a_server.require_client_api_key": True,
        "a2a_server.client_api_key_header": "X-API-Key",
        "api_server.api_key": "sk_live_a2a_config_test_service_key",
        "db.server_db_uri": f"sqlite3://{path.parent / 'a2a-auth.db'}",
        "web_server.username": "admin",
        "web_server.password": "AdminPass!723A",
        "app.certificate": "certificates/cert.pem",
        "app.key": "certificates/key.pem",
        "app.server_name": "localhost",
    }
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_publish_config_change_event_writes_jsonl(tmp_path: Path):
    event_path = tmp_path / "a2a-events.jsonl"
    ok = publish_config_change_event(
        _Cfg(event_path),
        action="create",
        resource_type="profile",
        resource_id=7,
        actor="admin",
        details={"name": "analytics"},
    )
    assert ok is True
    lines = [line for line in event_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload["type"] == "config_change"
    assert payload["action"] == "create"
    assert payload["resource_type"] == "profile"
    assert payload["resource_id"] == 7
    assert payload["actor"] == "admin"
    assert payload["details"]["name"] == "analytics"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


@pytest.mark.asyncio
async def test_a2a_server_broadcasts_queued_config_events(tmp_path: Path):
    event_path = tmp_path / "a2a-events.jsonl"
    event_path.write_text("", encoding="utf-8")
    server = A2AServer(_a2a_cfg(event_path))
    websocket = _FakeWebSocket()
    server.connections.add(websocket)

    watcher = asyncio.create_task(server._watch_config_events())
    try:
        await asyncio.sleep(0.3)
        ok = publish_config_change_event(
            _Cfg(event_path),
            action="create",
            resource_type="profile",
            resource_id=11,
            actor="admin",
            details={"name": "warehouse"},
        )
        assert ok is True

        deadline = asyncio.get_running_loop().time() + 2.0
        while asyncio.get_running_loop().time() < deadline and not websocket.messages:
            await asyncio.sleep(0.1)

        assert websocket.messages
        payload = json.loads(websocket.messages[0])
        assert payload["action"] == "config_change"
        assert payload["event"]["resource_type"] == "profile"
        assert payload["event"]["resource_id"] == 11
    finally:
        watcher.cancel()
        with pytest.raises(asyncio.CancelledError):
            await watcher
