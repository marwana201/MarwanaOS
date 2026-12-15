"""WP-REL-04a — Whiteboard host owner-token & targeted cleanup tests.

Eenheidstests mocken de HTTP/psutil-grenzen van apps.whiteboard; de
RealHostTokenSmoke-kant spawn een échte apps.whiteboard_window-subprocess
en valideert /__wb_info + cross-profile decisions tegen de echte host.
"""
import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import apps.whiteboard as wb  # noqa: E402

EXPECTED_HASH = "0123456789abcdef"
HOST_PID = 43210
HOST_CT = 1_700_000_000.0
PARENT_PID = 12345
PARENT_CT = 1_699_999_000.0
ALIVE_PIDS = {HOST_PID, PARENT_PID}


def _info(pid=HOST_PID, ct=HOST_CT, ppid=PARENT_PID, pct=PARENT_CT,
          dh=EXPECTED_HASH):
    return {"wb": 1, "pid": pid, "create_time": ct,
            "parent_pid": ppid, "parent_create_time": pct,
            "data_dir_hash": dh}


def _fake_ct(pid):
    return {HOST_PID: HOST_CT, PARENT_PID: PARENT_CT}.get(pid)


class _Patches:
    """Context manager die alle externe grenzen van apps.whiteboard
    op vaste testwaarden vastzet."""

    def __init__(self, test, info):
        self.test = test
        self._info = info if info != "default" else _info()

    def __enter__(self):
        t = self.test
        self._saved = {
            "_wb_host_info": wb._wb_host_info,
            "_wb_host_alive": wb._wb_host_alive,
            "_dir_hash": wb._dir_hash,
            "_pid_alive": wb._pid_alive,
            "_pid_create_time": wb._pid_create_time,
            "_post": wb._post,
        }
        info = self._info
        wb._dir_hash = lambda: EXPECTED_HASH
        wb._pid_alive = lambda pid: int(pid) in ALIVE_PIDS
        wb._pid_create_time = _fake_ct
        wb._wb_host_info = lambda port, timeout=1.5: info
        wb._wb_host_alive = lambda port, timeout=1.5: info is not None
        wb._post = lambda *a, **k: t.posts.append((a, k))
        t.posts = []
        return self

    def __exit__(self, *exc):
        for k, v in self._saved.items():
            setattr(wb, k, v)
        return False


class OwnerTokenDecisionTests(unittest.TestCase):
    """_wb_host_decision: de pure policy-laag."""

    def setUp(self):
        self.posts = []

    def _decide(self, info_marker="default"):
        with _Patches(self, info_marker):
            return wb._wb_host_decision(47832)

    def test_01_reuse_same_profile_live_owner(self):
        action, info = self._decide()
        self.assertEqual(action, "reuse")
        self.assertEqual(info["pid"], HOST_PID)

    def test_02_other_profile_rejected(self):
        action, _ = self._decide(_info(dh="ffffffffffffffff"))
        self.assertEqual(action, "foreign")

    def test_03_wrong_host_pid_denied(self):
        # Gerapporteerde pid bestaat niet → self-verificatie faalt.
        action, _ = self._decide(_info(pid=999999))
        self.assertEqual(action, "graceful")

    def test_04_wrong_host_create_time_denied(self):
        # pid bestaat maar create_time matcht niet (PID hergebruikt).
        action, _ = self._decide(_info(ct=HOST_CT + 3600))
        self.assertEqual(action, "graceful")

    def test_05_legacy_host_graceful(self):
        # /__wb_info afwezig maar /__wb_pendingcontract klopt → legacy.
        with mock.patch.object(wb, "_wb_host_info", lambda *a, **k: None), \
             mock.patch.object(wb, "_wb_host_alive", lambda *a, **k: True), \
             mock.patch.object(wb, "_dir_hash", lambda: EXPECTED_HASH):
            action, info = wb._wb_host_decision(47832)
        self.assertEqual(action, "graceful")
        self.assertIsNone(info)

    def test_06_dead_owner_is_stale(self):
        dead_info = _info(ppid=777777)  # pid bestaat niet
        with _Patches(self, dead_info):
            action, _ = wb._wb_host_decision(47832)
        self.assertEqual(action, "stale")

    def test_07_live_owner_preserved(self):
        action, _ = self._decide()
        self.assertEqual(action, "reuse")
        # Besluit reused; cleanup mag nooit hebben gedraaid.
        with mock.patch.object(wb, "_wb_host_cleanup",
                               side_effect=AssertionError("cleanup!")):
            with _Patches(self, "default"):
                a2, _ = wb._wb_host_decision(47832)
            self.assertEqual(a2, "reuse")

    def test_08_parent_pid_reuse_not_accepted(self):
        # parent_pid bestaat wél maar met ándere create_time →
        # de 'eigenaar' is een hergebruikt pid, geen MarwanaOS.
        info = _info(pct=PARENT_CT - 5000)  # mismatch > 2s
        with _Patches(self, info):
            action, _ = wb._wb_host_decision(47832)
        self.assertEqual(action, "stale")

    def test_09_concurrent_launch_uses_existing_host(self):
        # Lopende spawn/host → _ensure_host keert direct terug zonder
        # nieuwe decision of spawn.
        class FakeProc:
            def poll(self):
                return None
        saved = (wb._proc, wb._port)
        wb._proc, wb._port = FakeProc(), 47832
        try:
            with mock.patch.object(wb, "_wb_host_decision",
                                   side_effect=AssertionError("mag niet")):
                port = wb._ensure_host()
            self.assertEqual(port, 47832)
        finally:
            wb._proc, wb._port = saved

    def test_10_host_without_parent_info_is_graceful_only(self):
        info = _info(ppid=None, pct=None)
        with _Patches(self, info):
            action, _ = wb._wb_host_decision(47832)
        self.assertEqual(action, "graceful")


class OwnerTokenCleanupTests(unittest.TestCase):
    """_wb_host_cleanup: shutdown → → verified kill → idempotent."""

    def setUp(self):
        self.posts = []

    def _cleanup(self, info, hard_kill, gone_after_n_polls=2,
                 kill_effective=True):
        """Draai cleanup met een schakelbare assess-mock.

        gone_after_n_polls: aantal assess-calls dat 'host aanwezig'
        rapporteert vóórdat de shutdown EFFECT heeft (abort=oneindig
        als None). kill_effective: psutil-kill laat de host verdwijnen.
        """
        state = {"polls": 0, "killed": False}

        def fake_assess(port):
            state["polls"] += 1
            if state["killed"]:
                return None
            # graceful shutdown 'werkt' na N polls
            if not hard_kill and state["polls"] > gone_after_n_polls:
                return None
            if hard_kill and state["polls"] > gone_after_n_polls \
                    and state["killed"]:
                return None
            return {"kind": "wb", "info": info, "legacy": False}

        killed_box = []

        class FakeProcObj:
            def kill(self):
                state["killed"] = True
                killed_box.append(True)

        with mock.patch.object(wb, "_wb_host_assess", fake_assess), \
             mock.patch.object(wb, "_host_self_verified",
                               lambda i: True), \
             mock.patch("psutil.Process",
                        lambda pid: FakeProcObj()), \
             mock.patch.object(wb, "_post",
                               lambda *a, **k: self.posts.append(a)):
            result = wb._wb_host_cleanup(47832, info, hard_kill=hard_kill,
                                         wait=0.6)
        return result, state, killed_box

    def test_11_legacy_graceful_shutdown_frees_port(self):
        info = _info()
        result, state, _ = self._cleanup(info, hard_kill=False,
                                       gone_after_n_polls=1)
        self.assertTrue(result)
        self.assertEqual(len(self.posts), 1)  # één shutdown-POST
        self.assertFalse(state["killed"])     # géén kill nodig

    def test_12_stale_hard_kill_only_after_verify(self):
        info = _info()
        # graceful faalt (polls blijven 'present'), kill maakt vrij
        state_holder = {}

        def fake_assess(port):
            state_holder["polls"] = state_holder.get("polls", 0) + 1
            if state_holder.get("killed"):
                return None
            # shutdown alleen 'werkt' niet; kill wél
            return {"kind": "wb", "info": info, "legacy": False}

        killed = []

        class FakeProcObj:
            def kill(self):
                killed.append(True)
                state_holder["killed"] = True

        with mock.patch.object(wb, "_wb_host_assess", fake_assess), \
             mock.patch.object(wb, "_host_self_verified",
                               lambda i: True), \
             mock.patch("psutil.Process", lambda pid: FakeProcObj()), \
             mock.patch.object(wb, "_post",
                               lambda *a, **k: self.posts.append(a)):
            result = wb._wb_host_cleanup(47832, info, hard_kill=True,
                                         wait=0.8)
        self.assertTrue(result)
        self.assertEqual(len(killed), 1)
        self.assertTrue(self.posts)  # shutdown probeerde eerst

    def test_13_kill_never_without_verified_identity(self):
        info = _info()

        def fake_assess(port):
            return {"kind": "wb", "info": info, "legacy": False}

        with mock.patch.object(wb, "_wb_host_assess", fake_assess), \
             mock.patch.object(wb, "_host_self_verified",
                               lambda i: False), \
             mock.patch("psutil.Process") as mock_proc, \
             mock.patch.object(wb, "_post", lambda *a, **k: None):
            result = wb._wb_host_cleanup(47832, info, hard_kill=True,
                                         wait=0.3)
        self.assertFalse(result)
        mock_proc.assert_not_called()  # geen kill zonder verificatie

    def test_14_cleanup_idempotent_when_already_gone(self):
        with mock.patch.object(wb, "_wb_host_assess",
                               lambda port: None), \
             mock.patch.object(wb, "_post") as mock_post:
            r1 = wb._wb_host_cleanup(47832, _info(), hard_kill=True,
                                     wait=0.2)
            r2 = wb._wb_host_cleanup(47832, _info(), hard_kill=True,
                                     wait=0.2)
        self.assertTrue(r1)
        self.assertTrue(r2)
        mock_post.assert_not_called()  # nirgendwoon shutdown gepost


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class RealHostTokenSmoke(unittest.TestCase):
    """Echte apps.whiteboard_window-subprocess: /__wb_info velden,
    cross-profile decision en graceful shutdown."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="wb_token_")
        cls.port = _free_port()
        env = dict(os.environ)
        env["MARWANAOS_DATA_DIR"] = cls.tmp
        env["MARWANA_PARENT_PID"] = str(os.getpid())
        try:
            import psutil
            env["MARWANA_PARENT_CT"] = str(
                psutil.Process(os.getpid()).create_time())
        except Exception:
            pass
        env["PYTHONIOENCODING"] = "utf-8"
        cls.proc = subprocess.Popen(
            [sys.executable, "-m", "apps.whiteboard_window",
             str(cls.port)],
            cwd=str(REPO), env=env,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True)
        # WBPORT-regel lezen via reader-thread (readline kan anders
        # oneindig blokkeren als de host stil blijft hangen).
        import queue
        import threading
        lines = queue.Queue()

        def _reader():
            for line in cls.proc.stdout:
                lines.put(line)

        threading.Thread(target=_reader, daemon=True).start()
        deadline = time.time() + 90
        cls.got_port = False
        while time.time() < deadline:
            try:
                line = lines.get(timeout=1.0)
            except queue.Empty:
                if cls.proc.poll() is not None:
                    break
                continue
            if line.strip().startswith("WBPORT"):
                cls.got_port = True
                break
        if not cls.got_port:
            cls.proc.kill()
            raise unittest.SkipTest("whiteboard-host gab geen WBPORT "
                                    "(pywebview/webview2 waarschijnlijk "
                                    "afwezig)")

    @classmethod
    def tearDownClass(cls):
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{cls.port}/__wb_shutdown",
                method="POST")
            urllib.request.urlopen(req, timeout=5).read()
        except Exception:
            pass
        try:
            cls.proc.wait(timeout=20)
        except Exception:
            cls.proc.kill()

    def _info(self):
        with urllib.request.urlopen(
                f"http://127.0.0.1:{self.port}/__wb_info",
                timeout=5) as r:
            return json.loads(r.read().decode())

    def test_r1_info_endpoint_fields(self):
        info = self._info()
        self.assertEqual(info["wb"], 1)
        # .venv/python-shim: proc.pid is de shim, info["pid"] het échte
        # python-proces dat de HTTP-server draait — verifieer therefore
        # 'leeft + create_time klopt' i.p.v. pid-gelijkheid.
        self.assertTrue(wb._pid_alive(info["pid"]))
        self.assertTrue(wb._create_time_matches(
            info["pid"], info["create_time"]))
        self.assertEqual(info["parent_pid"], os.getpid())
        self.assertIsNotNone(info["data_dir_hash"])
        self.assertNotIn(str(self.tmp), json.dumps(info))  # geen pad

    def test_r2_cross_profile_rejected_real(self):
        # Andere MARWANAOS_DATA_DIR → foreign, geen reuse.
        other = tempfile.mkdtemp(prefix="wb_token_other_")
        saved = os.environ.get("MARWANAOS_DATA_DIR")
        os.environ["MARWANAOS_DATA_DIR"] = other
        try:
            action, _ = wb._wb_host_decision(self.port)
        finally:
            if saved is None:
                os.environ.pop("MARWANAOS_DATA_DIR", None)
            else:
                os.environ["MARWANAOS_DATA_DIR"] = saved
        self.assertEqual(action, "foreign")

    def test_r3_same_profile_live_owner_reuse(self):
        saved = os.environ.get("MARWANAOS_DATA_DIR")
        os.environ["MARWANAOS_DATA_DIR"] = self.tmp
        try:
            action, info = wb._wb_host_decision(self.port)
        finally:
            if saved is None:
                os.environ.pop("MARWANAOS_DATA_DIR", None)
            else:
                os.environ["MARWANAOS_DATA_DIR"] = saved
        self.assertEqual(action, "reuse")
        self.assertTrue(wb._pid_alive(info["pid"]))

    def test_r4_parent_ct_matches_real_process(self):
        info = self._info()
        pct = info.get("parent_create_time")
        self.assertIsNotNone(pct)
        import psutil
        actual = psutil.Process(os.getpid()).create_time()
        self.assertAlmostEqual(float(pct), actual, delta=2.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
