# Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
# SPDX-License-Identifier: Apache-2.0

"""Shared IDAM audit emitter for sql-agent auth operations.

Provides a singleton AuditEmitter that writes to the configured audit log
path. All auth management operations (user/group/apikey CRUD, login events)
should call ``emit_idam_event()`` to produce PS-70 UM7 compliant audit
entries.

Related: W28A-698c, PS-70 UM7
"""

from __future__ import annotations

from cloud_dog_idam.audit.emitter import AuditEmitter
from cloud_dog_idam.audit.models import AuditEvent
from cloud_dog_logging import get_logger  # type: ignore[import-untyped]

_logger = get_logger("sql_agent.idam_audit")

# Module-level emitter — initialised lazily via init_audit_emitter().
_emitter: AuditEmitter | None = None


def init_audit_emitter(log_path: str | None = None) -> AuditEmitter:
    """Initialise the module-level IDAM audit emitter.

    Call once during server startup. If *log_path* is None, events are
    kept in memory only.
    """
    global _emitter
    _emitter = AuditEmitter(log_path=log_path, also_log_to_memory=True)
    return _emitter


def get_audit_emitter() -> AuditEmitter | None:
    """Return the current emitter, or None if not yet initialised."""
    return _emitter


def emit_idam_event(
    *,
    action: str,
    target: str,
    outcome: str = "success",
    actor_id: str = "system",
    correlation_id: str = "",
    details: dict | None = None,
) -> None:
    """Emit a structured IDAM audit event.

    Safe to call even if the emitter is not initialised — the event is
    logged via the platform logger as a fallback.
    """
    event = AuditEvent(
        actor_id=actor_id,
        action=action,
        target=target,
        outcome=outcome,
        correlation_id=correlation_id,
        details=details or {},
    )
    if _emitter is not None:
        _emitter.emit(event)
    _logger.info(f"idam.audit action={action} target={target} outcome={outcome} actor={actor_id}")
