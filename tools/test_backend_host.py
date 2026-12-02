"""Unit tests for core.connected.backend_host — the local backend
supervisor. Network and subprocess are mocked; the real spawn path was
verified end-to-end separately (see docs/connected/
BACKEND_CONNECTIVITY_AUTH_FIX.md)."""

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


if __name__ == "__main__":
    unittest.main()
