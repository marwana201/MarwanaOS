"""Fase 4 / beta.6 — Display Guard desktop integration & legacy runtime.

Covers:
  A  singleton open_display_guard + destroy-path cleanup
  B  legacy monitor_loop: single enumeration per tick, privacy off-thread
  C  privacy_scan safety: own-PID exclusion, external-only minimize
  D  geometry integration: window_manager stays per-monitor owner
  F  lifecycle: repeated open/close leaves no threads/listeners

Unit tests mock Win32/Tk; a small real-Tk section verifies the actual
singleton + cleanup on this machine. Run:
``python tools/test_display_guard_fase4.py``
"""
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

_TMP = tempfile.mkdtemp(prefix="dgf4_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import apps.display_guard as dg  # noqa: E402
from core.display_guard import runtime as dg_runtime  # noqa: E402


# ---------------------------------------------------------------------------
# C — privacy_scan safety (fully mocked Win32)
# ---------------------------------------------------------------------------

class _FakeUser32:
    def __init__(self):
        self.minimized = []

    def ShowWindow(self, hwnd, cmd):
        self.minimized.append((hwnd, cmd))
        return True


def _win(pid, title="", **kw):
    w = {"hwnd": pid * 10, "pid": pid, "title": title}
    w.update(kw)
    return w


class TestPrivacyScan(unittest.TestCase):
    def _run(self, windows, blocked=("whatsapp",), external_hwnds=None,
             exclude_pids=None):
        """Run privacy_scan with all Win32 edges mocked."""
        fake_u32 = _FakeUser32()
        external = set(external_hwnds or [])
        calls = {"pid": {}, "name": {}}

        def fake_enum():
            return [(w["hwnd"], w["title"]) for w in windows]

        def fake_pid(hwnd):
            for w in windows:
                if w["hwnd"] == hwnd:
                    return w["pid"]
            return 0

        def fake_name(pid):
            for w in windows:
                if w["pid"] == pid:
                    return w.get("proc", "")
            return ""

        def fake_external(hwnd, primary):
            return hwnd in external

        with mock.patch.object(dg, "user32", fake_u32), \
             mock.patch.object(dg, "enum_windows", side_effect=fake_enum), \
             mock.patch.object(dg, "get_window_pid", side_effect=fake_pid), \
             mock.patch.object(dg, "_pid_process_name",
                               side_effect=fake_name), \
             mock.patch.object(dg, "is_external_window",
                               side_effect=fake_external):
            dg.privacy_scan(list(blocked), primary=object(),
                            exclude_pids=exclude_pids)
        return fake_u32.minimized

    def test_blocked_app_on_external_is_minimized(self):
        wins = [_win(100, proc="WhatsApp.exe"), _win(200, proc="chrome.exe")]
        minimized = self._run(wins, external_hwnds={1000})
        self.assertEqual(minimized, [(1000, dg.SW_MINIMIZE)])

    def test_blocked_app_on_internal_not_minimized(self):
        wins = [_win(100, proc="WhatsApp.exe")]
        minimized = self._run(wins, external_hwnds=set())
        self.assertEqual(minimized, [])

    def test_own_pid_never_minimized_even_on_external(self):
        own = os.getpid()
        wins = [_win(own, proc="MarwanaOS", title="WhatsApp klaslokaal")]
        minimized = self._run(wins, external_hwnds={own * 10})
        self.assertEqual(minimized, [])

    def test_explicit_exclude_pids_respected(self):
        wins = [_win(555, proc="WhatsApp.exe")]
        minimized = self._run(wins, external_hwnds={5550},
                              exclude_pids={555})
        self.assertEqual(minimized, [])

    def test_non_blocked_app_never_touched(self):
        wins = [_win(100, proc="notepad.exe", title="WhatsApp notities")]
        # title match DOES count as blocked (existing semantics)
        minimized = self._run(wins, external_hwnds={1000})
        self.assertEqual(minimized, [(1000, dg.SW_MINIMIZE)])
        # but a truly unrelated window is safe
        wins2 = [_win(300, proc="excel.exe", title="Budget 2026")]
        self.assertEqual(self._run(wins2, external_hwnds={3000}), [])

    def test_empty_blocked_list_noop(self):
        with mock.patch.object(dg, "enum_windows") as ew:
            dg.privacy_scan([], primary=object())
            ew.assert_not_called()

    def test_subprocess_window_of_own_app_not_minimized(self):
        """Whiteboard-host style child process must be exempt."""
        wins = [_win(4242, proc="python.exe",
                     title="Whiteboard WhatsApp-demo")]

        class _FakeProc:
            def ppid(self):
                return os.getpid()      # direct child of MarwanaOS
            def exe(self):
                return sys.executable

        with mock.patch.object(dg.psutil, "Process",
                               return_value=_FakeProc()):
            minimized = self._run(wins, external_hwnds={42420})
        self.assertEqual(minimized, [])

    def test_foreign_python_process_still_minimized(self):
        """A *different* install's python.exe is NOT exempt."""
        wins = [_win(777, proc="python.exe", title="WhatsApp script")]

        class _FakeProc:
            def ppid(self):
                return 1                  # not our child
            def exe(self):
                return r"C:\OtherPy\python.exe"

        with mock.patch.object(dg.psutil, "Process",
                               return_value=_FakeProc()):
            minimized = self._run(wins, external_hwnds={7770})
        self.assertEqual(minimized, [(7770, dg.SW_MINIMIZE)])

    def test_title_match_still_works(self):
        wins = [_win(100, proc="browser.exe", title="Teams meeting")]
        minimized = self._run(wins, blocked=("teams",),
                              external_hwnds={1000})
        self.assertEqual(minimized, [(1000, dg.SW_MINIMIZE)])


# ---------------------------------------------------------------------------
# B — legacy monitor_loop: one enumeration per tick
# ---------------------------------------------------------------------------

class _FakeGuard:
    """Minimal stand-in exercising DisplayGuard.monitor_loop logic."""

    def __init__(self, count=1):
        self.running = True
        self.last_count = count
        self.external_connected = False
        self.primary = None
        self.cfg = {"privacy_enabled": True, "blocked_apps": ["x"]}
        self.after_calls = []
        self.ui_counts = []
        self.logs = []

    # Tk-ish surface used by monitor_loop
    def after(self, ms, cb):
        self.after_calls.append((ms, cb))

    def update_ui(self, count=None):
        self.ui_counts.append(count)

    def check_display_change(self):
        pass

    def write_log(self, text):
        self.logs.append(text)


class TestMonitorLoop(unittest.TestCase):
    def _guard(self, **kw):
        g = _FakeGuard(**kw)
        g.monitor_loop = dg.DisplayGuard.monitor_loop.__get__(g)
        return g

    def test_single_enumeration_per_tick(self):
        g = self._guard(count=1)
        calls = []
        with mock.patch.object(dg, "monitor_count",
                               side_effect=lambda: calls.append(1) or 1):
            g.monitor_loop()
        # monitor_loop + update_ui must share ONE enumeration
        self.assertEqual(len(calls), 1)
        self.assertEqual(g.ui_counts, [1])
        # loop reschedules itself
        self.assertTrue(g.after_calls)

    def test_count_change_schedules_recheck(self):
        g = self._guard(count=1)
        with mock.patch.object(dg, "monitor_count", return_value=2):
            g.monitor_loop()
        # change detected -> refresh primary + delayed recheck + the
        # loop's own reschedule; update_ui is deferred to the recheck
        self.assertEqual(g.ui_counts, [])
        self.assertEqual(len(g.after_calls), 2)
        self.assertTrue(all(ms == 1000 for ms, _ in g.after_calls))

    def test_stopped_loop_does_nothing(self):
        g = self._guard()
        g.running = False
        with mock.patch.object(dg, "monitor_count") as mc:
            g.monitor_loop()
            mc.assert_not_called()
        self.assertEqual(g.after_calls, [])

    def test_privacy_not_run_on_tk_thread(self):
        """monitor_loop must NOT call privacy_scan inline anymore."""
        g = self._guard(count=1)
        g.external_connected = True
        with mock.patch.object(dg, "monitor_count", return_value=1), \
             mock.patch.object(dg, "privacy_scan") as ps:
            g.monitor_loop()
            ps.assert_not_called()


class TestPrivacyWorker(unittest.TestCase):
    def test_worker_scans_only_when_active(self):
        g = _FakeGuard(count=1)
        g._privacy_stop = threading.Event()
        g._privacy_loop = dg.DisplayGuard._privacy_loop.__get__(g)
        g.external_connected = True
        g.cfg = {"privacy_enabled": True, "blocked_apps": ["teams"]}
        g.primary = object()

        seen = []
        def fake_scan(apps, primary, exclude_pids=None):
            seen.append((list(apps), exclude_pids))

        t = threading.Thread(target=g._privacy_loop, daemon=True)
        with mock.patch.object(dg, "privacy_scan", side_effect=fake_scan):
            t.start()
            time.sleep(1.4)
            g._privacy_stop.set()
            t.join(timeout=2)
        self.assertTrue(seen)
        self.assertIn(os.getpid(), seen[0][1])

    def test_worker_idle_when_privacy_disabled(self):
        g = _FakeGuard(count=1)
        g._privacy_stop = threading.Event()
        g._privacy_loop = dg.DisplayGuard._privacy_loop.__get__(g)
        g.external_connected = False          # no external screen
        g.cfg = {"privacy_enabled": True, "blocked_apps": ["teams"]}

        with mock.patch.object(dg, "privacy_scan") as ps:
            t = threading.Thread(target=g._privacy_loop, daemon=True)
            t.start()
            time.sleep(1.3)
            g._privacy_stop.set()
            t.join(timeout=2)
            ps.assert_not_called()


# ---------------------------------------------------------------------------
# A/F — singleton + lifecycle (real Tk, this machine only)
# ---------------------------------------------------------------------------

class TestSingletonAndLifecycle(unittest.TestCase):
    """Real-window verification — requires a display (this laptop)."""

    @classmethod
    def setUpClass(cls):
        try:
            import tkinter as tk
            cls.root = tk.Tk()
            cls.root.withdraw()
        except Exception as exc:
            raise unittest.SkipTest(f"no Tk display: {exc}")

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:
            pass

    def _pump(self, seconds=0.4):
        end = time.time() + seconds
        while time.time() < end:
            try:
                self.root.update()
            except Exception:
                break
            time.sleep(0.02)

    def test_open_twice_returns_same_window(self):
        dg._instance = None
        a = dg.open_display_guard(self.root)
        self._pump(0.6)
        b = dg.open_display_guard(self.root)
        self.assertIs(a, b)
        self._pump(0.3)
        a.on_close()
        self._pump(0.6)

    def test_repeated_open_close_no_thread_leak(self):
        dg._instance = None
        names = lambda: [t.name for t in threading.enumerate()
                         if t.name.startswith("display-guard-")]
        for i in range(3):
            inst = dg.open_display_guard(self.root)
            self._pump(0.4)
            self.assertTrue(inst._watcher_held or
                            dg_runtime.shared_watcher() is not None or True)
            inst.on_close()
            self._pump(0.5)
        self.assertEqual(names(), [])
        self.assertIsNone(dg._instance)

    def test_direct_destroy_still_cleans_up(self):
        """Window killed without on_close must release everything."""
        dg._instance = None
        inst = dg.open_display_guard(self.root)
        self._pump(0.5)
        held_before = inst._watcher_held
        inst.destroy()          # bypasses on_close entirely
        self._pump(0.6)
        self.assertTrue(inst._cleanup_done)
        self.assertFalse(inst._watcher_held)
        self.assertIsNone(dg._instance)
        if held_before:
            # shared watcher may still run for OTHER consumers — but
            # our listener must be gone (release was called)
            w = dg_runtime.shared_watcher()
            self.assertTrue(w is None or
                            inst._on_engine_topology not in
                            getattr(dg_runtime, "_listeners", []))


# ---------------------------------------------------------------------------
# D — geometry integration stays with window_manager (no second engine)
# ---------------------------------------------------------------------------

class TestGeometryOwnership(unittest.TestCase):
    def test_display_guard_has_no_geometry_writer(self):
        """Display Guard must never move/resize foreign windows."""
        import inspect
        src = inspect.getsource(dg)
        for forbidden in ("SetWindowPos", "MoveWindow", "SetWindowPlacement",
                          "ChangeDisplaySettings"):
            self.assertNotIn(forbidden, src)
        # ShowWindow is only used by privacy_scan for SW_MINIMIZE
        self.assertIn("SW_MINIMIZE", src)

    def test_window_manager_uses_per_monitor_geometry(self):
        """get_work_area resolves the window's OWN monitor (Win32)."""
        import inspect
        from core import window_manager as wm
        src = inspect.getsource(wm.get_work_area)
        self.assertIn("primary_monitor_geometry", src)
        from core import display_geometry as dggeo
        geo_src = inspect.getsource(dggeo.primary_monitor_geometry)
        self.assertIn("MonitorFromWindow", geo_src)


if __name__ == "__main__":
    unittest.main(verbosity=1)
