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

"""Configuration module for SQL Agent MCP Server."""

from __future__ import annotations

from importlib import import_module


def load(env_file=None, config_file=None):
    """Load configuration through the cloud_dog_config-backed adapter."""
    module = import_module(".config_manager", __name__)
    return module.get_config(config_file=config_file, env_file=env_file, reload=True)


def get_config(config_file=None, env_file=None, reload=False):
    """Return the shared cloud_dog_config-backed config adapter."""
    module = import_module(".config_manager", __name__)
    return module.get_config(config_file=config_file, env_file=env_file, reload=reload)


__all__ = ["ConfigManager", "ProfileManager", "load", "get_config", "parse_command_line_args"]

_EXPORT_MODULES = {
    "ConfigManager": ".config_manager",
    "ProfileManager": ".profile_manager",
    "parse_command_line_args": ".config_manager",
}


def __getattr__(name: str):
    module_name = _EXPORT_MODULES.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = import_module(module_name, __name__)
    value = getattr(module, name)
    globals()[name] = value
    return value
