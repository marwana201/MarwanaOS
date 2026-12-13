"""R4e stress & stability tests — long answers, rapid sends, cancel
hygiene, session-switch storms, regenerate guards and leak checks.

Same fixture style as test_marwanai_web_r4d.py: provider boundaries are
mocked via ChatEngine(deps=...) and session storage is redirected to
tmp_path — no Ollama/cloud call and no real chat_sessions.json write.
"""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from apps.marwanai_web.bridge import (  # noqa: E402
    BRIDGE_VERSION, Bridge, E_VALIDATION)
from apps.marwanai_web.chat_engine import ChatEngine  # noqa: E402


def env(op, payload=None, rid="r1", session=None, v=BRIDGE_VERSION):
    return {"v": v, "id": rid, "op": op, "session": session,
            "payload": payload or {}}


def wait_for(pred, timeout=20.0, interval=0.02):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pred():
            return True
        time.sleep(interval)
    return False


def events_of(events, etype):
    return [e for e in events if e.get("type") == etype]


def _fake_stream(text="Antwoord", chunk=7, delay=0.0):
    def stream(model, history, message, cancel_event, diagnostics,
               mode, **kwargs):
        diagnostics.setdefault("backend", "mock")
        for i in range(0, len(text), chunk):
            if cancel_event.is_set():
                return
            if delay:
                time.sleep(delay)
            yield text[i:i + chunk]
    return stream


def _base_deps(**over):
    deps = {
        "ollama_chat_stream": _fake_stream(),
        "plan_for_chat": lambda *a, **kw: (None, False),
        "resolve_model_mode": lambda name=None, models=None: {
            "name": "Mock", "model": "mock-local", "available": True,
            "context_size": 8192, "temperature": 0.7},
        "ollama_chat": lambda *a, **kw: "Mock titel",
        "remember_fact": lambda *a, **kw: True,
    }
    deps.update(over)
    return deps


@pytest.fixture
def rig(tmp_path, monkeypatch):
    import core.chat_sessions as cs
    monkeypatch.setattr(cs, "SESSIONS_FILE",
                        tmp_path / "chat_sessions.json")
    events = []
    bridge = Bridge(event_sink=events.append)
    engine = ChatEngine(bridge, deps=_base_deps())
    bridge.attach_engine(engine)
    return SimpleNamespace(bridge=bridge, engine=engine,
                           events=events, tmp=tmp_path)


def _send(bridge, rid, text="hallo daar", session=None):
    return bridge.dispatch(env("chat.send",
                               {"text": text, "session": session},
                               rid=rid))


def _wait_idle(rig, timeout=15.0):
    return wait_for(lambda: not rig.engine._active, timeout=timeout)


# ------------------------------------------------------------------
# attachment preview (R4e)
# ------------------------------------------------------------------

def test_attachment_preview_image_only_and_capped(rig, tmp_path):
    png = tmp_path / "foto.png"
    png.write_bytes(b"\x89PNG" + b"0" * 100)
    txt = tmp_path / "notities.txt"
    txt.write_text("tekst", encoding="utf-8")
    rig.bridge.dispatch(env("attachments.add",
                            {"paths": [str(png), str(txt)]}))
    r = rig.bridge.dispatch(env("attachments.preview",
                                {"name": "foto.png"}))
    assert r["ok"]
    assert r["data"]["data_url"].startswith("data:image/png;base64,")
    # non-image rejected; unknown name rejected
    for name in ("notities.txt", "weg.png"):
        r = rig.bridge.dispatch(env("attachments.preview", {"name": name}))
        assert r["ok"] is False and r["error"]["code"] == E_VALIDATION
    # oversized image -> honest reason, no data
    big = tmp_path / "groot.jpg"
    big.write_bytes(b"\xff\xd8" + b"0" * (800 * 1024 + 10))
    rig.bridge.dispatch(env("attachments.add", {"paths": [str(big)]}))
    r = rig.bridge.dispatch(env("attachments.preview", {"name": "groot.jpg"}))
    assert r["ok"] and r["data"]["data_url"] is None
    assert r["data"]["reason"] == "too_large"


# ------------------------------------------------------------------
# long answers / chunk ordering
# ------------------------------------------------------------------

def test_long_answer_chunk_order_and_single_persist(rig):
    """A ~6k-char answer streamed in tiny chunks must arrive ordered,
    lossless, and persist exactly once."""
    long_text = ("Stap %04d: formule $x^{%d} + \\frac{%d}{%d}$ "
                 "met uitleg over differentiëren.\n" % (0, 2, 1, 3)) * 90
    long_text = long_text[:6000]
    rig.engine._deps["ollama_chat_stream"] = _fake_stream(
        text=long_text, chunk=11)

    r = _send(rig.bridge, "r1", "lange vraag")
    assert r["ok"] and r["data"]["accepted"]
    assert wait_for(lambda: len(events_of(rig.events, "stream.done")))
    assert _wait_idle(rig)

    chunks = [e["payload"]["text"]
              for e in events_of(rig.events, "stream.chunk")]
    joined = "".join(chunks)
    assert joined == long_text, "chunk stream lost or reordered text"
    # exactly one stream.start / one chat.message for this exchange
    assert len(events_of(rig.events, "stream.start")) == 1
    msgs = events_of(rig.events, "chat.message")
    assert len(msgs) == 1
    sid = r["data"]["session_id"]
    from core.chat_sessions import get_session
    rec = [m for m in get_session(sid)["messages"]
           if m["role"] == "assistant"]
    assert len(rec) == 1 and rec[0]["content"] == long_text


def test_streaming_partial_latex_never_breaks_done(rig):
    """Chunks that split mid-$...$ must still produce a well-formed
    stream.done + persisted message (frontend re-renders per chunk;
    backend contract is just ordered text)."""
    tricky = "Eerst $\\frac{a}{b" + "}" * 1 + "$ dan $x^2$ en " \
             "tenslotte $y = \\sum_{i=1}^{n} i$ klaar."
    rig.engine._deps["ollama_chat_stream"] = _fake_stream(
        text=tricky, chunk=3)
    r = _send(rig.bridge, "r1", "formules")
    assert wait_for(lambda: events_of(rig.events, "stream.done"))
    assert _wait_idle(rig)
    msgs = events_of(rig.events, "chat.message")
    assert msgs and msgs[0]["payload"]["message"]["content"] == tricky


# ------------------------------------------------------------------
# rapid interaction
# ------------------------------------------------------------------

def test_second_send_while_busy_is_rejected(rig):
    def blocking(model, history, message, cancel_event,
                 diagnostics, mode, **kw):
        yield "begin"
        while not cancel_event.is_set():
            time.sleep(0.01)
    rig.engine._deps["ollama_chat_stream"] = blocking

    r1 = _send(rig.bridge, "r1", "een")
    assert r1["data"]["accepted"]
    r2 = _send(rig.bridge, "r2", "twee", session=r1["data"]["session_id"])
    # second send must not double-process: rejected or accepted-False
    assert (not r2["ok"]) or r2["data"].get("accepted") is False
    rig.bridge.dispatch(env("chat.cancel",
                            {"request_id": r1["data"]["request_id"]},
                            rid="cx"))
    assert wait_for(lambda: events_of(rig.events, "stream.cancelled"))
    assert _wait_idle(rig)


def test_many_sequential_sends_no_leak(rig):
    """8 back-to-back exchanges: every stream.done exactly once, every
    exchange persisted, engine returns to idle, no waiter/canceller
    residue in the bridge."""
    sid = None
    for i in range(8):
        r = _send(rig.bridge, f"seq{i}", f"vraag {i}", session=sid)
        assert r["data"]["accepted"]
        sid = r["data"]["session_id"]
        assert wait_for(lambda: len(events_of(rig.events, "stream.done"))
                        >= i + 1, timeout=30)
        assert _wait_idle(rig)
    done = events_of(rig.events, "stream.done")
    assert len(done) == 8
    # request ids unique across the whole run
    rids = [e["payload"]["request_id"] for e in done]
    assert len(set(rids)) == 8
    from core.chat_sessions import get_session
    msgs = get_session(sid)["messages"]
    assert len(msgs) == 16  # 8 user + 8 assistant, nothing lost
    # bridge registries drained
    b = rig.bridge
    for attr in ("_waiters", "_cancellers"):
        reg = getattr(b, attr, None)
        if reg is not None:
            assert not reg, f"{attr} leaked: {list(reg)[:5]}"


def test_cancel_mid_stream_no_late_overwrite(rig):
    """Cancel must prevent persistence of a partial exchange; a follow-up
    send in the same session must still complete cleanly."""
    def slow(model, history, message, cancel_event,
             diagnostics, mode, **kw):
        yield "de"
        for _ in range(400):
            if cancel_event.is_set():
                return
            yield "x"
            time.sleep(0.005)
    rig.engine._deps["ollama_chat_stream"] = slow

    r = _send(rig.bridge, "r1", " annuleren-test")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.chunk"))
    rig.bridge.dispatch(env("chat.cancel",
                            {"request_id": r["data"]["request_id"]},
                            rid="cx"))
    assert wait_for(lambda: events_of(rig.events, "stream.cancelled"))
    assert _wait_idle(rig)
    # cancelled exchange must not be persisted
    from core.chat_sessions import get_session
    msgs = get_session(sid)["messages"]
    assert not any(m["role"] == "assistant" for m in msgs), msgs

    # follow-up works normally (first exchange was cancelled, so the
    # session's first stream.done is this one)
    r2 = _send(rig.bridge, "r2", "opnieuw", session=sid)
    assert r2["data"]["accepted"]
    assert wait_for(lambda: len(events_of(rig.events, "stream.done")) == 1)
    assert _wait_idle(rig)


def test_regenerate_rejected_during_active_stream(rig):
    _rid, sid = None, None
    def blocking(model, history, message, cancel_event,
                 diagnostics, mode, **kw):
        yield "begin"
        while not cancel_event.is_set():
            time.sleep(0.01)
    rig.engine._deps["ollama_chat_stream"] = blocking
    # first complete exchange (fast stream)
    rig.engine._deps["ollama_chat_stream"] = _fake_stream()
    r = _send(rig.bridge, "r0", "basis")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"))
    assert _wait_idle(rig)
    # now a blocking stream + regenerate attempt
    rig.engine._deps["ollama_chat_stream"] = blocking
    r1 = _send(rig.bridge, "r1", "tweede", session=sid)
    assert wait_for(lambda: events_of(rig.events, "stream.chunk"))
    g = rig.bridge.dispatch(env("chat.regenerate",
                                {"session": sid}, rid="g1"))
    assert g["ok"] is False or g["data"].get("accepted") is False
    rig.bridge.dispatch(env("chat.cancel",
                            {"request_id": r1["data"]["request_id"]},
                            rid="cx"))
    assert wait_for(lambda: events_of(rig.events, "stream.cancelled"))
    assert _wait_idle(rig)


def test_session_delete_cancels_active_stream(rig):
    """Deleting the session that owns an in-flight generation must
    cancel it — no orphan stream, no crash."""
    def blocking(model, history, message, cancel_event,
                 diagnostics, mode, **kw):
        yield "begin"
        while not cancel_event.is_set():
            time.sleep(0.01)
    rig.engine._deps["ollama_chat_stream"] = blocking
    r = _send(rig.bridge, "r1", "verwijder mij")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.chunk"))
    d = rig.bridge.dispatch(env("session.delete", {"id": sid}, rid="d1"))
    assert d["ok"]
    assert wait_for(lambda: events_of(rig.events, "stream.cancelled") or
                    events_of(rig.events, "stream.done") or
                    events_of(rig.events, "stream.error"), timeout=15)
    assert _wait_idle(rig)
    # no events may still arrive for the deleted session afterwards
    n_events = len(rig.events)
    time.sleep(0.3)
    late = [e for e in rig.events[n_events:]
            if e.get("session") == sid and
            e.get("type", "").startswith("stream.")]
    assert not late, f"late stream events for deleted session: {late}"


def test_session_switch_storm_events_stay_tagged(rig):
    """Rapid session switching during a stream: every stream event is
    tagged with its originating session id — the frontend routes by
    request_id/session, never by arrival order."""
    sid_a = rig.bridge.dispatch(
        env("session.create", {}, rid="ca"))["data"]["id"]
    sid_b = rig.bridge.dispatch(
        env("session.create", {}, rid="cb"))["data"]["id"]
    rig.engine._deps["ollama_chat_stream"] = _fake_stream(
        text=" Antwoord " * 60, chunk=9, delay=0.002)
    r = _send(rig.bridge, "r1", "storm", session=sid_a)
    rid = r["data"]["request_id"]
    # switch selects mid-flight (bridge ops are synchronous bookkeeping)
    rig.bridge.dispatch(env("session.get", {"id": sid_b}, rid="g1"))
    rig.bridge.dispatch(env("session.get", {"id": sid_a}, rid="g2"))
    rig.bridge.dispatch(env("session.get", {"id": sid_b}, rid="g3"))
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert _wait_idle(rig)
    for et in ("stream.start", "stream.chunk", "stream.done"):
        evs = events_of(rig.events, et)
        assert evs, et
        assert all(e.get("session") == sid_a for e in evs), \
            f"{et} events leaked to wrong session"
        assert all(e["payload"].get("request_id") == rid for e in evs
                   if et != "stream.start" or True)


def test_engine_shutdown_cancels_everything(rig):
    """Window-close path: engine.shutdown must cancel in-flight work
    and leave no active generation."""
    def blocking(model, history, message, cancel_event,
                 diagnostics, mode, **kw):
        yield "begin"
        while not cancel_event.is_set():
            time.sleep(0.01)
    rig.engine._deps["ollama_chat_stream"] = blocking
    r = _send(rig.bridge, "r1", "shutdown test")
    assert wait_for(lambda: events_of(rig.events, "stream.chunk"))
    rig.engine.shutdown()
    assert wait_for(lambda: not rig.engine._active, timeout=15)
    # further sends are rejected cleanly, not crashed
    r2 = _send(rig.bridge, "r2", "na shutdown")
    assert (not r2["ok"]) or r2["data"].get("accepted") is False


def test_event_ordering_per_exchange(rig):
    """Per request_id the event sequence must be strictly
    start -> (status|chunk)* -> done|error|cancelled."""
    rig.engine._deps["ollama_chat_stream"] = _fake_stream(
        text=" Alfa beta gamma delta. " * 12, chunk=8)
    _send(rig.bridge, "r1", "volgorde")
    assert wait_for(lambda: events_of(rig.events, "stream.done"))
    assert _wait_idle(rig)
    rid = events_of(rig.events, "stream.done")[0]["payload"]["request_id"]
    seq = [e["type"] for e in rig.events
           if e.get("type", "").startswith(("stream.", "chat."))
           and (e.get("payload") or {}).get("request_id") == rid
           or (e.get("type") == "stream.start" and
               (e.get("payload") or {}).get("request_id") == rid)]
    # chat.message has no request_id — filter stream.* only for order
    seq = [e["type"] for e in rig.events
           if e.get("type", "").startswith("stream.")
           and (e.get("payload") or {}).get("request_id") == rid]
    assert seq[0] == "stream.start", seq[:3]
    assert seq[-1] in ("stream.done", "stream.error", "stream.cancelled")
    mid = seq[1:-1]
    assert all(t in ("stream.chunk", "stream.status") for t in mid), seq
    # no events after terminal
    term = seq.index(seq[-1])
    assert all(e in ("stream.done", "stream.error", "stream.cancelled")
               for e in seq[term:]) or len(seq[term:]) == 1
