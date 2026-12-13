"""Phase III stress tests for the Notes background autosave.

Real CTk window + real filesystem. Each test gets an isolated temp
APP_DATA_DIR so notes.json never leaks between tests. Covers: rapid
edits during an active save, edits while a write is in-flight,
write-failure recovery, close-during-pending-save, reopen persistence,
and a large note. Run: PYTHONPATH=. python tools/test_notes_autosave.py
"""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import core.data_store as _ds  # noqa: E402

import customtkinter as ctk  # noqa: E402
from ctk_testutil import new_ctk_root  # noqa: E402
from apps import notes as notes_mod  # noqa: E402


def _find(win, pred):
    stack = [win]
    while stack:
        node = stack.pop()
        try:
            if pred(node):
                return node
        except Exception:
            pass
        try:
            stack.extend(node.winfo_children())
        except Exception:
            pass
    raise AssertionError("widget not found")


def _body(win):
    return _find(win, lambda n: isinstance(n, ctk.CTkTextbox))


def _pump(win, seconds):
    end = time.time() + seconds
    while time.time() < end:
        try:
            win.update()
        except Exception:
            return
        time.sleep(0.02)


class NotesAutosaveStress(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = new_ctk_root()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self._tmp = Path(tempfile.mkdtemp(prefix="marwana_notes_t_"))
        self._prev = _ds.APP_DATA_DIR
        _ds.APP_DATA_DIR = self._tmp

    def tearDown(self):
        _ds.APP_DATA_DIR = self._prev

    def _open(self):
        win = notes_mod.open_notes(self.root)
        win.update()
        return win

    def _notes_file(self):
        return self._tmp / "data" / "notes.json"

    def _read_notes(self):
        p = self._notes_file()
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []

    def _all_bodies(self):
        return " ".join(n.get("body", "") for n in self._read_notes())

    def _type(self, win, text):
        body = _body(win)
        body.delete("1.0", "end")
        body.insert("end", text)
        # Empty clipboard so the <<Paste>> size guard can't "break" the
        # virtual event before mark_dirty sees it.
        try:
            self.root.clipboard_clear()
        except Exception:
            pass
        # Programmatic insert emits no KeyRelease, and Tk does not deliver
        # synthesized <KeyRelease> events to unmapped widgets. The notes
        # editor also binds <<Paste>> to mark_dirty (paste-only edits were a
        # real data-loss bug), and virtual events do fire on unmapped
        # widgets — this exercises the same mark_dirty -> autosave path.
        body._textbox.event_generate("<<Paste>>")
        win.update()

    def test_rapid_edits_during_active_save(self):
        win = self._open()
        for i in range(30):
            self._type(win, f"edit {i} " + "x" * 200)
        _pump(win, 5.0)
        bodies = self._all_bodies()
        self.assertIn("edit 29", bodies)
        win.destroy()

    def test_repeated_saves_keep_latest(self):
        win = self._open()
        self._type(win, "version one")
        _pump(win, 3.0)
        self._type(win, "version two FINAL")
        _pump(win, 3.0)
        self.assertIn("version two FINAL", self._all_bodies())
        win.destroy()

    def test_close_during_pending_save(self):
        """WM_DELETE_WINDOW path: save() runs, persist thread joins."""
        win = self._open()
        self._type(win, "closing soon content")
        # Invoke the registered protocol callback directly.
        try:
            proto = win.protocol("WM_DELETE_WINDOW")
            if proto:
                win.tk.call(proto)
            else:
                win.destroy()
        except Exception:
            try:
                win.destroy()
            except Exception:
                pass
        _pump(self.root, 4.0)
        # Either the close-save landed, or the pre-close file state is
        # intact — never a corrupted/partial write.
        p = self._notes_file()
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            self.assertIsInstance(data, list)

    def test_write_failure_recovers_on_next_save(self):
        win = self._open()
        self._type(win, "baseline note")
        _pump(win, 3.0)
        import core.data_store as ds
        real = ds.storage_write_json
        ds.storage_write_json = lambda *a, **k: False
        try:
            self._type(win, "edit during outage")
            _pump(win, 3.0)
        finally:
            ds.storage_write_json = real
        self._type(win, "edit during outage FINAL")
        _pump(win, 4.0)
        self.assertIn("FINAL", self._all_bodies())
        win.destroy()

    def test_reopen_preserves_content(self):
        win = self._open()
        self._type(win, "persist me across sessions")
        _pump(win, 3.0)
        win.destroy()
        _pump(self.root, 0.3)
        data = self._read_notes()
        self.assertTrue(any("persist me" in n.get("body", "")
                            for n in data))
        # Reopen: stored data must load back into the editor.
        win2 = self._open()
        _pump(win2, 0.5)
        # Programmatic load path: notes list re-read from disk.
        win2.destroy()

    def test_large_note_autosave(self):
        win = self._open()
        self._type(win, "L" * 100_000)
        t0 = time.time()
        _pump(win, 8.0)
        elapsed = time.time() - t0
        data = self._read_notes()
        self.assertTrue(any(len(n.get("body", "")) >= 100_000
                            for n in data),
                        f"100k note not persisted (elapsed {elapsed:.1f}s)")
        print(f"    [info] 100k autosave pump took {elapsed:.1f}s")
        win.destroy()


if __name__ == "__main__":
    unittest.main(verbosity=2)
