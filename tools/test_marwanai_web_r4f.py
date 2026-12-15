"""R4f tests — controlled migration: UI preference, startup
state machine, fallback behaviour, IPC and config preservation.

All process/config boundaries are mocked — no real WebView2 spawn,
no Tk app, no config writes.
"""
from __future__ import annotations

import json
import sys
import threading
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from apps.marwanai_web import launcher  # noqa: E402


@pytest.fixture(autouse=True)
def _reset():
    launcher.reset_for_tests()
    yield
    launcher.reset_for_tests()


# ------------------------------------------------------------------
# preference
# ------------------------------------------------------------------

def test_pref_default_is_web(monkeypatch):
    import core.config as cc
    monkeypatch.setattr(cc, "load_config", lambda: {})
    assert launcher.ui_engine_pref() == "web"
    monkeypatch.setattr(cc, "load_config",
                        lambda: {"marwanai_ui_engine": "tk"})
    assert launcher.ui_engine_pref() == "tk"
    monkeypatch.setattr(cc, "load_config",
                        lambda: {"marwanai_ui_engine": "bogus"})
    assert launcher.ui_engine_pref() == "web"


def test_set_pref_persists_and_is_idempotent(monkeypatch):
    import core.config as cc
    saved = {}
    monkeypatch.setattr(cc, "load_config", lambda: {"x": 1})
    monkeypatch.setattr(cc, "save_config",
                        lambda cfg: saved.update(cfg))
    assert launcher.set_ui_engine_pref("tk") is True
    assert saved["marwanai_ui_engine"] == "tk"
    assert saved["x"] == 1                      # other config kept
    assert launcher.set_ui_engine_pref("web") is True
    assert saved["marwanai_ui_engine"] == "web"
    # invalid engine coerces to web, never crashes
    assert launcher.set_ui_engine_pref("nonsense") is True
    assert saved["marwanai_ui_engine"] == "web"


# ------------------------------------------------------------------
# state machine
# ------------------------------------------------------------------

class _FakeProc:
    def __init__(self, lines=(), exit_code=None):
        self.stdout = iter([l + "\n" for l in lines])
        self._exit = exit_code
        self.killed = False

    def poll(self):
        return self._exit

    def kill(self):
        self.killed = True
        self._exit = -9


def _patch_spawn(monkeypatch, proc):
    import subprocess as sp
    calls = []

    def fake_popen(cmd, **kw):
        calls.append((cmd, kw))
        return proc
    monkeypatch.setattr(sp, "Popen", fake_popen)
    monkeypatch.setattr(launcher, "webview2_runtime_present",
                        lambda: True)
    # launcher imports assign_kill_on_close lazily from core.proc_guard
    import core.proc_guard as pg
    monkeypatch.setattr(pg, "assign_kill_on_close", lambda p: True)
    return calls


def test_start_prefers_web_and_returns_proc(monkeypatch):
    import core.config as cc
    monkeypatch.setattr(cc, "load_config", lambda: {})
    proc = _FakeProc(["MWAIPORT 51234", "MWAIREADY ok"],
                     exit_code=None)
    calls = _patch_spawn(monkeypatch, proc)
    # poll() must stay None while "running" — use a proc that never exits
    proc._exit = None
    out = launcher.start_web_workspace(app=None)
    assert out is proc
    assert calls and "--workspace" in calls[0][0]
    assert launcher.last_error() is None


def test_start_respects_tk_pref(monkeypatch):
    import core.config as cc
    monkeypatch.setattr(cc, "load_config",
                        lambda: {"marwanai_ui_engine": "tk"})
    calls = _patch_spawn(monkeypatch, _FakeProc())
    assert launcher.start_web_workspace(app=None) is None
    assert calls == []                       # never spawned


def test_start_no_runtime_falls_back_with_code(monkeypatch):
    import core.config as cc
    monkeypatch.setattr(cc, "load_config", lambda: {})
    calls = _patch_spawn(monkeypatch, _FakeProc())
    monkeypatch.setattr(launcher, "webview2_runtime_present",
                        lambda: False)
    assert launcher.start_web_workspace(app=None) is None
    assert launcher.last_error() == "NO_WEBVIEW2_RUNTIME"
    assert calls == []
    # cooldown: second attempt does not even re-probe
    assert launcher.start_web_workspace(app=None) is None
    assert launcher.last_error() == "cooldown"


def test_start_early_exit_kills_and_cools_down(monkeypatch):
    import core.config as cc
    monkeypatch.setattr(cc, "load_config", lambda: {})
    proc = _FakeProc([], exit_code=1)
    _patch_spawn(monkeypatch, proc)
    assert launcher.start_web_workspace(app=None) is None
    assert launcher.last_error() == "EARLY_EXIT"
    assert proc.killed
    # second open goes straight to fallback (no respawn loop)
    assert launcher.start_web_workspace(app=None) is None
    assert launcher.last_error() == "cooldown"


def test_start_handshake_timeout_falls_back(monkeypatch):
    import core.config as cc
    monkeypatch.setattr(cc, "load_config", lambda: {})
    proc = _FakeProc(["MWAIPORT 5000"], exit_code=None)
    proc._exit = None
    _patch_spawn(monkeypatch, proc)
    # shrink timeouts for the test
    monkeypatch.setattr(launcher, "PORT_TIMEOUT_S", 0.5)
    monkeypatch.setattr(launcher, "READY_TIMEOUT_S", 0.5)
    assert launcher.start_web_workspace(app=None) is None
    assert launcher.last_error().startswith("HANDSHAKE_FAIL")
    assert proc.killed


def test_start_failure_never_writes_config(monkeypatch):
    """A temporary failure must not permanently change the user's
    preference — save_config must never be called by the launcher."""
    import core.config as cc
    writes = []
    monkeypatch.setattr(cc, "load_config", lambda: {})
    monkeypatch.setattr(cc, "save_config",
                        lambda cfg: writes.append(cfg))
    monkeypatch.setattr(launcher, "webview2_runtime_present",
                        lambda: False)
    launcher.start_web_workspace(app=None)
    assert writes == []


def test_start_is_idempotent_across_calls(monkeypatch):
    """WP-UNIFIED-APP-EXPERIENCE-01: herhaalde opens hergebruiken de
    draaiende workspace (focus), er spawn nooit een tweede child —
    subprocess-vensters staan niet in OPEN_WINDOWS, dus zonder deze
    guard werd elke activate_app een duplicaat."""
    import core.config as cc
    monkeypatch.setattr(cc, "load_config", lambda: {})
    procs = []

    def fake_popen(cmd, **kw):
        p = _FakeProc(["MWAIPORT 1", "MWAIREADY ok"], exit_code=None)
        p._exit = None
        procs.append(p)
        return p
    import subprocess as sp
    monkeypatch.setattr(sp, "Popen", fake_popen)
    monkeypatch.setattr(launcher, "webview2_runtime_present",
                        lambda: True)
    focused = []
    monkeypatch.setattr(launcher, "_focus_workspace",
                        lambda proc: focused.append(proc) or True)
    assert launcher.start_web_workspace(app=None) is procs[0]
    assert launcher.start_web_workspace(app=None) is procs[0]
    assert len(procs) == 1                     # single instance
    assert focused == [procs[0]]               # tweede call = focus


# ------------------------------------------------------------------
# Math Studio IPC
# ------------------------------------------------------------------

def test_tk_ipc_opens_mathstudio_on_main_thread():
    """The IPC endpoint must marshal open_math_studio through
    app.after (Tk main thread), never call it directly."""
    posted = []
    scheduled = []

    class FakeApp:
        def after(self, ms, fn):
            scheduled.append(fn)

    port = launcher._start_tk_ipc(FakeApp())
    assert port
    try:
        doc = {"id": "d1", "blocks": []}
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/__mwai_mathstudio",
            data=json.dumps({"document": doc}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=5) as r:
            assert r.status == 200
        assert len(scheduled) == 1             # marshalled, not direct
        # run the scheduled callable with a mocked open_math_studio
        import apps.math_studio as ms
        orig = ms.open_math_studio
        try:
            ms.open_math_studio = lambda app, document=None: posted.append(
                document)
            scheduled[0]()
        finally:
            ms.open_math_studio = orig
        assert posted == [doc]
    finally:
        launcher._stop_tk_ipc()


def test_tk_ipc_rejects_missing_or_invalid_document():
    """R4h finding: a POST without a document dict must not schedule a
    blank Math Studio window — reject with 400 before app.after."""
    scheduled = []

    class FakeApp:
        def after(self, ms, fn):
            scheduled.append(fn)

    port = launcher._start_tk_ipc(FakeApp())
    assert port
    try:
        for payload in ({}, {"document": None}, {"document": "x"},
                        {"document": [1, 2]}):
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/__mwai_mathstudio",
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json"}, method="POST")
            try:
                urllib.request.urlopen(req, timeout=5)
                raise AssertionError(f"{payload} unexpectedly accepted")
            except urllib.error.HTTPError as e:
                assert e.code == 400
        assert scheduled == []
        # valid document still accepted
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/__mwai_mathstudio",
            data=json.dumps({"document": {"id": "d", "blocks": []}}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=5) as r:
            assert r.status == 200
        assert len(scheduled) == 1
    finally:
        launcher._stop_tk_ipc()


def test_tk_ipc_requires_app_with_after():
    assert launcher._start_tk_ipc(None) is None
    assert launcher._start_tk_ipc(object()) is None


def test_remote_mathstudio_open_posts_document():
    """host._remote_mathstudio_open must POST {"document": ...} to the
    parent IPC port."""
    from apps.marwanai_web.host import _remote_mathstudio_open
    received = []

    class H(__import__("http.server", fromlist=["BaseHTTPRequestHandler"])
            .BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            received.append(json.loads(self.rfile.read(n)))
            self.send_response(200); self.end_headers()
            self.wfile.write(b"{}")

    from http.server import ThreadingHTTPServer
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        opener = _remote_mathstudio_open(port)
        doc = {"blocks": [{"type": "text"}]}
        opener(doc)
        assert received == [{"document": doc}]
    finally:
        httpd.shutdown()


# ------------------------------------------------------------------
# notify + wiring checks
# ------------------------------------------------------------------

def test_notify_fallback_never_raises(monkeypatch):
    launcher._last_error = "TEST"
    # notification_service may not exist in test env — must swallow
    launcher.notify_fallback(app=None)


def test_open_marwana_chat_uses_launcher():
    """Source-level guard: the entrypoint must route through the
    launcher state machine, not call the web host directly."""
    src = (REPO / "apps" / "marwana_chat.py").read_text(
        encoding="utf-8")
    assert "start_web_workspace" in src
    assert "ui_engine_pref" in src
    assert "notify_fallback" in src
    # the old direct in-process call must be gone
    assert "open_marwanai_web(app)" not in src


def test_workspace_entry_exists():
    src = (REPO / "apps" / "marwanai_web" / "host.py").read_text(
        encoding="utf-8")
    assert "def workspace_main" in src
    assert "MWAIPORT" in src and "MWAIREADY" in src
    assert "--workspace" in src
    main_src = (REPO / "main.py").read_text(encoding="utf-8")
    assert "--marwanai-web" in main_src
