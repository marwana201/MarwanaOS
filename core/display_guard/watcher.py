"""Topology watcher — bounded polling fallback for display changes.

WM_DISPLAYCHANGE/WM_DEVICECHANGE would be the native triggers, but they
require a window procedure; per spec we use a *bounded* polling loop
instead of a hidden-window architecture. The interval is deliberately
conservative (default 2.5 s): EnumDisplayMonitors is cheap, and lesson
scenarios tolerate a few seconds of latency.

Debouncing: after a fingerprint change we wait ``settle_seconds`` and
re-detect, so hot-plug bursts (adapter re-training, EDID reads) produce
one logical event instead of several.

Fase 1.2A additions:
- ``detection.recovered`` is published when detection succeeds again
  after a failure streak.
- Runtime-tunable ``interval``/``settle_seconds`` via ``reconfigure()``
  so UI settings take effect without restarting the watcher.
- Snapshot history limit is read from config at persist time.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Callable

from core.display_guard import detector, events, snapshot as snap
from core.display_guard.models import DisplayTopology

try:
    from core.logger import get_logger
    _log = get_logger("display_guard.watcher")
except Exception:  # pragma: no cover
    import logging
    _log = logging.getLogger("display_guard.watcher")

DEFAULT_INTERVAL = 2.5
SETTLE_SECONDS = 0.8


class DisplayWatcher:
    """Background thread that polls topology and emits events.

    ``on_change`` is invoked (from the watcher thread) with the new
    DisplayTopology whenever a settled change is confirmed. UI code must
    marshal to the Tk thread itself (e.g. ``after(0, ...)``).
    """

    def __init__(self, *, interval: float = DEFAULT_INTERVAL,
                 settle_seconds: float = SETTLE_SECONDS,
                 on_change: Callable[[DisplayTopology], None] | None = None,
                 persist_snapshots: bool = True,
                 detect_fn: Callable[[], DisplayTopology] | None = None):
        self._interval = interval
        self._settle = settle_seconds
        self._on_change = on_change
        self._persist = persist_snapshots
        self._detect = detect_fn or detector.detect
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._last_fingerprint: str | None = None
        self._last_topology: DisplayTopology | None = None
        self._prev_count = 0
        self._prev_primary: str | None = None
        self._failing = False          # detection-failure streak flag
        self._poll_count = 0
        self._last_detect_ok_at: float = 0.0
        self._lock = threading.Lock()

    # -- lifecycle -----------------------------------------------------

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run_guarded, name="display-guard-watcher",
            daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 3.0) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=timeout)
            self._thread = None

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    @property
    def last_topology(self) -> DisplayTopology | None:
        with self._lock:
            return self._last_topology

    @property
    def last_detect_ok_at(self) -> float:
        """Monotonic timestamp of the last successful detection."""
        return self._last_detect_ok_at

    @property
    def poll_count(self) -> int:
        """How many topology polls have run (diagnostics)."""
        return self._poll_count

    @property
    def failing(self) -> bool:
        return self._failing

    def reconfigure(self, *, interval: float | None = None,
                    settle_seconds: float | None = None,
                    persist_snapshots: bool | None = None) -> None:
        """Apply new runtime settings without restarting the thread.

        Values are clamped defensively — the UI layer validates too.
        """
        if interval is not None:
            self._interval = max(0.5, min(60.0, float(interval)))
        if settle_seconds is not None:
            self._settle = max(0.1, min(10.0, float(settle_seconds)))
        if persist_snapshots is not None:
            self._persist = bool(persist_snapshots)

    # -- internals -----------------------------------------------------

    def _safe_detect(self) -> DisplayTopology | None:
        try:
            return self._detect()
        except Exception as exc:
            self._note_failure(str(exc))
            return None

    def _note_failure(self, error: str) -> None:
        first = not self._failing
        self._failing = True
        _log.warning("detection failed: %s", error)
        # Only publish on the first failure of a streak — repeated polls
        # during an outage must not flood the EventBus.
        if first:
            events.publish_detection_failed(error)

    def _note_success(self) -> None:
        self._last_detect_ok_at = time.monotonic()
        if self._failing:
            self._failing = False
            events.publish_detection_recovered()

    def _run_guarded(self) -> None:
        """Top-level crash guard — a dead watcher must be loud, not silent.

        Without this an unexpected exception would kill the thread and
        display.* events would stop flowing with no trace, leaving
        consumers on a stale context. The runtime can respawn the
        watcher on the next acquire().
        """
        try:
            self._run()
        except Exception as exc:
            _log.exception("watcher loop terminated unexpectedly: %s", exc)

    def _run(self) -> None:
        # Prime the baseline without emitting a change event.
        baseline = self._safe_detect()
        if baseline is not None:
            self._note_success()
            with self._lock:
                self._last_fingerprint = baseline.fingerprint
                self._last_topology = baseline
                self._prev_count = baseline.count
                self._prev_primary = (baseline.primary.name
                                      if baseline.primary else None)
            if self._persist:
                self._persist_snapshot(baseline)

        while not self._stop.wait(self._interval):
            self._poll_count += 1
            topo = self._safe_detect()
            if topo is None:
                continue
            self._note_success()
            with self._lock:
                changed = topo.fingerprint != self._last_fingerprint
            if not changed:
                continue
            # Debounce: give the driver/EDID stack a moment, then confirm.
            if self._stop.wait(self._settle):
                break
            confirmed = self._safe_detect()
            if confirmed is None:
                continue
            self._note_success()
            with self._lock:
                if confirmed.fingerprint == self._last_fingerprint:
                    continue  # transient flicker — fingerprints matched again
                old_fp = self._last_fingerprint or ""
                prev_count = self._prev_count
                prev_primary = self._prev_primary
                self._last_fingerprint = confirmed.fingerprint
                self._last_topology = confirmed
                self._prev_count = confirmed.count
                self._prev_primary = (confirmed.primary.name
                                      if confirmed.primary else None)

            added = max(0, confirmed.count - prev_count)
            removed = max(0, prev_count - confirmed.count)
            new_primary = confirmed.primary.name if confirmed.primary else None
            primary_changed = bool(new_primary and prev_primary
                                   and new_primary != prev_primary)

            events.publish_topology_changed(
                old_fp, confirmed.fingerprint, added, removed,
                primary_changed, topology=confirmed)
            if self._persist:
                self._persist_snapshot(confirmed)
            if self._on_change:
                try:
                    self._on_change(confirmed)
                except Exception as exc:
                    _log.warning("on_change callback failed: %s", exc)

    def _persist_snapshot(self, topo: DisplayTopology) -> None:
        try:
            from core.display_guard import config_api
            limit = config_api.snapshot_history_limit()
            s = snap.create_snapshot(topo)
            if snap.save_snapshot(s, history_limit=limit):
                events.publish_snapshot_saved(s.snapshot_id, topo.count)
        except Exception as exc:
            _log.debug("snapshot persist failed: %s", exc)
