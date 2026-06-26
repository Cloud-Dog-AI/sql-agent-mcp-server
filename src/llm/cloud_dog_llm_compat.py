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
import json
import queue
import ssl
import threading
import uuid
from dataclasses import dataclass
from typing import Any

import httpx

from cloud_dog_llm import LLMRequest, LLMResponse, Message, SessionContext, get_llm_client
from cloud_dog_llm.config.models import ProviderConfig
from cloud_dog_llm.domain.enums import EventType
from cloud_dog_llm.domain.errors import InvalidRequestError, ProviderUnavailableError
from cloud_dog_llm.domain.models import LLMEvent
from cloud_dog_llm.providers.ollama import OllamaAdapter
from cloud_dog_llm.providers.openai_compat import OpenAICompatAdapter
from cloud_dog_llm.providers.registry import ProviderRegistry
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

    return {
        "llm": {"default_provider": provider},
        "providers": {provider: provider_cfg},
    }


def build_httpx_verify_value(ignore_tls: bool) -> bool | ssl.SSLContext:
    """
    Build an explicit TLS verify object for httpx.

    Passing `verify=True` lets httpx create its own default SSL context, which
    trips a recursion bug on this runtime. Build the context ourselves instead.
    """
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
    provider_cfg = ProviderConfig(
        provider_id=provider_id,
        base_url=str(provider_raw["base_url"]),
        model=str(provider_raw["model"]),
        api_key=str(provider_raw.get("api_key", "")),
        timeout_seconds=float(provider_raw.get("timeout_seconds", 300.0)),
        extra_headers=provider_raw.get("extra_headers"),
    )

    ignore_tls = bool(config_get(config, "llm.ignore_tls", False))
    connect_timeout = float(config_get(config, "llm.connect_timeout", 10.0) or 10.0)
    timeout = httpx.Timeout(float(provider_cfg.timeout_seconds), connect=connect_timeout)
    client = httpx.AsyncClient(timeout=timeout, verify=build_httpx_verify_value(ignore_tls))

    providers = ProviderRegistry()
    if provider_id == "ollama":
        adapter = OllamaAdapter(provider_cfg, client=client)
    else:
        adapter = OpenAICompatAdapter(provider_cfg, client=client)
    providers.register(provider_id, adapter)
    runtime_client = LLMClient(provider_registry=providers, default_provider_id=provider_id)
    return SyncLLMInvokeAdapter(runtime_client, provider_id=provider_id, model=provider_cfg.model)


def _split_system_and_prompt(messages: list[Message]) -> tuple[str | None, str]:
    system_parts: list[str] = []
    prompt_parts: list[str] = []
    for message in messages:
        text = message.content if isinstance(message.content, str) else str(message.content)
        if message.role == "system":
            system_parts.append(text)
        else:
            prompt_parts.append(text)
    prompt = "\n\n".join([part for part in prompt_parts if part]).strip()
    system_prompt = "\n\n".join([part for part in system_parts if part]).strip() or None
    return system_prompt, prompt


def _extract_json_object_text(raw_text: Any) -> str | None:
    text = str(raw_text or "").strip()
    if not text:
        return None

    candidates = [text]
    if "```" in text:
        for part in text.split("```"):
            candidate = part.strip()
            if not candidate:
                continue
            if candidate.lower().startswith("json"):
                candidate = candidate[4:].strip()
            candidates.append(candidate)

    first = text.find("{")
    last = text.rfind("}")
    if first >= 0 and last > first:
        candidates.append(text[first:last + 1])

    seen: set[str] = set()
    for candidate in candidates:
        current = str(candidate or "").strip()
        if not current or current in seen:
            continue
        seen.add(current)
        try:
            parsed = json.loads(current)
        except Exception:
            continue
        if isinstance(parsed, dict):
            return current
    return None


class SQLAgentOllamaAdapter(OllamaAdapter):
    """Ollama adapter preserving sql-agent generate/think/json-mode semantics."""

    def __init__(self, config: ProviderConfig, *, verify_ssl: bool = True, client: httpx.AsyncClient | None = None) -> None:
        timeout = client.timeout if client is not None else httpx.Timeout(config.timeout_seconds)
        async_client = client or httpx.AsyncClient(timeout=timeout, verify=verify_ssl)
        super().__init__(config, client=async_client)

    async def invoke(self, request: LLMRequest) -> LLMResponse:
        model = request.model or self.config.model
        system_prompt, prompt = _split_system_and_prompt(request.messages)
        options = dict(request.params)
        think_value = options.pop("think", None)
        format_value = options.pop("format", None)
        if request.temperature is not None and "temperature" not in options:
            options["temperature"] = float(request.temperature)
        if request.max_tokens is not None and "num_predict" not in options:
            options["num_predict"] = int(request.max_tokens)

        body: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": options,
        }
        if system_prompt:
            body["system"] = system_prompt
        if think_value is not None:
            body["think"] = think_value
        if format_value is not None and str(format_value).strip():
            body["format"] = format_value

        try:
            resp = await self._client.post(f"{self.config.base_url.rstrip('/')}/api/generate", json=body)
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(str(exc)) from exc

        if resp.status_code >= 400:
            raise InvalidRequestError(f"Ollama generate failed with {resp.status_code}")

        data = resp.json()
        content = str(data.get("response") or "")
        if not content:
            thinking = str(data.get("thinking") or "")
            extracted = _extract_json_object_text(thinking)
            if extracted:
                content = extracted
            elif str(format_value or "").strip().lower() != "json":
                content = thinking

        return LLMResponse(
            request_id=uuid.uuid4().hex,
            provider_id=self.config.provider_id,
            model_id=model,
            content=content,
            raw_provider_response=data,
        )

    async def invoke_stream(self, request: LLMRequest):
        model = request.model or self.config.model
        system_prompt, prompt = _split_system_and_prompt(request.messages)
        options = dict(request.params)
        think_value = options.pop("think", None)
        format_value = options.pop("format", None)
        if request.temperature is not None and "temperature" not in options:
            options["temperature"] = float(request.temperature)
        if request.max_tokens is not None and "num_predict" not in options:
            options["num_predict"] = int(request.max_tokens)

        body: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "stream": True,
            "options": options,
        }
        if system_prompt:
            body["system"] = system_prompt
        if think_value is not None:
            body["think"] = think_value
        if format_value is not None and str(format_value).strip():
            body["format"] = format_value

        request_id = uuid.uuid4().hex
        yield LLMEvent(
            type=EventType.RESPONSE_STARTED,
            request_id=request_id,
            provider_id=self.config.provider_id,
            model_id=model,
        )
        use_thinking_fallback = str(format_value or "").strip().lower() == "json"
        try:
            async with self._client.stream("POST", f"{self.config.base_url.rstrip('/')}/api/generate", json=body) as resp:
                if resp.status_code >= 400:
                    raise InvalidRequestError(f"Ollama stream failed with {resp.status_code}")
                async for line in resp.aiter_lines():
                    current = line.strip()
                    if not current:
                        continue
                    try:
                        data = json.loads(current)
                    except json.JSONDecodeError:
                        continue
                    text = str(data.get("response") or "")
                    if not text and use_thinking_fallback:
                        text = str(data.get("thinking") or "")
                    if text:
                        yield LLMEvent(
                            type=EventType.DELTA_TEXT,
                            request_id=request_id,
                            provider_id=self.config.provider_id,
                            model_id=model,
                            text=text,
                        )
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(str(exc)) from exc
        yield LLMEvent(
            type=EventType.RESPONSE_COMPLETED,
            request_id=request_id,
            provider_id=self.config.provider_id,
            model_id=model,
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
    """Build a cloud_dog_llm runtime client with sql-agent compatibility adapters."""
    client_config = build_cloud_dog_llm_config(
        config,
        provider_override=provider_override,
        model_override=model_override,
        timeout_seconds=timeout_seconds,
    )
    provider_id = str(client_config["llm"]["default_provider"])
    provider_raw = dict(client_config["providers"][provider_id])
    if provider_id == "openrouter":
        extra_headers = dict(provider_raw.get("extra_headers") or {})
        extra_headers.setdefault("HTTP-Referer", "https://example.com")
        extra_headers.setdefault("X-Title", "Cloud-Dog AI")
        provider_raw["extra_headers"] = extra_headers
    provider_cfg = ProviderConfig(
        provider_id=provider_id,
        base_url=str(provider_raw["base_url"]),
        model=str(provider_raw["model"]),
        api_key=str(provider_raw.get("api_key", "")),
        timeout_seconds=float(provider_raw.get("timeout_seconds", 300.0)),
        extra_headers=provider_raw.get("extra_headers"),
    )

    timeout = httpx.Timeout(float(timeout_seconds or provider_cfg.timeout_seconds), connect=connect_timeout or 10.0)
    client = httpx.AsyncClient(timeout=timeout, verify=build_httpx_verify_value(ignore_tls))

    providers = ProviderRegistry()
    if provider_id == "ollama":
        adapter = SQLAgentOllamaAdapter(
            provider_cfg,
            verify_ssl=not bool(ignore_tls),
            client=client,
        )
    else:
        adapter = OpenAICompatAdapter(provider_cfg, client=client)
    providers.register(provider_id, adapter)
    runtime_client = LLMClient(provider_registry=providers, default_provider_id=provider_id)
    return runtime_client, provider_id, provider_cfg.model
