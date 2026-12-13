"""WP-U-5G — Teaching Library Focus Pane integration tests.

Headless coverage of the path-fingerprint reconcile helpers
(toggle/remove/edit), the CAT_ALL sentinel filter fix, the
container-builder contract, pane wiring and locale parity.
Widget-level verification is covered by the real-Tk smoke pass.
"""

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
    tempfile.mkdtemp(prefix="tl_pane_test_"))

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from apps import teaching_library as tl  # noqa: E402
from core.data_store import read_json, write_json  # noqa: E402


def _rec(name="Mat", path="/tmp/a.pdf", category="Werkbladen",
         favorite=False, notes=""):
    return {"name": name, "path": path, "category": category,
            "favorite": favorite, "notes": notes}


class FingerprintCase(unittest.TestCase):
    def test_path_is_stable_identity(self):
        a = _rec(name="Old name", path="/x/y.pdf")
        b = _rec(name="New name", path="/x/y.pdf", notes="edited")
        self.assertEqual(tl._fingerprint(a), tl._fingerprint(b))

    def test_pathless_falls_back_to_name_category(self):
        a = {"name": "N", "category": "C"}
        b = {"name": "N", "category": "C", "notes": "x"}
        c = {"name": "N", "category": "Other"}
        self.assertEqual(tl._fingerprint(a), tl._fingerprint(b))
        self.assertNotEqual(tl._fingerprint(a), tl._fingerprint(c))

    def test_different_paths_differ(self):
        self.assertNotEqual(tl._fingerprint(_rec(path="/a")),
                            tl._fingerprint(_rec(path="/b")))


class ReconcileToggleCase(unittest.TestCase):
    def test_toggle_flips_disk_copy(self):
        disk = [_rec(favorite=False)]
        tl._reconcile_toggle(disk, tl._fingerprint(disk[0]))
        self.assertTrue(disk[0]["favorite"])
        tl._reconcile_toggle(disk, tl._fingerprint(disk[0]))
        self.assertFalse(disk[0]["favorite"])

    def test_toggle_preserves_external_field_edits(self):
        # Window renamed the record; pane toggles favorite — the disk
        # record keeps the new name AND gets the flipped flag.
        disk = [_rec(name="Window-renamed", favorite=False)]
        pane_view = _rec(name="Pane-stale-name", favorite=False)
        tl._reconcile_toggle(disk, tl._fingerprint(pane_view))
        self.assertEqual(disk[0]["name"], "Window-renamed")
        self.assertTrue(disk[0]["favorite"])

    def test_toggle_missing_record_conflicts(self):
        with self.assertRaises(tl.LibraryConflict):
            tl._reconcile_toggle([_rec(path="/other")],
                                 tl._fingerprint(_rec(path="/gone")))


class ReconcileRemoveCase(unittest.TestCase):
    def test_remove_by_path(self):
        disk = [_rec(path="/a"), _rec(path="/b"), _rec(path="/c")]
        tl._reconcile_remove(disk, ("path", "/b"))
        self.assertEqual([r["path"] for r in disk], ["/a", "/c"])

    def test_remove_already_gone_is_noop(self):
        disk = [_rec(path="/a")]
        tl._reconcile_remove(disk, ("path", "/gone"))
        self.assertEqual(len(disk), 1)

    def test_remove_exact_identity_with_duplicates(self):
        # Two records, same path fingerprint — removes the first match,
        # mirroring the previous equality-based behaviour conservatively.
        disk = [_rec(path="/dup"), _rec(path="/dup")]
        tl._reconcile_remove(disk, ("path", "/dup"))
        self.assertEqual(len(disk), 1)


class ReconcileEditCase(unittest.TestCase):
    def test_edit_updates_fields_keeps_others(self):
        disk = [_rec(notes="disk-notes", favorite=True)]
        fp = tl._fingerprint(disk[0])
        tl._reconcile_edit(disk, fp,
                           {"name": "New", "category": "Toetsen",
                            "notes": "new-notes", "favorite": False})
        r = disk[0]
        self.assertEqual((r["name"], r["category"], r["notes"],
                          r["favorite"]),
                         ("New", "Toetsen", "new-notes", False))
        self.assertEqual(r["path"], "/tmp/a.pdf")  # untouched

    def test_edit_missing_record_conflicts(self):
        with self.assertRaises(tl.LibraryConflict):
            tl._reconcile_edit([_rec()], ("path", "/gone"), {"name": "x"})

    def test_edit_after_rename_still_finds_record(self):
        # Pane edited name last session; fingerprint uses path so the
        # record is still found on disk.
        disk = [_rec(name="Renamed-elsewhere")]
        fp = ("path", "/tmp/a.pdf")
        tl._reconcile_edit(disk, fp, {"notes": "n2"})
        self.assertEqual(disk[0]["notes"], "n2")


class CatAllSentinelCase(unittest.TestCase):
    """The 'Alle' filter must work in every language (WP-U-5G §5)."""

    def _visible(self, records, category, fav_only=False, query=""):
        # Mirror of visible_records() filter logic against the sentinel.
        out = []
        for r in records:
            if fav_only and not r.get("favorite"):
                continue
            if (category != tl.CAT_ALL
                    and r.get("category", "Overig") != category):
                continue
            if query and query.casefold() not in (
                    r.get("name", "") + r.get("category", "")
                    + r.get("notes", "")).casefold():
                continue
            out.append(r)
        return out

    def test_sentinel_shows_all_categories(self):
        recs = [_rec(category="Werkbladen"), _rec(category="Toetsen")]
        self.assertEqual(len(self._visible(recs, tl.CAT_ALL)), 2)

    def test_category_filter_selective(self):
        recs = [_rec(category="Werkbladen"), _rec(category="Toetsen")]
        out = self._visible(recs, "Toetsen")
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["category"], "Toetsen")

    def test_sentinel_is_not_a_display_string(self):
        self.assertNotEqual(tl.CAT_ALL, "Alle")
        self.assertNotEqual(tl.CAT_ALL, "All")

    def test_locale_labels_for_all(self):
        root = Path(__file__).resolve().parents[1]
        en = json.loads((root / "locales/en.json").read_text("utf-8"))
        nl = json.loads((root / "locales/nl.json").read_text("utf-8"))
        self.assertEqual(en["tl.cat_all"], "All")
        self.assertEqual(nl["tl.cat_all"], "Alle")
        # The bug: state used the literal "Alle" while comparing to tr().
        self.assertNotEqual(tl.CAT_ALL, nl["tl.cat_all"])


class BuilderContractCase(unittest.TestCase):
    def test_signature_has_container_and_compact(self):
        sig = inspect.signature(tl.open_teaching_library)
        self.assertIn("container", sig.parameters)
        self.assertIn("compact", sig.parameters)
        self.assertEqual(sig.parameters["container"].kind,
                         inspect.Parameter.KEYWORD_ONLY)
        self.assertEqual(sig.parameters["compact"].kind,
                         inspect.Parameter.KEYWORD_ONLY)

    def test_helpers_are_module_level(self):
        for name in ("_fingerprint", "_find_by_fp", "_reconcile_toggle",
                     "_reconcile_remove", "_reconcile_edit",
                     "LibraryConflict", "CAT_ALL"):
            self.assertTrue(hasattr(tl, name), name)

    def test_pane_route_registered(self):
        from core import app_navigation as an
        route = an._route_for("Teaching Library")
        self.assertTrue(route.pane_supported)
        self.assertEqual(route.window_key, "LES MATERIAAL")

    def test_builder_registered_with_title(self):
        from ui import focus_pane
        self.assertIn("Teaching Library", focus_pane._BUILDERS)
        self.assertEqual(focus_pane._TITLES["Teaching Library"],
                         "teaching_library.title")

    def test_builder_passes_container(self):
        from ui import focus_pane
        host = object()
        captured = {}

        def fake_open(app, *, container=None, compact=None):
            captured.update(container=container, compact=compact)
            return SimpleNamespace(_surface_reload=lambda: None)

        with mock.patch.object(tl, "open_teaching_library",
                               side_effect=fake_open):
            widget = focus_pane._BUILDERS["Teaching Library"](
                object(), host, {})
        self.assertIs(captured["container"], host)
        self.assertIsNotNone(widget)

    def test_pane_activation_without_host_falls_back(self):
        from core import app_navigation as an
        app = SimpleNamespace(registry=None)
        self.assertIsNone(an.activate_app(app, "Teaching Library",
                                          surface="pane"))

    def test_window_open_unchanged_signature(self):
        # teacher_workspace and other callers use open_teaching_library(app)
        sig = inspect.signature(tl.open_teaching_library)
        self.assertEqual(list(sig.parameters)[0], "app")


class CommitFlowCase(unittest.TestCase):
    """Reload-before-write end-to-end at the store level."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="tl_commit_")
        self._old = os.environ.get("MARWANAOS_DATA_DIR")
        os.environ["MARWANAOS_DATA_DIR"] = self.dir

    def tearDown(self):
        if self._old is None:
            os.environ.pop("MARWANAOS_DATA_DIR", None)
        else:
            os.environ["MARWANAOS_DATA_DIR"] = self._old

    def test_toggle_preserves_concurrent_add(self):
        # Simulate: pane loaded [A]; window added B; pane toggles A.
        write_json("library.json", [_rec(name="A", path="/a")])
        # window-side write lands first
        write_json("library.json",
                   [_rec(name="A", path="/a"), _rec(name="B", path="/b")])
        # pane commits its toggle via reconcile on fresh disk
        disk = read_json("library.json", [])
        tl._reconcile_toggle(disk, ("path", "/a"))
        write_json("library.json", disk)
        out = read_json("library.json", [])
        self.assertEqual(len(out), 2)
        self.assertTrue(out[0]["favorite"])
        self.assertEqual(out[1]["name"], "B")

    def test_edit_does_not_drop_other_records(self):
        write_json("library.json",
                   [_rec(name="A", path="/a"), _rec(name="B", path="/b")])
        disk = read_json("library.json", [])
        tl._reconcile_edit(disk, ("path", "/a"), {"notes": "x"})
        write_json("library.json", disk)
        out = read_json("library.json", [])
        self.assertEqual([r["name"] for r in out], ["A", "B"])
        self.assertEqual(out[0]["notes"], "x")


class LocaleParityCase(unittest.TestCase):
    def test_conflict_body_in_both_locales(self):
        root = Path(__file__).resolve().parents[1]
        en = json.loads((root / "locales/en.json").read_text("utf-8"))
        nl = json.loads((root / "locales/nl.json").read_text("utf-8"))
        for key in ("teaching_library.conflict_body",):
            self.assertIn(key, en)
            self.assertIn(key, nl)
            self.assertTrue(en[key].strip())
            self.assertTrue(nl[key].strip())


if __name__ == "__main__":
    unittest.main()
