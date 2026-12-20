"""MS-06ae diagnostic-only minimal baseline executable.

Purpose: measure the PyInstaller+Python+Tk floor — process spawn to first
visible window — WITHOUT the MarwanaOS UI/import stack, so the full app's
8.8 s can be decomposed into packaging overhead vs application cost.

NOT part of the production application. Built only via
``MarwanaOS-Baseline.spec`` into ``dist-baseline/``; never packaged into
an MSIX, never shipped.

Behavior: shows a plain tkinter window titled "MarwanaOS Baseline",
writes the same ``boot-ok-<pid>.json`` marker contract under
``MARWANAOS_DATA_DIR/boot-markers`` (so ``tools/msix_tier3_smoke.py`` can
measure it unchanged), then idles until closed.
"""

import json
import os
import sys
import time
import tkinter as tk
from pathlib import Path

_T0 = time.perf_counter()


def _data_dir() -> Path:
    env = os.environ.get("MARWANAOS_DATA_DIR")
    if env:
        return Path(env)
    return Path.home() / "AppData" / "Local" / "MarwanaOS-Baseline"


def _write_marker() -> None:
    try:
        marker_dir = _data_dir() / "boot-markers"
        marker_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "pid": os.getpid(),
            "version": "baseline",
            "exe": sys.executable,
            "timestamp": time.time(),
            "t_rel_ms": round((time.perf_counter() - _T0) * 1000.0, 3),
        }
        (marker_dir / f"boot-ok-{os.getpid()}.json").write_text(
            json.dumps(payload), encoding="utf-8")
    except Exception:
        pass


def main() -> None:
    root = tk.Tk()
    root.title("MarwanaOS Baseline")
    root.geometry("320x120+100+100")
    tk.Label(root, text="MS-06ae startup baseline").pack(pady=20)
    root.after(500, _write_marker)
    root.mainloop()


if __name__ == "__main__":
    main()
