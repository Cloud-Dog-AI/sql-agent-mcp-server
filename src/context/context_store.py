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

"""
Context Store (Single IO boundary for context files)

CRITICAL ARCHITECTURE:
- This module is the ONLY place allowed to read/write:
  - context.json
  - system_context.md

Runtime rule:
- The application should use in-memory context for all operations.
- Disk reads should normally happen only at startup (or explicit rebuild/recovery).
- Disk writes happen during rebuild/update checkpoints for recovery.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, Optional

from src.utils.platform_storage import (
    exists,
    list_dir,
    load_text,
    read_json,
    replace_text as storage_replace_text,
    resolve_path,
    write_json,
)


def _utc_stamp_compact() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _make_json_safe(obj: Any) -> Any:
    """
    Convert an object into a JSON-serialisable structure.

    This is intentionally defensive: context objects can contain SQLAlchemy/MySQL
    type objects (e.g. BIGINT) or numpy scalars which are not JSON serialisable.
    """
    # Primitives
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj

    # Common value types
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        # Preserve exactness rather than float rounding
        return str(obj)
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (bytes, bytearray)):
        return bytes(obj).decode("utf-8", errors="replace")

    # Collections
    if isinstance(obj, dict):
        return {str(k): _make_json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_make_json_safe(v) for v in obj]

    # numpy scalars (avoid importing numpy)
    item = getattr(obj, "item", None)
    if callable(item):
        try:
            return _make_json_safe(item())
        except Exception:
            pass

    # Fallback: stringify unknown objects (e.g. SQLAlchemy BIGINT type objects)
    try:
        return str(obj)
    except Exception:
        return repr(obj)


def _persist_text_file(path: Path, content: str, encoding: str = "utf-8") -> None:
    storage_replace_text(str(path), content, encoding=encoding)


def _atomic_write_json(path: Path, obj: Any) -> None:
    safe_obj = _make_json_safe(obj)
    write_json(str(path), safe_obj)


@dataclass(frozen=True)
class ContextPaths:
    cache_dir: Path

    @property
    def context_json(self) -> Path:
        return Path(resolve_path("context.json", base=str(self.cache_dir)))

    @property
    def system_context_md(self) -> Path:
        return Path(resolve_path("system_context.md", base=str(self.cache_dir)))


class ContextStore:
    """
    Single, standard module responsible for reading/writing context files.

    Notes:
    - In-memory context is kept here (source-of-truth for runtime consumers).
    - Callers should NOT open/read/write context.json or system_context.md directly.
    """

    def __init__(self, cache_dir: Path, logger=None):
        self.paths = ContextPaths(cache_dir=Path(cache_dir))
        self._logger = logger
        self._lock = threading.RLock()
        self._context: Optional[Dict[str, Any]] = None
        self._system_context_text: Optional[str] = None

    # -----------------------
    # In-memory access
    # -----------------------
    def get_context(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            return self._context

    def set_context(self, context: Optional[Dict[str, Any]]) -> None:
        with self._lock:
            self._context = context

    def get_system_context_text(self) -> Optional[str]:
        with self._lock:
            return self._system_context_text

    def set_system_context_text(self, text: Optional[str]) -> None:
        with self._lock:
            self._system_context_text = text

    # -----------------------
    # Disk IO (ONLY HERE)
    # -----------------------
    def load_context_from_disk(self) -> Optional[Dict[str, Any]]:
        """
        Load context.json from configured cache_dir and set in-memory context.
        """
        with self._lock:
            if not exists(self.paths.context_json):
                return None
            data = read_json(self.paths.context_json)

            if self._is_complete_context(data):
                self._context = data
                return data

            # Fallback: if context.json is incomplete, try latest completed checkpoint
            fallback = self._load_latest_complete_checkpoint()
            if fallback:
                self._context = fallback
                try:
                    _atomic_write_json(self.paths.context_json, fallback)
                    if self._logger:
                        self._logger.info(
                            "[CONTEXT_STORE] Restored context.json from latest completed checkpoint"
                        )
                except Exception as e:
                    if self._logger:
                        self._logger.warning(
                            f"[CONTEXT_STORE] Failed to restore context.json from checkpoint: {e}"
                        )
                return fallback

            # Keep the incomplete context in-memory as a last resort (resume path)
            self._context = data
            return data

    def _has_table_minimum_semantic_fields(self, table: Any) -> bool:
        if not isinstance(table, dict):
            return False

        name = str(table.get("name") or "").strip()
        if not name:
            return False

        schema_cols = ((table.get("schema") or {}).get("columns") or {})
        if not isinstance(schema_cols, dict) or len(schema_cols) == 0:
            return False

        description = str(table.get("description") or "").strip()
        if not description:
            return False

        keywords = table.get("keywords") or []
        if not isinstance(keywords, list) or not any(str(k).strip() for k in keywords):
            return False

        trigger_words = table.get("trigger_words") or []
        if not isinstance(trigger_words, list) or not any(str(t).strip() for t in trigger_words):
            return False

        analyzed_at = str(table.get("analyzed_at") or "").strip()
        if not analyzed_at:
            return False

        if "relationships" not in table:
            return False
        relationships = table.get("relationships")
        if not isinstance(relationships, list):
            return False

        return True

    def _is_complete_context(self, data: Any) -> bool:
        if not isinstance(data, dict):
            return False
        if data.get("build_in_progress"):
            return False
        if data.get("validation_failed"):
            return False
        if str(data.get("restart_from_stage") or "").strip():
            return False
        if bool(data.get("skeleton_only")):
            return False

        db = data.get("database") or {}
        if not isinstance(db, dict):
            return False
        if not str(db.get("description") or "").strip():
            return False
        if not str(db.get("scope") or "").strip():
            return False

        tables = data.get("tables") or []
        if isinstance(tables, dict):
            table_list = [v for v in tables.values() if isinstance(v, dict)]
        elif isinstance(tables, list):
            table_list = [t for t in tables if isinstance(t, dict)]
        else:
            table_list = []

        if len(table_list) <= 0:
            return False

        declared_count = int(data.get("table_count") or 0)
        if declared_count > 0 and declared_count != len(table_list):
            return False

        for table in table_list:
            if not table.get("enabled", True):
                continue
            if not self._has_table_minimum_semantic_fields(table):
                return False

        completed = set(data.get("completed_stages") or [])
        if completed and "final_assembly" not in completed:
            return False

        return True

    def _load_latest_complete_checkpoint(self) -> Optional[Dict[str, Any]]:
        try:
            candidates = [
                path for path in list_dir(self.paths.cache_dir)
                if path.rsplit("/", 1)[-1].startswith("context_") and path.endswith(".json")
            ]
            if not candidates:
                return None

            # Exclude known non-final checkpoint classes.
            # These are valuable for resume, but should not be auto-restored as "complete".
            incomplete_markers = (
                "startup_skeleton",
                "cache_upgrade_required_fields",
                "cache_upgrade_schema_hash",
                "cache_upgrade_config_fingerprint",
                "database_metadata_pending",
                "validation_failed_",
                "test_force_fail_",
            )
            filtered = [
                c for c in candidates
                if not any(marker in c.rsplit("/", 1)[-1] for marker in incomplete_markers)
            ]
            if not filtered:
                filtered = candidates

            # Sort by modified time (newest first)
            filtered.sort(key=lambda p: os.stat(resolve_path(p)).st_mtime, reverse=True)
            for path in filtered:
                try:
                    data = read_json(path)
                    if self._is_complete_context(data):
                        if self._logger:
                            self._logger.info(
                                f"[CONTEXT_STORE] Found completed checkpoint: {path.rsplit('/', 1)[-1]}"
                            )
                        return data
                except Exception:
                    continue
        except Exception:
            return None
        return None

    def save_context_to_disk(
        self,
        context: Dict[str, Any],
        *,
        stage: Optional[str] = None,
        incremental: bool = False,
        also_checkpoint: bool = True,
    ) -> None:
        """
        Save context.json (atomic) and optionally write an incremental checkpoint file.

        This also updates in-memory context to the supplied object.
        """
        with self._lock:
            safe_context = _make_json_safe(context)
            # Keep in-memory and on-disk consistent (avoid non-serialisable objects at runtime)
            self._context = safe_context

            # Primary write (context.json)
            _atomic_write_json(self.paths.context_json, safe_context)

            if incremental and also_checkpoint:
                stamp = _utc_stamp_compact()
                suffix = f"_{stage}" if stage else ""
                checkpoint_path = resolve_path(f"context_{stamp}{suffix}.json", base=self.paths.cache_dir)
                _atomic_write_json(checkpoint_path, safe_context)

    def load_system_context_from_disk(self) -> Optional[str]:
        """
        Load system_context.md from configured cache_dir and set in-memory text.
        """
        with self._lock:
            if not exists(self.paths.system_context_md):
                return None
            text = load_text(self.paths.system_context_md)
            self._system_context_text = text
            return text

    def save_system_context_to_disk(
        self,
        markdown: str,
        *,
        incremental: bool = False,
        stage: Optional[str] = None,
        also_checkpoint: bool = False,
    ) -> None:
        """
        Save system_context.md (atomic). Optionally write a checkpoint copy.
        """
        with self._lock:
            self._system_context_text = markdown

            _persist_text_file(self.paths.system_context_md, markdown, encoding="utf-8")

            if incremental and also_checkpoint:
                stamp = _utc_stamp_compact()
                suffix = f"_{stage}" if stage else ""
                checkpoint_path = resolve_path(f"system_context_{stamp}{suffix}.md", base=self.paths.cache_dir)
                _persist_text_file(checkpoint_path, markdown, encoding="utf-8")


# -----------------------
# Runtime singleton store
# -----------------------

_DEFAULT_STORE: Optional[ContextStore] = None
_DEFAULT_LOCK = threading.RLock()


def init_default_store(cache_dir: Path, logger=None) -> ContextStore:
    """
    Initialise the process-wide default store (used by runtime components).
    """
    global _DEFAULT_STORE
    with _DEFAULT_LOCK:
        _DEFAULT_STORE = ContextStore(cache_dir=str(cache_dir), logger=logger)
        return _DEFAULT_STORE


def get_default_store() -> ContextStore:
    with _DEFAULT_LOCK:
        if _DEFAULT_STORE is None:
            raise RuntimeError("ContextStore default instance not initialised")
        return _DEFAULT_STORE


def get_or_init_default_store(config, logger=None) -> ContextStore:
    """
    Return the default store, initialising it from config if needed.

    This does NOT perform any disk reads; it only prepares the store with
    a config-driven cache directory.
    """
    with _DEFAULT_LOCK:
        if _DEFAULT_STORE is not None:
            return _DEFAULT_STORE

        if not config or not hasattr(config, "get"):
            raise RuntimeError("ContextStore default instance not initialised and no config provided")

        cache_dir = config.get("context.cache_dir") or config.get("app.cachefolder")
        if not cache_dir:
            raise RuntimeError("context.cache_dir/app.cachefolder not configured for ContextStore")

        return init_default_store(str(cache_dir), logger=logger)
