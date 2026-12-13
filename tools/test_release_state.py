"""Tests for core.release_state — state machine, transitions, persistence."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_state import (
    SCHEMA_VERSION,
    TERMINAL_STATES,
    TRANSITIONS,
    InvalidTransitionError,
    StageRecord,
    WorkflowBusyError,
    WorkflowRecord,
    WorkflowState,
    WorkflowStore,
    acquire_workflow,
    assert_transition,
    atomic_write_json,
    can_transition,
    release_workflow,
)


class TestTransitionTable(unittest.TestCase):
    def test_happy_path_walks_to_completion(self):
        record = WorkflowRecord(workflow_id="wf-t", version="1.0.0")
        path = [
            WorkflowState.CONFIG_LOADING, WorkflowState.CONFIG_VALIDATING,
            WorkflowState.CONFIG_VALIDATED, WorkflowState.WORKSPACE_PREPARING,
            WorkflowState.WORKSPACE_READY, WorkflowState.SOURCE_INSPECTING,
            WorkflowState.SOURCE_READY, WorkflowState.ARTIFACT_DISCOVERY,
            WorkflowState.ARTIFACTS_DISCOVERED, WorkflowState.ARTIFACT_VALIDATING,
            WorkflowState.ARTIFACTS_VALIDATED, WorkflowState.MANIFEST_PREPARING,
            WorkflowState.MANIFEST_PREPARED, WorkflowState.PREVIEW_GENERATING,
            WorkflowState.PREVIEW_READY, WorkflowState.DRY_RUN_COMPLETED,
        ]
        for target in path:
            record.transition(target, f"to {target.value}")
        self.assertEqual(record.state, WorkflowState.DRY_RUN_COMPLETED)
        self.assertTrue(record.finished_at)
        self.assertEqual(len(record.history), len(path))

    def test_every_transition_in_table_is_legal(self):
        for current, targets in TRANSITIONS.items():
            for target in targets:
                self.assertTrue(can_transition(current, target), f"{current}->{target}")
                assert_transition(current, target)  # must not raise

    def test_blocked_only_from_work_states(self):
        blockable = {
            WorkflowState.CONFIG_LOADING, WorkflowState.CONFIG_VALIDATING,
            WorkflowState.WORKSPACE_PREPARING, WorkflowState.SOURCE_INSPECTING,
            WorkflowState.ARTIFACT_VALIDATING, WorkflowState.MANIFEST_PREPARING,
            WorkflowState.PREVIEW_GENERATING,
        }
        for state in WorkflowState:
            if state in TERMINAL_STATES:
                continue
            allowed = can_transition(state, WorkflowState.BLOCKED)
            self.assertEqual(allowed, state in blockable, state)

    def test_invalid_transitions_rejected(self):
        bad = [
            (WorkflowState.CREATED, WorkflowState.DRY_RUN_COMPLETED),
            (WorkflowState.CONFIG_VALIDATED, WorkflowState.DRY_RUN_COMPLETED),
            (WorkflowState.BLOCKED, WorkflowState.DRY_RUN_COMPLETED),
            (WorkflowState.FAILED, WorkflowState.DRY_RUN_COMPLETED),
            (WorkflowState.CANCELLED, WorkflowState.DRY_RUN_COMPLETED),
            (WorkflowState.DRY_RUN_COMPLETED, WorkflowState.CONFIG_LOADING),
            (WorkflowState.BLOCKED, WorkflowState.CONFIG_LOADING),
            (WorkflowState.FAILED, WorkflowState.WORKSPACE_READY),
        ]
        for current, target in bad:
            self.assertFalse(can_transition(current, target), f"{current}->{target}")
            with self.assertRaises(InvalidTransitionError):
                assert_transition(current, target)

    def test_terminal_states_have_no_outgoing(self):
        for terminal in TERMINAL_STATES:
            self.assertEqual(TRANSITIONS[terminal], frozenset())

    def test_cancel_allowed_from_any_non_terminal(self):
        for state in WorkflowState:
            if state not in TERMINAL_STATES:
                self.assertTrue(can_transition(state, WorkflowState.CANCELLED), state)

    def test_failed_allowed_from_any_started_state(self):
        # CREATED may only advance or cancel — failure requires a started stage.
        for state in WorkflowState:
            if state in TERMINAL_STATES or state is WorkflowState.CREATED:
                continue
            self.assertTrue(can_transition(state, WorkflowState.FAILED), state)
        self.assertFalse(can_transition(WorkflowState.CREATED, WorkflowState.FAILED))

    def test_record_transition_rejects_illegal(self):
        record = WorkflowRecord(workflow_id="wf-x", version="1.0.0")
        with self.assertRaises(InvalidTransitionError):
            record.transition(WorkflowState.DRY_RUN_COMPLETED)

    def test_history_has_timestamps_and_reasons(self):
        record = WorkflowRecord(workflow_id="wf-h", version="1.0.0")
        record.transition(WorkflowState.CONFIG_LOADING, "loading")
        record.transition(WorkflowState.CONFIG_VALIDATING, "validating")
        self.assertEqual(len(record.history), 2)
        for entry in record.history:
            self.assertTrue(entry.timestamp)
            self.assertTrue(entry.reason)


class TestWorkflowRecordSerialization(unittest.TestCase):
    def test_round_trip(self):
        record = WorkflowRecord(workflow_id="wf-ser", version="1.0.0-beta.6", channel="beta")
        record.transition(WorkflowState.CONFIG_LOADING, "t")
        record.transition(WorkflowState.CONFIG_VALIDATING, "v")
        record.transition(WorkflowState.BLOCKED, "bad config")
        record.record_stage(StageRecord(name="config", status="blocked", summary="2 errors", error="x"))
        record.blocking_issues.append("config: bad")
        record.artifacts.append({"name": "a.zip", "sha256": "f" * 64})
        data = record.to_dict()
        json.dumps(data)  # serializable
        loaded = WorkflowRecord.from_dict(data)
        self.assertEqual(loaded.workflow_id, "wf-ser")
        self.assertEqual(loaded.state, WorkflowState.BLOCKED)
        self.assertEqual(len(loaded.history), 3)
        self.assertEqual(loaded.stages["config"].status, "blocked")
        self.assertEqual(loaded.artifacts[0]["sha256"], "f" * 64)

    def test_from_dict_rejects_bad_schema(self):
        with self.assertRaises(ValueError):
            WorkflowRecord.from_dict({"schema_version": 999, "state": "CREATED"})

    def test_from_dict_rejects_unknown_state(self):
        with self.assertRaises(ValueError):
            WorkflowRecord.from_dict({"schema_version": SCHEMA_VERSION, "state": "PUBLISHED"})

    def test_from_dict_rejects_non_dict(self):
        with self.assertRaises(ValueError):
            WorkflowRecord.from_dict([1, 2, 3])


class TestAtomicWrite(unittest.TestCase):
    def test_atomic_write_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "sub" / "state.json"
            atomic_write_json(target, {"a": 1})
            self.assertEqual(json.loads(target.read_text()), {"a": 1})
            # no temp files left
            leftovers = [p for p in target.parent.iterdir() if p.name != "state.json"]
            self.assertEqual(leftovers, [])

    def test_atomic_write_preserves_old_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "state.json"
            atomic_write_json(target, {"version": 1})
            # simulate failure: make target a directory so os.replace fails? Use bad payload instead.
            # Directly verify old file survives a failed replace by monkeypatching os.replace.
            import os
            real_replace = os.replace
            def boom(*a, **k):
                raise OSError("disk full")
            os.replace = boom
            try:
                with self.assertRaises(OSError):
                    atomic_write_json(target, {"version": 2})
            finally:
                os.replace = real_replace
            self.assertEqual(json.loads(target.read_text()), {"version": 1})
            leftovers = [p for p in target.parent.iterdir() if p.name != "state.json"]
            self.assertEqual(leftovers, [])


class TestWorkflowStore(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.store = WorkflowStore(self.root)

    def tearDown(self):
        self._tmp.cleanup()

    def test_save_load_roundtrip(self):
        record = WorkflowRecord(workflow_id="wf-store", version="1.0.0")
        record.transition(WorkflowState.CONFIG_LOADING, "t")
        path = self.store.save(record)
        self.assertTrue(path.is_file())
        self.assertIn("_workflows", str(path))
        loaded = self.store.load("wf-store")
        self.assertEqual(loaded.state, WorkflowState.CONFIG_LOADING)

    def test_list_ids(self):
        for wid in ("wf-b", "wf-a"):
            self.store.save(WorkflowRecord(workflow_id=wid, version="1.0.0"))
        self.assertEqual(self.store.list_ids(), ["wf-a", "wf-b"])

    def test_unsafe_workflow_id_rejected(self):
        for bad in ("../escape", "a/b", "a\\b", "", "with space"):
            with self.assertRaises(ValueError, msg=bad):
                self.store.path_for(bad)

    def test_load_missing_raises(self):
        with self.assertRaises(FileNotFoundError):
            self.store.load("wf-nope")

    def test_workflows_dir_under_root(self):
        self.assertTrue(str(self.store.workflows_dir).endswith("_workflows"))


class TestWorkflowLocking(unittest.TestCase):
    def test_duplicate_acquire_rejected(self):
        lock = acquire_workflow("wf-lock-test")
        try:
            with self.assertRaises(WorkflowBusyError):
                acquire_workflow("wf-lock-test")
        finally:
            release_workflow("wf-lock-test", lock)

    def test_lock_released_allows_rerun(self):
        lock = acquire_workflow("wf-lock-test2")
        release_workflow("wf-lock-test2", lock)
        lock2 = acquire_workflow("wf-lock-test2")
        release_workflow("wf-lock-test2", lock2)

    def test_independent_workflows_not_blocked(self):
        l1 = acquire_workflow("wf-one")
        l2 = acquire_workflow("wf-two")
        release_workflow("wf-one", l1)
        release_workflow("wf-two", l2)


if __name__ == "__main__":
    unittest.main()
