"""B-1 regressie: File Manager launch + navigatie-callbacks.

Gevonden door tools/app_cycle_stress.py (Fase 4D.1):
``nav_button("↑", go_up, ...)`` evalueerde ``go_up`` vóór de lokale
``def`` → UnboundLocalError bij élke launch. Fix: lambda-deferred
callbacks (zelfde stijl als ``lambda: go(-1)``).

Dekt: import/initialisatie, toolbar-callbacks, omhoog-navigatie,
herhaald open/close.
"""
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import customtkinter as ctk  # noqa: E402


def _all_widgets(w):
    yield w
    try:
        for c in w.winfo_children():
            yield from _all_widgets(c)
    except Exception:
        pass


def _find_entry(win):
    for w in _all_widgets(win):
        if isinstance(w, ctk.CTkEntry):
            return w
    return None


def _find_button(win, text):
    for w in _all_widgets(win):
        if isinstance(w, ctk.CTkButton):
            try:
                if w.cget("text") == text:
                    return w
            except Exception:
                pass
    return None


def _pump(root, seconds=0.4):
    end = time.time() + seconds
    while time.time() < end:
        try:
            root.update()
        except Exception:
            return
        time.sleep(0.02)


class TestFileManagerNav(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = ctk.CTk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:
            pass

    def _open(self):
        from apps.file_manager import open_files
        before = set(self.root.winfo_children())
        open_files(self.root)
        _pump(self.root, 0.8)
        new = [w for w in self.root.winfo_children()
               if w not in before]
        self.assertTrue(new, "geen File Manager-venster geopend")
        return new[0]

    def test_launch_and_toolbar_callbacks(self):
        """Launch mag niet raisen; ↑/⟳-knoppen bestaan en zijn klikbaar."""
        win = self._open()
        self.assertTrue(win.winfo_exists())
        up = _find_button(win, "↑")
        refresh = _find_button(win, "⟳")
        self.assertIsNotNone(up, "omhoog-knop niet gevonden")
        self.assertIsNotNone(refresh, "refresh-knop niet gevonden")
        # De regressie: commands zijn lambdas — invoke mag niet raisen.
        up.invoke()
        _pump(self.root)
        refresh.invoke()
        _pump(self.root)
        win.destroy()
        _pump(self.root, 0.3)

    def test_go_up_navigates_to_parent(self):
        """Echte omhoog-navigatie: subdir → parent pad in entry."""
        with tempfile.TemporaryDirectory() as td:
            sub = Path(td) / "subdir"
            sub.mkdir()
            win = self._open()
            entry = _find_entry(win)
            self.assertIsNotNone(entry)
            entry.delete("0", "end")
            entry.insert("0", str(sub))
            entry.event_generate("<Return>")
            _pump(self.root, 0.8)
            self.assertIn("subdir", entry.get())
            up = _find_button(win, "↑")
            up.invoke()
            _pump(self.root, 0.8)
            self.assertNotIn("subdir", entry.get(),
                             "go_up navigeerde niet naar parent")
            win.destroy()
            _pump(self.root, 0.3)

    def test_repeated_open_close(self):
        """3× open/close zonder errors of achtergebleven vensters."""
        from core import window_manager as wm
        for _ in range(3):
            win = self._open()
            win.destroy()
            _pump(self.root, 0.3)
        leftovers = [w for w in list(getattr(wm, "OPEN_WINDOWS", []))
                     if getattr(wm, "_window_alive", lambda x: True)(w)]
        self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
