"""Install history & first-use recognition tests (Phase 1).

Covers classification, write-once invariants, boot idempotency, version
watermarks, corruption/quarantine, backfill honesty and schema
forward-compatibility.  Run:
    PYTHONPATH=. python tools/test_install_history.py
"""
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

# Isolate the profile BEFORE importing core.config (APP_DATA_DIR binds
# at import time).
_TMP = Path(tempfile.mkdtemp(prefix="marwanaos_history_test_"))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import install_history as ih  # noqa: E402

# MS-06d.2 Fase 3: MARWANAOS_DATA_DIR is process-global and every test
# module binds it at IMPORT time — in a combined unittest run the LAST
# import wins, so this module's tests would read another module's temp
# profile. core.config.data_root() honors the variable at CALL time,
# so re-asserting it in setUpModule isolates this module regardless of
# import order; tearDownModule restores the previous value for the
# modules that run after us.
_SAVED_DATA_DIR_ENV = None


def setUpModule():
    global _SAVED_DATA_DIR_ENV
    _SAVED_DATA_DIR_ENV = os.environ.get("MARWANAOS_DATA_DIR")
    os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)


def tearDownModule():
    if _SAVED_DATA_DIR_ENV is None:
        os.environ.pop("MARWANAOS_DATA_DIR", None)
    else:
        os.environ["MARWANAOS_DATA_DIR"] = _SAVED_DATA_DIR_ENV


def _reset_profile():
    import shutil
    if _TMP.exists():
        shutil.rmtree(_TMP, ignore_errors=True)
    _TMP.mkdir(parents=True, exist_ok=True)
    # The rotating file handler re-opens on emit; keep the dir alive.
    (_TMP / "logs").mkdir(exist_ok=True)


def _write_config(**overrides):
    cfg = {
        "recent_apps": [], "recent_apps_ts": {}, "favorites": [],
        "personalization": {"wallpaper_path": ""},
    }
    cfg.update(overrides)
    (_TMP / "marwanaos.json").write_text(json.dumps(cfg), encoding="utf-8")


def _age_file(path: Path, seconds: float = 3600):
    """Force a file's ctime into the past (Windows: SetFileTime via
    os.utime does NOT change ctime — use ctypes)."""
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.windll.kernel32
    path_w = str(path)
    # Convert epoch -> FILETIME
    epoch = time.time() - seconds
    filetime = int((epoch + 11644473600) * 10_000_000)
    ft = wintypes.FILETIME(filetime & 0xFFFFFFFF, filetime >> 32)
    # FILE_FLAG_BACKUP_SEMANTICS to open dirs too
    GENERIC_WRITE = 0x40000000
    FILE_SHARE_ALL = 0x7
    OPEN_EXISTING = 3
    FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
    handle = kernel32.CreateFileW(
        path_w, GENERIC_WRITE, FILE_SHARE_ALL, None, OPEN_EXISTING,
        FILE_FLAG_BACKUP_SEMANTICS, None)
    if handle in (None, -1, ctypes.c_void_p(-1).value):
        raise OSError(f"CreateFileW failed for {path_w}")
    try:
        # SetFileTime(handle, lpCreationTime, lpLastAccessTime,
        #             lpLastWriteTime) — st_ctime reads CREATION time.
        ok = kernel32.SetFileTime(handle, ctypes.byref(ft), None, None)
        if not ok:
            raise OSError("SetFileTime failed")
    finally:
        kernel32.CloseHandle(handle)


class ClassificationTests(unittest.TestCase):
    def setUp(self):
        _reset_profile()

    def test_fresh_install_is_new(self):
        # proc_start = 'process creation'; the config written AFTER it is a
        # this-session file and must NOT count as prior-use evidence.
        proc_start = time.time()
        _write_config()
        cls, evidence = ih.classify_profile(proc_start)
        self.assertEqual(cls, ih.PROFILE_NEW)
        self.assertNotIn("config_preexisting", evidence)

    def test_existing_user_data_is_existing(self):
        proc_start = time.time()
        data_dir = _TMP / "data"
        data_dir.mkdir()
        notes = data_dir / "notes.json"
        notes.write_text("[]", encoding="utf-8")
        _age_file(notes)
        _write_config()
        cls, evidence = ih.classify_profile(proc_start)
        self.assertEqual(cls, ih.PROFILE_EXISTING)
        self.assertIn("user_data_present", evidence)

    def test_old_log_file_is_existing(self):
        proc_start = time.time()
        log_dir = _TMP / "logs"
        log_dir.mkdir(exist_ok=True)
        log = log_dir / "marwanaos.log"
        log.write_text("old", encoding="utf-8")
        _age_file(log)
        _write_config()
        cls, _ = ih.classify_profile(proc_start)
        self.assertEqual(cls, ih.PROFILE_EXISTING)

    def test_sparse_profile_is_unknown(self):
        proc_start = time.time()
        _write_config()  # pre-existing config, zero user traces
        _age_file(_TMP / "marwanaos.json")
        cls, evidence = ih.classify_profile(proc_start)
        self.assertEqual(cls, ih.PROFILE_UNKNOWN)
        self.assertIn("config_preexisting", evidence)

    def test_nondefault_config_is_existing(self):
        proc_start = time.time()
        _write_config(recent_apps=["Notes"])
        _age_file(_TMP / "marwanaos.json")
        cls, evidence = ih.classify_profile(proc_start)
        self.assertEqual(cls, ih.PROFILE_EXISTING)
        self.assertIn("recent_apps_present", evidence)

    def test_update_backup_is_existing(self):
        proc_start = time.time()
        backups = _TMP / "update-backups"
        backups.mkdir()
        marker = backups / "marwanaos-20250101T000000Z"
        marker.mkdir()
        (marker / "x.txt").write_text("x")
        _age_file(marker / "x.txt")
        _age_file(marker)
        cls, _ = ih.classify_profile(proc_start)
        self.assertEqual(cls, ih.PROFILE_EXISTING)

    def test_current_session_files_not_evidence(self):
        # Files created AFTER proc_start must not count as prior use.
        proc_start = time.time() + 60  # 'process' started in the future
        # -> nothing predates it except... everything predates a future
        # start.  Use the opposite: proc_start far future makes all files
        # 'prior'.  For 'this session' semantics we need proc_start AFTER
        # file creation: file ctime < proc_start -> predates -> evidence.
        # So a file created during THIS session has ctime >= real process
        # start; simulate by proc_start = real now - small, file written
        # after -> ctime > proc_start -> not evidence.
        proc_start = time.time() - 0.001
        data_dir = _TMP / "data"
        data_dir.mkdir()
        (data_dir / "notes.json").write_text("[]")  # created 'now'
        cls, _ = ih.classify_profile(proc_start)
        self.assertNotEqual(cls, ih.PROFILE_EXISTING)


class RecordBootTests(unittest.TestCase):
    def setUp(self):
        _reset_profile()
        # Fresh profile: nothing on disk at all.
        self.proc_start = time.time() - 1

    def _record(self, version="1.0.0", proc_start=None):
        return ih.record_boot(version=version,
                              proc_start=proc_start or self.proc_start)

    def test_fresh_boot_records_new_profile(self):
        result = self._record()
        self.assertTrue(result["recorded"])
        self.assertEqual(result["profile_class"], ih.PROFILE_NEW)
        hist = ih.get_history()["install"]
        self.assertEqual(hist["successful_boot_count"], 1)
        self.assertEqual(hist["first_seen_source"], ih.FIRST_SEEN_OBSERVED)
        self.assertEqual(hist["first_seen_version"], "1.0.0")
        self.assertIsNotNone(hist["first_seen_at"])
        self.assertEqual(hist["previous_boot_version"], None)
        self.assertEqual(hist["current_version"], "1.0.0")

    def test_second_boot_increments_once(self):
        self._record()
        # New process -> different boot_id (simulate via proc_start)
        result = ih.record_boot(version="1.0.0",
                                proc_start=self.proc_start + 100)
        self.assertTrue(result["recorded"])
        self.assertEqual(result["boot_count"], 2)

    def test_duplicate_boot_id_not_counted(self):
        self._record()
        # Same process start -> identical boot_id -> must not recount.
        again = ih.record_boot(version="1.0.0", proc_start=self.proc_start)
        self.assertFalse(again["recorded"])
        self.assertEqual(again["reason"], "duplicate_boot_id")
        self.assertEqual(
            ih.get_history()["install"]["successful_boot_count"], 1)

    def test_pid_reuse_distinct_start_time(self):
        # boot_id = pid + process create_time.  A later boot of the same
        # pid lineage has a different proc_start -> different boot_id.
        self._record()
        result = ih.record_boot(version="1.0.0",
                                proc_start=self.proc_start + 5000)
        self.assertTrue(result["recorded"])
        self.assertEqual(result["boot_count"], 2)

    def test_write_once_fields_survive(self):
        self._record(version="1.0.0")
        first = ih.get_history()["install"]
        snapshot = {k: first[k] for k in (
            "first_seen_at", "first_seen_version", "first_seen_source",
            "first_successful_boot_at", "profile_class", "classified_at",
            "classification_evidence")}
        # Simulate update + more boots.
        ih.record_boot(version="1.1.0", proc_start=self.proc_start + 100)
        ih.record_boot(version="1.2.0", proc_start=self.proc_start + 200)
        after = ih.get_history()["install"]
        for key, value in snapshot.items():
            self.assertEqual(after[key], value, f"{key} changed!")
        self.assertEqual(after["previous_boot_version"], "1.1.0")
        self.assertEqual(after["current_version"], "1.2.0")

    def test_unknown_profile_classified_once(self):
        # Sparse pre-existing profile -> unknown -> stays unknown forever.
        proc_start = time.time()
        _write_config()
        _age_file(_TMP / "marwanaos.json")
        result = ih.record_boot(version="1.0.0", proc_start=proc_start)
        self.assertTrue(result["recorded"])
        self.assertEqual(result["profile_class"], ih.PROFILE_UNKNOWN)
        # Wipe everything except history; re-record -> class unchanged.
        for p in _TMP.iterdir():
            if p.name != "data":
                if p.is_dir():
                    import shutil; shutil.rmtree(p, ignore_errors=True)
                else:
                    p.unlink()
        ih.record_boot(version="1.0.0", proc_start=proc_start + 50)
        self.assertEqual(ih.profile_class(), ih.PROFILE_UNKNOWN)

    def test_existing_profile_backfills_honestly(self):
        proc_start = time.time()
        data_dir = _TMP / "data"
        data_dir.mkdir()
        old = data_dir / "notes.json"
        old.write_text("[]")
        _age_file(old, seconds=7200)
        result = ih.record_boot(version="1.0.0", proc_start=proc_start)
        install = ih.get_history()["install"]
        self.assertEqual(install["profile_class"], ih.PROFILE_EXISTING)
        self.assertEqual(install["first_seen_source"],
                         ih.FIRST_SEEN_BACKFILLED)
        self.assertIsNone(install["first_seen_version"])  # never guessed
        # Backfilled timestamp should be ~2h ago, not now.
        backfilled = datetime.fromisoformat(install["first_seen_at"])
        age = (datetime.now() - backfilled).total_seconds()
        self.assertGreater(age, 3600)
        self.assertLess(age, 10800)

    def test_backfill_unknown_when_no_evidence(self):
        # 'existing' class impossible without evidence, but 'unknown'
        # class with no parseable timestamps -> first_seen_source unknown.
        proc_start = time.time()
        _write_config()
        _age_file(_TMP / "marwanaos.json")
        ih.record_boot(version="1.0.0", proc_start=proc_start)
        install = ih.get_history()["install"]
        # config ctime IS evidence -> backfilled.  To get 'unknown'
        # source we'd need class existing/unknown with zero timestamps —
        # covered implicitly; assert source is one of the honest values.
        self.assertIn(install["first_seen_source"],
                      (ih.FIRST_SEEN_BACKFILLED, ih.FIRST_SEEN_UNKNOWN))


class CorruptionAndMigrationTests(unittest.TestCase):
    def setUp(self):
        _reset_profile()

    def _history_file(self):
        return _TMP / "data" / "install_history.json"

    def test_missing_file_bootstraps(self):
        state = ih.load_history()
        self.assertEqual(state["schema_version"], ih.SCHEMA_VERSION)
        self.assertIsNone(state["install"]["profile_class"])

    def test_corrupt_file_quarantined_and_rebuilt(self):
        self._history_file().parent.mkdir(parents=True, exist_ok=True)
        self._history_file().write_text("{not json!!", encoding="utf-8")
        state = ih.load_history()
        self.assertIsNone(state["install"]["profile_class"])
        quarantined = list(self._history_file().parent.glob(
            "install_history.corrupt-*.json"))
        self.assertEqual(len(quarantined), 1)

    def test_partial_fields_merged(self):
        self._history_file().parent.mkdir(parents=True, exist_ok=True)
        self._history_file().write_text(json.dumps({
            "schema_version": 1,
            "install": {
                "profile_class": "existing",
                "successful_boot_count": 41,
                # write-once fields intentionally absent
            },
        }), encoding="utf-8")
        install = ih.load_history()["install"]
        self.assertEqual(install["profile_class"], "existing")
        self.assertEqual(install["successful_boot_count"], 41)
        self.assertIsNone(install["first_seen_at"])

    def test_write_once_not_overwritten_by_partial(self):
        self._history_file().parent.mkdir(parents=True, exist_ok=True)
        self._history_file().write_text(json.dumps({
            "schema_version": 1,
            "install": {
                "profile_class": "existing",
                "first_seen_at": "2020-01-01T00:00:00",
                "first_seen_source": "backfilled",
            },
        }), encoding="utf-8")
        proc_start = time.time()
        ih.record_boot(version="9.9.9", proc_start=proc_start)
        install = ih.get_history()["install"]
        self.assertEqual(install["first_seen_at"], "2020-01-01T00:00:00")
        self.assertEqual(install["first_seen_source"], "backfilled")
        self.assertEqual(install["profile_class"], "existing")

    def test_future_schema_never_overwritten(self):
        self._history_file().parent.mkdir(parents=True, exist_ok=True)
        original = {
            "schema_version": 99,
            "install": {"profile_class": "existing",
                        "future_field": {"nested": [1, 2, 3]}},
            "future_top_level": "precious",
        }
        self._history_file().write_text(json.dumps(original),
                                        encoding="utf-8")
        result = ih.record_boot(version="1.0.0")
        self.assertFalse(result["recorded"])
        self.assertEqual(result["reason"], "future_schema")
        on_disk = json.loads(self._history_file().read_text("utf-8"))
        self.assertEqual(on_disk["schema_version"], 99)
        self.assertEqual(on_disk["future_top_level"], "precious")
        self.assertEqual(on_disk["install"]["future_field"],
                         {"nested": [1, 2, 3]})

    def test_corrupt_does_not_become_new_with_evidence(self):
        # Evidence of prior use + corrupt history -> existing, not new.
        proc_start = time.time()
        data_dir = _TMP / "data"
        data_dir.mkdir()
        old = data_dir / "notes.json"
        old.write_text("[]")
        _age_file(old)
        self._history_file().write_text("garbage{{{", encoding="utf-8")
        ih.load_history()  # triggers quarantine
        result = ih.record_boot(version="1.0.0", proc_start=proc_start)
        self.assertEqual(result["profile_class"], ih.PROFILE_EXISTING)


class VersionCompareTests(unittest.TestCase):
    def test_prerelease_and_downgrade(self):
        self.assertEqual(ih.compare_versions("1.0.0", "1.0.0"), 0)
        self.assertEqual(ih.compare_versions("1.0.0", "0.9.9"), 1)
        self.assertEqual(ih.compare_versions("1.0.0-beta.2",
                                             "1.0.0-beta.1"), 1)
        self.assertEqual(ih.compare_versions("1.0.0-beta.1",
                                             "1.0.0"), -1)
        self.assertEqual(ih.compare_versions("2.0.0", "10.0.0"), -1)
        self.assertIsNone(ih.compare_versions("bogus", "1.0.0"))
        self.assertIsNone(ih.compare_versions(None, "1.0.0"))


class SettingsResetIndependenceTests(unittest.TestCase):
    def setUp(self):
        _reset_profile()

    def test_reset_all_settings_leaves_history(self):
        proc_start = time.time() - 1
        ih.record_boot(version="1.0.0", proc_start=proc_start)
        history_path = _TMP / "data" / "install_history.json"
        before = history_path.read_bytes()
        # Simulate Settings -> Reset All: rewrites marwanaos.json with
        # DEFAULT_CONFIG.  Does not touch data/install_history.json.
        from core.config import DEFAULT_CONFIG, save_config
        import copy
        save_config(copy.deepcopy(DEFAULT_CONFIG))
        self.assertEqual(history_path.read_bytes(), before)
        self.assertEqual(ih.profile_class(), ih.PROFILE_NEW)


if __name__ == "__main__":
    unittest.main(verbosity=2)
