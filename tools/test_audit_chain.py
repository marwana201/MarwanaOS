"""Tests for core/audit_chain.py — hash-chained rotating owner audit log."""

from pathlib import Path
import json
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import audit_chain


class TestAuditChain(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.audit_file = self.temp_dir / "owner_audit.json"

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _entries(self):
        return list(audit_chain.iter_entries(self.audit_file))

    def _chain_dir(self):
        return self.temp_dir / "audit_chain"

    # --------------------------------------------------------------
    def test_append_builds_valid_chain(self):
        for i in range(3):
            ok = audit_chain.append_event(
                self.audit_file, action=f"TEST_{i}", details=f"detail {i}",
                success=True)
            self.assertTrue(ok)

        report = audit_chain.validate_chain(self.audit_file)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(report.entries, 3)
        self.assertEqual(report.first_seq, 1)
        self.assertEqual(report.last_seq, 3)

        entries = self._entries()
        self.assertEqual([e["seq"] for e in entries], [1, 2, 3])
        # prev_hash linkage
        self.assertEqual(entries[0]["prev_hash"], audit_chain.GENESIS_HASH)
        self.assertEqual(entries[1]["prev_hash"], entries[0]["hash"])
        self.assertEqual(entries[2]["prev_hash"], entries[1]["hash"])
        # hash recomputation
        for e in entries:
            self.assertEqual(e["hash"], audit_chain._entry_hash(e))

    def test_detects_modified_entry(self):
        audit_chain.append_event(self.audit_file, "A", "original")
        audit_chain.append_event(self.audit_file, "B", "keep")

        # Tamper: rewrite first line's details in place
        chain_file = next(self._chain_dir().glob("owner_audit_*.jsonl"))
        lines = chain_file.read_text(encoding="utf-8").splitlines()
        obj = json.loads(lines[0])
        obj["details"] = "forged details"
        lines[0] = json.dumps(obj, ensure_ascii=False)
        chain_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        report = audit_chain.validate_chain(self.audit_file)
        self.assertFalse(report.ok)
        self.assertTrue(any("Hash mismatch" in e for e in report.errors))

    def test_detects_deleted_entry(self):
        for i in range(4):
            audit_chain.append_event(self.audit_file, f"E{i}")

        chain_file = next(self._chain_dir().glob("owner_audit_*.jsonl"))
        lines = chain_file.read_text(encoding="utf-8").splitlines()
        # delete seq 2 (index 1)
        del lines[1]
        chain_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        report = audit_chain.validate_chain(self.audit_file)
        self.assertFalse(report.ok)
        self.assertTrue(any("Sequence break" in e or "prev_hash mismatch" in e
                            for e in report.errors))

    def test_detects_reordered_entries(self):
        for i in range(3):
            audit_chain.append_event(self.audit_file, f"E{i}")

        chain_file = next(self._chain_dir().glob("owner_audit_*.jsonl"))
        lines = chain_file.read_text(encoding="utf-8").splitlines()
        lines[0], lines[1] = lines[1], lines[0]
        chain_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        report = audit_chain.validate_chain(self.audit_file)
        self.assertFalse(report.ok)

    def test_monthly_rotation_continues_chain(self):
        audit_chain.append_event(self.audit_file, "FIRST")
        orig = audit_chain._month_filename
        try:
            audit_chain._month_filename = lambda now=None: "owner_audit_2099-01.jsonl"
            audit_chain.append_event(self.audit_file, "SECOND")
        finally:
            audit_chain._month_filename = orig

        report = audit_chain.validate_chain(self.audit_file)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(report.entries, 2)
        self.assertEqual(len(report.files), 2)
        entries = self._entries()
        self.assertEqual(entries[1]["prev_hash"], entries[0]["hash"])

    def test_recovers_when_state_file_missing(self):
        audit_chain.append_event(self.audit_file, "A")
        audit_chain.append_event(self.audit_file, "B")
        (self._chain_dir() / "state.json").unlink()

        ok = audit_chain.append_event(self.audit_file, "C")
        self.assertTrue(ok)
        report = audit_chain.validate_chain(self.audit_file)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(report.last_seq, 3)

    def test_corrupt_line_reported(self):
        audit_chain.append_event(self.audit_file, "A")
        chain_file = next(self._chain_dir().glob("owner_audit_*.jsonl"))
        with open(chain_file, "a", encoding="utf-8") as fh:
            fh.write("{not json\n")

        report = audit_chain.validate_chain(self.audit_file)
        self.assertFalse(report.ok)
        self.assertTrue(any("Unparseable" in e for e in report.errors))

    def test_empty_chain_valid(self):
        report = audit_chain.validate_chain(self.audit_file)
        self.assertTrue(report.ok)
        self.assertEqual(report.entries, 0)

    def test_sanitizes_secret_like_details(self):
        audit_chain.append_event(
            self.audit_file, "LOGIN",
            details="token=supersecretvalue123 password=hunter2")
        entry = self._entries()[0]
        self.assertNotIn("supersecretvalue123", entry["details"])
        self.assertNotIn("hunter2", entry["details"])
        self.assertIn("***", entry["details"])

    def test_get_status_never_raises(self):
        status = audit_chain.get_status(self.audit_file)
        self.assertIn("ok", status)
        status2 = audit_chain.get_status(self.temp_dir / "nonexistent" / "x.json")
        self.assertIn("ok", status2)

    # ---------------- Phase A.2 hardening ----------------

    def test_malformed_state_types_recover_and_continue(self):
        """F2: parseable state.json with wrong field types must not
        silently disable future audit entries."""
        audit_chain.append_event(self.audit_file, "A")
        audit_chain.append_event(self.audit_file, "B")

        state_file = self._chain_dir() / "state.json"
        state_file.write_text(
            json.dumps({"last_seq": "not-a-number", "last_hash": 12345,
                        "current_file": ["bad"]}),
            encoding="utf-8")

        ok = audit_chain.append_event(self.audit_file, "C")
        self.assertTrue(ok, "append must recover from malformed state")

        report = audit_chain.validate_chain(self.audit_file)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(report.entries, 3)
        self.assertEqual(report.last_seq, 3)

    def test_state_with_bad_seq_type_recovers_from_files(self):
        """F2: recovery must rebuild head from real chain files, preserving
        existing history — never restarting at seq 1 over valid entries."""
        for i in range(3):
            audit_chain.append_event(self.audit_file, f"E{i}")

        state_file = self._chain_dir() / "state.json"
        state_file.write_text(
            json.dumps({"last_seq": "abc", "last_hash": None}),
            encoding="utf-8")

        audit_chain.append_event(self.audit_file, "AFTER")
        entries = self._entries()
        self.assertEqual(len(entries), 4)
        self.assertEqual(entries[3]["seq"], 4)
        self.assertEqual(entries[3]["prev_hash"], entries[2]["hash"])
        report = audit_chain.validate_chain(self.audit_file)
        self.assertTrue(report.ok, report.errors)

    def test_unexpected_underscore_field_detected(self):
        """F3: a stored line carrying an extra '_evil' field must be
        flagged — underscore keys are no longer blanket-exempt."""
        audit_chain.append_event(self.audit_file, "A")
        chain_file = next(self._chain_dir().glob("owner_audit_*.jsonl"))
        lines = chain_file.read_text(encoding="utf-8").splitlines()
        obj = json.loads(lines[0])
        obj["_evil_injected"] = "payload"
        lines[0] = json.dumps(obj, ensure_ascii=False)
        chain_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        report = audit_chain.validate_chain(self.audit_file)
        self.assertFalse(report.ok)
        self.assertTrue(any("Unexpected internal field" in e
                            for e in report.errors))

    def test_underscore_field_breaks_hash_too(self):
        """F3: '_'-prefixed stored fields are inside the hash payload, so
        injection is also caught as a hash mismatch."""
        audit_chain.append_event(self.audit_file, "A")
        entry = self._entries()[0]
        tampered = dict(entry)
        tampered["_sneaky"] = "x"
        self.assertNotEqual(
            audit_chain._entry_hash(tampered), entry["hash"])

    def test_internal_file_key_still_hash_exempt(self):
        """F3: the legitimate read-time '_file' key must not affect hashes
        (existing valid entries remain valid)."""
        audit_chain.append_event(self.audit_file, "A")
        entry = self._entries()[0]
        self.assertIn("_file", entry)
        self.assertEqual(audit_chain._entry_hash(entry), entry["hash"])


class TestAuditChainWithOwnerAuth(unittest.TestCase):
    """Verify owner_auth._record_audit feeds both v1 and v2 logs."""

    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        import core.owner_auth as auth_mod
        self.auth_mod = auth_mod
        self.orig = {
            "data": auth_mod.OWNER_DATA_FILE,
            "lock": auth_mod.OWNER_LOCK_FILE,
            "tok": auth_mod.PROVISIONING_TOKEN_FILE,
            "audit": auth_mod.AUDIT_LOG_FILE,
        }
        auth_mod.OWNER_DATA_FILE = self.temp_dir / "owner.json"
        auth_mod.OWNER_LOCK_FILE = self.temp_dir / "owner_lock.json"
        auth_mod.PROVISIONING_TOKEN_FILE = self.temp_dir / "provisioning.token"
        auth_mod.AUDIT_LOG_FILE = self.temp_dir / "owner_audit.json"
        auth_mod.owner_auth_service._active_sessions.clear()
        auth_mod.owner_auth_service._failed_attempts = 0
        auth_mod.owner_auth_service._lockout_until = None

    def tearDown(self):
        m = self.auth_mod
        m.OWNER_DATA_FILE = self.orig["data"]
        m.OWNER_LOCK_FILE = self.orig["lock"]
        m.PROVISIONING_TOKEN_FILE = self.orig["tok"]
        m.AUDIT_LOG_FILE = self.orig["audit"]
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_v1_and_v2_both_written(self):
        svc = self.auth_mod.owner_auth_service
        tok = svc.generate_provisioning_token()
        ok, _ = svc.provision_owner("marwana", "MasterSecret123#", provisioning_token=tok)
        self.assertTrue(ok)

        # v1 file: legacy JSON list still works
        v1 = json.loads(self.temp_dir.joinpath("owner_audit.json").read_text())
        self.assertIsInstance(v1, list)
        self.assertTrue(any(e.get("action") == "OWNER_PROVISIONED" for e in v1))

        # v2 chain: valid hash chain under temp dir
        report = audit_chain.validate_chain(self.temp_dir / "owner_audit.json")
        self.assertTrue(report.ok, report.errors)
        self.assertGreaterEqual(report.entries, 1)

        # v1 reader unchanged
        sess, _ = svc.authenticate("marwana", "MasterSecret123#")
        self.assertIsNotNone(sess)
        log = svc.get_audit_log(sess.token)
        self.assertIsNotNone(log)
        self.assertTrue(any(e.get("action") == "AUTH_SUCCESS" for e in log))


if __name__ == "__main__":
    unittest.main()
