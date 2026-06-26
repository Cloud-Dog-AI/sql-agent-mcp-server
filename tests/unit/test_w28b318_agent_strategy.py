# Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
# Licensed under the Apache License, Version 2.0
"""W28B-318 unit tests — PS-96 agentic strategy adapters, resolution, and bounds.

Covers (preflight test plan):
  - resolve_agent_strategy normalization/validation (I1)
  - AgentStrategyLLMCaller structured-dict parsing + fallback (I7)
  - AgentStrategyToolExecutor query self-call + unknown tool + codeact guard (I6)
  - AT_AGENT_10 ReAct max_iterations enforcement (real cloud_dog_agent.ReActLoop)
  - AT_AGENT_11 CodeAct sandbox guard (no Code Runner -> error, never local exec)
  - I13 config defaults present in defaults.yaml

Pure unit tests: no real LLM, no backends, no network.
"""
from __future__ import annotations

import asyncio
import os

import pytest

from src.agent.tool_adapters import (
    AgentStrategyLLMCaller,
    AgentStrategyToolExecutor,
    _extract_json_object,
    _strip_think,
)
from src.agent.agent_strategy_runner import resolve_agent_strategy, VALID_STRATEGIES


# --------------------------------------------------------------------------
# I1 — strategy resolution / validation
# --------------------------------------------------------------------------
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")
@pytest.mark.parametrize("value", [None, "", "   ", "simple", "SIMPLE", " Simple "])
def test_resolve_blank_or_simple_returns_simple(value):
    assert resolve_agent_strategy(value) == "simple"


@pytest.mark.parametrize("value,expected", [
    ("react", "react"), ("REACT", "react"), (" ReAct ", "react"),
    ("codeact", "codeact"), ("rlm", "rlm"), ("reflexion", "reflexion"),
])
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")
def test_resolve_valid_strategies(value, expected):
    assert resolve_agent_strategy(value) == expected
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


@pytest.mark.parametrize("value", ["bogus", "agent", "subagent_router", "tree", "123"])
def test_resolve_invalid_strategy_raises(value):
    with pytest.raises(ValueError):
        resolve_agent_strategy(value)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_valid_strategy_set():
    assert VALID_STRATEGIES == {"simple", "react", "codeact", "rlm", "reflexion"}


# --------------------------------------------------------------------------
# I7 — LLMCaller structured-dict parsing
# --------------------------------------------------------------------------
class _FakeLLMService:
    def __init__(self, response: str):
        self._response = response
        self.calls = []

    def call_llm(self, prompt, system_prompt=None, timeout=360, temperature=None, stream=False, **kw):
        self.calls.append(prompt)
        return self._response


def _run(coro):
    return asyncio.run(coro)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_llmcaller_parses_plain_json():
    svc = _FakeLLMService('{"reasoning": "r", "final_answer": "42"}')
    caller = AgentStrategyLLMCaller(svc)
    out = _run(caller.call([{"role": "user", "content": "q"}]))
    assert out["final_answer"] == "42"
    assert out["reasoning"] == "r"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_llmcaller_parses_fenced_json_with_prose_and_think():
    raw = "<think>deliberating</think>Sure:\n```json\n{\"final_answer\": \"ok\", \"tool_call\": {\"name\": \"query_database\", \"arguments\": {\"question\": \"x\"}}}\n```\nthanks"
    svc = _FakeLLMService(raw)
    out = _run(AgentStrategyLLMCaller(svc).call([{"role": "user", "content": "q"}]))
    assert out["final_answer"] == "ok"
    assert out["tool_call"]["name"] == "query_database"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_llmcaller_non_json_falls_back_to_final_answer():
    svc = _FakeLLMService("I cannot answer that.")
    out = _run(AgentStrategyLLMCaller(svc).call([{"role": "user", "content": "q"}]))
    assert out["final_answer"] == "I cannot answer that."
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_llmcaller_injects_tools_and_structured_instruction():
    svc = _FakeLLMService('{"final_answer": "x"}')
    _run(AgentStrategyLLMCaller(svc).call(
        [{"role": "user", "content": "hello"}],
        tools=[{"name": "query_database"}],
    ))
    prompt = svc.calls[0]
    assert "query_database" in prompt
    assert "final_answer" in prompt  # structured-output contract present
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_strip_think_and_extract_json_helpers():
    assert _strip_think("<think>x</think>  hi ") == "hi"
    assert _extract_json_object('noise {"a": 1} tail') == {"a": 1}
    assert _extract_json_object("no json here") is None
    # balanced nested object
    assert _extract_json_object('{"a": {"b": 2}}') == {"a": {"b": 2}}


# --------------------------------------------------------------------------
# I6 — ToolExecutor
# --------------------------------------------------------------------------
class _FakeAgent:
    def __init__(self):
        self.query_calls = []

    def query(self, question, agent_strategy=None, **kw):
        self.query_calls.append((question, agent_strategy))
        return {"success": True, "response": f"answer:{question}", "agent_strategy": agent_strategy}
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_tool_executor_query_database_self_calls_simple():
    agent = _FakeAgent()
    ex = AgentStrategyToolExecutor(agent)
    result = _run(ex.execute("query_database", {"question": "how many rows?"}))
    assert result == "answer:how many rows?"
    # MUST self-call with simple to avoid recursion into another strategy
    assert agent.query_calls == [("how many rows?", "simple")]
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_tool_executor_unknown_tool_raises():
    ex = AgentStrategyToolExecutor(_FakeAgent())
    with pytest.raises(ValueError):
        _run(ex.execute("delete_everything", {}))
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_tool_executor_codeact_without_runner_raises():
    # AT_AGENT_11: CodeAct must NEVER execute locally; without a configured
    # Code Runner MCP client it surfaces an error rather than falling back.
    ex = AgentStrategyToolExecutor(_FakeAgent(), code_runner=None)
    with pytest.raises(RuntimeError):
        _run(ex.execute("execute_code", {"code": "print(1)"}))


# --------------------------------------------------------------------------
# AT_AGENT_10 — ReAct max_iterations enforcement (real cloud_dog_agent loop)
# --------------------------------------------------------------------------
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")
def test_react_max_iterations_enforced():
    from cloud_dog_agent import ReActLoop, ReActConfig

    class _NeverAnswers:
        async def call(self, messages, tools=None):
            # Always request a tool call, never a final answer.
            return {"reasoning": "keep going", "tool_call": {"name": "query_database", "arguments": {"question": "x"}}}

    class _Echo:
        async def execute(self, tool_name, arguments):
            return "some rows"

    cfg = ReActConfig(max_iterations=3, max_wall_time_seconds=30)
    trace = _run(ReActLoop(cfg, _NeverAnswers(), _Echo()).run("q"))
    assert trace.iterations_used <= 3
    assert trace.terminated_by == "max_iterations"


# --------------------------------------------------------------------------
# I13 — config defaults
# --------------------------------------------------------------------------
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")
def test_defaults_yaml_agent_strategy_section():
    import yaml
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    with open(os.path.join(repo_root, "defaults.yaml")) as fh:
        d = yaml.safe_load(fh)
    agent = d["agent"]
    assert agent["default_strategy"] == "simple"
    assert agent["react"]["max_iterations"] == 5
    assert agent["codeact"]["runtime"] == "python"
    assert agent["rlm"]["max_subtasks"] == 5
    assert agent["reflexion"]["quality_threshold"] == 0.7
    # Existing keys preserved (N1 non-breaking)
    assert agent["top_k"] == 10
    assert agent["use_reflection"] is True
    assert isinstance(agent.get("system_prompt"), str) and agent["system_prompt"]
