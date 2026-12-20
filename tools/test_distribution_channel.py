"""Tests for core.distribution_channel (MS-06b)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import distribution_channel as dc  # noqa: E402


def _no_package(monkey_family=(False, "")):
    return mock.patch.object(dc, "_package_family_name",
                             return_value=monkey_family)


class TestChannelDetection(unittest.TestCase):
    def test_unpacked_defaults_to_github(self):
        with _no_package(), mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(dc.ENV_CHANNEL, None)
            self.assertEqual(dc.detect_distribution_channel(), "github")
            self.assertTrue(dc.updater_permitted())

    def test_packaged_matching_family_is_store(self):
        with _no_package((True, "MarwanaOS_abc123def")), \
                mock.patch.dict(os.environ,
                                {"MARWANAOS_STORE_PACKAGE_FAMILY":
                                 "MarwanaOS_abc123def"}):
            self.assertEqual(dc.detect_distribution_channel(), "store")
            self.assertFalse(dc.updater_permitted())

    def test_foreign_packaged_process_is_not_our_package(self):
        # A Store-installed Python hosting a source checkout reports a
        # packaged family that is NOT MarwanaOS — it must not trigger the
        # packaged fail-closed path (updater stays available for the
        # unpackaged source-run install).
        with _no_package((True, "PythonSoftwareFoundation.Python.3.13_abc")), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(dc.ENV_CHANNEL, None)
            self.assertEqual(dc.detect_distribution_channel(), "github")
            self.assertTrue(dc.updater_permitted())

    def test_marwanaos_packaged_unexpected_family_is_unknown(self):
        with _no_package((True, "MarwanaOS_differentpublisherhash")), \
                mock.patch.dict(os.environ,
                                {"MARWANAOS_STORE_PACKAGE_FAMILY":
                                 "MarwanaOS_abc123def"}):
            self.assertEqual(dc.detect_distribution_channel(), "unknown")
            self.assertFalse(dc.updater_permitted())

    def test_packaged_without_configured_family_is_unknown(self):
        # Until the publisher is registered the expected family is unknown;
        # every packaged install must fail closed.
        with _no_package((True, "MarwanaOS_anything")), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MARWANAOS_STORE_PACKAGE_FAMILY", None)
            os.environ.pop(dc.ENV_CHANNEL, None)
            # Ensure release-config has no store.package_family.
            with mock.patch.object(dc, "_expected_store_family",
                                   return_value=""):
                self.assertEqual(dc.detect_distribution_channel(), "unknown")
                self.assertFalse(dc.updater_permitted())

    def test_env_store_claim_unpacked_is_contradictory_unknown(self):
        with _no_package(), mock.patch.dict(
                os.environ, {dc.ENV_CHANNEL: "store"}):
            self.assertEqual(dc.detect_distribution_channel(), "unknown")
            self.assertFalse(dc.updater_permitted())

    def test_env_github_unpacked_is_github(self):
        with _no_package(), mock.patch.dict(
                os.environ, {dc.ENV_CHANNEL: "github"}):
            self.assertEqual(dc.detect_distribution_channel(), "github")
            self.assertTrue(dc.updater_permitted())

    def test_marker_store_unpacked_is_unknown(self):
        with tempfile.TemporaryDirectory() as td, _no_package(), \
                mock.patch.dict(os.environ,
                                {"MARWANAOS_DATA_DIR": td}):
            Path(td, dc.MARKER_NAME).write_text("store", encoding="utf-8")
            os.environ.pop(dc.ENV_CHANNEL, None)
            self.assertEqual(dc.detect_distribution_channel(), "unknown")

    def test_marker_github_unpacked_is_github(self):
        with tempfile.TemporaryDirectory() as td, _no_package(), \
                mock.patch.dict(os.environ,
                                {"MARWANAOS_DATA_DIR": td}):
            Path(td, dc.MARKER_NAME).write_text("github", encoding="utf-8")
            os.environ.pop(dc.ENV_CHANNEL, None)
            self.assertEqual(dc.detect_distribution_channel(), "github")

    def test_updater_permitted_explicit_channels(self):
        self.assertTrue(dc.updater_permitted("github"))
        self.assertFalse(dc.updater_permitted("store"))
        self.assertFalse(dc.updater_permitted("unknown"))
        self.assertFalse(dc.updater_permitted("bogus"))


if __name__ == "__main__":
    unittest.main()
