"""Tests for core.release_preview — preview model, JSON, readiness, secrets."""

import json
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_preview import (
    DRY_RUN_DISCLAIMER,
    OPERATIONS_NEVER_PERFORMED,
    PreviewArtifact,
    PreviewReadiness,
    ReleasePreview,
)


def make_preview(**overrides) -> ReleasePreview:
    base = dict(
        workflow_id="wf-test",
        version="1.0.0",
        channel="stable",
        repository="marwana201/MarwanaOS",
        source_ref="main",
        source_commit="a" * 40,
        architectures=["x64"],
        release_notes_summary="# Notes",
        minimum_version="0.9.0",
        download_base_url="https://github.com/marwana201/MarwanaOS/releases",
        manifest_url="https://example.test/updater_manifest.json",
        artifacts=[
            PreviewArtifact(role="app_package", filename="MarwanaOS-1.0.0-win-x64.zip",
                            path="C:/tmp/a.zip", size_bytes=123, sha256="b" * 64,
                            architecture="x64", validation_status="pass"),
        ],
        installer=PreviewArtifact(role="installer", filename="MarwanaOS-Setup-1.0.0-win-x64.exe",
                                  path="C:/tmp/i.exe", size_bytes=456, sha256="c" * 64,
                                  validation_status="pass"),
        manifest_candidate={"version": "1.0.0", "assets": [{"filename": "a.zip"}]},
        validation_summary={"PASS": 10, "WARNING": 1, "FAIL": 0, "SKIPPED": 2},
        readiness=PreviewReadiness.READY_FOR_REVIEW,
        generated_at="2026-12-03T00:00:00+00:00",
    )
    base.update(overrides)
    return ReleasePreview(**base)


class TestPreviewModel(unittest.TestCase):
    def test_to_dict_has_disclaimer_and_no_published_state(self):
        data = make_preview().to_dict()
        self.assertEqual(data["disclaimer"], DRY_RUN_DISCLAIMER)
        self.assertIn("NOTHING HAS BEEN PUBLISHED", data["disclaimer"])
        self.assertNotIn("PUBLISHED", data["readiness"])
        self.assertNotIn("RELEASED", data["readiness"])

    def test_json_serializable_roundtrip(self):
        text = make_preview().to_json()
        data = json.loads(text)
        self.assertEqual(data["version"], "1.0.0")
        self.assertEqual(data["installer"]["role"], "installer")
        self.assertEqual(len(data["artifacts"]), 1)

    def test_write_creates_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "nested" / "preview.json"
            make_preview().write(target)
            self.assertTrue(target.is_file())
            data = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(data["workflow_id"], "wf-test")

    def test_installer_separate_from_app_artifacts(self):
        data = make_preview().to_dict()
        app_roles = {a["role"] for a in data["artifacts"]}
        self.assertNotIn("installer", app_roles)
        self.assertEqual(data["installer"]["filename"], "MarwanaOS-Setup-1.0.0-win-x64.exe")

    def test_operations_not_performed_lists_safety(self):
        ops = " ".join(OPERATIONS_NEVER_PERFORMED).lower()
        for keyword in ("github", "tag", "manifest", "sign", "build", "install"):
            self.assertIn(keyword, ops)

    def test_blocked_readiness(self):
        p = make_preview(readiness=PreviewReadiness.BLOCKED,
                         blocking_issues=["validation: x failed"])
        self.assertEqual(p.to_dict()["readiness"], "BLOCKED")
        self.assertEqual(p.to_dict()["blocking_issues"], ["validation: x failed"])

    def test_not_ready_default(self):
        p = ReleasePreview(
            workflow_id="w", version="1", channel="c", repository="r",
            source_ref="s", source_commit="", architectures=[], release_notes_summary="",
            minimum_version=None, download_base_url="", manifest_url="")
        self.assertEqual(p.readiness, PreviewReadiness.NOT_READY)
        self.assertEqual(p.to_dict()["artifacts"], [])
        self.assertIsNone(p.to_dict()["installer"])

    def test_no_secret_fields_in_schema(self):
        """Preview model has no fields that could carry tokens/keys."""
        import dataclasses
        fields = {f.name for f in dataclasses.fields(ReleasePreview)}
        for banned in ("token", "password", "secret", "private_key", "api_key", "credential"):
            self.assertFalse(any(banned in f for f in fields), banned)

    def test_preview_artifact_validation_status_values(self):
        for status in ("pass", "warning", "fail", "not_validated", "skipped"):
            a = PreviewArtifact(role="app_package", filename="f", path="p",
                                validation_status=status)
            self.assertEqual(a.to_dict()["validation_status"], status)


if __name__ == "__main__":
    unittest.main()
