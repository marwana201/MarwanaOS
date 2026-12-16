"""Manual-acceptance defect regression — app-bound tutorials vs. closed apps.

Reported during Phase-10 manual acceptance: ``notes.basics`` showed the
"target unavailable" notice on the title step.  Investigation showed the
target pipeline itself is correct — every faithful reproduction (mapped
and withdrawn windows, single and multiple Notes instances, open/close/
reopen) resolves ``notes.editor.title`` fine.  The real defect is one
layer up: ``capabilities.app_available`` means *installed*, but tutorial
targets only exist while the app WINDOW is open, and nothing ever opened
it.  With Notes closed, every targeted step honestly reports
``not_registered`` -> ST_BLOCKED and the tutorial can never complete.

Fix: ``TutorialEngine.start_tutorial`` calls an injected app launcher
(``set_app_launcher``, installed by main.py) when an app-bound tutorial
has targeted steps but none of its targets are live.  The engine stays
Tk-free; the launcher opens the app through the real AppRegistry, after
which targets register synchronously and the first step resolves.

Run: PYTHONPATH=. python tools/test_tutorial_app_launch.py
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="marwanaos_app_launch_"))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import customtkinter as ctk  # noqa: E402

import apps.notes as notes_app  # noqa: E402
from core.tutorials import catalog, capabilities, engine as E  # noqa: E402
from core.tutorials.targets import (get_registry,  # noqa: E402
                                    reset_registry_for_tests)

NOTES_TIDS = ("notes.sidebar.search", "notes.editor.title",
              "notes.editor.body", "notes.sidebar.panel")


def _reset():
    import shutil
    if _TMP.exists():
        shutil.rmtree(_TMP, ignore_errors=True)
    _TMP.mkdir(parents=True, exist_ok=True)
    (_TMP / "data").mkdir(exist_ok=True)
    (_TMP / "logs").mkdir(exist_ok=True)
    catalog.reset_catalog_for_tests()
    reset_registry_for_tests()
    E.set_app_launcher(None)


def _fake_notes_open(reg):
    """Stand-in for open_notes(): register live records for every
    notes.* target the tutorial references (non-Tk widgets)."""
    for tid in NOTES_TIDS:
        reg.register_target(tid, "Notes", "Notes:test:1",
                            widget=object(), use_weakref=False,
                            alive_fn=lambda: True)


class AppLaunchTests(unittest.TestCase):
    """Engine-level behavior with a spy/injected launcher."""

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

    def setUp(self):
        _reset()
        self.reg = get_registry()
        self.events = []
        self.cat = catalog.get_catalog()
        self.cat.load_builtin()
        self.eng = E.TutorialEngine(
            catalog=self.cat, registry=self.reg,
            capabilities=capabilities.Capabilities(
                app_available=lambda a: True, current_version="1.0.0",
                probes={"whiteboard": lambda: True}),
            on_event=lambda e: self.events.append(e))
        self.calls = []
        E.set_app_launcher(self._spy)

    def tearDown(self):
        E.set_app_launcher(None)
        try:
            self.eng.cancel_tutorial()
        except Exception:
            pass
        self.root.update()

    def _spy(self, app_id):
        self.calls.append(app_id)
        _fake_notes_open(self.reg)   # simulate the window opening
        return True

    def _statuses(self):
        return [e.get("target_status") for e in self.events
                if e.get("type") == "step"]

    # -- the defect ---------------------------------------------------------
    def test_closed_app_launches_and_tutorial_completes(self):
        """Notes closed -> launcher opens it -> every step resolves ok."""
        self.assertIsNotNone(self.eng.start_tutorial("notes.basics"))
        self.assertEqual(self.calls, ["Notes"])
        # walk all steps like a user pressing Next
        for _ in range(6):
            self.eng.next_step()
        self.assertEqual(self.eng.state, E.ST_IDLE)
        statuses = [s for s in self._statuses() if s is not None]
        self.assertTrue(statuses)
        self.assertTrue(all(s == "ok" for s in statuses), statuses)

    def test_launcher_runs_before_first_target_check(self):
        """Ordering proof: targets registered inside the launcher are
        already visible to the very first _activate_step."""
        self.eng.start_tutorial("notes.basics")
        first = next(e for e in self.events if e.get("type") == "step")
        # welcome is read-only; force a targeted step
        self.eng.next_step()   # -> search (navigate, targeted)
        search_ev = [e for e in self.events
                     if e.get("type") == "step"
                     and e.get("step_id") == "search"][-1]
        self.assertEqual(search_ev["target_status"], "ok")

    def test_open_app_never_launches_again(self):
        """Targets already live -> launcher must NOT fire (would open a
        duplicate window)."""
        _fake_notes_open(self.reg)
        self.eng.start_tutorial("notes.basics")
        self.assertEqual(self.calls, [])

    def test_readonly_tutorial_never_launches(self):
        """whiteboard.basics has zero target_ids -> nothing to aim at."""
        self.eng.start_tutorial("whiteboard.basics")
        self.assertEqual(self.calls, [])

    def test_shell_app_never_launches(self):
        """desktop.basics targets the shell itself — always present."""
        self.eng.start_tutorial("desktop.basics")
        self.assertEqual(self.calls, [])

    def test_launcher_failure_keeps_honest_block(self):
        """Launcher raising must not crash start_tutorial; steps block
        honestly with not_registered instead of inventing targets."""
        def boom(_app_id):
            raise RuntimeError("launch failed")
        E.set_app_launcher(boom)
        self.assertIsNotNone(self.eng.start_tutorial("notes.basics"))
        self.eng.next_step()   # -> search
        search_ev = [e for e in self.events
                     if e.get("type") == "step"
                     and e.get("step_id") == "search"][-1]
        self.assertEqual(search_ev["target_status"], "not_registered")
        self.assertEqual(self.eng.state, E.ST_BLOCKED)

    def test_launcher_noop_keeps_honest_block(self):
        """Launcher returning without opening -> honest block, no crash."""
        E.set_app_launcher(lambda _a: False)
        self.eng.start_tutorial("notes.basics")
        self.eng.next_step()
        self.assertEqual(self.eng.state, E.ST_BLOCKED)


class RealWindowLaunchTests(unittest.TestCase):
    """Real Notes windows: launcher fires only when truly closed."""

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

    def setUp(self):
        _reset()
        self.reg = get_registry()
        self.events = []
        self.cat = catalog.get_catalog()
        self.cat.load_builtin()
        self.eng = E.TutorialEngine(
            catalog=self.cat, registry=self.reg,
            capabilities=capabilities.Capabilities(
                app_available=lambda a: True, current_version="1.0.0"),
            on_event=lambda e: self.events.append(e))
        self.calls = []
        E.set_app_launcher(lambda a: self.calls.append(a) or False)
        self._wins = []

    def tearDown(self):
        E.set_app_launcher(None)
        for w in self._wins:
            try:
                w.destroy()
            except Exception:
                pass
        self._wins.clear()
        try:
            self.eng.cancel_tutorial()
        except Exception:
            pass
        self.root.update(); self.root.after(120); self.root.update()

    def _open_notes(self):
        w = notes_app.open_notes(self.root)
        self._wins.append(w)
        self.root.update(); self.root.after(60); self.root.update()
        return w

    def test_open_notes_window_skips_launcher(self):
        self._open_notes()
        self.eng.start_tutorial("notes.basics")
        self.assertEqual(self.calls, [])
        # and the tutorial actually resolves targets
        self.eng.next_step()  # search
        self.eng.next_step()  # title  <- the reported failing step
        ev = [e for e in self.events if e.get("type") == "step"
              and e.get("step_id") == "title"][-1]
        self.assertEqual(ev["target_status"], "ok")

    def test_closed_notes_window_triggers_launcher(self):
        w = self._open_notes()
        w.destroy()
        self._wins.remove(w)
        self.root.update(); self.root.after(150); self.root.update()
        self.eng.start_tutorial("notes.basics")
        self.assertEqual(self.calls, ["Notes"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
