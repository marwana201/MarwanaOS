"""MS-06ae — opt-in startup phase tracing for packaged-startup diagnosis.

Disabled by default. Enable with ``MARWANAOS_STARTUP_TRACE=1`` (or any
truthy value); optionally redirect output with
``MARWANAOS_STARTUP_TRACE_FILE=<path>``. When enabled, each ``mark()``
appends one JSON line ``{"name": ..., "t_rel_ms": ..., "pid": ...}`` to an
isolated temp file (``%TEMP%\\marwanaos-startup-<pid>.jsonl`` by default).

Design contract:

- Zero cost when disabled: a single cached env check per call.
- Never raises, never blocks startup, never logs paths, config values,
  credentials or user data — phase names are fixed literals chosen by the
  caller; only monotonic offsets and the pid are recorded.
- ``perf_counter`` based; ``t_rel_ms`` is relative to the first mark in the
  process (≈ Python entry into ``main.py`` — the PyInstaller bootloader and
  interpreter init BEFORE this point are NOT measurable here; see
  docs/MS06AE_STARTUP_TRACE_IMPLEMENTATION.md for the instrumentation
  boundary).
"""

from __future__ import annotations

import json
import os
import tempfile
import time

_TRUTHY = {"1", "true", "yes", "on"}

_enabled_cache: bool | None = None
_t0: float | None = None
_handle = None


def _truthy(value: str | None) -> bool:
    return bool(value) and value.strip().lower() in _TRUTHY


def enabled() -> bool:
    """Cached check — env is read once per process."""
    global _enabled_cache
    if _enabled_cache is None:
        _enabled_cache = (_truthy(os.environ.get("MARWANAOS_STARTUP_TRACE"))
                          or bool(os.environ.get(
                              "MARWANAOS_STARTUP_TRACE_FILE", "").strip()))
    return _enabled_cache


def _trace_path() -> str:
    override = os.environ.get("MARWANAOS_STARTUP_TRACE_FILE", "").strip()
    if override:
        return override
    return os.path.join(
        tempfile.gettempdir(), f"marwanaos-startup-{os.getpid()}.jsonl")


def _writer():
    global _handle
    if _handle is None:
        try:
            path = _trace_path()
            parent = os.path.dirname(path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            _handle = open(path, "a", encoding="utf-8")
        except Exception:
            _handle = False  # type: ignore[assignment]
    return _handle or None


def mark(name: str) -> None:
    """Record a named startup phase. Safe to call anywhere, any time.

    ``name`` should be a short snake_case literal; it is written verbatim —
    callers must not interpolate paths, ids or user data into it.
    """
    if not enabled():
        return
    try:
        global _t0
        now = time.perf_counter()
        if _t0 is None:
            _t0 = now
        fh = _writer()
        if fh is None:
            return
        fh.write(json.dumps({
            "name": str(name),
            "t_rel_ms": round((now - _t0) * 1000.0, 3),
            "pid": os.getpid(),
        }) + "\n")
        fh.flush()
    except Exception:
        pass


def close() -> None:
    """Flush/close the trace handle (best-effort; also called at exit)."""
    global _handle
    try:
        if _handle:
            _handle.close()
    except Exception:
        pass
    _handle = None
