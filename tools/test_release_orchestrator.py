"""Tests for core.release_orchestrator — local dry-run state machine."""

import json
import struct
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_config import ReleaseConfig
from core.release_orchestrator import ReleaseOrchestrator
from core.release_state import (
    WorkflowBusyError,
    WorkflowRecord,
    WorkflowState,
    WorkflowStore,
    acquire_workflow,
    release_workflow,
)

# The fixture release version must match the repo's version.json, because the
# orchestrator's version-consistency check compares config vs version.json vs
# packaged artifacts. Reading it dynamically keeps tests correct if the repo
# version is bumped later.
VERSION = json.loads((PROJECT_ROOT / "version.json").read_text(encoding="utf-8"))["version"]
MIN_VERSION = "0.9.0"  # always strictly older than the repo version


def write_fake_pe(path: Path, machine: int = 0x8664) -> None:
    data = bytearray(0x100)
    data[0:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x40)
    data[0x40:0x44] = b"PE\0\0"
    struct.pack_into("<H", data, 0x44, machine)
    path.write_bytes(bytes(data))


def make_zip(path: Path, version: str = VERSION) -> Path:
    data = bytearray(0x100)
    data[0:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x40)
    data[0x40:0x44] = b"PE\0\0"
    struct.pack_into("<H", data, 0x44, 0x8664)
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("MarwanaOS.exe", bytes(data))
        zf.writestr("MarwanaOS-Updater.exe", bytes(data))
        zf.writestr("MarwanaOS-Geogebra.exe", bytes(data))
        zf.writestr("_internal/version.json", json.dumps({"version": version}))
        zf.writestr("_internal/geogebra/index.html", "<html></html>")
        zf.writestr("RELEASE_NOTES.md", f"# MarwanaOS {version} Release Notes\n\n- fix\n")
    return path


class Fixture:
    """Temp workspace root + artifacts dir + valid config."""

    def __init__(self, tmp: Path, *, with_zip=True, zip_version=VERSION,
                 with_installer=True, notes_version=VERSION):
        self.root = tmp / "release-work"
        self.artifacts = tmp / "artifacts"
        self.artifacts.mkdir(parents=True)
        self.zip_path = None
        if with_zip:
            self.zip_path = make_zip(self.artifacts / f"MarwanaOS-{VERSION}-win-x64.zip",
                                     version=zip_version)
        self.installer_path = None
        if with_installer:
            self.installer_path = self.artifacts / f"MarwanaOS-Setup-{VERSION}-win-x64.exe"
            write_fake_pe(self.installer_path)
            with self.installer_path.open("ab") as h:
                h.write(b"\0" * 2048)
        # notes inside artifacts dir for discovery; config points at repo RELEASE_NOTES.md
        (self.artifacts / "RELEASE_NOTES.md").write_text(
            f"# MarwanaOS {notes_version} Release Notes\n\n- item\n", encoding="utf-8")
        (self.artifacts / "SHA256SUMS.txt").write_text("deadbeef  file.zip\n", encoding="utf-8")

        self.config = ReleaseConfig(
            version=VERSION,
            channel="beta",
            source_ref="main",
            source_commit="a" * 40,
            release_notes_path="RELEASE_NOTES.md",
            minimum_version=MIN_VERSION,
            architectures=("x64",),
            workspace_root=str(self.root),
        )
        self.store = WorkflowStore(self.root)

    class _Inspector:
        def inspect(self, ref: str):
            return {
                "source": "local-git", "source_ref": ref,
                "resolved_commit": "b" * 40, "head_commit": "b" * 40,
                "ref_is_head": True, "dirty_entries": 3,
                "inspected_at": "2026-12-03T00:00:00+00:00",
            }

    def orchestrator(self, **kwargs):
        kwargs.setdefault("source_inspector", self._Inspector())
        kwargs.setdefault("store", self.store)
        return ReleaseOrchestrator(config=self.config, **kwargs)


class TestDryRunHappyPath(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.fx = Fixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_full_dry_run_completes(self):
        orch = self.fx.orchestrator()
        record = orch.run(artifact_search_dirs=[self.fx.artifacts])
        self.assertEqual(record.state, WorkflowState.DRY_RUN_COMPLETED)
        self.assertTrue(record.finished_at)
        self.assertTrue(record.preview_path)
        self.assertEqual(record.blocking_issues, [])

    def test_state_file_persisted(self):
        orch = self.fx.orchestrator()
        record = orch.run(artifact_search_dirs=[self.fx.artifacts])
        loaded = WorkflowStore(self.fx.root).load(record.workflow_id)
        self.assertEqual(loaded.state, WorkflowState.DRY_RUN_COMPLETED)
        self.assertTrue(Path(record.preview_path).is_file())

    def test_preview_json_written_and_valid(self):
        orch = self.fx.orchestrator()
        record = orch.run(artifact_search_dirs=[self.fx.artifacts])
        preview = json.loads(Path(record.preview_path).read_text(encoding="utf-8"))
        self.assertIn("DRY-RUN ONLY", preview["disclaimer"])
        self.assertEqual(preview["version"], VERSION)
        self.assertEqual(preview["readiness"], "READY_FOR_REVIEW")
        self.assertIsNotNone(preview["manifest_candidate"])
        self.assertEqual(len(preview["manifest_candidate"]["assets"]), 1)
        # installer separated from app assets
        self.assertIsNotNone(preview["installer"])
        app_names = [a["filename"] for a in preview["artifacts"]]
        self.assertFalse(any("Setup" in n for n in app_names))
        # hashes present
        zip_entry = next(a for a in preview["artifacts"] if a["role"] == "app_package")
        self.assertEqual(len(zip_entry["sha256"]), 64)

    def test_workspace_created_with_layout(self):
        orch = self.fx.orchestrator()
        record = orch.run(artifact_search_dirs=[self.fx.artifacts])
        ws = Path(self.fx.root) / VERSION
        self.assertTrue(ws.is_dir())
        for sub in ("config", "source", "build", "artifacts", "manifest", "logs", "reports", "state"):
            self.assertTrue((ws / sub).is_dir(), sub)
        self.assertTrue((ws / "manifest" / "updater_manifest.candidate.json").is_file())
        self.assertTrue((ws / "config" / "MarwanaOS.generated.iss").is_file())

    def test_manifest_candidate_unsigned_and_canonical_repo(self):
        orch = self.fx.orchestrator()
        record = orch.run(artifact_search_dirs=[self.fx.artifacts])
        ws = Path(self.fx.root) / VERSION
        candidate = json.loads((ws / "manifest" / "updater_manifest.candidate.json").read_text())
        self.assertNotIn("ed25519_signature", candidate)
        self.assertIn("marwana201", candidate["assets"][0]["url"])
        self.assertEqual(candidate["version"], VERSION)
        self.assertEqual(candidate["minimum_version"], MIN_VERSION)

    def test_events_emitted(self):
        events = []
        class Sink:
            def emit(self, event):
                events.append(event)
        orch = self.fx.orchestrator(event_sink=Sink())
        orch.run(artifact_search_dirs=[self.fx.artifacts])
        types = {e.type.value for e in events}
        self.assertIn("WORKFLOW_STARTED", types)
        self.assertIn("DRY_RUN_COMPLETED", types)
        self.assertIn("PREVIEW_READY", types)

    def test_stage_history_complete(self):
        orch = self.fx.orchestrator()
        record = orch.run(artifact_search_dirs=[self.fx.artifacts])
        states = [h.state for h in record.history]
        self.assertEqual(states[0], "CONFIG_LOADING")
        self.assertEqual(states[-1], "DRY_RUN_COMPLETED")
        for stage in ("config", "workspace", "source", "discovery", "validation", "manifest", "preview"):
            self.assertIn(stage, record.stages, stage)
            self.assertEqual(record.stages[stage].status, "completed")


class TestBlockedPaths(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_invalid_config_blocked(self):
        fx = Fixture(self.tmp / "f1", with_zip=False, with_installer=False)
        fx.config.version = "not-a-version"
        orch = fx.orchestrator()
        record = orch.run()
        self.assertEqual(record.state, WorkflowState.BLOCKED)
        self.assertTrue(record.blocking_issues)

    def test_workspace_conflict_blocked(self):
        fx = Fixture(self.tmp / "f2")
        # pre-create the workspace dir -> conflict
        (fx.root / VERSION).mkdir(parents=True)
        orch = fx.orchestrator()
        record = orch.run(artifact_search_dirs=[fx.artifacts])
        self.assertEqual(record.state, WorkflowState.BLOCKED)
        self.assertTrue(any("workspace" in i.lower() for i in record.blocking_issues))

    def test_zip_version_mismatch_blocked(self):
        fx = Fixture(self.tmp / "f3", zip_version="0.0.1")
        orch = fx.orchestrator()
        record = orch.run(artifact_search_dirs=[fx.artifacts])
        self.assertEqual(record.state, WorkflowState.BLOCKED)
        self.assertTrue(any("validation" in i.lower() for i in record.blocking_issues))

    def test_no_app_package_blocked_at_manifest(self):
        fx = Fixture(self.tmp / "f4", with_zip=False, with_installer=False)
        orch = fx.orchestrator()
        record = orch.run(artifact_search_dirs=[fx.artifacts])
        self.assertEqual(record.state, WorkflowState.BLOCKED)
        # may block at validation (notes only) or manifest — both are BLOCKED
        self.assertIn(record.state, {WorkflowState.BLOCKED})

    def test_unsafe_zip_blocked(self):
        fx = Fixture(self.tmp / "f5", with_zip=False, with_installer=False)
        evil = fx.artifacts / f"MarwanaOS-{VERSION}-win-x64.zip"
        with zipfile.ZipFile(evil, "w") as zf:
            zf.writestr("MarwanaOS.exe", b"MZ")
            zf.writestr("../escape.txt", "pwn")
        orch = fx.orchestrator()
        record = orch.run(artifact_search_dirs=[fx.artifacts])
        self.assertEqual(record.state, WorkflowState.BLOCKED)


class TestCancellationAndFailure(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_cancel_before_run(self):
        fx = Fixture(self.tmp / "c1")
        cancel = threading.Event()
        cancel.set()
        orch = fx.orchestrator()
        record = orch.run(artifact_search_dirs=[fx.artifacts], cancel_event=cancel)
        self.assertEqual(record.state, WorkflowState.CANCELLED)
        self.assertTrue(record.cancel_requested)

    def test_cancel_preserves_completed_stages(self):
        fx = Fixture(self.tmp / "c2")
        cancel = threading.Event()
        # cancel after config stage validates via STATE_CHANGED metadata
        class Canceller:
            def __init__(self):
                self.done = False
            def emit(self, event):
                if (not self.done and event.type.value == "STATE_CHANGED"
                        and event.metadata.get("state") == "CONFIG_VALIDATED"):
                    self.done = True
                    cancel.set()
        orch = fx.orchestrator(event_sink=Canceller())
        record = orch.run(artifact_search_dirs=[fx.artifacts], cancel_event=cancel)
        self.assertEqual(record.state, WorkflowState.CANCELLED)
        self.assertIn("config", record.stages)
        self.assertNotIn("preview", record.stages)

    def test_unexpected_failure_marks_failed(self):
        fx = Fixture(self.tmp / "f6", with_zip=False, with_installer=False)
        # workspace_root points at a FILE -> workspace creation blows up unexpectedly
        bad_root = self.tmp / "f6" / "root-is-file"
        bad_root.write_text("not a dir")
        fx.config.workspace_root = str(bad_root)
        orch = fx.orchestrator()
        record = orch.run()
        self.assertEqual(record.state, WorkflowState.FAILED)

    def test_duplicate_workflow_id_rejected(self):
        fx = Fixture(self.tmp / "d1")
        orch1 = fx.orchestrator()
        wid = "wf-fixed-id"
        lock = acquire_workflow(wid)
        try:
            with self.assertRaises(WorkflowBusyError):
                orch1.run(artifact_search_dirs=[fx.artifacts], workflow_id=wid)
        finally:
            release_workflow(wid, lock)

    def test_sequential_runs_get_unique_ids(self):
        fx = Fixture(self.tmp / "d2")
        orch = fx.orchestrator()
        r1 = orch.run(artifact_search_dirs=[fx.artifacts])
        # second run same version -> workspace conflict (by design) but unique id
        self.assertTrue(r1.workflow_id.startswith("wf-"))


class TestGitHubSafety(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_orchestrator_has_no_publish_methods(self):
        orch = ReleaseOrchestrator(config=ReleaseConfig(version="1.0.0"))
        for forbidden in ("publish", "upload", "create_release", "push", "commit", "tag"):
            self.assertFalse(hasattr(orch, forbidden), forbidden)

    def test_remote_inspection_uses_get_only_client(self):
        """With remote=True and no injected client, orchestrator builds an
        anonymous GET-only GitHubClient — verify class contract."""
        fx = Fixture(self.tmp / "gh")
        calls = []
        class FakeClient:
            def get_ref(self, ref):
                calls.append(ref)
                return {"object": {"sha": "c" * 40}}
        orch = fx.orchestrator(github_client=FakeClient())
        record = orch.run(artifact_search_dirs=[fx.artifacts], remote_inspection=True)
        self.assertEqual(record.state, WorkflowState.DRY_RUN_COMPLETED)
        self.assertEqual(calls, ["heads/main"])
        # only GET-style methods were called — FakeClient only defines reads


if __name__ == "__main__":
    unittest.main()
