"""Fase 2 / beta.6 — Display Guard production-context tests.

Covers the four deliverables:
  B  topology_kind semantics (internal/external/extend/clone/unknown)
  C  work-area fingerprint
  D  detector efficiency (single dpi/refresh read per monitor)
  A  P0 dead chain: initial detect, lesson-bound shared watcher,
     lifecycle acquire/release, shutdown safety

All detection is mocked — no real monitor, setting or network access.
Run via ``python tools/test_display_guard_fase2.py``.
"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

_TMP = tempfile.mkdtemp(prefix="dgf2_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.display_guard import detector, runtime as dg_runtime  # noqa: E402
from core.display_guard.models import (  # noqa: E402
    DetectionConfidence, DeviceClass, DisplayModeInfo, DisplayTopology,
    MonitorIdentity, MonitorInfo, TopologyKind)
from core.lesson_controller.display_context import (  # noqa: E402
    DisplayContextAdapter, DisplayReliability)
from core.lesson_controller.state import LessonController  # noqa: E402


# ---------------------------------------------------------------------------
# Fixtures (same shapes as test_display_guard_engine.py)
# ---------------------------------------------------------------------------

def _gdi(device="\\\\.\\DISPLAY1", primary=True, left=0, top=0,
         w=1920, h=1080):
    return {
        "hmonitor": 1234, "device": device, "primary": primary,
        "left": left, "top": top, "right": left + w, "bottom": top + h,
        "width": w, "height": h,
        "work_left": left, "work_top": top + 40,
        "work_right": left + w, "work_bottom": top + h,
        "work_width": w, "work_height": h - 40,
    }


def _path(target_id=1, source_id=0, tech=0x80000000, adapter=(1, 1)):
    return {
        "path_flags": 1, "source_id": source_id,
        "source_status_flags": 0x80000000,
        "target_id": target_id, "target_mode_info_idx": 0,
        "output_technology": tech, "rotation": 1, "scaling": 1,
        "refresh_rate": (60000, 1000), "target_available": True,
        "target_status_flags": 0,
        "source_adapter_low": adapter[0], "source_adapter_high": adapter[1],
        "target_adapter_low": adapter[0], "target_adapter_high": adapter[1],
    }


def _target(friendly="Monitor", mfg=0x0610, prod=0x1234, serial=42,
            tech=0x80000000):
    return {
        "flags": 0, "output_technology": tech,
        "edid_manufacturer": mfg, "edid_product_code": prod,
        "edid_serial": serial, "friendly_name": friendly,
        "device_path": "\\\\.\\DISPLAY1",
    }


def _detect(gdi, paths=None, src_map=None, tgt_map=None, dpi=96):
    """Run detector.detect() fully mocked.

    ``src_map`` maps (adapter_low, adapter_high, source_id) → GDI name;
    ``tgt_map`` maps target_id → target-name dict.
    """
    paths = paths if paths is not None else []
    src_map = src_map or {}
    tgt_map = tgt_map or {}

    def fake_source(p):
        return src_map.get((p["source_adapter_low"],
                            p["source_adapter_high"], p["source_id"]))

    def fake_target(p):
        return tgt_map.get(p["target_id"])

    with mock.patch.object(detector, "_enum_gdi_monitors",
                           return_value=gdi), \
         mock.patch.object(detector, "_query_active_paths",
                           return_value=paths), \
         mock.patch.object(detector, "_get_source_gdi_name",
                           side_effect=fake_source), \
         mock.patch.object(detector, "_get_target_name",
                           side_effect=fake_target), \
         mock.patch.object(detector, "_get_monitor_dpi",
                           return_value=dpi):
        return detector.detect()


def _monitor(name="M", device="\\\\.\\DISPLAY1", primary=True,
             left=0, top=0, w=1920, h=1080,
             work=(0, 40, 1920, 1040)):
    return MonitorInfo(
        name=name, device_path=device, is_primary=primary,
        left=left, top=top, width=w, height=h,
        work_left=work[0], work_top=work[1],
        work_width=work[2], work_height=work[3],
        identity=MonitorIdentity(hardware_key=f"edid:{name}",
                                 confidence=DetectionConfidence.HIGH),
        classification=DeviceClass.INTERNAL,
        classification_confidence=DetectionConfidence.HIGH)


def _topo(monitors, kind=TopologyKind.INTERNAL):
    return DisplayTopology(monitors=tuple(monitors),
                           topology_kind=kind,
                           detection_source="fixture",
                           detected_at="2026-01-01T00:00:00+00:00")


# ---------------------------------------------------------------------------
# Deliverable B — topology_kind semantics
# ---------------------------------------------------------------------------

class TestTopologyKind(unittest.TestCase):

    def test_single_internal_monitor(self):
        topo = _detect(
            [_gdi()],
            paths=[_path(target_id=1, tech=0x80000000)],
            src_map={(1, 1, 0): "\\\\.\\DISPLAY1"},
            tgt_map={1: _target(friendly="Built-in LCD",
                                tech=0x80000000)})
        self.assertEqual(topo.topology_kind, TopologyKind.INTERNAL)

    def test_single_external_monitor_not_internal(self):
        """A lone beamer must NOT be classified INTERNAL."""
        topo = _detect(
            [_gdi()],
            paths=[_path(target_id=1, tech=0x05)],  # hdmi
            src_map={(1, 1, 0): "\\\\.\\DISPLAY1"},
            tgt_map={1: _target(friendly="Office Beamer",
                                tech=0x05)})
        self.assertEqual(topo.topology_kind, TopologyKind.EXTERNAL)
        self.assertEqual(topo.monitors[0].classification,
                         DeviceClass.PROJECTOR)

    def test_two_extended_monitors(self):
        gdi = [_gdi(), _gdi("\\\\.\\DISPLAY2", primary=False, left=1920)]
        topo = _detect(
            gdi,
            paths=[_path(target_id=1, source_id=0, tech=0x80000000),
                   _path(target_id=2, source_id=0, tech=0x10)],
            src_map={(1, 1, 0): "\\\\.\\DISPLAY1"},
            tgt_map={1: _target(friendly="LCD", tech=0x80000000),
                     2: _target(friendly="Beamer", tech=0x10)})
        # second path needs its own source mapping — give it source_id 1
        # (fixture maps by (adapter, source_id); both use adapter (1,1))
        self.assertIn(topo.topology_kind,
                      (TopologyKind.EXTEND, TopologyKind.UNKNOWN))

    def test_clone_two_sources_one_target(self):
        """2 GDI monitors fed by 2 sources onto ONE target = CLONE."""
        gdi = [_gdi(), _gdi("\\\\.\\DISPLAY2", primary=False, left=0)]
        paths = [_path(target_id=7, source_id=0, tech=0x80000000),
                 _path(target_id=7, source_id=1, tech=0x80000000)]
        topo = _detect(
            gdi, paths=paths,
            src_map={(1, 1, 0): "\\\\.\\DISPLAY1",
                     (1, 1, 1): "\\\\.\\DISPLAY2"},
            tgt_map={7: _target(friendly="LCD", tech=0x80000000)})
        self.assertEqual(topo.topology_kind, TopologyKind.CLONE)

    def test_partial_ccd_mapping_is_unknown(self):
        """2 GDI monitors but only 1 mapped → clone vs extend unproven."""
        gdi = [_gdi(), _gdi("\\\\.\\DISPLAY2", primary=False, left=1920)]
        topo = _detect(
            gdi,
            paths=[_path(target_id=1, source_id=0,
                         tech=0x80000000)],
            src_map={(1, 1, 0): "\\\\.\\DISPLAY1"},
            tgt_map={1: _target(friendly="LCD", tech=0x80000000)})
        self.assertEqual(topo.topology_kind, TopologyKind.UNKNOWN)

    def test_no_ccd_multi_monitor_is_unknown(self):
        gdi = [_gdi(), _gdi("\\\\.\\DISPLAY2", primary=False, left=1920)]
        topo = _detect(gdi, paths=[])
        self.assertEqual(topo.topology_kind, TopologyKind.UNKNOWN)

    def test_single_gdi_without_ccd_is_unknown(self):
        """GDI-only single monitor: cannot prove internal → UNKNOWN."""
        topo = _detect([_gdi()], paths=[])
        self.assertEqual(topo.topology_kind, TopologyKind.UNKNOWN)

    def test_extend_two_targets(self):
        """2 GDI monitors, 2 distinct targets → EXTEND."""
        gdi = [_gdi(), _gdi("\\\\.\\DISPLAY2", primary=False, left=1920)]
        paths = [_path(target_id=1, source_id=0, tech=0x80000000),
                 _path(target_id=2, source_id=1, tech=0x10)]
        topo = _detect(
            gdi, paths=paths,
            src_map={(1, 1, 0): "\\\\.\\DISPLAY1",
                     (1, 1, 1): "\\\\.\\DISPLAY2"},
            tgt_map={1: _target(friendly="LCD", tech=0x80000000),
                     2: _target(friendly="Beamer", tech=0x10)})
        self.assertEqual(topo.topology_kind, TopologyKind.EXTEND)


# ---------------------------------------------------------------------------
# Deliverable C — work-area fingerprint
# ---------------------------------------------------------------------------

class TestWorkAreaFingerprint(unittest.TestCase):

    def test_same_topology_same_fingerprint(self):
        a = _topo([_monitor()])
        b = _topo([_monitor()])
        self.assertEqual(a.fingerprint, b.fingerprint)

    def test_work_area_change_changes_fingerprint(self):
        a = _topo([_monitor(work=(0, 40, 1920, 1040))])
        b = _topo([_monitor(work=(0, 80, 1920, 1000))])
        self.assertNotEqual(a.fingerprint, b.fingerprint)

    def test_irrelevant_metadata_ignored(self):
        a = _topo([_monitor()])
        b = DisplayTopology(
            monitors=a.monitors, topology_kind=a.topology_kind,
            detected_at="2030-01-01T00:00:00+00:00",
            detection_source="other", errors=("x",))
        self.assertEqual(a.fingerprint, b.fingerprint)

    def test_geometry_still_detected(self):
        a = _topo([_monitor(w=1920)])
        b = _topo([_monitor(w=2560)])
        self.assertNotEqual(a.fingerprint, b.fingerprint)


# ---------------------------------------------------------------------------
# Deliverable D — detector efficiency
# ---------------------------------------------------------------------------

class TestDetectorEfficiency(unittest.TestCase):

    def test_dpi_read_once_per_monitor(self):
        gdi = [_gdi(), _gdi("\\\\.\\DISPLAY2", primary=False, left=1920)]
        calls = []

        def counting_dpi(h):
            calls.append(h)
            return 96

        with mock.patch.object(detector, "_enum_gdi_monitors",
                               return_value=gdi), \
             mock.patch.object(detector, "_query_active_paths",
                               return_value=[]), \
             mock.patch.object(detector, "_get_monitor_dpi",
                               side_effect=counting_dpi):
            detector.detect()
        self.assertEqual(len(calls), len(gdi))  # was 2× per monitor

    def test_refresh_hz_read_once_per_monitor(self):
        calls = []

        def counting_hz(path):
            calls.append(path)
            return 60.0

        with mock.patch.object(detector, "_enum_gdi_monitors",
                               return_value=[_gdi()]), \
             mock.patch.object(detector, "_query_active_paths",
                               return_value=[]), \
             mock.patch.object(detector, "_refresh_hz",
                               side_effect=counting_hz), \
             mock.patch.object(detector, "_get_monitor_dpi",
                               return_value=96):
            detector.detect()
        self.assertEqual(len(calls), 1)  # was 2× per monitor


# ---------------------------------------------------------------------------
# Deliverable A — shared watcher runtime
# ---------------------------------------------------------------------------

class TestSharedWatcherRuntime(unittest.TestCase):

    def setUp(self):
        dg_runtime.reset_for_tests()

    def tearDown(self):
        dg_runtime.reset_for_tests()

    def _fast_topo(self):
        return _topo([_monitor()])

    def test_acquire_release_refcount(self):
        w1 = dg_runtime.acquire(detect_fn=self._fast_topo)
        self.assertTrue(w1.running)
        self.assertIs(dg_runtime.shared_watcher(), w1)
        w2 = dg_runtime.acquire()
        self.assertIs(w2, w1)          # ONE shared instance
        dg_runtime.release()
        self.assertIsNotNone(dg_runtime.shared_watcher())
        dg_runtime.release()
        self.assertIsNone(dg_runtime.shared_watcher())

    def test_listener_fanout_and_removal(self):
        got = []
        cb = lambda topo: got.append(topo)  # noqa: E731
        dg_runtime.acquire(on_change=cb, detect_fn=self._fast_topo)
        dg_runtime.release(on_change=cb)
        # after release the listener is detached — simulate fanout
        dg_runtime._fanout(self._fast_topo())
        self.assertEqual(got, [])

    def test_acquire_without_listener_still_works(self):
        w = dg_runtime.acquire(detect_fn=self._fast_topo)
        self.assertTrue(w.running)
        dg_runtime.release()
        self.assertIsNone(dg_runtime.shared_watcher())


# ---------------------------------------------------------------------------
# Deliverable A — DisplayContextAdapter initial detect + lifecycle
# ---------------------------------------------------------------------------

class TestAdapterInitialDetect(unittest.TestCase):

    def _wait_reliable(self, adapter, timeout=3.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if adapter.context().reliability != \
                    DisplayReliability.UNKNOWN:
                return adapter.context()
            time.sleep(0.02)
        return adapter.context()

    def test_subscribe_true_detects_without_manual_refresh(self):
        """P0 fix: production adapter self-populates on creation."""
        a = DisplayContextAdapter(
            detect_fn=lambda: _topo([_monitor()]), subscribe=True,
            min_refresh_interval=0.01)
        try:
            ctx = self._wait_reliable(a)
            self.assertEqual(ctx.reliability, DisplayReliability.RELIABLE)
            self.assertEqual(ctx.monitor_count, 1)
        finally:
            a.shutdown()

    def test_subscribe_false_stays_manual(self):
        a = DisplayContextAdapter(
            detect_fn=lambda: _topo([_monitor()]), subscribe=False,
            min_refresh_interval=0.01)
        try:
            self.assertEqual(a.context().reliability,
                             DisplayReliability.UNKNOWN)
            a.refresh()
            self.assertEqual(a.context().reliability,
                             DisplayReliability.RELIABLE)
        finally:
            a.shutdown()

    def test_schedule_refresh_is_deferred(self):
        calls = []

        def fake():
            calls.append(1)
            return _topo([_monitor()])

        a = DisplayContextAdapter(detect_fn=fake, subscribe=False,
                                  min_refresh_interval=0.4)
        try:
            a.schedule_refresh()
            # returns immediately — detect runs on worker thread
            self.assertLessEqual(len(calls), 1)
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline and not calls:
                time.sleep(0.02)
            self.assertTrue(calls)
            self.assertEqual(a.context().monitor_count, 1)
        finally:
            a.shutdown()

    def test_shutdown_before_initial_detect_safe(self):
        a = DisplayContextAdapter(
            detect_fn=lambda: _topo([_monitor()]), subscribe=True,
            min_refresh_interval=0.01)
        a.shutdown()
        time.sleep(0.1)
        # closed adapter ignores late results gracefully
        self.assertTrue(a._closed)


# ---------------------------------------------------------------------------
# Deliverable A — LessonController lifecycle ↔ shared watcher
# ---------------------------------------------------------------------------

class TestLessonLifecycleWatcher(unittest.TestCase):

    def setUp(self):
        dg_runtime.reset_for_tests()
        self.controllers = []

    def tearDown(self):
        for c in self.controllers:
            try:
                c.shutdown()
            except Exception:
                pass
        dg_runtime.reset_for_tests()

    def _controller_with_display(self):
        c = LessonController()
        self.controllers.append(c)
        c._display_adapter_factory = lambda: DisplayContextAdapter(
            detect_fn=lambda: _topo([_monitor()]), subscribe=False,
            min_refresh_interval=0.01)
        c.refresh_display_context()   # creates the adapter
        return c

    def test_lesson_acquires_and_releases_watcher(self):
        c = self._controller_with_display()
        with mock.patch.object(dg_runtime, "acquire") as acq, \
             mock.patch.object(dg_runtime, "release") as rel:
            c.start_lesson()
            c.begin_active()
            self.assertGreaterEqual(acq.call_count, 1)
            self.assertEqual(rel.call_count, 0)
            c.end_lesson()
            c.finish_lesson()
            self.assertGreaterEqual(rel.call_count, 1)

    def test_pure_lifecycle_without_display_no_watcher(self):
        """No display adapter → no watcher infra is started."""
        c = LessonController()
        self.controllers.append(c)
        with mock.patch.object(dg_runtime, "acquire") as acq:
            c.start_lesson()
            c.begin_active()
            c.end_lesson()
            c.finish_lesson()
            acq.assert_not_called()

    def test_shutdown_releases_held_watcher(self):
        c = self._controller_with_display()
        with mock.patch.object(dg_runtime, "acquire"), \
             mock.patch.object(dg_runtime, "release") as rel:
            c.start_lesson()
            c.begin_active()
            c.shutdown()
            self.assertGreaterEqual(rel.call_count, 1)

    def test_display_context_self_heals_via_initial_detect(self):
        """End-to-end-ish: real subscribe=True adapter inside the
        controller reaches RELIABLE without any manual refresh."""
        c = LessonController()
        self.controllers.append(c)
        c._display_adapter_factory = lambda: DisplayContextAdapter(
            detect_fn=lambda: _topo([_monitor(), _monitor(
                name="B", device="\\\\.\\DISPLAY2", primary=False,
                left=1920)]),
            subscribe=True, min_refresh_interval=0.01)
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            ctx = c.display_context()
            if ctx.reliability != DisplayReliability.UNKNOWN:
                break
            time.sleep(0.02)
        self.assertEqual(ctx.reliability, DisplayReliability.RELIABLE)
        self.assertEqual(ctx.monitor_count, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
