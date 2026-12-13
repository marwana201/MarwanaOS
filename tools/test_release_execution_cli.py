"""CLI tests for R4 execution commands — preview/simulate/status/verify.
Simulation only; asserts no live path exists."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tools.test_release_approval_cli import R3CLIFixture, run_cli


class TestExecutionCLI(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cf = R3CLIFixture(Path(self._tmp.name))
        # approve + plan via CLI
        r = run_cli("candidate", *self.cf.base())
        digest = [l.split(":", 1)[1].strip() for l in r.stdout.splitlines()
                  if l.startswith("Digest")][0]
        r = run_cli("approve", *self.cf.base(), "--approver", "marwa",
                    "--confirm-digest", digest)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = run_cli("publication-plan", *self.cf.base())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.remote = str(Path(self._tmp.name) / "simremote")

    def tearDown(self):
        self._tmp.cleanup()

    def test_execution_preview(self):
        r = run_cli("execution-preview", *self.cf.base())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("SIMULATED", r.stdout)
        self.assertIn("NO GITHUB CHANGES", r.stdout)
        self.assertIn("preflight", r.stdout)

    def test_execution_preview_blocked_without_approval(self):
        # fresh fixture: plan but NO approval
        with tempfile.TemporaryDirectory() as t2:
            cf2 = R3CLIFixture(Path(t2))
            r0 = run_cli("publication-plan", *cf2.base())
            self.assertEqual(r0.returncode, 0, r0.stdout + r0.stderr)
            r = run_cli("execution-preview", *cf2.base())
            self.assertEqual(r.returncode, 2)

    def test_execution_simulate_completes(self):
        r = run_cli("execution-simulate", *self.cf.base(),
                    "--remote-dir", self.remote)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("COMPLETED", r.stdout)
        self.assertIn("SIMULATED — NO GITHUB CHANGES HAVE OCCURRED", r.stdout)
        self.assertIn("exec-", r.stdout)
        # extract execution id for status/verify
        exec_id = None
        for line in r.stdout.splitlines():
            if line.startswith("Execution"):
                exec_id = line.split(":", 1)[1].strip()
        self.assertTrue(exec_id)
        s = run_cli("execution-status", *self.cf.base(),
                    "--execution-id", exec_id)
        self.assertEqual(s.returncode, 0, s.stdout + s.stderr)
        self.assertIn("COMPLETED", s.stdout)
        v = run_cli("execution-verify", *self.cf.base(),
                    "--execution-id", exec_id, "--remote-dir", self.remote)
        self.assertEqual(v.returncode, 0, v.stdout + v.stderr)
        self.assertIn("COMPLETED", v.stdout)
        self.assertIn("Approval consumed: True", v.stdout)

    def test_no_live_option_exists(self):
        r = run_cli("execution-simulate", *self.cf.base(), "--live")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("unrecognized", r.stderr.lower() + r.stdout.lower())

    def test_simulate_blocked_when_approval_consumed(self):
        r1 = run_cli("execution-simulate", *self.cf.base(),
                     "--remote-dir", self.remote)
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        # second simulate: approval consumed → must refuse
        r2 = run_cli("execution-simulate", *self.cf.base(),
                     "--remote-dir", str(Path(self._tmp.name) / "r2"))
        self.assertEqual(r2.returncode, 2, r2.stdout + r2.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
