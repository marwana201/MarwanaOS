"""MS-06d.1 P1 — canonical cross-process data lock.

ONE lockfile guards read-modify-write transactions on SHARED user-data
files under the canonical data root:

    <data_root>/.locks/data.lock

Mechanism: byte-range lock via ``msvcrt.locking`` (Windows) /
``fcntl.flock`` (POSIX fallback), matching the proven pattern in
``core/release_approval_consumption.py``. The OS releases the lock
automatically when the holding process exits or crashes — a stale
lockFILE may remain but never blocks (the lock lives on the handle,
not the file's existence).

Semantics:

* Non-blocking acquire, polled until ``timeout_ms`` deadline.
* Timeout raises :class:`DataLockTimeout` — callers must handle it;
  there is NO silent fallback to unlocked writes.
* Re-entrant within one thread via a counter (nested ``with`` blocks
  in the same call stack do not deadlock).
* App-private single-writer files do NOT need this lock — it is for
  shared files only (config, install history, notifications, broadcast
  stores, trusted keys).

The atomic-write primitive (``core.storage.atomic_write``: temp +
fsync + ``os.replace``) is preserved unchanged — this lock serializes
the read-modify-write TRANSACTION around it, it does not replace it.
"""

from __future__ import annotations

import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from core.config import data_root
from core.logger import get_logger

logger = get_logger("DataLock")

LOCK_DIRNAME = ".locks"
LOCK_FILENAME = "data.lock"
DEFAULT_TIMEOUT_MS = 3000
_POLL_INTERVAL_S = 0.05


class DataLockTimeout(TimeoutError):
    """Raised when the data lock cannot be acquired in time."""


def data_lock_path() -> Path:
    """Canonical lockfile path under the ACTIVE data root."""
    return data_root() / LOCK_DIRNAME / LOCK_FILENAME


# Thread-local re-entrancy: nested acquisitions in one thread share the
# hold instead of deadlocking on the byte-range lock.
_local = threading.local()


def _held_count() -> int:
    return int(getattr(_local, "depth", 0))


def _set_held(depth: int) -> None:
    _local.depth = depth


def _acquire_windows(fh, deadline: float) -> None:
    import msvcrt

    while True:
        try:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            return
        except OSError:
            if time.monotonic() >= deadline:
                raise DataLockTimeout(
                    "data.lock acquisition timed out "
                    f"({LOCK_FILENAME} held by another process)")
            time.sleep(_POLL_INTERVAL_S)


def _release_windows(fh) -> None:
    import msvcrt

    try:
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        # Lock already released (e.g. handle state changed) — closing
        # the handle releases it regardless; never mask the real error.
        pass


def _acquire_posix(fh, deadline: float) -> None:
    import fcntl

    while True:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except OSError:
            if time.monotonic() >= deadline:
                raise DataLockTimeout(
                    "data.lock acquisition timed out "
                    f"({LOCK_FILENAME} held by another process)")
            time.sleep(_POLL_INTERVAL_S)


def _release_posix(fh) -> None:
    import fcntl

    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass


@contextmanager
def data_lock(timeout_ms: int = DEFAULT_TIMEOUT_MS) -> Iterator[None]:
    """Hold the canonical cross-process data lock.

    Usage::

        with data_lock():
            state = read_json(path)
            ...mutate...
            write_json(path, state)

    Raises :class:`DataLockTimeout` when the lock stays contended past
    ``timeout_ms``. Never falls back to an unlocked write silently —
    the exception propagates to the caller.
    """
    if _held_count() > 0:
        # Re-entrant: same thread already holds the lock.
        _set_held(_held_count() + 1)
        try:
            yield
        finally:
            _set_held(_held_count() - 1)
        return

    path = data_lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    deadline = time.monotonic() + max(0, timeout_ms) / 1000.0
    fh = open(path, "a+b")
    acquired = False
    try:
        if os.name == "nt":
            _acquire_windows(fh, deadline)
        else:
            try:
                import fcntl  # noqa: F401
            except ImportError:
                # No OS lock primitive on this platform: refuse rather
                # than silently write unlocked (fail-closed).
                raise DataLockTimeout(
                    "data.lock: no OS lock primitive on this platform")
            _acquire_posix(fh, deadline)
        acquired = True
        _set_held(1)
        yield
    finally:
        if acquired:
            _set_held(0)
            try:
                if os.name == "nt":
                    _release_windows(fh)
                else:
                    _release_posix(fh)
            except Exception:
                logger.debug("data_lock release failed; handle close frees it")
        fh.close()


__all__ = [
    "data_lock",
    "data_lock_path",
    "DataLockTimeout",
    "DEFAULT_TIMEOUT_MS",
    "LOCK_DIRNAME",
    "LOCK_FILENAME",
]
