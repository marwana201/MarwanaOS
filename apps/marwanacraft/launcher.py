"""Non-blocking MarwanaCraft launcher with one-process protection."""
from __future__ import annotations

from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import subprocess
import sys

from tkinter import messagebox

from core.config import APP_DATA_DIR


GAME_DATA_DIR = APP_DATA_DIR / "MarwanaCraft"
LOG_FILE = GAME_DATA_DIR / "marwanacraft.log"
_process = None


def _log(message):
    GAME_DATA_DIR.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as handle:
        handle.write(f"{datetime.now(timezone.utc).isoformat()} {message}\n")


def _active_process():
    global _process
    if _process and _process.poll() is None:
        return _process
    _process = None
    return None


def open_marwanacraft(app):
    """Start one isolated game process without blocking the MarwanaOS GUI."""
    global _process
    if _active_process():
        _log("Launch skipped: game already running")
        messagebox.showinfo("MarwanaCraft", "MarwanaCraft draait al.", parent=app)
        return _process
    if importlib.util.find_spec("pygame") is None:
        _log("Launch failed: pygame dependency missing")
        messagebox.showerror("MarwanaCraft", "Pygame ontbreekt. Installeer Pygame voordat MarwanaCraft wordt gestart.", parent=app)
        return None
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if getattr(sys, "frozen", False):
            command = [sys.executable, "--marwanacraft"]
        else:
            command = [sys.executable, "-m", "apps.marwanacraft.game"]
        _process = subprocess.Popen(command, cwd=Path(__file__).resolve().parents[2],
                                    creationflags=flags)
        _log(f"Game started: pid={_process.pid}")
        return _process
    except OSError as error:
        _log(f"Launch failed: {error}")
        messagebox.showerror("MarwanaCraft", f"MarwanaCraft kon niet starten: {error}", parent=app)
        return None
