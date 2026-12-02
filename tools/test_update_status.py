"""Tests for Update Manager Phase-A status metadata (no network)."""

from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import core.auto_update as au_mod
from core.auto_update import UpdateCheckStatus, auto_update_service


class TestUpdateCheckStatus(unittest.TestCase):
    def test_defaults(self):
        st = UpdateCheckStatus(
            checked_at="2026-01-01T00:00:00", current_version="1.0.0",
            latest_version=None, is_available=False)
        self.assertIsNone(st.manifest_verified)
        self.assertIsNone(st.channel)
        self.assertEqual(st.release_notes, "")
        self.assertIsNone(st.error_message)

    def test_fields_settable(self):
        st = UpdateCheckStatus(
            checked_at="t", current_version="1.0.0", latest_version="1.1.0",
            is_available=True, manifest_verified=True, channel="beta",
            release_notes="notes")
        self.assertTrue(st.manifest_verified)
        self.assertEqual(st.channel, "beta")


class TestLegacyCheckMarksUnsigned(unittest.TestCase):
    def test_legacy_status_manifest_verified_false(self):
        svc = auto_update_service
        with mock.patch.object(au_mod, "get_latest_version", return_value="9.9.9"):
            status = svc._check_legacy("1.0.0")
        self.assertFalse(status.manifest_verified)
        self.assertTrue(status.is_available)
        self.assertEqual(status.latest_version, "9.9.9")

    def test_legacy_status_error_path(self):
        svc = auto_update_service
        with mock.patch.object(au_mod, "get_latest_version", return_value=None):
            status = svc._check_legacy("1.0.0")
        self.assertFalse(status.manifest_verified)
        self.assertFalse(status.is_available)
        self.assertIsNotNone(status.error_message)

    def test_install_update_requires_available(self):
        # No last status -> cannot install (no auto-install path)
        with mock.patch.object(auto_update_service, "_last_status", None):
            self.assertFalse(auto_update_service.install_update())


if __name__ == "__main__":
    unittest.main()
