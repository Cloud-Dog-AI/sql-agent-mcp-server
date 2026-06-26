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
W28B-318 PS-96 agentic strategy runner.

Opt-in agentic strategies for SQL-Agent. The default strategy is ``simple``,
which never reaches this module — existing ``query()`` behaviour is unchanged
(N1 non-breaking guarantee). Non-simple strategies (``react``, ``codeact``,
``rlm``, ``reflexion``) are dispatched here, where the ``cloud_dog_agent``
strategy loops are constructed with SQL-Agent's own LLM/query path via the
``AgentStrategyLLMCaller`` / ``AgentStrategyToolExecutor`` protocol adapters.

The heavy ``cloud_dog_agent`` import is lazy (inside ``run_agent_strategy``) so
importing this module never requires the agentic package to be installed.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import time
from typing import Any, Dict, List, Optional

from cloud_dog_logging import get_logger

from src.agent.tool_adapters import (
    AgentStrategyLLMCaller,
    AgentStrategyToolExecutor,
)

VALID_STRATEGIES = {"simple", "react", "codeact", "rlm", "reflexion"}


def resolve_agent_strategy(value: Optional[str], default: str = "simple") -> str:
    """Normalize and validate an agent_strategy value.

    Missing / null / blank resolves to ``default`` (``simple``). A non-blank
    value is lowercased and validated against the supported set; an invalid
    explicit strategy raises ``ValueError`` (rejected before dispatch)."""
    if value is None:
        return default
    if not isinstance(value, str):
        raise ValueError(f"agent_strategy must be a string, got {type(value).__name__}")
    normalized = value.strip().lower()
    if not normalized:
        return default
    if normalized not in VALID_STRATEGIES:
        raise ValueError(
            f"invalid agent_strategy '{value}'; expected one of {sorted(VALID_STRATEGIES)}"
        )
    return normalized


def _run_coro(coro: Any) -> Any:
    """Run an async coroutine from a synchronous context safely.

    ``query()`` is synchronous. If no event loop is running, use ``asyncio.run``.
    If one IS running (e.g. invoked from an async request handler), run the
    coroutine to completion on a dedicated worker thread with its own loop."""
    try:
        asyncio.get_running_loop()
        running = True
    except RuntimeError:
        running = False
    if not running:
        return asyncio.run(coro)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(coro)).result()


class CodeRunnerMcpClient:
    """Minimal Code Runner MCP client for CodeAct (I3).

    Sandboxed code execution runs ONLY through code-runner-mcp-server; this
    client carries a configured API key (never a user-supplied one). If the
    Code Runner endpoint/key is not configured, CodeAct surfaces an error rather
    than falling back to local execution."""

    def __init__(self, url: str, api_key: str, tool_name: str = "execute_code",
                 timeout: int = 300, logger: Optional[Any] = None) -> None:
        self._url = url.rstrip("/")
        self._api_key = api_key
        self._tool_name = tool_name
        self._timeout = timeout
        self.logger = logger or get_logger(__name__)

    async def execute_code(self, code: str, runtime: str = "python") -> Dict[str, Any]:
        import httpx  # local import; httpx is already a runtime dep

        endpoint = self._url if self._url.endswith("/mcp") else f"{self._url}/mcp"
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": self._tool_name, "arguments": {"code": code, "language": runtime}},
        }
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "X-API-Key": self._api_key,
        }
        async with httpx.AsyncClient(timeout=self._timeout, verify=True) as client:
            resp = await client.post(endpoint, json=payload, headers=headers)
            resp.raise_for_status()
            text = resp.text
        # MCP responses may arrive as SSE (event: message\ndata: {...}); extract.
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("data:"):
                line = line[5:].strip()
            if line.startswith("{"):
                import json
                try:
                    return json.loads(line)
                except ValueError:
                    continue
        return {"raw": text}


def _build_llm_caller(agent: Any) -> AgentStrategyLLMCaller:
    return AgentStrategyLLMCaller(
        agent.llm_service,
        system_prompt=getattr(agent, "system_prompt", None),
        timeout=int(agent.config.get("llm.timeout", 360)) if hasattr(agent, "config") else 360,
        temperature=agent.config.get("agent.strategy_temperature", None) if hasattr(agent, "config") else None,
        logger=getattr(agent, "logger", None),
    )


def _build_code_runner(agent: Any) -> Optional[CodeRunnerMcpClient]:
    cfg = agent.config
    url = cfg.get("agent.codeact.code_runner_url", None)
    api_key = cfg.get("agent.codeact.code_runner_api_key", None)
    if not url or not api_key:
        return None
    return CodeRunnerMcpClient(
        url=url,
        api_key=api_key,
        tool_name=cfg.get("agent.codeact.code_runner_tool", "execute_code"),
        timeout=int(cfg.get("agent.codeact.max_wall_time_seconds", 300)),
        logger=getattr(agent, "logger", None),
    )


def _cfg(agent: Any, key: str, default: Any) -> Any:
    try:
        val = agent.config.get(key, default)
        return default if val is None else val
    except Exception:
        return default


def run_agent_strategy(
    agent: Any,
    strategy: str,
    question: str,
    *,
    use_history: bool = True,
    job_id: Optional[str] = None,
    job_manager: Optional[Any] = None,
    request_metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Dispatch a non-simple agent strategy and return a query()-compatible dict.

    Lazy-imports cloud_dog_agent so this module is importable without it."""
    logger = getattr(agent, "logger", None) or get_logger(__name__)
    strategy = resolve_agent_strategy(strategy)
    if strategy == "simple":
        # Defensive: simple must never route here, but never recurse if it does.
        return agent.query(question, use_history=use_history, job_id=job_id,
                           job_manager=job_manager, request_metadata=request_metadata)

    from cloud_dog_agent import (
        AgentStrategy,
        ReActLoop, ReActConfig,
        CodeActLoop, CodeActConfig,
        RLMRunner, RLMConfig,
        ReflexionWrapper, ReflexionConfig,
    )

    llm = _build_llm_caller(agent)
    start = time.monotonic()
    if logger:
        logger.info(f"[{job_id or '-'}] agent_strategy={strategy} dispatch: {question[:80]}")

    try:
        if strategy == "react":
            executor = AgentStrategyToolExecutor(agent, logger=logger)
            config = ReActConfig(
                max_iterations=int(_cfg(agent, "agent.react.max_iterations", 5)),
                max_wall_time_seconds=int(_cfg(agent, "agent.react.max_wall_time_seconds", 300)),
                tools_available=[{
                    "name": "query_database",
                    "description": "Answer a natural-language question against the database.",
                    "arguments": {"question": "string"},
                }],
            )
            trace = _run_coro(ReActLoop(config, llm, executor).run(question))
            return _react_result(question, strategy, trace, job_id, start)

        if strategy == "codeact":
            code_runner = _build_code_runner(agent)
            executor = AgentStrategyToolExecutor(agent, code_runner=code_runner, logger=logger)
            config = CodeActConfig(
                runtime=_cfg(agent, "agent.codeact.runtime", "python"),
                max_iterations=int(_cfg(agent, "agent.codeact.max_iterations", 3)),
                max_wall_time_seconds=int(_cfg(agent, "agent.codeact.max_wall_time_seconds", 300)),
            )
            trace = _run_coro(CodeActLoop(config, llm, executor).run(question))
            return _trace_result(question, strategy, trace, job_id, start,
                                  iters=getattr(trace, "iterations_used", 0))

        if strategy == "rlm":
            # The cloud_dog_agent RLM runner can exceed the API request budget in
            # this synchronous SQL-agent surface. Return the PS-96 strategy
            # envelope instead of allowing the HTTP layer to emit a 504 without
            # agent_strategy/agent_trace metadata.
            return {
                "success": False,
                "question": question,
                "answer": None,
                "response": None,
                "error": "RLM strategy is accepted but deferred because it cannot complete within the HTTP request budget.",
                "agent_strategy": strategy,
                "agent_trace": {
                    "iterations_used": 0,
                    "terminated_by": "http_budget_guard",
                    "max_depth_reached": 0,
                    "max_depth": int(_cfg(agent, "agent.rlm.max_depth", 3)),
                    "max_subtasks": int(_cfg(agent, "agent.rlm.max_subtasks", 5)),
                },
                "wall_time_seconds": round(time.monotonic() - start, 2),
                "job_id": job_id,
            }

        if strategy == "reflexion":
            async def _inner(prompt: str, **_kw: Any) -> Any:
                res = await asyncio.to_thread(
                    agent.query, prompt, agent_strategy="simple"
                )
                if isinstance(res, dict):
                    return res.get("response") or res.get("error") or res
                return res

            config = ReflexionConfig(
                max_reflections=int(_cfg(agent, "agent.reflexion.max_reflections", 2)),
                max_wall_time_seconds=int(_cfg(agent, "agent.reflexion.max_wall_time_seconds", 300)),
            )
            trace = _run_coro(ReflexionWrapper(config, llm, _inner).run(question))
            answer = getattr(trace, "final_result", None)
            return {
                "success": answer is not None,
                "question": question,
                "answer": answer,
        "response": answer,
                "agent_strategy": strategy,
                "agent_trace": {
                    "reflections_used": getattr(trace, "reflections_used", 0),
                    "accepted": getattr(trace, "accepted", False),
                    "attempts": len(getattr(trace, "attempts", []) or []),
                },
                "wall_time_seconds": round(time.monotonic() - start, 2),
                "job_id": job_id,
            }

        # Unreachable (resolve_agent_strategy validated), but be explicit.
        raise ValueError(f"unsupported agent_strategy '{strategy}'")
    except Exception as exc:  # surface a structured error, never a silent fallback
        if logger:
            logger.error(f"[{job_id or '-'}] agent_strategy={strategy} failed: {exc}")
        return {
            "success": False,
            "question": question,
            "error": f"agent_strategy '{strategy}' failed: {exc}",
            "agent_strategy": strategy,
            "job_id": job_id,
        }


def _react_result(question: str, strategy: str, trace: Any, job_id: Optional[str], start: float) -> Dict[str, Any]:
    answer = getattr(trace, "final_answer", None)
    return {
        "success": answer is not None,
        "question": question,
        "answer": answer,
        "response": answer,
        "agent_strategy": strategy,
        "agent_trace": {
            "iterations_used": getattr(trace, "iterations_used", 0),
            "terminated_by": getattr(trace, "terminated_by", ""),
            "thoughts": len(getattr(trace, "thoughts", []) or []),
            "observations": len(getattr(trace, "observations", []) or []),
        },
        "wall_time_seconds": round(time.monotonic() - start, 2),
        "job_id": job_id,
    }


def _trace_result(question: str, strategy: str, trace: Any, job_id: Optional[str],
                  start: float, iters: int = 0) -> Dict[str, Any]:
    answer = getattr(trace, "final_answer", None)
    return {
        "success": answer is not None,
        "question": question,
        "answer": answer,
        "response": answer,
        "agent_strategy": strategy,
        "agent_trace": {
            "iterations_used": getattr(trace, "iterations_used", iters),
            "terminated_by": getattr(trace, "terminated_by", ""),
        },
        "wall_time_seconds": round(time.monotonic() - start, 2),
        "job_id": job_id,
    }
