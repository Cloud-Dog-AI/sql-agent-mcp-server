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

"""Compatibility helpers for routing legacy sql-agent LLM calls through cloud_dog_llm."""

from __future__ import annotations

import asyncio
import queue
import ssl
import threading
import uuid
from dataclasses import dataclass
from typing import Any

from cloud_dog_llm import LLMRequest, Message, SessionContext, get_llm_client
from cloud_dog_llm.runtime.client import LLMClient


def _nested_dict_get(data: dict[str, Any], key: str) -> Any:
    current: Any = data
    for part in key.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def config_get(config: Any, key: str, default: Any = None) -> Any:
    """Read a dotted config key from ConfigManager-like objects or plain dicts."""
    value = None
    if hasattr(config, "get"):
        try:
            value = config.get(key)
        except Exception:
            value = None
    if value is None and isinstance(config, dict):
        value = _nested_dict_get(config, key)
    return default if value is None else value


def normalize_provider(provider: str | None, base_url: str | None = None) -> str:
    provider_text = str(provider or "ollama").strip().lower()
    if provider_text in {"ollama", "openai", "openrouter", "anthropic", "openai_compat", "vllm"}:
        return provider_text
    if provider_text == "azure":
        return "openai"
    if provider_text in {"google", "bedrock"}:
        raise ValueError(f"cloud_dog_llm migration does not yet support provider '{provider_text}' in sql-agent")
    if base_url and "openrouter" in str(base_url).lower():
        return "openrouter"
    return "openai"


def build_cloud_dog_llm_config(
    config: Any,
    *,
    provider_override: str | None = None,
    model_override: str | None = None,
    timeout_seconds: float | None = None,
) -> dict[str, Any]:
    """Translate sql-agent LLM config into cloud_dog_llm factory config."""
    base_url = str(config_get(config, "llm.base_url", "") or "").strip()
    model = str(model_override or config_get(config, "llm.model", "") or "").strip()
    provider = normalize_provider(provider_override or config_get(config, "llm.provider", "ollama"), base_url)
    api_key = str(config_get(config, "llm.key", "") or "").strip()
    timeout_value = float(timeout_seconds or config_get(config, "llm.query_timeout", 360) or 360)

    if not base_url:
        raise ValueError("LLM base_url not configured - must set CLOUD_DOG__LLM__BASE_URL or llm.base_url in config")
    if not model:
        raise ValueError("LLM model not configured - must set CLOUD_DOG__LLM__MODEL or llm.model in config")

    provider_cfg: dict[str, Any] = {
        "enabled": True,
        "base_url": base_url,
        "model": model,
        "api_key": api_key,
        "timeout_seconds": timeout_value,
    }

    if provider == "openrouter":
        referer = str(config_get(config, "llm.openrouter.http_referer", "") or "").strip()
        title = str(config_get(config, "llm.openrouter.x_title", "") or "").strip()
        if referer or title:
            provider_cfg["extra_headers"] = {
                key: value
                for key, value in (("HTTP-Referer", referer), ("X-Title", title))
                if value
            }

    return {
        "llm": {"default_provider": provider},
        "providers": {provider: provider_cfg},
    }


def build_httpx_verify_value(ignore_tls: bool) -> bool | ssl.SSLContext:
    """Build explicit TLS verification for non-inference lifecycle endpoints."""
    if bool(ignore_tls):
        return False
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_default_certs()
    return context


def run_coro_sync(coro, *, timeout_seconds: float | None = None):
    """Run an async coroutine from sync code, even if a loop is already running."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        if timeout_seconds is None:
            return asyncio.run(coro)
        return asyncio.run(asyncio.wait_for(coro, timeout=timeout_seconds))

    result: dict[str, Any] = {"value": None, "error": None}

    def _worker() -> None:
        try:
            if timeout_seconds is None:
                result["value"] = asyncio.run(coro)
            else:
                result["value"] = asyncio.run(asyncio.wait_for(coro, timeout=timeout_seconds))
        except Exception as exc:  # noqa: BLE001
            result["error"] = exc

    thread = threading.Thread(target=_worker, name="cloud-dog-llm-sync", daemon=True)
    thread.start()
    thread.join(timeout_seconds)
    if thread.is_alive():
        raise TimeoutError(f"Coroutine did not complete within {timeout_seconds}s")
    if result["error"] is not None:
        raise result["error"]
    return result["value"]


def iter_async_iterable_sync(async_iterable):
    """Bridge an async iterator into a sync iterator."""
    q: queue.Queue[tuple[str, Any]] = queue.Queue()

    async def _consume() -> None:
        try:
            async for item in async_iterable:
                q.put(("item", item))
        except Exception as exc:  # noqa: BLE001
            q.put(("error", exc))
        finally:
            q.put(("done", None))

    def _worker() -> None:
        asyncio.run(_consume())

    thread = threading.Thread(target=_worker, name="cloud-dog-llm-stream", daemon=True)
    thread.start()

    while True:
        kind, value = q.get()
        if kind == "item":
            yield value
            continue
        if kind == "error":
            raise value
        break


def coerce_messages(payload: Any) -> list[Message]:
    """Convert legacy invoke payloads into cloud_dog_llm Message objects."""
    if isinstance(payload, str):
        return [Message(role="user", content=payload)]

    if isinstance(payload, list):
        messages: list[Message] = []
        for item in payload:
            if isinstance(item, Message):
                messages.append(item)
                continue
            if isinstance(item, dict):
                role = str(item.get("role") or "user")
                content = item.get("content") or ""
                messages.append(Message(role=role, content=content))
                continue
            role = str(getattr(item, "role", getattr(item, "type", "user")) or "user")
            content = getattr(item, "content", "")
            messages.append(Message(role=role, content=content))
        if messages:
            return messages

    raise TypeError(f"Unsupported LLM invoke payload type: {type(payload)!r}")


@dataclass(slots=True)
class SyncLLMInvokeResponse:
    content: str
    raw: Any = None


class SyncLLMInvokeAdapter:
    """Expose a minimal `.invoke(...)` surface backed by cloud_dog_llm."""

    def __init__(self, client: Any, *, provider_id: str, model: str):
        self._client = client
        self._provider_id = provider_id
        self._model = model

    def invoke(self, payload: Any) -> SyncLLMInvokeResponse:
        request_id = uuid.uuid4().hex
        request = LLMRequest(
            messages=coerce_messages(payload),
            provider_id=self._provider_id,
            model=self._model,
        )
        session = SessionContext(session_id=request_id, correlation_id=request_id)
        response = run_coro_sync(self._client.chat(request, session))
        return SyncLLMInvokeResponse(content=str(response.content or ""), raw=response)


def create_sync_invoke_adapter(config: Any) -> SyncLLMInvokeAdapter:
    client_config = build_cloud_dog_llm_config(config)
    provider_id = str(client_config["llm"]["default_provider"])
    provider_raw = dict(client_config["providers"][provider_id])
    runtime_client = get_llm_client(client_config)
    return SyncLLMInvokeAdapter(
        runtime_client,
        provider_id=provider_id,
        model=str(provider_raw["model"]),
    )


def create_runtime_client(
    config: Any,
    *,
    provider_override: str | None = None,
    model_override: str | None = None,
    timeout_seconds: float | None = None,
    connect_timeout: float | None = None,
    ignore_tls: bool = False,
) -> tuple[LLMClient, str, str]:
    """Build the shared cloud_dog_llm runtime client without local adapters."""
    client_config = build_cloud_dog_llm_config(
        config,
        provider_override=provider_override,
        model_override=model_override,
        timeout_seconds=timeout_seconds,
    )
    provider_id = str(client_config["llm"]["default_provider"])
    provider_raw = dict(client_config["providers"][provider_id])
    if ignore_tls:
        raise ValueError("llm.ignore_tls is unsupported by the sanctioned shared provider runtime")
    _ = connect_timeout
    runtime_client = get_llm_client(client_config)
    return runtime_client, provider_id, str(provider_raw["model"])
