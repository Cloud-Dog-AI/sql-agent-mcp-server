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

"""Compatibility layer mapping sql-agent job contracts onto cloud_dog_jobs."""

from __future__ import annotations

import json
import re
import threading
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Callable, Optional
from urllib.parse import urlparse

from cloud_dog_jobs import JobQueue, ResourcePool, ResourcePoolConfig, SQLQueueBackend, Worker
from cloud_dog_jobs.domain.enums import JobStatus as PlatformJobStatus
from cloud_dog_jobs.domain.models import Job as PlatformJob
from cloud_dog_logging import Actor, AppLogger, Target, get_logger
from sqlalchemy import delete, inspect, select, update

from cloud_dog_db import build_sync_engine
from src.database.cloud_dog_db_compat import settings_from_db_uri


_UNCHANGED = object()
_SQLITE_SCHEME = "sqlite"
_SQLITE_DRIVER_SCHEME = f"{_SQLITE_SCHEME}3"
_SQLITE_URL_PREFIX = f"{_SQLITE_SCHEME}://"
_SQLITE_FILE_URL_PREFIX = _SQLITE_URL_PREFIX + "/"
_SQLITE_DRIVER_URL_PREFIX = f"{_SQLITE_DRIVER_SCHEME}://"
_DEFAULT_PLATFORM_QUEUE_NAME = "default"
_DEFAULT_JOB_BACKOFF_SECONDS = 5
_PRIVATE_RESULT_KEYS = {
    "thinking",
    "thinking_preview",
    "reasoning",
    "reasoning_content",
    "reasoning_details",
    "chain_of_thought",
    "system_prompt",
    "system_context",
    "combined_prompt",
    "raw_provider_response",
    "raw_response",
    "agent_trace",
}
_PRIVATE_REASONING_BLOCK_RE = re.compile(
    r"<(?:think(?:ing)?|reasoning)>.*?(?:</(?:think(?:ing)?|reasoning)>|$)",
    re.DOTALL | re.IGNORECASE,
)


def sanitize_job_result(value: Any) -> Any:
    """Remove private reasoning from in-memory, persisted, and retrieved job results."""
    if isinstance(value, dict):
        return {
            key: sanitize_job_result(item)
            for key, item in value.items()
            if str(key).lower() not in _PRIVATE_RESULT_KEYS
        }
    if isinstance(value, list):
        return [sanitize_job_result(item) for item in value]
    if isinstance(value, tuple):
        return tuple(sanitize_job_result(item) for item in value)
    if isinstance(value, str):
        return _PRIVATE_REASONING_BLOCK_RE.sub("", value).strip()
    return value


def _job_status_value(name: str, default: Optional[str] = None) -> str:
    """Resolve platform enum values while tolerating package drift."""
    status = getattr(PlatformJobStatus, name, None)
    if status is not None:
        return str(status.value)
    return str(default or name.lower())


def _job_status_member(name: str, fallback_name: str) -> PlatformJobStatus:
    """Resolve enum members while falling back to a supported core state."""
    status = getattr(PlatformJobStatus, name, None)
    if status is not None:
        return status
    return getattr(PlatformJobStatus, fallback_name)


_STATUS_CREATED = _job_status_value("CREATED", "created")
_STATUS_VALIDATED = _job_status_value("VALIDATED", "validated")
_STATUS_SCHEDULED = _job_status_value("SCHEDULED", "scheduled")
_STATUS_DISPATCHED = _job_status_value("DISPATCHED", "dispatched")
_STATUS_BLOCKED = _job_status_value("BLOCKED", "blocked")
_STATUS_TTL_EXPIRED = _job_status_value("TTL_EXPIRED", "ttl_expired")
_STATUS_DEAD_LETTERED = _job_status_value("DEAD_LETTERED", "dead_lettered")
_STATUS_ARCHIVED = _job_status_value("ARCHIVED", "archived")
_PLATFORM_STATUS_ENQUEUE = _job_status_member("CREATED", "QUEUED")
_TERMINAL_NATIVE_STATUSES = {
    PlatformJobStatus.SUCCEEDED.value,
    PlatformJobStatus.FAILED.value,
    PlatformJobStatus.CANCELLED.value,
    PlatformJobStatus.TIMEOUT.value,
    _STATUS_TTL_EXPIRED,
    _STATUS_DEAD_LETTERED,
    _STATUS_ARCHIVED,
}
_TERMINAL_LEGACY_STATUSES = {"completed", "failed", "stopped", "cancelled"}


def _utcnow() -> datetime:
    """Return a timezone-aware utc timestamp."""
    return datetime.now(tz=timezone.utc)


def _normalise_db_uri(db_uri: str) -> str:
    """Normalise legacy database urls for SQLAlchemy."""
    if db_uri.startswith(_SQLITE_DRIVER_URL_PREFIX):
        return _SQLITE_FILE_URL_PREFIX + db_uri[len(_SQLITE_DRIVER_URL_PREFIX) :]
    if db_uri.startswith(_SQLITE_URL_PREFIX):
        return db_uri
    return db_uri


def _platform_queue_name() -> str:
    """Return the compat queue name expected by persisted legacy rows."""
    return _DEFAULT_PLATFORM_QUEUE_NAME


def _execution_name(execution_handle: Any, fallback: str) -> str:
    """Extract a stable worker name from a thread-like or future-like handle."""
    name = getattr(execution_handle, "name", None)
    if isinstance(name, str) and name:
        return name
    return fallback


@dataclass(frozen=True)
class _ExecutionHandle:
    """Thread-like execution handle used by the legacy runtime surface."""

    name: str
    future: Future[Any]


def _parse_dt(value: Any) -> Optional[datetime]:
    """Parse datetimes from database payloads."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _iso(value: Any) -> Optional[str]:
    """Return an iso8601 string when value is a datetime."""
    dt = _parse_dt(value)
    if dt is None:
        return None
    return dt.isoformat()


def _compact_details(details: dict[str, Any]) -> dict[str, Any]:
    """Drop None values from audit details."""
    return {key: value for key, value in details.items() if value is not None}


def _append_lifecycle(
    history: Any,
    *,
    native_status: str,
    legacy_status: str,
    message: Optional[str] = None,
    at: Optional[datetime] = None,
    details: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    """Append a lifecycle transition while keeping the history compact."""
    now = at or _utcnow()
    entries = list(history or [])
    entry = {
        "status": native_status,
        "legacy_status": legacy_status,
        "at": now.isoformat(),
        "message": message,
    }
    if details:
        entry["details"] = _compact_details(details)
    if entries:
        previous = entries[-1]
        if (
            previous.get("status") == entry["status"]
            and previous.get("legacy_status") == entry["legacy_status"]
            and previous.get("message") == entry["message"]
        ):
            entries[-1] = entry
            return entries[-64:]
    entries.append(entry)
    return entries[-64:]


def _parse_attempts_from_message(message: str) -> tuple[Optional[int], Optional[int]]:
    """Extract attempt counters from human-readable progress messages."""
    match = re.search(r"attempt\s+(\d+)\s*/\s*(\d+)", str(message or ""), flags=re.IGNORECASE)
    if not match:
        return None, None
    return int(match.group(1)), int(match.group(2))


def _infer_progress(message: str, payload: Optional[dict[str, Any]] = None, *, now: Optional[datetime] = None) -> dict[str, Any]:
    """Infer a structured progress payload from a legacy progress message."""
    current = dict((payload or {}).get("progress") or {})
    current["message"] = str(message or "")
    current["updated_at"] = _iso(now or _utcnow())

    attempt, total = _parse_attempts_from_message(message)
    if attempt is not None:
        current["attempt"] = attempt
    if total is not None:
        current["max_attempts"] = total

    lowered = str(message or "").lower()
    if "queued" in lowered and "capacity" in lowered:
        current["stage"] = "queue_wait"
    elif "schema validation failed" in lowered:
        current["stage"] = "schema_retry"
    elif "retry" in lowered:
        current["stage"] = "retry_wait"
    elif "executing sql" in lowered:
        current["stage"] = "execute_sql"
    elif "calling llm" in lowered:
        current["stage"] = "llm"
    elif "completed" in lowered:
        current["stage"] = "completed"
    elif "cancel" in lowered:
        current["stage"] = "cancelled"
    return current


def _request_actor(meta: dict[str, Any]) -> Actor:
    """Build a best-effort audit actor from job metadata."""
    auth_method = str(meta.get("request_auth_method") or "none")
    actor_id = str(
        meta.get("request_auth_identity")
        or meta.get("request_source")
        or meta.get("request_id")
        or "system"
    )
    actor_type = "system"
    if auth_method in {"api_key", "bearer_token", "basic_auth"}:
        actor_type = "service"
    elif str(meta.get("request_source") or "") == "webui":
        actor_type = "user"
    return Actor(
        type=actor_type,
        id=actor_id,
        ip=meta.get("request_ip"),
        user_agent=meta.get("request_user_agent"),
    )


class LegacyJobStatus(str, Enum):
    """Legacy sql-agent lifecycle values preserved for clients and tests."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRY = "retry"
    STOPPED = "stopped"
    CANCELLED = "cancelled"


def _native_to_legacy(native_status: str, payload: Optional[dict[str, Any]] = None) -> str:
    """Map platform lifecycle states onto the legacy API contract."""
    payload = payload or {}
    override = payload.get("legacy_status")
    if override:
        return str(override)
    mapping = {
        _STATUS_CREATED: LegacyJobStatus.PENDING.value,
        _STATUS_VALIDATED: LegacyJobStatus.PENDING.value,
        PlatformJobStatus.QUEUED.value: LegacyJobStatus.PENDING.value,
        _STATUS_SCHEDULED: LegacyJobStatus.PENDING.value,
        _STATUS_BLOCKED: LegacyJobStatus.PENDING.value,
        _STATUS_DISPATCHED: LegacyJobStatus.RUNNING.value,
        PlatformJobStatus.RUNNING.value: LegacyJobStatus.RUNNING.value,
        PlatformJobStatus.RETRY_WAIT.value: LegacyJobStatus.RETRY.value,
        PlatformJobStatus.PAUSED.value: LegacyJobStatus.STOPPED.value,
        PlatformJobStatus.TIMEOUT.value: LegacyJobStatus.FAILED.value,
        _STATUS_TTL_EXPIRED: LegacyJobStatus.FAILED.value,
        PlatformJobStatus.SUCCEEDED.value: LegacyJobStatus.COMPLETED.value,
        PlatformJobStatus.FAILED.value: LegacyJobStatus.FAILED.value,
        PlatformJobStatus.CANCELLED.value: LegacyJobStatus.CANCELLED.value,
        _STATUS_DEAD_LETTERED: LegacyJobStatus.FAILED.value,
        _STATUS_ARCHIVED: LegacyJobStatus.FAILED.value,
    }
    return mapping.get(str(native_status), LegacyJobStatus.FAILED.value)


def _legacy_to_native(legacy_status: Optional[str]) -> str:
    """Map legacy job states onto the platform lifecycle."""
    mapping = {
        LegacyJobStatus.PENDING.value: PlatformJobStatus.QUEUED.value,
        LegacyJobStatus.RUNNING.value: PlatformJobStatus.RUNNING.value,
        LegacyJobStatus.COMPLETED.value: PlatformJobStatus.SUCCEEDED.value,
        LegacyJobStatus.FAILED.value: PlatformJobStatus.FAILED.value,
        LegacyJobStatus.RETRY.value: PlatformJobStatus.RETRY_WAIT.value,
        LegacyJobStatus.STOPPED.value: PlatformJobStatus.CANCELLED.value,
        LegacyJobStatus.CANCELLED.value: PlatformJobStatus.CANCELLED.value,
    }
    return mapping.get(str(legacy_status or ""), PlatformJobStatus.FAILED.value)


def _status_from_progress_message(message: str) -> tuple[Optional[str], Optional[str]]:
    """Infer a lifecycle transition from a progress update."""
    lowered = str(message or "").lower()
    if "queued" in lowered and "capacity" in lowered:
        return _STATUS_BLOCKED, LegacyJobStatus.PENDING.value
    if "retry" in lowered:
        return PlatformJobStatus.RETRY_WAIT.value, LegacyJobStatus.RETRY.value
    return None, None


@dataclass
class SQLAgentJobState:
    """In-memory legacy state wrapper kept for active jobs."""

    job_id: str
    question: str
    status: LegacyJobStatus = LegacyJobStatus.PENDING
    native_status: str = PlatformJobStatus.QUEUED.value
    attempt: int = 1
    max_attempts: int = 3
    start_time: datetime = field(default_factory=_utcnow)
    started_at: Optional[datetime] = None
    end_time: Optional[datetime] = None
    result: Optional[dict[str, Any]] = None
    error: Optional[str] = None
    progress_message: str = "Waiting..."
    progress: dict[str, Any] = field(default_factory=dict)
    elapsed_seconds: int = 0
    guid: str = field(default_factory=lambda: str(uuid.uuid4()))
    format_preference: Optional[str] = None
    use_history: bool = False
    lock: threading.RLock = field(default_factory=threading.RLock)
    _cancel_requested: bool = field(default=False)
    request_source: Optional[str] = None
    request_ip: Optional[str] = None
    request_auth_method: Optional[str] = None
    request_auth_identity: Optional[str] = None
    request_user_agent: Optional[str] = None
    request_id: Optional[str] = None
    correlation_id: Optional[str] = None
    trace_id: Optional[str] = None
    next_run_at: Optional[datetime] = None
    last_heartbeat_at: Optional[datetime] = None
    last_error: Optional[dict[str, Any]] = None
    result_ref: Optional[str] = None
    run_timeout_ms: Optional[int] = None
    claim_timeout_ms: Optional[int] = None
    version: int = 0
    resources: dict[str, int] = field(default_factory=dict)
    lifecycle_history: list[dict[str, Any]] = field(default_factory=list)

    @property
    def created_at(self) -> datetime:
        """Return the creation timestamp."""
        return self.start_time

    def update_progress(self, message: str) -> None:
        """Update the human-readable and structured progress state."""
        with self.lock:
            self.progress_message = message
            self.last_heartbeat_at = _utcnow()
            self.progress = _infer_progress(
                message,
                {
                    "progress": self.progress,
                    "attempt": self.attempt,
                    "max_attempts": self.max_attempts,
                },
                now=self.last_heartbeat_at,
            )
            base_time = self.started_at or self.start_time
            self.elapsed_seconds = int((_utcnow() - base_time).total_seconds())

    def set_result(self, result: dict[str, Any]) -> None:
        """Mark the in-memory job as completed."""
        with self.lock:
            self.result = sanitize_job_result(result)
            self.status = LegacyJobStatus.COMPLETED
            self.native_status = PlatformJobStatus.SUCCEEDED.value
            self.end_time = _utcnow()
            self.progress_message = "Completed"
            self.progress = _infer_progress(
                "Completed",
                {"progress": self.progress, "attempt": self.attempt, "max_attempts": self.max_attempts},
                now=self.end_time,
            )

    def request_cancellation(self) -> None:
        """Flag a cancellation request."""
        with self.lock:
            self._cancel_requested = True
            self.progress_message = "Cancellation requested..."

    def is_cancelled(self) -> bool:
        """Return whether cancellation has been requested."""
        with self.lock:
            return self._cancel_requested

    def set_cancelled(
        self,
        reason: str = "Cancelled by user",
        *,
        legacy_status: LegacyJobStatus = LegacyJobStatus.CANCELLED,
    ) -> None:
        """Mark the in-memory job as cancelled or stopped."""
        with self.lock:
            self.status = legacy_status
            self.native_status = PlatformJobStatus.CANCELLED.value
            self.error = reason
            self.end_time = _utcnow()
            self.progress_message = "Cancelled"
            self.progress = _infer_progress("Cancelled", {"progress": self.progress}, now=self.end_time)

    def is_terminal(self) -> bool:
        """Return whether the job is in a terminal state."""
        with self.lock:
            return (
                self.status.value in _TERMINAL_LEGACY_STATUSES
                or str(self.native_status or "") in _TERMINAL_NATIVE_STATUSES
            )

    def to_dict(self) -> dict[str, Any]:
        """Return the legacy job payload enriched with native lifecycle metadata."""
        with self.lock:
            base_time = self.started_at or self.start_time
            if self.end_time:
                duration = (self.end_time - base_time).total_seconds()
            else:
                duration = (_utcnow() - base_time).total_seconds()

            answer = None
            sql_query = None
            input_tokens = None
            output_tokens = None
            recommendations = None
            data = None

            if self.result and isinstance(self.result, dict):
                answer = self.result.get("answer")
                sql_query = self.result.get("sql_query")
                input_tokens = self.result.get("input_tokens")
                output_tokens = self.result.get("output_tokens")
                recommendations = self.result.get("recommendations")
                data = self.result.get("data")

            return {
                "job_id": self.job_id,
                "guid": self.guid,
                "question": self.question,
                "status": self.status.value,
                "native_status": self.native_status,
                "lifecycle_status": self.native_status,
                "lifecycle_history": list(self.lifecycle_history),
                "attempt": self.attempt,
                "max_attempts": self.max_attempts,
                "start_time": self.start_time.isoformat(),
                "end_time": self.end_time.isoformat() if self.end_time else None,
                "result": self.result,
                "error": self.error,
                "last_error": self.last_error,
                "progress_message": self.progress_message,
                "progress": dict(self.progress),
                "elapsed_seconds": self.elapsed_seconds,
                "created_at": self.start_time.isoformat(),
                "started_at": self.started_at.isoformat() if self.started_at else self.start_time.isoformat(),
                "completed_at": self.end_time.isoformat() if self.end_time else None,
                "processing_time_seconds": duration,
                "answer": answer,
                "sql_query": sql_query,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "format_preference": self.format_preference,
                "recommendations": recommendations,
                "data": data,
                "request_source": self.request_source,
                "request_ip": self.request_ip,
                "request_auth_method": self.request_auth_method,
                "request_auth_identity": self.request_auth_identity,
                "request_user_agent": self.request_user_agent,
                "request_id": self.request_id,
                "correlation_id": self.correlation_id,
                "trace_id": self.trace_id,
                "next_run_at": _iso(self.next_run_at),
                "last_heartbeat_at": _iso(self.last_heartbeat_at),
                "result_ref": self.result_ref,
                "run_timeout_ms": self.run_timeout_ms,
                "claim_timeout_ms": self.claim_timeout_ms,
                "resources": dict(self.resources),
                "version": self.version,
            }


class CloudDogJobsStore:
    """Legacy-friendly persistence wrapper backed by cloud_dog_jobs SQL storage."""

    def __init__(self, db_uri: str, app_id: int = 1, max_age: str = "30d", max_records: int = 10000):
        self.db_uri = _normalise_db_uri(db_uri)
        self.app_id = app_id
        self.max_age = max_age
        self.max_records = max_records
        self.lock = threading.RLock()
        self.connection = None
        self.default_max_attempts = 3
        self.default_run_timeout_ms: Optional[int] = None
        self.default_claim_timeout_ms: Optional[int] = None
        self.default_resources: dict[str, int] = {}
        self._job_backoff_seconds = _DEFAULT_JOB_BACKOFF_SECONDS
        self.audit_logger = None

        parsed = urlparse(self.db_uri)
        self.db_type = parsed.scheme

        self._logger = get_logger(__name__)
        backup_table = self._rename_legacy_jobs_table_if_needed()
        self.backend = SQLQueueBackend(self.db_uri)
        self.queue = JobQueue(self.backend)
        self.worker = Worker(self.backend, host_id="sql-agent", worker_id=f"sql-agent-{self.app_id}")
        self._repo = self.backend._repo
        self._engine = self._repo.engine
        self._jobs = self._repo.jobs
        if backup_table:
            self._import_legacy_rows(backup_table)
        self._logger.info("cloud_dog_jobs store initialised for sql-agent: %s", self.db_uri)

    def set_runtime_defaults(
        self,
        *,
        max_attempts: int,
        run_timeout_ms: Optional[int],
        claim_timeout_ms: Optional[int],
        retry_backoff_seconds: int,
        resources: Optional[dict[str, int]] = None,
        audit_logger: Any = None,
    ) -> None:
        """Persist runtime defaults that need to be stamped onto each job record."""
        self.default_max_attempts = max(1, int(max_attempts or 1))
        self.default_run_timeout_ms = int(run_timeout_ms) if run_timeout_ms else None
        self.default_claim_timeout_ms = int(claim_timeout_ms) if claim_timeout_ms else None
        self.default_resources = {str(k): int(v) for k, v in (resources or {}).items() if int(v) > 0}
        self._job_backoff_seconds = max(1, int(retry_backoff_seconds or 1))
        self.audit_logger = audit_logger

    def _rename_legacy_jobs_table_if_needed(self) -> Optional[str]:
        """Rename the legacy jobs table when the PS-75 schema is not present."""
        engine = build_sync_engine(settings_from_db_uri(self.db_uri))
        try:
            inspector = inspect(engine)
            if not inspector.has_table("jobs"):
                return None
            columns = {column["name"] for column in inspector.get_columns("jobs")}
            required = {
                "job_id",
                "job_type",
                "queue_name",
                "payload",
                "meta",
                "status",
                "priority",
                "created_at",
                "updated_at",
            }
            if required.issubset(columns):
                return None

            backup_table = f"jobs_legacy_ps75_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            with engine.begin() as conn:
                if self.db_type in {"sqlite", "sqlite3"}:
                    conn.exec_driver_sql(f'ALTER TABLE "jobs" RENAME TO "{backup_table}"')
                elif self.db_type in {"mysql", "mysql+pymysql"}:
                    conn.exec_driver_sql(f"RENAME TABLE jobs TO {backup_table}")
                else:
                    conn.exec_driver_sql(f'ALTER TABLE "jobs" RENAME TO "{backup_table}"')
            self._logger.warning("Renamed legacy jobs table to %s for PS-75 migration", backup_table)
            return backup_table
        finally:
            engine.dispose()

    def _import_legacy_rows(self, backup_table: str) -> None:
        """Import legacy rows into the new compact platform-jobs schema."""
        with self._engine.begin() as conn:
            rows = conn.exec_driver_sql(f'SELECT * FROM "{backup_table}"').mappings().all()
            for row in rows:
                legacy_status = str(row.get("status") or LegacyJobStatus.PENDING.value)
                native_status = _legacy_to_native(legacy_status)
                created_at = _parse_dt(row.get("created_at")) or _utcnow()
                started_at = _parse_dt(row.get("started_at")) or created_at
                completed_at = _parse_dt(row.get("completed_at"))
                progress_message = row.get("progress_message") or "Waiting..."
                payload = {
                    "question": row.get("question") or "",
                    "format_preference": row.get("format_preference"),
                    "attempt": row.get("attempt") or 1,
                    "max_attempts": row.get("max_attempts") or self.default_max_attempts,
                    "system_prompt": row.get("system_prompt") or "",
                    "system_context": row.get("system_context") or "",
                    "combined_prompt": row.get("combined_prompt") or "",
                    "thinking": row.get("thinking") or "",
                    "sql_query": row.get("sql_query") or "",
                    "answer": row.get("answer") or "",
                    "result_json": row.get("result_json"),
                    "error": row.get("error") or "",
                    "progress_message": progress_message,
                    "progress": _infer_progress(progress_message, {"attempt": row.get("attempt") or 1}),
                    "input_tokens": row.get("input_tokens"),
                    "output_tokens": row.get("output_tokens"),
                    "processing_time_seconds": row.get("processing_time_seconds"),
                    "started_at": _iso(started_at),
                    "completed_at": _iso(completed_at),
                    "created_at": _iso(created_at),
                    "legacy_status": legacy_status,
                    "native_status": native_status,
                    "next_run_at": None,
                    "last_heartbeat_at": _iso(completed_at or started_at or created_at),
                    "last_error": {"message": row.get("error"), "at": _iso(completed_at or started_at or created_at)}
                    if row.get("error")
                    else None,
                    "result_ref": f"/jobs/{row.get('job_id')}/result",
                    "run_timeout_ms": self.default_run_timeout_ms,
                    "claim_timeout_ms": self.default_claim_timeout_ms,
                    "resources": dict(self.default_resources),
                    "version": 1,
                    "lifecycle_history": _append_lifecycle(
                        [],
                        native_status=native_status,
                        legacy_status=legacy_status,
                        message=progress_message,
                        at=completed_at or started_at or created_at,
                    ),
                }
                meta = {
                    "app_id": str(row.get("app_id") or self.app_id),
                    "guid": row.get("guid") or str(uuid.uuid4()),
                    "request_source": row.get("request_source"),
                    "request_ip": row.get("request_ip"),
                    "request_auth_method": row.get("request_auth_method"),
                    "request_auth_identity": row.get("request_auth_identity"),
                    "request_user_agent": row.get("request_user_agent"),
                    "request_id": None,
                    "correlation_id": None,
                    "trace_id": None,
                }
                updated_at = completed_at or started_at or created_at
                conn.execute(
                    self._jobs.insert().values(
                        job_id=row.get("job_id"),
                        job_type="sql_query",
                        queue_name=_platform_queue_name(),
                        payload=payload,
                        meta=meta,
                        status=native_status,
                        priority=0,
                        claimed_by=None,
                        created_at=created_at,
                        updated_at=updated_at,
                    )
                )

    def _parse_max_age(self) -> timedelta:
        """Parse retention settings like 30d or 12h."""
        try:
            if self.max_age.endswith("d"):
                return timedelta(days=int(self.max_age[:-1]))
            if self.max_age.endswith("h"):
                return timedelta(hours=int(self.max_age[:-1]))
        except ValueError:
            pass
        return timedelta(days=30)

    def _fetch_row(self, job_or_guid: str) -> Optional[dict[str, Any]]:
        """Fetch a raw row by job id or legacy guid."""
        with self._engine.begin() as conn:
            row = conn.execute(select(self._jobs).where(self._jobs.c.job_id == job_or_guid)).mappings().one_or_none()
            if row is not None:
                return dict(row)
            rows = conn.execute(select(self._jobs)).mappings().all()
        for item in rows:
            row_dict = dict(item)
            meta = row_dict.get("meta") or {}
            if isinstance(meta, str):
                meta = json.loads(meta)
            if meta.get("guid") == job_or_guid:
                return row_dict
        return None

    def _load_row(self, job_or_guid: str) -> tuple[Optional[dict[str, Any]], dict[str, Any], dict[str, Any]]:
        """Fetch a row plus parsed payload and metadata."""
        row = self._fetch_row(job_or_guid)
        if row is None:
            return None, {}, {}
        payload = row.get("payload") or {}
        meta = row.get("meta") or {}
        if isinstance(payload, str):
            payload = json.loads(payload)
        if isinstance(meta, str):
            meta = json.loads(meta)
        return row, payload, meta

    def _update_row(
        self,
        job_id: str,
        *,
        native_status: Optional[str] = None,
        payload_updates: Optional[dict[str, Any]] = None,
        meta_updates: Optional[dict[str, Any]] = None,
        clear_claim: bool = False,
        claimed_by: Any = _UNCHANGED,
    ) -> bool:
        """Update a platform-jobs row while preserving the compact schema."""
        with self.lock:
            row, payload, meta = self._load_row(job_id)
            if row is None:
                return False
            if payload_updates:
                payload.update(payload_updates)
            if meta_updates:
                meta.update(meta_updates)
            values: dict[str, Any] = {
                "payload": payload,
                "meta": meta,
                "updated_at": _utcnow(),
            }
            if native_status is not None:
                values["status"] = native_status
            if clear_claim:
                values["claimed_by"] = None
            elif claimed_by is not _UNCHANGED:
                values["claimed_by"] = claimed_by
            with self._engine.begin() as conn:
                result = conn.execute(update(self._jobs).where(self._jobs.c.job_id == row["job_id"]).values(**values))
            return result.rowcount == 1

    def _emit_audit(
        self,
        *,
        meta: dict[str, Any],
        job_id: str,
        native_status: str,
        legacy_status: str,
        action: str,
        outcome: str,
        message: Optional[str] = None,
        error: Optional[str] = None,
        attempt: Optional[int] = None,
        max_attempts: Optional[int] = None,
        event_type: str = "job.transition",
        next_run_at: Optional[str] = None,
    ) -> None:
        """Emit a cloud_dog_logging audit record for the lifecycle transition."""
        if self.audit_logger is None:
            return
        try:
            event = self.audit_logger._build_event(
                event_type=event_type,
                actor=_request_actor(meta),
                action=action,
                outcome=outcome,
                target=Target(type="job", id=str(job_id), name=f"sql_query:{job_id}"),
                job_type="sql_query",
                queue_name=_platform_queue_name(),
                native_status=native_status,
                legacy_status=legacy_status,
                attempt=attempt,
                max_attempts=max_attempts,
                progress_message=message,
                error=error,
                next_run_at=next_run_at,
            )
            correlation_id = meta.get("correlation_id") or meta.get("request_id")
            trace_id = meta.get("trace_id") or correlation_id
            request_id = meta.get("request_id")
            if correlation_id:
                event.correlation_id = str(correlation_id)
            if trace_id:
                event.trace_id = str(trace_id)
            if request_id:
                event.request_id = str(request_id)
            self.audit_logger.emit(event)
        except Exception as exc:
            self._logger.warning("Failed to emit job audit event for %s: %s", job_id, exc)

    def _transition_job(
        self,
        job_id: str,
        *,
        native_status: str,
        legacy_status: Optional[str] = None,
        progress_message: Optional[str] = None,
        error: Optional[str] = None,
        extra_payload: Optional[dict[str, Any]] = None,
        extra_meta: Optional[dict[str, Any]] = None,
        clear_claim: bool = False,
        claimed_by: Any = _UNCHANGED,
        action: Optional[str] = None,
        outcome: Optional[str] = None,
        event_type: str = "job.transition",
        history_details: Optional[dict[str, Any]] = None,
    ) -> bool:
        """Apply a lifecycle transition, persist metadata, and emit audit."""
        row, payload, meta = self._load_row(job_id)
        if row is None:
            return False

        now = _utcnow()
        legacy_status = legacy_status or _native_to_legacy(native_status, payload)
        payload_updates = dict(extra_payload or {})
        payload_updates["legacy_status"] = legacy_status
        payload_updates["native_status"] = native_status
        payload_updates["last_heartbeat_at"] = now.isoformat()
        payload_updates["version"] = int(payload.get("version") or 0) + 1

        if progress_message is not None:
            payload_updates["progress_message"] = progress_message
            payload_updates["progress"] = _infer_progress(
                progress_message,
                {
                    "progress": payload.get("progress") or {},
                    "attempt": payload_updates.get("attempt", payload.get("attempt")),
                    "max_attempts": payload_updates.get("max_attempts", payload.get("max_attempts")),
                },
                now=now,
            )

        if error is not None:
            payload_updates["error"] = error
            payload_updates["last_error"] = {
                "message": error,
                "at": now.isoformat(),
                "attempt": payload_updates.get("attempt", payload.get("attempt")),
            }

        if native_status in _TERMINAL_NATIVE_STATUSES and "completed_at" not in payload_updates:
            payload_updates["completed_at"] = now.isoformat()

        payload_updates["lifecycle_history"] = _append_lifecycle(
            payload.get("lifecycle_history"),
            native_status=native_status,
            legacy_status=legacy_status,
            message=progress_message or error,
            at=now,
            details=history_details,
        )

        ok = self._update_row(
            job_id,
            native_status=native_status,
            payload_updates=payload_updates,
            meta_updates=extra_meta,
            clear_claim=clear_claim,
            claimed_by=claimed_by,
        )
        if not ok:
            return False

        action = action or {
            _STATUS_CREATED: "create",
            _STATUS_VALIDATED: "validate",
            PlatformJobStatus.QUEUED.value: "queue",
            _STATUS_BLOCKED: "block",
            _STATUS_DISPATCHED: "dispatch",
            PlatformJobStatus.RUNNING.value: "start",
            PlatformJobStatus.RETRY_WAIT.value: "retry_wait",
            PlatformJobStatus.SUCCEEDED.value: "complete",
            PlatformJobStatus.TIMEOUT.value: "timeout",
            PlatformJobStatus.CANCELLED.value: "cancel",
            _STATUS_DEAD_LETTERED: "dead_letter",
            PlatformJobStatus.FAILED.value: "fail",
        }.get(native_status, "transition")
        outcome = outcome or ("success" if native_status == PlatformJobStatus.SUCCEEDED.value else "error" if native_status in {
            PlatformJobStatus.TIMEOUT.value,
            PlatformJobStatus.FAILED.value,
            _STATUS_DEAD_LETTERED,
        } else "success")
        next_run_at = payload_updates.get("next_run_at") or payload.get("next_run_at")
        self._emit_audit(
            meta={**meta, **(extra_meta or {})},
            job_id=job_id,
            native_status=native_status,
            legacy_status=legacy_status,
            action=action,
            outcome=outcome,
            message=progress_message,
            error=error,
            attempt=int(payload_updates.get("attempt", payload.get("attempt") or 1)),
            max_attempts=int(payload_updates.get("max_attempts", payload.get("max_attempts") or self.default_max_attempts)),
            event_type=event_type,
            next_run_at=str(next_run_at) if next_run_at else None,
        )
        return True

    def _row_to_legacy_dict(self, row: dict[str, Any]) -> dict[str, Any]:
        """Map a platform-jobs row back to the legacy API contract."""
        payload = row.get("payload") or {}
        meta = row.get("meta") or {}
        if isinstance(payload, str):
            payload = json.loads(payload)
        if isinstance(meta, str):
            meta = json.loads(meta)

        result_json = payload.get("result_json")
        if isinstance(result_json, str) and result_json.strip():
            try:
                result_json = json.dumps(sanitize_job_result(json.loads(result_json)), default=str)
            except (TypeError, ValueError):
                result_json = None
        status = _native_to_legacy(str(row.get("status") or ""), payload)

        return sanitize_job_result({
            "app_id": int(meta.get("app_id") or self.app_id),
            "job_id": row.get("job_id"),
            "job_type": row.get("job_type") or "sql_query",
            "guid": meta.get("guid"),
            "question": payload.get("question", ""),
            "status": status,
            "native_status": str(row.get("status") or payload.get("native_status") or ""),
            "lifecycle_status": str(row.get("status") or payload.get("native_status") or ""),
            "lifecycle_history": list(payload.get("lifecycle_history") or []),
            "attempt": payload.get("attempt", 1),
            "max_attempts": payload.get("max_attempts", 3),
            "format_preference": payload.get("format_preference"),
            "system_prompt": payload.get("system_prompt", ""),
            "system_context": payload.get("system_context", ""),
            "combined_prompt": payload.get("combined_prompt", ""),
            "thinking": payload.get("thinking", ""),
            "sql_query": payload.get("sql_query", ""),
            "answer": payload.get("answer", ""),
            "result_json": result_json,
            "error": payload.get("error", ""),
            "last_error": payload.get("last_error"),
            "progress_message": payload.get("progress_message", ""),
            "progress": payload.get("progress") or {},
            "input_tokens": payload.get("input_tokens"),
            "output_tokens": payload.get("output_tokens"),
            "processing_time_seconds": payload.get("processing_time_seconds"),
            "created_at": _iso(row.get("created_at")) or payload.get("created_at"),
            "started_at": payload.get("started_at") or _iso(row.get("created_at")),
            "updated_at": _iso(row.get("updated_at")) or payload.get("last_heartbeat_at"),
            "completed_at": payload.get("completed_at"),
            "next_run_at": payload.get("next_run_at"),
            "last_heartbeat_at": payload.get("last_heartbeat_at"),
            "result_ref": payload.get("result_ref"),
            "run_timeout_ms": payload.get("run_timeout_ms"),
            "claim_timeout_ms": payload.get("claim_timeout_ms"),
            "resources": dict(payload.get("resources") or {}),
            "request_source": meta.get("request_source"),
            "request_ip": meta.get("request_ip"),
            "request_auth_method": meta.get("request_auth_method"),
            "request_auth_identity": meta.get("request_auth_identity"),
            "request_user_agent": meta.get("request_user_agent"),
            "request_id": meta.get("request_id"),
            "correlation_id": meta.get("correlation_id"),
            "trace_id": meta.get("trace_id"),
            "version": payload.get("version", 0),
        })

    def create_job(
        self,
        job_id: str,
        guid: str,
        question: str,
        format_preference: str = "json",
        request_metadata: Optional[dict[str, Any]] = None,
        *,
        max_attempts: Optional[int] = None,
        run_timeout_ms: Optional[int] = None,
        claim_timeout_ms: Optional[int] = None,
    ) -> bool:
        """Create a new job record and stamp initial PS-75 lifecycle metadata."""
        with self.lock:
            now = _utcnow()
            request_metadata = request_metadata or {}
            max_attempts = max(1, int(max_attempts or self.default_max_attempts or 1))
            run_timeout_ms = int(run_timeout_ms or self.default_run_timeout_ms or 0) or None
            claim_timeout_ms = int(claim_timeout_ms or self.default_claim_timeout_ms or 0) or None
            request_id = request_metadata.get("request_id")
            correlation_id = request_metadata.get("correlation_id") or request_id
            trace_id = request_metadata.get("trace_id") or correlation_id or request_id
            payload = {
                "question": question,
                "format_preference": format_preference,
                "attempt": 1,
                "max_attempts": max_attempts,
                "progress_message": "Queued",
                "progress": _infer_progress("Queued", {"attempt": 1, "max_attempts": max_attempts}, now=now),
                "legacy_status": LegacyJobStatus.PENDING.value,
                "native_status": _STATUS_CREATED,
                "created_at": now.isoformat(),
                "started_at": None,
                "completed_at": None,
                "next_run_at": None,
                "last_heartbeat_at": now.isoformat(),
                "last_error": None,
                "result_ref": f"/jobs/{job_id}/result",
                "run_timeout_ms": run_timeout_ms,
                "claim_timeout_ms": claim_timeout_ms,
                "resources": dict(self.default_resources),
                "version": 1,
                "lifecycle_history": _append_lifecycle(
                    [],
                    native_status=_STATUS_CREATED,
                    legacy_status=LegacyJobStatus.PENDING.value,
                    message="Created",
                    at=now,
                ),
            }
            platform_job = PlatformJob(
                job_id=job_id,
                job_type="sql_query",
                queue_name=_platform_queue_name(),
                payload=payload,
                status=_PLATFORM_STATUS_ENQUEUE,
                priority=0,
                created_at=now,
                updated_at=now,
                app_id=str(self.app_id),
                correlation_id=correlation_id,
                request_source=request_metadata.get("source"),
                request_ip=request_metadata.get("client_ip"),
                request_auth_method=request_metadata.get("auth_method"),
                request_auth_identity=request_metadata.get("auth_identity"),
                request_user_agent=request_metadata.get("user_agent"),
                attempt=1,
                max_attempts=max_attempts,
                result_ref=f"/jobs/{job_id}/result",
                progress=payload["progress"],
                run_timeout_ms=run_timeout_ms,
                claim_timeout_ms=claim_timeout_ms,
                resources=dict(self.default_resources),
                trace_id=trace_id,
            )
            self.backend.enqueue(platform_job)

            meta_updates = {
                "guid": guid,
                "request_id": request_id,
                "correlation_id": correlation_id,
                "trace_id": trace_id,
            }
            if not self._update_row(job_id, meta_updates=meta_updates):
                return False

            row, _payload, meta = self._load_row(job_id)
            if row is None:
                return False
            self._emit_audit(
                meta={**meta, **meta_updates},
                job_id=job_id,
                native_status=_STATUS_CREATED,
                legacy_status=LegacyJobStatus.PENDING.value,
                action="create",
                outcome="success",
                message="Created",
                attempt=1,
                max_attempts=max_attempts,
                event_type="job.submit",
            )
            if not self._transition_job(
                job_id,
                native_status=_STATUS_VALIDATED,
                legacy_status=LegacyJobStatus.PENDING.value,
                progress_message="Validated",
                extra_payload={"validated_at": now.isoformat()},
                action="validate",
            ):
                return False
            return self._transition_job(
                job_id,
                native_status=PlatformJobStatus.QUEUED.value,
                legacy_status=LegacyJobStatus.PENDING.value,
                progress_message="Queued",
                extra_payload={"queued_at": now.isoformat()},
                action="queue",
            )

    def update_job_started(self, job_id: str, *, claimed_by: Optional[str] = None) -> bool:
        """Move a queued job into dispatched then running states."""
        if not self._transition_job(
            job_id,
            native_status=_STATUS_DISPATCHED,
            legacy_status=LegacyJobStatus.RUNNING.value,
            progress_message="Dispatched",
            extra_payload={"dispatched_at": _utcnow().isoformat()},
            claimed_by=claimed_by,
            action="dispatch",
        ):
            return False
        return self._transition_job(
            job_id,
            native_status=PlatformJobStatus.RUNNING.value,
            legacy_status=LegacyJobStatus.RUNNING.value,
            progress_message="Running...",
            extra_payload={"started_at": _utcnow().isoformat(), "next_run_at": None},
            claimed_by=claimed_by,
            action="start",
        )

    def update_job_progress(self, job_id: str, message: str, *, native_status: Optional[str] = None) -> bool:
        """Persist a progress update and infer retry/blocking states."""
        row, payload, _meta = self._load_row(job_id)
        if row is None:
            return False
        inferred_native, inferred_legacy = _status_from_progress_message(message)
        native_status = native_status or inferred_native or str(row.get("status") or PlatformJobStatus.RUNNING.value)
        legacy_status = inferred_legacy or _native_to_legacy(native_status, payload)
        next_run_at = None
        history_details = None
        if native_status == PlatformJobStatus.RETRY_WAIT.value:
            next_run_at = _utcnow() + timedelta(seconds=self._job_backoff_seconds)
            history_details = {"retry_backoff_seconds": self._job_backoff_seconds}
        payload_updates: dict[str, Any] = {"next_run_at": _iso(next_run_at) if next_run_at else None}
        return self._transition_job(
            job_id,
            native_status=native_status,
            legacy_status=legacy_status,
            progress_message=message,
            extra_payload=payload_updates,
            history_details=history_details,
        )

    def complete_job(self, job_id: str, result: dict[str, Any]) -> bool:
        """Persist a successful job result."""
        result = sanitize_job_result(result)
        payload_updates = {
            "system_prompt": "",
            "system_context": "",
            "combined_prompt": "",
            "thinking": "",
            "sql_query": result.get("sql_query", ""),
            "answer": result.get("answer", ""),
            "result_json": json.dumps(result, default=str),
            "error": "",
            "progress_message": "Completed",
            "input_tokens": result.get("input_tokens"),
            "output_tokens": result.get("output_tokens"),
            "processing_time_seconds": result.get("processing_time_seconds"),
            "completed_at": _utcnow().isoformat(),
            "result_ref": f"/jobs/{job_id}/result",
            "next_run_at": None,
            "last_error": None,
        }
        ok = self._transition_job(
            job_id,
            native_status=PlatformJobStatus.SUCCEEDED.value,
            legacy_status=LegacyJobStatus.COMPLETED.value,
            progress_message="Completed",
            extra_payload=payload_updates,
            clear_claim=True,
            action="complete",
            event_type="job.result",
        )
        self._purge_old_records()
        return ok

    def dead_letter_job(self, job_id: str, error: str, result: Optional[dict[str, Any]] = None) -> bool:
        """Persist a terminal dead-letter state after retries are exhausted."""
        result = sanitize_job_result(result or {})
        payload_updates = {
            "system_prompt": "",
            "system_context": "",
            "combined_prompt": "",
            "thinking": "",
            "sql_query": result.get("sql_query", ""),
            "answer": result.get("answer", ""),
            "result_json": json.dumps(result, default=str) if result else None,
            "input_tokens": result.get("input_tokens"),
            "output_tokens": result.get("output_tokens"),
            "processing_time_seconds": result.get("processing_time_seconds"),
            "completed_at": _utcnow().isoformat(),
            "next_run_at": None,
        }
        ok = self._transition_job(
            job_id,
            native_status=_STATUS_DEAD_LETTERED,
            legacy_status=LegacyJobStatus.FAILED.value,
            progress_message=error,
            error=error,
            extra_payload=payload_updates,
            clear_claim=True,
            action="dead_letter",
        )
        self._purge_old_records()
        return ok

    def timeout_job(self, job_id: str, error: str, result: Optional[dict[str, Any]] = None) -> bool:
        """Persist a timeout state."""
        result = sanitize_job_result(result or {})
        error = sanitize_job_result(error)
        payload_updates = {
            "system_prompt": "",
            "system_context": "",
            "combined_prompt": "",
            "thinking": "",
            "sql_query": result.get("sql_query", ""),
            "answer": result.get("answer", ""),
            "result_json": json.dumps(result, default=str) if result else None,
            "input_tokens": result.get("input_tokens"),
            "output_tokens": result.get("output_tokens"),
            "processing_time_seconds": result.get("processing_time_seconds"),
            "completed_at": _utcnow().isoformat(),
            "next_run_at": None,
        }
        ok = self._transition_job(
            job_id,
            native_status=PlatformJobStatus.TIMEOUT.value,
            legacy_status=LegacyJobStatus.FAILED.value,
            progress_message=error,
            error=error,
            extra_payload=payload_updates,
            clear_claim=True,
            action="timeout",
        )
        self._purge_old_records()
        return ok

    def expire_job_ttl(self, job_id: str, reason: str = "TTL expired") -> bool:
        """Persist a ttl_expired terminal state."""
        ok = self._transition_job(
            job_id,
            native_status=_STATUS_TTL_EXPIRED,
            legacy_status=LegacyJobStatus.FAILED.value,
            progress_message=reason,
            error=reason,
            extra_payload={"completed_at": _utcnow().isoformat(), "next_run_at": None},
            clear_claim=True,
            action="expire",
        )
        self._purge_old_records()
        return ok

    def fail_job(self, job_id: str, error: str, result: Optional[dict[str, Any]] = None) -> bool:
        """Persist a failed, cancelled, timeout, or dead-lettered job."""
        error = sanitize_job_result(error)
        lowered = str(error or "").lower()
        if "cancel" in lowered:
            return self._transition_job(
                job_id,
                native_status=PlatformJobStatus.CANCELLED.value,
                legacy_status=LegacyJobStatus.CANCELLED.value,
                progress_message=error,
                error=error,
                clear_claim=True,
                action="cancel",
            )
        if "timed out" in lowered or "timeout" in lowered:
            return self.timeout_job(job_id, error, result)
        if "after" in lowered and "attempt" in lowered:
            return self.dead_letter_job(job_id, error, result)

        result = sanitize_job_result(result or {})
        payload_updates = {
            "system_prompt": "",
            "system_context": "",
            "combined_prompt": "",
            "thinking": "",
            "sql_query": result.get("sql_query", ""),
            "answer": result.get("answer", ""),
            "result_json": json.dumps(result, default=str) if result else None,
            "input_tokens": result.get("input_tokens"),
            "output_tokens": result.get("output_tokens"),
            "processing_time_seconds": result.get("processing_time_seconds"),
            "completed_at": _utcnow().isoformat(),
            "next_run_at": None,
        }
        ok = self._transition_job(
            job_id,
            native_status=PlatformJobStatus.FAILED.value,
            legacy_status=LegacyJobStatus.FAILED.value,
            progress_message=error,
            error=error,
            extra_payload=payload_updates,
            clear_claim=True,
            action="fail",
        )
        self._purge_old_records()
        return ok

    def stop_job(self, job_id: str, reason: str = "Stopped by user") -> bool:
        """Persist a user-requested stop transition."""
        return self._transition_job(
            job_id,
            native_status=PlatformJobStatus.CANCELLED.value,
            legacy_status=LegacyJobStatus.STOPPED.value,
            progress_message=reason,
            error=reason,
            extra_payload={"completed_at": _utcnow().isoformat(), "next_run_at": None},
            clear_claim=True,
            action="cancel",
        )

    def schedule_job(self, job_id: str, *, next_run_at: Optional[datetime] = None, reason: str = "Scheduled") -> bool:
        """Persist a scheduled lifecycle state for deferred execution."""
        scheduled_for = next_run_at or _utcnow()
        return self._transition_job(
            job_id,
            native_status=_STATUS_SCHEDULED,
            legacy_status=LegacyJobStatus.PENDING.value,
            progress_message=reason,
            extra_payload={"next_run_at": scheduled_for.isoformat()},
            action="schedule",
            history_details={"scheduled_for": scheduled_for.isoformat()},
        )

    def retry_wait_job(self, job_id: str, *, next_run_at: Optional[datetime] = None, reason: str = "Retry wait") -> bool:
        """Persist a retry-wait lifecycle state and release the active claim."""
        retry_at = next_run_at or (_utcnow() + timedelta(seconds=self._job_backoff_seconds))
        return self._transition_job(
            job_id,
            native_status=PlatformJobStatus.RETRY_WAIT.value,
            legacy_status=LegacyJobStatus.RETRY.value,
            progress_message=reason,
            extra_payload={"next_run_at": retry_at.isoformat()},
            clear_claim=True,
            action="retry_wait",
            history_details={"scheduled_for": retry_at.isoformat()},
        )

    def archive_job(self, job_id: str, reason: str = "Archived") -> bool:
        """Persist an archived terminal state."""
        ok = self._transition_job(
            job_id,
            native_status=_STATUS_ARCHIVED,
            legacy_status=LegacyJobStatus.FAILED.value,
            progress_message=reason,
            extra_payload={"completed_at": _utcnow().isoformat(), "next_run_at": None},
            clear_claim=True,
            action="archive",
        )
        self._purge_old_records()
        return ok

    def delete_job(self, job_or_guid: str) -> bool:
        """Delete a single job row."""
        row = self._fetch_row(job_or_guid)
        if row is None:
            return False
        with self._engine.begin() as conn:
            result = conn.execute(delete(self._jobs).where(self._jobs.c.job_id == row["job_id"]))
        return result.rowcount == 1

    def get_job(self, job_or_guid: str) -> Optional[dict[str, Any]]:
        """Return a legacy-compatible job record."""
        row = self._fetch_row(job_or_guid)
        if row is None:
            return None
        return self._row_to_legacy_dict(row)

    def get_jobs(self, status: Optional[str] = None, limit: int = 100) -> list[dict[str, Any]]:
        """Return legacy-compatible job records ordered by creation time.

        The platform jobs table is shared across apps, while the legacy sql-agent
        app_id is stored inside per-row metadata. Preserve the legacy app/status
        filtering semantics without forcing every request to read the full table.
        """
        requested_limit = max(0, int(limit or 0))
        if requested_limit == 0:
            return []

        batch_size = min(max(requested_limit * 2, 200), 1000)
        jobs: list[dict[str, Any]] = []
        offset = 0

        while len(jobs) < requested_limit:
            stmt = (
                select(self._jobs)
                .order_by(self._jobs.c.created_at.desc())
                .offset(offset)
                .limit(batch_size)
            )
            with self._engine.begin() as conn:
                rows = conn.execute(stmt).mappings().all()
            if not rows:
                break

            for row in rows:
                job = self._row_to_legacy_dict(dict(row))
                if int(job.get("app_id") or self.app_id) != self.app_id:
                    continue
                if status and str(job.get("status")) != status:
                    continue
                jobs.append(job)
                if len(jobs) >= requested_limit:
                    break

            if len(rows) < batch_size:
                break
            offset += batch_size

        return jobs[:requested_limit]

    def get_last_job_number(self) -> Optional[int]:
        """Return the highest legacy JOB-xxxxxx identifier seen in storage.

        Scans ALL rows in the jobs table (regardless of app_id) to find
        the global maximum, preventing job-id collisions in multi-app or
        multi-process environments sharing the same database.
        """
        max_number: Optional[int] = None
        try:
            with self._engine.begin() as conn:
                rows = conn.execute(
                    select(self._jobs.c.job_id)
                    .where(self._jobs.c.job_id.like("JOB-%"))
                ).mappings().all()
            for row in rows:
                job_id = str(row.get("job_id") or "")
                try:
                    number = int(job_id.split("-", 1)[1])
                except (IndexError, ValueError):
                    continue
                if max_number is None or number > max_number:
                    max_number = number
        except Exception:
            # Fallback to legacy scanning if direct query fails
            for job in self.get_jobs(limit=100000):
                job_id = str(job.get("job_id") or "")
                if not job_id.startswith("JOB-"):
                    continue
                try:
                    number = int(job_id.split("-", 1)[1])
                except (IndexError, ValueError):
                    continue
                if max_number is None or number > max_number:
                    max_number = number
        return max_number

    def mark_stale_running_jobs_failed(self, *, timeout_seconds: float, reason: str) -> int:
        """Fail jobs that still appear to be running after the cutoff."""
        cutoff = _utcnow() - timedelta(seconds=float(timeout_seconds))
        count = 0
        for job in self.get_jobs(status=LegacyJobStatus.RUNNING.value, limit=100000):
            started_at = _parse_dt(job.get("started_at"))
            if started_at is None or started_at >= cutoff:
                continue
            if self.timeout_job(str(job.get("job_id")), reason):
                count += 1
        return count

    def mark_active_jobs_failed(self, reason: str, statuses: Optional[set[str]] = None) -> int:
        """Fail or timeout all active jobs during shutdown/sync recovery."""
        target_statuses = statuses or {
            LegacyJobStatus.RUNNING.value,
            LegacyJobStatus.PENDING.value,
            LegacyJobStatus.RETRY.value,
        }
        count = 0
        for job in self.get_jobs(limit=100000):
            if str(job.get("status")) not in target_statuses:
                continue
            if self.fail_job(str(job.get("job_id")), reason):
                count += 1
        return count

    def _purge_old_records(self) -> None:
        """Apply age and count based retention to the jobs table."""
        cutoff = _utcnow() - self._parse_max_age()
        with self._engine.begin() as conn:
            rows = conn.execute(
                select(self._jobs.c.job_id, self._jobs.c.created_at).order_by(self._jobs.c.created_at.desc())
            ).all()
            old_job_ids = [job_id for job_id, created_at in rows if _parse_dt(created_at) and _parse_dt(created_at) < cutoff]
            for job_id in old_job_ids:
                conn.execute(delete(self._jobs).where(self._jobs.c.job_id == job_id))
            if len(rows) > self.max_records:
                overflow = rows[self.max_records :]
                for job_id, _created_at in overflow:
                    conn.execute(delete(self._jobs).where(self._jobs.c.job_id == job_id))

    def _get_connection(self):
        """Expose the underlying raw connection for legacy callers."""
        return self._engine.raw_connection()


class CloudDogJobsRuntime:
    """Legacy-compatible in-memory runtime backed by cloud_dog_jobs persistence."""

    def __init__(
        self,
        max_concurrent: int = 3,
        max_retries: int = 3,
        logger: Optional[AppLogger] = None,
        starting_job_number: Optional[int] = None,
        run_timeout_seconds: Optional[int] = None,
        claim_timeout_seconds: Optional[int] = None,
        retry_backoff_seconds: int = 5,
        resource_pool_name: str = "llm-pool",
        resource_slots: int = 1,
        resource_limit: Optional[int] = None,
        audit_logger: Any = None,
    ):
        self.max_concurrent = max(1, int(max_concurrent or 1))
        self.max_retries = max_retries
        self.logger = logger or get_logger(__name__)
        self.job_db: Optional[CloudDogJobsStore] = None
        self.queue_backend: Optional[JobQueue] = None
        self.worker: Optional[Worker] = None
        self.audit_logger = audit_logger
        self.run_timeout_seconds = int(run_timeout_seconds) if run_timeout_seconds else None
        self.claim_timeout_seconds = int(claim_timeout_seconds) if claim_timeout_seconds else None
        self.run_timeout_ms = self.run_timeout_seconds * 1000 if self.run_timeout_seconds else None
        self.claim_timeout_ms = self.claim_timeout_seconds * 1000 if self.claim_timeout_seconds else None
        self._job_backoff_seconds = max(1, int(retry_backoff_seconds or 1))
        resource_slots = max(0, int(resource_slots or 0))
        resource_limit = int(resource_limit or 0) or self.max_concurrent
        resource_pool_name = str(resource_pool_name or "llm-pool")
        self.resource_requirements = {resource_pool_name: resource_slots} if resource_slots > 0 else {}
        self.resource_pool = ResourcePool(ResourcePoolConfig({resource_pool_name: max(1, resource_limit)}))

        self.jobs: dict[str, SQLAgentJobState] = {}
        self.queue: list[str] = []
        self.running: dict[str, Any] = {}
        self.lock = threading.RLock()
        self.job_counter = starting_job_number if starting_job_number is not None else 1000
        self._launcher = ThreadPoolExecutor(
            max_workers=self.max_concurrent,
            thread_name_prefix="sql-agent-job",
        )

    def set_job_db(self, job_db):
        """Attach persistent storage and hydrate runtime defaults into it."""
        self.job_db = job_db
        self.queue_backend = job_db.queue
        self.worker = job_db.worker
        self.job_db.set_runtime_defaults(
            max_attempts=self.max_retries,
            run_timeout_ms=self.run_timeout_ms,
            claim_timeout_ms=self.claim_timeout_ms,
            retry_backoff_seconds=self._job_backoff_seconds,
            resources=self.resource_requirements,
            audit_logger=self.audit_logger,
        )
        self.logger.info("cloud_dog_jobs persistence enabled for sql-agent runtime")
        self._initialize_job_counter_from_db()

    def _initialize_job_counter_from_db(self):
        """Seed the legacy job counter from persisted storage."""
        if not self.job_db:
            return
        try:
            last_job_number = self.job_db.get_last_job_number()
            if last_job_number is not None:
                self.job_counter = last_job_number + 1
                self.logger.info(
                    "Initialised job_counter from cloud_dog_jobs backend: last_job_number=%s next=%s",
                    last_job_number,
                    self.job_counter,
                )
        except Exception as exc:
            self.logger.warning("Could not initialise job counter from store: %s", exc)

    def _reserve_next_job_id(self) -> str:
        """Return the next free legacy job id."""
        while True:
            job_id = f"JOB-{self.job_counter:06d}"
            self.job_counter += 1
            if self.job_db is None:
                return job_id
            try:
                if self.job_db.get_job(job_id) is None:
                    return job_id
                self.logger.warning("Skipping existing persisted job id during allocation: %s", job_id)
            except Exception as exc:
                self.logger.warning("Could not verify persisted job id %s, using it anyway: %s", job_id, exc)
                return job_id

    def _record_transition(
        self,
        job: SQLAgentJobState,
        *,
        native_status: str,
        legacy_status: Optional[LegacyJobStatus] = None,
        message: Optional[str] = None,
        error: Optional[str] = None,
        next_run_at: Optional[datetime] = None,
    ) -> None:
        """Update in-memory lifecycle metadata."""
        now = _utcnow()
        job.native_status = native_status
        if legacy_status is not None:
            job.status = legacy_status
        if message is not None:
            job.progress_message = message
            job.progress = _infer_progress(
                message,
                {"progress": job.progress, "attempt": job.attempt, "max_attempts": job.max_attempts},
                now=now,
            )
        if error is not None:
            job.error = error
            job.last_error = {"message": error, "at": now.isoformat(), "attempt": job.attempt}
        job.last_heartbeat_at = now
        job.next_run_at = next_run_at
        job.version += 1
        job.lifecycle_history = _append_lifecycle(
            job.lifecycle_history,
            native_status=native_status,
            legacy_status=job.status.value,
            message=message or error,
            at=now,
        )

    def create_job(
        self,
        question: str,
        format_preference: Optional[str] = None,
        use_history: bool = False,
        request_metadata: Optional[dict[str, Any]] = None,
    ) -> str:
        """Create a new in-memory job and persist it through cloud_dog_jobs."""
        with self.lock:
            job_id = self._reserve_next_job_id()
            request_metadata = request_metadata or {}
            job = SQLAgentJobState(
                job_id=job_id,
                question=question,
                max_attempts=self.max_retries,
                format_preference=format_preference,
                use_history=use_history,
                request_source=request_metadata.get("source"),
                request_ip=request_metadata.get("client_ip"),
                request_auth_method=request_metadata.get("auth_method"),
                request_auth_identity=request_metadata.get("auth_identity"),
                request_user_agent=request_metadata.get("user_agent"),
                request_id=request_metadata.get("request_id"),
                correlation_id=request_metadata.get("correlation_id") or request_metadata.get("request_id"),
                trace_id=request_metadata.get("trace_id")
                or request_metadata.get("correlation_id")
                or request_metadata.get("request_id"),
                result_ref=f"/jobs/{job_id}/result",
                run_timeout_ms=self.run_timeout_ms,
                claim_timeout_ms=self.claim_timeout_ms,
                resources=dict(self.resource_requirements),
            )
            self._record_transition(
                job,
                native_status=_STATUS_CREATED,
                legacy_status=LegacyJobStatus.PENDING,
                message="Created",
            )
            self._record_transition(
                job,
                native_status=_STATUS_VALIDATED,
                legacy_status=LegacyJobStatus.PENDING,
                message="Validated",
            )
            self._record_transition(
                job,
                native_status=PlatformJobStatus.QUEUED.value,
                legacy_status=LegacyJobStatus.PENDING,
                message="Queued",
            )
            self.jobs[job_id] = job
            self.queue.append(job_id)

            if self.job_db:
                _max_create_retries = 5
                for _attempt in range(_max_create_retries):
                    try:
                        self.job_db.create_job(
                            job_id,
                            job.guid,
                            question,
                            format_preference or "json",
                            request_metadata,
                            max_attempts=self.max_retries,
                            run_timeout_ms=self.run_timeout_ms,
                            claim_timeout_ms=self.claim_timeout_ms,
                        )
                        break
                    except Exception as _create_exc:
                        if "UNIQUE constraint" in str(_create_exc) and _attempt < _max_create_retries - 1:
                            self.logger.warning(
                                "[%s] Job ID collision on persist (attempt %d/%d): %s - retrying with new ID",
                                job_id, _attempt + 1, _max_create_retries, _create_exc,
                            )
                            del self.jobs[job_id]
                            if job_id in self.queue:
                                self.queue.remove(job_id)
                            job_id = self._reserve_next_job_id()
                            job.job_id = job_id
                            job.result_ref = f"/jobs/{job_id}/result"
                            self.jobs[job_id] = job
                            self.queue.append(job_id)
                        else:
                            raise

            self.logger.info("[%s] Job created for: %s...", job_id, question[:50])
            return job_id

    def get_job(self, job_id: str) -> Optional[SQLAgentJobState]:
        """Return an in-memory job by id or guid."""
        if job_id in self.jobs:
            return self.jobs[job_id]
        for job in self.jobs.values():
            if job.guid == job_id:
                return job
        return None

    def get_all_jobs(self) -> list[SQLAgentJobState]:
        """Return all in-memory jobs."""
        with self.lock:
            return list(self.jobs.values())

    def cancel_job(self, job_id: str) -> bool:
        """Cancel a pending or running job."""
        with self.lock:
            job = self.get_job(job_id)
            if not job:
                self.logger.warning("[%s] Cannot cancel - job not found", job_id)
                return False

            if job.status not in [LegacyJobStatus.PENDING, LegacyJobStatus.RUNNING, LegacyJobStatus.RETRY]:
                self.logger.warning("[%s] Cannot cancel - job is %s", job_id, job.status.value)
                return False

            job.request_cancellation()
            if job.status in {LegacyJobStatus.PENDING, LegacyJobStatus.RETRY} and job_id in self.queue:
                self.queue.remove(job_id)
                job.set_cancelled("Cancelled before execution")
                self._record_transition(
                    job,
                    native_status=PlatformJobStatus.CANCELLED.value,
                    legacy_status=LegacyJobStatus.CANCELLED,
                    message="Cancelled",
                    error="Cancelled before execution",
                )
                if self.job_db:
                    self.job_db.fail_job(job_id, "Cancelled by user")
                self._release_resources(job_id)
                return True

            if job.status == LegacyJobStatus.RUNNING:
                job.set_cancelled("Cancelled by user")
                self._record_transition(
                    job,
                    native_status=PlatformJobStatus.CANCELLED.value,
                    legacy_status=LegacyJobStatus.CANCELLED,
                    message="Cancelled",
                    error="Cancelled by user",
                )
                if job_id in self.running:
                    del self.running[job_id]
                if self.job_db:
                    self.job_db.fail_job(job_id, "Cancelled by user")
                self._release_resources(job_id)
                return True
            return False

    def get_running_jobs(self) -> list[SQLAgentJobState]:
        """Return currently running jobs."""
        with self.lock:
            return [self.jobs[job_id] for job_id in self.running.keys() if job_id in self.jobs]

    def get_pending_jobs(self) -> list[str]:
        """Return queued job ids."""
        with self.lock:
            return [job_id for job_id in self.queue if job_id in self.jobs]

    def can_start_job(self) -> bool:
        """Return whether another job can start immediately."""
        with self.lock:
            return (
                len(self.running) < self.max_concurrent
                and self.resource_pool.can_acquire(self.resource_requirements)
            )

    def _release_resources(self, job_id: str) -> None:
        """Release any platform resource slots held by a job."""
        self.resource_pool.release(job_id)

    def start_job(self, job_id: str, thread: Any) -> bool:
        """Move a job into dispatched and running state."""
        with self.lock:
            if job_id not in self.jobs:
                return False
            job = self.jobs[job_id]
            if job.is_terminal():
                return False
            if not self.resource_pool.held_by(job_id):
                if not self.resource_pool.acquire(job_id, self.resource_requirements):
                    self._record_transition(
                        job,
                        native_status=_STATUS_BLOCKED,
                        legacy_status=LegacyJobStatus.PENDING,
                        message="Queued, waiting for LLM resource capacity",
                    )
                    if self.job_db:
                        self.job_db.update_job_progress(
                            job_id,
                            "Queued, waiting for LLM resource capacity",
                            native_status=_STATUS_BLOCKED,
                        )
                    return False
            job.started_at = _utcnow()
            self._record_transition(
                job,
                native_status=_STATUS_DISPATCHED,
                legacy_status=LegacyJobStatus.RUNNING,
                message="Dispatched",
            )
            self.jobs[job_id].status = LegacyJobStatus.RUNNING
            self.running[job_id] = thread
            if job_id in self.queue:
                self.queue.remove(job_id)
            self._record_transition(
                job,
                native_status=PlatformJobStatus.RUNNING.value,
                legacy_status=LegacyJobStatus.RUNNING,
                message="Running...",
            )
            if self.job_db:
                worker_name = _execution_name(thread, f"sql-agent-job-{job_id}")
                self.job_db.update_job_started(job_id, claimed_by=f"sql-agent:{worker_name}")
            self.logger.info("[%s] Job started (attempt %s)", job_id, self.jobs[job_id].attempt)
            return True

    def schedule_job(self, job_id: str, *, next_run_at: Optional[datetime] = None, reason: str = "Scheduled") -> bool:
        """Mark an in-memory job as scheduled for future execution."""
        with self.lock:
            job = self.get_job(job_id)
            if job is None or job.is_terminal():
                return False
            scheduled_for = next_run_at or _utcnow()
            self._record_transition(
                job,
                native_status=_STATUS_SCHEDULED,
                legacy_status=LegacyJobStatus.PENDING,
                message=reason,
                next_run_at=scheduled_for,
            )
            if self.job_db:
                self.job_db.schedule_job(job_id, next_run_at=scheduled_for, reason=reason)
            return True

    def block_job(self, job_id: str, message: str) -> None:
        """Mark a queued job as blocked while waiting for capacity."""
        with self.lock:
            job = self.get_job(job_id)
            if job is None or job.is_terminal():
                return
            self._record_transition(
                job,
                native_status=_STATUS_BLOCKED,
                legacy_status=LegacyJobStatus.PENDING,
                message=message,
            )
            if self.job_db:
                self.job_db.update_job_progress(job_id, message, native_status=_STATUS_BLOCKED)

    def timeout_job(self, job_id: str, error: str, result: Optional[dict[str, Any]] = None) -> bool:
        """Mark a job as timed out."""
        error = sanitize_job_result(error)
        result = sanitize_job_result(result) if result else None
        with self.lock:
            job = self.get_job(job_id)
            if job is None or job.is_terminal():
                return False
            job.status = LegacyJobStatus.FAILED
            job.native_status = PlatformJobStatus.TIMEOUT.value
            job.error = error
            if result:
                job.result = result
            job.end_time = _utcnow()
            self._record_transition(
                job,
                native_status=PlatformJobStatus.TIMEOUT.value,
                legacy_status=LegacyJobStatus.FAILED,
                message=error,
                error=error,
            )
            if job_id in self.running:
                del self.running[job_id]
            if job_id in self.queue:
                self.queue.remove(job_id)
            if self.job_db:
                self.job_db.timeout_job(job_id, error, result)
            self._release_resources(job_id)
            self.logger.info("[%s] Job timed out: %s", job_id, error)
            return True

    def expire_job_ttl(self, job_id: str, reason: str = "TTL expired") -> bool:
        """Mark a job as ttl_expired."""
        with self.lock:
            job = self.get_job(job_id)
            if job is None or job.is_terminal():
                return False
            job.status = LegacyJobStatus.FAILED
            job.native_status = _STATUS_TTL_EXPIRED
            job.error = reason
            job.end_time = _utcnow()
            self._record_transition(
                job,
                native_status=_STATUS_TTL_EXPIRED,
                legacy_status=LegacyJobStatus.FAILED,
                message=reason,
                error=reason,
            )
            if job_id in self.running:
                del self.running[job_id]
            if job_id in self.queue:
                self.queue.remove(job_id)
            if self.job_db:
                self.job_db.expire_job_ttl(job_id, reason)
            self._release_resources(job_id)
            self.logger.info("[%s] Job ttl expired: %s", job_id, reason)
            return True

    def launch_job(
        self,
        job_id: str,
        target: Callable[..., Any],
        *args: Any,
        name_prefix: str = "query",
    ) -> Optional[_ExecutionHandle]:
        """Launch job execution through the job manager instead of direct callers."""
        job = self.get_job(job_id)
        if job is None:
            return None
        execution_name = f"{name_prefix}-{job_id}"
        future = self._launcher.submit(target, *args)
        return _ExecutionHandle(name=execution_name, future=future)

    def complete_job(self, job_id: str, result: dict[str, Any]):
        """Mark a job as completed."""
        result = sanitize_job_result(result)
        with self.lock:
            if job_id not in self.jobs:
                return
            job = self.jobs[job_id]
            if job.is_terminal():
                self.logger.info("[%s] Ignoring late completion for terminal job", job_id)
                return
            job.set_result(result)
            self._record_transition(
                job,
                native_status=PlatformJobStatus.SUCCEEDED.value,
                legacy_status=LegacyJobStatus.COMPLETED,
                message="Completed",
            )
            if job_id in self.running:
                del self.running[job_id]
            base_time = job.started_at or job.start_time
            if job.end_time:
                duration = (job.end_time - base_time).total_seconds()
            else:
                duration = (_utcnow() - base_time).total_seconds()
            result["processing_time_seconds"] = duration
            if self.job_db:
                self.job_db.complete_job(job_id, result)
            self._release_resources(job_id)
            self.logger.info("[%s] Job completed successfully (duration: %.2fs)", job_id, duration)
        # W28C-1722: populate the terminal-result cache for a fast-path-registered job.
        try:
            from src.cache import sql_fastpath

            sql_fastpath.populate_on_complete(job_id, result)
        except Exception:
            pass

    def fail_job(self, job_id: str, error: str, result: Optional[dict[str, Any]] = None):
        """Mark a job as failed, timed out, cancelled, or dead-lettered."""
        error = sanitize_job_result(error)
        result = sanitize_job_result(result) if result else None
        with self.lock:
            if job_id not in self.jobs:
                return
            job = self.jobs[job_id]
            if job.is_terminal():
                self.logger.info("[%s] Ignoring late failure for terminal job", job_id)
                return

            lowered = str(error or "").lower()
            if "cancel" in lowered:
                native_status = PlatformJobStatus.CANCELLED.value
                legacy_status = LegacyJobStatus.CANCELLED
            elif "timed out" in lowered or "timeout" in lowered:
                native_status = PlatformJobStatus.TIMEOUT.value
                legacy_status = LegacyJobStatus.FAILED
            elif "after" in lowered and "attempt" in lowered:
                native_status = _STATUS_DEAD_LETTERED
                legacy_status = LegacyJobStatus.FAILED
            else:
                native_status = PlatformJobStatus.FAILED.value
                legacy_status = LegacyJobStatus.FAILED

            job.status = legacy_status
            job.native_status = native_status
            job.error = error
            job.end_time = _utcnow()
            if result:
                result = sanitize_job_result(result)
                job.result = result
            self._record_transition(
                job,
                native_status=native_status,
                legacy_status=legacy_status,
                message=error,
                error=error,
            )
            if job_id in self.running:
                del self.running[job_id]
            if self.job_db:
                self.job_db.fail_job(job_id, error, result)
            self._release_resources(job_id)
            self.logger.info("[%s] Job failed: %s", job_id, error)

    def archive_job(self, job_id: str, reason: str = "Archived") -> bool:
        """Archive a terminal job while preserving its lifecycle history."""
        with self.lock:
            job = self.get_job(job_id)
            if job is None:
                return False
            self._record_transition(
                job,
                native_status=_STATUS_ARCHIVED,
                legacy_status=LegacyJobStatus.FAILED,
                message=reason,
            )
            if self.job_db:
                self.job_db.archive_job(job_id, reason)
            self._release_resources(job_id)
            self.logger.info("[%s] Job archived: %s", job_id, reason)
            return True

    def stop_job(self, job_id: str):
        """Stop a running job."""
        with self.lock:
            if job_id not in self.jobs:
                return
            job = self.jobs[job_id]
            if job.status == LegacyJobStatus.RUNNING:
                job.status = LegacyJobStatus.STOPPED
                job.native_status = PlatformJobStatus.CANCELLED.value
                if job_id in self.running:
                    del self.running[job_id]
                self._record_transition(
                    job,
                    native_status=PlatformJobStatus.CANCELLED.value,
                    legacy_status=LegacyJobStatus.STOPPED,
                    message="Stopped by user",
                    error="Stopped by user",
                )
                if self.job_db:
                    self.job_db.stop_job(job_id)
                self._release_resources(job_id)
                self.logger.info("[%s] Job stopped by user", job_id)

    def update_progress(self, job_id: str, message: str):
        """Update progress and infer retry/blocking transitions."""
        if job_id not in self.jobs:
            return
        job = self.jobs[job_id]
        if job.is_terminal():
            return
        inferred_native, inferred_legacy = _status_from_progress_message(message)
        next_run_at = None
        if inferred_native == PlatformJobStatus.RETRY_WAIT.value:
            next_run_at = _utcnow() + timedelta(seconds=self._job_backoff_seconds)
            job.next_run_at = next_run_at
        elif inferred_native == _STATUS_BLOCKED:
            job.next_run_at = None
        if inferred_native and inferred_legacy:
            self._record_transition(
                job,
                native_status=inferred_native,
                legacy_status=LegacyJobStatus(inferred_legacy),
                message=message,
                next_run_at=next_run_at,
            )
        else:
            job.update_progress(message)
        if self.job_db:
            self.job_db.update_job_progress(job_id, message, native_status=inferred_native)

    def create_lifecycle_evidence_job(
        self,
        *,
        outcome: str,
        job_type: str = "query",
        label: Optional[str] = None,
        request_metadata: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Create a deterministic current-run lifecycle job through runtime transitions.

        This is a test-gated evidence helper used by W28A-692. It intentionally
        uses the public runtime/store lifecycle path instead of post-hoc database
        mutation so the resulting job rows carry normal lifecycle history,
        request metadata, and audit transitions.
        """
        outcome = str(outcome or "").strip().lower()
        job_type = str(job_type or "query").strip().lower()
        if outcome not in {"succeeded", "failed", "retry_wait", "cancelled", "running"}:
            raise ValueError("outcome must be one of succeeded, failed, retry_wait, cancelled, running")
        if job_type not in {"query", "context_rebuild", "explain"}:
            raise ValueError("job_type must be one of query, context_rebuild, explain")

        label_text = str(label or f"W28A-692 {outcome}").strip()
        if job_type == "context_rebuild":
            question = f"Rebuild context for W28A-692 lifecycle proof: {label_text}"
        elif job_type == "explain":
            question = f"Explain W28A-692 lifecycle proof: {label_text}"
        else:
            question = f"W28A-692 lifecycle proof query: {label_text}"

        job_id = self.create_job(
            question,
            format_preference="json",
            use_history=False,
            request_metadata=request_metadata,
        )
        worker_name = f"w28a-692-{outcome}"
        if not self.start_job(job_id, worker_name):
            raise RuntimeError(f"Could not start lifecycle evidence job {job_id}")

        result = {
            "answer": f"W28A-692 deterministic lifecycle proof outcome={outcome} type={job_type}",
            "sql_query": "select 1 as w28a_692_lifecycle_proof",
            "data": [{"outcome": outcome, "job_type": job_type, "label": label_text}],
            "input_tokens": 1,
            "output_tokens": 1,
            "recommendations": [],
        }

        if outcome == "succeeded":
            self.complete_job(job_id, result)
        elif outcome == "failed":
            self.fail_job(job_id, f"W28A-692 deterministic failed outcome: {label_text}", result)
        elif outcome == "cancelled":
            if not self.cancel_job(job_id):
                raise RuntimeError(f"Could not cancel lifecycle evidence job {job_id}")
        elif outcome == "retry_wait":
            retry_at = _utcnow() + timedelta(seconds=self._job_backoff_seconds)
            reason = f"W28A-692 deterministic retry wait outcome: {label_text} retry attempt 1/3"
            with self.lock:
                job = self.get_job(job_id)
                if job is None:
                    raise RuntimeError(f"Lifecycle evidence job disappeared: {job_id}")
                self._record_transition(
                    job,
                    native_status=PlatformJobStatus.RETRY_WAIT.value,
                    legacy_status=LegacyJobStatus.RETRY,
                    message=reason,
                    next_run_at=retry_at,
                )
                if job_id in self.running:
                    del self.running[job_id]
                if job_id not in self.queue:
                    self.queue.append(job_id)
            if self.job_db:
                self.job_db.retry_wait_job(job_id, next_run_at=retry_at, reason=reason)
            self._release_resources(job_id)

        job = self.get_job(job_id)
        if job is None:
            raise RuntimeError(f"Lifecycle evidence job not found after transition: {job_id}")
        snapshot = job.to_dict()
        return {
            "job_id": job_id,
            "guid": snapshot.get("guid"),
            "outcome": outcome,
            "job_type": job_type,
            "label": label_text,
            "source_path": "CloudDogJobsRuntime.create_lifecycle_evidence_job",
            "status": snapshot.get("status"),
            "native_status": snapshot.get("native_status"),
            "request_source": snapshot.get("request_source"),
            "request_auth_identity": snapshot.get("request_auth_identity"),
            "lifecycle_history": snapshot.get("lifecycle_history"),
            "snapshot": snapshot,
        }

    def sync_running_jobs_from_store(self) -> None:
        """Reconcile in-memory jobs with persisted terminal states."""
        if not self.job_db:
            return
        with self.lock:
            for job_id, job in list(self.jobs.items()):
                if job.status != LegacyJobStatus.RUNNING:
                    continue
                persisted = self.job_db.get_job(job_id)
                if not persisted:
                    continue
                persisted_status = str(persisted.get("status") or "")
                persisted_native_status = str(persisted.get("native_status") or "")
                if persisted_status == LegacyJobStatus.RUNNING.value and persisted_native_status == PlatformJobStatus.RUNNING.value:
                    continue
                try:
                    job.status = LegacyJobStatus(persisted_status)
                except ValueError:
                    job.status = LegacyJobStatus.FAILED
                job.native_status = persisted_native_status or PlatformJobStatus.FAILED.value
                job.error = persisted.get("error")
                if job_id in self.running:
                    del self.running[job_id]
                self._release_resources(job_id)

    def get_stats(self) -> dict[str, Any]:
        """Return current runtime statistics."""
        with self.lock:
            return {
                "total_jobs": len(self.jobs),
                "running": len(self.running),
                "pending": len(self.queue),
                "max_concurrent": self.max_concurrent,
                "resources": self.resource_pool.utilisation(),
                "jobs": [job.to_dict() for job in self.jobs.values()],
            }


JobStatus = LegacyJobStatus
JobState = SQLAgentJobState
JobManager = CloudDogJobsRuntime
JobDB = CloudDogJobsStore
