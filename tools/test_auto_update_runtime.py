"""Tests for the external updater-runtime staging in core.auto_update.

The updater must never execute from inside the installation it replaces:
its own image and loaded ``_internal`` binaries pin files there and Windows
denies the install-directory rename.  These tests stage a real copy under
an isolated runtime root (``MARWANAOS_UPDATER_RUNTIME_DIR``).
"""

from __future__ import annotations

import os
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from core import auto_update
from core.auto_update import (
    AutoUpdateService,
    _dir_signature,
    _sha256_file,
    _updater_runtime_root,
    cleanup_updater_runtimes,
)


def _make_bundle(root: Path) -> tuple[Path, Path]:
    """Create a fake app dir containing an updater exe and _internal tree."""
    app_dir = root / "install"
    internal = app_dir / "_internal"
    internal.mkdir(parents=True)
    exe = app_dir / "MarwanaOS-Updater.exe"
    exe.write_bytes(b"fake-updater-binary" * 100)
    (internal / "version.json").write_text('{"version": "1.0.0-beta.3"}')
    (internal / "payload.bin").write_bytes(b"x" * 4096)
    (internal / "sub").mkdir()
    (internal / "sub" / "mod.pyd").write_bytes(b"y" * 2048)
    return exe, app_dir


class RuntimeRootTests(unittest.TestCase):
    def test_env_override(self):
        with TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {auto_update.UPDATER_RUNTIME_ENV: tmp}):
                self.assertEqual(_updater_runtime_root(), Path(tmp))

    def test_default_under_localappdata(self):
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": r"C:\FakeLocal"}, clear=False):
            os.environ.pop(auto_update.UPDATER_RUNTIME_ENV, None)
            root = _updater_runtime_root()
            self.assertEqual(root, Path(r"C:\FakeLocal") / "MarwanaOS" / "updater-runtime")


class StageRuntimeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.exe, self.app_dir = _make_bundle(self.tmp)
        self.runtime_root = self.tmp / "runtime"
        self._env = mock.patch.dict(
            os.environ, {auto_update.UPDATER_RUNTIME_ENV: str(self.runtime_root)}
        )
        self._env.start()
        self.addCleanup(self._env.stop)

    def test_stage_copies_exe_and_internal(self):
        staged = AutoUpdateService._stage_updater_runtime(self.exe, self.app_dir)
        self.assertIsNotNone(staged)
        assert staged is not None
        self.assertEqual(staged.parent.parent, self.runtime_root)
        self.assertTrue(staged.is_file())
        self.assertEqual(_sha256_file(staged), _sha256_file(self.exe))
        staged_internal = staged.parent / "_internal"
        self.assertEqual(
            _dir_signature(staged_internal), _dir_signature(self.app_dir / "_internal")
        )
        self.assertTrue((staged_internal / "sub" / "mod.pyd").is_file())

    def test_stage_uses_real_copies_not_links(self):
        staged = AutoUpdateService._stage_updater_runtime(self.exe, self.app_dir)
        assert staged is not None
        # Real copies: distinct file objects — check via st_ino difference.
        self.assertNotEqual(
            os.stat(staged).st_ino, os.stat(self.exe).st_ino
        )
        self.assertFalse(staged.is_junction() if hasattr(staged, "is_junction") else False)

    def test_stage_missing_internal_returns_none_and_cleans(self):
        import shutil as _sh

        _sh.rmtree(self.app_dir / "_internal")
        staged = AutoUpdateService._stage_updater_runtime(self.exe, self.app_dir)
        self.assertIsNone(staged)
        # No partial runtime may remain.
        leftovers = [p for p in self.runtime_root.rglob("*")] if self.runtime_root.exists() else []
        self.assertEqual(leftovers, [])

    def test_stage_missing_exe_source_returns_none(self):
        staged = AutoUpdateService._stage_updater_runtime(
            self.app_dir / "does-not-exist.exe", self.app_dir
        )
        self.assertIsNone(staged)

    def test_stage_corrupt_copy_detected(self):
        real_copy2 = auto_update.shutil.copy2

        def corrupt(src, dst, *a, **k):
            real_copy2(src, dst, *a, **k)
            if str(dst).endswith("MarwanaOS-Updater.exe"):
                Path(dst).write_bytes(b"corrupted")

        with mock.patch.object(auto_update.shutil, "copy2", side_effect=corrupt):
            staged = AutoUpdateService._stage_updater_runtime(self.exe, self.app_dir)
        self.assertIsNone(staged)
        leftovers = list(self.runtime_root.rglob("*")) if self.runtime_root.exists() else []
        self.assertEqual(leftovers, [])


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.runtime_root = self.tmp / "runtime"
        self.runtime_root.mkdir()
        self._env = mock.patch.dict(
            os.environ, {auto_update.UPDATER_RUNTIME_ENV: str(self.runtime_root)}
        )
        self._env.start()
        self.addCleanup(self._env.stop)

    def _runtime(self, name: str, age_seconds: float = 600.0) -> Path:
        d = self.runtime_root / name
        d.mkdir(parents=True)
        (d / "MarwanaOS-Updater.exe").write_bytes(b"x")
        old = time.time() - age_seconds
        os.utime(d, (old, old))
        return d

    def test_cleanup_removes_stale_inactive_runtime(self):
        d = self._runtime("run-old-1")
        cleanup_updater_runtimes()
        self.assertFalse(d.exists())

    def test_cleanup_keeps_fresh_runtime(self):
        d = self._runtime("run-fresh", age_seconds=10.0)
        cleanup_updater_runtimes()
        self.assertTrue(d.exists())

    def test_cleanup_keeps_locked_runtime(self):
        # A real file lock inside the dir makes the rename probe fail on
        # Windows — simulate the in-use state with an open exclusive handle.
        d = self._runtime("run-locked")
        target = d / "MarwanaOS-Updater.exe"
        handle = open(target, "r+b")
        try:
            # Lock the file content so deletion would fail; on Windows an
            # open handle without delete sharing also blocks dir rename.
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            cleanup_updater_runtimes()
            self.assertTrue(d.exists())
        finally:
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
            handle.close()
        cleanup_updater_runtimes()
        self.assertFalse(d.exists())

    def test_cleanup_never_raises_on_garbage(self):
        (self.runtime_root / "not-a-dir.txt").write_text("junk")
        cleanup_updater_runtimes()  # must not raise
        self.assertTrue((self.runtime_root / "not-a-dir.txt").exists())

    def test_cleanup_missing_root_is_noop(self):
        import shutil as _sh

        _sh.rmtree(self.runtime_root)
        cleanup_updater_runtimes()


class InstallUpdateFlowTests(unittest.TestCase):
    """install_update() must stage externally, keep args, and fail safe.

    The frozen path is exercised by mocking ``sys.frozen``/``sys.executable``
    so the fake bundle directory acts as the installation."""

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        # app_dir doubles as the frozen install dir: it holds the updater
        # exe and the shared _internal tree.
        self.exe, self.install_dir = _make_bundle(self.tmp)
        (self.install_dir / "MarwanaOS.exe").write_bytes(b"app")
        self.runtime_root = self.tmp / "runtime"
        env = mock.patch.dict(
            os.environ, {auto_update.UPDATER_RUNTIME_ENV: str(self.runtime_root)}
        )
        env.start()
        self.addCleanup(env.stop)
        import sys

        frozen = mock.patch.object(sys, "frozen", True, create=True)
        frozen.start()
        self.addCleanup(frozen.stop)
        exe_patch = mock.patch.object(
            sys, "executable", str(self.install_dir / "MarwanaOS.exe")
        )
        exe_patch.start()
        self.addCleanup(exe_patch.stop)

    def _service_with_status(self):
        svc = AutoUpdateService()
        status = auto_update.UpdateCheckStatus(
            checked_at="now",
            current_version="1.0.0-beta.2.1",
            latest_version="1.0.0-beta.3",
            is_available=True,
        )
        svc._last_status = status
        return svc

    def test_install_update_launches_staged_exe_with_correct_args(self):
        import subprocess as sp

        svc = self._service_with_status()
        captured = {}

        class FakePopen:
            def __init__(self, cmd, cwd=None, **kw):
                captured["cmd"] = list(cmd)
                captured["cwd"] = cwd

        with mock.patch.object(sp, "Popen", FakePopen):
            result = svc.install_update()
        self.assertTrue(result)
        cmd = captured["cmd"]
        exe = Path(cmd[0])
        # Staged exe lives under the runtime root, NOT inside install dir.
        self.assertEqual(exe.parent.parent, self.runtime_root)
        self.assertNotEqual(exe.parent, self.install_dir)
        self.assertTrue((exe.parent / "_internal" / "version.json").is_file())
        self.assertEqual(Path(captured["cwd"]), exe.parent)
        self.assertIn("--install-dir", cmd)
        self.assertEqual(
            cmd[cmd.index("--install-dir") + 1],
            str(self.install_dir.resolve()),
        )
        self.assertIn("--parent-pid", cmd)
        self.assertIn("--manifest-url", cmd)
        self.assertIn("--current-version", cmd)

    def test_install_update_returns_false_when_staging_fails(self):
        import subprocess as sp
        import shutil as _sh

        svc = self._service_with_status()
        _sh.rmtree(self.install_dir / "_internal")
        launched = []
        with mock.patch.object(sp, "Popen", lambda *a, **k: launched.append(a)):
            result = svc.install_update()
        self.assertFalse(result)
        self.assertEqual(launched, [])
        # No partial runtime left behind.
        leftovers = (
            [p for p in self.runtime_root.rglob("*") if p.is_dir()]
            if self.runtime_root.exists()
            else []
        )
        self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
