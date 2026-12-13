"""Fase 4E.2 — small-screen dialog/window bounds.

Verifies that ``clamp_geometry_to_work_area`` shrinks + centres
windows that exceed the work area, leaves fitting windows untouched,
and that ``register_window`` applies it once the real geometry has
materialised (geometry() reports 160x160 until mapping).
"""
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import customtkinter as ctk

import core.window_manager as wm
from ctk_testutil import new_ctk_root


def _pump(root, n=8, delay=0.03):
    for _ in range(n):
        root.update()
        time.sleep(delay)


class ClampPure(unittest.TestCase):
    """Unit tests on the geometry-string math (work area mocked)."""

    WORK = (0, 0, 800, 600)  # 800x600 logical work area

    def _clamp(self, geom):
        with mock.patch.object(wm, "get_work_area",
                               return_value=self.WORK):
            return wm.clamp_geometry_to_work_area(object(), geom)

    def test_fitting_geometry_unchanged(self):
        self.assertEqual(self._clamp("600x400"), "600x400")
        self.assertEqual(self._clamp("600x400+50+50"), "600x400+50+50")

    def test_oversized_shrunk_and_centred(self):
        out = self._clamp("1360x840")
        w, h, x, y = self._parse(out)
        self.assertLessEqual(w, 800)
        self.assertLessEqual(h, 600)
        self.assertGreaterEqual(x, 0)
        self.assertGreaterEqual(y, 0)
        self.assertLessEqual(x + w, 800)
        self.assertLessEqual(y + h, 600)

    def test_position_pulled_inside(self):
        out = self._clamp("400x300+900+500")
        w, h, x, y = self._parse(out)
        self.assertLessEqual(x + w, 800)
        self.assertLessEqual(y + h, 600)
        self.assertGreaterEqual(x, 0)
        self.assertGreaterEqual(y, 0)

    def test_negative_position_clamped(self):
        out = self._clamp("400x300-200-100")
        _w, _h, x, y = self._parse(out)
        self.assertGreaterEqual(x, 0)
        self.assertGreaterEqual(y, 0)

    def test_garbage_passthrough(self):
        self.assertEqual(self._clamp("not-a-geometry"), "not-a-geometry")
        self.assertEqual(self._clamp(""), "")

    @staticmethod
    def _parse(geom):
        import re
        m = re.match(r"^(\d+)x(\d+)([+-]\d+)?([+-]\d+)?$", geom)
        assert m, geom
        return (int(m.group(1)), int(m.group(2)),
                int(m.group(3) or 0), int(m.group(4) or 0))


class RegisterClamp(unittest.TestCase):
    """Real CTk windows: oversized request must end inside work area."""

    def setUp(self):
        self.root = new_ctk_root()
        self.created = []

    def tearDown(self):
        for w in self.created:
            try:
                wm.close_managed_window(w)
            except Exception:
                pass
        try:
            self.root.destroy()
        except Exception:
            pass

    def _open(self, geom):
        w = ctk.CTkToplevel(self.root)
        w.geometry(geom)
        wm.register_window(w, "4E2-TEST")
        self.created.append(w)
        _pump(self.root)
        return w

    def _inside_work(self, w):
        g = wm.get_work_area(w)
        parts = (w.geometry().replace("x", " ")
                 .replace("+", " ").split())
        ww, hh, x, y = (int(parts[0]), int(parts[1]),
                        int(parts[2]), int(parts[3]))
        return (ww <= g[2] and hh <= g[3]
                and x >= g[0] and y >= g[1]
                and x + ww <= g[0] + g[2]
                and y + hh <= g[1] + g[3]), (ww, hh, x, y), g

    def test_oversized_window_clamped(self):
        # Request far beyond any plausible work area.
        w = self._open("99999x99999")
        ok, rect, work = self._inside_work(w)
        self.assertTrue(ok, f"rect={rect} work={work}")

    def test_normal_window_untouched(self):
        w = self._open("500x400")
        ok, rect, work = self._inside_work(w)
        self.assertTrue(ok, f"rect={rect} work={work}")


class DialogClamp(unittest.TestCase):
    """open_dialog applies the same clamp to fixed dialog sizes."""

    def setUp(self):
        self.root = new_ctk_root()

    def tearDown(self):
        try:
            self.root.destroy()
        except Exception:
            pass

    def test_open_dialog_oversized_clamped(self):
        from ui.dialogs import open_dialog
        dlg = open_dialog(self.root, title="4E2",
                          geometry="99999x99999", modal=False)
        try:
            _pump(self.root)
            g = wm.get_work_area(dlg)
            parts = (dlg.geometry().replace("x", " ")
                     .replace("+", " ").split())
            ww, hh = int(parts[0]), int(parts[1])
            self.assertLessEqual(ww, g[2])
            self.assertLessEqual(hh, g[3])
        finally:
            try:
                dlg.destroy()
            except Exception:
                pass


if __name__ == "__main__":
    unittest.main(verbosity=2)
