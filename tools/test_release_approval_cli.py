"""CLI tests for R3 commands — candidate/integrity/approve/status/plan."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_state import WorkflowState
from tools.cli_test_owner import owner_env
from tools.test_release_orchestrator import Fixture

CLI = PROJECT_ROOT / "tools" / "release_manager.py"


def run_cli(*args):
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True, text=True, timeout=180,
        cwd=str(PROJECT_ROOT), env=owner_env(),
        stdin=subprocess.DEVNULL)


class R3CLIFixture:
    def __init__(self, tmp: Path):
        self.fx = Fixture(tmp / "cli")
        self.record = self.fx.orchestrator().run(
            artifact_search_dirs=[self.fx.artifacts])
        assert self.record.state is WorkflowState.DRY_RUN_COMPLETED
        self.ws_root = self.fx.root          # contains _workflows/ + <version>/
        self.wid = self.record.workflow_id

    def base(self, *extra):
        return ("--workflow-id", self.wid, "--root", str(self.ws_root), *extra)


class TestR3Commands(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cf = R3CLIFixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def _digest(self):
        r = run_cli("candidate", *self.cf.base())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for line in r.stdout.splitlines():
            if line.startswith("Digest"):
                return line.split(":", 1)[1].strip()
        self.fail("no digest in candidate output")

    def test_candidate_command(self):
        r = run_cli("candidate", *self.cf.base())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("cand-", r.stdout)
        self.assertIn("Digest", r.stdout)

    def test_integrity_command_passes(self):
        r = run_cli("integrity", *self.cf.base())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Approval permitted: YES", r.stdout)

    def test_approve_wrong_digest_refused(self):
        digest = self._digest()
        r = run_cli("approve", *self.cf.base(),
                    "--approver", "marwa", "--confirm-digest", "0" * 64)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("REFUSED", r.stdout + r.stderr)

    def test_approve_flow_end_to_end(self):
        digest = self._digest()
        r = run_cli("approve", *self.cf.base(),
                    "--approver", "marwa", "--confirm-digest", digest,
                    "--note", "cli test approval")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("APPROVED", r.stdout)
        self.assertIn("LOCAL PLAN", r.stdout)
        self.assertIn("published", r.stdout.lower())

        # status now VALID
        r2 = run_cli("approval-status", *self.cf.base())
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("VALID", r2.stdout)

        # plan reaches APPROVED_FOR_FUTURE_REVIEW
        r3 = run_cli("publication-plan", *self.cf.base())
        self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
        self.assertIn("APPROVED_FOR_FUTURE_REVIEW", r3.stdout)
        self.assertIn("NO PUBLICATION HAS OCCURRED", r3.stdout)

    def test_integrity_blocks_after_artifact_change(self):
        digest = self._digest()
        # modify artifact -> gates must fail/stale
        zips = list(self.cf.fx.artifacts.glob("*.zip"))
        with zips[0].open("ab") as h:
            h.write(b"cli-tamper")
        r = run_cli("integrity", *self.cf.base())
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("Approval permitted: NO", r.stdout)

    def test_approval_status_invalidated(self):
        digest = self._digest()
        r = run_cli("approve", *self.cf.base(),
                    "--approver", "marwa", "--confirm-digest", digest)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # tamper -> approval invalidated
        zips = list(self.cf.fx.artifacts.glob("*.zip"))
        with zips[0].open("ab") as h:
            h.write(b"post-approval-change")
        r2 = run_cli("approval-status", *self.cf.base())
        self.assertEqual(r2.returncode, 2, r2.stdout + r2.stderr)
        self.assertIn("INVALIDATED", r2.stdout)
        self.assertIn("changed", r2.stdout.lower())

    def test_reject_flow(self):
        digest = self._digest()
        r = run_cli("reject", *self.cf.base(),
                    "--approver", "marwa", "--confirm-digest", digest,
                    "--note", "needs work")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r2 = run_cli("approval-status", *self.cf.base())
        self.assertEqual(r2.returncode, 2)
        self.assertIn("REJECTED", r2.stdout)

    def test_plan_blocked_without_approval_is_needs_approval(self):
        # gates pass but no approval -> NEEDS_APPROVAL exit 0
        r = run_cli("publication-plan", *self.cf.base())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("NEEDS_APPROVAL", r.stdout)

    def test_no_publish_commands_still(self):
        for cmd in ("publish", "upload", "deploy", "execute-plan"):
            r = run_cli(cmd, "--help")
            self.assertNotEqual(r.returncode, 0, f"{cmd} unexpectedly exists")

    def test_missing_workflow_id_errors(self):
        r = run_cli("candidate", "--workflow-id", "wf-nope", "--root",
                    str(self.cf.ws_root))
        self.assertEqual(r.returncode, 1)


if __name__ == "__main__":
    unittest.main()
