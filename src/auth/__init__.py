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

"""Authentication and Authorization Module."""

from __future__ import annotations

from importlib import import_module

__all__ = [
    "ServiceDatabase",
    "UserDB",
    "User",
    "Group",
    "APIKey",
    "UserManager",
    "GroupManager",
    "APIKeyManager",
    "PasswordManager",
    "ConfigLoader",
    "bootstrap_idam_credentials",
    "Permission",
    "require_permission",
    "get_user_permissions",
]

_EXPORT_MODULES = {
    "APIKey": ".api_key",
    "APIKeyManager": ".api_key_manager",
    "ConfigLoader": ".config_loader",
    "Group": ".group",
    "GroupManager": ".group_manager",
    "PasswordManager": ".password_manager",
    "Permission": ".permissions",
    "User": ".user",
    "ServiceDatabase": ".user_db",
    "UserDB": ".user_db",
    "UserManager": ".user_manager",
    "bootstrap_idam_credentials": ".idam_bootstrap",
    "get_user_permissions": ".permissions",
    "require_permission": ".permissions",
}


def __getattr__(name: str):
    module_name = _EXPORT_MODULES.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = import_module(module_name, __name__)
    value = getattr(module, name)
    globals()[name] = value
    return value
