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

"""W28I-1218 — ``code.execute`` A2A client (consumer side).

SQL-Agent invokes the code-runner producer over A2A so query results can be
post-processed by sandboxed code (e.g. run a short Python snippet to transform
or aggregate a result set). Code never runs locally — it is always dispatched
to code-runner-mcp-server's ``code.execute`` A2A skill.

Producer contract (LIVE, W28I-1218 producer side):
    POST <base_url>/a2a/tasks
    headers: X-API-Key: <code-runner api key>, content-type: application/json
    body:    {"task_id": "<id>",
              "skill_id": "code.execute",
              "input": {"code": "<code>", "language": "python"|"node"}}
    reply:   {"status": "completed"|"failed",
              "result": {"stdout", "stderr", "exit_code", "duration_ms", ...}}

This module follows SQL-Agent's existing outbound-A2A pattern
(``src/agent/agent_strategy_runner.CodeRunnerMcpClient``): a thin httpx client
carrying a *configured* API key (never a user-supplied one), with the base URL
and key read from the service's config/env mechanism. The caller's
correlation-id is propagated to the producer (``X-Correlation-Id`` header plus a
``correlation_id`` field on the payload) so code-runner's audit log can be
linked back to the originating SQL-Agent request.
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, Optional

from cloud_dog_logging import get_logger

# Supported runtimes accepted by the code-runner ``code.execute`` skill.
SUPPORTED_LANGUAGES = ("python", "node")

# Config keys (dotted paths resolved via ConfigManager.get / defaults.yaml /
# env overlay). The env-var form is CLOUD_DOG__<SECTION>__<KEY> uppercased,
# e.g. CLOUD_DOG__AGENT__CODE_EXECUTE__CODE_RUNNER_BASE_URL.
CONFIG_BASE_URL = "agent.code_execute.code_runner_base_url"
CONFIG_CODE_RUNNER_AUTH_SETTING = "agent.code_execute.code_runner_api_key"
CONFIG_SKILL_ID = "agent.code_execute.skill_id"
CONFIG_TIMEOUT = "agent.code_execute.timeout_seconds"

DEFAULT_SKILL_ID = "code.execute"
DEFAULT_TIMEOUT = 300


class CodeExecuteA2AError(RuntimeError):
    """Raised when the code.execute A2A invocation cannot be completed."""


class CodeExecuteA2AClient:
    """Outbound A2A client for the code-runner ``code.execute`` skill.

    The base URL and API key are *injected* (resolved from config by
    :func:`build_from_config`) — they are never sourced from caller/user input,
    so a malicious question can never redirect execution or leak the key.
    """

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        skill_id: str = DEFAULT_SKILL_ID,
        timeout: int = DEFAULT_TIMEOUT,
        logger: Optional[Any] = None,
    ) -> None:
        if not base_url:
            raise ValueError("base_url is required")
        if not api_key:
            raise ValueError("api_key is required")
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._skill_id = skill_id or DEFAULT_SKILL_ID
        self._timeout = int(timeout) if timeout else DEFAULT_TIMEOUT
        self.logger = logger or get_logger(__name__)

    @property
    def endpoint(self) -> str:
        """Full A2A tasks endpoint (``<base_url>/a2a/tasks``)."""
        if self._base_url.endswith("/a2a/tasks"):
            return self._base_url
        if self._base_url.endswith("/a2a"):
            return f"{self._base_url}/tasks"
        return f"{self._base_url}/a2a/tasks"

    def _resolve_correlation_id(self, correlation_id: Optional[str]) -> Optional[str]:
        """Return the caller correlation-id, falling back to the ambient one.

        Uses SQL-Agent's existing correlation context
        (``cloud_dog_api_kit.correlation.context``) when no explicit id is
        supplied, mirroring the web proxy's outbound-call propagation."""
        if correlation_id:
            return correlation_id
        try:
            from cloud_dog_api_kit.correlation.context import get_correlation_id
            return get_correlation_id()
        except Exception:  # noqa: BLE001 - correlation is best-effort, never fatal
            return None

    def build_request(
        self,
        code: str,
        language: str = "python",
        *,
        task_id: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Construct the (headers, payload) for a ``code.execute`` A2A task.

        Split out from :meth:`execute` so the request shape is unit-testable
        without any network. The correlation-id (explicit or ambient) is placed
        both on the ``X-Correlation-Id`` header and the payload."""
        if not code or not str(code).strip():
            raise ValueError("code must be a non-empty string")
        language = (language or "python").strip().lower()
        if language not in SUPPORTED_LANGUAGES:
            raise ValueError(
                f"unsupported language '{language}'; expected one of {list(SUPPORTED_LANGUAGES)}"
            )

        task_id = task_id or str(uuid.uuid4())
        corr = self._resolve_correlation_id(correlation_id)

        payload: Dict[str, Any] = {
            "task_id": task_id,
            "skill_id": self._skill_id,
            "input": {"code": code, "language": language},
        }
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-API-Key": self._api_key,
        }
        if corr:
            headers["X-Correlation-Id"] = corr
            payload["correlation_id"] = corr

        return {"headers": headers, "payload": payload}

    async def execute(
        self,
        code: str,
        language: str = "python",
        *,
        task_id: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Dispatch ``code`` to the code-runner ``code.execute`` A2A skill.

        Returns the producer's parsed JSON reply (``status`` + ``result``).
        Raises :class:`CodeExecuteA2AError` on transport / HTTP failure."""
        import httpx  # local import; httpx is already a runtime dep

        req = self.build_request(
            code, language, task_id=task_id, correlation_id=correlation_id
        )
        endpoint = self.endpoint
        self.logger.info(
            "code.execute A2A -> %s (task_id=%s, language=%s, correlation_id=%s)",
            endpoint,
            req["payload"]["task_id"],
            req["payload"]["input"]["language"],
            req["payload"].get("correlation_id"),
        )
        try:
            async with httpx.AsyncClient(timeout=self._timeout, verify=True) as client:
                resp = await client.post(
                    endpoint, json=req["payload"], headers=req["headers"]
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPError as exc:
            raise CodeExecuteA2AError(
                f"code.execute A2A call to {endpoint} failed: {exc}"
            ) from exc

        status = data.get("status")
        if status not in ("completed", "failed"):
            self.logger.warning(
                "code.execute A2A returned unexpected status=%r (task_id=%s)",
                status,
                req["payload"]["task_id"],
            )
        return data


def build_from_config(config: Any, logger: Optional[Any] = None) -> Optional[CodeExecuteA2AClient]:
    """Build a :class:`CodeExecuteA2AClient` from the service config.

    Returns ``None`` when the base URL or API key is not configured, so the
    capability is cleanly disabled rather than erroring (parity with
    ``agent_strategy_runner._build_code_runner``)."""
    base_url = config.get(CONFIG_BASE_URL, None)
    api_key = config.get(CONFIG_CODE_RUNNER_AUTH_SETTING, None)
    if not base_url or not api_key:
        return None
    return CodeExecuteA2AClient(
        base_url=base_url,
        api_key=api_key,
        skill_id=config.get(CONFIG_SKILL_ID, DEFAULT_SKILL_ID),
        timeout=int(config.get(CONFIG_TIMEOUT, DEFAULT_TIMEOUT) or DEFAULT_TIMEOUT),
        logger=logger,
    )


def get_code_execute_function_for_llm() -> Dict[str, Any]:
    """LLM function-calling description for the ``code.execute`` capability.

    Mirrors ``tools.get_context_query_function_for_llm`` so the agent's tool
    registry can advertise post-query code transformations uniformly."""
    return {
        "name": "execute_code_transform",
        "description": (
            "Run a short sandboxed code snippet (Python or Node) to transform, "
            "reshape, or aggregate a SQL query result. Execution is delegated to "
            "the code-runner service over A2A (code.execute skill); code NEVER runs "
            "locally. Use this for post-query data transformations the database "
            "dialect cannot express directly (e.g. pivot/reshape, statistical "
            "summaries, formatting). The snippet must read its input from stdin or "
            "an injected variable and print the transformed result to stdout."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "The code to execute. Must print its result to stdout.",
                },
                "language": {
                    "type": "string",
                    "enum": list(SUPPORTED_LANGUAGES),
                    "description": "Runtime language (default: python).",
                },
            },
            "required": ["code"],
        },
    }
