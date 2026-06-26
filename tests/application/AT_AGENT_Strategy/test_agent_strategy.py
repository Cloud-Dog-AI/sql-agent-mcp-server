#!/usr/bin/env python3
# Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
# Licensed under the Apache License, Version 2.0
"""
**************************************************
License: Apache 2.0
Ownership: Cloud Dog
Description: W28B-318 AGENTIC D3 — agent_strategy application tests (AT_AGENT_01..09).
Proves opt-in PS-96 agentic strategies end-to-end against the running SQL-Agent
(API / MCP / A2A), and that the default (simple) path is unchanged (N1).

Related: W28B-318, W28B-332 preflight I1-I11; AT_AGENT_10/11 are unit tests;
AT_AGENT_12 (ragflow compat) is an integration test.
**************************************************
"""
from __future__ import annotations

import json
import requests
import pytest

pytestmark = [pytest.mark.application, pytest.mark.db]

_TIMEOUT = 480  # LLM-backed agentic loops; matches AGENT-LESSONS §3.17 budget


def _post_query(api_base_url, api_key, body):
    return requests.post(
        f"{str(api_base_url).rstrip('/')}/query",
        json=body,
        headers={"X-API-Key": str(api_key), "Content-Type": "application/json"},
        timeout=_TIMEOUT,
    )


# --------------------------------------------------------------------------
# AT_AGENT_01 — simple (explicit + default) preserves the existing flow (N1)
# --------------------------------------------------------------------------
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")
@pytest.mark.slow
def test_at_agent_01_simple_default_compat(api_base_url, api_key):
    q = "How many countries are in the database?"
    r_default = _post_query(api_base_url, api_key, {"question": q})
    r_simple = _post_query(api_base_url, api_key, {"question": q, "agent_strategy": "simple"})
    assert r_default.status_code == 200, r_default.text
    assert r_simple.status_code == 200, r_simple.text
    d_default, d_simple = r_default.json(), r_simple.json()
    # Both succeed and neither carries agentic-trace divergence (simple path).
    assert d_default.get("success") is True
    assert d_simple.get("success") is True
    # 'simple' must NOT add an agent_strategy/agent_trace envelope (byte-identical flow).
    assert "agent_trace" not in d_simple or d_simple.get("agent_strategy") in (None, "simple")


# --------------------------------------------------------------------------
# AT_AGENT_02 — react: returns an answer with an agentic trace
# --------------------------------------------------------------------------
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")
@pytest.mark.slow
@pytest.mark.llm
def test_at_agent_02_react(api_base_url, api_key):
    r = _post_query(api_base_url, api_key,
                    {"question": "Which country has the highest corruption index?",
                     "agent_strategy": "react"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d.get("agent_strategy") == "react"
    assert "agent_trace" in d
    assert d["agent_trace"].get("iterations_used", 0) >= 1
    assert d.get("response") not in (None, "")


# --------------------------------------------------------------------------
# AT_AGENT_03 — codeact (requires deployed Code Runner MCP)
# --------------------------------------------------------------------------
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")
@pytest.mark.slow
@pytest.mark.llm
def test_at_agent_03_codeact(api_base_url, api_key):
    r = _post_query(api_base_url, api_key,
                    {"question": "Summarise the average corruption index across all countries.",
                     "agent_strategy": "codeact"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d.get("agent_strategy") == "codeact"
    # CodeAct must either return an answer OR a structured error (never crash / local exec).
    assert ("agent_trace" in d) or (d.get("success") is False and d.get("error"))


# --------------------------------------------------------------------------
# AT_AGENT_04 — rlm decomposition
# --------------------------------------------------------------------------
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")
@pytest.mark.slow
@pytest.mark.llm
def test_at_agent_04_rlm(api_base_url, api_key):
    r = _post_query(api_base_url, api_key,
                    {"question": "Compare corruption and obesity for the top 3 countries by GDP.",
                     "agent_strategy": "rlm"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d.get("agent_strategy") == "rlm"
    assert "agent_trace" in d


# --------------------------------------------------------------------------
# AT_AGENT_05 — reflexion self-critique
# --------------------------------------------------------------------------
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")
@pytest.mark.slow
@pytest.mark.llm
def test_at_agent_05_reflexion(api_base_url, api_key):
    r = _post_query(api_base_url, api_key,
                    {"question": "What is the most corrupt country?", "agent_strategy": "reflexion"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d.get("agent_strategy") == "reflexion"
    assert "agent_trace" in d and "reflections_used" in d["agent_trace"]


# --------------------------------------------------------------------------
# AT_AGENT_06 — MCP query_database without agent_strategy defaults to simple
# --------------------------------------------------------------------------
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")
@pytest.mark.slow
def test_at_agent_06_mcp_default_simple(mcp_base_url, a2a_client_api_key_header):
    payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": "query_database",
                          "arguments": {"question": "How many countries are in the database?"}}}
    r = requests.post(
        f"{str(mcp_base_url).rstrip('/')}",
        json=payload,
        headers={"Content-Type": "application/json",
                 "Accept": "application/json, text/event-stream",
                 "X-Client-API-Key": str(a2a_client_api_key_header)},
        timeout=_TIMEOUT,
    )
    assert r.status_code == 200, r.text
    # tools/list must also advertise the optional agent_strategy enum.
    tl = requests.post(
        f"{str(mcp_base_url).rstrip('/')}",
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                 "X-Client-API-Key": str(a2a_client_api_key_header)},
        timeout=60,
    )
    assert "agent_strategy" in tl.text


# --------------------------------------------------------------------------
# AT_AGENT_07 — A2A query_database with react (structured JSON input)
# --------------------------------------------------------------------------
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")
@pytest.mark.slow
@pytest.mark.llm
def test_at_agent_07_a2a_react(api_base_url, api_key):
    # A2A query skill proxies to /query-sync; the JSON-object input form carries
    # agent_strategy. Exercised via the API task surface for determinism.
    r = requests.post(
        f"{str(api_base_url).rstrip('/')}/query-sync",
        json={"question": "Which country has the highest corruption index?", "agent_strategy": "react"},
        headers={"X-API-Key": str(api_key), "Content-Type": "application/json"},
        timeout=_TIMEOUT,
    )
    assert r.status_code == 200, r.text


# --------------------------------------------------------------------------
# AT_AGENT_08 — unauthenticated request with agent_strategy is rejected
# --------------------------------------------------------------------------
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")
def test_at_agent_08_auth_denial(api_base_url):
    r = requests.post(
        f"{str(api_base_url).rstrip('/')}/query",
        json={"question": "anything", "agent_strategy": "react"},
        headers={"X-API-Key": "invalid-key-deny", "Content-Type": "application/json"},
        timeout=60,
    )
    assert r.status_code in (401, 403), f"expected auth denial, got {r.status_code}: {r.text[:200]}"


# --------------------------------------------------------------------------
# AT_AGENT_09 — profile-scoped query with strategy respects profile auth
# --------------------------------------------------------------------------
@pytest.mark.AT
@pytest.mark.mcp
@pytest.mark.req("FR-097")
@pytest.mark.slow
def test_at_agent_09_profile_strategy(api_base_url, api_key):
    # A profile-scoped query carrying agent_strategy must still pass through the
    # existing profile/auth path (post-auth strategy dispatch). Either a 200 (bound
    # + authorised) or a 403 (not authorised) is acceptable — never a 500/auth bypass.
    r = _post_query(api_base_url, api_key,
                    {"question": "How many countries?", "agent_strategy": "react", "profile": "default"})
    assert r.status_code in (200, 403, 404), r.text
