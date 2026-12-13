"""WP-U-5D — Lesson Planner pane foundation tests.

Headless coverage of the reload-before-write reconcile helpers
(save/remove/duplicate), conflict guards, container-builder contract
and locale parity. Widget-level verification is covered by the
real-Tk smoke pass.
"""

import copy
import inspect
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault(
    "MARWANAOS_DATA_DIR",
    tempfile.mkdtemp(prefix="lesson_pane_foundation_test_"))

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from apps import lesson_planner as lp  # noqa: E402


def _lesson(title="L", date_="2026-12-12", goals="g", phases="p",
            notes="n"):
    return {"title": title, "date": date_, "goals": goals,
            "phases": phases, "notes": notes}


class ReconcileSaveCase(unittest.TestCase):
    def test_new_lesson_appends(self):
        disk = [_lesson("A"), _lesson("B")]
        new, idx = lp._reconcile_save(disk, None, None, _lesson("C"))
        self.assertEqual(idx, 2)
        self.assertEqual(len(new), 3)
        self.assertEqual(new[2]["title"], "C")
        self.assertEqual(new[0]["title"], "A")

    def test_edit_at_index_when_disk_unchanged(self):
        disk = [_lesson("A"), _lesson("B")]
        item = _lesson("B-edited")
        new, idx = lp._reconcile_save(disk, 1, lp._lesson_key(disk[1]), item)
        self.assertEqual(idx, 1)
        self.assertEqual(new[1]["title"], "B-edited")
        self.assertEqual(len(new), 2)

    def test_edit_preserves_other_surfaces_append(self):
        # Another surface appended a lesson; our edit must not drop it.
        disk = [_lesson("A"), _lesson("B"), _lesson("C-from-pane")]
        item = _lesson("B-edited")
        new, idx = lp._reconcile_save(disk, 1, lp._lesson_key(disk[1]), item)
        self.assertEqual(len(new), 3)
        self.assertEqual(new[2]["title"], "C-from-pane")
        self.assertEqual(new[1]["title"], "B-edited")

    def test_index_drift_aborts(self):
        disk = [_lesson("X"), _lesson("Y")]
        # baseline was for old index-1 content; disk[1] is now different
        with self.assertRaises(lp.LessonConflict):
            lp._reconcile_save(disk, 1, lp._lesson_key(_lesson("OLD")),
                               _lesson("edit"))

    def test_index_out_of_range_aborts(self):
        with self.assertRaises(lp.LessonConflict):
            lp._reconcile_save([_lesson()], 5, None, _lesson())

    def test_non_list_disk_aborts(self):
        with self.assertRaises(lp.LessonConflict):
            lp._reconcile_save(None, 0, None, _lesson())


class ReconcileRemoveDuplicateCase(unittest.TestCase):
    def test_remove_matching_index(self):
        disk = [_lesson("A"), _lesson("B"), _lesson("C")]
        new, idx = lp._reconcile_remove(disk, 1, lp._lesson_key(disk[1]))
        self.assertIsNone(idx)
        self.assertEqual([n["title"] for n in new], ["A", "C"])

    def test_remove_after_insert_shift_aborts(self):
        # Another surface inserted at 0 -> our index-0 target moved to 1.
        disk = [_lesson("NEW"), _lesson("A"), _lesson("B")]
        with self.assertRaises(lp.LessonConflict):
            lp._reconcile_remove(disk, 0, lp._lesson_key(_lesson("A")))
        # Sanity: the same baseline at the *new* position still matches —
        # index+content guard tracks the lesson, not just the slot.
        new, _ = lp._reconcile_remove(disk, 1, lp._lesson_key(_lesson("A")))
        self.assertEqual([n["title"] for n in new], ["NEW", "B"])

    def test_duplicate_clones_disk_version(self):
        disk = [_lesson("A"), _lesson("B")]
        new, idx = lp._reconcile_duplicate(disk, 0, lp._lesson_key(disk[0]))
        self.assertEqual(idx, 1)
        self.assertEqual(len(new), 3)
        self.assertTrue(new[1]["title"].startswith("A"))
        self.assertNotEqual(new[1]["title"], "A")
        self.assertEqual(new[1]["goals"], "g")  # content preserved

    def test_duplicate_conflict_aborts(self):
        disk = [_lesson("CHANGED")]
        with self.assertRaises(lp.LessonConflict):
            lp._reconcile_duplicate(disk, 0, lp._lesson_key(_lesson("OLD")))


class ContainerContractCase(unittest.TestCase):
    def test_signature_has_container_and_sidebar_width(self):
        sig = inspect.signature(lp.open_lesson_planner)
        self.assertIn("container", sig.parameters)
        self.assertIn("sidebar_width", sig.parameters)
        # both keyword-only, backwards compatible
        self.assertEqual(sig.parameters["container"].kind,
                         inspect.Parameter.KEYWORD_ONLY)
        self.assertEqual(sig.parameters["sidebar_width"].kind,
                         inspect.Parameter.KEYWORD_ONLY)

    def test_helpers_are_module_level(self):
        for name in ("_reconcile_save", "_reconcile_remove",
                     "_reconcile_duplicate", "_lesson_key",
                     "LessonConflict"):
            self.assertTrue(hasattr(lp, name), name)


# ------------------------------------------------- WP-U-5E pane wiring

class PaneIntegrationCase(unittest.TestCase):
    def test_route_supports_pane(self):
        from core import app_navigation as an
        route = an._route_for("Lesson Planner")
        self.assertTrue(route.pane_supported)
        self.assertTrue(route.multi_instance)

    def test_builder_registered_with_title(self):
        from ui import focus_pane
        self.assertIn("Lesson Planner", focus_pane._BUILDERS)
        self.assertEqual(focus_pane._TITLES["Lesson Planner"],
                         "lesson_planner.title")

    def test_builder_passes_container_and_sidebar(self):
        from ui import focus_pane
        host = object()
        captured = {}

        def fake_open(app, lesson_index=None, *, container=None,
                      sidebar_width=None):
            captured.update(container=container,
                            sidebar_width=sidebar_width,
                            lesson_index=lesson_index)
            return SimpleNamespace(_pane_flush=lambda: None)

        # builder imports the symbol lazily — patch the module attr
        with mock.patch.object(lp, "open_lesson_planner",
                               side_effect=fake_open):
            widget = focus_pane._BUILDERS["Lesson Planner"](
                object(), host, {"lesson_index": 2})
        self.assertIs(captured["container"], host)
        self.assertEqual(captured["sidebar_width"], 140)
        self.assertEqual(captured["lesson_index"], 2)
        self.assertIsNotNone(widget)

    def test_pane_activation_routes_nav_kwargs(self):
        from core import app_navigation as an
        from types import SimpleNamespace as NS

        class _Pane:
            def __init__(self):
                self.calls = []

            def show(self, app, app_id, nav_kwargs=None):
                self.calls.append((app_id, dict(nav_kwargs or {})))
                return NS(winfo_exists=lambda: True)

        pane = _Pane()
        app = SimpleNamespace(desktop=SimpleNamespace(focus_pane=pane),
                              registry=None)
        an.activate_app(app, "Lesson Planner", kind="lesson",
                        target_id="3", surface="pane")
        self.assertEqual(pane.calls,
                         [("Lesson Planner", {"lesson_index": 3})])

    def test_pane_activation_without_host_falls_back(self):
        from core import app_navigation as an
        app = SimpleNamespace(registry=None)  # no desktop.focus_pane
        self.assertIsNone(an.activate_app(app, "Lesson Planner",
                                          surface="pane"))


class LocaleParityCase(unittest.TestCase):
    def test_new_keys_in_both_locales(self):
        root = Path(__file__).resolve().parents[1]
        en = json.loads((root / "locales" / "en.json")
                        .read_text(encoding="utf-8"))
        nl = json.loads((root / "locales" / "nl.json")
                        .read_text(encoding="utf-8"))
        for key in ("lesson_planner.conflict_body",
                    "lesson_planner.write_failed"):
            self.assertIn(key, en)
            self.assertIn(key, nl)
            self.assertTrue(en[key].strip())
            self.assertTrue(nl[key].strip())


if __name__ == "__main__":
    unittest.main()
