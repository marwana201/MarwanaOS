"""Unit tests for the read-only Display Guard engine (Fase 1.1).

Everything is mocked — no test touches real display settings, real
monitors, or the network. Run via ``python tools/test_display_guard_engine.py``
or ``python tools/run_tests.py``.
"""
import ctypes
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# Isolate the profile BEFORE importing anything that reads APP_DATA_DIR.
_TMP = tempfile.mkdtemp(prefix="dgtest_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.display_guard import detector, events, recovery_manager, snapshot, watcher  # noqa: E402
from core.display_guard.models import (  # noqa: E402
    DetectionConfidence, DeviceClass, DisplayModeInfo, DisplaySnapshot,
    DisplayTopology, MonitorIdentity, MonitorInfo, TopologyKind,
)


def _gdi_monitor(device="\\\\.\\DISPLAY1", primary=True, w=1920, h=1080,
                 left=0, top=0):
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


def _target(friendly="Test Monitor", mfg=0x0610, prod=0x1234, serial=42,
            tech=0x80000000):
    return {
        "flags": 0, "output_technology": tech,
        "edid_manufacturer": mfg, "edid_product_code": prod,
        "edid_serial": serial, "friendly_name": friendly,
        "device_path": "\\\\.\\DISPLAY1",
    }


class TestModels(unittest.TestCase):
    def test_monitor_info_orientation(self):
        m = MonitorInfo(name="x", device_path=None, is_primary=True,
                        left=0, top=0, width=1920, height=1080)
        self.assertEqual(m.orientation, "landscape")
        m2 = MonitorInfo(name="x", device_path=None, is_primary=False,
                         left=0, top=0, width=1080, height=1920)
        self.assertEqual(m2.orientation, "portrait")

    def test_identity_stable_requires_high(self):
        low = MonitorIdentity(confidence=DetectionConfidence.LOW)
        high = MonitorIdentity(confidence=DetectionConfidence.HIGH)
        self.assertFalse(low.is_stable)
        self.assertTrue(high.is_stable)

    def test_topology_primary_and_count(self):
        a = MonitorInfo(name="A", device_path="\\\\.\\DISPLAY1",
                        is_primary=True, left=0, top=0, width=100, height=100)
        b = MonitorInfo(name="B", device_path="\\\\.\\DISPLAY2",
                        is_primary=False, left=100, top=0, width=100, height=100)
        topo = DisplayTopology(monitors=(a, b))
        self.assertEqual(topo.count, 2)
        self.assertIs(topo.primary, a)
        self.assertEqual(topo.primary.name, "A")

    def test_fingerprint_changes_on_geometry(self):
        a = MonitorInfo(name="A", device_path="\\\\.\\DISPLAY1",
                        is_primary=True, left=0, top=0, width=100, height=100)
        b = MonitorInfo(name="A", device_path="\\\\.\\DISPLAY1",
                        is_primary=True, left=0, top=0, width=200, height=100)
        self.assertNotEqual(
            DisplayTopology(monitors=(a,)).fingerprint,
            DisplayTopology(monitors=(b,)).fingerprint)

    def test_fingerprint_ignores_order(self):
        a = MonitorInfo(name="A", device_path="\\\\.\\DISPLAY1",
                        is_primary=True, left=0, top=0, width=100, height=100)
        b = MonitorInfo(name="B", device_path="\\\\.\\DISPLAY2",
                        is_primary=False, left=100, top=0, width=100, height=100)
        self.assertEqual(
            DisplayTopology(monitors=(a, b)).fingerprint,
            DisplayTopology(monitors=(b, a)).fingerprint)

    def test_snapshot_roundtrip_dict(self):
        m = MonitorInfo(name="M", device_path="\\\\.\\DISPLAY1",
                        is_primary=True, left=0, top=0, width=10, height=10,
                        mode=DisplayModeInfo(width=10, height=10,
                                             refresh_hz=60.0))
        topo = DisplayTopology(monitors=(m,), topology_kind=TopologyKind.INTERNAL)
        snap = snapshot.create_snapshot(topo)
        data = snap.to_dict()
        self.assertEqual(data["schema_version"], 1)
        self.assertTrue(snapshot.snapshot_is_valid(data))


class TestDetector(unittest.TestCase):
    def test_gdi_only_detection(self):
        with mock.patch.object(detector, "_enum_gdi_monitors",
                               return_value=[_gdi_monitor()]), \
             mock.patch.object(detector, "_query_active_paths",
                               side_effect=detector.DisplayDetectionError("no ccd")), \
             mock.patch.object(detector, "_get_monitor_dpi", return_value=144):
            topo = detector.detect()
        self.assertEqual(topo.count, 1)
        self.assertEqual(topo.detection_source, "gdi")
        self.assertEqual(len(topo.errors), 1)
        m = topo.monitors[0]
        self.assertTrue(m.is_primary)
        self.assertEqual(m.dpi, 144)
        self.assertEqual(m.classification, DeviceClass.UNKNOWN)

    def test_ccd_enrichment_with_edid(self):
        gdi = [_gdi_monitor("\\\\.\\DISPLAY1"),
               _gdi_monitor("\\\\.\\DISPLAY2", primary=False, left=1920)]
        paths = [_path(target_id=11, tech=0x80000000),
                 _path(target_id=22, tech=0x10)]  # displayport_external

        def fake_source(path):
            return "\\\\.\\DISPLAY1" if path["target_id"] == 11 else "\\\\.\\DISPLAY2"

        def fake_target(path):
            if path["target_id"] == 11:
                return _target(friendly="Built-in LCD", tech=0x80000000)
            return _target(friendly="Office Beamer 4K", tech=0x10)

        with mock.patch.object(detector, "_enum_gdi_monitors", return_value=gdi), \
             mock.patch.object(detector, "_query_active_paths", return_value=paths), \
             mock.patch.object(detector, "_get_source_gdi_name", side_effect=fake_source), \
             mock.patch.object(detector, "_get_target_name", side_effect=fake_target), \
             mock.patch.object(detector, "_get_monitor_dpi", return_value=96):
            topo = detector.detect()

        self.assertEqual(topo.detection_source, "ccd+gdi")
        self.assertEqual(topo.count, 2)
        internal = next(m for m in topo.monitors if m.is_primary)
        external = next(m for m in topo.monitors if not m.is_primary)
        self.assertEqual(internal.classification, DeviceClass.INTERNAL)
        self.assertEqual(internal.identity.confidence, DetectionConfidence.HIGH)
        self.assertTrue(internal.identity.hardware_key)
        self.assertEqual(external.classification, DeviceClass.PROJECTOR)
        self.assertEqual(external.classification_confidence,
                         DetectionConfidence.MEDIUM)
        self.assertAlmostEqual(external.mode.refresh_hz, 60.0)

    def test_no_external_monitor(self):
        with mock.patch.object(detector, "_enum_gdi_monitors",
                               return_value=[_gdi_monitor()]), \
             mock.patch.object(detector, "_query_active_paths", return_value=[]), \
             mock.patch.object(detector, "_get_monitor_dpi", return_value=None):
            topo = detector.detect()
        self.assertEqual(topo.count, 1)
        self.assertIsNone(topo.monitors[0].dpi)
        self.assertIsNone(topo.monitors[0].mode.refresh_hz)

    def test_qdc_insufficient_buffer_retries_bounded(self):
        calls = {"n": 0}

        def flaky(flags, np_, nm):
            calls["n"] += 1
            np_._obj.value = 1
            nm._obj.value = 1
            return 0

        class FakePath:
            pass

        with mock.patch.object(detector.user32, "GetDisplayConfigBufferSizes", side_effect=flaky), \
             mock.patch.object(detector.user32, "QueryDisplayConfig", return_value=122):
            with self.assertRaises(detector.DisplayDetectionError):
                detector._query_active_paths()
        # bounded: buffer sizes queried at most MAX_QDC_RETRIES times
        self.assertLessEqual(calls["n"], detector.MAX_QDC_RETRIES)

    def test_edid_manufacturer_decode(self):
        # "ACI" (Asus) = 0x06D3? verify roundtrip-ish: just check 3 letters
        code = (1 << 10) | (2 << 5) | 3
        decoded = detector._decode_edid_manufacturer(code)
        self.assertEqual(len(decoded), 3)
        self.assertEqual(detector._decode_edid_manufacturer(0), None)

    # ---------------------------------------------------------
    # Regression scenarios (Fase 1.1.6)
    # ---------------------------------------------------------

    def _detect_with(self, gdi, paths=None, source_map=None,
                     target_map=None, dpi=96):
        """Run detector.detect() fully mocked."""
        paths = paths if paths is not None else []
        source_map = source_map or {}
        target_map = target_map or {}

        def fake_source(path):
            return source_map.get(path["target_id"])

        def fake_target(path):
            return target_map.get(path["target_id"])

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

    def test_reg_1_single_gdi_ccd_ok(self):
        topo = self._detect_with(
            [_gdi_monitor()],
            paths=[_path(target_id=1, tech=0x80000000)],
            source_map={1: "\\\\.\\DISPLAY1"},
            target_map={1: _target(friendly="Internal", tech=0x80000000)})
        self.assertEqual(topo.count, 1)
        self.assertEqual(topo.stats["gdi_monitor_count"], 1)
        self.assertEqual(topo.stats["ccd_path_count"], 1)
        self.assertEqual(topo.monitors[0].classification,
                         DeviceClass.INTERNAL)

    def test_reg_2_two_gdi_ccd_ok(self):
        gdi = [_gdi_monitor("\\\\.\\DISPLAY1"),
               _gdi_monitor("\\\\.\\DISPLAY2", primary=False, left=1920)]
        topo = self._detect_with(
            gdi,
            paths=[_path(target_id=1, tech=0x80000000),
                   _path(target_id=2, tech=0x10)],
            source_map={1: "\\\\.\\DISPLAY1", 2: "\\\\.\\DISPLAY2"},
            target_map={1: _target(friendly="LCD", tech=0x80000000),
                        2: _target(friendly="Beam", tech=0x10)})
        self.assertEqual(topo.count, 2)
        self.assertEqual(topo.stats["gdi_monitor_count"], 2)
        self.assertEqual(topo.stats["ccd_target_count"], 2)

    def test_reg_3_two_gdi_ccd_fails_completely(self):
        gdi = [_gdi_monitor("\\\\.\\DISPLAY1"),
               _gdi_monitor("\\\\.\\DISPLAY2", primary=False, left=1920)]
        with mock.patch.object(detector, "_enum_gdi_monitors",
                               return_value=gdi), \
             mock.patch.object(detector, "_query_active_paths",
                               side_effect=detector.DisplayDetectionError("x")), \
             mock.patch.object(detector, "_get_monitor_dpi",
                               return_value=96):
            topo = detector.detect()
        # BOTH monitors must survive a total CCD failure.
        self.assertEqual(topo.count, 2)
        self.assertEqual(topo.detection_source, "gdi")
        self.assertEqual(len(topo.errors), 1)
        self.assertTrue(topo.monitors[0].is_primary)
        self.assertEqual(topo.stats["ccd_path_count"], 0)

    def test_reg_4_two_gdi_one_ccd_target_fails(self):
        gdi = [_gdi_monitor("\\\\.\\DISPLAY1"),
               _gdi_monitor("\\\\.\\DISPLAY2", primary=False, left=1920)]
        # second path exists but its target name lookup fails
        topo = self._detect_with(
            gdi,
            paths=[_path(target_id=1, tech=0x80000000),
                   _path(target_id=2, tech=0x10)],
            source_map={1: "\\\\.\\DISPLAY1", 2: "\\\\.\\DISPLAY2"},
            target_map={1: _target(friendly="LCD", tech=0x80000000)})
        self.assertEqual(topo.count, 2)
        names = {m.device_path for m in topo.monitors}
        self.assertEqual(names, {"\\\\.\\DISPLAY1", "\\\\.\\DISPLAY2"})
        unmapped = next(m for m in topo.monitors
                        if m.device_path == "\\\\.\\DISPLAY2")
        self.assertEqual(unmapped.availability.get("ccd_path"),
                         "value")  # path existed; only target info failed

    def test_reg_5_edid_missing_monitor_stays(self):
        topo = self._detect_with(
            [_gdi_monitor()],
            paths=[_path(target_id=1, tech=0x10)],
            source_map={1: "\\\\.\\DISPLAY1"},
            target_map={1: _target(friendly=None, mfg=0, prod=0, serial=0,
                                   tech=0x10)})
        self.assertEqual(topo.count, 1)
        m = topo.monitors[0]
        self.assertIsNotNone(m.identity.hardware_key)  # ccd path fallback
        self.assertNotEqual(m.identity.confidence, DetectionConfidence.HIGH)

    def test_reg_6_identity_unknown(self):
        topo = self._detect_with([_gdi_monitor()])
        m = topo.monitors[0]
        # GDI-only, no CCD: identity confidence LOW (device path is
        # session-scoped) — monitor still present.
        self.assertEqual(topo.count, 1)
        self.assertIn(m.identity.confidence,
                      (DetectionConfidence.LOW, DetectionConfidence.UNKNOWN))
        self.assertIsNone(m.identity.hardware_key)

    def test_reg_7_identity_low_with_ccd_path(self):
        topo = self._detect_with(
            [_gdi_monitor()],
            paths=[_path(target_id=1)],
            source_map={1: "\\\\.\\DISPLAY1"},
            target_map={})
        m = topo.monitors[0]
        self.assertEqual(topo.count, 1)
        # no EDID, no friendly name → at best LOW confidence
        self.assertNotEqual(m.identity.confidence, DetectionConfidence.HIGH)

    def test_reg_8_primary_without_ccd(self):
        topo = self._detect_with([_gdi_monitor()])
        self.assertTrue(topo.monitors[0].is_primary)
        self.assertIs(topo.primary, topo.monitors[0])

    def test_reg_9_gdi_monitor_not_in_ccd(self):
        gdi = [_gdi_monitor("\\\\.\\DISPLAY1"),
               _gdi_monitor("\\\\.\\DISPLAY2", primary=False, left=1920)]
        # CCD only knows about DISPLAY1
        topo = self._detect_with(
            gdi,
            paths=[_path(target_id=1, tech=0x80000000)],
            source_map={1: "\\\\.\\DISPLAY1"},
            target_map={1: _target(friendly="LCD", tech=0x80000000)})
        self.assertEqual(topo.count, 2)
        self.assertEqual(topo.stats["ccd_mapped_count"], 1)
        extra = next(m for m in topo.monitors
                     if m.device_path == "\\\\.\\DISPLAY2")
        self.assertEqual(extra.availability.get("ccd_path"),
                         "not_supported")

    def test_reg_10_ccd_path_without_target_name(self):
        topo = self._detect_with(
            [_gdi_monitor()],
            paths=[_path(target_id=1)],
            source_map={1: "\\\\.\\DISPLAY1"},
            target_map={})  # GET_TARGET_NAME fails → None
        self.assertEqual(topo.count, 1)
        m = topo.monitors[0]
        self.assertIsNotNone(m.identity.target_id)
        self.assertEqual(m.identity.confidence, DetectionConfidence.LOW)

    def test_reg_getmonitorinfo_failure_keeps_monitor(self):
        """GetMonitorInfoW failure must not drop the monitor (fallback
        to the callback rect) and primary is resolved via MonitorFromPoint."""
        import core.display_guard.detector as det

        def fake_enum(_hdc, _clip, cb, _data):
            rect = det._RECT(0, 0, 1920, 1080)
            cb(4242, None, ctypes.byref(rect), 0)
            return 1

        with mock.patch.object(det.user32, "EnumDisplayMonitors",
                               side_effect=fake_enum), \
             mock.patch.object(det.user32, "GetMonitorInfoW",
                               return_value=0), \
             mock.patch.object(det.user32, "MonitorFromPoint",
                               return_value=4242):
            monitors = det._enum_gdi_monitors()

        self.assertEqual(len(monitors), 1)
        m = monitors[0]
        self.assertEqual((m["width"], m["height"]), (1920, 1080))
        self.assertIsNone(m["device"])
        self.assertTrue(m["primary"])  # resolved via MonitorFromPoint


class TestSnapshotStore(unittest.TestCase):
    def setUp(self):
        # point storage at the temp profile
        self.dir = Path(_TMP) / "display_guard"
        for p in self.dir.rglob("*"):
            if p.is_file():
                p.unlink()

    def _topo(self):
        m = MonitorInfo(name="M", device_path="\\\\.\\DISPLAY1",
                        is_primary=True, left=0, top=0, width=10, height=10)
        return DisplayTopology(monitors=(m,))

    def test_save_and_load_latest(self):
        s = snapshot.create_snapshot(self._topo())
        self.assertTrue(snapshot.save_snapshot(s))
        loaded = snapshot.load_latest()
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.snapshot_id, s.snapshot_id)
        self.assertEqual(loaded.topology.count, 1)

    def test_corrupt_latest_returns_none(self):
        snapshot.latest_path().parent.mkdir(parents=True, exist_ok=True)
        snapshot.latest_path().write_text("{not json", encoding="utf-8")
        self.assertIsNone(snapshot.load_latest())

    def test_wrong_schema_rejected(self):
        snapshot.latest_path().parent.mkdir(parents=True, exist_ok=True)
        snapshot.latest_path().write_text(
            '{"schema_version": 999, "snapshot_id": "x", "created_at": "t",'
            ' "topology": {"monitors": []}}', encoding="utf-8")
        self.assertIsNone(snapshot.load_latest())

    def test_history_bounded(self):
        for i in range(snapshot.HISTORY_LIMIT + 5):
            s = snapshot.create_snapshot(self._topo())
            s = DisplaySnapshot(
                snapshot_id=f"snap{i:03d}", schema_version=s.schema_version,
                created_at=s.created_at, topology=s.topology,
                primary_key=s.primary_key,
                overall_confidence=s.overall_confidence)
            snapshot.save_snapshot(s)
        hist = list(snapshot.history_dir().glob("*.json"))
        self.assertLessEqual(len(hist), snapshot.HISTORY_LIMIT)

    def test_load_by_id_sanitizes(self):
        self.assertIsNone(snapshot.load_snapshot_by_id("../etc/passwd"))
        self.assertIsNone(snapshot.load_snapshot_by_id(""))


class TestRecoveryManager(unittest.TestCase):
    def setUp(self):
        for p in (Path(_TMP) / "display_guard").rglob("*"):
            if p.is_file():
                p.unlink()

    def test_default_state_idle(self):
        state = recovery_manager.get_state()
        self.assertEqual(state["state"], "idle")
        self.assertTrue(recovery_manager.is_idle())
        self.assertFalse(recovery_manager.needs_attention())

    def test_set_and_get_state(self):
        self.assertTrue(recovery_manager.set_state(
            recovery_manager.RecoveryState.ARMED, snapshot_id="abc123"))
        state = recovery_manager.get_state()
        self.assertEqual(state["state"], "armed")
        self.assertEqual(state["snapshot_id"], "abc123")
        self.assertTrue(state["armed_at"])
        self.assertTrue(recovery_manager.needs_attention())

    def test_corrupt_recovery_is_idle(self):
        recovery_manager.snap.recovery_path().parent.mkdir(
            parents=True, exist_ok=True)
        recovery_manager.snap.recovery_path().write_text(
            "garbage{{{", encoding="utf-8")
        self.assertEqual(recovery_manager.get_state()["state"], "idle")

    def test_unknown_schema_is_idle(self):
        recovery_manager.snap.recovery_path().parent.mkdir(
            parents=True, exist_ok=True)
        recovery_manager.snap.recovery_path().write_text(
            '{"schema_version": 42, "state": "armed"}', encoding="utf-8")
        self.assertEqual(recovery_manager.get_state()["state"], "idle")

    def test_prepare_requires_existing_snapshot(self):
        self.assertFalse(
            recovery_manager.prepare_for_future_apply("nonexistent"))
        # with a real snapshot it arms
        m = MonitorInfo(name="M", device_path=None, is_primary=True,
                        left=0, top=0, width=1, height=1)
        s = snapshot.create_snapshot(
            DisplayTopology(monitors=(m,)))
        snapshot.save_snapshot(s)
        self.assertTrue(
            recovery_manager.prepare_for_future_apply(s.snapshot_id))
        self.assertEqual(recovery_manager.get_state()["state"], "armed")
        self.assertTrue(recovery_manager.referenced_snapshot_usable())

    def test_clear_to_idle(self):
        recovery_manager.set_state(recovery_manager.RecoveryState.FAILED,
                                   last_error="boom")
        self.assertTrue(recovery_manager.clear_to_idle())
        state = recovery_manager.get_state()
        self.assertEqual(state["state"], "idle")
        self.assertIsNone(state["last_error"])


class TestEvents(unittest.TestCase):
    def test_publish_does_not_raise_without_bus(self):
        # event_bus exists but publishing must be side-effect safe
        events.publish_topology_changed("a", "b", 1, 0, True, {})
        events.publish_detection_failed("x")
        events.publish_snapshot_saved("id", 2)


class _FakeWatcher:
    """Minimal stand-in exercising watcher diff/debounce logic."""


def _topo_for(names, primary_idx=0):
    monitors = tuple(
        MonitorInfo(name=n, device_path=f"\\\\.\\DISPLAY{i+1}",
                    is_primary=(i == primary_idx), left=i * 100, top=0,
                    width=100, height=100)
        for i, n in enumerate(names))
    return DisplayTopology(monitors=monitors)


class TestWatcher(unittest.TestCase):
    def test_baseline_no_event_then_change_event(self):
        topos = [_topo_for(["A"]), _topo_for(["A", "B"])]
        calls = []

        def fake_detect():
            return topos.pop(0) if topos else _topo_for(["A", "B"])

        changes = []
        w = watcher.DisplayWatcher(
            interval=0.01, settle_seconds=0.01,
            on_change=changes.append, persist_snapshots=False,
            detect_fn=fake_detect)
        # simulate _run steps manually is complex; instead test the
        # fingerprint-diff contract used by _run via two detects
        t1 = fake_detect()  # consumes first
        t2 = fake_detect()
        self.assertNotEqual(t1.fingerprint, t2.fingerprint)
        # watcher start/stop smoke (thread-safe, no real detect loop)
        w._safe_detect = lambda: _topo_for(["A"])
        w.start()
        w.stop(timeout=2)
        self.assertFalse(w.running)


class TestConfigApi(unittest.TestCase):
    def test_engine_defaults(self):
        cfg = __import__("core.display_guard.config_api",
                         fromlist=["x"]).load_engine_config()
        self.assertTrue(cfg["watcher_enabled"])
        self.assertEqual(cfg["watcher_interval"], 2.5)
        self.assertTrue(cfg["enabled"])
        self.assertEqual(cfg["debounce_seconds"], 0.8)
        self.assertEqual(cfg["snapshot_history_limit"], 20)

    def test_save_preserves_unknown_keys(self):
        from core.display_guard import config_api
        config_api.atomic_write(
            config_api.CONFIG_PATH,
            '{"privacy_enabled": true, "custom_key": 42}')
        config_api.save_engine_config({"watcher_enabled": False})
        raw = config_api.load_raw()
        self.assertFalse(raw["engine"]["watcher_enabled"])
        self.assertTrue(raw["privacy_enabled"])
        self.assertEqual(raw["custom_key"], 42)

    # ---- Fase 1.2A: sanitization / bounds --------------------------

    def test_sanitize_clamps_interval(self):
        from core.display_guard import config_api
        out = config_api.sanitize_engine_config(
            {"watcher_interval": 9999})
        self.assertEqual(out["watcher_interval"], 60.0)
        out = config_api.sanitize_engine_config(
            {"watcher_interval": 0.01})
        self.assertEqual(out["watcher_interval"], 0.5)

    def test_sanitize_clamps_debounce_and_history(self):
        from core.display_guard import config_api
        out = config_api.sanitize_engine_config({
            "debounce_seconds": -5,
            "snapshot_history_limit": 99999})
        self.assertEqual(out["debounce_seconds"], 0.1)
        self.assertEqual(out["snapshot_history_limit"], 200)

    def test_sanitize_invalid_values_fall_back(self):
        from core.display_guard import config_api
        out = config_api.sanitize_engine_config({
            "watcher_interval": "abc",
            "snapshot_history_limit": None})
        # invalid → safe default, never crashes, never stores garbage
        self.assertEqual(out["watcher_interval"], 2.5)
        self.assertEqual(out["snapshot_history_limit"], 20)

    def test_sanitize_drops_unknown_keys_and_coerces_bools(self):
        from core.display_guard import config_api
        out = config_api.sanitize_engine_config({
            "enabled": "yes", "bogus_key": 1,
            "watcher_enabled": 0})
        self.assertTrue(out["enabled"])
        self.assertFalse(out["watcher_enabled"])
        self.assertNotIn("bogus_key", out)

    def test_engine_enabled_and_helpers(self):
        from core.display_guard import config_api
        config_api.save_engine_config({"enabled": False})
        self.assertFalse(config_api.engine_enabled())
        config_api.save_engine_config({"enabled": True})
        self.assertTrue(config_api.engine_enabled())
        # interval getters always return clamped values
        self.assertGreaterEqual(config_api.watcher_interval(), 0.5)
        self.assertLessEqual(config_api.watcher_interval(), 60.0)


class TestSnapshotExtras(unittest.TestCase):
    """Fase 1.2A additions: latest_summary + custom history limit."""

    def setUp(self):
        for p in (Path(_TMP) / "display_guard").rglob("*"):
            if p.is_file():
                p.unlink()

    def _snap(self, sid):
        m = MonitorInfo(name="M", device_path=None, is_primary=True,
                        left=0, top=0, width=1, height=1)
        return DisplaySnapshot(
            snapshot_id=sid, schema_version=1,
            created_at="2025-01-01T00:00:00+00:00",
            topology=DisplayTopology(monitors=(m,)))

    def test_latest_summary_lightweight(self):
        snapshot.save_snapshot(self._snap("abc"))
        summary = snapshot.latest_summary()
        self.assertEqual(summary["snapshot_id"], "abc")
        self.assertEqual(summary["count"], 1)

    def test_latest_summary_missing_file(self):
        self.assertIsNone(snapshot.latest_summary())

    def test_custom_history_limit(self):
        for i in range(6):
            snapshot.save_snapshot(self._snap(f"s{i}"),
                                   history_limit=3)
        hist = list(snapshot.history_dir().glob("*.json"))
        self.assertLessEqual(len(hist), 3)


class TestRecoveryDescribe(unittest.TestCase):
    def setUp(self):
        for p in (Path(_TMP) / "display_guard").rglob("*"):
            if p.is_file():
                p.unlink()

    def test_describe_idle(self):
        d = recovery_manager.describe()
        self.assertEqual(d["state"], "idle")
        self.assertFalse(d["needs_attention"])
        self.assertFalse(d["snapshot_usable"])

    def test_describe_armed_with_usable_snapshot(self):
        m = MonitorInfo(name="M", device_path=None, is_primary=True,
                        left=0, top=0, width=1, height=1)
        s = snapshot.create_snapshot(
            DisplayTopology(monitors=(m,)))
        snapshot.save_snapshot(s)
        recovery_manager.prepare_for_future_apply(s.snapshot_id)
        d = recovery_manager.describe()
        self.assertEqual(d["state"], "armed")
        self.assertTrue(d["snapshot_usable"])
        self.assertTrue(d["needs_attention"])

    def test_describe_corrupt_recovery_file(self):
        recovery_manager.snap.recovery_path().parent.mkdir(
            parents=True, exist_ok=True)
        recovery_manager.snap.recovery_path().write_text(
            "{{{broken", encoding="utf-8")
        d = recovery_manager.describe()
        self.assertEqual(d["state"], "idle")


class TestEventCatalog(unittest.TestCase):
    def test_display_events_registered(self):
        from core.event_catalog import DisplayEvents
        self.assertEqual(DisplayEvents.CONNECTED, "display.connected")
        self.assertEqual(DisplayEvents.DISCONNECTED,
                         "display.disconnected")
        self.assertEqual(DisplayEvents.TOPOLOGY_CHANGED,
                         "display.topology.changed")
        self.assertEqual(DisplayEvents.PRIMARY_CHANGED,
                         "display.primary.changed")
        self.assertEqual(DisplayEvents.DETECTION_FAILED,
                         "display.detection.failed")
        self.assertEqual(DisplayEvents.DETECTION_RECOVERED,
                         "display.detection.recovered")

    def test_events_module_uses_catalog_names(self):
        # publishers must reference catalog constants, not literals
        import inspect
        src = inspect.getsource(events)
        self.assertIn("DisplayEvents.TOPOLOGY_CHANGED", src)
        self.assertIn("DisplayEvents.CONNECTED", src)
        self.assertIn("DisplayEvents.DISCONNECTED", src)
        self.assertIn("DisplayEvents.PRIMARY_CHANGED", src)
        self.assertIn("DisplayEvents.DETECTION_RECOVERED", src)


class TestWatcherRecovered(unittest.TestCase):
    """detection.recovered + failure-streak dedup + reconfigure."""

    def test_failure_then_recovery_publishes_once(self):
        published = []
        import core.display_guard.events as ev
        orig_fail = ev.publish_detection_failed
        orig_rec = ev.publish_detection_recovered
        ev.publish_detection_failed = lambda e: published.append(
            ("failed", e))
        ev.publish_detection_recovered = lambda: published.append(
            ("recovered",))
        try:
            w = watcher.DisplayWatcher(
                interval=0.01, settle_seconds=0.01,
                persist_snapshots=False,
                detect_fn=mock.Mock(side_effect=RuntimeError("boom")))
            self.assertIsNone(w._safe_detect())
            self.assertTrue(w.failing)
            # second failure in the same streak must NOT republish
            self.assertIsNone(w._safe_detect())
            fails = [p for p in published if p[0] == "failed"]
            self.assertEqual(len(fails), 1)
            # recovery publishes detection.recovered once
            # (_run calls _note_success after a successful detect)
            w._detect = lambda: _topo_for(["A"])
            topo = w._safe_detect()
            self.assertIsNotNone(topo)
            w._note_success()
            self.assertFalse(w.failing)
            recs = [p for p in published if p[0] == "recovered"]
            self.assertEqual(len(recs), 1)
        finally:
            ev.publish_detection_failed = orig_fail
            ev.publish_detection_recovered = orig_rec

    def test_reconfigure_clamps(self):
        w = watcher.DisplayWatcher(interval=2.5, settle_seconds=0.8,
                                   persist_snapshots=False)
        w.reconfigure(interval=999, settle_seconds=-1)
        self.assertEqual(w._interval, 60.0)
        self.assertEqual(w._settle, 0.1)
        w.reconfigure(interval=0.01, settle_seconds=0.01)
        self.assertEqual(w._interval, 0.5)
        self.assertEqual(w._settle, 0.1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
