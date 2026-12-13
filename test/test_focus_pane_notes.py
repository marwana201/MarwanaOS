"""WP-U-5A — Notes Focus Pane pilot tests.

Headless coverage: the ``surface="pane"`` activation route, pane-route
registration, deep-link kwargs mapping, window-reuse reload hook,
merge-on-write semantics and locale parity. Widget-level rendering is
covered by the real-Tk verification pass (docs/wp_u5a/).
"""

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
    tempfile.mkdtemp(prefix="focus_pane_test_"))

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import app_navigation as an  # noqa: E402
from apps.notes import _merge_notes  # noqa: E402


# ------------------------------------------------------------- routes

class PaneRouteCase(unittest.TestCase):
    def test_notes_route_supports_pane(self):
        route = an._route_for("Notes")
        self.assertTrue(route.pane_supported)
        self.assertTrue(route.multi_instance)
        self.assertIsNotNone(route.launch_kwargs)

    def test_other_apps_do_not_support_pane(self):
        for app_id in ("Settings", "Calculator",
                       "Connected", "Chat"):
            self.assertFalse(an._route_for(app_id).pane_supported, app_id)

    def test_pane_kwargs_reuse_note_deep_link(self):
        route = an._route_for("Notes")
        self.assertEqual(
            route.launch_kwargs("note", "abc-123", None),
            {"note_id": "abc-123"})
        self.assertEqual(route.launch_kwargs("other", "x", None), {})


# ------------------------------------------------- activate_app surface

class _FakePane:
    def __init__(self):
        self.calls = []

    def show(self, app, app_id, nav_kwargs=None):
        self.calls.append((app_id, dict(nav_kwargs or {})))
        return SimpleNamespace(winfo_exists=lambda: True)


class _FakeDesktop:
    def __init__(self, pane):
        self.focus_pane = pane


class _FakeApp:
    def __init__(self, pane=None, registry=None):
        self.registry = registry
        if pane is not None:
            self.desktop = _FakeDesktop(pane)


class PaneActivationCase(unittest.TestCase):
    def test_pane_surface_calls_pane_show(self):
        pane = _FakePane()
        app = _FakeApp(pane=pane)
        result = an.activate_app(app, "Notes", surface="pane")
        self.assertIsNotNone(result)
        self.assertEqual(pane.calls, [("Notes", {})])

    def test_pane_surface_passes_note_deep_link(self):
        pane = _FakePane()
        app = _FakeApp(pane=pane)
        an.activate_app(app, "Notes", kind="note", target_id="n-1",
                        surface="pane")
        self.assertEqual(pane.calls, [("Notes", {"note_id": "n-1"})])

    def test_pane_surface_ignores_malformed_target(self):
        pane = _FakePane()
        app = _FakeApp(pane=pane)
        an.activate_app(app, "Notes", kind="note!!", target_id="n-1",
                        surface="pane")
        # malformed kind -> untargeted pane activation
        self.assertEqual(pane.calls, [("Notes", {})])

    def test_pane_surface_without_host_falls_back_to_window(self):
        # No desktop.focus_pane -> must not raise, must not call a pane.
        app = _FakeApp(pane=None, registry=None)
        self.assertIsNone(an.activate_app(app, "Notes", surface="pane"))

    def test_pane_surface_for_non_pane_app_uses_window_path(self):
        pane = _FakePane()
        app = _FakeApp(pane=pane, registry=None)
        # Settings has no pane support -> pane.show must NOT be called;
        # registry-less launch fails closed -> None.
        self.assertIsNone(an.activate_app(app, "Settings", surface="pane"))
        self.assertEqual(pane.calls, [])

    def test_pane_builder_registry_has_supported_apps(self):
        from ui import focus_pane
        # WP-U-5H/U-5I: the pane-capable set is exactly these four apps —
        # an exact-set assertion catches both removals and unintended
        # additions (a new pane app must update this deliberately).
        self.assertEqual(set(focus_pane._BUILDERS),
                         {"Notes", "Lesson Planner", "Teaching Library",
                          "Math Toolbox"})
        for app_id in focus_pane._BUILDERS:
            self.assertIn(app_id, focus_pane._TITLES)

    def test_pending_login_preserves_surface(self):
        # _pending_login must forward surface="pane" into the replayed
        # activation so a gated deep link returns to the pane.
        import inspect
        sig = inspect.signature(an._pending_login)
        self.assertIn("surface", sig.parameters)


# ------------------------------------------------- recent apps (WP-U-5B)

class _RecordingRegistry:
    def __init__(self):
        self.recorded = []

    def record_recent(self, name):
        self.recorded.append(name)


class RecentAppsCase(unittest.TestCase):
    def test_pane_activation_records_recent_once(self):
        pane = _FakePane()
        registry = _RecordingRegistry()
        app = _FakeApp(pane=pane, registry=registry)
        an.activate_app(app, "Notes", surface="pane")
        self.assertEqual(registry.recorded, ["Notes"])

    def test_failed_pane_build_records_nothing(self):
        class _BadPane:
            def show(self, app, app_id, nav_kwargs=None):
                raise RuntimeError("boom")
        registry = _RecordingRegistry()
        app = _FakeApp(pane=_BadPane(), registry=registry)
        # pane build fails -> window fallback (no registry.launch here)
        self.assertIsNone(an.activate_app(app, "Notes", surface="pane"))
        self.assertEqual(registry.recorded, [])

    def test_pane_show_returning_none_records_nothing(self):
        class _EmptyPane:
            def show(self, app, app_id, nav_kwargs=None):
                return None
        registry = _RecordingRegistry()
        app = _FakeApp(pane=_EmptyPane(), registry=registry)
        an.activate_app(app, "Notes", surface="pane")
        self.assertEqual(registry.recorded, [])

    def test_record_recent_dedupes_and_orders(self):
        from core.app_registry import AppRegistry
        from core.config import load_config
        reg = AppRegistry(app=object())
        reg.record_recent("Notes")
        reg.record_recent("Settings")
        reg.record_recent("Notes")  # re-activation: reorder, no dupe
        cfg = load_config()
        self.assertEqual(cfg["recent_apps"][:2], ["Notes", "Settings"])
        self.assertEqual(cfg["recent_apps"].count("Notes"), 1)
        self.assertIn("Notes", cfg.get("recent_apps_ts", {}))


# ------------------------------------------------- reuse + reload hook

class _FakeWindow:
    def __init__(self, app_id=None):
        self._app_id = app_id
        self.lifted = False
        self.reloaded = False

    def winfo_exists(self):
        return True

    def lift(self):
        self.lifted = True

    def focus_force(self):
        pass

    def _surface_reload(self):
        self.reloaded = True


class SurfaceReloadCase(unittest.TestCase):
    def setUp(self):
        from core import window_manager as wm
        self.wm = wm
        self._added = []

    def tearDown(self):
        for win in self._added:
            self.wm.OPEN_WINDOWS.pop(win, None)

    def _register(self, win):
        self.wm.OPEN_WINDOWS[win] = {"title": "NOTES"}
        self._added.append(win)
        return win

    def test_reuse_calls_surface_reload_hook(self):
        win = self._register(_FakeWindow(app_id="Notes"))
        app = _FakeApp(pane=None, registry=None)
        result = an.activate_app(app, "Notes")
        self.assertIs(result, win)
        self.assertTrue(win.lifted)
        self.assertTrue(win.reloaded)

    def test_window_without_hook_still_reuses(self):
        class NoHook:
            _app_id = "Notes"
            lifted = False
            def winfo_exists(self): return True
            def lift(self): self.lifted = True
            def focus_force(self): pass
        nh = NoHook()
        self._register(nh)
        result = an.activate_app(_FakeApp(), "Notes")
        self.assertIs(result, nh)
        self.assertTrue(nh.lifted)


# ------------------------------------------------------- merge-on-write

class MergeNotesCase(unittest.TestCase):
    def test_touched_ids_override_disk(self):
        disk = [{"id": "a", "body": "disk"}, {"id": "b", "body": "disk-b"}]
        ours = [{"id": "a", "body": "ours"}, {"id": "b", "body": "stale"},
                {"id": "c", "body": "new"}]
        merged = _merge_notes(disk, ours, {"a", "c"}, set())
        by_id = {n["id"]: n for n in merged}
        self.assertEqual(by_id["a"]["body"], "ours")
        self.assertEqual(by_id["b"]["body"], "disk-b")  # untouched -> disk
        self.assertEqual(by_id["c"]["body"], "new")    # new touched id

    def test_deleted_ids_are_removed(self):
        disk = [{"id": "a"}, {"id": "b"}]
        ours = [{"id": "a"}, {"id": "b"}]
        merged = _merge_notes(disk, ours, set(), {"b"})
        self.assertEqual([n["id"] for n in merged], ["a"])

    def test_disk_only_records_survive(self):
        # A note created by another surface (e.g. Quick Notes widget)
        # that we never touched must survive our persist.
        disk = [{"id": "widget:quick_notes", "body": "widget"},
                {"id": "a", "body": "disk-a"}]
        ours = [{"id": "a", "body": "disk-a"}]
        merged = _merge_notes(disk, ours, set(), set())
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged[0]["id"], "widget:quick_notes")

    def test_untouched_ours_only_records_do_not_resurrect(self):
        # Note deleted on disk by another surface, untouched here ->
        # stays deleted (no ghost resurrection).
        disk = [{"id": "a"}]
        ours = [{"id": "a"}, {"id": "ghost"}]
        merged = _merge_notes(disk, ours, set(), set())
        self.assertEqual([n["id"] for n in merged], ["a"])

    def test_touched_resurrect_is_explicit(self):
        # If the user re-saves a note the other surface deleted, the
        # touched id legitimately comes back.
        disk = [{"id": "a"}]
        ours = [{"id": "a"}, {"id": "ghost", "body": "edited"}]
        merged = _merge_notes(disk, ours, {"ghost"}, set())
        self.assertEqual([n["id"] for n in merged], ["a", "ghost"])

    # -- WP-U-5B: same-id conflict detection via base fingerprints --

    def test_same_id_both_edited_creates_conflict_copy(self):
        base = {"n": ("Title", "base body")}
        disk = [{"id": "n", "title": "Title", "body": "disk edit",
                 "favorite": False}]
        ours = [{"id": "n", "title": "Title", "body": "pane edit",
                 "favorite": False}]
        merged = _merge_notes(disk, ours, {"n"}, set(), base)
        self.assertEqual(len(merged), 2)
        # our version keeps the canonical id
        self.assertEqual(merged[0]["id"], "n")
        self.assertEqual(merged[0]["body"], "pane edit")
        # disk version preserved as a marked conflict copy
        copy = merged[1]
        self.assertTrue(copy["id"].startswith("n__conflict_"))
        # suffix is localized — just assert it is marked, not bare
        self.assertTrue(copy["title"].startswith("Title"))
        self.assertNotEqual(copy["title"].strip(), "Title")
        self.assertEqual(copy["body"], "disk edit")

    def test_metadata_only_touch_keeps_disk_content(self):
        # Favorite-toggle while another surface edited the body: the
        # disk content must survive and our favorite flag carry over.
        base = {"n": ("Title", "base body")}
        disk = [{"id": "n", "title": "Title", "body": "disk edit",
                 "favorite": False}]
        ours = [{"id": "n", "title": "Title", "body": "base body",
                 "favorite": True}]
        merged = _merge_notes(disk, ours, {"n"}, set(), base)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["body"], "disk edit")
        self.assertTrue(merged[0]["favorite"])

    def test_convergent_edit_no_conflict(self):
        base = {"n": ("T", "old")}
        disk = [{"id": "n", "title": "T", "body": "same", "favorite": False}]
        ours = [{"id": "n", "title": "T", "body": "same", "favorite": True}]
        merged = _merge_notes(disk, ours, {"n"}, set(), base)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["body"], "same")

    def test_no_base_falls_back_to_last_writer(self):
        # Without a baseline (legacy callers) behaviour is unchanged.
        disk = [{"id": "n", "body": "disk"}]
        ours = [{"id": "n", "body": "ours"}]
        merged = _merge_notes(disk, ours, {"n"}, set())
        self.assertEqual(merged[0]["body"], "ours")

    def test_delete_beats_update_same_id(self):
        disk = [{"id": "n", "body": "disk"}]
        ours = [{"id": "n", "body": "ours"}]
        merged = _merge_notes(disk, ours, {"n"}, {"n"}, {"n": ("t", "b")})
        self.assertEqual(merged, [])

    def test_conflict_copy_id_unique_per_call(self):
        base = {"n": ("T", "base")}
        disk = [{"id": "n", "title": "T", "body": "d1"}]
        ours = [{"id": "n", "title": "T", "body": "o1"}]
        m1 = _merge_notes(disk, ours, {"n"}, set(), base)
        m2 = _merge_notes(disk, ours, {"n"}, set(), base)
        self.assertNotEqual(m1[1]["id"], m2[1]["id"])


# ------------------------------------------------------------- locales

class LocaleParityCase(unittest.TestCase):
    def test_focus_pane_keys_in_both_locales(self):
        root = Path(__file__).resolve().parents[1]
        en = json.loads((root / "locales" / "en.json")
                        .read_text(encoding="utf-8"))
        nl = json.loads((root / "locales" / "nl.json")
                        .read_text(encoding="utf-8"))
        for key in ("focus_pane.close", "focus_pane.open_pane",
                    "focus_pane.open_window"):
            self.assertIn(key, en)
            self.assertIn(key, nl)
            self.assertTrue(en[key].strip())
            self.assertTrue(nl[key].strip())


if __name__ == "__main__":
    unittest.main()
