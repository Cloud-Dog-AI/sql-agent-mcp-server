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
UT1.10 - A2A Server Security Configuration Tests

Unit-level checks (no real server/network):
- A2AServer enforces presence of critical config keys (no hardcoded fallbacks)
"""

import pytest
from fastapi.testclient import TestClient
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.pure, pytest.mark.fast]



def _base_cfg():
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
        "a2a_server.config_event_file": "./logs/test-a2a-config-events.jsonl",
        "a2a_server.require_client_api_key": True,
        "a2a_server.client_api_key_header": "X-API-Key",
        "api_server.api_key": "client-key",
        "db.server_db_uri": "sqlite3://./logs/test-a2a-auth.db",
        "web_server.username": "admin",
        "web_server.password": "AdminPass!723A",
        "app.certificate": "certificates/cert.pem",
        "app.key": "certificates/key.pem",
        "app.server_name": "localhost",
    }
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_a2a_server_requires_critical_config_keys():
    from src.servers.a2a.a2a_server import A2AServer

    cfg = _base_cfg()
    cfg.pop("a2a_server.client_api_key_header")
    with pytest.raises(RuntimeError):
        A2AServer(cfg)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_a2a_server_requires_config_event_file():
    from src.servers.a2a.a2a_server import A2AServer

    cfg = _base_cfg()
    cfg.pop("a2a_server.config_event_file")
    with pytest.raises(RuntimeError):
        A2AServer(cfg)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_a2a_get_job_wraps_proxy_payload_under_job(monkeypatch):
    from src.servers.a2a.a2a_server import A2AServer

    server = A2AServer(_base_cfg())

    async def _fake_proxy_get(path: str, *, client_key: str = ""):
        assert path == "/jobs/JOB-123"
        assert client_key == "client-key"
        return {"job_id": "JOB-123", "status": "completed"}

    monkeypatch.setattr(server, "_proxy_get", _fake_proxy_get)

    with TestClient(server.app) as client:
        with client.websocket_connect("/ws", headers={"X-API-Key": "client-key"}) as websocket:
            websocket.send_json({"action": "get_job", "job_id": "JOB-123"})
            payload = websocket.receive_json()

    assert payload["status"] == "success"
    assert payload["action"] == "get_job"
    assert payload["job"]["job_id"] == "JOB-123"
    assert payload["job"]["status"] == "completed"
