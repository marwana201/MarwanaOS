"""Isolated tests for Update Game Mode (WP-MARWANACRAFT-UPDATE-MODE-01).

Gebruikt de UpdateEngine met geïnjecteerde launch/download/sleep-functies —
geen network, geen echte install, geen echte gameprocessen. De craft-launch
wordt gesimuleerd door FlagCraftProcess: een FakeProcess die reageert op
de close-flag-file die de engine in work_root schrijft.
"""

import hashlib
import json
import random
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

from updater.integrity import canonicalize_manifest_payload
from updater.manifest import ReleaseManifest
from updater.orchestrator import UpdateEngine, _CraftSession


def make_keypair():
    priv = ed25519.Ed25519PrivateKey.generate()
    pub_hex = priv.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    ).hex()
    return priv, pub_hex


def sign_manifest(priv, manifest: dict) -> dict:
    payload = canonicalize_manifest_payload(manifest)
    manifest["ed25519_signature"] = priv.sign(payload).hex()
    return manifest


def make_release_zip(path: Path, version: str) -> str:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("MarwanaOS.exe", b"MZ-fake")
        z.writestr("_internal/version.json", json.dumps({"version": version}))
        z.writestr("LICENSE", "test")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_install(root: Path, version: str = "1.0.0-beta.1") -> Path:
    install = root / "install"
    (install / "_internal").mkdir(parents=True)
    (install / "MarwanaOS.exe").write_bytes(b"MZ-old")
    (install / "_internal" / "version.json").write_text(
        json.dumps({"version": version}))
    return install


class AppProcess:
    """Fake voor de herlaunch van MarwanaOS na de swap."""
    def __init__(self, pid):
        self.pid = pid
        self._exit = None

    def poll(self):
        return self._exit


class CraftProcess:
    """Fake gameproces.

    ``mode``:
      - "close_on_flag":Polling show meer call poll() -> True; exited=True
        zodra de close-flag bestaat (netjes afsluiten).
      - "already_dead": poll() is meteen 0 (crash/handmatig dicht).
      - "stubborn": negeert flag én terminate/kill → UpdateEngineError.
      - "slow_close": sluit pas na ``close_delay`` poll-calls.
      - "timed_quit": stopt uit zichzelf na ``quit_after`` poll-calls
        (simuleert een game die tijdens de grace period afsluit).
    """
    def __init__(self, flag_path: Path, mode="close_on_flag", pid=55501):
        self.flag_path = Path(flag_path)
        self.mode = mode
        self.pid = pid
        self.exited = mode == "already_dead"
        self.terminate_calls = 0
        self.kill_calls = 0
        self._polls_after_flag = 0
        self._poll_count = 0
        self.close_delay = 0
        self.quit_after = 8

    def poll(self):
        if self.mode == "stubborn":
            return None
        if self.mode == "already_dead":
            return 0
        self._poll_count += 1
        if self.mode == "timed_quit" and self._poll_count > self.quit_after:
            self.exited = True
            return 0
        if self.flag_path.exists():
            self._polls_after_flag += 1
            if self.mode == "slow_close" and self._polls_after_flag <= self.close_delay:
                return None
            self.exited = True
            return 0
        if self.exited:
            return 0
        return None

    def terminate(self):
        self.terminate_calls += 1
        if self.mode != "stubborn":
            self.exited = True

    def kill(self):
        self.kill_calls += 1
        if self.mode != "stubborn":
            self.exited = True

    def wait(self, timeout=None):
        if not self.exited:
            raise subprocess.TimeoutExpired(cmd="craft", timeout=timeout)
        return 0


class UpdateGameModeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mos-craft-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.priv, self.pub_hex = make_keypair()
        self.install = make_install(self.tmp)
        self.work = self.tmp / "work"
        self.backups = self.tmp / "backups"
        self.marker_dir = self.tmp / "boot-markers"
        self.pkg = self.tmp / "pkg.zip"
        self.launches = []
        self.order = []
        self.sleeps = []
        self.craft_proc = None
        self.craft_mode_arg = "close_on_flag"
        self._next_pid = 40000

    # --------------------------------------------------------------
    def _craft_launch(self, flag_path: Path):
        self.order.append("craft")
        self.craft_proc = CraftProcess(flag_path, mode=self.craft_mode_arg)
        return self.craft_proc

    def _craft_launch_none(self, flag_path: Path):
        self.order.append("craft")
        return None  # pygame ontbreekt o.i.d. -> fallback

    def _engine(self, **overrides):
        kwargs = dict(
            install_dir=self.install,
            backup_root=self.backups,
            work_root=self.work,
            startup_timeout=0.2,
            marker_dir=self.marker_dir,
            download_fn=self._download,
            launch_fn=self._launch_with_marker,
            sleep_fn=self._sleep,
            craft_mode=True,
            craft_launch_fn=self._craft_launch,
            craft_close_timeout=0.3,
            craft_extra_min=30.0,
            craft_extra_max=30.0,   # WP-04: vaste 30s grace period
            craft_rng=random.Random(0),
        )
        kwargs.update(overrides)
        return UpdateEngine(**kwargs)

    def _download(self, url, dest):
        self.order.append("download")
        shutil.copyfile(url, dest)

    def _sleep(self, seconds):
        self.sleeps.append(seconds)

    def _launch_with_marker(self, exe):
        self.order.append("relaunch")
        self.launches.append(exe)
        self._next_pid += 1
        pid = self._next_pid
        self.marker_dir.mkdir(parents=True, exist_ok=True)
        (self.marker_dir / f"boot-ok-{pid}.json").write_text(json.dumps({
            "pid": pid, "exe": str(Path(exe)),
            "version": "1.0.0-beta.2", "timestamp": time.time(),
        }), encoding="utf-8")
        return AppProcess(pid)

    def _signed_manifest(self, version="1.0.0-beta.2"):
        sha = make_release_zip(self.pkg, version)
        data = {
            "version": version,
            "channel": "beta",
            "release_notes": "test",
            "assets": [{
                "architecture": "x64",
                "url": "https://example.com/MarwanaOS.zip",
                "sha256": sha,
                "filename": "MarwanaOS.zip",
            }],
        }
        return ReleaseManifest.from_dict(
            sign_manifest(self.priv, data), public_key_hex=self.pub_hex), sha

    def _installed_version(self):
        return json.loads(
            (self.install / "_internal" / "version.json").read_text()
        )["version"]

    def _craft_flags(self):
        return list(self.work.glob("craft-close-*.flag"))

    # --------------------------------------------------------------
    def test_craft_plays_during_download_and_gets_extra_time(self):
        """Game start vóór de download; 30s grace; flag-close; update OK."""
        manifest, sha = self._signed_manifest()
        result = self._engine().run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertTrue(result.success, result.message)
        self.assertEqual(self._installed_version(), "1.0.0-beta.2")
        # craft launch vóór download, app-relaunch als laatste
        self.assertEqual(self.order[0], "craft")
        self.assertLess(self.order.index("craft"), self.order.index("download"))
        self.assertEqual(self.order[-1], "relaunch")
        # 30s grace = ~120 poll-sleeps van 0.25s (buiten flag-close polls)
        grace_sleeps = [s for s in self.sleeps if s <= 0.3]
        self.assertGreaterEqual(len(grace_sleeps), 100,
                                f"te weinig grace-sleeps: {self.sleeps[:10]}…")
        # close-flag geschreven en game netjes afgesloten
        self.assertTrue(self.craft_proc.exited)
        self.assertEqual(len(self._craft_flags()), 1)

    def test_grace_period_is_fixed_30_seconds(self):
        """WP-04: de grace period is 30s — geen willekeurige 10–20s meer."""
        manifest, sha = self._signed_manifest()
        engine = self._engine()  # engine-defaults: 30/30
        result = engine.run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertTrue(result.success, result.message)
        # 30s / 0.25s poll = 120 grace-sleeps
        self.assertGreaterEqual(
            len([s for s in self.sleeps if s <= 0.3]), 110)

    def test_early_quit_during_grace_proceeds_immediately(self):
        """WP-04: game stopt zelf tijdens de grace → updater gaat direct
        verder; geen volle 30s wachttijd, geen close-flag nodig."""
        manifest, sha = self._signed_manifest()
        self.craft_mode_arg = "timed_quit"
        result = self._engine().run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertTrue(result.success, result.message)
        # ver onder de ~120 grace-sleeps van een volle 30s
        self.assertLess(len([s for s in self.sleeps if s <= 0.3]), 60)
        # game was al weg → geen close-flag geschreven
        self.assertEqual(self._craft_flags(), [])

    def test_craft_mode_disabled_runs_normally(self):
        """craft_mode=False → geen game, normale update."""
        manifest, sha = self._signed_manifest()
        result = self._engine(craft_mode=False).run(
            manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertTrue(result.success, result.message)
        self.assertIsNone(self.craft_proc)
        self.assertFalse(any(s >= 9.0 for s in self.sleeps))

    def test_craft_launch_failure_falls_back(self):
        """pygame ontbreekt → craft_launch None → regulier update."""
        manifest, sha = self._signed_manifest()
        result = self._engine(craft_launch_fn=self._craft_launch_none).run(
            manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertTrue(result.success, result.message)
        self.assertFalse(any(s >= 9.0 for s in self.sleeps))

    def test_user_quits_early_no_extra_wait(self):
        """Speler sluit zelf vóór 'klaar': geen extra sleep, geen flag."""
        manifest, sha = self._signed_manifest()
        self.craft_mode_arg = "already_dead"
        result = self._engine().run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertTrue(result.success, result.message)
        self.assertFalse(any(s >= 9.0 for s in self.sleeps))
        self.assertEqual(self._craft_flags(), [])

    def test_game_crash_during_download_proceeds(self):
        """Game crasht halverwege → update loopt gewoon door."""
        manifest, sha = self._signed_manifest()
        proc_holder = {}

        def _launch(flag_path):
            proc = CraftProcess(flag_path, mode="close_on_flag")
            proc_holder["p"] = proc
            self.order.append("craft")
            return proc

        def _download_kill(url, dest):
            shutil.copyfile(url, dest)
            proc_holder["p"].exited = True  # crash tijdens download

        result = self._engine(craft_launch_fn=_launch,
                              download_fn=_download_kill).run(
            manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertTrue(result.success, result.message)
        self.assertFalse(any(s >= 9.0 for s in self.sleeps))

    def test_stubborn_game_aborts_before_file_changes(self):
        """Game sluit niet → update abort vóór swap; install onaangeroerd."""
        manifest, sha = self._signed_manifest()
        self.craft_mode_arg = "stubborn"
        result = self._engine().run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertFalse(result.success)
        self.assertIn("MarwanaCraft", result.message)
        # install ongemoeid, geen relaunch
        self.assertEqual(self._installed_version(), "1.0.0-beta.1")
        self.assertEqual(self.launches, [])
        # game is wél terminate+kill geprobeerd
        self.assertGreater(self.craft_proc.terminate_calls +
                           self.craft_proc.kill_calls, 0)

    def test_download_failure_aborts_craft_cleanly(self):
        """Download faalt → game krijgt sluitvlag + exit-wait (geen update)."""
        manifest, sha = self._signed_manifest()

        def _bad_download(url, dest):
            raise OSError("network down")

        result = self._engine(download_fn=_bad_download).run(
            manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertFalse(result.success)
        self.assertTrue(self.craft_proc.exited)   # netjes gestopt
        self.assertEqual(self._installed_version(), "1.0.0-beta.1")

    def test_craft_launches_before_download(self):
        """De game start vóór de download — de play-tijd ís de update-tijd."""
        manifest, sha = self._signed_manifest()
        result = self._engine().run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertTrue(result.success, result.message)
        self.assertEqual(self.order[0], "craft")
        self.assertLess(self.order.index("craft"), self.order.index("download"))

    def test_craft_session_extra_rolled_at_start(self):
        """extra_seconds wordt bij craft-start bepaald (record via rng)."""
        rng = random.Random(7)
        engine = self._engine(craft_rng=rng)
        session = engine._start_craft("stamp-test")
        self.assertIsNotNone(session)
        self.assertEqual(session.extra_seconds, 30.0)
        engine._abort_craft(session)


if __name__ == "__main__":
    unittest.main()
