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

"""Logging compatibility helpers backed by ``cloud_dog_logging``."""

from __future__ import annotations

import gzip
import json
import os
import posixpath
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from cloud_dog_logging import AppLogger, get_logger as platform_get_logger, setup_logging as platform_setup_logging
from src.utils.platform_storage import chmod, delete_path, ensure_dir, exists, load_text, resolve_path


_STDLIB_LOG_KWARGS = {"exc_info", "stack_info", "stacklevel", "extra"}
_WARNING_LEVEL = 30
_LOG_ROOT = "logs"
_AUDIT_LOG = "logs/audit.log.jsonl"
_INTEGRITY_LOG = "logs/audit-integrity.log"


def _format_legacy_message(msg: Any, args: tuple[Any, ...]) -> Any:
    """Apply stdlib-style ``%`` interpolation when legacy call sites pass args."""
    if not args:
        return msg
    try:
        return msg % args
    except Exception:
        return " ".join([str(msg), *[str(arg) for arg in args]])


def _patch_app_logger_for_stdlib_compat() -> None:
    """Teach ``cloud_dog_logging.AppLogger`` stdlib-style ``logger.info(msg, *args)``."""

    def _make_level_method(level_name: str):
        def _method(self: AppLogger, msg: Any, *args: Any, **kwargs: Any) -> None:
            stdlib_kwargs = {key: kwargs.pop(key) for key in list(kwargs) if key in _STDLIB_LOG_KWARGS}
            redacted_extra = self._redact_extra(kwargs)
            explicit_extra = stdlib_kwargs.pop("extra", None)
            if isinstance(explicit_extra, dict):
                redacted_extra.update(self._redact_extra(explicit_extra))
            rendered_msg = _format_legacy_message(msg, args)
            getattr(self._logger, level_name)(
                rendered_msg,
                extra=redacted_extra,
                **stdlib_kwargs,
            )

        return _method

    AppLogger.debug = _make_level_method("debug")
    AppLogger.info = _make_level_method("info")
    AppLogger.warning = _make_level_method("warning")
    AppLogger.error = _make_level_method("error")
    AppLogger.critical = _make_level_method("critical")

    def _exception(self: AppLogger, msg: Any, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("exc_info", True)
        AppLogger.error(self, msg, *args, **kwargs)

    AppLogger.exception = _exception


_patch_app_logger_for_stdlib_compat()


class _StructuredContextFilter:
    """Inject sql-agent-specific structured fields onto every record."""

    def __init__(self, *, server_id: str, instance_id: str) -> None:
        super().__init__()
        self._server_id = str(server_id or "unknown")
        self._instance_id = str(instance_id or "unknown")

    def filter(self, record: Any) -> bool:
        if not hasattr(record, "server_id"):
            record.server_id = self._server_id
        if not hasattr(record, "instance_id"):
            record.instance_id = self._instance_id
        return True


def _normalise_log_format(log_format: str) -> str:
    """Map legacy format names onto PS-40 package formats."""
    if str(log_format or "").lower() == "text":
        return "text"
    return "json"


def _build_platform_config(
    *,
    log_level: str,
    log_file: Optional[str],
    log_console: bool,
    app_name: str,
    log_format: str,
    log_max_bytes: int,
    log_backup_count: int,
    log_compress: bool,
    rotation_type: str,
    environment: str,
    instance_id: str,
) -> dict[str, Any]:
    """Build a minimal ``cloud_dog_logging`` config dict from legacy inputs."""
    return {
        "service_name": app_name,
        "service_instance": str(instance_id or app_name),
        "environment": str(environment or "dev"),
        "log": {
            "level": str(log_level or "INFO").upper(),
            "format": _normalise_log_format(log_format),
            "console": bool(log_console),
            "app_log": log_file,
            "audit_log": "logs/audit.log.jsonl",
            "rotation": {
                "mode": "time" if rotation_type == "time" else "size",
                "max_bytes": int(log_max_bytes),
                "backup_count": int(log_backup_count),
                "when": "midnight",
                "interval": 1,
                "compress": bool(log_compress),
            },
            "integrity": {
                "enabled": True,
                "interval_seconds": 300,
                "log_file": "logs/audit-integrity.log",
                "hash_algorithm": "sha256",
            },
        },
    }


def _resolve_stdlib_logger(logger: Any) -> Any:
    """Return an underlying stdlib-style logger without importing ``logging`` here."""
    underlying_logger = getattr(logger, "underlying_logger", None)
    if underlying_logger is not None:
        return underlying_logger
    nested_logger = getattr(logger, "_logger", None)
    if nested_logger is not None:
        return nested_logger
    return logger


def _copy_root_handlers(
    logger: Any,
    level_name: str,
    *,
    server_id: str,
    instance_id: str,
) -> Any:
    """Mirror root handlers onto a named logger for legacy call sites."""
    stdlib_logger = _resolve_stdlib_logger(logger)
    root_logger = _resolve_stdlib_logger(platform_get_logger(""))
    stdlib_logger.handlers.clear()
    stdlib_logger.setLevel(str(level_name or "INFO").upper())
    stdlib_logger.propagate = False
    stdlib_logger.filters.clear()
    stdlib_logger.addFilter(_StructuredContextFilter(server_id=server_id, instance_id=instance_id))
    for handler in root_logger.handlers:
        stdlib_logger.addHandler(handler)
    for handler in root_logger.handlers:
        handler.addFilter(_StructuredContextFilter(server_id=server_id, instance_id=instance_id))
    return stdlib_logger


def _enforce_log_permissions(log_file: Optional[str]) -> None:
    """Apply service log permissions expected by PS-40."""
    try:
        ensure_dir(_LOG_ROOT)
        chmod(_LOG_ROOT, 0o700)
    except Exception:
        pass

    for path, mode in (
        (log_file, 0o644),
        (_AUDIT_LOG, 0o600),
        (_INTEGRITY_LOG, 0o600),
    ):
        if not path:
            continue
        try:
            if exists(path):
                chmod(path, mode)
        except Exception:
            continue


def setup_logging(
    log_level: str = "INFO",
    log_file: Optional[str] = None,
    log_console: bool = True,
    app_name: str = "sql_agent",
    log_format: str = "standard",
    log_max_bytes: int = 10 * 1024 * 1024,
    log_backup_count: int = 5,
    log_compress: bool = True,
    rotation_type: str = "size",
    environment: str = "dev",
    server_id: str = "unknown",
    instance_id: Optional[str] = None,
    use_queue: bool = True,
) -> Any:
    """Configure application logging via ``cloud_dog_logging`` and return a stdlib logger."""
    del use_queue  # Queue handling is owned by the platform logging package.

    if log_file:
        ensure_dir(posixpath.dirname(resolve_path(log_file)) or "/")

    resolved_instance_id = str(instance_id or app_name)
    platform_setup_logging(
        _build_platform_config(
            log_level=log_level,
            log_file=log_file,
            log_console=log_console,
            app_name=app_name,
            log_format=log_format,
            log_max_bytes=log_max_bytes,
            log_backup_count=log_backup_count,
            log_compress=log_compress,
            rotation_type=rotation_type,
            environment=environment,
            instance_id=resolved_instance_id,
        )
    )

    logger = _resolve_stdlib_logger(platform_get_logger(app_name))
    _copy_root_handlers(
        logger,
        log_level,
        server_id=str(server_id or "unknown"),
        instance_id=resolved_instance_id,
    )
    _enforce_log_permissions(log_file)

    for external_name in (
        "httpcore",
        "httpx",
        "urllib3",
        "urllib3.connectionpool",
        "asyncio",
        "websockets",
        "multipart",
    ):
        _resolve_stdlib_logger(platform_get_logger(external_name)).setLevel(_WARNING_LEVEL)

    return logger


def get_logger(name: str = "sql_agent") -> Any:
    """Return the configured logger for the given name via cloud_dog_logging."""
    return _resolve_stdlib_logger(platform_get_logger(name))


def get_log_files(log_directory: str) -> List[Dict[str, Any]]:
    """Return metadata for log files in ``log_directory``."""
    log_dir = resolve_path(log_directory)
    if not exists(log_dir):
        return []

    log_files: list[dict[str, Any]] = []
    for entry in os.scandir(log_dir):
        if not entry.is_file() or ".log" not in entry.name:
            continue
        stat = entry.stat()
        log_files.append(
            {
                "name": entry.name,
                "path": entry.path,
                "size": stat.st_size,
                "size_mb": round(stat.st_size / (1024 * 1024), 2),
                "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                "compressed": entry.name.endswith(".gz"),
            }
        )

    return sorted(log_files, key=lambda item: item["modified"], reverse=True)


def parse_log_line(line: str) -> Optional[Dict[str, Any]]:
    """Parse a JSONL or legacy text log line into structured data."""
    if line.startswith("{"):
        try:
            return json.loads(line)
        except Exception:
            pass

    pattern = r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) - (\S+) - (\w+) - (.+)$"
    match = re.match(pattern, line)
    if match:
        return {
            "timestamp": match.group(1).replace(" ", "T"),
            "logger": match.group(2),
            "level": match.group(3),
            "message": match.group(4),
            "raw": line,
        }

    return {
        "timestamp": None,
        "level": "UNKNOWN",
        "message": line,
        "raw": line,
    }


def search_logs(
    log_file: str,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    level: Optional[str] = None,
    search_term: Optional[str] = None,
    max_lines: int = 1000,
) -> List[Dict[str, Any]]:
    """Search a log file with basic filters."""
    log_path = resolve_path(log_file)
    if not exists(log_path):
        return []

    entries: list[dict[str, Any]] = []
    line_count = 0
    if log_file.endswith(".gz"):
        file_handle = gzip.GzipFile(filename=log_path, mode="rb")
        line_iter = (line.decode("utf-8", errors="replace") for line in file_handle)
    else:
        line_iter = load_text(log_path).splitlines()
        file_handle = None

    try:
        for line in line_iter:
            if line_count >= max_lines:
                break

            parsed = parse_log_line(line.strip())
            if not parsed:
                continue

            if start_date and parsed.get("timestamp"):
                try:
                    if datetime.fromisoformat(str(parsed["timestamp"])) < start_date:
                        continue
                except Exception:
                    pass

            if end_date and parsed.get("timestamp"):
                try:
                    if datetime.fromisoformat(str(parsed["timestamp"])) > end_date:
                        continue
                except Exception:
                    pass

            if level and parsed.get("level") != level:
                continue

            if search_term and search_term.lower() not in line.lower():
                continue

            entries.append(parsed)
            line_count += 1
    finally:
        if file_handle is not None:
            file_handle.close()

    return entries


def clean_old_logs(log_directory: str, days_to_keep: int = 30) -> int:
    """Delete log files older than ``days_to_keep`` days."""
    log_dir = resolve_path(log_directory)
    if not exists(log_dir):
        return 0

    cutoff_date = datetime.now() - timedelta(days=days_to_keep)
    deleted_count = 0

    for entry in os.scandir(log_dir):
        if not entry.is_file() or ".log" not in entry.name:
            continue
        if datetime.fromtimestamp(entry.stat().st_mtime) < cutoff_date:
            delete_path(entry.path, missing_ok=True)
            deleted_count += 1

    return deleted_count
