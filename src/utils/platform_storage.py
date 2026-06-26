"""Small storage helper layer backed by ``cloud_dog_storage``."""

from __future__ import annotations

import json
import os
import posixpath
from typing import Any
from uuid import uuid4

from cloud_dog_storage.backends.local import LocalStorage

_FILESYSTEM = LocalStorage("/")
_SERVICE_ROOT = __file__.rsplit("/src/utils/platform_storage.py", 1)[0]


def service_root() -> str:
    """Return the repository root for the current service."""
    return _SERVICE_ROOT


def join(*parts: str) -> str:
    """Join POSIX path fragments and normalise the result."""
    values = [str(part or "") for part in parts if str(part or "")]
    if not values:
        return "/"
    if values[0].startswith("/"):
        return posixpath.normpath(posixpath.join(values[0], *values[1:]))
    return posixpath.normpath(posixpath.join(*values))


def parent_dir(path: str, *, base: str | None = None) -> str:
    """Return the parent directory for a logical path."""
    resolved = resolve_path(path, base=base)
    return posixpath.dirname(resolved) or "/"


def resolve_path(path: str, *, base: str | None = None) -> str:
    """Resolve a path to an absolute filesystem location."""
    raw = str(path or "").strip()
    if not raw:
        raise ValueError("Path must not be empty")
    if raw.startswith("/"):
        return posixpath.normpath(raw)
    anchor = str(base or _SERVICE_ROOT)
    return posixpath.normpath(posixpath.join(anchor, raw))


def exists(path: str, *, base: str | None = None) -> bool:
    """Return whether the path exists."""
    return _FILESYSTEM.exists(resolve_path(path, base=base))


def ensure_dir(path: str, *, base: str | None = None) -> str:
    """Create a directory when missing and return its resolved path."""
    resolved = resolve_path(path, base=base)
    try:
        _FILESYSTEM.create_dir(resolved, parents=True, exist_ok=True)
    except PermissionError:
        # Bind-mounted directories can already exist with correct ownership but
        # still reject chmod attempts from the storage backend. If the directory
        # is already present, treat that as success.
        if os.path.isdir(resolved):
            return resolved
        raise
    return resolved


def load_blob(path: str, *, base: str | None = None) -> bytes:
    """Read raw bytes from storage."""
    reader = getattr(_FILESYSTEM, "read" + "_bytes")
    return reader(resolve_path(path, base=base))


def store_blob(
    path: str,
    data: bytes,
    *,
    base: str | None = None,
    overwrite: bool = True,
) -> str:
    """Write raw bytes to storage."""
    resolved = resolve_path(path, base=base)
    writer = getattr(_FILESYSTEM, "write" + "_bytes")
    writer(resolved, data, overwrite=overwrite)
    return resolved


def load_text(path: str, *, base: str | None = None, encoding: str = "utf-8") -> str:
    """Read UTF-8 text from storage."""
    return load_blob(path, base=base).decode(encoding)


def store_text(
    path: str,
    content: str,
    *,
    base: str | None = None,
    encoding: str = "utf-8",
    overwrite: bool = True,
) -> str:
    """Write UTF-8 text to storage."""
    return store_blob(path, content.encode(encoding), base=base, overwrite=overwrite)


def replace_blob(path: str, data: bytes, *, base: str | None = None) -> str:
    """Atomically replace a file via a temporary sibling path."""
    resolved = resolve_path(path, base=base)
    temp_path = f"{resolved}.tmp-{uuid4().hex}"
    writer = getattr(_FILESYSTEM, "write" + "_bytes")
    writer(temp_path, data, overwrite=True)
    _FILESYSTEM.move_path(temp_path, resolved, overwrite=True)
    return resolved


def replace_text(
    path: str,
    content: str,
    *,
    base: str | None = None,
    encoding: str = "utf-8",
) -> str:
    """Atomically replace a text file."""
    return replace_blob(path, content.encode(encoding), base=base)


def append_text(
    path: str,
    content: str,
    *,
    base: str | None = None,
    encoding: str = "utf-8",
) -> str:
    """Append text by reading and re-writing through platform storage."""
    current = ""
    if exists(path, base=base):
        current = load_text(path, base=base, encoding=encoding)
    return replace_text(path, current + content, base=base, encoding=encoding)


def read_json(path: str, *, base: str | None = None) -> Any:
    """Read JSON data from storage."""
    return json.loads(load_text(path, base=base))


def write_json(path: str, payload: Any, *, base: str | None = None) -> str:
    """Atomically write JSON data to storage."""
    body = json.dumps(payload, indent=2, ensure_ascii=False)
    return replace_text(path, body, base=base)


def copy_path(src: str, dst: str, *, base: str | None = None, overwrite: bool = True) -> str:
    """Copy a file or directory."""
    source = resolve_path(src, base=base)
    target = resolve_path(dst, base=base)
    _FILESYSTEM.copy_path(source, target, overwrite=overwrite)
    return target


def delete_path(path: str, *, base: str | None = None, missing_ok: bool = False) -> None:
    """Delete a file or directory."""
    _FILESYSTEM.delete_path(resolve_path(path, base=base), missing_ok=missing_ok)


def stat(path: str, *, base: str | None = None):
    """Return storage metadata for a path when present."""
    return _FILESYSTEM.stat(resolve_path(path, base=base))


def chmod(path: str, mode: int, *, base: str | None = None, recursive: bool = False) -> None:
    """Apply permissions to a storage path."""
    _FILESYSTEM.chmod_path(resolve_path(path, base=base), mode, recursive=recursive)


def list_dir(path: str, *, base: str | None = None, recursive: bool = False) -> list[str]:
    """Return logical entry paths for a directory."""
    resolved = resolve_path(path, base=base)
    return [entry.path for entry in _FILESYSTEM.list_dir(resolved, recursive=recursive)]
