"""Real-GUI smoke test for the Notes app: opens the actual window,
types, pastes (normal + oversized), waits for autosave, verifies
notes.json on disk, then closes. Run: python tools/gui_smoke_notes.py
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Redirect the data dir to a temp location so we never touch real
# user data. core.data_store binds APP_DATA_DIR at call time inside
# data_dir(), so patching the module attribute is sufficient.
import os
import tempfile
_tmp = tempfile.mkdtemp(prefix="marwana_notes_smoke_")

import customtkinter as ctk  # noqa: E402
import core.data_store as _ds  # noqa: E402
from pathlib import Path as _P
_ds.APP_DATA_DIR = _P(_tmp)
from core import text_limits  # noqa: E402
from apps.notes import open_notes  # noqa: E402


def find_body(win):
    """Locate the big CTkTextbox (note body) inside the window."""
    stack = [win]
    while stack:
        node = stack.pop()
        if isinstance(node, ctk.CTkTextbox):
            return node
        stack.extend(node.winfo_children())
    return None


def main():
    root = ctk.CTk()
    root.withdraw()
    win = open_notes(root)
    win.update()
    body = find_body(win)
    assert body is not None, "note body textbox not found"
    inner = body._textbox

    # 1. normal typing
    body.focus_set()
    body.insert("end", "GUI smoke ")
    # 2. normal paste — deliver <<Paste>> to the inner tk Text, which is
    #    where Tk routes real paste events and where the guard binds.
    inner.clipboard_clear()
    inner.clipboard_append("paste-ok ")
    inner.event_generate("<<Paste>>")
    win.update()
    # 3. oversized paste must be rejected (messagebox suppressed via
    #    on_reject not set -> default shows a dialog; we monkeypatch)
    import tkinter.messagebox as mb
    mb.showwarning = lambda *a, **k: print("  [guard]", a[1][:80])
    big = "Z" * (text_limits.limit_for("note_body") + 5)
    inner.clipboard_clear()
    inner.clipboard_append(big)
    inner.event_generate("<<Paste>>")
    win.update()
    content = body.get("1.0", "end-1c")
    assert "Z" * 100 not in content, "oversized paste leaked into editor"
    assert "paste-ok" in content
    print("oversized paste rejected; content preserved:",
          repr(content[:60]))

    # Programmatic insert() emits no <KeyRelease>, so mark_dirty never
    # ran. Real typing does — simulate it to trigger the autosave path.
    inner.event_generate("<KeyRelease>")
    win.update()

    # 4. wait for autosave (1.5s debounce + async write)
    deadline = time.time() + 10
    notes_file = None
    while time.time() < deadline:
        win.update()
        for cand in Path(_tmp).rglob("notes.json"):
            notes_file = cand
        if notes_file and notes_file.stat().st_size > 10:
            break
        time.sleep(0.2)
    assert notes_file, "notes.json was never written"
    data = json.loads(notes_file.read_text(encoding="utf-8"))
    assert any("paste-ok" in n.get("body", "") for n in data), \
        f"saved note missing pasted content: {data!r:.200}"
    print("autosave persisted:", notes_file, "notes:", len(data))

    win.destroy()
    root.update()
    print("GUI SMOKE: PASS")


if __name__ == "__main__":
    main()
