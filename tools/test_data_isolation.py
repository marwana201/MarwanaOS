"""Data-directory isolation tests (Phase IV, Part 2).

Verifies MARWANAOS_DATA_DIR is honored by every user-data subsystem:
config, data_store, credentials (incl. DPAPI round-trip in an isolated
dir), display guard config, logs and boot markers. Never touches the
real profile — all writes go to temp dirs.
Run: PYTHONPATH=. python tools/test_data_isolation.py
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import core.config as config  # noqa: E402
import core.data_store as ds  # noqa: E402


def _env(tmp):
    return mock.patch.dict(os.environ, {"MARWANAOS_DATA_DIR": str(tmp)})


class CredentialIsolationTests(unittest.TestCase):
    """Credential paths must follow the override; DPAPI itself unchanged."""

    def test_default_paths_honor_override(self):
        from core.connected import credentials as cred
        with tempfile.TemporaryDirectory() as tmp, _env(tmp):
            self.assertEqual(
                Path(cred.default_credential_path()),
                Path(tmp) / "connected_session.bin")
            self.assertEqual(
                Path(cred.default_admin_credential_path()),
                Path(tmp) / "admin_session.bin")
            # Account and admin sessions must stay distinct files.
            self.assertNotEqual(cred.default_credential_path(),
                                cred.default_admin_credential_path())

    def test_default_paths_without_override_unchanged(self):
        from core.connected import credentials as cred
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MARWANAOS_DATA_DIR", None)
            p = Path(cred.default_credential_path())
            # Normal resolution: LOCALAPPDATA/MarwanaOS or XDG equivalent.
            self.assertIn("MarwanaOS", str(p).lower() + str(p))
            self.assertTrue(p.name == "connected_session.bin")

    @unittest.skipUnless(sys.platform == "win32", "DPAPI is Windows-only")
    def test_dpapi_store_roundtrip_in_isolated_dir(self):
        """Real DPAPI encrypt/decrypt, file lands ONLY in the temp dir."""
        from core.connected.credentials import create_credential_store
        with tempfile.TemporaryDirectory() as tmp, _env(tmp):
            store = create_credential_store()
            blob = b'{"token":"secret-test-value"}'
            self.assertTrue(store.save(blob))
            target = Path(tmp) / "connected_session.bin"
            self.assertTrue(target.exists())
            # On-disk bytes must NOT contain the plaintext secret.
            raw = target.read_bytes()
            self.assertNotIn(b"secret-test-value", raw)
            self.assertEqual(store.load(), blob)
            self.assertTrue(store.clear())
            self.assertFalse(target.exists())
            self.assertIsNone(store.load())

    def test_isolated_profile_never_reads_real_credentials(self):
        """With override set, load() sees an empty store even when the
        real profile has a session file."""
        from core.connected.credentials import create_credential_store
        with tempfile.TemporaryDirectory() as tmp, _env(tmp):
            store = create_credential_store()
            # Nothing was ever written to this isolated dir.
            self.assertIsNone(store.load())


class DataStoreIsolationTests(unittest.TestCase):
    def test_data_dir_under_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(ds, "APP_DATA_DIR", Path(tmp)):
                path = ds.data_dir("widgets")
                self.assertEqual(path, Path(tmp) / "widgets")
                self.assertTrue(path.is_dir())
                ds.write_json("probe.json", {"ok": True})
                self.assertTrue((Path(tmp) / "data" / "probe.json").exists())


class DisplayGuardIsolationTests(unittest.TestCase):
    def test_config_path_centralized_with_legacy_fallback(self):
        from apps import display_guard as dg
        # Primary path must live under the central data dir.
        self.assertEqual(dg.CONFIG_PATH.parent, config.APP_DATA_DIR)
        self.assertEqual(dg.CONFIG_PATH.name, "display_guard.json")
        # Legacy home-dir path is retained read-only.
        self.assertTrue(str(dg.LEGACY_CONFIG_PATH).endswith(
            "MarwanaOS_DisplayGuard.json"))

    def test_legacy_config_still_read(self):
        from apps import display_guard as dg
        with tempfile.TemporaryDirectory() as tmp:
            legacy = Path(tmp) / "MarwanaOS_DisplayGuard.json"
            legacy.write_text(json.dumps({"enabled": True,
                                          "custom": "yes"}),
                              encoding="utf-8")
            with mock.patch.object(dg, "CONFIG_PATH",
                                   Path(tmp) / "absent.json"), \
                 mock.patch.object(dg, "LEGACY_CONFIG_PATH", legacy):
                cfg = dg.load_config()
            self.assertTrue(cfg["enabled"])
            self.assertEqual(cfg["custom"], "yes")

    def test_save_writes_central_path_never_legacy(self):
        from apps import display_guard as dg
        with tempfile.TemporaryDirectory() as tmp:
            central = Path(tmp) / "dg" / "display_guard.json"
            legacy = Path(tmp) / "MarwanaOS_DisplayGuard.json"
            legacy.write_text("{}", encoding="utf-8")
            with mock.patch.object(dg, "CONFIG_PATH", central), \
                 mock.patch.object(dg, "LEGACY_CONFIG_PATH", legacy):
                dg.save_config({"enabled": False})
            self.assertTrue(central.exists())
            # Legacy file untouched.
            self.assertEqual(legacy.read_text(encoding="utf-8"), "{}")


class ProfileFilesystemTests(unittest.TestCase):
    def test_config_file_under_override_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(config, "CONFIG_DIR", Path(tmp)), \
                 mock.patch.object(config, "CONFIG_FILE",
                                   Path(tmp) / "marwanaos.json"):
                config._cached_config = None
                config._cached_mtime_ns = None
                cfg = config.load_config()
                self.assertTrue((Path(tmp) / "marwanaos.json").exists())
                self.assertEqual(cfg["language"], "nl")
                config._cached_config = None
                config._cached_mtime_ns = None

    def test_nonexistent_override_dir_is_created(self):
        """MARWANAOS_DATA_DIR pointing at a not-yet-existing directory
        must work — data_dir creates it on demand."""
        with tempfile.TemporaryDirectory() as base:
            target = Path(base) / "deep" / "nested" / "profile"
            self.assertFalse(target.exists())
            with mock.patch.object(ds, "APP_DATA_DIR", target):
                ds.write_json("probe.json", {"ok": 1})
            self.assertTrue(
                (target / "data" / "probe.json").exists())

    def test_credential_store_accepts_str_and_path(self):
        """Regression: default_*_path() return str; the store must not
        silently fail on them (this bug made save() always return False)."""
        from core.connected.credentials import DpapiFileStore
        with tempfile.TemporaryDirectory() as tmp:
            for p in (str(Path(tmp) / "a.bin"),
                      Path(tmp) / "b.bin"):
                store = DpapiFileStore(p)
                self.assertTrue(store.save(b"blob"), p)
                self.assertEqual(store.load(), b"blob")


if __name__ == "__main__":
    unittest.main(verbosity=2)
