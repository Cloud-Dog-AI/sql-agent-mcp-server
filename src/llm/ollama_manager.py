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

"""Ollama lifecycle manager backed by cloud_dog_llm-compatible transport."""

from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional

from cloud_dog_logging import AppLogger, get_logger
import httpx
from cloud_dog_llm.config.models import ProviderConfig
from cloud_dog_llm.domain.models import LLMRequest, Message
from cloud_dog_llm.providers.base import ProviderAdapter
from cloud_dog_llm.providers.factory import create_provider

from src.llm.cloud_dog_llm_compat import (
    build_httpx_verify_value,
    run_coro_sync,
)


class OllamaManager:
    """Manages Ollama model availability and lightweight inference checks."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        logger: Optional[AppLogger] = None,
        auto_pull: bool = None,
        verify_ssl: bool = True,
    ):
        if not base_url:
            raise ValueError("Ollama base_url must be provided by configuration")
        self.base_url = str(base_url).rstrip("/")
        self.api_key = str(api_key or "").strip()
        self.logger = logger or get_logger(__name__)
        self.verify_ssl = bool(verify_ssl)
        self.auto_pull = bool(auto_pull) if auto_pull is not None else False
        self.logger.debug("OllamaManager initialized: auto_pull=%s", self.auto_pull)

    @classmethod
    def from_config(cls, config: Dict[str, Any], logger: Optional[AppLogger] = None):
        base_url = config.get("base_url")
        if not base_url:
            raise ValueError("Ollama base_url not configured - must set base_url in config")
        auto_pull = config.get("auto_pull", False)
        verify_ssl = bool(config.get("verify_ssl", True))
        api_key = config.get("api_key") or config.get("key")
        return cls(
            base_url=base_url,
            api_key=api_key,
            logger=logger,
            auto_pull=auto_pull,
            verify_ssl=verify_ssl,
        )

    def _auth_headers(self) -> Dict[str, str]:
        """Return the configured authenticated transport headers, without logging them."""
        if not self.api_key:
            return {}
        return {
            "X-API-Key": self.api_key,
            "Authorization": f"Bearer {self.api_key}",
        }

    def _provider_config(self, *, model_name: str = "") -> ProviderConfig:
        return ProviderConfig(
            provider_id="ollama",
            base_url=self.base_url,
            model=str(model_name or ""),
            api_key=self.api_key,
            timeout_seconds=60.0,
        )

    def _adapter(self, *, model_name: str = "", timeout: float = 60.0) -> ProviderAdapter:
        if not self.verify_ssl:
            raise ValueError("TLS verification cannot be disabled for shared provider inference")
        config = self._provider_config(model_name=model_name)
        config = ProviderConfig(
            provider_id=config.provider_id,
            base_url=config.base_url,
            model=config.model,
            api_key=config.api_key,
            timeout_seconds=float(timeout),
            reasoning_mode=config.reasoning_mode,
        )
        return create_provider(config)

    def _request_json(
        self,
        endpoint: str,
        *,
        method: str = "GET",
        json_data: Optional[Dict[str, Any]] = None,
        timeout: float = 30.0,
    ) -> Optional[Dict[str, Any]]:
        async def _send() -> Optional[Dict[str, Any]]:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(timeout),
                verify=build_httpx_verify_value(ignore_tls=not self.verify_ssl),
            ) as client:
                try:
                    response = await client.request(
                        method.upper(),
                        f"{self.base_url}{endpoint}",
                        json=json_data,
                        headers=self._auth_headers(),
                    )
                    response.raise_for_status()
                    if not response.text:
                        return {}
                    return response.json()
                except httpx.ConnectError as exc:
                    self.logger.error("Connection error to Ollama at %s: %s", self.base_url, exc)
                    return None
                except httpx.TimeoutException:
                    self.logger.error("Request timeout to Ollama at %s", self.base_url)
                    return None
                except httpx.HTTPError as exc:
                    self.logger.error("Request error: %s", exc)
                    return None
                except Exception as exc:  # noqa: BLE001
                    self.logger.error("Unexpected error: %s", exc)
                    return None

        return run_coro_sync(_send())

    def _stream_json_lines(
        self,
        endpoint: str,
        *,
        json_data: Optional[Dict[str, Any]] = None,
        timeout: float = 600.0,
    ) -> bool:
        async def _send() -> bool:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(timeout),
                verify=build_httpx_verify_value(ignore_tls=not self.verify_ssl),
            ) as client:
                try:
                    start_time = time.time()
                    async with client.stream(
                        "POST",
                        f"{self.base_url}{endpoint}",
                        json=json_data,
                        headers=self._auth_headers(),
                    ) as response:
                        response.raise_for_status()
                        async for line in response.aiter_lines():
                            if time.time() - start_time > timeout:
                                self.logger.error("Pull operation timed out after %ss", timeout)
                                return False
                            current = str(line or "").strip()
                            if not current:
                                continue
                            try:
                                data = json.loads(current)
                                status = data.get("status", "")
                                if "digest" in data:
                                    progress = data.get("completed", 0)
                                    total = data.get("total", 0)
                                    if total:
                                        pct = (float(progress) / float(total)) * 100.0
                                        self.logger.debug("   %s: %.1f%% (%s/%s)", status, pct, progress, total)
                                    else:
                                        self.logger.debug("   %s", status)
                                else:
                                    self.logger.debug("   %s", status)
                            except Exception:
                                self.logger.debug("   %s", current)
                    return True
                except httpx.TimeoutException:
                    self.logger.error("Pull operation timed out after %ss", timeout)
                    return False
                except Exception as exc:  # noqa: BLE001
                    self.logger.error("Error pulling model: %s", exc)
                    return False

        return bool(run_coro_sync(_send()))

    def check_connection(self) -> bool:
        try:
            self.logger.debug("Checking Ollama connection at %s...", self.base_url)
            # Ollama does not expose the generic provider health contract used by
            # every shared adapter. Its supported, authenticated readiness probe
            # is the model catalogue endpoint used by the lifecycle operations.
            healthy = self._request_json("/api/tags", timeout=10.0) is not None
            if healthy:
                self.logger.debug(" Ollama server is reachable")
            else:
                self.logger.error(" Ollama server not reachable")
            return healthy
        except Exception as exc:  # noqa: BLE001
            self.logger.error(" Ollama server not reachable: %s", exc)
            return False

    def list_models(self) -> List[str]:
        try:
            response = self._request_json("/api/tags")
            if not response:
                self.logger.warning("Failed to fetch model list")
                return []
            models = [str(model.get("name")) for model in response.get("models", []) if model.get("name")]
            self.logger.debug("Found %s models: %s", len(models), models)
            return models
        except Exception as exc:  # noqa: BLE001
            self.logger.error("Error listing models: %s", exc)
            return []

    def model_exists(self, model_name: str) -> bool:
        models = self.list_models()
        exists = model_name in models
        if exists:
            self.logger.debug(" Model '%s' is available", model_name)
        else:
            self.logger.warning(" Model '%s' is NOT available", model_name)
            self.logger.debug("   Available models: %s", models if models else "None")
        return exists

    def pull_model(self, model_name: str, stream: bool = True, max_wait: int = 600) -> bool:
        try:
            self.logger.info(" Pulling model '%s'... (this may take several minutes)", model_name)
            payload = {"name": model_name, "stream": stream}
            if stream:
                if self._stream_json_lines("/api/pull", json_data=payload, timeout=float(max_wait)):
                    self.logger.info(" Model '%s' pulled successfully", model_name)
                    return True
                self.logger.error(" Failed to pull model '%s'", model_name)
                return False

            response = self._request_json("/api/pull", method="POST", json_data=payload, timeout=float(max_wait))
            if response is not None:
                self.logger.info(" Model '%s' pulled successfully", model_name)
                return True
            self.logger.error(" Failed to pull model '%s'", model_name)
            return False
        except Exception as exc:  # noqa: BLE001
            self.logger.error(" Error pulling model '%s': %s", model_name, exc)
            return False

    def ensure_model_loaded(self, model_name: str, auto_pull: Optional[bool] = None, max_wait: int = 600) -> bool:
        self.logger.info("Ensuring model '%s' is available...", model_name)

        if not self.check_connection():
            self.logger.error(" Ollama server is not reachable")
            return False
        if self.model_exists(model_name):
            return True

        should_pull = auto_pull if auto_pull is not None else self.auto_pull
        if not should_pull:
            self.logger.error(" Model '%s' not available", model_name)
            self.logger.info("   To auto-pull, use: ensure_model_loaded('%s', auto_pull=True)", model_name)
            self.logger.info("   Or set environment: OLLAMA_AUTO_PULL=true")
            return False

        self.logger.info("Attempting to pull model '%s'...", model_name)
        return self.pull_model(model_name, stream=True, max_wait=max_wait)

    def show_model_info(self, model_name: str) -> Optional[Dict[str, Any]]:
        try:
            response = self._request_json("/api/show", method="POST", json_data={"name": model_name})
            if response is None:
                self.logger.warning("Could not fetch info for model '%s'", model_name)
                return None
            self.logger.info("Model '%s' info:", model_name)
            self.logger.info("  - Format: %s", response.get("details", {}).get("format", "N/A"))
            self.logger.info("  - Family: %s", response.get("details", {}).get("family", "N/A"))
            self.logger.info("  - Parameters: %s", response.get("details", {}).get("parameters", "N/A"))
            return response
        except Exception as exc:  # noqa: BLE001
            self.logger.error("Error getting model info: %s", exc)
            return None

    def test_model_inference(self, model_name: str, test_prompt: str = "Say 'OK'", timeout: int = 60) -> bool:
        try:
            self.logger.info("Testing inference with '%s'...", model_name)
            request = LLMRequest(
                model=model_name,
                messages=[Message(role="user", content=test_prompt)],
                think=False,
                stream=False,
            )
            response = run_coro_sync(self._adapter(model_name=model_name, timeout=float(timeout)).invoke(request))
            answer = str(response.content or "").strip()
            if answer:
                self.logger.info(" Inference successful: %s...", answer[:50])
                return True
            self.logger.error(" Inference failed - no response")
            return False
        except Exception as exc:  # noqa: BLE001
            self.logger.error(" Inference test failed: %s", exc)
            return False
