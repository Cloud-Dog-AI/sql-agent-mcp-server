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

"""UT2.7 - Audit trail event shape."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from cloud_dog_logging import Actor, Target, setup_logging as platform_setup_logging

from src.utils.audit_logger import create_audit_logger
from src.utils import setup_logging
import pytest

# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.mcp, pytest.mark.fast]



class _Config:
    def __init__(self, values: dict):
        self._values = values

    def get(self, key: str, default=None):
        return self._values.get(key, default)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_audit_logger_writes_jsonl_with_expected_fields(tmp_path: Path):
    audit_path = tmp_path / "audit.jsonl"
    platform_setup_logging(
        {
            "service_name": "sql-agent-mcp-server",
            "service_instance": "ut-audit-shape",
            "environment": "test",
            "log": {
                "console": False,
                "audit_log": str(audit_path),
                "integrity": {
                    "enabled": False,
                },
            },
        }
    )
    cfg = _Config(
        {
            "log.audit_enabled": True,
            "log.audit_log": str(audit_path),
            "app.name": "sql-agent-mcp-server",
        }
    )

    logger = create_audit_logger(cfg)
    assert logger is not None

    actor = Actor(type="user", id="tester", roles=["system_admin"])
    logger.log_tool_call(
        actor=actor,
        tool="query_database",
        params={"path": "/query", "method": "POST"},
        outcome="success",
        duration_ms=42,
        status_code=200,
    )
    logger.log_crud(
        actor=actor,
        action="update",
        target=Target(type="context", id="/context/update"),
        outcome="success",
        status_code=200,
    )
    logger.flush()

    lines = [line for line in audit_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 2

    first = json.loads(lines[0])
    second = json.loads(lines[1])

    assert first["event_type"] == "tool.call"
    assert first["action"] == "execute"
    assert first["actor"]["id"] == "tester"
    assert first["details"]["tool"] == "query_database"

    assert second["event_type"] == "context.update"
    assert second["target"]["id"] == "/context/update"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_structured_logs_include_server_and_instance_ids(tmp_path: Path) -> None:
    log_path = tmp_path / "app.log"
    logger = setup_logging(
        log_level="INFO",
        log_file=str(log_path),
        log_console=False,
        app_name="sql_agent_nist_ut",
        log_format="json",
        environment="test",
        server_id="srv-nist-1",
        instance_id="inst-nist-1",
    )
    logger.info("server_id_probe")
    for handler in logger.handlers:
        try:
            handler.flush()
        except Exception:
            continue

    lines = [line for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert lines
    record = json.loads(lines[-1])
    extra = record.get("extra") or {}
    assert extra.get("server_id") == "srv-nist-1"
    assert extra.get("instance_id") == "inst-nist-1"
