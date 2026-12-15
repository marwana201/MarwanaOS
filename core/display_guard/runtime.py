"""Shared DisplayWatcher lifecycle (Fase 2 / beta.6).

ONE process-wide watcher feeds ALL display.* events. Consumers
acquire/release it instead of owning private watcher instances, so
topology detection, snapshot persistence and event publication can
never run twice in parallel.

Consumers:
- ``LessonController`` holds it while a lesson is in a non-IDLE mode
  (display context only matters during lessons).
- ``apps/display_guard`` holds it while its window is open.

The watcher stops when the last consumer releases — no polling runs
while nothing needs display events.
"""
from __future__ import annotations

import threading
from typing import Any, Callable

from core.display_guard import watcher as dg_watcher

try:
    from core.logger import get_logger
    _log = get_logger("display_guard.runtime")
except Exception:  # pragma: no cover
    import logging
    _log = logging.getLogger("display_guard.runtime")

_lock = threading.Lock()
_watcher: dg_watcher.DisplayWatcher | None = None
_users = 0
_listeners: list[Callable[[Any], None]] = []


def _fanout(topology: Any) -> None:
    """Forward settled topologies to every registered listener."""
    for cb in list(_listeners):
        try:
            cb(topology)
        except Exception as exc:
            _log.debug("watcher listener failed: %s", exc)


def acquire(on_change: Callable[[Any], None] | None = None,
            detect_fn: Callable[[], Any] | None = None
            ) -> dg_watcher.DisplayWatcher:
    """Acquire the shared watcher; starts it on first use.

    ``on_change`` (optional) is invoked on the watcher thread with each
    settled DisplayTopology — marshal to the UI thread yourself.
    ``detect_fn`` is a test hook (production always uses the real
    detector). Returns the shared watcher instance. Pair every
    acquire with a release().
    """
    global _watcher, _users
    with _lock:
        _users += 1
        if on_change is not None and on_change not in _listeners:
            _listeners.append(on_change)
        if _watcher is None or not _watcher.running:
            from core.display_guard import config_api
            cfg = config_api.load_engine_config()
            _watcher = dg_watcher.DisplayWatcher(
                interval=float(cfg.get("watcher_interval", 2.5)),
                settle_seconds=float(cfg.get("debounce_seconds", 0.8)),
                persist_snapshots=bool(cfg.get("persist_snapshots",
                                               True)),
                on_change=_fanout,
                detect_fn=detect_fn)
            _watcher.start()
        return _watcher


def release(on_change: Callable[[Any], None] | None = None) -> None:
    """Release the shared watcher; stops it when the last user leaves."""
    global _watcher, _users
    with _lock:
        if on_change is not None:
            try:
                _listeners.remove(on_change)
            except ValueError:
                pass
        _users = max(0, _users - 1)
        if _users <= 0 and _watcher is not None:
            try:
                _watcher.stop()
            except Exception as exc:
                _log.debug("shared watcher stop failed: %s", exc)
            _watcher = None
            _users = 0


def shared_watcher() -> dg_watcher.DisplayWatcher | None:
    """Current shared watcher or None (diagnostics/tests)."""
    with _lock:
        return _watcher


def reset_for_tests() -> None:
    """Stop and drop the shared watcher (test isolation)."""
    global _watcher, _users
    with _lock:
        if _watcher is not None:
            try:
                _watcher.stop()
            except Exception:
                pass
        _watcher = None
        _users = 0
        _listeners.clear()
