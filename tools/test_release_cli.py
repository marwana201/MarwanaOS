"""CLI tests for tools/release_manager.py — exit codes, no publish, no Tkinter."""

import json
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tools.cli_test_owner import owner_env

CLI = PROJECT_ROOT / "tools" / "release_manager.py"
VERSION = json.loads((PROJECT_ROOT / "version.json").read_text(encoding="utf-8"))["version"]


def run_cli(*args, cwd=None):
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True, text=True, timeout=120,
        cwd=cwd or str(PROJECT_ROOT),
        env=owner_env(), stdin=subprocess.DEVNULL,
    )


def write_fake_pe(path: Path) -> None:
    data = bytearray(0x100)
    data[0:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x40)
    data[0x40:0x44] = b"PE\0\0"
    struct.pack_into("<H", data, 0x44, 0x8664)
    path.write_bytes(bytes(data))
    with path.open("ab") as h:
        h.write(b"\0" * 2048)


def make_zip(path: Path) -> Path:
    data = bytearray(0x100)
    data[0:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x40)
    data[0x40:0x44] = b"PE\0\0"
    struct.pack_into("<H", data, 0x44, 0x8664)
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("MarwanaOS.exe", bytes(data))
        zf.writestr("MarwanaOS-Updater.exe", bytes(data))
        zf.writestr("MarwanaOS-Geogebra.exe", bytes(data))
        zf.writestr("_internal/version.json", json.dumps({"version": VERSION}))
        zf.writestr("_internal/geogebra/index.html", "<html></html>")
        zf.writestr("RELEASE_NOTES.md", f"# MarwanaOS {VERSION}\n")
    return path


class CLIFixture:
    def __init__(self, tmp: Path):
        self.tmp = tmp
        self.ws_root = tmp / "ws"
        self.artifacts = tmp / "artifacts"
        self.artifacts.mkdir(parents=True)
        make_zip(self.artifacts / f"MarwanaOS-{VERSION}-win-x64.zip")
        write_fake_pe(self.artifacts / f"MarwanaOS-Setup-{VERSION}-win-x64.exe")
        self.config_path = tmp / "release-config.json"
        self.config_path.write_text(json.dumps({
            "version": VERSION,
            "channel": "beta",
            "source_ref": "main",
            "source_commit": "a" * 40,
            "release_notes_path": "RELEASE_NOTES.md",
            "minimum_version": "0.9.0",
            "architectures": ["x64"],
            "workspace_root": str(self.ws_root),
        }), encoding="utf-8")


class TestValidateCommand(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_valid_config_exit_0(self):
        fx = CLIFixture(self.tmp / "v1")
        r = run_cli("validate", "--config", str(fx.config_path))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("CONFIG VALID", r.stdout)

    def test_invalid_config_exit_2(self):
        bad = self.tmp / "bad.json"
        bad.write_text(json.dumps({"version": "bogus", "workspace_root": str(self.tmp / "w")}),
                       encoding="utf-8")
        r = run_cli("validate", "--config", str(bad))
        self.assertEqual(r.returncode, 2)
        self.assertIn("CONFIG INVALID", r.stdout)

    def test_missing_config_exit_1(self):
        r = run_cli("validate", "--config", str(self.tmp / "nope.json"))
        self.assertEqual(r.returncode, 1)


class TestDryRunCommand(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_dry_run_success_exit_0(self):
        fx = CLIFixture(self.tmp / "d1")
        r = run_cli("dry-run", "--config", str(fx.config_path),
                    "--artifacts-dir", str(fx.artifacts))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("DRY-RUN ONLY", r.stdout)
        self.assertIn("NOTHING HAS BEEN PUBLISHED", r.stdout)
        self.assertIn("State    : DRY_RUN_COMPLETED", r.stdout)

    def test_dry_run_blocked_exit_2(self):
        fx = CLIFixture(self.tmp / "d2")
        # remove the zip -> no validated app package -> BLOCKED
        for p in fx.artifacts.glob("*.zip"):
            p.unlink()
        r = run_cli("dry-run", "--config", str(fx.config_path),
                    "--artifacts-dir", str(fx.artifacts))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("BLOCKED", r.stdout)

    def test_dry_run_invalid_config_exit_2(self):
        bad = self.tmp / "badcfg.json"
        bad.write_text(json.dumps({"version": "bogus", "workspace_root": str(self.tmp / "w2")}),
                       encoding="utf-8")
        r = run_cli("dry-run", "--config", str(bad))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)


class TestRecoverCommands(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_recover_empty_exit_0(self):
        r = run_cli("recover", "--root", str(self.root))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("No persisted workflows", r.stdout)

    def test_inspect_missing_state_exit_1(self):
        r = run_cli("inspect", "--state", str(self.root / "nope.json"))
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)

    def test_inspect_corrupt_exit_5(self):
        bad = self.root / "corrupt.json"
        bad.write_text("{oops", encoding="utf-8")
        r = run_cli("inspect", "--state", str(bad))
        self.assertEqual(r.returncode, 5)
        self.assertIn("CORRUPT", r.stdout)


class TestNoPublicationSurface(unittest.TestCase):
    def test_no_publish_commands(self):
        for cmd in ("publish", "release", "upload", "deploy", "push", "tag"):
            r = run_cli(cmd, "--help")
            self.assertNotEqual(r.returncode, 0, f"{cmd} unexpectedly exists")

    def test_main_help_has_no_publish(self):
        r = run_cli("--help")
        self.assertEqual(r.returncode, 0)
        for word in ("publish", "upload", "deploy"):
            self.assertNotIn(word, r.stdout.lower())

    def test_cli_module_has_no_tkinter(self):
        text = CLI.read_text(encoding="utf-8")
        self.assertNotIn("tkinter", text.lower())


if __name__ == "__main__":
    unittest.main()
