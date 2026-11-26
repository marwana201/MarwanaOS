"""Boot-marker handshake between MarwanaOS and the standalone updater.

When the desktop has finished starting, the application writes
``%LOCALAPPDATA%\\MarwanaOS\\boot-markers\\boot-ok-<pid>.json``.  The updater
deletes any stale marker for the child pid before relaunching and then waits
for a fresh marker — proving the new interpreter actually started, instead of
mistaking a modal error dialog (which keeps the process alive) for success.

Markers are per-process-id files so a second MarwanaOS instance can never
overwrite the marker the updater is waiting for.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from core.config import APP_DATA_DIR
from core.version import get_version

MARKER_DIR = APP_DATA_DIR / "boot-markers"
_MARKER_MAX_AGE_SECONDS = 24 * 3600


def marker_file(pid: int) -> Path:
    return MARKER_DIR / f"boot-ok-{pid}.json"


def write_boot_marker() -> None:
    """Record that this process reached a fully started desktop.

    Never raises: a marker problem must not affect the application itself.
    """
    try:
        MARKER_DIR.mkdir(parents=True, exist_ok=True)
        target = marker_file(os.getpid())
        payload = {
            "pid": os.getpid(),
            "version": get_version(),
            "exe": sys.executable,
            "timestamp": time.time(),
        }
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, target)
        _purge_stale_markers()
    except Exception:
        pass


def _purge_stale_markers() -> None:
    """Drop marker files older than a day so the folder stays clean."""
    try:
        cutoff = time.time() - _MARKER_MAX_AGE_SECONDS
        for path in MARKER_DIR.glob("boot-ok-*.json"):
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink(missing_ok=True)
            except OSError:
                continue
    except OSError:
        pass
