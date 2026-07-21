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
**************************************************
License: Apache 2.0
Ownership: Cloud Dog
Description: Unified LLM service for all LLM interactions. Provides consistent interface,
timeout handling, query logging, and provider abstraction for Ollama and OpenAI.

Related Requirements: FR1.1, FR1.2, NF1.1, NF1.2
Related Tasks: T1, T2
Related Architecture: CC2.1, CP3.1
Related Tests: UT2.3, ST2.3, IT2.3

Recent Changes (max 10):
- Initial creation: Unified LLM service with Ollama support

**************************************************
"""

import json
import re
import time
from datetime import datetime
from typing import Any, Dict, Iterator, Optional, Union

from cloud_dog_logging import AppLogger, get_logger
from cloud_dog_llm.domain.errors import (
    AuthError as CloudDogAuthError,
    InvalidRequestError as CloudDogInvalidRequestError,
    LLMError as CloudDogLLMError,
    ProviderUnavailableError as CloudDogProviderUnavailableError,
    RateLimitError as CloudDogRateLimitError,
    TimeoutError as CloudDogTimeoutError,
)
from cloud_dog_llm.domain.models import LLMRequest, Message, ResponseFormat, SessionContext

from src.config.config_manager import ConfigManager
from src.llm.cloud_dog_llm_compat import create_runtime_client, iter_async_iterable_sync, run_coro_sync
from src.llm.ollama_manager import OllamaManager
from src.utils.platform_storage import ensure_dir, resolve_path, write_json


class LLMServiceError(Exception):
    """Base exception for LLM service errors"""

    pass


class LLMTimeoutError(LLMServiceError):
    """Raised when LLM call times out"""

    pass


class LLMConnectionError(LLMServiceError):
    """Raised when connection to LLM fails"""

    pass


class LLMService:
    """
    Unified LLM service for all LLM interactions

    Features:
    - Provider abstraction (Ollama, OpenAI)
    - Consistent timeout handling (connect + read timeouts)
    - Query logging to query_responses/ folder
    - Configuration-driven (no hardcoded values)
    - Streaming support

    Usage:
        service = LLMService(config)
        response = service.call_llm(
            prompt="What is 2+2?",
            system_prompt="You are a helpful assistant",
            timeout=60
        )
    """

    def __init__(self, config: Union[ConfigManager, Dict[str, Any]], logger: Optional[AppLogger] = None):
        """
        Initialize LLM service

        Args:
            config: Configuration manager or dict
            logger: Logger instance
        """
        self.config = config
        self.logger = logger or get_logger(__name__)

        # Get configuration
        self.provider = self._get_config("llm.provider", "ollama").lower()
        self.model = self._get_config("llm.model")
        self.base_url = self._get_config("llm.base_url")
        self.api_key = self._get_config("llm.key")
        self.temperature = float(self._get_config("llm.temperature", 0.0))
        self.top_p = self._coerce_float(self._get_config("llm.top_p"))
        self.top_k = self._coerce_int(self._get_config("llm.top_k"))
        self.repeat_penalty = self._coerce_float(self._get_config("llm.repeat_penalty"))
        self.mirostat = self._coerce_int(self._get_config("llm.mirostat"))
        self.mirostat_tau = self._coerce_float(self._get_config("llm.mirostat_tau"))
        self.mirostat_eta = self._coerce_float(self._get_config("llm.mirostat_eta"))
        self.seed = self._coerce_int(self._get_config("llm.seed"))
        self.format = self._get_config("llm.format")
        self.think = self._parse_optional_bool(self._get_config("llm.think"))
        self.think_budget = self._coerce_int(self._get_config("llm.think_budget"))
        raw_context_window = self._get_config("llm.context_window", None)
        if raw_context_window is None:
            raw_context_window = self._get_config("llm.num_ctx", 32768)
        self.context_window = int(raw_context_window)
        raw_max_tokens = self._get_config("llm.max_tokens", None)
        if raw_max_tokens is None:
            raw_max_tokens = self._get_config("llm.num_predict", 32768)
        self.max_tokens = int(raw_max_tokens)
        self.ignore_tls = bool(self._get_config("llm.ignore_tls", False))
        self.retry_count = int(self._get_config("llm.retry_count", 3))
        self.retry_delay = float(self._get_config("llm.retry_delay", 2))
        self.stop = self._parse_stop(self._get_config("llm.stop"))

        # If TLS verification is explicitly disabled (self-signed/local certs), suppress noisy warnings.
        if self.ignore_tls:
            try:
                import urllib3

                urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
            except Exception:
                pass

        # Query responses folder
        self.query_responses_folder = self._get_config("cache.query_responses_folder", "query_responses")
        self.query_responses_folder = ensure_dir(str(self.query_responses_folder))

        # Validate configuration
        if not self.model:
            raise ValueError("LLM model not configured - must set CLOUD_DOG__LLM__MODEL or llm.model in config")
        if not self.base_url:
            raise ValueError(
                "LLM base_url not configured - must set CLOUD_DOG__LLM__BASE_URL or llm.base_url in config"
            )

        # Initialize Ollama manager for model loading (Ollama only)
        self.ollama_manager = None
        if self.provider == "ollama":
            try:
                self.ollama_manager = OllamaManager(
                    base_url=self.base_url,
                    api_key=self.api_key,
                    logger=self.logger,
                    verify_ssl=not bool(self.ignore_tls),
                )
                self.logger.info(f"OllamaManager initialized for {self.base_url}")
            except Exception as e:
                self.logger.warning(f"Failed to initialize OllamaManager: {e}")

        # Cache successful Ollama model availability checks by model name.
        self._loaded_models: set[str] = set()
        self._model_load_attempted = False
        self._model_loaded = False

    def _ensure_model_loaded(self, model_name: Optional[str] = None) -> bool:
        """
        Ensure the model is loaded in Ollama before making calls

        Returns:
            True if model is loaded, False otherwise
        """
        # Only for Ollama provider
        if self.provider != "ollama":
            return True

        effective_model = str(model_name or self.model or "").strip()
        if not effective_model:
            self.logger.warning("No Ollama model configured - skipping model load check")
            return True

        if bool(getattr(self, "_model_loaded", False)) and effective_model == str(self.model or "").strip():
            return True

        if effective_model in self._loaded_models:
            self._model_load_attempted = True
            self._model_loaded = True
            return True

        # Check if OllamaManager is initialized
        if not self.ollama_manager:
            self.logger.warning("OllamaManager not initialized - skipping model load check")
            return True

        try:
            self._model_load_attempted = True
            self.logger.info(f"Ensuring model '{effective_model}' is loaded in Ollama...")
            model_loaded = self.ollama_manager.ensure_model_loaded(
                model_name=effective_model,
                auto_pull=False,  # Don't auto-pull, just check
                max_wait=60,
            )

            if model_loaded:
                self._loaded_models.add(effective_model)
                self._model_loaded = True
                self.logger.info(f" Model '{effective_model}' is ready")
            else:
                self._model_loaded = False
                self.logger.error(f" Model '{effective_model}' is not available")

            return model_loaded

        except Exception as e:
            self._model_load_attempted = True
            self._model_loaded = False
            self.logger.error(f"Error checking model availability: {e}")
            return False

    def _get_config(self, key: str, default: Any = None) -> Any:
        """
        Get configuration value through the platform configuration loader.

        Precedence:
        1) ConfigManager / platform config
        2) Explicit dict values
        3) Provided default
        """
        # 1) Explicit config object values
        if hasattr(self.config, "get"):
            value = self.config.get(key)
            if value is not None:
                return value

        # 2) Explicit dict values
        if isinstance(self.config, dict):
            keys = key.split(".")
            value = self.config
            for k in keys:
                if isinstance(value, dict) and k in value:
                    value = value[k]
                else:
                    value = None
                    break
            if value is not None:
                return value

        return default

    def _parse_stop(self, raw: Any) -> Optional[list]:
        if raw is None:
            return None
        if isinstance(raw, list):
            return [str(x) for x in raw if str(x).strip()]
        if isinstance(raw, str):
            text = raw.strip()
            if not text:
                return None
            try:
                parsed = json.loads(text)
                if isinstance(parsed, list):
                    return [str(x) for x in parsed if str(x).strip()]
            except Exception:
                pass
            return [text]
        return None

    def _coerce_float(self, value: Any) -> Optional[float]:
        if value is None:
            return None
        try:
            return float(value)
        except Exception:
            return None

    def _coerce_int(self, value: Any) -> Optional[int]:
        if value is None:
            return None
        try:
            return int(value)
        except Exception:
            return None

    def _parse_optional_bool(self, raw: Any) -> Optional[bool]:
        if raw is None:
            return None
        if isinstance(raw, bool):
            return raw
        text = str(raw).strip().lower()
        if text in ("true", "1", "yes", "on"):
            return True
        if text in ("false", "0", "no", "off"):
            return False
        return None

    def call_llm(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        timeout: int = 360,
        connect_timeout: int = 10,
        temperature: Optional[float] = None,
        stream: bool = False,
        model: Optional[str] = None,
        provider: Optional[str] = None,
        **kwargs,
    ) -> Union[str, Iterator[str]]:
        """
        Call LLM with unified interface

        Args:
            prompt: User prompt
            system_prompt: System prompt (optional)
            timeout: Read timeout in seconds (default: 360)
            connect_timeout: Connection timeout in seconds (default: 10)
            temperature: Temperature override (uses config default if not provided)
            stream: Whether to stream response
            model: Model override (uses config default if not provided)
            provider: Provider override (uses config default if not provided)
            **kwargs: Additional provider-specific parameters

        Returns:
            Response text (str) or iterator of response chunks (if stream=True)

        Raises:
            LLMTimeoutError: If call times out
            LLMConnectionError: If connection fails
            LLMServiceError: For other LLM errors
        """
        provider = provider or self.provider
        model = model or self.model
        temperature = temperature if temperature is not None else self.temperature

        # CRITICAL: Ensure Ollama model availability using the effective model,
        # including any per-call override.
        if provider == "ollama" and model == self.model:
            if not self._ensure_model_loaded(model_name=model):
                raise LLMConnectionError(f"Model '{model}' is not available in Ollama")

        max_attempts = max(1, int(self.retry_count or 1))
        last_error: Optional[Exception] = None

        for attempt in range(1, max_attempts + 1):
            start_time = time.time()
            request_id = self._generate_request_id()
            self.logger.debug(
                "[%s] Calling LLM: provider=%s, model=%s, timeout=%ss (attempt %s/%s)",
                request_id,
                provider,
                model,
                timeout,
                attempt,
                max_attempts,
            )

            try:
                response = self._call_via_cloud_dog_llm(
                    prompt=prompt,
                    system_prompt=system_prompt,
                    timeout=timeout,
                    connect_timeout=connect_timeout,
                    temperature=temperature,
                    stream=stream,
                    model=model,
                    provider=provider,
                    request_id=request_id,
                    **kwargs,
                )

                # Treat empty non-stream responses as errors (Ollama occasionally returns 200 with empty 'response').
                if not stream and isinstance(response, str) and not response.strip():
                    raise LLMServiceError("Empty response from LLM")

                duration = time.time() - start_time
                if not stream:
                    self._log_query(request_id, provider, model, prompt, system_prompt, response, duration, kwargs)
                    self.logger.debug("[%s] LLM call completed in %.2fs", request_id, duration)
                else:
                    self.logger.debug("[%s] LLM streaming started", request_id)

                return response

            except Exception as e:
                duration = time.time() - start_time
                last_error = e
                self._log_query(
                    request_id, provider, model, prompt, system_prompt, None, duration, kwargs, error=str(e)
                )
                self.logger.error(f"[{request_id}] LLM call failed after {duration:.2f}s: {e}")

                if attempt >= max_attempts:
                    raise

                # Retry after delay
                try:
                    time.sleep(float(self.retry_delay or 0))
                except Exception:
                    pass

        # Unreachable, but keep type-checkers happy.
        raise last_error or LLMServiceError("LLM call failed")

    @staticmethod
    def _normalize_structured_schema(schema: Dict[str, Any]) -> tuple[Dict[str, Any], bool]:
        """Normalise a structured-output JSON schema and report whether it constrains the shape.

        A schema with no declared ``properties`` and no ``required`` is an UNCONSTRAINED object.
        cloud_dog_llm's ``StructuredSchema`` derives ``allow_extra_keys`` from ``additionalProperties``
        (default False) and validates the payload against the (here empty) allowed-key set, so a bare
        ``{"type": "object"}`` under strict validation rejects EVERY key the model returns
        ("Unexpected keys: ..."). Since f52754f enabled strict structured validation this broke all
        ``format=json`` calls that ship no explicit ``json_schema`` (e.g. the field-analysis prompt),
        killing the NL query path. For unconstrained schemas we mark ``additionalProperties: True`` so
        extra keys validate; constrained schemas (real structured-SQL callers, which declare properties)
        are returned unchanged and keep strict enforcement. Returns ``(schema, constrained)``.
        """
        schema = dict(schema)
        constrained = bool(schema.get("properties")) or bool(schema.get("required"))
        if not constrained and "additionalProperties" not in schema:
            schema["additionalProperties"] = True
        return schema, constrained

    def _build_request_params(
        self, provider: str, temperature: float, kwargs: Dict[str, Any]
    ) -> tuple[dict[str, Any], Optional[int]]:
        params: Dict[str, Any] = {}
        requested_max_tokens = kwargs.get("max_tokens")
        if requested_max_tokens is None:
            requested_max_tokens = kwargs.get("num_predict")
        if requested_max_tokens is None:
            requested_max_tokens = self.max_tokens

        if temperature is not None:
            params["temperature"] = temperature
        if self.top_p is not None:
            params["top_p"] = self.top_p
        if self.top_k is not None:
            params["top_k"] = self.top_k
        if self.repeat_penalty is not None:
            params["repeat_penalty"] = self.repeat_penalty
        if self.mirostat is not None:
            params["mirostat"] = self.mirostat
        if self.mirostat_tau is not None:
            params["mirostat_tau"] = self.mirostat_tau
        if self.mirostat_eta is not None:
            params["mirostat_eta"] = self.mirostat_eta
        if self.seed is not None:
            params["seed"] = self.seed

        if provider == "ollama":
            params["num_ctx"] = int(kwargs.get("num_ctx", self.context_window))
            params["num_predict"] = int(kwargs.get("num_predict", requested_max_tokens))

        stop_sequences = None
        if "stop" in kwargs:
            stop_sequences = self._parse_stop(kwargs.get("stop"))
        if stop_sequences is None:
            stop_sequences = self.stop
        if stop_sequences:
            params["stop"] = stop_sequences

        typed_or_promoted = {
            "defer_structured_validation",
            "format",
            "json_schema",
            "response_format_name",
            "response_format_strict",
            "think",
            "think_budget",
            "include_reasoning",
            "tools",
            "tool_choice",
            "max_tokens",
            "num_predict",
            "num_ctx",
        }
        for key, value in kwargs.items():
            if value is None:
                continue
            if key in typed_or_promoted:
                continue
            params[key] = value

        return params, self._coerce_int(requested_max_tokens)

    def _call_via_cloud_dog_llm(
        self,
        *,
        prompt: str,
        system_prompt: Optional[str],
        timeout: int,
        connect_timeout: int,
        temperature: float,
        stream: bool,
        model: str,
        provider: str,
        request_id: str,
        **kwargs,
    ) -> Union[str, Iterator[str]]:
        if provider == "ollama" and model == self.model:
            if not self._ensure_model_loaded(model_name=model):
                raise LLMConnectionError(f"Model '{model}' is not available in Ollama")

        params, requested_max_tokens = self._build_request_params(provider, temperature, kwargs)
        think = self.think
        if "think" in kwargs:
            think = self._parse_optional_bool(kwargs.get("think"))
        think_budget = self._coerce_int(kwargs.get("think_budget", self.think_budget))
        format_value = kwargs.get("format", self.format)
        response_format = None
        if isinstance(format_value, dict):
            schema = format_value
        elif str(format_value or "").strip().lower() in {"json", "json_schema"}:
            schema = kwargs.get("json_schema") or {"type": "object"}
        else:
            schema = None
        if schema is not None:
            schema, _constrained = self._normalize_structured_schema(schema)
            response_format = ResponseFormat(
                name=str(kwargs.get("response_format_name") or "sql_agent_response"),
                json_schema=schema,
                strict=bool(kwargs.get("response_format_strict", True)) and _constrained,
            )
        client, provider_id, resolved_model = create_runtime_client(
            self.config,
            provider_override=provider,
            model_override=model,
            timeout_seconds=float(timeout),
            connect_timeout=float(connect_timeout),
            # W28C-1722 regression fix: the sanctioned shared provider runtime
            # ALWAYS uses proper TLS (it rejects ignore_tls by design, f52754f).
            # Proper-TLS reachability to the internal LLM is verified (the corporate
            # CA is trusted in the runtime image), so a stale operator
            # CLOUD_DOG__LLM__IGNORE_TLS=true env must never break the sanctioned
            # path. Never bypass TLS here.
            ignore_tls=False,
        )

        messages = []
        if system_prompt:
            messages.append(Message(role="system", content=system_prompt))
        messages.append(Message(role="user", content=prompt))
        request = LLMRequest(
            messages=messages,
            provider_id=provider_id,
            model=resolved_model,
            temperature=temperature,
            max_tokens=requested_max_tokens,
            stream=stream,
            think=think,
            think_budget=think_budget,
            include_reasoning=False,
            response_format=response_format,
            tools=list(kwargs.get("tools") or []),
            tool_choice=kwargs.get("tool_choice"),
            params=params,
        )
        session = SessionContext(session_id=request_id, correlation_id=request_id)

        if stream:
            return self._stream_cloud_dog_response(
                client=client,
                request=request,
                session=session,
                request_id=request_id,
                provider=provider_id,
                model=resolved_model,
                prompt=prompt,
                system_prompt=system_prompt,
                kwargs=kwargs,
            )

        effective_timeout = max(float(timeout), float(connect_timeout)) + 5.0
        try:
            response = run_coro_sync(client.chat(request, session), timeout_seconds=effective_timeout)
            defer_structured_validation = bool(kwargs.get("defer_structured_validation", False))
            if response_format is not None and response.structured_error and not defer_structured_validation:
                raise LLMServiceError(f"Structured output validation failed: {response.structured_error}")
            text = str(response.content or "")
            if not text:
                raise LLMServiceError("Empty response from LLM")
            return text
        except TimeoutError as exc:
            raise LLMTimeoutError(str(exc)) from exc
        except CloudDogTimeoutError as exc:
            raise LLMTimeoutError(str(exc)) from exc
        except CloudDogProviderUnavailableError as exc:
            raise LLMConnectionError(str(exc)) from exc
        except (CloudDogAuthError, CloudDogInvalidRequestError, CloudDogRateLimitError, CloudDogLLMError) as exc:
            raise LLMServiceError(str(exc)) from exc

    def _stream_cloud_dog_response(
        self,
        *,
        client: Any,
        request: LLMRequest,
        session: SessionContext,
        request_id: str,
        provider: str,
        model: str,
        prompt: str,
        system_prompt: Optional[str],
        kwargs: Dict[str, Any],
    ) -> Iterator[str]:
        full_response: list[str] = []
        started = time.time()
        stream_iter = iter_async_iterable_sync(client.chat_stream(request, session))
        try:
            for event in stream_iter:
                chunk = str(getattr(event, "text", "") or "")
                if chunk:
                    full_response.append(chunk)
                    yield chunk
        except CloudDogTimeoutError as exc:
            raise LLMTimeoutError(str(exc)) from exc
        except CloudDogProviderUnavailableError as exc:
            raise LLMConnectionError(str(exc)) from exc
        except (CloudDogAuthError, CloudDogInvalidRequestError, CloudDogRateLimitError, CloudDogLLMError) as exc:
            raise LLMServiceError(str(exc)) from exc
        finally:
            self._log_query(
                request_id=request_id,
                provider=provider,
                model=model,
                prompt=prompt,
                system_prompt=system_prompt,
                response="".join(full_response),
                duration=max(0.0, time.time() - started),
                kwargs=kwargs,
                error=None,
            )

    def _generate_request_id(self) -> str:
        """Generate unique request ID"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        return f"LLM-{timestamp}"

    def _log_query(
        self,
        request_id: str,
        provider: str,
        model: str,
        prompt: str,
        system_prompt: Optional[str],
        response: Optional[str],
        duration: float,
        kwargs: Dict[str, Any],
        error: Optional[str] = None,
    ):
        """
        Log query to query_responses/ folder

        Args:
            request_id: Request ID
            provider: Provider name
            model: Model name
            prompt: User prompt
            system_prompt: System prompt
            response: Response text (None if error)
            duration: Duration in seconds
            kwargs: Additional parameters
            error: Error message (if any)
        """
        try:
            redact_unvalidated_response = bool(kwargs.get("defer_structured_validation", False))
            persisted_response = None if redact_unvalidated_response else response
            log_data = {
                "request_id": request_id,
                "timestamp": datetime.now().isoformat(),
                "provider": provider,
                "model": model,
                "request": {
                    "prompt": prompt,
                    "system_prompt": system_prompt,
                    "temperature": self.temperature,
                    "context_window": self.context_window,
                    "max_tokens": self.max_tokens,
                    "kwargs": kwargs,
                },
                "response": {
                    "text": persisted_response,
                    "length": len(response) if response else 0,
                    "redacted": redact_unvalidated_response,
                    "duration_seconds": round(duration, 2),
                },
                "error": error,
                "status": "error" if error else "success",
            }

            # Write to file
            def _safe_filename_component(value: Any, max_len: int = 120) -> str:
                s = str(value or "")
                # prevent path separators creating unintended subdirectories
                s = s.replace("/", "_").replace("\\", "_")
                # allow only safe filename chars
                s = re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("._-")
                if not s:
                    s = "unknown"
                return s[:max_len]

            safe_provider = _safe_filename_component(provider)
            safe_model = _safe_filename_component(model)
            filename = f"{request_id}_{safe_provider}_{safe_model}.json"
            filepath = resolve_path(filename, base=str(self.query_responses_folder))
            write_json(filepath, log_data)

            self.logger.debug(f"Logged query to {filepath}")

        except Exception as e:
            self.logger.warning(f"Failed to log query: {e}")


# Convenience function for simple calls
def call_llm(
    prompt: str,
    config: Union[ConfigManager, Dict[str, Any]],
    system_prompt: Optional[str] = None,
    timeout: int = 360,
    **kwargs,
) -> str:
    """
    Convenience function for simple LLM calls

    Args:
        prompt: User prompt
        config: Configuration manager or dict
        system_prompt: System prompt (optional)
        timeout: Timeout in seconds
        **kwargs: Additional parameters

    Returns:
        Response text
    """
    service = LLMService(config)
    return service.call_llm(prompt=prompt, system_prompt=system_prompt, timeout=timeout, **kwargs)
