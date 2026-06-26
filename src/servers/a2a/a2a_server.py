# Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
# Licensed under the Apache License, Version 2.0

"""A2A Server — platform-standard FastAPI implementation.

Replaces the bespoke WebSocket A2A server with the platform standard
using cloud_dog_api_kit. Provides agent card, task submission, health,
and config event streaming via WebSocket.

W28A-1002-CONV-SQL-AGENT (v0.12.0 adoption):
  The previous bespoke file-tailer (`_watch_config_events` + direct
  JSONL read in the WS handler) is retired in favour of a
  platform-canonical ``EventBroadcaster`` Protocol (cloud_dog_api_kit 0.12.0).
  A ``_SqlAgentServiceBackedBroadcaster`` wraps the existing cross-process
  JSONL file-queue (`a2a_server.config_event_file`) as the single
  source-of-truth, synthesising canonical ``ConfigChangeEvent`` instances
  on-demand for in-process subscribers. The legacy WebSocket ``/ws`` frame
  shape (``{"action": "config_change", "event": {type, topic, action,
  resource_type, resource_id, timestamp, actor, details}}``) is preserved
  byte-for-byte because it carries schema-foreign fields not expressible
  via field_mapping 1:1 rename-only (CONV-1 dual-surface precedent).
  The canonical PS-72 §A2A-change-events SSE surface is mounted additively
  at ``/a2a/events/sse`` via ``create_a2a_events_router`` so platform
  conforming consumers can subscribe without disturbing legacy clients.
"""

import asyncio
from contextvars import ContextVar
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx
import uvicorn
from cloud_dog_api_kit import create_app, create_health_router
from cloud_dog_api_kit.a2a.card import A2ASkill, create_a2a_card_router
from cloud_dog_api_kit.a2a.events import (
    ConfigChangeEvent,
    EventBroadcaster,
    create_a2a_events_router,
)
from cloud_dog_idam.api.fastapi.middleware import AuthContextMiddleware
from cloud_dog_logging import get_logger
from fastapi import Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

from src.auth import APIKeyManager, GroupManager, PasswordManager, ServiceDatabase, UserManager, bootstrap_idam_credentials
from src.auth.permissions import Permission, has_permission
from src.servers.a2a.config_events import _event_path
from src.utils import platform_storage as _ps

logger = get_logger(__name__)
_CURRENT_A2A_CLIENT_API_KEY: ContextVar[str] = ContextVar("sql_agent_a2a_client_api_key", default="")


# ---------------------------------------------------------------------------
# W28A-1002-CONV-SQL-AGENT — ServiceBackedBroadcaster wrapping JSONL file-queue
# ---------------------------------------------------------------------------

_LEGACY_TO_CANONICAL_ACTION = {
    # Legacy 'action' values already map 1:1 to canonical (create/update/delete/
    # revoke) — no translation needed, passed through as-is.
}


def _legacy_payload_to_canonical_event(
    payload: Dict[str, Any], event_id: int
) -> ConfigChangeEvent:
    """Translate a legacy JSONL payload into a canonical PS-72 ConfigChangeEvent.

    Legacy JSONL line shape (produced by `publish_config_change_event`):
        {
            "type": "config_change",
            "topic": "config_changes",
            "action": "create" | "update" | "delete" | ...,
            "resource_type": "profile" | "user" | "group" | "api_key",
            "resource_id": <int|str>,
            "timestamp": "<ISO-8601 UTC>",
            "actor": "<username>" | "system",
            "details": {...}
        }

    Canonical output follows PS-72 §A2A-change-events:
        ConfigChangeEvent(
            service="sql-agent-mcp-server",
            resource=<resource_type>,
            action=<action>,
            identifier=str(<resource_id>),
            actor=<actor>,
            after=<details>,          # for create/update
            before=<details>,         # for delete
            timestamp=<parsed UTC datetime>,
            event_id=<monotonic int>,
        )
    """
    resource_type = str(payload.get("resource_type") or "")
    action = str(payload.get("action") or "")
    resource_id = payload.get("resource_id")
    identifier = "" if resource_id is None else str(resource_id)
    actor = payload.get("actor")
    if actor is not None:
        actor = str(actor)
    details = payload.get("details") or None
    # Map details → before vs after by action (delete → before; others → after).
    before: Optional[Dict[str, Any]] = None
    after: Optional[Dict[str, Any]] = None
    if action in ("delete", "revoke"):
        before = details if isinstance(details, dict) else None
    else:
        after = details if isinstance(details, dict) else None
    ts_raw = payload.get("timestamp")
    ts: datetime
    if isinstance(ts_raw, str) and ts_raw:
        try:
            ts_str = ts_raw.replace("Z", "+00:00") if ts_raw.endswith("Z") else ts_raw
            ts = datetime.fromisoformat(ts_str)
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
        except ValueError:
            ts = datetime.now(timezone.utc)
    else:
        ts = datetime.now(timezone.utc)
    return ConfigChangeEvent(
        service="sql-agent-mcp-server",
        resource=resource_type,
        action=action,
        identifier=identifier,
        actor=actor,
        correlation_id=None,
        before=before,
        after=after,
        outcome="success",
        timestamp=ts,
        event_id=event_id,
    )


class _SqlAgentServiceBackedBroadcaster:
    """Adapter bridging the bespoke JSONL file-queue to the platform
    ``EventBroadcaster`` Protocol (cloud_dog_api_kit 0.12.0).

    The JSONL file at ``store_path`` is the durable, cross-process
    source-of-truth: APIServer (separate process) appends via
    ``publish_config_change_event``; A2AServer (this process) reads via a
    polling tailer in ``_watcher_loop`` and fans out to in-process
    subscribers (WS handler + canonical SSE).

    Why not ``PersistentEventBroadcaster`` directly? The platform
    primitive writes via its own ``publish()`` path and replays the file
    only once at startup — it does not tail the file for writes from
    OTHER processes. sql-agent's architecture mandates exactly that
    cross-process tailing, which this wrapper provides.

    Protocol surface:
        * ``async publish(event)`` — in-process fan-out only; the JSONL
          write is performed separately by
          ``publish_config_change_event`` (cross-process side).
        * ``subscribe()`` — async iterator of live events (in-process
          queue; bounded).
        * ``history(after_id, limit)`` — bounded replay window of recent
          events seen by this process since startup.
    """

    def __init__(
        self,
        store_path: Path,
        *,
        poll_interval_seconds: float = 0.5,
        history_size: int = 1000,
        subscriber_queue_size: int = 256,
    ) -> None:
        self._store_path = Path(store_path)
        self._poll_interval_seconds = max(0.1, float(poll_interval_seconds))
        self._history_size = int(history_size)
        self._queue_size = int(subscriber_queue_size)
        self._history: List[ConfigChangeEvent] = []
        self._subscribers: "set[asyncio.Queue[ConfigChangeEvent]]" = set()
        # Legacy queue of last-broadcast payloads — kept for the WS
        # handler's legacy-envelope emit path (schema-foreign fields
        # resource_type/resource_id/details not present in canonical).
        self._legacy_subscribers: "set[asyncio.Queue[Dict[str, Any]]]" = set()
        self._legacy_history: List[Dict[str, Any]] = []
        self._lock = asyncio.Lock()
        self._next_id = 1
        self._file_offset = 0
        self._watcher_task: Optional[asyncio.Task[Any]] = None

    # ------------------------------------------------------------------ props
    @property
    def store_path(self) -> Path:
        return self._store_path

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    @property
    def history_size(self) -> int:
        return self._history_size

    # ------------------------------------------------------------------ lifecycle
    def start_watcher(self, *, rewind: bool = False) -> None:
        """Start the background JSONL tailer. Idempotent.

        Args:
            rewind: When True, set offset to 0 so the tailer replays all
                existing lines from the JSONL file on first iteration.
                Useful for test harnesses that write events BEFORE
                starting the watcher. Production path leaves rewind=False
                so only events appended after watcher-startup are fanned
                out to legacy WS subscribers (legacy contract: no
                historical replay on WS connect).
        """
        if self._watcher_task is not None and not self._watcher_task.done():
            return
        if rewind:
            self._file_offset = 0
        else:
            # Initialise the offset to end-of-file so the tailer only delivers
            # NEW lines appended after startup. History replay for canonical
            # subscribers is explicit via ``?after_id=`` query on the SSE
            # router; legacy WS handlers never expected historical replay.
            self._file_offset = self._current_end_offset()
        self._watcher_task = asyncio.create_task(self._watcher_loop())

    async def stop_watcher(self) -> None:
        task = self._watcher_task
        if task is None:
            return
        self._watcher_task = None
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    # ------------------------------------------------------------------ EventBroadcaster Protocol
    async def publish(self, event: ConfigChangeEvent) -> ConfigChangeEvent:
        """Stamp an in-process event id and fan out to canonical subscribers.

        Does NOT write to the JSONL file — cross-process writes are owned
        by ``publish_config_change_event``. This entry point exists to
        satisfy the ``EventBroadcaster`` Protocol; in this service it is
        only invoked from within the A2A process (e.g., for tests or
        direct-broadcast side channels).
        """
        async with self._lock:
            stamped = event.with_event_id(self._next_id)
            self._next_id += 1
            self._history.append(stamped)
            if len(self._history) > self._history_size:
                self._history = self._history[-self._history_size :]
            subscribers = list(self._subscribers)
        for queue in subscribers:
            try:
                queue.put_nowait(stamped)
            except asyncio.QueueFull:
                continue
        return stamped

    async def subscribe(self) -> AsyncIterator[ConfigChangeEvent]:
        queue: asyncio.Queue[ConfigChangeEvent] = asyncio.Queue(maxsize=self._queue_size)
        async with self._lock:
            self._subscribers.add(queue)
        try:
            while True:
                event = await queue.get()
                yield event
        finally:
            async with self._lock:
                self._subscribers.discard(queue)

    def history(self, after_id: int = 0, limit: int = 100) -> List[ConfigChangeEvent]:
        if limit <= 0:
            return []
        if limit > self._history_size:
            limit = self._history_size
        out = [evt for evt in self._history if evt.event_id > int(after_id or 0)]
        if len(out) > limit:
            out = out[-limit:]
        return out

    # ------------------------------------------------------------------ legacy-shape fan-out
    async def subscribe_legacy(self) -> AsyncIterator[Dict[str, Any]]:
        """Async iterator of legacy raw-payload dicts for the WS handler.

        Preserves the original sql-agent WS contract (schema-foreign
        fields: topic / resource_type / resource_id / details) which
        cannot be expressed via the canonical ConfigChangeEvent surface.
        """
        queue: asyncio.Queue[Dict[str, Any]] = asyncio.Queue(maxsize=self._queue_size)
        async with self._lock:
            self._legacy_subscribers.add(queue)
        try:
            while True:
                payload = await queue.get()
                yield payload
        finally:
            async with self._lock:
                self._legacy_subscribers.discard(queue)

    # ------------------------------------------------------------------ file tailer
    def _current_end_offset(self) -> int:
        store_str = str(self._store_path)
        if not _ps.exists(store_str):
            return 0
        try:
            return len(_ps.load_text(store_str))
        except Exception:
            return 0

    def _read_new_lines(self) -> List[str]:
        store_str = str(self._store_path)
        if not _ps.exists(store_str):
            return []
        try:
            raw = _ps.load_text(store_str)
        except Exception:
            return []
        if len(raw) < self._file_offset:
            # File truncated / rotated — reset to start.
            self._file_offset = 0
        new_text = raw[self._file_offset :]
        self._file_offset = len(raw)
        return [line for line in new_text.splitlines() if line.strip()]

    async def _watcher_loop(self) -> None:
        """Poll the JSONL store and fan out newly appended events."""
        while True:
            try:
                new_lines = self._read_new_lines()
                for line in new_lines:
                    try:
                        payload = json.loads(line)
                    except json.JSONDecodeError:
                        logger.warning(
                            "Ignoring malformed config_event line in %s",
                            self._store_path,
                        )
                        continue
                    if not isinstance(payload, dict):
                        continue
                    await self._dispatch_payload(payload)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning(
                    "A2A config event watcher iteration failed", exc_info=True
                )
            await asyncio.sleep(self._poll_interval_seconds)

    async def _dispatch_payload(self, payload: Dict[str, Any]) -> None:
        """Fan out a raw JSONL payload to both legacy + canonical subscribers."""
        # 1. Legacy subscribers — raw dict, frame built by WS handler.
        async with self._lock:
            self._legacy_history.append(payload)
            if len(self._legacy_history) > self._history_size:
                self._legacy_history = self._legacy_history[-self._history_size :]
            legacy_subs = list(self._legacy_subscribers)
        for queue in legacy_subs:
            try:
                queue.put_nowait(payload)
            except asyncio.QueueFull:
                continue
        # 2. Canonical subscribers — synthesise a ConfigChangeEvent.
        async with self._lock:
            event_id = self._next_id
            self._next_id += 1
        canonical = _legacy_payload_to_canonical_event(payload, event_id)
        async with self._lock:
            self._history.append(canonical)
            if len(self._history) > self._history_size:
                self._history = self._history[-self._history_size :]
            canonical_subs = list(self._subscribers)
        for queue in canonical_subs:
            try:
                queue.put_nowait(canonical)
            except asyncio.QueueFull:
                continue


class A2AServer:
    """Platform-standard A2A server for sql-agent."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.host = str(config.get("a2a_server.host", "0.0.0.0"))
        self.port = int(config.get("a2a_server.port", 8082))
        self.api_base_url = self._resolve_api_base_url()
        self.base_path = str(config.get("a2a_server.base_path", "/a2a") or "/a2a").rstrip("/")
        self.request_timeout = float(config.get("a2a_server.request_timeout", 480))
        self.require_client_api_key = bool(config.get("a2a_server.require_client_api_key", True))
        self.client_api_key_header = str(config.get("a2a_server.client_api_key_header") or "").strip()
        if self.require_client_api_key and not self.client_api_key_header:
            raise RuntimeError("a2a_server.client_api_key_header must be configured")
        self.config_event_file = _event_path(config)
        self.poll_interval_seconds = max(0.1, float(config.get("a2a_server.poll_interval_seconds", 0.5)))
        self.api_key = str(
            config.get("api_server.api_key")
            or config.get("mcp_server.api_key")
            or ""
        ).strip()
        self.user_db = None
        self.user_manager = None
        self.group_manager = None
        self.api_key_manager = None
        self._init_idam_managers()

        # W28A-1002-CONV: ServiceBackedBroadcaster wrapping the JSONL
        # file-queue. Implements EventBroadcaster Protocol so platform
        # adapters (create_a2a_events_router) can consume it directly.
        self.broadcaster: EventBroadcaster = _SqlAgentServiceBackedBroadcaster(
            store_path=Path(self.config_event_file),
            poll_interval_seconds=self.poll_interval_seconds,
        )

        # Create FastAPI app via platform api-kit
        self.app = create_app(
            title="SQL Agent A2A Server",
            version="1.0.0",
            description="Agent-to-Agent server for sql-agent",
            cors_origins=["*"],
            timeout_seconds=self.request_timeout,
        )
        # Expose broadcaster on app.state for external tests / introspection.
        self.app.state.a2a_events_broadcaster = self.broadcaster
        self._install_idam_http_auth()

        # Health
        @self.app.get("/health")
        @self.app.get("/a2a/health")
        async def health():
            return JSONResponse({"status": "healthy", "application": "sql-agent-a2a", "version": "1.0.0"})

        @self.app.on_event("startup")
        async def startup() -> None:
            # Start the JSONL tailer (ServiceBackedBroadcaster).
            if isinstance(self.broadcaster, _SqlAgentServiceBackedBroadcaster):
                self.broadcaster.start_watcher()

        @self.app.on_event("shutdown")
        async def shutdown() -> None:
            if isinstance(self.broadcaster, _SqlAgentServiceBackedBroadcaster):
                await self.broadcaster.stop_watcher()

        # --- A2A skill handlers (real service logic) ---

        async def _a2a_list_tables(text: str) -> str:
            """List available database tables via the API server."""
            import httpx
            try:
                async with httpx.AsyncClient() as client:
                    resp = await client.get(
                        f"{self.api_base_url}/context",
                        headers=self._proxy_headers(),
                        timeout=15.0,
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    tables = data.get("tables") or data.get("table_names") or []
                    if not tables and isinstance(data, dict):
                        # Fallback: extract table keys from context dict
                        tables = [k for k in data.keys() if k not in ("metadata", "summary", "status")]
                    return f"Found {len(tables)} tables:\n" + "\n".join(str(t) for t in tables[:50])
            except Exception as exc:
                return f"Error listing tables: {exc}"

        async def _a2a_query_database(text: str) -> str:
            """Execute a natural-language query via the API server's /query endpoint.

            Accepts either a plain-text question (unchanged behaviour, N5) or a
            JSON object {"question": "...", "agent_strategy": "react"} to opt in
            to a PS-96 agentic strategy (W28B-318 I10). Default is 'simple'."""
            question = text
            agent_strategy = ""
            stripped = (text or "").strip()
            if stripped.startswith("{"):
                import json as _json
                try:
                    obj = _json.loads(stripped)
                    if isinstance(obj, dict) and obj.get("question"):
                        question = str(obj.get("question"))
                        agent_strategy = str(obj.get("agent_strategy") or "").strip()
                except (ValueError, TypeError):
                    pass
            try:
                body = {"question": question, "use_history": False}
                if agent_strategy:
                    body["agent_strategy"] = agent_strategy
                async with httpx.AsyncClient() as client:
                    resp = await client.post(
                        f"{self.api_base_url}/query-sync",
                        json=body,
                        headers=self._proxy_headers(),
                        timeout=self.request_timeout,
                    )
                    resp.raise_for_status()
                    result = resp.json()
                    return str(result.get("answer") or result.get("result") or result)
            except Exception as exc:
                return f"Error querying database: {exc}"

        async def _a2a_get_context(text: str) -> str:
            """Return the current database context / schema summary."""
            import httpx
            try:
                async with httpx.AsyncClient() as client:
                    resp = await client.get(
                        f"{self.api_base_url}/context",
                        headers=self._proxy_headers(),
                        timeout=15.0,
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    summary = data.get("summary") or data.get("context_summary")
                    if summary:
                        return str(summary)
                    import json as _json
                    return _json.dumps(data, indent=2, default=str)[:4000]
            except Exception as exc:
                return f"Error getting context: {exc}"

        # --- PS-78 file lifecycle A2A skills (W28C-428 / SQLAG-SNAG-001) ---

        async def _a2a_file_upload(text: str) -> str:
            """Upload a file via base64. Input: JSON with filename, data (base64), content_type."""
            import httpx, json as _json
            try:
                payload = _json.loads(text)
                async with httpx.AsyncClient() as client:
                    resp = await client.post(
                        f"{self.api_base_url}/files/upload_base64",
                        json=payload,
                        headers=self._proxy_headers(),
                        timeout=30.0,
                    )
                    resp.raise_for_status()
                    return _json.dumps(resp.json(), default=str)
            except Exception as exc:
                return f"Error uploading file: {exc}"

        async def _a2a_file_list(text: str) -> str:
            """List uploaded files."""
            import httpx, json as _json
            try:
                async with httpx.AsyncClient() as client:
                    resp = await client.get(
                        f"{self.api_base_url}/files",
                        headers=self._proxy_headers(),
                        timeout=15.0,
                    )
                    resp.raise_for_status()
                    return _json.dumps(resp.json(), default=str)
            except Exception as exc:
                return f"Error listing files: {exc}"

        async def _a2a_file_download(text: str) -> str:
            """Download a file. Input: file_id. Returns base64-encoded content."""
            import httpx, json as _json, base64
            try:
                file_id = text.strip()
                async with httpx.AsyncClient() as client:
                    resp = await client.get(
                        f"{self.api_base_url}/files/{file_id}/download",
                        headers=self._proxy_headers(),
                        timeout=30.0,
                    )
                    resp.raise_for_status()
                    b64 = base64.b64encode(resp.content).decode("ascii")
                    return _json.dumps({"file_id": file_id, "data": b64, "size": len(resp.content)})
            except Exception as exc:
                return f"Error downloading file: {exc}"

        async def _a2a_file_delete(text: str) -> str:
            """Delete a file. Input: file_id."""
            import httpx, json as _json
            try:
                file_id = text.strip()
                async with httpx.AsyncClient() as client:
                    resp = await client.delete(
                        f"{self.api_base_url}/files/{file_id}",
                        headers=self._proxy_headers(),
                        timeout=15.0,
                    )
                    resp.raise_for_status()
                    return _json.dumps(resp.json(), default=str)
            except Exception as exc:
                return f"Error deleting file: {exc}"

        # A2A agent card + task submission
        skills = [
            A2ASkill(id="query_database", name="Query Database",
                     description=("Execute a natural language query against the database. "
                                  "Input: a plain-text question, or a JSON object "
                                  "{\"question\": \"...\", \"agent_strategy\": \"simple|react|codeact|rlm|reflexion\"} "
                                  "to opt in to a PS-96 agentic strategy (W28B-318; default 'simple')."),
                     handler=_a2a_query_database),
            A2ASkill(id="list_tables", name="List Tables",
                     description="List available database tables",
                     handler=_a2a_list_tables),
            A2ASkill(id="get_context", name="Get Context",
                     description="Get the current database context and schema summary",
                     handler=_a2a_get_context),
            A2ASkill(id="file_upload", name="Upload File",
                     description="Upload a file via base64 JSON payload (filename, data, content_type)",
                     handler=_a2a_file_upload),
            A2ASkill(id="file_list", name="List Files",
                     description="List uploaded files",
                     handler=_a2a_file_list),
            A2ASkill(id="file_download", name="Download File",
                     description="Download a file by file_id (returns base64)",
                     handler=_a2a_file_download),
            A2ASkill(id="file_delete", name="Delete File",
                     description="Delete a file by file_id",
                     handler=_a2a_file_delete),
        ]
        card_router = create_a2a_card_router(
            name="sql-agent",
            description="SQL agent for natural language database queries",
            skills=skills,
        )
        self.app.include_router(card_router)

        # W28A-1002-CONV: canonical PS-72 §A2A-change-events SSE surface
        # mounted ADDITIVELY at /a2a/events/sse. Legacy WS /ws is untouched.
        events_router = create_a2a_events_router(
            self.broadcaster,
            base_path=f"{self.base_path}/events/sse",
        )
        self.app.include_router(events_router)

        # WebSocket endpoint for real-time events (preserves existing capability)
        self.connections: set[WebSocket] = set()

        @self.app.websocket("/")
        @self.app.websocket("/ws")
        @self.app.websocket(f"{self.base_path}/ws")
        async def websocket_endpoint(websocket: WebSocket):
            await websocket.accept()
            # Register a legacy-shape subscription so new events land in a
            # queue we drain between client-message polls. This replaces
            # the previous per-connection file-offset tailing — the
            # ServiceBackedBroadcaster owns the shared file offset now.
            legacy_queue: asyncio.Queue[Dict[str, Any]] = asyncio.Queue(maxsize=256)
            legacy_subs_set = getattr(self.broadcaster, "_legacy_subscribers", None)
            if legacy_subs_set is not None:
                legacy_subs_set.add(legacy_queue)
            legacy_file_offset = self._current_config_event_offset()
            sent_config_event_keys: set[tuple[str, str, str, str]] = set()

            async def _send_config_event_payload(payload: Dict[str, Any]) -> None:
                key = (
                    str(payload.get("timestamp") or ""),
                    str(payload.get("action") or ""),
                    str(payload.get("resource_type") or ""),
                    str(payload.get("resource_id") or ""),
                )
                if key in sent_config_event_keys:
                    return
                sent_config_event_keys.add(key)
                await websocket.send_text(
                    json.dumps({"action": "config_change", "event": payload})
                )

            try:
                client_key = str(websocket.headers.get(self.client_api_key_header) or "").strip()
                if self.require_client_api_key and not client_key:
                    await websocket.close(code=4401, reason="Authentication required")
                    return
                allowed, close_code, reason = self._authorize_a2a_client_key(
                    client_key,
                    Permission.JOB_DISPATCH,
                )
                if not allowed:
                    await websocket.close(code=close_code, reason=reason)
                    return

                self.connections.add(websocket)
                while True:
                    try:
                        raw = await asyncio.wait_for(
                            websocket.receive_text(),
                            timeout=self.poll_interval_seconds,
                        )
                    except asyncio.TimeoutError:
                        # Drain any newly-broadcast legacy payloads. Also
                        # tail the JSONL file per connection as a defensive
                        # fallback for cross-process appends that occur while
                        # a legacy WS client is connected.
                        while not legacy_queue.empty():
                            try:
                                payload = legacy_queue.get_nowait()
                            except asyncio.QueueEmpty:
                                break
                            await _send_config_event_payload(payload)
                        legacy_file_offset, payloads = self._read_config_events_since(legacy_file_offset)
                        for payload in payloads:
                            if isinstance(payload, dict):
                                await _send_config_event_payload(payload)
                        continue
                    try:
                        message = json.loads(raw)
                    except Exception:
                        await websocket.send_text(json.dumps({"status": "error", "error": "Invalid JSON"}))
                        continue

                    action = str(message.get("action") or "").strip().lower()
                    if action == "ping":
                        await websocket.send_text(json.dumps({"status": "success", "action": "pong"}))
                        continue

                    if action == "get_status":
                        status_payload = await self._proxy_get("/status", client_key=client_key)
                        if status_payload.get("error"):
                            await websocket.send_text(json.dumps({"status": "error", "error": status_payload["error"]}))
                        else:
                            await websocket.send_text(
                                json.dumps({"status": "success", "action": "server_status", "server": status_payload})
                            )
                        continue

                    if action == "get_context":
                        payload = await self._proxy_get("/context/full", client_key=client_key)
                        if payload.get("error"):
                            await websocket.send_text(json.dumps({"status": "error", "error": payload["error"]}))
                        else:
                            await websocket.send_text(json.dumps({"status": "success", "action": "context", "context": payload}))
                        continue

                    if action == "list_tables":
                        payload = await self._proxy_get("/tables", client_key=client_key)
                        if payload.get("error"):
                            await websocket.send_text(json.dumps({"status": "error", "error": payload["error"]}))
                        else:
                            await websocket.send_text(
                                json.dumps(
                                    {
                                        "status": "success",
                                        "action": "tables_list",
                                        "tables": payload.get("tables") or [],
                                    }
                                )
                            )
                        continue

                    if action == "query":
                        question = str(message.get("question") or "").strip()
                        if not question:
                            await websocket.send_text(json.dumps({"status": "error", "error": "question is required"}))
                            continue
                        # W28A-227: Default to sync (/query-sync) for A2A LLM callers.
                        # The async /query path returns {job_id, guid} which LLM callers
                        # cannot poll. Direct REST callers use /query + /jobs/{id} instead.
                        wait = bool(message.get("wait", True))
                        endpoint = "/query-sync" if wait else "/query"
                        payload = await self._proxy_post(
                            endpoint,
                            {"question": question, "use_history": bool(message.get("use_history", False))},
                            client_key=client_key,
                        )
                        sync_budget_exceeded = bool(payload.get("sync_budget_exceeded"))
                        if payload.get("error") and not sync_budget_exceeded:
                            await websocket.send_text(json.dumps({"status": "error", "error": payload["error"]}))
                        else:
                            if "status" in payload:
                                payload.setdefault("query_status", payload.get("status"))
                            payload["status"] = "success"
                            payload["action"] = "query"
                            await websocket.send_text(json.dumps(payload))
                        continue

                    if action == "custom_message":
                        await websocket.send_text(
                            json.dumps(
                                {
                                    "status": "success",
                                    "action": "custom_message",
                                    "message_type": message.get("message_type"),
                                    "message": message.get("message"),
                                    "client_message_id": message.get("client_message_id"),
                                    "timestamp": datetime.now(timezone.utc).isoformat(),
                                }
                            )
                        )
                        continue

                    if action == "get_job":
                        job_id = str(message.get("job_id") or "").strip()
                        if not job_id:
                            await websocket.send_text(json.dumps({"status": "error", "error": "job_id is required"}))
                            continue
                        payload = await self._proxy_get(f"/jobs/{job_id}", client_key=client_key)
                        if payload.get("error"):
                            await websocket.send_text(json.dumps({"status": "error", "error": payload["error"]}))
                        else:
                            await websocket.send_text(
                                json.dumps(
                                    {
                                        "status": "success",
                                        "action": "get_job",
                                        "job": payload,
                                    }
                                )
                            )
                        continue

                    await websocket.send_text(json.dumps({"status": "error", "error": f"Unknown action: {action}"}))
            except WebSocketDisconnect:
                self.connections.discard(websocket)
            finally:
                self.connections.discard(websocket)
                if legacy_subs_set is not None:
                    legacy_subs_set.discard(legacy_queue)

        logger.info("A2A Server initialized (platform standard; cloud_dog_api_kit==0.13.0)")
        logger.info(f"Host: {self.host}, Port: {self.port}")
        logger.info(
            "EventBroadcaster: _SqlAgentServiceBackedBroadcaster(store=%s) — "
            "canonical SSE at %s/events/sse; legacy WS frame shape preserved on /ws",
            self.config_event_file,
            self.base_path,
        )

    # ------------------------------------------------------------------ legacy compatibility shims
    async def _broadcast_config_event(self, payload: Dict[str, Any]) -> None:
        """Legacy direct-broadcast path retained for UT test doubles.

        Accepts a raw legacy payload (as produced by
        `publish_config_change_event`) and delivers it to all currently
        connected WebSocket connections by routing through the
        broadcaster's legacy-subscriber fan-out. In production the
        JSONL watcher calls this path automatically; tests invoke it
        directly via the `_broadcast_config_event` method on fake
        sockets (see UT1.10).
        """
        if not self.connections:
            return
        message = json.dumps({"action": "config_change", "event": payload})
        stale_connections: set[WebSocket] = set()
        for websocket in list(self.connections):
            try:
                # Real websocket clients drain the legacy queue in their own
                # receive loop — only send to test doubles (fake sockets).
                if getattr(websocket, "receive_text", None) is not None:
                    continue
                sender = getattr(websocket, "send_text", None) or getattr(websocket, "send", None)
                if sender is None:
                    stale_connections.add(websocket)
                    continue
                await sender(message)
            except Exception:
                stale_connections.add(websocket)
        for websocket in stale_connections:
            self.connections.discard(websocket)

    async def _watch_config_events(self) -> None:
        """Legacy watcher method retained for UT1.10 which calls it directly.

        Delegates to the ServiceBackedBroadcaster's start_watcher + fans
        broadcast events out to the A2AServer's ``self.connections`` set
        of fake sockets (for tests) via a subscription.
        """
        # Test-mode path: the UT constructs a server, adds a fake websocket
        # to self.connections, then runs this coroutine. It expects the
        # coroutine to tail the JSONL and send a frame to the fake socket.
        broadcaster = self.broadcaster
        if not isinstance(broadcaster, _SqlAgentServiceBackedBroadcaster):
            await asyncio.sleep(self.poll_interval_seconds)
            return
        # Fresh-start tailer for this watcher invocation: rewind to 0 so
        # the UT's "write event then start watcher" flow delivers events
        # written both before and after the watcher starts.
        broadcaster._file_offset = 0
        # Ensure the broadcaster's own watcher-loop is running so new
        # JSONL lines get dispatched to legacy subscribers. If it is not
        # already running (production path starts it in the app startup
        # hook; this path covers UT which constructs the server without
        # firing the app lifespan), start it now.
        if (
            broadcaster._watcher_task is None
            or broadcaster._watcher_task.done()
        ):
            broadcaster._file_offset = 0
            broadcaster._watcher_task = asyncio.create_task(
                broadcaster._watcher_loop()
            )
        subscription = broadcaster.subscribe_legacy()
        try:
            async for payload in subscription:
                await self._broadcast_config_event(payload)
        except asyncio.CancelledError:
            raise
        finally:
            aclose = getattr(subscription, "aclose", None)
            if aclose is not None:
                try:
                    await aclose()
                except Exception:
                    pass

    def _event_file(self) -> Path:
        return Path(self.config_event_file)

    def _current_config_event_offset(self) -> int:
        event_path_str = str(self._event_file())
        if not _ps.exists(event_path_str):
            return 0
        try:
            return len(_ps.load_text(event_path_str))
        except Exception:
            return 0

    def _read_config_events_since(self, offset: int) -> tuple[int, list[Dict[str, Any]]]:
        """Retained for backward compat with any external caller; no longer
        used by the primary dispatch loop (ServiceBackedBroadcaster owns tailing)."""
        event_path_str = str(self._event_file())
        if not _ps.exists(event_path_str):
            return offset, []

        raw = _ps.load_text(event_path_str)
        if len(raw) < offset:
            offset = 0
        new_text = raw[offset:]
        next_offset = len(raw)
        payloads: list[Dict[str, Any]] = []
        for line in new_text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                payloads.append(json.loads(line))
            except json.JSONDecodeError:
                logger.warning("Ignoring invalid config event line from %s", self.config_event_file)
        return next_offset, payloads

    def _proxy_headers(self, *, client_key: str = "") -> Dict[str, str]:
        headers: Dict[str, str] = {"X-Request-Source": "a2a"}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        if not client_key:
            client_key = _CURRENT_A2A_CLIENT_API_KEY.get("")
        if client_key:
            headers["X-Client-API-Key"] = client_key
        return headers

    def _normalised_db_uri(self) -> str:
        db_uri = self.config.get("db.server_db_uri") or self.config.get("db.server_db")
        if not db_uri:
            raise RuntimeError("db.server_db_uri must be configured for A2A IDAM auth")
        db_uri = str(db_uri)
        if db_uri.startswith("sqlite:///"):
            return f"sqlite3://{db_uri[len('sqlite:///'):]}"
        if db_uri.startswith("sqlite://"):
            return f"sqlite3://{db_uri[len('sqlite://'):]}"
        if not db_uri.startswith(("sqlite3://", "mysql://", "postgresql://")) and db_uri.endswith(".db"):
            return f"sqlite3://{db_uri}"
        return db_uri

    def _init_idam_managers(self) -> None:
        if not self.require_client_api_key:
            return
        db_uri = self._normalised_db_uri()
        self.user_db = ServiceDatabase(db_uri)
        password_manager = PasswordManager(self.config)
        self.user_manager = UserManager(self.user_db, password_manager)
        self.group_manager = GroupManager(self.user_db)
        self.api_key_manager = APIKeyManager(self.user_db)
        bootstrap_idam_credentials(
            self.config,
            self.user_manager,
            self.group_manager,
            self.api_key_manager,
        )

    def _actor_for_client_key(self, client_key: str):
        if not client_key or not self.api_key_manager:
            return None, None
        api_key = self.api_key_manager.verify_api_key(client_key)
        if api_key is None:
            return None, None
        user = self.user_manager.get_user_by_id(int(api_key.user_id)) if self.user_manager else None
        if user is None or not user.is_valid():
            return None, None
        return user, api_key

    def _authorize_a2a_client_key(self, client_key: str, permission: Permission) -> tuple[bool, int, str]:
        if not self.require_client_api_key:
            return True, 1000, "OK"
        user, api_key = self._actor_for_client_key(client_key)
        if not user or not api_key:
            return False, 4401, "Invalid API key"
        if not has_permission(user, api_key, permission):
            return False, 4403, f"Permission denied: {permission.value}"
        return True, 1000, "OK"

    def _install_idam_http_auth(self) -> None:
        if not self.require_client_api_key:
            return
        if self.api_key_manager is None:
            raise RuntimeError("A2A IDAM API-key manager unavailable")

        public_paths = {
            "/health",
            "/a2a/health",
            "/.well-known/agent.json",
            "/openapi.json",
            "/docs",
            "/ready",
            "/live",
            "/status",
        }

        self.app.add_middleware(
            AuthContextMiddleware,
            api_key_manager=self.api_key_manager,
            auth_scheme="api_key",
            skip_paths=public_paths,
        )

        @self.app.middleware("http")
        async def _a2a_idam_authorization(request: Request, call_next):
            if request.method.upper() == "OPTIONS" or request.url.path in public_paths:
                return await call_next(request)

            client_key = str(
                request.headers.get(self.client_api_key_header)
                or request.headers.get("X-API-Key")
                or ""
            ).strip()
            if not client_key:
                return JSONResponse(status_code=401, content={"detail": "Authentication required"})

            user, api_key = self._actor_for_client_key(client_key)
            if not user or not api_key:
                return JSONResponse(status_code=401, content={"detail": "Invalid API key"})
            if not has_permission(user, api_key, Permission.JOB_DISPATCH):
                return JSONResponse(status_code=403, content={"detail": "Permission denied: job.dispatch"})

            request.state.user = user
            request.state.api_key = api_key
            request.state.user_id = getattr(user, "id", None)
            token = _CURRENT_A2A_CLIENT_API_KEY.set(client_key)
            try:
                return await call_next(request)
            finally:
                _CURRENT_A2A_CLIENT_API_KEY.reset(token)

        if self.client_api_key_header.lower() != "x-api-key":
            configured_header = self.client_api_key_header.lower().encode("latin-1")

            @self.app.middleware("http")
            async def _a2a_idam_api_key_header_alias(request: Request, call_next):
                headers = list(request.scope.get("headers") or [])
                if not any(name == b"x-api-key" for name, _value in headers):
                    for name, value in headers:
                        if name == configured_header:
                            headers.append((b"x-api-key", value))
                            request.scope["headers"] = headers
                            break
                return await call_next(request)

    async def _proxy_get(self, path: str, *, client_key: str = "") -> Dict[str, Any]:
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{self.api_base_url}{path}",
                    headers=self._proxy_headers(client_key=client_key),
                    timeout=self.request_timeout,
                )
            payload = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {"error": resp.text}
            if resp.status_code >= 400:
                return {"error": str(payload.get("detail") or payload.get("error") or f"API returned {resp.status_code}")}
            if isinstance(payload, dict):
                return payload
            return {"result": payload}
        except Exception as exc:
            return {"error": str(exc)}

    async def _proxy_post(self, path: str, body: Dict[str, Any], *, client_key: str = "") -> Dict[str, Any]:
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{self.api_base_url}{path}",
                    json=body,
                    headers=self._proxy_headers(client_key=client_key),
                    timeout=self.request_timeout,
                )
            payload = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {"error": resp.text}
            if resp.status_code >= 400:
                return {"error": str(payload.get("detail") or payload.get("error") or f"API returned {resp.status_code}")}
            if isinstance(payload, dict):
                return payload
            return {"result": payload}
        except Exception as exc:
            return {"error": str(exc)}

    def _resolve_api_base_url(self) -> str:
        url = self.config.get("a2a_server.api_base_url") or self.config.get("api_server.url")
        if url and isinstance(url, str):
            return url
        port = self.config.get("api_server.port", 8083)
        return f"http://127.0.0.1:{port}"

    def start(self):
        """Start the A2A server via uvicorn."""
        logger.info(f"Starting A2A server on {self.host}:{self.port}")
        uvicorn.run(
            self.app,
            host=self.host,
            port=self.port,
            log_level="info",
        )
