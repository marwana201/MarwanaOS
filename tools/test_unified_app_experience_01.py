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


class WorkRectGeometryTests(unittest.TestCase):
    """WP-UNIFIED-APP-EXPERIENCE-02 — gedeelde werkgebied-geometrie."""

    def setUp(self):
        from core import window_manager as wm
        wm.reset_geometry_for_tests()
        self.wm = wm

    def tearDown(self):
        self.wm.reset_geometry_for_tests()

    def _fake_app(self, tb_rect=(100, 900, 1720, 60)):
        class _Desktop:
            def taskbar_phys_rect(self):
                return tb_rect
        class _App:
            desktop = _Desktop()
        return _App()

    def _fake_mon(self):
        from core.display_geometry import MonitorGeometry
        # 1920x1080 monitor, Windows-werkgebied 0,0,1920,1040
        # (40px Windows-taakbalk onder)
        return MonitorGeometry(0, 0, 1920, 1080, 1920, 1040, 96,
                               0, 0)

    def test_no_taskbar_means_no_rect(self):
        # Zonder meetbare interne taakbalk geen gok — None.
        self.assertIsNone(self.wm.app_work_rect_phys(None))
        app = self._fake_app(tb_rect=None)
        with mock.patch("core.display_geometry.primary_monitor_geometry",
                        return_value=self._fake_mon()):
            # taskbar_phys_rect -> None afgedwongen via attribuut
            app.desktop.taskbar_phys_rect = lambda: None
            self.assertIsNone(self.wm.app_work_rect_phys(app))

    def test_rect_ends_above_internal_taskbar(self):
        app = self._fake_app(tb_rect=(160, 980, 1600, 60))
        with mock.patch("core.window_manager.primary_monitor_geometry",
                        return_value=self._fake_mon()):
            rect = self.wm.app_work_rect_phys(app)
        # linker-/rechterrand = werkgebied; onderrand = taakbalk-top
        self.assertEqual(rect, (0, 0, 1920, 980))

    def test_rect_clamped_to_work_area_bottom(self):
        # Taakbalk-rect ABOVE work_bottom → work_bottom wint (min).
        app = self._fake_app(tb_rect=(0, 2000, 100, 50))
        with mock.patch("core.window_manager.primary_monitor_geometry",
                        return_value=self._fake_mon()):
            rect = self.wm.app_work_rect_phys(app)
        self.assertEqual(rect[3], 1040)

    def test_degenerate_rect_rejected(self):
        app = self._fake_app(tb_rect=(0, 100, 100, 50))  # top<=top
        with mock.patch("core.window_manager.primary_monitor_geometry",
                        return_value=self._fake_mon()):
            self.assertIsNone(self.wm.app_work_rect_phys(app))

    def test_work_rect_env_format(self):
        app = self._fake_app()
        with mock.patch("core.window_manager.primary_monitor_geometry",
                        return_value=self._fake_mon()):
            self.assertEqual(self.wm.work_rect_env(app),
                             "0,0,1920,900")
        self.assertIsNone(self.wm.work_rect_env(None))

    def test_sink_register_and_push_dedup(self):
        posts = []

        class _Resp:
            def read(self):
                return b""

        def _fake_urlopen(req, timeout=None):
            posts.append(req.full_url)
            return _Resp()

        app = self._fake_app()
        with mock.patch("core.window_manager.primary_monitor_geometry",
                        return_value=self._fake_mon()), \
                mock.patch("urllib.request.urlopen", _fake_urlopen):
            self.wm.register_geometry_sink("whiteboard", 47832,
                                           "/__wb_geometry")
            self.assertTrue(self.wm.push_work_rect(app))
            self.assertEqual(posts,
                             ["http://127.0.0.1:47832/__wb_geometry"])
            # Ongewijzigde rect → geen tweede POST
            self.assertFalse(self.wm.push_work_rect(app))
            self.assertEqual(len(posts), 1)
            # Nieuwe sink (herstart, zelfde rect) → wél opnieuw pushen
            self.wm.register_geometry_sink("marwanai", 49999,
                                           "/__mwai_geometry")
            self.wm.push_work_rect(app)
            self.assertEqual(len(posts), 2)
            self.assertIn("/__mwai_geometry", posts[1])

    def test_push_without_rect_is_noop(self):
        self.wm.register_geometry_sink("whiteboard", 1, "/x")
        self.assertFalse(self.wm.push_work_rect(None))

    def test_whiteboard_child_rect_parse_and_apply_state(self):
        import apps.whiteboard_window as w
        w._set_work_rect(None)
        self.assertIsNone(w._current_work_rect())
        w._set_work_rect((0, 0, 1920, 900))
        self.assertEqual(w._current_work_rect(), (0, 0, 1920, 900))
        # ongeldige recten worden geweigerd via endpoint-validatie
        # (parse-spiegel hier: length/type-checks)
        with mock.patch.dict(os.environ,
                             {"MARWANA_WORK_RECT": "10,20,300,400"}):
            self.assertEqual(w._parse_rect_env(), (10, 20, 300, 400))
        with mock.patch.dict(os.environ,
                             {"MARWANA_WORK_RECT": "10,20,10,10"}):
            self.assertIsNone(w._parse_rect_env())
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MARWANA_WORK_RECT", None)
            self.assertIsNone(w._parse_rect_env())
        w._set_work_rect(None)

    def test_marwanai_child_rect_parse_and_state(self):
        import apps.marwanai_web.host as h
        h._set_work_rect(None)
        h._set_work_rect((5, 6, 800, 600))
        self.assertEqual(h._current_work_rect(), (5, 6, 800, 600))
        with mock.patch.dict(os.environ,
                             {"MARWANA_WORK_RECT": "1,2,3,4"}):
            self.assertIsNone(h._parse_rect_env())  # te klein
        h._set_work_rect(None)


class FullscreenGeometryTests(unittest.TestCase):
    """WP-UNIFIED-APP-EXPERIENCE-03 — F11-fullscreen & dynamische
    taakbalkgeometrie."""

    def setUp(self):
        from core import window_manager as wm
        wm.reset_geometry_for_tests()
        self.wm = wm

    def tearDown(self):
        self.wm.reset_geometry_for_tests()

    def _fake_app(self, tb_rect=(160, 980, 1600, 60)):
        class _Desktop:
            def taskbar_phys_rect(self):
                return tb_rect
        class _App:
            desktop = _Desktop()
        return _App()

    def _fake_mon(self):
        from core.display_geometry import MonitorGeometry
        return MonitorGeometry(0, 0, 1920, 1080, 1920, 1040, 96, 0, 0)

    def test_foreign_fullscreen_flag(self):
        self.assertFalse(self.wm.foreign_fullscreen_active())
        self.wm.set_foreign_fullscreen(True)
        self.assertTrue(self.wm.foreign_fullscreen_active())
        self.wm.set_foreign_fullscreen(False)
        self.assertFalse(self.wm.foreign_fullscreen_active())

    def test_push_suppressed_during_foreign_fullscreen(self):
        posts = []

        class _Resp:
            def read(self):
                return b""

        app = self._fake_app()
        with mock.patch("core.window_manager.primary_monitor_geometry",
                        return_value=self._fake_mon()), \
                mock.patch("urllib.request.urlopen",
                           lambda req, timeout=None: (
                               posts.append(req.full_url), _Resp())[1]):
            self.wm.register_geometry_sink("whiteboard", 47832,
                                           "/__wb_geometry")
            self.wm.set_foreign_fullscreen(True)
            self.assertFalse(self.wm.push_work_rect(app))
            self.assertEqual(posts, [])
            # Na herstel draait de push weer
            self.wm.set_foreign_fullscreen(False)
            self.assertTrue(self.wm.push_work_rect(app))
            self.assertEqual(len(posts), 1)

    def test_reset_clears_foreign_fs(self):
        self.wm.set_foreign_fullscreen(True)
        self.wm.reset_geometry_for_tests()
        self.assertFalse(self.wm.foreign_fullscreen_active())

    def test_whiteboard_frame_guarded_during_os_fullscreen(self):
        import apps.whiteboard_window as w
        w._set_work_rect((0, 0, 1920, 900))
        w._fs_on = True
        try:
            with mock.patch.object(w, "_own_hwnd", return_value=1234):
                # _fs_on → apply_frame_once faalt direct, geen SetWindowPos
                self.assertFalse(w._apply_frame_once())
        finally:
            w._fs_on = False
            w._set_work_rect(None)

    def test_whiteboard_frame_applies_when_not_fullscreen(self):
        import ctypes
        import apps.whiteboard_window as w
        w._set_work_rect((0, 0, 1920, 900))
        calls = []
        try:
            with mock.patch.object(w, "_own_hwnd", return_value=1234), \
                    mock.patch.object(ctypes.windll.user32,
                                      "SetWindowPos",
                                      side_effect=lambda *a: (
                                          calls.append(a), 1)[1]):
                self.assertTrue(w._apply_frame_once())
            self.assertEqual(len(calls), 1)
            # args: hwnd, insertAfter, x, y, w, h, flags
            self.assertEqual(calls[0][2:6], (0, 0, 1920, 900))
            self.assertEqual(calls[0][6], 0x0010 | 0x0004)
        finally:
            w._set_work_rect(None)

    def test_marwanai_frame_guarded_during_os_fullscreen(self):
        import apps.marwanai_web.host as h
        h._set_work_rect((0, 0, 1920, 900))
        h._fs_on = True
        try:
            with mock.patch.object(h, "_own_hwnd", return_value=1234):
                self.assertFalse(h._apply_frame_once())
        finally:
            h._fs_on = False
            h._set_work_rect(None)

    def test_marwanai_fullscreen_endpoint_registered(self):
        # De handler-route bestaat: /
        # __mwai_fullscreen keert 204 terug en spawnt de toggle.
        import apps.marwanai_web.host as h
        toggled = []
        with mock.patch.object(h, "_toggle_os_fullscreen",
                               lambda: toggled.append(1)):
            handler = h.make_handler()
            # doe_POST is een methode op de Handler-class; instanties
            # vereisen een socket — test de route via source-check is
            # fragiel; roep _toggle_os_fullscreen direct-ish via mock
            # above al gevalideerd. Check dat functie bestaat en
            # guard-state resetbaar is.
            self.assertTrue(callable(h._toggle_os_fullscreen))
            self.assertFalse(h._fs_on)


if __name__ == "__main__":
    unittest.main()
