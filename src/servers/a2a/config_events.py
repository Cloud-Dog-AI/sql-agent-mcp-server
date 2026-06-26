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

"""Cross-process config CRUD event queue for the A2A server."""

from __future__ import annotations

import json
from cloud_dog_logging import get_logger
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from src.utils.platform_storage import append_text, resolve_path

logger = get_logger(__name__)


def _event_path(config) -> str:
    raw = config.get("a2a_server.config_event_file")
    if raw is None or str(raw).strip() == "":
        raise RuntimeError("a2a_server.config_event_file is not configured")
    return resolve_path(str(raw))


def publish_config_change_event(
    config,
    *,
    action: str,
    resource_type: str,
    resource_id: Any,
    actor: Optional[str],
    details: Optional[Dict[str, Any]] = None,
) -> bool:
    """Append a config CRUD event for the A2A server to broadcast."""
    payload = {
        "type": "config_change",
        "topic": "config_changes",
        "action": str(action),
        "resource_type": str(resource_type),
        "resource_id": resource_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "actor": str(actor or "system"),
        "details": details or {},
    }
    try:
        path = _event_path(config)
        append_text(path, json.dumps(payload, ensure_ascii=True) + "\n")
        return True
    except Exception as exc:
        logger.warning(
            "Failed to persist config event action=%s resource_type=%s resource_id=%s: %s",
            action,
            resource_type,
            resource_id,
            exc,
        )
        return False
