"""Tests for core.release_recovery — persisted-state assessment."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_recovery import (
    AssessmentVerdict,
    assess_state_file,
    inspect_workflows,
)
from core.release_state import (
    SCHEMA_VERSION,
    StageRecord,
    WorkflowRecord,
    WorkflowState,
    WorkflowStore,
)


class RecoveryFixture:
    def __init__(self, tmp: Path):
        self.root = tmp / "release-work"
        self.store = WorkflowStore(self.root)

    def save(self, record: WorkflowRecord) -> Path:
        return self.store.save(record)


class TestAssessStateFile(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.fx = RecoveryFixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_missing_file(self):
        a = assess_state_file(self.fx.root / "_workflows" / "nope.json")
        self.assertEqual(a.verdict, AssessmentVerdict.CORRUPT)

    def test_corrupt_json(self):
        path = self.fx.root / "_workflows" / "bad.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{not json", encoding="utf-8")
        a = assess_state_file(path)
        self.assertEqual(a.verdict, AssessmentVerdict.CORRUPT)

    def test_wrong_schema_version(self):
        path = self.fx.root / "_workflows" / "old.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"schema_version": 999, "state": "CREATED"}), encoding="utf-8")
        a = assess_state_file(path)
        self.assertEqual(a.verdict, AssessmentVerdict.CORRUPT)

    def test_completed_workflow(self):
        rec = WorkflowRecord(workflow_id="wf-done", version="1.0.0")
        rec.transition(WorkflowState.CONFIG_LOADING, "t")
        rec.transition(WorkflowState.CONFIG_VALIDATING, "t")
        rec.transition(WorkflowState.CONFIG_VALIDATED, "t")
        # walk remaining happy path quickly
        for s in (WorkflowState.WORKSPACE_PREPARING, WorkflowState.WORKSPACE_READY,
                  WorkflowState.SOURCE_INSPECTING, WorkflowState.SOURCE_READY,
                  WorkflowState.ARTIFACT_DISCOVERY, WorkflowState.ARTIFACTS_DISCOVERED,
                  WorkflowState.ARTIFACT_VALIDATING, WorkflowState.ARTIFACTS_VALIDATED,
                  WorkflowState.MANIFEST_PREPARING, WorkflowState.MANIFEST_PREPARED,
                  WorkflowState.PREVIEW_GENERATING, WorkflowState.PREVIEW_READY,
                  WorkflowState.DRY_RUN_COMPLETED):
            rec.transition(s, "t")
        self.fx.save(rec)
        a = assess_state_file(self.fx.store.path_for("wf-done"))
        self.assertEqual(a.verdict, AssessmentVerdict.COMPLETED)
        self.assertEqual(a.state, "DRY_RUN_COMPLETED")

    def test_incomplete_workflow(self):
        rec = WorkflowRecord(workflow_id="wf-mid", version="1.0.0")
        rec.transition(WorkflowState.CONFIG_LOADING, "t")
        rec.transition(WorkflowState.CONFIG_VALIDATING, "t")
        self.fx.save(rec)
        a = assess_state_file(self.fx.store.path_for("wf-mid"))
        self.assertEqual(a.verdict, AssessmentVerdict.INCOMPLETE)
        self.assertIn("fresh dry-run", a.recommendation)

    def test_blocked_workflow(self):
        rec = WorkflowRecord(workflow_id="wf-blk", version="1.0.0")
        rec.transition(WorkflowState.CONFIG_LOADING, "t")
        rec.transition(WorkflowState.BLOCKED, "bad config")
        self.fx.save(rec)
        a = assess_state_file(self.fx.store.path_for("wf-blk"))
        self.assertEqual(a.verdict, AssessmentVerdict.BLOCKED)

    def test_failed_workflow(self):
        rec = WorkflowRecord(workflow_id="wf-fail", version="1.0.0")
        rec.transition(WorkflowState.CONFIG_LOADING, "t")
        rec.transition(WorkflowState.FAILED, "boom")
        self.fx.save(rec)
        a = assess_state_file(self.fx.store.path_for("wf-fail"))
        self.assertEqual(a.verdict, AssessmentVerdict.FAILED)

    def test_cancelled_workflow(self):
        rec = WorkflowRecord(workflow_id="wf-cancel", version="1.0.0")
        rec.transition(WorkflowState.CONFIG_LOADING, "t")
        rec.transition(WorkflowState.CANCELLED, "user")
        self.fx.save(rec)
        a = assess_state_file(self.fx.store.path_for("wf-cancel"))
        self.assertEqual(a.verdict, AssessmentVerdict.CANCELLED)

    def test_missing_workspace_flagged(self):
        rec = WorkflowRecord(workflow_id="wf-ws", version="1.0.0")
        for s in (WorkflowState.CONFIG_LOADING, WorkflowState.CONFIG_VALIDATING,
                  WorkflowState.CONFIG_VALIDATED, WorkflowState.WORKSPACE_PREPARING,
                  WorkflowState.WORKSPACE_READY):
            rec.transition(s, "t")
        rec.record_stage(StageRecord(
            name="workspace", status="completed",
            data={"workspace_path": str(self.fx.root / "gone-workspace")}))
        self.fx.save(rec)
        a = assess_state_file(self.fx.store.path_for("wf-ws"))
        self.assertEqual(a.verdict, AssessmentVerdict.MISSING)

    def test_stale_artifact_detected(self):
        # create a real artifact file, record its hash, then modify it
        art_dir = Path(self._tmp.name) / "artifacts"
        art_dir.mkdir()
        artifact = art_dir / "pkg.zip"
        artifact.write_bytes(b"original-content")
        from updater.integrity import sha256_file
        digest = sha256_file(artifact)

        rec = WorkflowRecord(workflow_id="wf-stale", version="1.0.0")
        rec.transition(WorkflowState.CONFIG_LOADING, "t")
        rec.artifacts = [{"name": "pkg.zip", "path": str(artifact), "sha256": digest}]
        self.fx.save(rec)
        # modify artifact after "validation"
        artifact.write_bytes(b"tampered-content")
        a = assess_state_file(self.fx.store.path_for("wf-stale"), verify_hashes=True)
        self.assertEqual(a.verdict, AssessmentVerdict.STALE)
        self.assertTrue(any(c.hash_state == "stale" for c in a.artifact_checks))

    def test_missing_artifact_flagged(self):
        rec = WorkflowRecord(workflow_id="wf-art", version="1.0.0")
        rec.transition(WorkflowState.CONFIG_LOADING, "t")
        rec.artifacts = [{"name": "gone.zip", "path": str(Path(self._tmp.name) / "nope.zip"),
                          "sha256": "0" * 64}]
        self.fx.save(rec)
        a = assess_state_file(self.fx.store.path_for("wf-art"))
        self.assertTrue(any(c.hash_state == "missing" for c in a.artifact_checks))
        self.assertTrue(any("missing" in i.lower() for i in a.issues))

    def test_no_auto_resume(self):
        """Assessment never mutates state: file bytes identical before/after."""
        rec = WorkflowRecord(workflow_id="wf-nomut", version="1.0.0")
        rec.transition(WorkflowState.CONFIG_LOADING, "t")
        path = self.fx.save(rec)
        before = path.read_bytes()
        assess_state_file(path)
        self.assertEqual(path.read_bytes(), before)


class TestInspectWorkflows(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.fx = RecoveryFixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_empty_store(self):
        self.assertEqual(inspect_workflows(self.fx.root), [])

    def test_multiple_workflows_assessed(self):
        for i, state in enumerate((WorkflowState.CONFIG_VALIDATED, WorkflowState.DRY_RUN_COMPLETED)):
            rec = WorkflowRecord(workflow_id=f"wf-{i}", version="1.0.0")
            rec.transition(WorkflowState.CONFIG_LOADING, "t")
            if state is WorkflowState.DRY_RUN_COMPLETED:
                for s in (WorkflowState.CONFIG_VALIDATING, WorkflowState.CONFIG_VALIDATED,
                          WorkflowState.WORKSPACE_PREPARING, WorkflowState.WORKSPACE_READY,
                          WorkflowState.SOURCE_INSPECTING, WorkflowState.SOURCE_READY,
                          WorkflowState.ARTIFACT_DISCOVERY, WorkflowState.ARTIFACTS_DISCOVERED,
                          WorkflowState.ARTIFACT_VALIDATING, WorkflowState.ARTIFACTS_VALIDATED,
                          WorkflowState.MANIFEST_PREPARING, WorkflowState.MANIFEST_PREPARED,
                          WorkflowState.PREVIEW_GENERATING, WorkflowState.PREVIEW_READY,
                          WorkflowState.DRY_RUN_COMPLETED):
                    rec.transition(s, "t")
            else:
                rec.transition(WorkflowState.CONFIG_VALIDATING, "t")
                rec.transition(WorkflowState.CONFIG_VALIDATED, "t")
            self.fx.save(rec)
        results = inspect_workflows(self.fx.root)
        self.assertEqual(len(results), 2)
        verdicts = {a.workflow_id: a.verdict for a in results}
        self.assertEqual(verdicts["wf-0"], AssessmentVerdict.INCOMPLETE)
        self.assertEqual(verdicts["wf-1"], AssessmentVerdict.COMPLETED)


if __name__ == "__main__":
    unittest.main()
