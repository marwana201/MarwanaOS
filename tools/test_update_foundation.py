"""Offline tests for the safe updater foundation; no network or live installs."""

import hashlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import updater.release_provider as provider_module
from updater.integrity import verify_sha256
from updater.manifest import ManifestError, ReleaseManifest
from updater.release_provider import (
    GitHubReleaseProvider,
    ManifestNotFoundError,
    ReleaseProviderError,
)
from updater.rollback import create_backup, restore_backup
from updater.update_checker import UpdateChecker, newer_than, normalized_architecture


class StaticProvider:
    def __init__(self, manifest):
        self.manifest = manifest

    def get_manifest(self):
        return self.manifest


def manifest_data():
    return {
        "version": "1.2.0",
        "channel": "stable",
        "release_notes": "Foundation test",
        "assets": [{
            "architecture": "x64",
            "url": "https://github.com/example/MarwanaOS/releases/download/v1/MarwanaOS-x64.zip",
            "filename": "MarwanaOS-x64.zip",
            "sha256": "a" * 64,
        }],
    }


def main():
    assert newer_than("1.2.0", "1.1.9")
    assert newer_than("1.2", "1.1.99")
    assert not newer_than("1.2.0", "1.2")
    assert normalized_architecture("AMD64") == "x64"
    assert normalized_architecture("ARM64") == "arm64"

    manifest = ReleaseManifest.from_dict(manifest_data(), require_signature=False)
    result = UpdateChecker(StaticProvider(manifest), "1.1.0", architecture="x64").check()
    assert result.available and result.asset.filename == "MarwanaOS-x64.zip"
    assert not UpdateChecker(StaticProvider(manifest), "1.1.0", architecture="arm64").check().available
    invalid = manifest_data(); invalid["assets"][0]["url"] = "http://unsafe.test/update.zip"
    try:
        ReleaseManifest.from_dict(invalid, require_signature=False)
        raise AssertionError("HTTP manifest URL was accepted")
    except ManifestError:
        pass

    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        source = root / "payload.bin"
        source.write_bytes(b"verified update")
        assert verify_sha256(source, hashlib.sha256(b"verified update").hexdigest())
        assert not verify_sha256(source, "0" * 64)

        installation = root / "install"; installation.mkdir(); (installation / "app.txt").write_text("old")
        backup = create_backup(installation, root / "backups")
        (installation / "app.txt").write_text("damaged")
        restore_backup(backup, installation)
        assert (installation / "app.txt").read_text() == "old"

    # A 404 on the signed manifest is "not published yet", not a hard error.
    original_urlopen = provider_module.urlopen
    try:
        provider_module.urlopen = lambda *a, **k: (_ for _ in ()).throw(
            HTTPError("https://example.com/m.json", 404, "Not Found", {}, None))
        try:
            GitHubReleaseProvider("https://example.com/m.json").get_manifest()
            raise AssertionError("404 must raise ManifestNotFoundError")
        except ManifestNotFoundError:
            pass

        provider_module.urlopen = lambda *a, **k: (_ for _ in ()).throw(
            HTTPError("https://example.com/m.json", 500, "Server Error", {}, None))
        try:
            GitHubReleaseProvider("https://example.com/m.json").get_manifest()
            raise AssertionError("HTTP 500 must raise ReleaseProviderError")
        except ReleaseProviderError as err:
            assert not isinstance(err, ManifestNotFoundError)
    finally:
        provider_module.urlopen = original_urlopen

    print("Update foundation tests passed")


if __name__ == "__main__":
    main()
