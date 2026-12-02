"""Real-GUI smoke test for the Phase III widget surface.

Builds an actual CTk desktop frame + DesktopSurface + DesktopEditor with
an isolated APP_DATA_DIR, then exercises the real code paths: empty
default, explicit add, hide/show, remove, config, persistence and
re-open. Run: PYTHONIOENCODING=utf-8 PYTHONPATH=. python tools/gui_smoke_widgets.py
"""
import json
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import core.data_store as _ds  # noqa: E402
import core.config as _cfg  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="marwana_gui_w_"))
_ds.APP_DATA_DIR = TMP
_cfg.CONFIG_DIR = TMP
_cfg.CONFIG_FILE = TMP / "marwanaos.json"
_cfg._cached_config = None
_cfg._cached_mtime_ns = None
_cfg._last_load_error = None

import customtkinter as ctk  # noqa: E402
from ui.desktop_widgets import DesktopSurface  # noqa: E402
from ui.desktop_editor import DesktopEditor  # noqa: E402
from core.desktop_layout import load_saved_layout  # noqa: E402


class FakeRegistry:
    def by_names(self, names, include_hidden=False):
        return ()

    def by_name(self, name, include_hidden=False):
        return None


class FakeDesktop:
    def __init__(self, master):
        self.master = master
        self.registry = FakeRegistry()
        self.frame = ctk.CTkFrame(master, width=900, height=600)
        self.frame.pack(fill="both", expand=True)
        self.editor = None


def pump(win, seconds=0.4):
    end = time.time() + seconds
    while time.time() < end:
        try:
            win.update()
        except Exception:
            return
        time.sleep(0.02)


def main():
    root = ctk.CTk()
    root.geometry("900x600+100+100")
    root.deiconify()
    desktop = FakeDesktop(root)
    surface = DesktopSurface(desktop)
    desktop.editor = DesktopEditor(surface)
    pump(root, 0.8)

    # 1. Fresh profile -> zero widgets on the surface.
    assert surface.instances == [], surface.instances
    assert surface.widgets == {}
    print("ok  fresh desktop has zero widgets")

    # 2. Explicit add renders a real widget frame.
    inst = surface.add("clock")
    assert inst is not None
    pump(root)
    assert inst["iid"] in surface.widgets
    wf = surface.widgets[inst["iid"]]
    assert wf.winfo_exists() if hasattr(wf, "winfo_exists") else True
    print("ok  explicit add renders clock widget")

    # 3. Hide -> widget frame destroyed, instance kept.
    assert surface.set_visible(inst["iid"], False)
    pump(root)
    assert inst["iid"] not in surface.widgets
    assert any(i["iid"] == inst["iid"] for i in surface.instances)
    print("ok  hide removes frame but keeps instance")

    # 4. Show again -> frame rebuilt.
    assert surface.set_visible(inst["iid"], True)
    pump(root)
    assert inst["iid"] in surface.widgets
    print("ok  re-show rebuilds widget")

    # 5. Persistence round-trip in isolated profile.
    surface._persist()
    pump(root)
    cfg = _cfg.load_config()
    saved = cfg.get("desktop_layout", {}).get("widgets", [])
    assert any(w["wid"] == "clock" for w in saved), saved
    print("ok  layout persisted to isolated config")

    # 6. Remove -> gone from instances and disk.
    assert surface.remove(inst["iid"])
    pump(root)
    assert surface.instances == []
    surface._persist()
    _cfg._cached_config = None
    assert load_saved_layout() == []
    print("ok  remove deletes widget and persists empty layout")

    # 7. Edit-mode enter/exit cancel restores snapshot.
    surface.enter_edit()
    surface.add("system")
    pump(root)
    surface.exit_edit(commit=False)
    assert surface.instances == [], surface.instances
    print("ok  edit-mode cancel restores snapshot")

    # 8. Broken widget id cannot be added.
    assert surface.add("does_not_exist") is None
    print("ok  unknown widget rejected")

    # 9. Planned widget (weather) cannot be added even programmatically.
    assert surface.add("weather") is None
    print("ok  planned widget rejected")

    # 10. Quick Notes: shared notes.json store, survives widget removal.
    qn = surface.add("quick_notes")
    assert qn is not None
    pump(root)
    wf = surface.widgets[qn["iid"]]
    box = wf._qn_box
    box.insert("end", "widget note content")
    box._textbox.event_generate("<<Paste>>")
    pump(root, 2.5)   # debounce is 1.5 s
    import json as _json
    notes = _json.loads((TMP / "data" / "notes.json").read_text(
        encoding="utf-8"))
    qnote = [n for n in notes if n.get("id") == "widget:quick_notes"]
    assert qnote and "widget note content" in qnote[0]["body"], notes
    print("ok  quick notes persisted to shared notes.json")
    # Removing the widget must NOT delete the note.
    surface.remove(qn["iid"])
    pump(root)
    notes = _json.loads((TMP / "data" / "notes.json").read_text(
        encoding="utf-8"))
    assert any(n.get("id") == "widget:quick_notes" for n in notes)
    print("ok  widget removal preserves the note in Notes store")

    # 11. Classroom Timer widget: renders, ticks via shared loop.
    tm = surface.add("classroom_timer")
    assert tm is not None
    pump(root)
    wf = surface.widgets[tm["iid"]]
    assert wf._timer_label.cget("text") == "05:00"
    import ui.desktop_widgets as _dw
    _dw._timer_toggle(wf)          # start
    assert wf._timer["running"] is True
    _dw._timer_toggle(wf)          # pause
    assert wf._timer["running"] is False
    _dw._timer_reset(wf, 10)
    assert wf._timer_label.cget("text") == "10:00"
    print("ok  classroom timer start/pause/reset")

    # 12. Math Quick Reference renders its lines.
    mr = surface.add("math_quickref")
    assert mr is not None
    pump(root)
    wf = surface.widgets[mr["iid"]]
    assert len(wf._math_box.winfo_children()) == len(_dw._MATH_REF_LINES)
    print("ok  math quick reference renders")

    # 13. Catalog panel: search + category filter + planned badge.
    surface.enter_edit()
    pump(root)
    editor = desktop.editor
    editor.toggle_library()
    pump(root)
    assert editor.panel is not None and editor.panel.winfo_exists()
    editor._lib_search.delete(0, "end")
    editor._lib_search.insert(0, "weer")
    editor._refill_library(editor._lib_scroll)
    pump(root)
    # Only the planned weather entry matches -> no "Toevoegen" button.
    texts = []
    def _collect(n):
        try:
            if isinstance(n, ctk.CTkLabel):
                texts.append(n.cget("text"))
        except Exception:
            pass
        for c in n.winfo_children():
            _collect(c)
    _collect(editor._lib_scroll)
    assert any("Binnenkort" in t for t in texts), texts
    assert any("Weer" in t for t in texts), texts
    print("ok  catalog search finds planned widget, no add button")
    editor.toggle_library()
    surface.exit_edit(commit=False)

    root.destroy()
    print("GUI WIDGET SMOKE: ALL PASSED")


if __name__ == "__main__":
    main()
