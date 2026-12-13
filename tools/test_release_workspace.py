"""Tests for core.release_workspace — isolated release workspaces."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_workspace import (
    METADATA_FILE,
    SUBDIRECTORIES,
    ReleaseWorkspace,
    UnsafeWorkspacePathError,
    WorkspaceConflictError,
    WorkspaceError,
)


class TestReleaseWorkspace(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "release-work"

    def tearDown(self):
        self._tmp.cleanup()

    def test_create_layout(self):
        ws = ReleaseWorkspace.create("1.0.0-beta.6", root=self.root)
        self.assertTrue(ws.path.is_dir())
        for sub in SUBDIRECTORIES:
            self.assertTrue((ws.path / sub).is_dir(), sub)
        meta = json.loads((ws.path / METADATA_FILE).read_text(encoding="utf-8"))
        self.assertEqual(meta["version"], "1.0.0-beta.6")
        self.assertTrue(meta["created_at"])

    def test_create_is_deterministic(self):
        ws1 = ReleaseWorkspace.create("1.0.0-beta.6", root=self.root)
        self.assertEqual(ws1.path, ReleaseWorkspace.workspace_path("1.0.0-beta.6", self.root))

    def test_existing_workspace_conflicts(self):
        ReleaseWorkspace.create("1.0.0-beta.6", root=self.root)
        with self.assertRaises(WorkspaceConflictError):
            ReleaseWorkspace.create("1.0.0-beta.6", root=self.root)

    def test_open_existing(self):
        ReleaseWorkspace.create("1.0.0-beta.6", root=self.root)
        ws = ReleaseWorkspace.open("1.0.0-beta.6", root=self.root)
        self.assertEqual(ws.version, "1.0.0-beta.6")
        self.assertIsNotNone(ws.metadata)

    def test_open_missing_raises(self):
        with self.assertRaises(WorkspaceError):
            ReleaseWorkspace.open("9.9.9", root=self.root)

    def test_unsafe_versions_rejected(self):
        for bad in ("..", "a/b", "a\\b", "", "  ", "x" * 100):
            with self.assertRaises(UnsafeWorkspacePathError, msg=bad):
                ReleaseWorkspace.workspace_path(bad, self.root)

    def test_subdir_rejects_unknown(self):
        ws = ReleaseWorkspace.create("1.0.0-beta.6", root=self.root)
        with self.assertRaises(UnsafeWorkspacePathError):
            ws.subdir("../../../etc")
        with self.assertRaises(UnsafeWorkspacePathError):
            ws.subdir("custom-dir")

    def test_resolve_inside_blocks_traversal(self):
        ws = ReleaseWorkspace.create("1.0.0-beta.6", root=self.root)
        for bad in ("../escape.txt", "..\\escape.txt", "state/../../escape.txt"):
            with self.assertRaises(UnsafeWorkspacePathError, msg=bad):
                ws.resolve_inside(bad)
        with self.assertRaises(UnsafeWorkspacePathError):
            ws.resolve_inside(str(self.root / "absolute.txt"))
        ok = ws.resolve_inside("state/result.json")
        self.assertTrue(str(ok).startswith(str(ws.path.resolve())))

    def test_write_and_read_json(self):
        ws = ReleaseWorkspace.create("1.0.0-beta.6", root=self.root)
        ws.write_json("state/release-state.json", {"stage": "VALIDATING"})
        self.assertEqual(ws.read_json("state/release-state.json"), {"stage": "VALIDATING"})
        self.assertIsNone(ws.read_json("state/missing.json"))

    def test_multiple_versions_coexist(self):
        ReleaseWorkspace.create("1.0.0-beta.6", root=self.root)
        ReleaseWorkspace.create("1.0.0-beta.7", root=self.root)
        versions = ReleaseWorkspace.list_versions(self.root)
        self.assertEqual(versions, ["1.0.0-beta.6", "1.0.0-beta.7"])

    def test_unrelated_files_preserved(self):
        sentinel = self.root / "1.0.0-beta.6" / "artifacts" / "keep.bin"
        ReleaseWorkspace.create("1.0.0-beta.6", root=self.root)
        sentinel.write_bytes(b"precious")
        # Re-opening must not touch it; creating same version still conflicts.
        with self.assertRaises(WorkspaceConflictError):
            ReleaseWorkspace.create("1.0.0-beta.6", root=self.root)
        self.assertEqual(sentinel.read_bytes(), b"precious")

    def test_list_versions_empty_root(self):
        self.assertEqual(ReleaseWorkspace.list_versions(self.root / "nope"), [])


if __name__ == "__main__":
    unittest.main()
