"""WP-REL-04B — run_tests.py gerichte spawn-retry tests.

Mockt subprocess.run zodat exact de geteste retry-logica draait;
de echte Windows-shim-fout isd via de marker-strings uit de
originele run_tests-log ("Unable to create process ... Only part of a
ReadProcessMemory or WriteProcessMemory request was completed.").
"""
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_tests  # noqa: E402

SPAWN_ERR = (
    'Unable to create process using \'"python.exe" -c "..."\': '
    "Only part of a ReadProcessMemory or WriteProcessMemory request "
    "was completed.\n"
)


def _result(rc, stderr=""):
    return subprocess.CompletedProcess(args=[], returncode=rc,
                                       stdout="", stderr=stderr)


class SpawnFailureDetectionTests(unittest.TestCase):
    def test_exact_spawn_error_detected(self):
        self.assertTrue(run_tests._is_transient_spawn_failure(101, SPAWN_ERR))

    def test_partial_markers_rejected(self):
        self.assertFalse(run_tests._is_transient_spawn_failure(
            101, "Unable to create process using 'x'"))
        self.assertFalse(run_tests._is_transient_spawn_failure(
            101, "Only part of a ReadProcessMemory request"))

    def test_zero_exit_never_retried(self):
        self.assertFalse(run_tests._is_transient_spawn_failure(0, SPAWN_ERR))

    def test_assertion_failure_not_matched(self):
        self.assertFalse(run_tests._is_transient_spawn_failure(
            1, "FAIL: test_x\nAssertionError: boom\n"))

    def test_other_process_error_not_matched(self):
        # bv. spawn failed / ShellExecute / file-not-found faults
        self.assertFalse(run_tests._is_transient_spawn_failure(
            1, "OSError: spawn failed\n"))
        self.assertFalse(run_tests._is_transient_spawn_failure(
            2, "The system cannot find the file specified\n"))


class RunOneRetryTests(unittest.TestCase):
    def setUp(self):
        self.test = Path("tools/test_dummy.py")
        self.env = {}
        self.sleeps = []
        self.replayed = []

    def _run(self, side_effects):
        with mock.patch.object(run_tests.subprocess, "run",
                               side_effect=side_effects) as mrun, \
             mock.patch.object(run_tests.time, "sleep",
                               lambda s: self.sleeps.append(s)), \
             mock.patch.object(run_tests, "_replay_stderr",
                               lambda t: self.replayed.append(t)):
            rc, elapsed, attempts = run_tests._run_one(self.test, self.env)
        return rc, elapsed, attempts, mrun

    def test_success_first_attempt_no_retry(self):
        rc, _, attempts, mrun = self._run([_result(0, "OK\n")])
        self.assertEqual(rc, 0)
        self.assertEqual(attempts, 1)
        self.assertEqual(mrun.call_count, 1)
        self.assertEqual(self.sleeps, [])

    def test_spawn_failure_then_success(self):
        rc, _, attempts, mrun = self._run(
            [_result(101, SPAWN_ERR), _result(0, "OK\n")])
        self.assertEqual(rc, 0)
        self.assertEqual(attempts, 2)
        self.assertEqual(mrun.call_count, 2)
        self.assertEqual(self.sleeps, [run_tests.SPAWN_RETRY_DELAY])
        # alleen de laatste poging wordt afgespeeld
        self.assertEqual(self.replayed, ["OK\n"])

    def test_retry_exhaustion_keeps_original_error(self):
        rc, _, attempts, mrun = self._run(
            [_result(101, SPAWN_ERR)] * run_tests.MAX_SPAWN_ATTEMPTS)
        self.assertEqual(rc, 101)
        self.assertEqual(attempts, run_tests.MAX_SPAWN_ATTEMPTS)
        self.assertEqual(mrun.call_count, run_tests.MAX_SPAWN_ATTEMPTS)
        # foutinformatie van de laatste poging blijft bewaard
        self.assertEqual(self.replayed, [SPAWN_ERR])

    def test_assertion_failure_not_retried(self):
        rc, _, attempts, mrun = self._run(
            [_result(1, "FAIL: test_x\nAssertionError\n")])
        self.assertEqual(rc, 1)
        self.assertEqual(attempts, 1)
        self.assertEqual(mrun.call_count, 1)
        self.assertEqual(self.sleeps, [])

    def test_other_nonzero_not_retried(self):
        rc, _, attempts, _ = self._run([_result(1, "boom\n")])
        self.assertEqual(rc, 1)
        self.assertEqual(attempts, 1)

    def test_timeout_not_retried(self):
        exc = subprocess.TimeoutExpired(cmd="x", timeout=1,
                                        stderr="partial\n")
        with mock.patch.object(run_tests.subprocess, "run",
                               side_effect=exc) as mrun, \
             mock.patch.object(run_tests, "_replay_stderr",
                               lambda t: self.replayed.append(t)):
            rc, _, attempts = run_tests._run_one(self.test, self.env)
        self.assertIsNone(rc)
        self.assertEqual(attempts, 1)
        self.assertEqual(mrun.call_count, 1)
        self.assertEqual(self.replayed, ["partial\n"])

    def test_stderr_captured_but_stdout_live(self):
        # stderr=PIPE (detectie), stdout=inherit (live logs)
        with mock.patch.object(run_tests.subprocess, "run",
                               return_value=_result(0)) as mrun:
            run_tests._run_one(self.test, self.env)
        kwargs = mrun.call_args.kwargs
        self.assertIs(kwargs.get("stderr"), subprocess.PIPE)
        self.assertIsNone(kwargs.get("stdout"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
