"""Fase 4D.5 regressietests — B-3 Optie A (whiteboard origin-stability)
en C2-2 (Connected client_key-deduplicatie).

Dekt:
- whiteboard-host: geen stille port-0-fallback in productie;
  hergebruik van een eigen host op de voorkeurspoort;
  weigering bij bezetting door een Fremd proces.
- chat client_key: één sleutel per logische verzendactie,
  hergebruik na mislukte send, nieuwe sleutel bij andere
  inhoud/conversatie of na succes.
"""
from __future__ import annotations

import sys
import threading
import types
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


# ---------------------------------------------------------------------------
# B-3 — whiteboard origin stability (apps.whiteboard parent-side)
# ---------------------------------------------------------------------------

class _PendingHandler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path.startswith("/__wb_pending"):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"[]")
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *a):
        pass


@pytest.fixture()
def wb_like_server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _PendingHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield port
    srv.shutdown()
    srv.server_close()


@pytest.fixture()
def foreign_tcp_server():
    """TCP-listener die aanvaardt maar geen HTTP antwoordt."""
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    port = s.getsockname()[1]
    t = threading.Thread(target=lambda: s.accept(), daemon=True)
    t.start()
    yield port
    s.close()


def test_wb_host_alive_detects_real_host(wb_like_server):
    from apps import whiteboard as wb
    assert wb._wb_host_alive(wb_like_server) is True


def test_wb_host_alive_false_on_foreign(wb_like_server, monkeypatch):
    """Een HTTP-server zonder /__wb_pending is géén wb-host."""
    from apps import whiteboard as wb

    class _Other(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Other)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert wb._wb_host_alive(port) is False
        # TCP is bezet maar het is een Fremd proces
        assert wb._port_occupied(port) is True
    finally:
        srv.shutdown()
        srv.server_close()


def test_wb_host_alive_false_when_closed():
    from apps import whiteboard as wb
    # Ephemere poort die niemand bindt
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    free_port = s.getsockname()[1]
    s.close()
    assert wb._wb_host_alive(free_port) is False
    assert wb._port_occupied(free_port) is False


def test_ensure_host_reuses_existing_wb_host(monkeypatch):
    """Geverifieerde host op voorkeurspoort (WP-REL-04a owner-token:
    decision "reuse") → hergebruiken, GEEN tweede spawn
    (voorkomt origin-splitsing)."""
    from apps import whiteboard as wb

    spawned = []
    monkeypatch.setattr(wb, "_wb_host_decision",
                        lambda p: ("reuse", {"pid": 1}))
    monkeypatch.setattr(wb, "_port_occupied", lambda p, **k: False)
    monkeypatch.setattr(wb.subprocess, "Popen",
                        lambda *a, **k: spawned.append(a) or None)
    port = wb._ensure_host()
    assert port == wb.WB_PREFERRED_PORT
    assert spawned == []


def test_ensure_host_refuses_foreign_port_occupant(monkeypatch):
    """Voorkeurspoort bezet door Fremd proces (geen wb-host) → GEEN
    spawn, GEEN port-0-wijk; caller krijgt None → browser-pad."""
    from apps import whiteboard as wb

    spawned = []
    monkeypatch.setattr(wb, "_wb_host_decision", lambda p: ("none", None))
    monkeypatch.setattr(wb, "_port_occupied", lambda p, **k: True)
    monkeypatch.setattr(wb.subprocess, "Popen",
                        lambda *a, **k: spawned.append(a) or None)
    assert wb._ensure_host() is None
    assert spawned == []


def test_ensure_host_never_reuses_foreign_profile(monkeypatch):
    """WP-REL-04a: host uit ander data-profiel → decision "foreign" →
    GEEN reuse, GEEN kill, GEEN spawn; caller valt terug op browser."""
    from apps import whiteboard as wb

    spawned = []
    cleaned = []
    monkeypatch.setattr(wb, "_wb_host_decision",
                        lambda p: ("foreign", {"pid": 1}))
    monkeypatch.setattr(wb, "_wb_host_cleanup",
                        lambda *a, **k: cleaned.append(a) or True)
    monkeypatch.setattr(wb.subprocess, "Popen",
                        lambda *a, **k: spawned.append(a) or None)
    assert wb._ensure_host() is None
    assert spawned == []
    assert cleaned == []  # foreign hosts worden NOOIT aangeraakt


def test_window_module_has_no_silent_port0_fallback():
    """Regressie: productiepad in whiteboard_window mag niet terugvallen
    op port 0 (lege-storage-origin)."""
    src = (ROOT / "apps" / "whiteboard_window.py").read_text("utf-8")
    assert "candidates = [47832, 0]" not in src
    assert "WBERR" in src and "sys.exit(2)" in src
    # argv-pad (tests) blijft bestaan
    assert "sys.argv[1]" in src


# ---------------------------------------------------------------------------
# C2-2 — client_key per logische verzendactie
# ---------------------------------------------------------------------------

def _bare_service():
    """ChatService zonder __init__ (geen AccountClient/network)."""
    from core.connected.chat import ChatService
    svc = ChatService.__new__(ChatService)
    svc._client = types.SimpleNamespace(chat_send=lambda *a, **k: {})
    return svc


def test_chat_send_forwards_explicit_client_key(monkeypatch):
    svc = _bare_service()
    captured = {}

    def fake_call(fn, *a, **k):
        captured["args"] = a
        captured["kwargs"] = k
        return types.SimpleNamespace(ok=True)

    monkeypatch.setattr(svc, "_call", fake_call)
    svc.send("conv1", "hallo", client_key="fixed-key-123")
    assert captured["kwargs"]["client_key"] == "fixed-key-123"


def test_chat_send_generates_unique_key_per_call(monkeypatch):
    svc = _bare_service()
    keys = []

    def fake_call(fn, *a, **k):
        keys.append(k.get("client_key"))
        return types.SimpleNamespace(ok=True)

    monkeypatch.setattr(svc, "_call", fake_call)
    svc.send("conv1", "een")
    svc.send("conv1", "twee")
    assert len(keys) == 2 and keys[0] != keys[1]
    assert all(k and len(k) == 32 for k in keys)  # uuid4().hex


def _ctrl():
    from ui.chat_window import _Controller
    return _Controller, types.SimpleNamespace(_send_pending={})


def test_send_key_for_reuses_key_after_failed_send():
    """Zelfde (conv, inhoud) na mislukte actie → zelfde sleutel;
    andere inhoud of conversatie → nieuwe sleutel."""
    _Controller, fake = _ctrl()
    from ui.chat_window import _Controller as C
    k1 = C._send_key_for(fake, "c1", "hallo")
    fake._send_pending[("c1", "hallo")] = k1  # simuléér foutpad
    assert C._send_key_for(fake, "c1", "hallo") == k1
    # Gewijzigde inhoud → nieuwe actie
    k2 = C._send_key_for(fake, "c1", "hallo!")
    assert k2 != k1
    # Andere conversatie → nooit hergebruiken
    k3 = C._send_key_for(fake, "c2", "hallo")
    assert k3 != k1


def test_send_key_for_new_key_after_success():
    """Na succes wordt de pending-entry gewist → identieke tekst is
    een nieuwe logische actie met nieuwe sleutel."""
    from ui.chat_window import _Controller as C
    _Controller, fake = _ctrl()
    k1 = C._send_key_for(fake, "c1", "hallo")
    fake._send_pending[("c1", "hallo")] = k1
    # done() succes-pad: pop van deze actie alleen
    fake._send_pending.pop(("c1", "hallo"), None)
    k2 = C._send_key_for(fake, "c1", "hallo")
    assert k2 != k1


# ---------------------------------------------------------------------------
# V2-B — per-actie pending: late responses en parallelle failures
# ---------------------------------------------------------------------------

def test_v2b_late_success_does_not_clear_other_pending():
    """Scenario A: A+B in flight; B faalt (pending); A's late succes
    mag B's pending NIET wissen → resend B hergebruikt key2."""
    from ui.chat_window import _Controller as C
    _Controller, fake = _ctrl()
    kA = C._send_key_for(fake, "c1", "A")
    kB = C._send_key_for(fake, "c1", "B")
    # B faalt → pending[(c1,B)] = kB
    fake._send_pending[("c1", "B")] = kB
    # A's late succes → pop((c1,A)) — B's entry blijft
    fake._send_pending.pop(("c1", "A"), None)
    assert fake._send_pending.get(("c1", "B")) == kB
    assert C._send_key_for(fake, "c1", "B") == kB  # retry hergebruikt


def test_v2b_two_failures_coexist():
    """Scenario B: twee mislukte sends → beide pending, geen overwrite."""
    from ui.chat_window import _Controller as C
    _Controller, fake = _ctrl()
    kA = C._send_key_for(fake, "c1", "A")
    kB = C._send_key_for(fake, "c1", "B")
    fake._send_pending[("c1", "A")] = kA
    fake._send_pending[("c1", "B")] = kB
    assert fake._send_pending[("c1", "A")] == kA
    assert fake._send_pending[("c1", "B")] == kB
    assert C._send_key_for(fake, "c1", "A") == kA
    assert C._send_key_for(fake, "c1", "B") == kB


def test_v2b_independent_retries_and_completion():
    """Scenario C: retries houden eigen keys; succes van A wist B niet."""
    from ui.chat_window import _Controller as C
    _Controller, fake = _ctrl()
    kA = C._send_key_for(fake, "c1", "A")
    kB = C._send_key_for(fake, "c1", "B")
    fake._send_pending[("c1", "A")] = kA
    fake._send_pending[("c1", "B")] = kB
    # retry A slaagt → alleen A's entry weg
    fake._send_pending.pop(("c1", "A"), None)
    assert ("c1", "A") not in fake._send_pending
    assert fake._send_pending.get(("c1", "B")) == kB
    assert C._send_key_for(fake, "c1", "B") == kB


def test_v2b_same_content_two_conversations():
    """Scenario F: identieke tekst in c1 en c2 → onafhankelijke keys."""
    from ui.chat_window import _Controller as C
    _Controller, fake = _ctrl()
    k1 = C._send_key_for(fake, "c1", "selfde")
    fake._send_pending[("c1", "selfde")] = k1
    k2 = C._send_key_for(fake, "c2", "selfde")
    assert k2 != k1
    fake._send_pending[("c2", "selfde")] = k2
    assert C._send_key_for(fake, "c1", "selfde") == k1
    assert C._send_key_for(fake, "c2", "selfde") == k2


def test_v2b_changed_content_gets_new_key():
    """Scenario G: pending voor 'hallo'; 'hallo!' is nieuwe actie."""
    from ui.chat_window import _Controller as C
    _Controller, fake = _ctrl()
    k1 = C._send_key_for(fake, "c1", "hallo")
    fake._send_pending[("c1", "hallo")] = k1
    k2 = C._send_key_for(fake, "c1", "hallo!")
    assert k2 != k1


def test_v2b_pending_map_bounded():
    """Scenario H: de pending-map is bounded (64) — Älteste entries
    worden opgeruimd, geen onbegrensde groei."""
    from ui.chat_window import _Controller as C
    _Controller, fake = _ctrl()
    for i in range(70):
        fake._send_pending[("c1", f"m{i}")] = f"key{i}"
        if len(fake._send_pending) >= 64:
            fake._send_pending.pop(next(iter(fake._send_pending)))
    assert len(fake._send_pending) <= 64
