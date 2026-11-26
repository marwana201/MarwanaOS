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
from updater.update_checker import (
    UpdateChecker,
    binary_architecture,
    newer_than,
    normalized_architecture,
)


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

    # --- binary_architecture: PE-header based detection -----------------
    # sys.executable here is an x64 python running under ARM64 emulation —
    # platform.machine() reports ARM64 while the binary is x64.
    assert binary_architecture() == "x64"
    assert binary_architecture(sys.executable) == "x64"

    def fake_pe(machine: int) -> bytes:
        # Minimal PE: DOS stub + e_lfanew + 'PE\0\0' + Machine + rest
        data = bytearray(0x100)
        data[0:2] = b"MZ"
        data[0x3C:0x40] = (0x80).to_bytes(4, "little")
        data[0x80:0x84] = b"PE\0\0"
        data[0x84:0x86] = machine.to_bytes(2, "little")
        return bytes(data)

    with TemporaryDirectory() as tmp:
        pe_dir = Path(tmp)
        cases = {
            "x64.exe": (0x8664, "x64"),
            "arm64.exe": (0xAA64, "arm64"),
            "i386.exe": (0x14C, None),      # no release asset for x86
            "arm64ec.exe": (0xA641, None),  # ARM64EC unsupported
        }
        for name, (machine, expected) in cases.items():
            p = pe_dir / name
            p.write_bytes(fake_pe(machine))
            assert binary_architecture(p) == expected, name

        # Non-PE / missing / wrong type -> None, never raises
        junk = pe_dir / "junk.bin"; junk.write_bytes(b"not a pe file at all")
        assert binary_architecture(junk) is None
        assert binary_architecture(pe_dir / "missing.exe") is None
        assert binary_architecture(12345) is None
        assert binary_architecture("") is None

    # UpdateChecker fallback: on ARM64 host with x64 python, architecture
    # must resolve to x64 (binary) not arm64 (host) -> x64 asset available.
    manifest = ReleaseManifest.from_dict(manifest_data(), require_signature=False)
    chk = UpdateChecker(StaticProvider(manifest), "1.1.0")
    assert chk.architecture == "x64"
    result_auto = chk.check()
    assert result_auto.available and result_auto.asset.filename == "MarwanaOS-x64.zip"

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
