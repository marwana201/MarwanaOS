"""WP-INSTALLER-PREMIUM-01 — first-run dialoog (taal + thema).

Gebruikt een echte CTkToplevel op de lokale display; slaat automatisch
over wanneer er geen display/Tk beschikbaar is (CI/headless).

Run: python tools/test_first_run_dialog.py
"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="marwanaos_firstrun_test_"))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    import customtkinter as ctk
    _tk_available = True
except Exception:
    _tk_available = False


@unittest.skipUnless(_tk_available, "customtkinter niet beschikbaar")
class FirstRunDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = ctk.CTk()
        cls.app.withdraw()
        cls.wins = []

    @classmethod
    def tearDownClass(cls):
        for w in cls.wins:
            try:
                w.destroy()
            except Exception:
                pass
        try:
            cls.app.destroy()
        except Exception:
            pass

    def _pump(self, seconds=0.4):
        end = time.time() + seconds
        while time.time() < end:
            self.app.update()
            time.sleep(0.02)

    def _find(self, widget, pred, out=None):
        out = out if out is not None else []
        try:
            if pred(widget):
                out.append(widget)
        except Exception:
            pass
        for ch in widget.winfo_children():
            self._find(ch, pred, out)
        return out

    def _click_text(self, root, text):
        for b in self._find(root, lambda w: isinstance(w, ctk.CTkButton)):
            try:
                if b.cget("text") == text:
                    b.invoke()
                    return True
            except Exception:
                continue
        return False

    def _seg_pick(self, win, index, label):
        segs = self._find(win, lambda w: isinstance(w, ctk.CTkSegmentedButton))
        self.assertTrue(segs, "geen segmented buttons gevonden")
        seg = segs[index]
        # Probeer eerst de echte segment-widget (CTkButton-achtig);
        # anders val terug op het interne command-callback.
        clicked = False
        for b in self._find(seg, lambda w: isinstance(w, ctk.CTkButton)):
            try:
                if b.cget("text") == label:
                    b.invoke()
                    clicked = True
                    break
            except Exception:
                continue
        if not clicked:
            seg._command(label)
        self._pump(0.3)

    def _current_win(self):
        # De heropende dialoog na een taal-switch is een nieuwe
        # CTkToplevel die we niet zelf vastleggen — zoek hem onder de app.
        toplevels = self._find(
            self.app, lambda w: isinstance(w, ctk.CTkToplevel))
        live = [w for w in toplevels if w.winfo_exists()]
        self.assertTrue(live, "geen living dialoogvenster")
        return live[-1]

    def test_accept_persists_language_and_theme(self):
        from core.config import load_config, save_config
        cfg = load_config()
        cfg["language"] = "nl"
        cfg["appearance"] = "dark"
        save_config(cfg)

        from ui.tutorials import welcome
        got = []
        win = welcome.show_first_run(on_done=lambda a: got.append(a))
        self.wins.append(win)
        self._pump()
        win = self._current_win()

        # Segmented buttons: [0]=taal, [1]=thema (volgorde van _choice_row)
        self._seg_pick(win, 1, "Licht")
        self._seg_pick(win, 0, "English")
        self._pump(0.6)

        # De taal-switch herbouwt de dialoog in het Engels.
        win = self._current_win()
        self.wins.append(win)
        self._seg_pick(win, 1, "Dark")
        self.assertTrue(self._click_text(win, "Get started"),
                        "'Get started'-knop niet gevonden in EN-dialoog")
        self._pump(0.4)

        self.assertEqual(got, [True])
        cfg2 = load_config()
        self.assertEqual(cfg2.get("language"), "en")
        self.assertEqual(cfg2.get("appearance"), "dark")

    def test_skip_returns_false(self):
        from core.config import load_config, save_config
        cfg = load_config()
        cfg["language"] = "nl"
        cfg["appearance"] = "light"
        save_config(cfg)

        from ui.tutorials import welcome
        got = []
        win = welcome.show_first_run(on_done=lambda a: got.append(a))
        self.wins.append(win)
        self._pump()
        win = self._current_win()
        self.assertTrue(self._click_text(win, "Overslaan"),
                        "'Overslaan'-knop niet gevonden in NL-dialoog")
        self._pump(0.4)
        self.assertEqual(got, [False])
        # Keuzes worden óók bij skip toegepast (voorkomt double-ask)
        cfg2 = load_config()
        self.assertEqual(cfg2.get("appearance"), "light")


if __name__ == "__main__":
    unittest.main(verbosity=2)
