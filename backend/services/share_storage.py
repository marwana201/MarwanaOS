"""Phase E — document storage abstraction for MarwanaOS Share.

Content never lives in the database. ``ShareStorage`` is a small
interface so the local filesystem provider used for development can be
replaced by object storage later without touching the share service.

Safety properties of ``LocalShareStorage``:

- storage keys are *server-generated* (``{document_id}/v{n}.mwb``) and
  re-validated on every call — user input can never become a path;
- writes are atomic (temp file + ``os.replace``), so an interrupted
  write leaves the previous version intact;
- the root lives outside any web-served directory;
- absolute paths are never returned to callers.
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Protocol

_KEY_RE = re.compile(r"^[A-Za-z0-9_\-]{1,64}/v[0-9]{1,9}\.[a-z0-9]{1,8}$")


class StorageError(Exception):
    """Raised for invalid keys, missing objects or IO failures."""


class ShareStorage(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...
    def exists(self, key: str) -> bool: ...
    def delete(self, key: str) -> None: ...


def validate_key(key: str) -> str:
    """Reject anything that is not a plain ``<id>/v<n>.<ext>`` key."""
    if not isinstance(key, str) or not _KEY_RE.match(key):
        raise StorageError("invalid storage key")
    return key


class LocalShareStorage:
    """Filesystem-backed provider for local development."""

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        key = validate_key(key)
        path = (self._root / key).resolve()
        # Defence in depth: the resolved path must stay under root.
        if self._root not in path.parents and path != self._root:
            raise StorageError("storage key escapes root")
        return path

    def put(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp_")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)  # atomic on both POSIX and Windows
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def get(self, key: str) -> bytes:
        path = self._path(key)
        try:
            return path.read_bytes()
        except FileNotFoundError:
            raise StorageError("object not found") from None

    def exists(self, key: str) -> bool:
        try:
            return self._path(key).is_file()
        except StorageError:
            return False

    def delete(self, key: str) -> None:
        try:
            self._path(key).unlink()
        except FileNotFoundError:
            pass


_storage: ShareStorage | None = None


def get_storage() -> ShareStorage:
    """Process-wide storage instance (configurable for tests)."""
    global _storage
    if _storage is None:
        from app.config import get_settings
        _storage = LocalShareStorage(get_settings().share_storage_dir)
    return _storage


def set_storage(storage: ShareStorage | None) -> None:
    """Test hook — replace or reset the storage provider."""
    global _storage
    _storage = storage
