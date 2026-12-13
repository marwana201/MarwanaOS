"""Tests for core.release_integrity — inventory, verification, safety."""

import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_integrity import (
    ArtifactInventory,
    ArtifactRole,
    build_inventory,
    detect_unexpected_files,
    resolve_safe,
    verify_application_package,
    verify_installer,
    verify_manifest_candidate,
    verify_release_notes,
)
from core.release_state import WorkflowState
from tools.test_release_orchestrator import Fixture, VERSION, make_zip, write_fake_pe


class IntegrityFixture:
    def __init__(self, tmp: Path, name: str = "int"):
        self.fx = Fixture(tmp / name)
        self.record = self.fx.orchestrator().run(
            artifact_search_dirs=[self.fx.artifacts])
        assert self.record.state is WorkflowState.DRY_RUN_COMPLETED
        self.ws = Path(self.fx.root) / VERSION


class TestInventory(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.fx = IntegrityFixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_roles_mapped_and_installer_separate(self):
        inv = build_inventory(self.fx.record, workspace_path=self.fx.ws)
        roles = {e.role for e in inv.entries}
        self.assertIn(ArtifactRole.APPLICATION_PACKAGE, roles)
        self.assertIn(ArtifactRole.INSTALLER, roles)
        self.assertIn(ArtifactRole.RELEASE_NOTES, roles)
        self.assertIn(ArtifactRole.MANIFEST_CANDIDATE, roles)
        # installer must never appear as app package
        for e in inv.by_role(ArtifactRole.APPLICATION_PACKAGE):
            self.assertNotIn("Setup", e.filename)
            self.assertTrue(e.filename.lower().endswith(".zip"))

    def test_fresh_hashes_match_recorded(self):
        inv = build_inventory(self.fx.record, workspace_path=self.fx.ws)
        for e in inv.entries:
            if e.recorded_sha256:
                self.assertEqual(e.sha256, e.recorded_sha256, e.filename)
                self.assertTrue(e.verified_at)

    def test_missing_artifact_detected(self):
        zips = list(self.fx.fx.artifacts.glob("*.zip"))
        zips[0].unlink()
        inv = build_inventory(self.fx.record, workspace_path=self.fx.ws)
        missing = [e for e in inv.entries if not e.sha256]
        self.assertTrue(missing)
        self.assertTrue(any("missing" in e.notes for e in missing))

    def test_modified_artifact_new_hash(self):
        zips = list(self.fx.fx.artifacts.glob("*.zip"))
        recorded = zips[0].read_bytes()
        with zips[0].open("ab") as h:
            h.write(b"x")
        inv = build_inventory(self.fx.record, workspace_path=self.fx.ws)
        entry = next(e for e in inv.entries if e.filename == zips[0].name)
        self.assertNotEqual(entry.sha256, entry.recorded_sha256)

    def test_path_outside_roots_rejected(self):
        outside = Path(self._tmp.name) / "outside-secret.txt"
        outside.write_text("secret")
        inv = ArtifactInventory(entries=[])
        from core.release_integrity import InventoryEntry
        e = InventoryEntry(artifact_id="x", role=ArtifactRole.SUPPORTING_FILE,
                           filename="outside-secret.txt", path=str(outside))
        inv.entries.append(e)
        build_inventory  # noqa
        # resolve_safe must reject: allowed roots = workspace + artifacts + repo
        roots = [self.fx.ws, self.fx.fx.artifacts, PROJECT_ROOT]
        self.assertIsNone(resolve_safe(outside, roots))

    def test_symlink_escape_rejected(self):
        target = Path(self._tmp.name) / "real.txt"
        target.write_text("data")
        link = self.fx.fx.artifacts / "link.txt"
        try:
            os.symlink(target, link)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable on this platform")
        roots = [self.fx.ws, self.fx.fx.artifacts]
        # link resolves outside artifacts dir -> rejected
        self.assertIsNone(resolve_safe(link, roots))


class TestUnexpectedFiles(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.fx = IntegrityFixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_unexpected_zip_detected(self):
        inv = build_inventory(self.fx.record, workspace_path=self.fx.ws)
        before = detect_unexpected_files([self.fx.fx.artifacts], inv)
        self.assertEqual(before, [])
        # drop an extra package-pattern file into the search dir
        make_zip(self.fx.fx.artifacts / "MarwanaOS-9.9.9-win-x64.zip")
        after = detect_unexpected_files([self.fx.fx.artifacts], inv)
        self.assertEqual(len(after), 1)
        self.assertIn("9.9.9", after[0])

    def test_unrelated_files_ignored(self):
        inv = build_inventory(self.fx.record, workspace_path=self.fx.ws)
        (self.fx.fx.artifacts / "readme.txt").write_text("hi")
        (self.fx.fx.artifacts / "random.bin").write_bytes(b"\x00")
        self.assertEqual(detect_unexpected_files([self.fx.fx.artifacts], inv), [])

    def test_nested_unexpected_files_detected(self):
        # audit F-04: artifact-pattern files in subdirectories must not
        # slip past the integrity inventory check.
        inv = build_inventory(self.fx.record, workspace_path=self.fx.ws)
        nested = self.fx.fx.artifacts / "nested" / "deep"
        nested.mkdir(parents=True)
        make_zip(nested / "MarwanaOS-9.9.9-win-x64.zip")
        (nested / "MarwanaOS-Setup-9.9.9.exe").write_bytes(b"MZ" + b"\x00" * 100)
        (nested / "updater_manifest.evil.json").write_text("{}")
        found = detect_unexpected_files([self.fx.fx.artifacts], inv)
        self.assertEqual(len(found), 3, found)
        self.assertTrue(all("nested" in p for p in found))

    def test_nested_unexpected_via_gate_fails(self):
        # end-to-end: the ARTIFACT_INVENTORY gate must see nested strays
        from core.release_candidate import build_candidate
        from core.release_gates import GateName, evaluate_gates
        nested = self.fx.fx.artifacts / "sneaky"
        nested.mkdir()
        make_zip(nested / "MarwanaOS-8.8.8-win-x64.zip")
        config = self.fx.fx.config
        ws = self.fx.ws
        candidate = build_candidate(self.fx.record, config=config,
                                    workspace_path=ws)
        report = evaluate_gates(
            self.fx.record, candidate, config=config, workspace_path=ws,
            search_dirs=[self.fx.fx.artifacts])
        igate = report.result(GateName.ARTIFACT_INVENTORY)
        self.assertEqual(igate.status, "FAIL")
        self.assertFalse(report.approval_permitted)


class TestDeepVerification(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.fx = IntegrityFixture(Path(self._tmp.name))
        self.inv = build_inventory(self.fx.record, workspace_path=self.fx.ws)

    def tearDown(self):
        self._tmp.cleanup()

    def _entry(self, role, suffix=""):
        return next(e for e in self.inv.entries if e.role is role)

    def test_app_package_ok(self):
        e = self._entry(ArtifactRole.APPLICATION_PACKAGE)
        res = verify_application_package(e, expected_version=VERSION,
                                         expected_architecture="x64")
        self.assertTrue(res["ok"], res["problems"])
        self.assertEqual(res["architecture"], "x64")
        self.assertEqual(res["version"], VERSION)

    def test_app_package_wrong_version_fails(self):
        e = self._entry(ArtifactRole.APPLICATION_PACKAGE)
        res = verify_application_package(e, expected_version="0.0.1",
                                         expected_architecture="x64")
        self.assertFalse(res["ok"])

    def test_unsafe_zip_detected(self):
        evil = self.fx.fx.artifacts / f"MarwanaOS-{VERSION}-evil.zip"
        with zipfile.ZipFile(evil, "w") as zf:
            zf.writestr("MarwanaOS.exe", b"MZ")
            zf.writestr("../escape.txt", "pwn")
        from core.release_integrity import InventoryEntry
        e = InventoryEntry(artifact_id="x", role=ArtifactRole.APPLICATION_PACKAGE,
                           filename=evil.name, path=str(evil))
        res = verify_application_package(e, expected_version=VERSION)
        self.assertFalse(res["ok"])

    def test_installer_verified(self):
        e = self._entry(ArtifactRole.INSTALLER)
        res = verify_installer(e, expected_version=VERSION)
        self.assertTrue(res["ok"], res["problems"])

    def test_installer_confusion_zip_rejected(self):
        # a ZIP renamed .exe must be caught as installer/package confusion
        fake = self.fx.fx.artifacts / "MarwanaOS-Setup-fake.exe"
        make_zip(fake)
        from core.release_integrity import InventoryEntry
        e = InventoryEntry(artifact_id="x", role=ArtifactRole.INSTALLER,
                           filename=fake.name, path=str(fake))
        res = verify_installer(e, expected_version=VERSION)
        self.assertFalse(res["ok"])
        self.assertTrue(any("confusion" in p or "archive" in p for p in res["problems"]))

    def test_release_notes_ok(self):
        res = verify_release_notes(None, PROJECT_ROOT / "RELEASE_NOTES.md",
                                   expected_version=VERSION)
        self.assertTrue(res["ok"], res["problems"])
        self.assertEqual(len(res["sha256"]), 64)

    def test_release_notes_missing(self):
        res = verify_release_notes(None, Path(self._tmp.name) / "nope.md")
        self.assertFalse(res["ok"])

    def test_manifest_consistency_ok(self):
        mpath = self.fx.ws / "manifest" / "updater_manifest.candidate.json"
        res = verify_manifest_candidate(
            mpath, self.inv, expected_version=VERSION,
            expected_minimum="0.9.0",
            canonical_repo="marwana201/MarwanaOS")
        self.assertTrue(res["ok"], res["problems"])

    def test_manifest_hash_mismatch_fails(self):
        mpath = self.fx.ws / "manifest" / "updater_manifest.candidate.json"
        data = json.loads(mpath.read_text())
        data["assets"][0]["sha256"] = "0" * 64
        mpath.write_text(json.dumps(data))
        res = verify_manifest_candidate(mpath, self.inv, expected_version=VERSION)
        self.assertFalse(res["ok"])
        self.assertTrue(any("sha256" in p for p in res["problems"]))

    def test_manifest_missing_asset_fails(self):
        mpath = self.fx.ws / "manifest" / "updater_manifest.candidate.json"
        data = json.loads(mpath.read_text())
        data["assets"] = []
        mpath.write_text(json.dumps(data))
        res = verify_manifest_candidate(mpath, self.inv, expected_version=VERSION)
        self.assertFalse(res["ok"])


if __name__ == "__main__":
    unittest.main()
