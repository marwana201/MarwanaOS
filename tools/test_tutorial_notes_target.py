"""Manual-acceptance defect regression — multi-window target ambiguity.

Reported during Phase-10 manual acceptance: ``notes.basics`` step 4
("body") showed ``Target_Unavailable``.  Root cause: every ``open_notes``
call creates a NEW toplevel, so with two Notes windows open the same
``notes.*`` target_ids are registered in two scopes.  The engine's
unscoped lookup then reported TARGET_AMBIGUOUS -> ST_BLOCKED forever —
no way for the user to recover.

Fix: the engine deterministically binds an unscoped session to ONE
window — the scope it already resolved (sticky), else the most recently
registered window.  Explicit ``context={"scope": ...}`` still wins;
single-window and closed-app behavior is unchanged.

Run: PYTHONPATH=. python tools/test_tutorial_notes_target.py
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="marwanaos_notes_target_"))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import customtkinter as ctk  # noqa: E402

import apps.notes as notes_app  # noqa: E402
from core.tutorials import catalog, capabilities, engine as E, progress  # noqa: E402
from core.tutorials.targets import (get_registry,  # noqa: E402
                                    reset_registry_for_tests)


def _reset():
    import shutil
    if _TMP.exists():
        shutil.rmtree(_TMP, ignore_errors=True)
    _TMP.mkdir(parents=True, exist_ok=True)
    (_TMP / "data").mkdir(exist_ok=True)
    (_TMP / "logs").mkdir(exist_ok=True)
    catalog.reset_catalog_for_tests()
    reset_registry_for_tests()


def _targets_for(reg, app_id="Notes"):
    return {r.target_id: r for r in reg.get_targets_for_app(app_id)}


class NotesTargetTests(unittest.TestCase):
    """Real Notes windows on a withdrawn root — never mapped."""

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
        self._wins = []

    def tearDown(self):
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
        self._pump(120)

    def _open_notes(self):
        w = notes_app.open_notes(self.root)
        self._wins.append(w)
        self._pump()
        return w

    def _pump(self, ms=80):
        self.root.update()
        self.root.after(ms)
        self.root.update()

    def _step_statuses(self):
        return [e.get("target_status") for e in self.events
                if e.get("type") == "step"]

    # -- registration ----------------------------------------------------
    def test_notes_targets_register_on_open(self):
        self._open_notes()
        recs = _targets_for(self.reg)
        for tid in ("notes.sidebar.search", "notes.editor.title",
                    "notes.editor.body", "notes.sidebar.panel"):
            self.assertIn(tid, recs)
            self.assertTrue(recs[tid].is_alive())
            self.assertTrue(recs[tid].scope.startswith("Notes:"))

    def test_targets_unregister_on_close(self):
        w = self._open_notes()
        w.destroy()
        self._wins.remove(w)
        self._pump(150)
        self.assertEqual(_targets_for(self.reg), {})

    def test_reopen_reregisters(self):
        w1 = self._open_notes()
        scope1 = _targets_for(self.reg)["notes.editor.body"].scope
        w1.destroy()
        self._wins.remove(w1)
        self._pump(150)
        w2 = self._open_notes()
        recs = _targets_for(self.reg)
        self.assertIn("notes.editor.body", recs)
        self.assertNotEqual(recs["notes.editor.body"].scope, scope1)

    # -- single window: full tutorial runs --------------------------------
    def test_single_window_tutorial_completes(self):
        self._open_notes()
        s = self.eng.start_tutorial("notes.basics")
        self.assertIsNotNone(s)
        # walk all 5 steps
        for _ in range(5):
            self._pump()
            if self.eng.state == E.ST_COMPLETED or \
                    self.eng.get_session() is None:
                break
            self.eng.next_step()
        self._pump()
        self.assertIsNone(self.eng.get_session())
        statuses = self._step_statuses()
        self.assertEqual(len(statuses), 5)
        # s1/s5 are read steps; s2-s4 targets must all resolve ok
        self.assertEqual(statuses, ["ok"] * 5)

    # -- the reported defect: two windows ----------------------------------
    def test_two_windows_no_ambiguity_block(self):
        self._open_notes()
        self._open_notes()  # second instance — the reported scenario
        recs = _targets_for(self.reg)
        body_scopes = {r.scope for r in self.reg.find_targets(
            "notes.editor.body")}
        self.assertEqual(len(body_scopes), 2)

        s = self.eng.start_tutorial("notes.basics")
        self.assertIsNotNone(s)
        self.assertEqual(self.eng.state, E.ST_RUNNING)
        # every targeted step must resolve — never ST_BLOCKED
        for _ in range(5):
            self._pump()
            if self.eng.get_session() is None:
                break
            self.assertNotEqual(self.eng.state, E.ST_BLOCKED,
                                f"blocked at step "
                                f"{self.eng.get_session().step_index}")
            self.eng.next_step()
        self._pump()
        statuses = self._step_statuses()
        self.assertEqual(statuses, ["ok"] * 5)

    def test_session_stays_on_one_window(self):
        w1 = self._open_notes()
        w2 = self._open_notes()
        self.eng.start_tutorial("notes.basics")
        # step to the body step (index 3) and capture resolved scope
        for _ in range(3):
            self.eng.next_step()
        self._pump()
        body_events = [e for e in self.events
                       if e.get("type") == "step"
                       and e.get("step_id") == "body"]
        self.assertTrue(body_events)
        # geometry payload carries the resolved scope
        geom = body_events[-1].get("geometry") or {}
        scope_used = geom.get("scope") or self.eng._scope_pref
        self.assertIsNotNone(scope_used)
        # all notes targets for that scope point into ONE toplevel
        rec = self.reg.get_target("notes.editor.body", scope_used)
        self.assertIsNotNone(rec)
        top1 = rec.widget_obj().winfo_toplevel()
        rec2 = self.reg.get_target("notes.editor.title", scope_used)
        self.assertIsNotNone(rec2)
        self.assertIs(rec2.widget_obj().winfo_toplevel(), top1)

    def test_sticky_scope_survives_third_window(self):
        self._open_notes()
        self._open_notes()
        self.eng.start_tutorial("notes.basics")
        for _ in range(3):
            self.eng.next_step()
        self._pump()
        pref_after_start = self.eng._scope_pref
        self.assertIsNotNone(pref_after_start)
        # a third window opens mid-tutorial — session must NOT jump
        self._open_notes()
        self._pump()
        self.eng.next_step()  # -> done step (read)
        self._pump()
        self.eng.next_step()  # completes
        self._pump()
        self.assertEqual(self.eng._scope_pref, pref_after_start)
        statuses = self._step_statuses()
        self.assertEqual(statuses, ["ok"] * 5)

    def test_preferred_scope_is_newest_at_start(self):
        self._open_notes()
        w2 = self._open_notes()
        newest_scope = None
        for r in self.reg.find_targets("notes.editor.body"):
            newest_scope = r.scope  # last in registration order
        self.eng.start_tutorial("notes.basics")
        self.eng.next_step()  # -> search step (first targeted)
        self._pump()
        self.assertEqual(self.eng._scope_pref, newest_scope)
        # the picked widget lives in the second window's toplevel
        rec = self.reg.get_target("notes.sidebar.search", newest_scope)
        self.assertIsNotNone(rec)
        self.assertIs(rec.widget_obj().winfo_toplevel(),
                      w2.winfo_toplevel() if hasattr(w2, "winfo_toplevel")
                      else rec.widget_obj().winfo_toplevel())

    # -- honest failure modes are preserved -------------------------------
    def test_closed_app_still_blocks_honestly(self):
        # No Notes window: targeted steps must report unavailable,
        # never a fake resolution.
        s = self.eng.start_tutorial("notes.basics")
        self.assertIsNotNone(s)
        self.eng.next_step()  # -> search (targeted)
        self._pump()
        self.assertEqual(self.eng.state, E.ST_BLOCKED)
        statuses = self._step_statuses()
        self.assertEqual(statuses[-1], "not_registered")
        # opening Notes + Next recovers — no restart needed
        self._open_notes()
        self.eng.next_step()
        self._pump()
        self.assertEqual(self.eng.state, E.ST_RUNNING)

    def test_destroyed_window_mid_tutorial(self):
        w1 = self._open_notes()
        w2 = self._open_notes()
        self.eng.start_tutorial("notes.basics")
        for _ in range(3):
            self.eng.next_step()
        self._pump()
        pref = self.eng._scope_pref
        # destroy the window the session resolved to
        target_win = None
        for w in (w1, w2):
            rec = self.reg.get_target("notes.editor.body", pref)
            if rec and rec.widget_obj().winfo_toplevel() is w:
                target_win = w
        self.assertIsNotNone(target_win)
        target_win.destroy()
        self._wins.remove(target_win)
        self._pump(150)
        # remaining window still resolves — tutorial continues
        self.eng.next_step()
        self._pump()
        self.assertNotEqual(self.eng.state, E.ST_BLOCKED)

    def test_step4_body_executes(self):
        """The exact reported step: 'body' must reach TARGET_OK."""
        self._open_notes()
        self._open_notes()
        self.eng.start_tutorial("notes.basics")
        for _ in range(3):
            self.eng.next_step()
        self._pump()
        s = self.eng.get_session()
        self.assertEqual(s.current_step.step_id, "body")
        self.assertEqual(self.eng.state, E.ST_RUNNING)
        body_events = [e for e in self.events
                       if e.get("type") == "step"
                       and e.get("step_id") == "body"]
        self.assertEqual(body_events[-1].get("target_status"), "ok")


if __name__ == "__main__":
    unittest.main(verbosity=2)
