#!/usr/bin/env python3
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

"""Audit logging helpers backed by cloud_dog_logging."""

from __future__ import annotations

from typing import Any

from cloud_dog_logging import Actor, AuditLogger, get_audit_logger, get_logger


class _CompatAuditLogger:
    """Compatibility wrapper exposing flush() for tests."""

    def __init__(self, audit_logger: AuditLogger, py_logger: Any) -> None:
        self._audit_logger = audit_logger
        self._py_logger = py_logger

    def __getattr__(self, name: str):
        return getattr(self._audit_logger, name)

    def _handler_iter(self):
        stdlib_logger = getattr(self._py_logger, "underlying_logger", None) or getattr(self._py_logger, "_logger", None) or self._py_logger
        if not hasattr(stdlib_logger, "handlers"):
            return []
        return list(stdlib_logger.handlers)

    def flush(self) -> None:
        try:
            self._audit_logger.flush()
        except Exception:
            pass
        for handler in self._handler_iter():
            try:
                handler.flush()
            except Exception:
                continue


def create_audit_logger(config, logger=None) -> _CompatAuditLogger | None:
    """Return the package-configured audit logger."""
    try:
        enabled = bool(config.get("log.audit_enabled", True))
    except Exception:
        enabled = True
    if not enabled:
        return None

    try:
        audit_logger = get_audit_logger()
        py_logger = logger or get_logger("sql_agent.audit")
        return _CompatAuditLogger(audit_logger, py_logger)
    except Exception as exc:
        if logger:
            logger.warning(f"Audit logger disabled: {exc}")
        return None


def _request_attr(request: Any, name: str, default: Any = None) -> Any:
    state = getattr(request, "state", object())
    return getattr(state, name, default)


def _request_roles(request: Any) -> list[str]:
    roles: list[str] = []

    state_roles = _request_attr(request, "roles", None)
    if isinstance(state_roles, (list, tuple, set)):
        roles.extend(str(role) for role in state_roles if role)

    user = _request_attr(request, "user", None)
    groups = getattr(user, "groups", None)
    if isinstance(groups, (list, tuple, set)):
        for group in groups:
            group_name = getattr(group, "name", None) or str(group or "").strip()
            if group_name:
                roles.append(str(group_name))

    if bool(getattr(user, "is_system_admin", False)):
        roles.append("system_admin")

    api_key = _request_attr(request, "api_key", None)
    key_groups = getattr(api_key, "groups", None)
    if isinstance(key_groups, (list, tuple, set)):
        for group in key_groups:
            group_name = getattr(group, "name", None) or str(group or "").strip()
            if group_name:
                roles.append(str(group_name))

    deduped: list[str] = []
    seen: set[str] = set()
    for role in roles:
        if role not in seen:
            seen.add(role)
            deduped.append(role)
    return deduped


def actor_from_request(request) -> Actor:
    """Build a platform audit Actor from FastAPI request state."""
    roles = _request_roles(request)
    client = getattr(request, "client", None)
    client_ip = getattr(client, "host", None) or "unknown"
    headers = getattr(request, "headers", {})
    user_agent = headers.get("user-agent") if hasattr(headers, "get") else None

    user = _request_attr(request, "user", None)
    if user is not None:
        if isinstance(user, str):
            actor_id = str(user or "user")
            if actor_id.lower() == "system":
                return Actor(
                    type="system",
                    id=actor_id,
                    roles=roles or ["system_admin"],
                    ip=client_ip,
                    user_agent=user_agent,
                )
            return Actor(type="user", id=actor_id, roles=roles or None, ip=client_ip, user_agent=user_agent)
        user_id = getattr(user, "id", None)
        username = getattr(user, "username", None)
        actor_id = str(username or user_id or "user")
        return Actor(type="user", id=actor_id, roles=roles or None, ip=client_ip, user_agent=user_agent)

    api_key = _request_attr(request, "api_key", None)
    if api_key is not None:
        api_key_id = getattr(api_key, "id", None)
        key_prefix = getattr(api_key, "key_prefix", None)
        actor_id = str(api_key_id or key_prefix or "service")
        return Actor(type="service", id=actor_id, roles=roles or None, ip=client_ip, user_agent=user_agent)

    return Actor(type="system", id="system", roles=roles or ["system_admin"], ip=client_ip, user_agent=user_agent)


def status_to_outcome(status_code: int) -> str:
    if 200 <= int(status_code) < 400:
        return "success"
    if int(status_code) in (401, 403):
        return "denied"
    return "error"


def compact_details(details: dict[str, Any] | None) -> dict[str, Any]:
    """Drop None values from audit detail payloads."""
    if not details:
        return {}
    return {k: v for k, v in details.items() if v is not None}
