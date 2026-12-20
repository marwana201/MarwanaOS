"""Tests for core.release_record — schema, validation, immutability, store."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core import app_status
from core.release_record import (
    APPROVAL_GRANTED,
    BUILD_SUCCEEDED,
    DISTRIBUTION_GITHUB,
    DISTRIBUTION_STORE,
    TEST_PASSED,
    ArtifactMetadata,
    RecordFinalizedError,
    ReleaseRecord,
    ReleaseRecordError,
    ReleaseRecordStore,
    canonical_inventory_digest,
)


def _valid_record(**overrides):
    base = dict(
        release_id="rel-2026-001",
        version="1.0.0",
        channel="stable",
        distribution=DISTRIBUTION_STORE,
        target_architecture="x64",
        app_inventory=tuple(sorted(app_status.STABLE_APPS)),
        canonical_inventory_digest=canonical_inventory_digest(app_status.STABLE_APPS),
        build_status=BUILD_SUCCEEDED,
        test_status=TEST_PASSED,
        artifacts=(ArtifactMetadata(filename="MarwanaOS-1.0.0.msix",
                                    sha256="a" * 64, role="msix"),),
    )
    base.update(overrides)
    return ReleaseRecord(**base)


class TestValidation(unittest.TestCase):
    def test_valid_record_has_no_problems(self):
        self.assertEqual(_valid_record().validate(), [])

    def test_missing_version_rejected(self):
        problems = _valid_record(version="").validate()
        self.assertTrue(any("version" in p for p in problems))

    def test_invalid_channel_rejected(self):
        problems = _valid_record(channel="nightly").validate()
        self.assertTrue(any("channel" in p for p in problems))

    def test_invalid_distribution_rejected(self):
        problems = _valid_record(distribution="ftp").validate()
        self.assertTrue(any("distribution" in p for p in problems))

    def test_secret_like_field_rejected(self):
        record = _valid_record(integrity={"signing_private_key": "abc"})
        problems = record.validate()
        self.assertTrue(any("secret" in p for p in problems))

    def test_duplicate_artifact_names_rejected(self):
        record = _valid_record(artifacts=(
            ArtifactMetadata(filename="a.msix"),
            ArtifactMetadata(filename="a.msix"),
        ))
        problems = record.validate()
        self.assertTrue(any("duplicate" in p for p in problems))


class TestImmutability(unittest.TestCase):
    def test_finalize_seals_evidence(self):
        record = _valid_record()
        record.finalize()
        self.assertTrue(record.finalized)
        self.assertTrue(record.verify_evidence())

    def test_evidence_field_mutation_rejected_after_finalize(self):
        record = _valid_record()
        record.finalize()
        with self.assertRaises(RecordFinalizedError):
            record.version = "9.9.9"
        with self.assertRaises(RecordFinalizedError):
            record.app_inventory = ()
        with self.assertRaises(RecordFinalizedError):
            record.gate_results = {"X": "PASS"}

    def test_lifecycle_fields_still_mutable_after_finalize(self):
        record = _valid_record()
        record.finalize()
        record.set_build_status("running")
        record.set_approval_state(APPROVAL_GRANTED)
        self.assertEqual(record.build_status, "running")
        self.assertEqual(record.approval_state, APPROVAL_GRANTED)
        self.assertTrue(record.verify_evidence())

    def test_record_gate_result_rejected_after_finalize(self):
        record = _valid_record()
        record.finalize()
        with self.assertRaises(RecordFinalizedError):
            record.record_gate_result("G", "PASS")

    def test_verify_evidence_detects_tampering(self):
        record = _valid_record()
        record.finalize()
        # Bypass guard via object.__setattr__ to simulate tampering.
        object.__setattr__(record, "version", "0.0.1")
        self.assertFalse(record.verify_evidence())


class TestSerialization(unittest.TestCase):
    def test_round_trip(self):
        record = _valid_record()
        record.record_gate_result("INVENTORY", "PASS")
        record.finalize()
        clone = ReleaseRecord.from_dict(json.loads(json.dumps(record.to_dict())))
        self.assertEqual(clone.release_id, record.release_id)
        self.assertEqual(clone.evidence_digest, record.evidence_digest)
        self.assertTrue(clone.verify_evidence())
        self.assertTrue(clone.finalized)

    def test_unsupported_schema_rejected(self):
        data = _valid_record().to_dict()
        data["schema_version"] = 999
        with self.assertRaises(ReleaseRecordError):
            ReleaseRecord.from_dict(data)

    def test_non_dict_rejected(self):
        with self.assertRaises(ReleaseRecordError):
            ReleaseRecord.from_dict(["not", "a", "dict"])


class TestStore(unittest.TestCase):
    def test_save_load_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ReleaseRecordStore(tmp)
            record = _valid_record()
            store.save(record)
            self.assertTrue(store.exists(record.release_id))
            loaded = store.load(record.release_id)
            self.assertEqual(loaded.version, "1.0.0")
            self.assertEqual(store.list_ids(), [record.release_id])

    def test_unsafe_release_id_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ReleaseRecordStore(tmp)
            with self.assertRaises(ReleaseRecordError):
                store.path_for("../escape")


if __name__ == "__main__":
    unittest.main()
