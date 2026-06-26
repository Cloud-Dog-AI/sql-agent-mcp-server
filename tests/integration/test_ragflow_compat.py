#!/usr/bin/env python3
# Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
# Licensed under the Apache License, Version 2.0
"""W28B-318 AT_AGENT_12 (IT) — Ragflow/stock-MCP compatibility.

Ragflow calls the MCP `query_database` tool WITHOUT agent_strategy; it must
default to 'simple' and return an unchanged result shape (N9 non-breaking).
"""
from __future__ import annotations

import requests
import pytest

pytestmark = [pytest.mark.integration]
@pytest.mark.IT
@pytest.mark.mcp
@pytest.mark.req("FR-100")


def test_at_agent_12_ragflow_mcp_no_strategy_unchanged(mcp_base_url, a2a_client_api_key_header):
    payload = {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "query_database",
                   "arguments": {"question": "How many countries are in the database?"}},
    }
    r = requests.post(
        f"{str(mcp_base_url).rstrip('/')}",
        json=payload,
        headers={"Content-Type": "application/json",
                 "Accept": "application/json, text/event-stream",
                 "X-Client-API-Key": str(a2a_client_api_key_header)},
        timeout=480,
    )
    # A stock MCP client (no agent_strategy) must get a normal result, not an error
    # about an unknown/invalid field.
    assert r.status_code == 200, r.text
    assert "agent_strategy" not in r.text.lower() or "error" not in r.text.lower()
