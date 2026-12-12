"""Unit tests for core.connected.backend_host — the local backend
supervisor. Network and subprocess are mocked; the real spawn path was
verified end-to-end separately (see docs/connected/
BACKEND_CONNECTIVITY_AUTH_FIX.md)."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core.connected import backend_host


class _Proc:
    def __init__(self, code=None):
        self._code = code
        self.returncode = code

    def poll(self):
        return self._code


class LocalTargetTests(unittest.TestCase):
    def test_localhost_http_accepted(self):
        with mock.patch.object(backend_host, "get_config") as gc:
            gc.return_value.base_url = "http://localhost:8000"
            self.assertEqual(backend_host._local_target(),
                             ("localhost", 8000))

    def test_127_accepted(self):
        with mock.patch.object(backend_host, "get_config") as gc:
            gc.return_value.base_url = "http://127.0.0.1:9000/"
            self.assertEqual(backend_host._local_target(),
                             ("127.0.0.1", 9000))

    def test_remote_rejected(self):
        for url in ("https://api.example.com",
                    "http://192.168.1.10:8000",
                    "http://example.com"):
            with mock.patch.object(backend_host, "get_config") as gc:
                gc.return_value.base_url = url
                self.assertIsNone(backend_host._local_target(), url)


class EnsureReadyTests(unittest.TestCase):
    def setUp(self):
        # Undo module state between tests.
        self._saved = (backend_host._proc, backend_host._last_state,
                       backend_host._last_error)
        backend_host._proc = None
        backend_host._set_state("unknown")
        # ensure_ready self-disables under pytest — force-enable.
        self._patches = [
            mock.patch.object(backend_host, "_in_test_runner",
                              return_value=False),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        backend_host._proc, backend_host._last_state, \
            backend_host._last_error = self._saved

    def test_disabled_under_pytest_by_default(self):
        # Without the forced patch, the guard returns "disabled".
        with mock.patch.object(backend_host, "_in_test_runner",
                               return_value=True):
            self.assertEqual(backend_host.ensure_ready(timeout=0.1),
                             "disabled")

    def test_online_short_circuits_no_spawn(self):
        with mock.patch.object(backend_host, "_local_target",
                               return_value=("localhost", 8000)), \
             mock.patch.object(backend_host, "_health_ok",
                               return_value=True), \
             mock.patch.object(backend_host, "_spawn") as spawn:
            self.assertEqual(backend_host.ensure_ready(timeout=1),
                             "online")
            spawn.assert_not_called()

    def test_remote_url_not_spawned(self):
        with mock.patch.object(backend_host, "_local_target",
                               return_value=None), \
             mock.patch.object(backend_host, "get_config") as gc, \
             mock.patch.object(backend_host, "_spawn") as spawn:
            gc.return_value.base_url = "https://api.example.com"
            self.assertEqual(backend_host.ensure_ready(timeout=1),
                             "remote")
            spawn.assert_not_called()

    def test_missing_backend_tree_unavailable(self):
        with mock.patch.object(backend_host, "_local_target",
                               return_value=("localhost", 8000)), \
             mock.patch.object(backend_host, "_health_ok",
                               return_value=False), \
             mock.patch.object(backend_host, "backend_dir",
                               return_value=None), \
             mock.patch.object(backend_host, "_spawn") as spawn:
            self.assertEqual(backend_host.ensure_ready(timeout=1),
                             "unavailable")
            spawn.assert_not_called()

    def test_spawn_once_then_health_goes_online(self):
        proc = _Proc(code=None)
        health = mock.Mock(side_effect=[False, False, True])

        def fake_spawn(port, directory):
            backend_host._proc = proc
            return proc

        with mock.patch.object(backend_host, "_local_target",
                               return_value=("localhost", 8000)), \
             mock.patch.object(backend_host, "_health_ok", health), \
             mock.patch.object(backend_host, "backend_dir",
                               return_value=Path(".")), \
             mock.patch.object(backend_host, "_spawn",
                               side_effect=fake_spawn) as spawn, \
             mock.patch.object(backend_host.time, "sleep",
                               lambda s: None):
            self.assertEqual(backend_host.ensure_ready(timeout=5),
                             "online")
            spawn.assert_called_once()

    def test_dead_process_reported_unavailable(self):
        proc = _Proc(code=1)
        backend_host._proc = proc
        with mock.patch.object(backend_host, "_local_target",
                               return_value=("localhost", 8000)), \
             mock.patch.object(backend_host, "_health_ok",
                               return_value=False), \
             mock.patch.object(backend_host, "backend_dir",
                               return_value=Path(".")), \
             mock.patch.object(backend_host, "_spawn") as spawn:
            self.assertEqual(backend_host.ensure_ready(timeout=1),
                             "unavailable")
            spawn.assert_not_called()
            self.assertIn("exited", backend_host.last_error())

    def test_starting_state_on_timeout(self):
        proc = _Proc(code=None)
        backend_host._proc = proc
        with mock.patch.object(backend_host, "_local_target",
                               return_value=("localhost", 8000)), \
             mock.patch.object(backend_host, "_health_ok",
                               return_value=False), \
             mock.patch.object(backend_host, "backend_dir",
                               return_value=Path(".")), \
             mock.patch.object(backend_host.time, "sleep",
                               lambda s: None):
            # deadline already passed -> immediate "starting"
            self.assertEqual(backend_host.ensure_ready(timeout=0),
                             "starting")


class InterpreterSelectionTests(unittest.TestCase):
    """_resolve_interpreter / _spawn interpreter handling."""

    def _candidates(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        venv_py = Path(td.name) / "python.exe"
        venv_py.write_text("", encoding="utf-8")
        return str(venv_py), sys.executable

    def test_prefers_venv_when_it_has_uvicorn(self):
        venv_py, sys_py = self._candidates()
        with mock.patch.object(backend_host, "_interpreter_candidates",
                               return_value=[venv_py, sys_py]), \
             mock.patch.object(backend_host, "_has_uvicorn",
                               side_effect=lambda e: e == venv_py):
            exe, checked = backend_host._resolve_interpreter()
        self.assertEqual(exe, venv_py)
        self.assertEqual(checked, [venv_py])

    def test_falls_back_to_sys_executable(self):
        venv_py, sys_py = self._candidates()
        with mock.patch.object(backend_host, "_interpreter_candidates",
                               return_value=[venv_py, sys_py]), \
             mock.patch.object(backend_host, "_has_uvicorn",
                               side_effect=lambda e: e == sys_py):
            exe, checked = backend_host._resolve_interpreter()
        self.assertEqual(exe, sys_py)
        self.assertEqual(checked, [venv_py, sys_py])

    def test_none_when_no_interpreter_has_uvicorn(self):
        venv_py, sys_py = self._candidates()
        with mock.patch.object(backend_host, "_interpreter_candidates",
                               return_value=[venv_py, sys_py]), \
             mock.patch.object(backend_host, "_has_uvicorn",
                               return_value=False):
            exe, checked = backend_host._resolve_interpreter()
        self.assertIsNone(exe)
        self.assertEqual(checked, [venv_py, sys_py])

    def test_spawn_raises_clear_error_without_interpreter(self):
        with mock.patch.object(backend_host, "_resolve_interpreter",
                               return_value=(None, ["a.py", "b.py"])), \
             mock.patch.object(backend_host.subprocess, "Popen") as popen:
            with self.assertRaises(RuntimeError) as ctx:
                backend_host._spawn(8000, Path("."))
        self.assertIn("uvicorn", str(ctx.exception))
        self.assertIn("a.py", str(ctx.exception))
        popen.assert_not_called()

    def test_spawn_uses_resolved_interpreter(self):
        proc = mock.Mock()
        with mock.patch.object(backend_host, "_resolve_interpreter",
                               return_value=("C:/venv/python.exe", [])), \
             mock.patch.object(backend_host.subprocess, "Popen",
                               return_value=proc) as popen, \
             mock.patch("builtins.open", mock.mock_open()):
            backend_host._spawn(8000, Path("."))
        args = popen.call_args[0][0]
        self.assertEqual(args[0], "C:/venv/python.exe")
        self.assertIn("uvicorn", args)


if __name__ == "__main__":
    unittest.main()
