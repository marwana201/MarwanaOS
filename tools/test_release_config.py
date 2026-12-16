"""Tests for core.release_config — release configuration model + validation."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_config import (
    CANONICAL_OWNER,
    CANONICAL_REPO,
    ReleaseAssetSpec,
    ReleaseConfig,
    config_from_version_json,
    default_manifest_url,
)


def base_config(**overrides) -> ReleaseConfig:
    data = dict(
        version="1.0.0-beta.6",
        channel="beta",
        source_ref="main",
        source_commit="a" * 40,
        release_notes_path="RELEASE_NOTES.md",
        minimum_version="1.0.0-beta.5",
        architectures=("x64",),
    )
    data.update(overrides)
    return ReleaseConfig(**data)


class TestReleaseConfigValidation(unittest.TestCase):
    def test_valid_config_has_no_errors(self):
        issues = base_config().validate()
        errors = [i for i in issues if i.severity == "error"]
        self.assertEqual(errors, [], msg="\n".join(str(i) for i in errors))

    def test_canonical_defaults(self):
        cfg = base_config()
        self.assertEqual(cfg.repository_owner, CANONICAL_OWNER)
        self.assertEqual(cfg.repository_name, CANONICAL_REPO)
        self.assertIn("marwana201", cfg.resolved_manifest_url)
        self.assertNotIn("marwana20/", cfg.resolved_manifest_url.replace("marwana201/", ""))
        self.assertEqual(cfg.tag_name, "v1.0.0-beta.6")

    def test_default_manifest_url_canonical(self):
        url = default_manifest_url()
        self.assertTrue(url.startswith("https://raw.githubusercontent.com/marwana201/MarwanaOS/main/"))

    def test_invalid_version_rejected(self):
        for bad in ("", "abc", "1.0", "1.0.0.0.1", "beta", "1.0.0-"):
            issues = base_config(version=bad).validate()
            self.assertTrue(any(i.check == "version" and i.severity == "error" for i in issues), bad)

    def test_valid_versions_accepted(self):
        for good in ("1.0.0", "1.0.0-beta.6", "2.3.4-rc.1", "10.20.30+build.5"):
            issues = base_config(version=good).validate()
            self.assertFalse(any(i.check == "version" and i.severity == "error" for i in issues), good)

    def test_invalid_channel_rejected(self):
        issues = base_config(channel="nightly").validate()
        self.assertTrue(any(i.check == "channel" and i.severity == "error" for i in issues))

    def test_stable_channel_accepted(self):
        issues = base_config(channel="stable", version="1.0.0", minimum_version=None).validate()
        self.assertFalse(any(i.check == "channel" and i.severity == "error" for i in issues))

    def test_minimum_version_must_be_older(self):
        issues = base_config(minimum_version="1.0.0-beta.7").validate()
        self.assertTrue(any(i.check == "minimum_version" and i.severity == "error" for i in issues))
        issues = base_config(minimum_version="1.0.0-beta.6").validate()
        self.assertTrue(any(i.check == "minimum_version" and i.severity == "error" for i in issues))

    def test_minimum_version_invalid_semver(self):
        issues = base_config(minimum_version="not-a-version").validate()
        self.assertTrue(any(i.check == "minimum_version" and i.severity == "error" for i in issues))

    def test_unsupported_architecture_rejected(self):
        issues = base_config(architectures=("x64", "mips")).validate()
        self.assertTrue(any(i.check == "architectures" and i.severity == "error" for i in issues))

    def test_duplicate_architecture_rejected(self):
        issues = base_config(architectures=("x64", "x64")).validate()
        self.assertTrue(any(i.check == "architectures" and i.severity == "error" for i in issues))

    def test_arm64_alias_allowed(self):
        issues = base_config(architectures=("x64", "arm64")).validate()
        self.assertFalse(any(i.check == "architectures" and i.severity == "error" for i in issues))

    def test_http_download_url_rejected(self):
        issues = base_config(download_base_url="http://example.com/assets/").validate()
        self.assertTrue(any(i.check == "download_base_url" and i.severity == "error" for i in issues))

    def test_malformed_url_rejected(self):
        issues = base_config(manifest_url="not a url").validate()
        self.assertTrue(any(i.check == "manifest_url" and i.severity == "error" for i in issues))

    def test_legacy_owner_warns_not_errors(self):
        issues = base_config(repository_owner="marwana20").validate()
        self.assertFalse(any(i.severity == "error" for i in issues))
        self.assertTrue(any(i.check == "repository_owner" and i.severity == "warning" for i in issues))

    def test_missing_source_commit_warns(self):
        issues = base_config(source_commit="").validate()
        self.assertTrue(any(i.check == "source_commit" and i.severity == "warning" for i in issues))

    def test_bad_source_commit_rejected(self):
        issues = base_config(source_commit="xyz").validate()
        self.assertTrue(any(i.check == "source_commit" and i.severity == "error" for i in issues))

    def test_release_notes_missing_file_rejected(self):
        issues = base_config(release_notes_path="DOES_NOT_EXIST.md").validate()
        self.assertTrue(any(i.check == "release_notes_path" and i.severity == "error" for i in issues))

    def test_release_notes_traversal_rejected(self):
        issues = base_config(release_notes_path="../outside.md").validate()
        self.assertTrue(any(i.check == "release_notes_path" and i.severity == "error" for i in issues))

    def test_signing_key_inside_repo_rejected(self):
        issues = base_config(signing_key_path=str(PROJECT_ROOT / "fake.key")).validate()
        self.assertTrue(any(i.check == "signing_key_path" and i.severity == "error" for i in issues))

    def test_workspace_inside_repo_warns(self):
        issues = base_config(workspace_root=str(PROJECT_ROOT / "release-work")).validate()
        self.assertFalse(any(i.severity == "error" for i in issues))
        self.assertTrue(any(i.check == "workspace_root" and i.severity == "warning" for i in issues))

    def test_is_valid_property(self):
        self.assertTrue(base_config().is_valid)
        self.assertFalse(base_config(version="bogus").is_valid)


class TestReleaseConfigSerialization(unittest.TestCase):
    def test_json_round_trip(self):
        cfg = base_config(
            assets=(ReleaseAssetSpec(path="dist/MarwanaOS.zip", architecture="x64", role="app"),),
            download_base_url="https://github.com/marwana201/MarwanaOS/releases/download/v1.0.0-beta.6/",
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            cfg.save(path)
            loaded = ReleaseConfig.load(path)
            data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(loaded.to_dict(), cfg.to_dict())
        self.assertEqual(data["repository_owner"], "marwana201")

    def test_from_dict_rejects_non_object(self):
        with self.assertRaises(ValueError):
            ReleaseConfig.from_dict(["not", "a", "dict"])

    def test_seed_from_version_json(self):
        cfg = config_from_version_json(PROJECT_ROOT)
        self.assertEqual(cfg.version, json.loads(
            (PROJECT_ROOT / "version.json").read_text(
                encoding="utf-8"))["version"])
        self.assertEqual(cfg.release_notes_path, "RELEASE_NOTES.md")


if __name__ == "__main__":
    unittest.main()
