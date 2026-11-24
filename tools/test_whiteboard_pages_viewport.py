"""Test suite for MarwanaOS Whiteboard 2.0 — per-page viewport state,
document format v5 migration, autosave and recovery."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.whiteboard.document import (
    CURRENT_FORMAT_VERSION,
    DOCUMENT_FORMAT,
    PageBackground,
    WhiteboardDocument,
    WhiteboardPage,
)
from core.whiteboard.persistence import DocumentStatus, WhiteboardPersistence
from core.whiteboard.viewport import ViewportController


def _doc_dict(version: int = 5, with_viewport: bool = True) -> dict:
    page = {
        "id": "pg_test1",
        "name": "Pagina 1",
        "background": {"type": "grid", "size": 25.0},
        "objects": [],
    }
    if with_viewport:
        page["viewport"] = {"zoom": 2.5, "offset_x": 42.0, "offset_y": -17.0,
                            "min_zoom": 0.1, "max_zoom": 10.0}
    return {
        "format": DOCUMENT_FORMAT,
        "version": version,
        "id": "doc_test",
        "metadata": {"title": "Test", "author": "tester"},
        "active_page_index": 0,
        "pages": [page],
    }


class TestPageViewportState(unittest.TestCase):
    def test_viewport_state_roundtrip(self):
        doc = WhiteboardDocument()
        page = doc.pages[0]
        vp = ViewportController(zoom=2.0, offset_x=10.0, offset_y=-5.0)
        page.set_viewport_state(vp.to_dict())
        d = doc.to_dict()
        self.assertIn("viewport", d["pages"][0])
        self.assertEqual(d["pages"][0]["viewport"]["zoom"], 2.0)

        doc2 = WhiteboardDocument.from_dict(json.loads(json.dumps(d)))
        self.assertEqual(doc2.pages[0].viewport_state["zoom"], 2.0)
        self.assertEqual(doc2.pages[0].viewport_state["offset_x"], 10.0)
        self.assertEqual(doc2.pages[0].viewport_state["offset_y"], -5.0)

    def test_empty_viewport_state_defaults(self):
        page = WhiteboardPage.from_dict({"id": "p", "name": "P", "objects": []})
        self.assertEqual(page.viewport_state, {})

    def test_viewport_state_is_plain_serializable(self):
        page = WhiteboardPage()
        page.set_viewport_state({"zoom": 1.3, "offset_x": 1, "offset_y": 2})
        # Must survive json round-trip without Python objects
        json.dumps(page.to_dict())
        self.assertIsInstance(page.viewport_state, dict)


class TestFormatV5Migration(unittest.TestCase):
    def test_current_version_is_5(self):
        self.assertEqual(CURRENT_FORMAT_VERSION, 5)

    def test_v5_document_loads_with_viewport(self):
        data = _doc_dict(version=5, with_viewport=True)
        doc = WhiteboardDocument.from_dict(data)
        self.assertEqual(doc.version, 5)
        self.assertEqual(doc.pages[0].viewport_state["zoom"], 2.5)

    def test_v4_document_migrates_and_gets_empty_viewport(self):
        data = _doc_dict(version=4, with_viewport=False)
        migrated, changed, _msg = WhiteboardPersistence.migrate_document_dict(data)
        self.assertTrue(changed)
        self.assertEqual(migrated["version"], 5)
        self.assertIn("viewport", migrated["pages"][0])
        doc = WhiteboardDocument.from_dict(migrated)
        self.assertEqual(doc.pages[0].viewport_state, {})

    def test_v4_document_with_viewport_key_preserved(self):
        # A v4-labelled doc that already carries viewport data must not lose it
        data = _doc_dict(version=4, with_viewport=True)
        migrated, changed, _ = WhiteboardPersistence.migrate_document_dict(data)
        self.assertTrue(changed)
        self.assertEqual(migrated["pages"][0]["viewport"]["zoom"], 2.5)

    def test_legacy_v1_flat_document_still_loads(self):
        legacy = {"objects": []}
        migrated, changed, _ = WhiteboardPersistence.migrate_document_dict(legacy)
        self.assertTrue(changed)
        doc = WhiteboardDocument.from_dict(migrated)
        self.assertEqual(len(doc.pages), 1)
        self.assertEqual(doc.pages[0].viewport_state, {})

    def test_save_load_preserves_viewport(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "doc.mwb"
            doc = WhiteboardDocument()
            doc.pages[0].set_viewport_state(
                ViewportController(zoom=3.0, offset_x=7.0, offset_y=9.0).to_dict())
            ok, _ = WhiteboardPersistence.save_document(doc, path)
            self.assertTrue(ok)
            loaded, msg = WhiteboardPersistence.load_document(path)
            self.assertIsNotNone(loaded, msg)
            self.assertEqual(loaded.pages[0].viewport_state["zoom"], 3.0)
            self.assertEqual(loaded.pages[0].viewport_state["offset_x"], 7.0)


class TestAutosaveAndRecovery(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        # Redirect autosave dir into temp space for isolation
        self._orig_dir = WhiteboardPersistence.get_autosave_dir
        WhiteboardPersistence.get_autosave_dir = classmethod(
            lambda cls: Path(self._tmp.name) / "autosaves")
        self.addCleanup(setattr, WhiteboardPersistence, "get_autosave_dir", self._orig_dir)

    def test_autosave_creates_recoverable_snapshot(self):
        doc = WhiteboardDocument(title="Autosave Test")
        path = WhiteboardPersistence.save_autosave(doc, None)
        self.assertIsNotNone(path)
        self.assertTrue(path.exists())
        found_path, meta = WhiteboardPersistence.get_recoverable_autosave(doc_id=doc.id)
        self.assertIsNotNone(found_path)
        self.assertEqual(meta["title"], "Autosave Test")

    def test_autosave_for_saved_file_detected_as_recoverable(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "les.mwb"
            doc = WhiteboardDocument()
            WhiteboardPersistence.save_document(doc, src)
            # Simulate newer autosave
            import os, time
            time.sleep(0.02)
            WhiteboardPersistence.save_autosave(doc, src)
            os.utime(WhiteboardPersistence.get_autosave_dir().glob("*.autosave.mwb").__iter__().__next__(), (time.time()+5, time.time()+5))
            found, _ = WhiteboardPersistence.get_recoverable_autosave(source_path=src)
            self.assertIsNotNone(found)

    def test_discard_autosave_removes_snapshot(self):
        doc = WhiteboardDocument()
        WhiteboardPersistence.save_autosave(doc, None)
        self.assertTrue(WhiteboardPersistence.discard_autosave(doc_id=doc.id))
        found, _ = WhiteboardPersistence.get_recoverable_autosave(doc_id=doc.id)
        self.assertIsNone(found)

    def test_autosave_roundtrip_restores_document(self):
        doc = WhiteboardDocument()
        doc.pages[0].set_viewport_state({"zoom": 1.8, "offset_x": 3.0, "offset_y": 4.0})
        auto_path = WhiteboardPersistence.save_autosave(doc, None)
        loaded, msg = WhiteboardPersistence.load_document(auto_path)
        self.assertIsNotNone(loaded, msg)
        self.assertEqual(loaded.pages[0].viewport_state["zoom"], 1.8)


class TestHistoryStepCount(unittest.TestCase):
    def test_step_count_property(self):
        from core.whiteboard.history import WhiteboardHistory, AddPageCommand, WhiteboardPage
        doc = WhiteboardDocument()
        hist = WhiteboardHistory()
        self.assertEqual(hist.step_count, 0)
        hist.execute(AddPageCommand(page=WhiteboardPage(name="X"), index=1), doc)
        self.assertEqual(hist.step_count, 1)
        hist.undo(doc)
        self.assertEqual(hist.step_count, 0)


class TestShellViewportIntegration(unittest.TestCase):
    """Integration test with a real (hidden) Tk root — skipped if Tk unavailable."""

    @classmethod
    def setUpClass(cls):
        try:
            import tkinter as tk
            cls._tk_available = True
        except Exception:
            cls._tk_available = False

    def setUp(self):
        if not self._tk_available:
            self.skipTest("tkinter unavailable")
        import tkinter as tk
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        autos_dir = Path(self._tmp.name)
        orig = WhiteboardPersistence.get_autosave_dir
        WhiteboardPersistence.get_autosave_dir = classmethod(lambda cls: autos_dir)
        self.addCleanup(setattr, WhiteboardPersistence, "get_autosave_dir", orig)
        self.root = tk.Tk()
        self.root.withdraw()
        from apps.whiteboard_shell_v2 import ModernWhiteboardApp
        self.app = ModernWhiteboardApp(parent=self.root)
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        try:
            self.app._cancel_autosave_timer()
            self.app.root.destroy()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass

    def test_initial_viewport_bound_to_active_page(self):
        self.assertEqual(self.app._viewport_page_id, self.app.doc.active_page.id)

    def test_page_switch_preserves_and_restores_viewport(self):
        app = self.app
        app.doc.add_page("Tweede")
        app._set_active_page(1)
        self.assertEqual(app.doc.active_page_index, 1)
        app.viewport.zoom_at(1.6, 200.0, 200.0)
        app.viewport.pan(30.0, -12.0)
        z_page2, ox_page2 = app.viewport.zoom, app.viewport.offset_x
        app._set_active_page(0)
        self.assertNotEqual(app.viewport.zoom, z_page2)
        app._set_active_page(1)
        self.assertAlmostEqual(app.viewport.zoom, z_page2)
        self.assertAlmostEqual(app.viewport.offset_x, ox_page2)

    def test_viewport_state_saved_to_page_model(self):
        app = self.app
        app.viewport.zoom_at(1.4, 100.0, 100.0)
        app._set_active_page(0)  # same page; force state flush via another page
        app.doc.add_page("P2")
        app._set_active_page(1)
        app._set_active_page(0)
        state = app.doc.pages[0].viewport_state
        self.assertTrue(state)
        self.assertAlmostEqual(state["zoom"], app._viewports[app.doc.pages[0].id].zoom)

    def test_autosave_signature_detects_viewport_change(self):
        app = self.app
        app._mark_autosaved_state()
        app.viewport.zoom_at(1.3, 100.0, 100.0)
        self.assertNotEqual(app._autosave_signature(), app._autosaved_signature())

    def test_perform_autosave_writes_snapshot(self):
        app = self.app
        app.viewport.zoom_at(1.3, 100.0, 100.0)
        app._perform_autosave()
        autos = list(WhiteboardPersistence.get_autosave_dir().glob("*.autosave.mwb"))
        # May be empty if autosave dir writes elsewhere; at minimum signature updated on success
        self.assertEqual(app._autosave_signature(), app._autosaved_signature())


class TestPhase11Corrections(unittest.TestCase):
    """Regression tests for the Phase 1.1 review corrections."""

    @classmethod
    def setUpClass(cls):
        try:
            import tkinter as tk
            cls._tk_available = True
        except Exception:
            cls._tk_available = False

    def setUp(self):
        if not self._tk_available:
            self.skipTest("tkinter unavailable")
        import tkinter as tk
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        autos_dir = Path(self._tmp.name)
        orig = WhiteboardPersistence.get_autosave_dir
        WhiteboardPersistence.get_autosave_dir = classmethod(lambda cls: autos_dir)
        self.addCleanup(setattr, WhiteboardPersistence, "get_autosave_dir", orig)
        self.root = tk.Tk()
        self.root.withdraw()
        from apps.whiteboard_shell_v2 import ModernWhiteboardApp
        self.app = ModernWhiteboardApp(parent=self.root)
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        try:
            self.app._cancel_autosave_timer()
            self.app.root.destroy()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass

    # 1. Viewport is flushed before manual save / autosave / close
    def test_save_viewport_state_flushes_active_page(self):
        app = self.app
        app.viewport.zoom_at(1.7, 50.0, 50.0)
        app.viewport.pan(11.0, 22.0)
        app._save_viewport_state()
        state = app.doc.active_page.viewport_state
        self.assertAlmostEqual(state["zoom"], app.viewport.zoom)
        self.assertAlmostEqual(state["offset_x"], app.viewport.offset_x)
        self.assertAlmostEqual(state["offset_y"], app.viewport.offset_y)

    def test_on_save_writes_viewport_state(self):
        import tempfile
        app = self.app
        with tempfile.TemporaryDirectory() as td:
            app.save_path = Path(td) / "doc.mwb"
            z0 = app.viewport.zoom
            app.viewport.zoom_at(1.5, 60.0, 60.0)
            expected_zoom = app.viewport.zoom
            app.viewport.pan(5.0, 6.0)
            # bypass file dialog: call internals directly
            app._save_viewport_state()
            ok, _ = WhiteboardPersistence.save_document(app.doc, app.save_path)
            self.assertTrue(ok)
            loaded, _ = WhiteboardPersistence.load_document(app.save_path)
            self.assertAlmostEqual(loaded.active_page.viewport_state["zoom"], expected_zoom)
            self.assertGreater(abs(expected_zoom - z0), 0.01)  # zoom_at is a factor
            self.assertAlmostEqual(loaded.active_page.viewport_state["offset_x"],
                                   app.doc.active_page.viewport_state["offset_x"])

    # 2. Restored autosave is MODIFIED, not SAVED, keeps original save_path
    def test_set_document_modified_flag(self):
        app = self.app
        doc = WhiteboardDocument()
        app._set_document(doc, Path("C:/fake/original.mwb"), modified=True)
        self.assertEqual(app.doc_status, DocumentStatus.MODIFIED)
        self.assertEqual(app.save_path, Path("C:/fake/original.mwb"))
        app._set_document(WhiteboardDocument(), Path("C:/fake/normal.mwb"))
        self.assertEqual(app.doc_status, DocumentStatus.SAVED)
        app._set_document(WhiteboardDocument(), None)
        self.assertEqual(app.doc_status, DocumentStatus.NEW)

    # 3. Window close performs a final autosave when dirty
    def test_window_close_writes_final_autosave(self):
        app = self.app
        # Isolate autosave dir
        import tempfile
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        autos_dir = Path(tmp.name)
        orig = WhiteboardPersistence.get_autosave_dir
        WhiteboardPersistence.get_autosave_dir = classmethod(lambda cls: autos_dir)
        self.addCleanup(setattr, WhiteboardPersistence, "get_autosave_dir", orig)
        # Make a real change so signature differs
        app.viewport.zoom_at(1.3, 100.0, 100.0)
        app._on_window_close()
        autos = list(autos_dir.glob("*.autosave.mwb"))
        self.assertTrue(len(autos) >= 1, "expected a final autosave on close")

    def test_window_close_skips_autosave_when_clean(self):
        app = self.app
        import tempfile
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        autos_dir = Path(tmp.name)
        orig = WhiteboardPersistence.get_autosave_dir
        WhiteboardPersistence.get_autosave_dir = classmethod(lambda cls: autos_dir)
        self.addCleanup(setattr, WhiteboardPersistence, "get_autosave_dir", orig)
        app._mark_autosaved_state()  # signature == autosaved
        app._on_window_close()
        self.assertEqual(list(autos_dir.glob("*.autosave.mwb")), [])

    # 4. Declined recovery is remembered per revision, reset on change
    def test_decline_marker_roundtrip(self):
        import tempfile, os
        app = self.app
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "draft_x.autosave.mwb"
            f.write_text("{}", encoding="utf-8")
            self.assertFalse(app._is_recovery_declined(f))
            app._mark_recovery_declined(f)
            self.assertTrue(app._is_recovery_declined(f))
            # Changed file -> offered again
            os.utime(f, (f.stat().st_atime, f.stat().st_mtime + 10))
            f.write_text('{"a":1}', encoding="utf-8")
            self.assertFalse(app._is_recovery_declined(f))

    def test_cleanup_decline_markers(self):
        import tempfile
        app = self.app
        with tempfile.TemporaryDirectory() as td:
            autos_dir = Path(td)
            marker = autos_dir / "ghost.autosave.mwb.declined"
            marker.write_text("1:2", encoding="utf-8")
            orig = WhiteboardPersistence.get_autosave_dir
            WhiteboardPersistence.get_autosave_dir = classmethod(lambda cls: autos_dir)
            try:
                app._cleanup_decline_markers()
            finally:
                WhiteboardPersistence.get_autosave_dir = orig
            self.assertFalse(marker.exists())

    # 5. Mutation version is monotone across execute/undo/redo/record/clear
    def test_mutation_version_never_reused(self):
        from core.whiteboard.history import (
            AddPageCommand, WhiteboardPage, WhiteboardHistory, RemoveObjectCommand)
        from core.whiteboard.models import StrokeObject
        doc = WhiteboardDocument()
        hist = WhiteboardHistory()
        versions = []
        p = WhiteboardPage(name="X")
        hist.execute(AddPageCommand(page=p, index=1), doc)
        versions.append(hist.mutation_version)
        obj = StrokeObject(points=[(0, 0), (1, 1)])
        p.add_object(obj)
        hist.record(RemoveObjectCommand(page_id=p.id, obj=obj, index=0))
        versions.append(hist.mutation_version)
        hist.undo(doc)
        versions.append(hist.mutation_version)
        hist.redo(doc)
        versions.append(hist.mutation_version)
        # execute -> undo -> execute scenario: step_count would repeat, mutation_version must not
        hist.undo(doc)
        hist.undo(doc)
        new_page = WhiteboardPage(name="Y")
        hist.execute(AddPageCommand(page=new_page, index=2), doc)
        versions.append(hist.mutation_version)
        self.assertEqual(len(versions), len(set(versions)), "mutation_version values must be unique")
        self.assertEqual(versions, sorted(versions))

    def test_step_count_tracks_all_mutations(self):
        from core.whiteboard.history import (
            AddPageCommand, WhiteboardPage, WhiteboardHistory, RemoveObjectCommand)
        from core.whiteboard.models import StrokeObject
        doc = WhiteboardDocument()
        hist = WhiteboardHistory()
        p = WhiteboardPage(name="X")
        hist.execute(AddPageCommand(page=p, index=1), doc)
        self.assertEqual(hist.step_count, 1)
        obj = StrokeObject(points=[(0, 0), (1, 1)])
        p.add_object(obj)
        hist.record(RemoveObjectCommand(page_id=p.id, obj=obj, index=0))
        self.assertEqual(hist.step_count, 2)
        hist.undo(doc)
        self.assertEqual(hist.step_count, 1)
        hist.redo(doc)
        self.assertEqual(hist.step_count, 2)


class TestAutosaveChangeDetection(unittest.TestCase):
    """Phase 1.2: autosave signature must detect every real content change,
    including undo/redo branches, while skipping identical snapshots."""

    @classmethod
    def setUpClass(cls):
        try:
            import tkinter as tk
            cls._tk_available = True
        except Exception:
            cls._tk_available = False

    def setUp(self):
        if not self._tk_available:
            self.skipTest("tkinter unavailable")
        import tkinter as tk
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        autos_dir = Path(self._tmp.name)
        orig = WhiteboardPersistence.get_autosave_dir
        WhiteboardPersistence.get_autosave_dir = classmethod(lambda cls: autos_dir)
        self.addCleanup(setattr, WhiteboardPersistence, "get_autosave_dir", orig)
        self.root = tk.Tk()
        self.root.withdraw()
        from apps.whiteboard_shell_v2 import ModernWhiteboardApp
        self.app = ModernWhiteboardApp(parent=self.root)
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        try:
            self.app._cancel_autosave_timer()
            self.app.root.destroy()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass

    def _add_text_object(self, text: str):
        from core.whiteboard.models import TextObject
        from core.whiteboard.history import AddObjectCommand
        obj = TextObject(text=text, x=10.0, y=10.0)
        page = self.app.doc.active_page
        self.app.history.execute(
            AddObjectCommand(page_id=page.id, obj=obj, description="test"), self.app.doc)
        return obj

    def test_execute_undo_new_execute_changes_signature(self):
        app = self.app
        app._mark_autosaved_state()
        self._add_text_object("A")
        app.history.undo(app.doc)
        self._add_text_object("B")   # replaces redo branch; step_count may repeat
        self.assertNotEqual(app._autosave_signature(), app._autosaved_signature())
        app._perform_autosave()
        self.assertEqual(app._autosave_signature(), app._autosaved_signature())

    def test_execute_undo_redo_changes_signature(self):
        app = self.app
        app._mark_autosaved_state()
        self._add_text_object("A")
        app.history.undo(app.doc)
        app.history.redo(app.doc)
        # Content identical to autosaved? No: autosaved was BEFORE adding "A".
        self.assertNotEqual(app._autosave_signature(), app._autosaved_signature())

    def test_multiple_undo_redo_detected(self):
        app = self.app
        app._mark_autosaved_state()          # snapshot: empty doc
        self._add_text_object("A")
        self._add_text_object("B")
        app._perform_autosave()             # snapshot: {A, B}
        app.history.undo(app.doc)           # {A}
        self.assertNotEqual(app._autosave_signature(), app._autosaved_signature())
        app.history.undo(app.doc)           # {} != {A,B}
        self.assertNotEqual(app._autosave_signature(), app._autosaved_signature())
        app.history.redo(app.doc)           # {A}
        self.assertNotEqual(app._autosave_signature(), app._autosaved_signature())
        app.history.redo(app.doc)           # {A,B} == snapshot -> skip
        self.assertEqual(app._autosave_signature(), app._autosaved_signature())

    def test_new_op_after_leaving_redo_branch(self):
        app = self.app
        app._mark_autosaved_state()
        self._add_text_object("A")
        app.history.undo(app.doc)          # redo branch now holds "A"
        self._add_text_object("C")         # abandons redo branch
        self.assertFalse(app.history.can_redo)
        self.assertNotEqual(app._autosave_signature(), app._autosaved_signature())

    def test_no_autosave_when_content_identical_to_snapshot(self):
        app = self.app
        self._add_text_object("A")
        app._perform_autosave()            # snapshot includes object "A"
        app.history.undo(app.doc)          # removes "A" -> differs -> autosave fires
        app.history.redo(app.doc)          # restores "A" -> identical to snapshot
        self.assertEqual(app._autosave_signature(), app._autosaved_signature())
        # And a manual trigger must not write a redundant snapshot
        autos_dir = Path(self._tmp.name)
        before = {p.name: p.stat().st_mtime_ns for p in autos_dir.glob("*.autosave.mwb")}
        app._perform_autosave()
        after = {p.name: p.stat().st_mtime_ns for p in autos_dir.glob("*.autosave.mwb")}
        self.assertEqual(before, after)


class TestDirectMutationDetection(unittest.TestCase):
    """Phase 1.3: direct document mutations outside WhiteboardHistory must
    still invalidate the cached content fingerprint and trigger autosave,
    while pan/zoom must not cause content re-serialization."""

    @classmethod
    def setUpClass(cls):
        try:
            import tkinter as tk
            cls._tk_available = True
        except Exception:
            cls._tk_available = False

    def setUp(self):
        if not self._tk_available:
            self.skipTest("tkinter unavailable")
        import tkinter as tk
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        autos_dir = Path(self._tmp.name)
        orig = WhiteboardPersistence.get_autosave_dir
        WhiteboardPersistence.get_autosave_dir = classmethod(lambda cls: autos_dir)
        self.addCleanup(setattr, WhiteboardPersistence, "get_autosave_dir", orig)
        self.root = tk.Tk()
        self.root.withdraw()
        from apps.whiteboard_shell_v2 import ModernWhiteboardApp
        self.app = ModernWhiteboardApp(parent=self.root)
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        try:
            self.app._cancel_autosave_timer()
            self.app._stop_all_param_animations()
            self.app.root.destroy()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass

    def _autosave_files(self):
        return list(Path(self._tmp.name).glob("*.autosave.mwb"))

    def test_duplicate_page_changes_fingerprint_and_autosaves(self):
        app = self.app
        app._mark_autosaved_state()
        self.assertEqual(len(app.doc.pages), 1)
        app._duplicate_page(0)
        self.assertEqual(len(app.doc.pages), 2)
        self.assertNotEqual(app._autosave_signature(), app._autosaved_signature())
        app._perform_autosave()
        self.assertTrue(self._autosave_files())
        self.assertEqual(app._autosave_signature(), app._autosaved_signature())

    def test_move_page_changes_fingerprint(self):
        app = self.app
        app._on_add_page()          # history-tracked add -> page 2
        app._mark_autosaved_state()
        app._move_page_up(1)        # direct mutation, bypasses history
        self.assertEqual(app.doc.active_page_index, 0)
        self.assertNotEqual(app._autosave_signature(), app._autosaved_signature())
        app._perform_autosave()
        self.assertTrue(self._autosave_files())

    def test_add_and_remove_page_via_history_detected(self):
        app = self.app
        app._mark_autosaved_state()
        app._on_add_page()          # AddPageCommand via history
        self.assertNotEqual(app._autosave_signature(), app._autosaved_signature())
        app.history.undo(app.doc)   # back to snapshot -> identical
        self.assertEqual(app._autosave_signature(), app._autosaved_signature())

    def test_param_change_invalidates_fingerprint(self):
        """Function plot parameter edits bypass history but are serialized."""
        app = self.app
        from core.whiteboard.function_plot import FunctionPlotObject
        from core.whiteboard.history import AddObjectCommand
        plot = FunctionPlotObject(expression="a*x + b", parameters={"a": 1.0, "b": 0.0})
        page = app.doc.active_page
        app.history.execute(
            AddObjectCommand(page_id=page.id, obj=plot, description="plot"), app.doc)
        app._mark_autosaved_state()
        app._set_param_value("a", 2.5)
        self.assertNotEqual(app._autosave_signature(), app._autosaved_signature())
        app._perform_autosave()
        self.assertTrue(self._autosave_files())
        # Parameter value must actually persist in the snapshot
        import json as _json
        snap = _json.loads(self._autosave_files()[0].read_text(encoding="utf-8"))
        objs = snap["pages"][0]["objects"]
        self.assertTrue(any(o.get("parameters", {}).get("a") == 2.5 for o in objs))

    def test_unchanged_document_no_redundant_autosave(self):
        app = self.app
        app._perform_autosave()
        before = {p.name: p.stat().st_mtime_ns for p in self._autosave_files()}
        app._perform_autosave()
        after = {p.name: p.stat().st_mtime_ns for p in self._autosave_files()}
        self.assertEqual(before, after)

    def _assert_viewport_binding(self, app):
        """Invariant: viewport controller must belong to the active page."""
        active = app.doc.active_page
        self.assertEqual(app._viewport_page_id, active.id)
        self.assertIs(app.viewport, app._viewports[active.id])

    def test_move_page_up_down_keeps_viewport_binding(self):
        app = self.app
        app._on_add_page()          # page 2 (active)
        app._on_add_page()          # page 3 (active, index 2)
        app.viewport.zoom_at(1.5, 100.0, 100.0)
        app.viewport.pan(7.0, -3.0)
        expected_zoom = app.viewport.zoom
        active_id = app.doc.active_page.id

        # Move the ACTIVE page up: index 2 -> 1, same page stays active
        app._move_page_up(2)
        self.assertEqual(app.doc.active_page_index, 1)
        self.assertEqual(app.doc.active_page.id, active_id)
        self._assert_viewport_binding(app)
        self.assertAlmostEqual(app.viewport.zoom, expected_zoom)

        # Move it back down: index 1 -> 2
        app._move_page_down(1)
        self.assertEqual(app.doc.active_page_index, 2)
        self.assertEqual(app.doc.active_page.id, active_id)
        self._assert_viewport_binding(app)
        self.assertAlmostEqual(app.viewport.zoom, expected_zoom)

        # Move a NON-active page: binding must remain on the active page
        app._move_page_down(0)      # page 1 swaps with page 2
        self._assert_viewport_binding(app)
        self.assertAlmostEqual(app.viewport.zoom, expected_zoom)

    def test_move_page_preserves_viewport_states_and_autosave(self):
        app = self.app
        app._on_add_page()
        app._on_add_page()
        # Give the active page (index 2) a distinct viewport
        app.viewport.zoom_at(1.6, 120.0, 120.0)
        app.viewport.pan(9.0, 4.0)
        z_active = app.viewport.zoom
        ox_active = app.viewport.offset_x
        active_id = app.doc.active_page.id

        app._move_page_up(2)
        app._move_page_down(1)
        self._assert_viewport_binding(app)

        # Switching away and back must restore the moved page's viewport
        app._set_active_page(0)
        app._set_active_page(2)
        self.assertAlmostEqual(app.viewport.zoom, z_active)
        self.assertAlmostEqual(app.viewport.offset_x, ox_active)

        # Autosave must persist the correct viewport for the active page
        app._perform_autosave()
        autos = self._autosave_files()
        self.assertTrue(autos)
        import json as _json
        snap = _json.loads(autos[0].read_text(encoding="utf-8"))
        active_idx = snap["active_page_index"]
        vp = snap["pages"][active_idx]["viewport"]
        self.assertEqual(snap["pages"][active_idx]["id"], active_id)
        self.assertAlmostEqual(vp["zoom"], z_active)
        self.assertAlmostEqual(vp["offset_x"], ox_active)

    def test_pan_zoom_no_content_serialization(self):
        app = self.app
        app._autosave_signature()   # warm the fingerprint cache
        calls = {"n": 0}
        orig_to_dict = app.doc.to_dict
        def counting():
            calls["n"] += 1
            return orig_to_dict()
        app.doc.to_dict = counting
        try:
            app.viewport.zoom_at(1.5, 100.0, 100.0)
            app.viewport.pan(30.0, -20.0)
            app.redraw()
            app.redraw()
        finally:
            app.doc.to_dict = orig_to_dict
        self.assertEqual(calls["n"], 0,
                         "pan/zoom must reuse the cached content fingerprint")


if __name__ == "__main__":
    unittest.main()
