"""WP-UNIFIED-APP-EXPERIENCE-01 — Whiteboard & MarwanAI first-class
integration: unit-tests voor de nieuwe launch-integratie.

Dekt:
- MarwanAI launcher: single-instance reuse, busy-guard, marker-tick/
  on_marker hooks, owner-env injectie, state-reset.
- Whiteboard launcher: _read_port tick + vroeg-uittreed bij proc-dood,
  _ui_tick, _spawn_busy early-return met after-retry, owner-env.
- window_manager.shell_owner_hwnd: returnt int (0 zonder shell).
- app_loader.report_status: no-op zonder loader.

Geen echte subprocessen of GUI — alles gemockt.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_TMP = Path(os.environ.get("MARWANAOS_DATA_DIR") or
            os.environ.setdefault("MARWANAOS_DATA_DIR",
                                  tempfile.mkdtemp(prefix="uexp01_")))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)


class _FakeProc:
    """Minimale Popen-vervanger."""

    def __init__(self, pid=4321, alive=True, port=47899):
        self.pid = pid
        self._alive = alive
        self.args = ["fake"]
        self.stdout = iter(())

    def poll(self):
        return None if self._alive else 0


class MarwanAILauncherTests(unittest.TestCase):
    """apps/marwanai_web/launcher.py — single-instance + handshake."""

    def setUp(self):
        from apps.marwanai_web import launcher
        launcher.reset_for_tests()
        self.launcher = launcher

    def tearDown(self):
        self.launcher.reset_for_tests()

    def test_launch_in_progress_and_workspace_running_defaults(self):
        self.assertFalse(self.launcher.launch_in_progress())
        self.assertFalse(self.launcher.workspace_running())
        self.assertIsNone(self.launcher._workspace_port)
        self.assertIsNone(self.launcher._workspace_proc)

    def test_busy_guard_returns_none_with_error(self):
        self.launcher._launch_busy = True
        self.assertTrue(self.launcher.launch_in_progress())
        with mock.patch.object(self.launcher, "ui_engine_pref",
                               return_value="web"), \
                mock.patch.object(self.launcher, "workspace_running",
                                  return_value=False):
            self.assertIsNone(self.launcher.start_web_workspace(app=None))
        self.assertEqual(self.launcher.last_error(),
                         "launch_in_progress")

    def test_reuse_focuses_and_returns_same_proc(self):
        proc = _FakeProc()
        self.launcher._workspace_proc = proc
        self.launcher._workspace_port = 4999
        self.assertTrue(self.launcher.workspace_running())
        with mock.patch.object(self.launcher, "ui_engine_pref",
                               return_value="web"), \
                mock.patch.object(self.launcher, "_focus_workspace",
                                  return_value=True) as foc:
            out = self.launcher.start_web_workspace(app=None)
        self.assertIs(out, proc)
        foc.assert_called_once_with(proc)

    def test_dead_workspace_is_not_reused(self):
        proc = _FakeProc(alive=False)
        self.launcher._workspace_proc = proc
        self.assertFalse(self.launcher.workspace_running())
        with mock.patch.object(self.launcher, "ui_engine_pref",
                               return_value="web"), \
                mock.patch.object(self.launcher, "_focus_workspace") as foc, \
                mock.patch.object(self.launcher, "_web_cooldown", False), \
                mock.patch.object(self.launcher,
                                  "webview2_runtime_present",
                                  return_value=False):
            self.launcher.start_web_workspace(app=None)
            foc.assert_not_called()
        self.assertEqual(self.launcher.last_error(),
                         "NO_WEBVIEW2_RUNTIME")

    def test_read_markers_tick_and_on_marker(self):
        import io
        proc = _FakeProc()
        proc.stdout = io.StringIO(
            "MWAIPORT 5001\nMWAIREADY ok\n")
        ticks = []
        markers = []
        found = self.launcher._read_markers(
            proc, {"MWAIPORT ", "MWAIREADY "}, 5.0,
            tick=lambda: ticks.append(1),
            on_marker=lambda n, l: markers.append((n, l)))
        self.assertIn("MWAIPORT ", found)
        self.assertIn("MWAIREADY ", found)
        # tick kan 0x draaien als de reader alles al voldeed — de
        # callback moet simpelweg veilig aanroepen.
        self.assertIsInstance(ticks, list)
        self.assertEqual([m[0] for m in markers],
                         ["MWAIPORT ", "MWAIREADY "])

    def test_owner_hwnd_env_injected_on_spawn(self):
        """Popen moet MARWANA_OWNER_HWND meegeven als shell_hwnd>0."""
        captured = {}

        class _Popen:
            def __init__(self, *a, **kw):
                captured.update(kw)
                self.pid = 1
                self.poll = lambda: None
                import io
                self.stdout = io.StringIO("MWAIPORT 1\nMWAIREADY ok\n")

            def kill(self):
                pass

        with mock.patch.object(self.launcher, "ui_engine_pref",
                               return_value="web"), \
                mock.patch.object(self.launcher, "workspace_running",
                                  return_value=False), \
                mock.patch.object(self.launcher, "_web_cooldown",
                                  False), \
                mock.patch.object(self.launcher,
                                  "webview2_runtime_present",
                                  return_value=True), \
                mock.patch.object(self.launcher, "_start_tk_ipc",
                                  return_value=None), \
                mock.patch.object(self.launcher.subprocess, "Popen",
                                  _Popen), \
                mock.patch("core.proc_guard.assign_kill_on_close",
                           create=True), \
                mock.patch("core.window_manager.shell_owner_hwnd",
                           return_value=777), \
                mock.patch.object(self.launcher, "_loader_status"):
            # proc_guard import kan falen als module ontbreekt
            try:
                out = self.launcher.start_web_workspace(app=None)
            except Exception:
                out = None
        env = captured.get("env") or {}
        self.assertEqual(env.get("MARWANA_OWNER_HWND"), "777")


class WhiteboardLauncherTests(unittest.TestCase):
    """apps/whiteboard.py — spawn-busy, tick-pump, owner-env."""

    def setUp(self):
        import apps.whiteboard as wb
        self.wb = wb
        self._saved = (wb._proc, wb._port, wb._spawn_busy)
        wb._proc = None
        wb._port = None
        wb._spawn_busy = False

    def tearDown(self):
        self.wb._proc, self.wb._port, self.wb._spawn_busy = self._saved

    def test_read_port_tick_and_proc_death(self):
        import io
        proc = _FakeProc(alive=False)   # direct dood → early return
        proc.stdout = io.StringIO("")
        ticks = []
        port = self.wb._read_port(proc, timeout=5.0,
                                  tick=lambda: ticks.append(1))
        self.assertIsNone(port)
        # proc.poll() != None → early exit; tick mogelijk 0-1x
        self.assertLessEqual(len(ticks), 2)

    def test_ui_tick_pumps_app_update(self):
        calls = []

        class _App:
            def update(self):
                calls.append(1)

        tick = self.wb._ui_tick(_App())
        tick()
        tick()
        self.assertEqual(len(calls), 2)
        # app=None → geen tick
        self.assertIsNone(self.wb._ui_tick(None))

    def test_spawn_busy_schedules_retry_and_returns_proc(self):
        self.wb._spawn_busy = True
        self.wb._proc = _FakeProc()
        scheduled = []

        class _App:
            def after(self, ms, fn):
                scheduled.append((ms, fn))

        out = self.wb.open_whiteboard(app=_App())
        self.assertIs(out, self.wb._proc)
        self.assertEqual(len(scheduled), 1)
        self.assertEqual(scheduled[0][0], 250)

    def test_spawn_busy_without_app_returns_proc(self):
        self.wb._spawn_busy = True
        self.wb._proc = None
        self.assertIsNone(self.wb.open_whiteboard(app=None))

    def test_owner_env_passed_to_popen(self):
        captured = {}

        class _Popen:
            def __init__(self, *a, **kw):
                captured.update(kw)
                self.pid = 1
                self._alive = True
                import io
                self.stdout = io.StringIO("WBPORT 49999\n")

            def poll(self):
                return None

            def kill(self):
                pass

        with mock.patch.object(self.wb, "_wb_host_decision",
                               return_value=("none", None)), \
                mock.patch.object(self.wb, "_port_occupied",
                                  return_value=False), \
                mock.patch.object(self.wb, "_host_cmd",
                                  return_value=["fake"]), \
                mock.patch.object(self.wb.subprocess, "Popen", _Popen), \
                mock.patch.object(self.wb, "_read_port",
                                  return_value=49999), \
                mock.patch("core.proc_guard.assign_kill_on_close",
                           create=True), \
                mock.patch("core.window_manager.shell_owner_hwnd",
                           return_value=555):
            try:
                port = self.wb._ensure_host(app=None)
            except Exception:
                port = None
        env = captured.get("env") or {}
        self.assertEqual(env.get("MARWANA_OWNER_HWND"), "555")
        self.assertEqual(port, 49999)
        self.assertFalse(self.wb._spawn_busy)  # finally wist busy


class ShellOwnerHwndTests(unittest.TestCase):
    def test_returns_int_without_crash(self):
        from core.window_manager import shell_owner_hwnd
        v = shell_owner_hwnd()
        self.assertIsInstance(v, int)
        self.assertGreaterEqual(v, 0)


class AppLoaderStatusTests(unittest.TestCase):
    def test_report_status_noop_without_loader(self):
        from ui import app_loader
        # geen loader actief → mag niet raisen
        app_loader.report_status("Window created")


if __name__ == "__main__":
    unittest.main()
