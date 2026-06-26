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

"""LLM provider management backed by cloud_dog_llm."""

from typing import Any, Dict, Optional

from cloud_dog_logging import AppLogger, get_logger
from .cloud_dog_llm_compat import create_sync_invoke_adapter, config_get, normalize_provider


class LLMManager:
    """Manages package-backed LLM providers and exposes a legacy `.llm.invoke(...)` surface."""
    
    SUPPORTED_PROVIDERS = [
        'openai', 'openrouter', 'anthropic', 'azure', 'google', 'bedrock', 'ollama'
    ]
    
    def __init__(self, config: Dict[str, Any], logger: Optional[AppLogger] = None):
        """
        Initialize LLM manager
        
        Args:
            config: Configuration object or LLM configuration dictionary
            logger: Logger instance
        """
        self.config = config
        self.logger = logger or get_logger(__name__)
        self.llm = None
        self.client = None
        
        provider = config_get(config, "llm.provider", config_get(config, "provider", "ollama"))
        base_url = config_get(config, "llm.base_url")
        self.provider = normalize_provider(provider, str(base_url or ""))
    
    def connect(self) -> bool:
        """
        Initialize LLM connection
        
        Returns:
            True if connection successful, False otherwise
        """
        try:
            self.logger.info("Initializing cloud_dog_llm provider: %s", self.provider)

            self.llm = create_sync_invoke_adapter(self.config)
            self.client = getattr(self.llm, "_client", None)

            if not self.validate_connection():
                return False

            self.logger.info("Successfully initialized %s LLM via cloud_dog_llm", self.provider)
            return True

        except Exception as e:
            self.logger.error(f"Failed to initialize LLM: {e}")
            return False
    
    def _get_config(self, key: str, default: Any = None) -> Any:
        """
        Get configuration value, handling both ConfigManager and dict
        
        Args:
            key: Configuration key (without llm. prefix)
            default: Default value if not found
        
        Returns:
            Configuration value
        """
        return config_get(self.config, f"llm.{key}", config_get(self.config, key, default))
    
    def validate_connection(self) -> bool:
        """
        Validate LLM connection with a simple test.

        IMPORTANT: This method may run in a background startup thread. Signal-based
        alarms only work on the main thread, so we use a thread-join timeout for
        non-main-thread callers to avoid hanging startup indefinitely.

        Returns:
            True if connection is valid, False otherwise.
        """
        if not self.llm:
            return False

        try:
            import signal
            import threading

            startup_timeout = int(self._get_config('startup_timeout', 60))
            self.logger.debug(f"Testing LLM connection (timeout: {startup_timeout}s)...")

            def _invoke_once() -> None:
                response = self.llm.invoke("Say 'OK' if you can hear me.")
                # Defensive logging: some providers return non-standard response objects.
                content = getattr(response, "content", str(response))
                self.logger.debug(f"LLM test response: {str(content)[:50]}")

            is_main_thread = threading.current_thread() == threading.main_thread()
            if is_main_thread:
                # Preserve existing signal timeout behavior for main-thread calls.
                def timeout_handler(signum, frame):
                    raise TimeoutError(f"LLM connection validation timed out after {startup_timeout}s")

                old_handler = signal.signal(signal.SIGALRM, timeout_handler)
                signal.alarm(startup_timeout)
                try:
                    _invoke_once()
                    return True
                finally:
                    signal.alarm(0)
                    signal.signal(signal.SIGALRM, old_handler)

            # Background-thread path: enforce timeout with a daemon worker thread.
            invoke_error = {"exc": None}

            def _worker():
                try:
                    _invoke_once()
                except Exception as exc:  # noqa: BLE001
                    invoke_error["exc"] = exc

            t = threading.Thread(target=_worker, name="llm-connection-check", daemon=True)
            t.start()
            t.join(startup_timeout)

            if t.is_alive():
                raise TimeoutError(
                    f"LLM connection validation timed out after {startup_timeout}s (background thread)"
                )
            if invoke_error["exc"] is not None:
                raise invoke_error["exc"]
            return True

        except Exception as e:
            self.logger.warning(f"LLM connection validation warning (continuing anyway): {e}")
            # Do not hard-fail startup solely on this probe; runtime calls still enforce
            # strict per-request timeouts/retries in LLMService.
            return True

    def initialize(self) -> bool:
        """Legacy alias used by older enhancement paths."""
        return self.connect()

    def get_llm(self) -> Optional[Any]:
        """Get the LLM instance"""
        return self.llm
    
    def get_provider(self) -> str:
        """Get the provider name"""
        return self.provider
