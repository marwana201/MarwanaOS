"""Tests for core.release_candidate — deterministic immutable identity."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_candidate import (
    CANDIDATE_SCHEMA_VERSION,
    build_candidate,
    canonical_json_bytes,
    config_digest,
    digest_obj,
    diff_payloads,
)
from core.release_config import ReleaseConfig
from core.release_state import WorkflowState
from tools.test_release_orchestrator import Fixture, MIN_VERSION, VERSION


class CandidateFixture:
    """One completed dry-run workflow in a temp workspace."""

    def __init__(self, tmp: Path, name: str = "cand"):
        self.fx = Fixture(tmp / name)
        self.record = self.fx.orchestrator().run(
            artifact_search_dirs=[self.fx.artifacts])
        assert self.record.state is WorkflowState.DRY_RUN_COMPLETED
        self.ws = Path(self.fx.root) / VERSION
        self.config = self.fx.config


class TestDeterminism(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cf = CandidateFixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_completed_workflow_produces_candidate(self):
        cand = build_candidate(self.cf.record, config=self.cf.config,
                               workspace_path=self.cf.ws)
        self.assertTrue(cand.candidate_id.startswith("cand-"))
        self.assertEqual(len(cand.digest), 64)
        self.assertEqual(cand.schema_version, CANDIDATE_SCHEMA_VERSION)
        self.assertEqual(cand.workflow_id, self.cf.record.workflow_id)
        self.assertEqual(cand.version, VERSION)

    def test_identical_inputs_identical_digest(self):
        c1 = build_candidate(self.cf.record, config=self.cf.config,
                             workspace_path=self.cf.ws)
        c2 = build_candidate(self.cf.record, config=self.cf.config,
                             workspace_path=self.cf.ws)
        self.assertEqual(c1.digest, c2.digest)
        self.assertEqual(c1.candidate_id, c2.candidate_id)

    def test_canonicalization_stable_regardless_of_key_order(self):
        a = {"b": 1, "a": {"y": [3, 2], "x": "s"}}
        b = {"a": {"x": "s", "y": [3, 2]}, "b": 1}
        self.assertEqual(canonical_json_bytes(a), canonical_json_bytes(b))
        self.assertEqual(digest_obj(a), digest_obj(b))

    def test_incomplete_workflow_rejected(self):
        from core.release_state import WorkflowRecord
        rec = WorkflowRecord(workflow_id="wf-x", version="1.0.0")
        with self.assertRaises(ValueError):
            build_candidate(rec)


class TestSensitivity(unittest.TestCase):
    """Every relevant input change must change the digest."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cf = CandidateFixture(Path(self._tmp.name))
        self.base = build_candidate(self.cf.record, config=self.cf.config,
                                    workspace_path=self.cf.ws)

    def tearDown(self):
        self._tmp.cleanup()

    def _rebuild(self, **kwargs):
        import copy
        record = copy.deepcopy(self.cf.record)
        cfg = kwargs.pop("config", self.cf.config)
        ws = kwargs.pop("workspace_path", self.cf.ws)
        for key, value in kwargs.items():
            # allow record mutation hooks
            setattr(record, key, value)
        return build_candidate(record, config=cfg, workspace_path=ws)

    def test_zip_content_change_changes_digest(self):
        # modify the discovered zip -> fresh hash differs
        zips = list(self.cf.fx.artifacts.glob("*.zip"))
        self.assertTrue(zips)
        with zips[0].open("ab") as h:
            h.write(b"tampered")
        cand = self._rebuild()
        self.assertNotEqual(cand.digest, self.base.digest)

    def test_installer_change_changes_digest(self):
        inst = self.cf.fx.installer_path
        with inst.open("ab") as h:
            h.write(b"tampered")
        cand = self._rebuild()
        self.assertNotEqual(cand.digest, self.base.digest)

    def test_foreign_version_installer_is_excluded(self):
        # A stale installer left in the discovery dir must never bind into
        # the candidate — otherwise it would be published as a release asset.
        stale = self.cf.fx.artifacts / "MarwanaOS-Setup-0.9.9-win-x64.exe"
        stale.write_bytes(b"MZ" + b"\0" * 2048)
        import copy
        record = copy.deepcopy(self.cf.record)
        record.artifacts = list(record.artifacts) + [{
            "role": "installer", "name": stale.name, "path": str(stale),
            "size": stale.stat().st_size, "sha256": "", "architecture": "x64",
        }]
        cand = build_candidate(record, config=self.cf.config,
                               workspace_path=self.cf.ws)
        names = [i["filename"] for i in cand.payload.get("installers", [])]
        self.assertNotIn(stale.name, names)
        self.assertTrue(any("version mismatch" in w for w in record.warnings))

    def test_release_notes_change_changes_digest(self):
        notes = Path(self._tmp.name) / "alt-notes.md"
        notes.write_text("# Completely different notes\n", encoding="utf-8")
        alt_cfg = ReleaseConfig(
            version=VERSION, channel="beta", source_ref="main",
            source_commit="a" * 40,
            release_notes_path=str(notes),  # absolute -> used directly
            minimum_version=MIN_VERSION, architectures=("x64",),
            workspace_root=str(self.cf.fx.root))
        cand = self._rebuild(config=alt_cfg)
        self.assertNotEqual(cand.digest, self.base.digest)

    def test_architecture_change_changes_digest(self):
        alt_cfg = ReleaseConfig(
            version=VERSION, channel="beta", source_ref="main",
            source_commit="a" * 40, release_notes_path="RELEASE_NOTES.md",
            minimum_version=MIN_VERSION, architectures=("arm64",),
            workspace_root=str(self.cf.fx.root))
        cand = self._rebuild(config=alt_cfg)
        self.assertNotEqual(cand.digest, self.base.digest)

    def test_source_commit_change_changes_digest(self):
        import copy
        record = copy.deepcopy(self.cf.record)
        record.stages["source"].data["resolved_commit"] = "f" * 40
        cand = build_candidate(record, config=self.cf.config,
                               workspace_path=self.cf.ws)
        self.assertNotEqual(cand.digest, self.base.digest)

    def test_minimum_version_change_changes_digest(self):
        alt_cfg = ReleaseConfig(
            version=VERSION, channel="beta", source_ref="main",
            source_commit="a" * 40, release_notes_path="RELEASE_NOTES.md",
            minimum_version="0.5.0", architectures=("x64",),
            workspace_root=str(self.cf.fx.root))
        cand = self._rebuild(config=alt_cfg)
        self.assertNotEqual(cand.digest, self.base.digest)

    def test_manifest_change_changes_digest(self):
        mpath = self.cf.ws / "manifest" / "updater_manifest.candidate.json"
        data = json.loads(mpath.read_text())
        data["release_notes"] = "changed"
        mpath.write_text(json.dumps(data))
        cand = self._rebuild()
        self.assertNotEqual(cand.digest, self.base.digest)

    def test_validation_result_change_changes_digest(self):
        import copy
        record = copy.deepcopy(self.cf.record)
        reports = record.stages["validation"].data["reports"]
        first = next(iter(reports.values()))
        first["results"][0]["status"] = "FAIL"
        cand = build_candidate(record, config=self.cf.config,
                               workspace_path=self.cf.ws)
        self.assertNotEqual(cand.digest, self.base.digest)

    def test_preview_change_changes_digest(self):
        Path(self.cf.record.preview_path).write_text('{"tampered": true}')
        cand = self._rebuild()
        self.assertNotEqual(cand.digest, self.base.digest)

    def test_no_secrets_in_payload(self):
        text = json.dumps(self.base.payload).lower()
        for banned in ("token", "password", "secret", "private_key", "credential"):
            self.assertNotIn(banned, text)

    def test_diff_payloads_reports_changes(self):
        changes = diff_payloads({"a": 1, "b": {"c": 2}}, {"a": 1, "b": {"c": 3}})
        self.assertEqual(changes, ["b.c"])


class TestConfigDigest(unittest.TestCase):
    def test_semantic_fields_only(self):
        cfg = ReleaseConfig(version="1.0.0", workspace_root="C:/somewhere")
        d1 = config_digest(cfg)
        cfg2 = ReleaseConfig(version="1.0.0", workspace_root="D:/elsewhere")
        d2 = config_digest(cfg2)
        # workspace_root is machine-local -> excluded from semantic digest
        self.assertEqual(d1, d2)
        cfg3 = ReleaseConfig(version="1.0.1", workspace_root="C:/somewhere")
        self.assertNotEqual(d1, config_digest(cfg3))


if __name__ == "__main__":
    unittest.main()
