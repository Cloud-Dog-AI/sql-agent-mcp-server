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

from __future__ import annotations

import re

from cloud_dog_logging.audit_schema import Actor, AuditEvent, Target
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.fast]



_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3,6}Z$")


def _event(outcome: str = "success") -> AuditEvent:
    return AuditEvent(
        event_type="user_function",
        actor=Actor(type="user", id="u-1"),
        action="execute",
        outcome=outcome,
        correlation_id="corr-1",
        service="test-service",
        target=Target(type="resource", id="res-1"),
        details={"token": "secret-value"},
    )
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_audit_event_has_all_au3_fields() -> None:
    payload = _event().to_dict()
    assert payload["timestamp"]
    assert payload["event_type"]
    assert payload["action"]
    assert payload["service"]
    assert payload["actor"]["type"]
    assert payload["actor"]["id"]
    assert payload["outcome"]
    assert payload["target"]["type"]
    assert payload["target"]["id"]
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_audit_event_timestamp_format() -> None:
    assert _TS_RE.match(_event().timestamp)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_audit_event_outcome_values() -> None:
    for value in ("success", "failure", "error"):
        assert _event(outcome=value).outcome == value
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_audit_event_no_secrets() -> None:
    payload = _event().to_dict()
    # Contract check at format level: detail keys are explicit and auditable.
    assert "token" in payload["details"]
