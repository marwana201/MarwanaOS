"""S2 harness — isolated backend process + real-window GUI driver.

Everything here is test tooling. The product code paths (windows,
services, HTTP client, auth gate, credential store) run unmodified.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
ARTIFACTS = Path(__file__).resolve().parent / "artifacts"

PORT = 8899
BASE_URL = f"http://127.0.0.1:{PORT}"


# ---------------------------------------------------------------------------
# Isolated backend
# ---------------------------------------------------------------------------

def make_backend_env(workdir: Path) -> dict:
    env = dict(os.environ)
    env.update({
        "MARWANA_DATABASE_URL": f"sqlite:///{(workdir / 's2.db').as_posix()}",
        "MARWANA_JWT_SECRET": "s2-test-secret-not-for-production",
        "MARWANA_REGISTRATION_ENABLED": "true",
        "MARWANA_DEV_MODE": "true",
        "MARWANA_ACCESS_TOKEN_TTL_SECONDS": "900",
        "MARWANA_REFRESH_TOKEN_TTL_SECONDS": "3600",
        "MARWANA_ARGON2_TIME_COST": "1",
        "MARWANA_ARGON2_MEMORY_COST": "8192",
        "MARWANA_ARGON2_PARALLELISM": "1",
        "MARWANA_SHARE_STORAGE_DIR": str(workdir / "share_storage"),
        "MARWANA_SHARE_PUBLIC_BASE_URL": BASE_URL,
        # Keep rate limits from flaking multi-user scenarios.
        "MARWANA_RATE_LIMIT_REGISTER_PER_HOUR": "500",
        "MARWANA_RATE_LIMIT_LOGIN_PER_MINUTE": "500",
        "MARWANA_RATE_LIMIT_REFRESH_PER_MINUTE": "500",
        "MARWANA_RATE_LIMIT_CHAT_MESSAGE_PER_MINUTE": "500",
        "MARWANA_RATE_LIMIT_INVITE_CREATE_PER_DAY": "500",
        "MARWANA_RATE_LIMIT_WORKSPACE_CREATE_PER_DAY": "500",
    })
    return env


class Backend:
    """uvicorn subprocess bound to an isolated SQLite DB."""

    def __init__(self, workdir: Path):
        self.workdir = workdir
        self.proc: subprocess.Popen | None = None
        self.log_path = workdir / "backend.log"

    def start(self, timeout: float = 30.0) -> None:
        if self.proc and self.proc.poll() is None:
            return
        env = make_backend_env(self.workdir)
        self.workdir.mkdir(parents=True, exist_ok=True)
        # Fresh isolated DB needs the real migration chain — same path a
        # deployment takes (alembic upgrade head), never create_all.
        mig = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(BACKEND_DIR), env=env,
            capture_output=True, text=True, timeout=120)
        if mig.returncode != 0:
            raise RuntimeError(
                f"alembic upgrade failed:\n{mig.stdout}\n{mig.stderr}")
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        log = open(self.log_path, "ab")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app",
             "--host", "127.0.0.1", "--port", str(PORT)],
            cwd=str(BACKEND_DIR), env=env,
            stdout=log, stderr=subprocess.STDOUT)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(
                    f"backend exited early (code {self.proc.returncode}); "
                    f"see {self.log_path}")
            if self.health():
                return
            time.sleep(0.4)
        raise RuntimeError(f"backend did not become healthy; see {self.log_path}")

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None

    def restart(self, timeout: float = 30.0) -> None:
        self.stop()
        time.sleep(0.5)
        self.start(timeout)

    def health(self) -> bool:
        try:
            with urllib.request.urlopen(
                    f"{BASE_URL}/api/v1/health", timeout=1.5) as r:
                return r.status == 200
        except Exception:
            return False


# ---------------------------------------------------------------------------
# GUI-side environment (must be set before importing core.connected / ui)
# ---------------------------------------------------------------------------

def prepare_gui_env(data_dir: Path) -> None:
    """Point the desktop side at the isolated backend + credential dir."""
    os.environ["MARWANA_CONNECTED_BASE_URL"] = BASE_URL
    os.environ["MARWANAOS_DATA_DIR"] = str(data_dir)


# ---------------------------------------------------------------------------
# Widget helpers (customtkinter is Tk underneath)
# ---------------------------------------------------------------------------

def all_widgets(widget, out=None):
    out = out if out is not None else []
    out.append(widget)
    for child in widget.winfo_children():
        try:
            all_widgets(child, out)
        except Exception:
            pass
    return out


def _text_of(widget) -> str:
    for attr in ("_text_label",):
        lbl = getattr(widget, attr, None)
        if lbl is not None:
            try:
                return str(lbl.cget("text") or "")
            except Exception:
                pass
    for meth in ("get",):
        fn = getattr(widget, meth, None)
        if callable(fn):
            try:
                val = fn()
                if isinstance(val, str):
                    return val
            except Exception:
                pass
    try:
        return str(widget.cget("text") or "")
    except Exception:
        return ""


def _is_button(w) -> bool:
    import customtkinter as ctk
    import tkinter as tk
    return isinstance(w, (ctk.CTkButton, tk.Button))


def find_button(widget, text: str):
    """First button widget whose label matches exactly."""
    for w in all_widgets(widget):
        if _is_button(w) and _text_of(w).strip() == text.strip():
            return w
    return None


def find_buttons(widget, text: str):
    return [w for w in all_widgets(widget)
            if _is_button(w) and _text_of(w).strip() == text.strip()]


def find_button_contains(widget, text: str):
    for w in all_widgets(widget):
        if _is_button(w) and \
                text.strip().lower() in _text_of(w).strip().lower():
            return w
    return None


def find_entry(widget, placeholder: str | None = None,
               index: int | None = None, occurrence: int = 0):
    import customtkinter as ctk
    entries = [w for w in all_widgets(widget)
               if isinstance(w, ctk.CTkEntry)]
    if placeholder is not None:
        matches = []
        for e in entries:
            try:
                if placeholder.lower() in str(
                        e.cget("placeholder_text") or "").lower():
                    matches.append(e)
            except Exception:
                pass
        if len(matches) > occurrence:
            return matches[occurrence]
        if matches:
            return matches[0]
    if index is not None and 0 <= index < len(entries):
        return entries[index]
    return entries[0] if entries else None


def set_entry(entry, text: str) -> None:
    entry.delete(0, "end")
    entry.insert(0, text)


def click(widget) -> None:
    try:
        widget.invoke()
    except Exception:
        widget.event_generate("<Button-1>")
        widget.event_generate("<ButtonRelease-1>")


def pump(root, seconds: float = 0.1) -> None:
    end = time.time() + seconds
    while time.time() < end:
        try:
            root.update()
        except Exception:
            pass
        time.sleep(0.02)


def wait_until(root, pred, timeout: float = 10.0,
               interval: float = 0.1) -> bool:
    """Pump the Tk loop until pred() is truthy or timeout."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            root.update()
        except Exception:
            pass
        try:
            if pred():
                return True
        except Exception:
            pass
        time.sleep(interval)
    return False


def window_text(widget) -> str:
    """All visible label/button text under a widget, space-joined."""
    parts = []
    for w in all_widgets(widget):
        t = _text_of(w).strip()
        if t:
            parts.append(t)
    return " ".join(parts)


# ---------------------------------------------------------------------------
# Dialog suppression (record instead of blocking the event loop)
# ---------------------------------------------------------------------------

_DIALOGS: list[dict] = []


def dialogs() -> list[dict]:
    """Live list of recorded dialog invocations (read-only use)."""
    return _DIALOGS
_DIALOG_ANSWERS: list = []          # queue of strings for askstring
_FILE_ANSWERS: list = []            # queue of paths for filedialog
_DIALOG_RESPONDER = None            # optional fn(prompt_text)->answer


def queue_dialog_answer(value) -> None:
    _DIALOG_ANSWERS.append(value)


def queue_file_answer(path) -> None:
    _FILE_ANSWERS.append(str(path))


def set_dialog_responder(fn) -> None:
    """fn(prompt: str, title: str|None) -> str|None; None = fall through."""
    global _DIALOG_RESPONDER
    _DIALOG_RESPONDER = fn


def patch_dialogs() -> list[dict]:
    """Replace tkinter messagebox/simpledialog/filedialog with recorders.

    Returns the live record list — entries: {kind, title, text, answer}.
    Test-only: real dialogs would block automation; we capture what the
    app *tried* to show the user, which is the assertion surface anyway.
    askstring answers come from queue_dialog_answer() / responder.
    """
    import tkinter.messagebox as mb
    import tkinter.simpledialog as sd
    import tkinter.filedialog as fd

    def _rec(kind, title=None, text=None, **kw):
        _DIALOGS.append({"kind": kind, "title": title,
                         "text": str(text), "answer": kw.get("answer")})
        return kw.get("answer", "")

    _YES = {"yes", "y", "true", "1", "ok"}

    def _mb(kind):
        def fn(*a, **k):
            ans = _DIALOG_ANSWERS.pop(0) if _DIALOG_ANSWERS else None
            _DIALOGS.append({"kind": kind, "title": a[0] if a else None,
                             "text": str(a[1]) if len(a) > 1 else "",
                             "answer": ans})
            if kind.startswith("ask"):
                return str(ans).strip().lower() in _YES if ans is not None \
                    else False
            return None
        return fn

    for name in ("showinfo", "showwarning", "showerror", "askyesno",
                 "askokcancel", "askretrycancel", "askyesnocancel"):
        if hasattr(mb, name):
            setattr(mb, name, _mb(name))

    def _askstring(title=None, prompt="", **kw):
        answer = None
        if _DIALOG_RESPONDER is not None:
            try:
                answer = _DIALOG_RESPONDER(str(prompt), title)
            except Exception:
                answer = None
        if answer is None and _DIALOG_ANSWERS:
            answer = _DIALOG_ANSWERS.pop(0)
        _DIALOGS.append({"kind": "askstring", "title": title,
                         "text": str(prompt), "answer": answer})
        return answer if answer is not None else ""

    if hasattr(sd, "askstring"):
        sd.askstring = _askstring
    if hasattr(sd, "askinteger"):
        sd.askinteger = lambda *a, **k: _rec("askinteger", *a, **k)

    def _askopen(*a, **k):
        ans = _FILE_ANSWERS.pop(0) if _FILE_ANSWERS else ""
        _DIALOGS.append({"kind": "askopenfilename",
                         "title": a[0] if a else k.get("title"),
                         "text": "", "answer": ans})
        return ans

    fd.askopenfilename = _askopen
    fd.asksaveasfilename = lambda *a, **k: (
        _DIALOGS.append({"kind": "asksaveasfilename",
                         "title": a[0] if a else k.get("title"),
                         "text": "",
                         "answer": _FILE_ANSWERS[-1] if _FILE_ANSWERS
                         else ""}),
        _FILE_ANSWERS.pop(0) if _FILE_ANSWERS else "")[1]
    return _DIALOGS


# ---------------------------------------------------------------------------
# Marshalled GUI driver — correct Tk threading model
#
# Product worker threads post to the Tk loop via ``window.after(0, ...)``
# and read Tk state from it. The main thread must therefore stay inside
# ``mainloop()`` at all times; ALL widget inspection/mutation is marshalled
# onto it. Scenario logic runs on a separate driver thread.
# ---------------------------------------------------------------------------

class Gui:
    """Marshals callable execution onto the Tk main thread."""

    def __init__(self, root):
        import threading
        self.root = root
        self._tls = threading.local()

    @property
    def on_main(self) -> bool:
        import threading
        return getattr(self._tls, "main", False)

    def call(self, fn, *args, **kwargs):
        """Run fn(*args) on the Tk thread; block caller until done."""
        import threading
        if self.on_main:
            return fn(*args, **kwargs)
        done = threading.Event()
        box: dict = {}

        def _run():
            self._tls.main = True
            try:
                box["value"] = fn(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001
                box["error"] = exc
            finally:
                done.set()

        self.root.after(0, _run)
        if not done.wait(timeout=30):
            raise TimeoutError(f"marshalled call timed out: {fn}")
        if "error" in box:
            raise box["error"]
        return box.get("value")

    def wait_until(self, pred, timeout: float = 10.0,
                   interval: float = 0.1) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                if self.call(pred):
                    return True
            except Exception:
                pass
            time.sleep(interval)
        return False

    def pump(self, seconds: float = 0.1) -> None:
        time.sleep(seconds)


# ---------------------------------------------------------------------------
# Screenshots
# ---------------------------------------------------------------------------

def screenshot(widget, name: str, bbox: tuple | None = None) -> Path | None:
    try:
        from PIL import ImageGrab
        ARTIFACTS.mkdir(parents=True, exist_ok=True)
        if bbox is None:
            bbox = (widget.winfo_rootx(), widget.winfo_rooty(),
                    widget.winfo_rootx() + widget.winfo_width(),
                    widget.winfo_rooty() + widget.winfo_height())
        img = ImageGrab.grab(bbox=bbox, all_screens=True)
        path = ARTIFACTS / f"{name}.png"
        img.save(path)
        return path
    except Exception:
        return None


def widget_bbox(widget) -> tuple:
    return (widget.winfo_rootx(), widget.winfo_rooty(),
            widget.winfo_rootx() + widget.winfo_width(),
            widget.winfo_rooty() + widget.winfo_height())


def dump_widget_tree(widget, path: Path | None = None,
                     max_depth: int = 8) -> str:
    """Text representation of the widget tree for failure forensics."""
    lines = []

    def rec(w, depth):
        if depth > max_depth:
            return
        try:
            cls = w.winfo_class()
            txt = _text_of(w).strip().replace("\n", " ")[:80]
            lines.append("  " * depth + f"{cls} {getattr(w, '_name', '')} "
                         f"{txt!r}")
        except Exception:
            return
        for c in w.winfo_children():
            rec(c, depth + 1)

    rec(widget, 0)
    out = "\n".join(lines)
    if path:
        path.write_text(out, encoding="utf-8")
    return out
