"""Fase 3 / beta.6 — Display Guard recovery & snapshot reliability.

Covers the five deliverables:
  A  snapshot integrity (SaveStatus contract, partial writes, quarantine)
  B  recovery state machine (transition table, idempotence, corrupt state)
  C  (scope decision is documentation — see phase report)
  D  snapshot restorability assessment (assess_snapshot)
  E  fault handling (corrupt/missing/unwritable files, restart safety)

All filesystem access is redirected to a temp profile; no real display
settings, monitors or network are touched.
Run via ``python tools/test_display_guard_fase3.py``.
"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

_TMP = tempfile.mkdtemp(prefix="dgf3_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.display_guard import recovery_manager, snapshot  # noqa: E402
from core.display_guard.models import (  # noqa: E402
    DetectionConfidence, DisplaySnapshot, DisplayTopology,
    MonitorIdentity, MonitorInfo, SCHEMA_VERSION)
from core.display_guard.recovery_manager import RecoveryState  # noqa: E402


def _clean():
    import shutil
    d = Path(_TMP) / "display_guard"
    if d.exists():
        shutil.rmtree(d, ignore_errors=True)


def _monitor(name="M", key="hwkey1", w=1920, h=1080, device="\\\\.\\DISPLAY1",
             primary=True, left=0, top=0, confidence=DetectionConfidence.HIGH):
    return MonitorInfo(
        name=name, device_path=device, is_primary=primary,
        left=left, top=top, width=w, height=h,
        identity=MonitorIdentity(
            hardware_key=key, device_path=device,
            confidence=confidence),
    )


def _topo(monitors=None, kind=None):
    if monitors is None:
        monitors = [_monitor()]
    return DisplayTopology(monitors=tuple(monitors))


def _snap(sid="snap1", topo=None, created="2025-01-01T00:00:00+00:00"):
    t = topo or _topo()
    return DisplaySnapshot(
        snapshot_id=sid, schema_version=SCHEMA_VERSION,
        created_at=created, topology=t,
        primary_key=(t.primary.identity.hardware_key
                     if t.primary and t.primary.identity else None),
        overall_confidence=DetectionConfidence.HIGH)


# ---------------------------------------------------------------------------
# A — snapshot integrity
# ---------------------------------------------------------------------------

class TestSaveStatus(unittest.TestCase):
    def setUp(self):
        _clean()

    def test_full_save_returns_full(self):
        st = snapshot.save_snapshot(_snap())
        self.assertEqual(st, snapshot.SaveStatus.FULL)
        self.assertTrue(st)          # backwards-compatible truthiness
        self.assertIsInstance(st, snapshot.SaveStatus)

    def test_partial_when_history_write_fails(self):
        real_write = snapshot.write_json

        def flaky(path, data, indent=2):
            if "history" in str(path):
                return False
            return real_write(path, data, indent=indent)

        with mock.patch.object(snapshot, "write_json", side_effect=flaky):
            st = snapshot.save_snapshot(_snap("partial1"))
        self.assertEqual(st, snapshot.SaveStatus.PARTIAL)
        self.assertTrue(st)
        # latest.json is still authoritative and loadable
        loaded = snapshot.load_latest()
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.snapshot_id, "partial1")
        # history ring simply lacks the entry
        self.assertEqual(snapshot.list_history(), [])

    def test_failed_when_latest_write_fails(self):
        with mock.patch.object(snapshot, "write_json", return_value=False):
            st = snapshot.save_snapshot(_snap("doomed"))
        self.assertEqual(st, snapshot.SaveStatus.FAILED)
        self.assertFalse(st)         # falsy — watchers skip the event
        self.assertFalse(snapshot.latest_path().exists())

    def test_partial_on_history_dir_error(self):
        # history_dir() raising OSError must degrade to PARTIAL, not crash
        with mock.patch.object(snapshot, "history_dir",
                               side_effect=OSError("denied")):
            st = snapshot.save_snapshot(_snap("direrr"))
        self.assertEqual(st, snapshot.SaveStatus.PARTIAL)
        self.assertIsNotNone(snapshot.load_latest())


class TestQuarantine(unittest.TestCase):
    def setUp(self):
        _clean()

    def _write_raw(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_corrupt_latest_quarantined_on_load(self):
        self._write_raw(snapshot.latest_path(), "{not json")
        self.assertIsNone(snapshot.load_latest())
        self.assertFalse(snapshot.latest_path().exists())
        quarantined = list(snapshot.snapshots_dir().glob("latest.corrupt-*"))
        self.assertEqual(len(quarantined), 1)
        # second load: file already gone — no repeated quarantine
        self.assertIsNone(snapshot.load_latest())
        self.assertEqual(
            len(list(snapshot.snapshots_dir().glob("latest.corrupt-*"))), 1)

    def test_wrong_schema_quarantined(self):
        self._write_raw(snapshot.latest_path(), json.dumps({
            "schema_version": 999, "snapshot_id": "x",
            "created_at": "t", "topology": {"monitors": []}}))
        self.assertIsNone(snapshot.load_latest())
        self.assertFalse(snapshot.latest_path().exists())

    def test_corrupt_history_file_quarantined_in_listing(self):
        snapshot.save_snapshot(_snap("good1"))
        hist = snapshot.history_dir()
        bad = hist / "badactor.json"
        self._write_raw(bad, "garbage{{{")
        snaps = snapshot.list_history()
        self.assertEqual([s.snapshot_id for s in snaps], ["good1"])
        self.assertFalse(bad.exists())
        self.assertEqual(len(list(hist.glob("*.corrupt-*"))), 1)

    def test_quarantine_preserves_bytes(self):
        raw = '{"schema_version": 1, "snapshot_id": "x", "created_at": "t",' \
              ' "topology": {"monitors": "notalist"}}'
        self._write_raw(snapshot.latest_path(), raw)
        dest = snapshot.quarantine_corrupt(snapshot.latest_path())
        self.assertIsNotNone(dest)
        self.assertEqual(dest.read_text(encoding="utf-8"), raw)

    def test_quarantine_missing_file_returns_none(self):
        self.assertIsNone(
            snapshot.quarantine_corrupt(snapshot.latest_path()))

    def test_quarantine_on_directory_fails_safely(self):
        d = snapshot.latest_path()
        d.mkdir(parents=True, exist_ok=True)
        # replace() on a non-empty dir raises OSError -> caught -> None
        self.assertIsNone(snapshot.quarantine_corrupt(d))


class TestHistoryOrdering(unittest.TestCase):
    def setUp(self):
        _clean()

    def test_list_history_orders_by_created_at(self):
        # write oldest-created LAST so mtime order disagrees with
        # created_at order — the listing must follow created_at.
        snapshot.save_snapshot(_snap("newest", created="2025-03-01T00:00:00+00:00"))
        snapshot.save_snapshot(_snap("oldest", created="2025-01-01T00:00:00+00:00"))
        snapshot.save_snapshot(_snap("middle", created="2025-02-01T00:00:00+00:00"))
        ids = [s.snapshot_id for s in snapshot.list_history()]
        self.assertEqual(ids, ["newest", "middle", "oldest"])

    def test_repeated_save_load_roundtrip(self):
        for i in range(5):
            st = snapshot.save_snapshot(_snap(f"r{i}"))
            self.assertEqual(st, snapshot.SaveStatus.FULL)
        self.assertEqual(len(snapshot.list_history()), 5)
        for i in range(5):
            self.assertIsNotNone(snapshot.load_snapshot_by_id(f"r{i}"))

    def test_latest_and_history_consistent(self):
        snapshot.save_snapshot(_snap("consistent"))
        latest = snapshot.load_latest()
        hist = snapshot.load_snapshot_by_id("consistent")
        self.assertEqual(latest.to_dict(), hist.to_dict())


# ---------------------------------------------------------------------------
# B — recovery state machine
# ---------------------------------------------------------------------------

class TestRecoveryTransitions(unittest.TestCase):
    def setUp(self):
        _clean()

    def _arm(self):
        snapshot.save_snapshot(_snap("armme"))
        return recovery_manager.prepare_for_future_apply("armme")

    def test_idle_to_armed_via_prepare(self):
        self.assertTrue(self._arm())
        self.assertEqual(recovery_manager.get_state()["state"], "armed")

    def test_rearm_is_idempotent(self):
        self.assertTrue(self._arm())
        self.assertTrue(self._arm())   # ARMED -> ARMED allowed
        self.assertEqual(recovery_manager.get_state()["state"], "armed")

    def test_legal_full_path_to_committed_and_back(self):
        self.assertTrue(self._arm())
        self.assertTrue(recovery_manager.set_state(RecoveryState.APPLYING))
        self.assertTrue(recovery_manager.set_state(RecoveryState.VERIFYING))
        self.assertTrue(recovery_manager.set_state(RecoveryState.COMMITTED))
        self.assertEqual(recovery_manager.get_state()["state"], "committed")
        self.assertFalse(recovery_manager.needs_attention())
        # COMMITTED -> IDLE is the only exit
        self.assertTrue(recovery_manager.set_state(RecoveryState.IDLE))

    def test_illegal_transitions_rejected(self):
        # IDLE -> APPLYING / FAILED / COMMITTED must not persist
        for target in (RecoveryState.APPLYING, RecoveryState.FAILED,
                       RecoveryState.COMMITTED, RecoveryState.VERIFYING):
            self.assertFalse(recovery_manager.set_state(target), target)
            self.assertEqual(recovery_manager.get_state()["state"], "idle")

    def test_committed_cannot_jump_to_armed(self):
        self.assertTrue(self._arm())
        for s in (RecoveryState.APPLYING, RecoveryState.VERIFYING,
                  RecoveryState.COMMITTED):
            self.assertTrue(recovery_manager.set_state(s))
        self.assertFalse(recovery_manager.set_state(RecoveryState.ARMED))
        self.assertEqual(recovery_manager.get_state()["state"], "committed")
        self.assertTrue(recovery_manager.clear_to_idle())
        self.assertTrue(self._arm())   # IDLE -> ARMED again works

    def test_rejected_transition_leaves_file_untouched(self):
        self._arm()
        before = recovery_manager.snap.recovery_path().read_text(
            encoding="utf-8")
        self.assertFalse(recovery_manager.set_state(RecoveryState.COMMITTED))
        after = recovery_manager.snap.recovery_path().read_text(
            encoding="utf-8")
        self.assertEqual(before, after)

    def test_failed_retry_to_armed(self):
        self.assertTrue(self._arm())
        self.assertTrue(recovery_manager.set_state(RecoveryState.APPLYING))
        self.assertTrue(recovery_manager.set_state(RecoveryState.FAILED,
                                                   last_error="boom"))
        self.assertEqual(recovery_manager.get_state()["last_error"], "boom")
        self.assertTrue(recovery_manager.set_state(RecoveryState.ARMED))
        self.assertEqual(recovery_manager.get_state()["state"], "armed")

    def test_clear_to_idle_from_any_state(self):
        # clear_to_idle is the sanctioned reset — bypasses the table
        self.assertTrue(self._arm())
        self.assertTrue(recovery_manager.set_state(RecoveryState.APPLYING))
        self.assertTrue(recovery_manager.clear_to_idle())
        self.assertEqual(recovery_manager.get_state()["state"], "idle")
        # and from a deep non-terminal state too
        self.assertTrue(self._arm())
        self.assertTrue(recovery_manager.set_state(RecoveryState.APPLYING))
        self.assertTrue(recovery_manager.set_state(
            RecoveryState.NEEDS_MANUAL))
        self.assertTrue(recovery_manager.clear_to_idle())
        self.assertEqual(recovery_manager.get_state()["state"], "idle")

    def test_state_survives_restart(self):
        self.assertTrue(self._arm())
        # "restart" = fresh reads; module keeps no in-memory cache
        self.assertEqual(recovery_manager.get_state()["state"], "armed")
        self.assertTrue(recovery_manager.needs_attention())

    def test_corrupt_file_resets_to_idle_then_accepts(self):
        recovery_manager.snap.recovery_path().parent.mkdir(
            parents=True, exist_ok=True)
        recovery_manager.snap.recovery_path().write_text(
            "{{{broken", encoding="utf-8")
        self.assertTrue(recovery_manager.set_state(RecoveryState.ARMED,
                                                   snapshot_id="x"))
        self.assertEqual(recovery_manager.get_state()["state"], "armed")

    def test_unknown_state_in_file_resets_to_idle(self):
        recovery_manager.snap.recovery_path().parent.mkdir(
            parents=True, exist_ok=True)
        recovery_manager.snap.recovery_path().write_text(json.dumps({
            "schema_version": recovery_manager.RECOVERY_SCHEMA_VERSION,
            "state": "bogus_state"}), encoding="utf-8")
        self.assertEqual(recovery_manager.get_state()["state"], "idle")

    def test_concurrent_set_state_stays_consistent(self):
        self._arm()
        results = []

        def worker(i):
            # ARMED -> APPLYING legal; concurrent writers must not
            # corrupt the file or produce an impossible persisted state
            results.append(recovery_manager.set_state(
                RecoveryState.APPLYING))

        threads = [threading.Thread(target=worker, args=(i,))
                   for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        data = json.loads(
            recovery_manager.snap.recovery_path().read_text(
                encoding="utf-8"))
        self.assertIn(data["state"],
                      {s.value for s in RecoveryState})
        # at least one write landed
        self.assertTrue(any(results) or data["state"] == "armed")


# ---------------------------------------------------------------------------
# D — snapshot restorability assessment
# ---------------------------------------------------------------------------

class TestAssessSnapshot(unittest.TestCase):
    def test_none_snapshot(self):
        r = snapshot.assess_snapshot(None)
        self.assertFalse(r["valid"])
        self.assertIn("missing_or_corrupt", r["reasons"])

    def test_wrong_schema(self):
        s = _snap()
        object.__setattr__(s, "schema_version", 999)
        r = snapshot.assess_snapshot(s)
        self.assertFalse(r["valid"])
        self.assertIn("unsupported_schema", r["reasons"])

    def test_empty_topology(self):
        r = snapshot.assess_snapshot(_snap(topo=_topo([])))
        self.assertTrue(r["valid"])
        self.assertFalse(r["usable"])
        self.assertIn("empty_topology", r["reasons"])

    def test_full_snapshot_usable_and_restorable(self):
        r = snapshot.assess_snapshot(_snap())
        self.assertTrue(r["valid"])
        self.assertTrue(r["usable"])
        self.assertTrue(r["restorable"])
        self.assertEqual(r["stale"], "unknown")   # no live comparison

    def test_missing_geometry_not_restorable(self):
        m = _monitor(w=0, h=0)
        r = snapshot.assess_snapshot(_snap(topo=_topo([m])))
        self.assertTrue(r["usable"])
        self.assertFalse(r["restorable"])
        self.assertTrue(any(x.startswith("missing_geometry")
                            for x in r["reasons"]))

    def test_no_addressable_identity_not_restorable(self):
        m = MonitorInfo(name="X", device_path=None, is_primary=True,
                        left=0, top=0, width=100, height=100,
                        identity=MonitorIdentity(hardware_key=None))
        r = snapshot.assess_snapshot(_snap(topo=_topo([m])))
        self.assertFalse(r["restorable"])
        self.assertTrue(any(x.startswith("no_addressable_identity")
                            for x in r["reasons"]))

    def test_device_path_alone_is_addressable(self):
        m = MonitorInfo(name="X", device_path="\\\\.\\DISPLAY9",
                        is_primary=True, left=0, top=0,
                        width=100, height=100,
                        identity=MonitorIdentity(hardware_key=None,
                                                 confidence=DetectionConfidence.LOW))
        r = snapshot.assess_snapshot(_snap(topo=_topo([m])))
        self.assertTrue(r["restorable"])   # session-scoped but addressable

    def test_stale_classification_vs_live(self):
        snap_obj = _snap(topo=_topo([_monitor(key="hwA")]))
        live_same = _topo([_monitor(key="hwA")])
        live_partial = _topo([_monitor(key="hwA"),
                              _monitor(name="N", key="hwB",
                                       device="\\\\.\\DISPLAY2",
                                       primary=False, left=2000)])
        live_disjoint = _topo([_monitor(name="Z", key="hwZ",
                                        device="\\\\.\\DISPLAY7")])
        self.assertEqual(
            snapshot.assess_snapshot(snap_obj, live_same)["stale"], "current")
        self.assertEqual(
            snapshot.assess_snapshot(snap_obj, live_partial)["stale"],
            "partial")
        self.assertEqual(
            snapshot.assess_snapshot(snap_obj, live_disjoint)["stale"],
            "stale")

    def test_assess_has_no_side_effects(self):
        snapshot.save_snapshot(_snap("fx"))
        before = snapshot.latest_path().read_text(encoding="utf-8")
        snapshot.assess_snapshot(snapshot.load_latest())
        after = snapshot.latest_path().read_text(encoding="utf-8")
        self.assertEqual(before, after)


# ---------------------------------------------------------------------------
# E — fault handling
# ---------------------------------------------------------------------------

class TestFaultHandling(unittest.TestCase):
    def setUp(self):
        _clean()

    def test_missing_directories_load_cleanly(self):
        self.assertIsNone(snapshot.load_latest())
        self.assertEqual(snapshot.list_history(), [])
        self.assertIsNone(snapshot.load_snapshot_by_id("nope"))
        self.assertEqual(recovery_manager.get_state()["state"], "idle")

    def test_corrupt_everything_still_safe(self):
        d = Path(_TMP) / "display_guard"
        (d / "snapshots").mkdir(parents=True, exist_ok=True)
        (d / "snapshots" / "latest.json").write_text("@@@", encoding="utf-8")
        (d / "recovery.json").write_text("###", encoding="utf-8")
        (d / "snapshots" / "history").mkdir(exist_ok=True)
        (d / "snapshots" / "history" / "x.json").write_text(
            "!!!", encoding="utf-8")
        self.assertIsNone(snapshot.load_latest())
        self.assertEqual(snapshot.list_history(), [])
        self.assertEqual(recovery_manager.get_state()["state"], "idle")
        # system still accepts new writes afterwards
        self.assertEqual(snapshot.save_snapshot(_snap("after")),
                         snapshot.SaveStatus.FULL)

    def test_unwritable_target_no_exception(self):
        with mock.patch.object(snapshot, "write_json",
                               side_effect=OSError("disk full")):
            st = snapshot.save_snapshot(_snap("nowrite"))
        self.assertEqual(st, snapshot.SaveStatus.FAILED)

    def test_recovery_write_failure_returns_false(self):
        with mock.patch.object(recovery_manager, "write_json",
                               return_value=False):
            self.assertFalse(recovery_manager.set_state(
                RecoveryState.ARMED, snapshot_id="x"))
            self.assertFalse(recovery_manager.clear_to_idle())

    def test_partial_json_recovery_file_treated_as_idle(self):
        # crash mid-write leaves truncated JSON — atomic_write prevents
        # this in practice, but a hand-corrupted file must not wedge us
        recovery_manager.snap.recovery_path().parent.mkdir(
            parents=True, exist_ok=True)
        recovery_manager.snap.recovery_path().write_text(
            '{"schema_version": 1, "state": "ar', encoding="utf-8")
        self.assertEqual(recovery_manager.get_state()["state"], "idle")

    def test_prepare_rejects_quarantined_snapshot(self):
        snapshot.save_snapshot(_snap("temp"))
        # corrupt the history copy, then quarantine it via a load
        hist = snapshot.history_dir() / "temp.json"
        hist.write_text("corrupt", encoding="utf-8")
        snapshot.load_snapshot_by_id("temp")   # triggers quarantine
        self.assertFalse(
            recovery_manager.prepare_for_future_apply("temp"))
        self.assertEqual(recovery_manager.get_state()["state"], "idle")

    def test_repeated_prepare_after_prune_fails_cleanly(self):
        snapshot.save_snapshot(_snap("ephemeral"))
        self.assertTrue(
            recovery_manager.prepare_for_future_apply("ephemeral"))
        # simulate history pruning removing the referenced snapshot
        for p in snapshot.history_dir().glob("*.json"):
            p.unlink()
        self.assertFalse(recovery_manager.referenced_snapshot_usable())
        d = recovery_manager.describe()
        self.assertEqual(d["state"], "armed")
        self.assertFalse(d["snapshot_usable"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
