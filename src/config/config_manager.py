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

"""Configuration management backed by ``cloud_dog_config``.

Covers: CFG-01 through CFG-13 (config loading, defaults, env overlay,
        database profiles, LLM provider config, server port config)
"""

from __future__ import annotations

import argparse
import copy
from collections.abc import Mapping
from typing import Any, Optional

from cloud_dog_config import load_config as load_platform_config
from cloud_dog_config.errors import ConfigError
from cloud_dog_config.transforms import resolve_file_keys
from src.utils.env_loader import resolve_env_files
from src.utils.logger import get_logger
from src.utils.platform_storage import exists, load_text

logger = get_logger(__name__)


# Covers: FR-34
# Covers: FR-35
# Covers: FR-36
# Covers: FR-37
# Covers: FR-38
class ConfigManager:
    """Compatibility wrapper over the platform configuration loader."""

    def __init__(self, config_file: Optional[str] = None, env_file: Optional[Any] = None):
        self.config_file = self._resolve_config_file(config_file)
        self.env_files = self._normalise_env_files(env_file)
        self.env_file = self.env_files[0] if self.env_files else None
        self.defaults_file = "defaults.yaml"
        self.prefix = "CLOUD_DOG"
        self._platform_config = None
        self._config_dict: dict[str, Any] = {}
        self._legacy_config_handle = None
        self._load_config()

    def _resolve_config_file(self, config_file: Optional[str]) -> Optional[str]:
        if config_file:
            return config_file
        for candidate in ("config.yaml", "config.yml"):
            if exists(candidate):
                return candidate
        return None

    def _env_files(self) -> list[str]:
        return resolve_env_files(self.env_files)

    def _normalise_env_files(self, env_file: Optional[Any]) -> list[str]:
        if env_file is None:
            return []
        if isinstance(env_file, (list, tuple)):
            values = [str(item).strip() for item in env_file if str(item).strip()]
        else:
            values = [part.strip() for part in str(env_file).split(",") if part.strip()]
        return values

    def _load_config(self) -> None:
        config_yaml = self.config_file or "config.yaml"
        try:
            self._platform_config = load_platform_config(
                env_files=self._env_files(),
                config_yaml=config_yaml,
                defaults_yaml=self.defaults_file,
                unresolved_policy="strict",
                transforms=[resolve_file_keys],
            )
        except ConfigError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Failed to load configuration via cloud_dog_config: {exc}") from exc

        self._config_dict = _to_plain(self._platform_config.data)

    def get(self, path: str, default: Any = None) -> Any:
        """Get configuration by dotted path, resolving prompt file indirection."""
        if "prompt" in path.lower() or "system_prompt" in path.lower():
            filename_value = self._lookup_plain(f"{path}_filename")
            if filename_value:
                if exists(str(filename_value)):
                    try:
                        return load_text(str(filename_value))
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("Failed to load prompt from %s: %s", filename_value, exc)

        value = self._lookup_plain(path, missing=_MISSING)
        return default if value is _MISSING else value

    def _lookup_plain(self, path: str, *, missing: Any = None) -> Any:
        node: Any = self._config_dict
        for part in path.split('.'):
            if not isinstance(node, dict) or part not in node:
                return missing
            node = node[part]
        return node

    def get_all(self) -> dict[str, Any]:
        return copy.deepcopy(self._config_dict)

    def __getitem__(self, key: str) -> Any:
        return self.get(key)


_MISSING = object()
_config_instance: Optional[ConfigManager] = None


def _to_plain(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _to_plain(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_to_plain(item) for item in value]
    return value

def get_config(config_file: Optional[str] = None, env_file: Optional[Any] = None, reload: bool = False) -> ConfigManager:
    """Get the global configuration instance."""
    global _config_instance
    if _config_instance is None or reload:
        if reload and _config_instance is not None:
            if config_file is None:
                config_file = _config_instance.config_file
            if env_file is None:
                env_file = _config_instance.env_files
        _config_instance = ConfigManager(config_file=config_file, env_file=env_file)
    return _config_instance


def parse_command_line_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description='SQL Agent MCP Server')
    parser.add_argument('--config', '-c', type=str, help='Path to configuration YAML file')
    parser.add_argument('--env', '-e', type=str, help='Path to environment file')
    parser.add_argument('--log-level', type=str, choices=['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'],
                       help='Override log level')

    parser.add_argument('--skip-context-review', action='store_true',
                       help='Skip context review/regeneration on startup (use existing context as-is)')
    parser.add_argument('--regenerate-context', action='store_true',
                       help='Force full context regeneration even if no changes detected')

    parser.add_argument('--skip-field-analysis', action='store_true',
                       help='[DEPRECATED] Use --skip-context-review instead')
    parser.add_argument('--background-field-analysis', action='store_true',
                       help='[DEPRECATED] Background analysis no longer supported')

    return parser.parse_args()
