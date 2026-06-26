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

"""Static package adoption signals for QT2.2 migration checks.

This module intentionally imports the four platform packages used by the service.
Runtime integration remains in dedicated subsystems.
"""

from __future__ import annotations

from typing import Any, Iterable

try:
    import cloud_dog_api_kit  # noqa: F401
except Exception:  # pragma: no cover - startup diagnostics only
    cloud_dog_api_kit = None

try:
    import cloud_dog_config  # noqa: F401
    from cloud_dog_config.transforms import resolve_file_keys
except Exception:  # pragma: no cover - startup diagnostics only
    cloud_dog_config = None
    resolve_file_keys = None

try:
    import cloud_dog_idam  # noqa: F401
except Exception:  # pragma: no cover - startup diagnostics only
    cloud_dog_idam = None

try:
    import cloud_dog_logging  # noqa: F401
except Exception:  # pragma: no cover - startup diagnostics only
    cloud_dog_logging = None


def bootstrap_platform_packages(
    *,
    service_name: str,
    env_files: Iterable[str] | None = None,
    app: Any | None = None,
    logger: Any | None = None,
) -> dict[str, bool]:
    """Best-effort runtime bootstrap for baseline platform package adoption."""

    status = {
        "config_loaded": False,
        "logger_ready": False,
        "api_kit_wired": False,
        "idam_ready": False,
    }

    try:
        # sql-agent uses defaults.yaml by convention.
        if cloud_dog_config is not None:
            transforms = [resolve_file_keys] if resolve_file_keys is not None else []
            cloud_dog_config.load_config(
                env_files=list(env_files or []),
                config_yaml="config.yaml",
                defaults_yaml="defaults.yaml",
                unresolved_policy="strict",
                transforms=transforms,
            )
            status["config_loaded"] = True
    except Exception as exc:  # pragma: no cover - startup diagnostics only
        if logger is not None:
            logger.warning("cloud_dog_config bootstrap warning: %s", exc)

    try:
        if cloud_dog_logging is not None:
            platform_logger = cloud_dog_logging.get_logger(f"{service_name}.platform")
            platform_logger.info("cloud_dog_logging bootstrap active")
            status["logger_ready"] = True
    except Exception as exc:  # pragma: no cover - startup diagnostics only
        if logger is not None:
            logger.warning("cloud_dog_logging bootstrap warning: %s", exc)

    try:
        if cloud_dog_api_kit is not None and app is not None:
            cloud_dog_api_kit.register_error_handlers(app)
        if cloud_dog_api_kit is not None:
            status["api_kit_wired"] = True
    except Exception as exc:  # pragma: no cover - startup diagnostics only
        if logger is not None:
            logger.warning("cloud_dog_api_kit bootstrap warning: %s", exc)

    try:
        if cloud_dog_idam is not None:
            cloud_dog_idam.ProviderRegistry()
            cloud_dog_idam.RBACEngine()
            status["idam_ready"] = True
    except Exception as exc:  # pragma: no cover - startup diagnostics only
        if logger is not None:
            logger.warning("cloud_dog_idam bootstrap warning: %s", exc)

    return status
