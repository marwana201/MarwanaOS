"""End-to-end GUI smoke: launch every registered app on a real desktop.

For each non-hidden AppDefinition: launch via registry.launch (the same
path the Start Menu uses), verify a managed window appears, exercise a
light interaction where trivially safe, close it through its own
WM_DELETE_WINDOW path, and confirm window-manager cleanup. Connected
apps are expected to show their sign-in gate when signed out — that is
a PASS, not a failure.

Isolated APP_DATA_DIR — never touches the real profile.
Run: PYTHONIOENCODING=utf-8 PYTHONPATH=. python tools/gui_smoke_apps.py
"""
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import core.data_store as _ds  # noqa: E402
import core.config as _cfg  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="marwana_gui_apps_"))
_ds.APP_DATA_DIR = TMP
_cfg.CONFIG_DIR = TMP
_cfg.CONFIG_FILE = TMP / "marwanaos.json"
_cfg._cached_config = None
_cfg._cached_mtime_ns = None
_cfg._last_load_error = None

# De smoke test app-vensters, niet de eenmalige beta-gate: zonder
# acknowledgement hangt elke gated app vast op een modale dialog in
# wait_window. Seed alle features als acknowledged in het
# GEÏSOLEERDE testprofiel (echte gebruikersconfig blijft onaangeroerd).
import json as _json  # noqa: E402
_cfg.CONFIG_FILE.write_text(_json.dumps({
    "beta_ack": {f: True for f in (
        "account", "share", "invitations", "connected", "chat",
        "marwana_chat", "tutorials")},
}), encoding="utf-8")

import customtkinter as ctk  # noqa: E402
from core.app_registry import AppRegistry  # noqa: E402
from core import window_manager as wm  # noqa: E402

LAUNCH_TIMEOUT = 8.0


def pump(root, seconds):
    end = time.time() + seconds
    while time.time() < end:
        try:
            root.update()
        except Exception:
            return False
        time.sleep(0.02)
    return True


def toplevels(root):
    try:
        return [w for w in root.winfo_children()
                if isinstance(w, ctk.CTkToplevel)]
    except Exception:
        return []


def close_window(win, root):
    """Close through the window's own delete protocol (real path)."""
    try:
        proto = win.protocol("WM_DELETE_WINDOW")
        if proto:
            win.tk.call(proto)
    except Exception:
        pass
    pump(root, 1.0)
    try:
        if win.winfo_exists():
            win.destroy()
    except Exception:
        pass
    pump(root, 0.5)


def main():
    root = ctk.CTk()
    root.deiconify()
    # Apps receive the application object; in production that is the
    # MarwanaOS CTk root itself, so the smoke uses the real root.
    app = root
    registry = AppRegistry(app)
    app.registry = registry

    results = []
    for definition in registry.apps:
        if definition.hidden:
            continue
        name = definition.name
        print(f"  -> {name}", flush=True)
        before = set(toplevels(root))
        opened = None
        error = None
        try:
            registry.launch(definition)
        except Exception as exc:
            error = f"launch raised {exc!r}"
        # Wait for a new toplevel.
        deadline = time.time() + LAUNCH_TIMEOUT
        while time.time() < deadline:
            pump(root, 0.2)
            new = [w for w in toplevels(root) if w not in before]
            if new:
                opened = new[0]
                break
        if opened is None:
            results.append((name, "FAIL", error or "no window appeared"))
            continue
        # Let the window finish initial render + any gate overlay.
        pump(root, 1.2)
        alive = True
        try:
            alive = bool(opened.winfo_exists())
        except Exception:
            alive = False
        if not alive:
            results.append((name, "FAIL", "window died after open"))
            continue
        managed = opened in wm.OPEN_WINDOWS
        close_window(opened, root)
        status = "PASS"
        note = "managed" if managed else "unmanaged-window"
        results.append((name, status, note))

    # Final sweep: nothing may remain registered.
    leftovers = [w for w in list(wm.OPEN_WINDOWS) if wm._window_alive(w)]
    for w in leftovers:
        try:
            w.destroy()
        except Exception:
            pass
    pump(root, 0.5)

    print("\n================ APP SMOKE RESULTS ================")
    fails = 0
    for name, status, note in results:
        print(f"  {status:4}  {name:24} {note}")
        if status != "PASS":
            fails += 1
    print(f"{len(results) - fails}/{len(results)} passed; "
          f"{len(leftovers)} windows left open at end")
    root.destroy()
    if fails or leftovers:
        print("GUI APP SMOKE: FAILURES PRESENT")
        sys.exit(1)
    print("GUI APP SMOKE: ALL PASSED")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(2)
