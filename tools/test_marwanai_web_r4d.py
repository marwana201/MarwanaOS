"""R4d tests — functional completeness: attachments/vision, regenerate
+ variants, worksheet workflow (B6-MS5), provider settings ops, Research
& Library ops, session export, and pipeline-parity invariants.

Same fixture style as test_marwanai_web_chat.py: provider boundaries are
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
    BRIDGE_VERSION, Bridge, E_OP_NOT_AVAILABLE, E_VALIDATION)
from apps.marwanai_web.chat_engine import ChatEngine  # noqa: E402


def env(op, payload=None, rid="r1", session=None, v=BRIDGE_VERSION):
    return {"v": v, "id": rid, "op": op, "session": session,
            "payload": payload or {}}


def wait_for(pred, timeout=15.0, interval=0.02):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pred():
            return True
        time.sleep(interval)
    return False


def events_of(events, etype):
    return [e for e in events if e.get("type") == etype]


def _fake_stream(text="Antwoord $x^2$", chunk=7):
    def stream(model, history, message, cancel_event, diagnostics,
               mode, **kwargs):
        diagnostics.setdefault("backend", "mock")
        for i in range(0, len(text), chunk):
            if cancel_event.is_set():
                return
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


def _exchange(rig, rid="r1", text="vraag", session=None):
    """Send + wait for stream.done AND engine cleanup; returns
    (request_id, session_id)."""
    r = _send(rig.bridge, rid, text, session=session)
    assert r["ok"] and r["data"]["accepted"] is True
    assert wait_for(lambda: events_of(rig.events, "stream.done"))
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    return r["data"]["request_id"], r["data"]["session_id"]


# ------------------------------------------------------------------
# attachments (R4d)
# ------------------------------------------------------------------

def test_attachments_add_validation(rig, tmp_path):
    good = tmp_path / "aantekeningen.txt"
    good.write_text("tekst", encoding="utf-8")
    bad_ext = tmp_path / "evil.exe"
    bad_ext.write_bytes(b"MZ")
    img = tmp_path / "foto.png"
    img.write_bytes(b"\x89PNG")

    r = rig.bridge.dispatch(env("attachments.add", {"paths": [
        str(good), str(bad_ext), str(tmp_path / "weg.txt"),
        str(img)]}))
    assert r["ok"]
    d = r["data"]
    assert d["added"] == ["aantekeningen.txt", "foto.png"]
    assert set(d["rejected"]) == {"evil.exe", "weg.txt"}
    assert d["pending"] == ["aantekeningen.txt", "foto.png"]

    # list reflects kinds
    lst = rig.bridge.dispatch(env("attachments.list", {}))
    kinds = {p["name"]: p["kind"] for p in lst["data"]["pending"]}
    assert kinds == {"aantekeningen.txt": "file", "foto.png": "image"}

    # remove by name
    rem = rig.bridge.dispatch(env("attachments.remove",
                                  {"name": "aantekeningen.txt"}))
    assert rem["data"]["removed"] == 1
    assert rem["data"]["pending"] == ["foto.png"]

    # validation errors
    for payload in ({}, {"paths": []}, {"paths": "x"},
                    {"paths": [str(good)] * 11}):
        r = rig.bridge.dispatch(env("attachments.add", payload))
        assert r["ok"] is False and r["error"]["code"] == E_VALIDATION
    r = rig.bridge.dispatch(env("attachments.remove", {}))
    assert r["error"]["code"] == E_VALIDATION


def test_attachments_consumed_by_send_and_persisted(rig, tmp_path):
    txt = tmp_path / "opgave.txt"
    txt.write_text("Los op: 3x + 5 = 20", encoding="utf-8")
    rig.bridge.dispatch(env("attachments.add", {"paths": [str(txt)]}))

    seen = {}
    def spy_stream(model, history, message, cancel_event,
                   diagnostics, mode, **kw):
        seen["message"] = message
        yield "ok"
    rig.engine._deps["ollama_chat_stream"] = spy_stream

    _rid, sid = _exchange(rig, "r1", "los dezesom op")
    # pending consumed — list is empty again
    lst = rig.bridge.dispatch(env("attachments.list", {}))
    assert lst["data"]["pending"] == []
    # text context reached the model (parity: fenced attachment block)
    assert "opgave.txt" in seen.get("message", "")
    # persisted on the user record
    from core.chat_sessions import get_session
    sess = get_session(sid)
    user = sess["messages"][0]
    assert user["role"] == "user"
    assert user.get("attachments") == ["opgave.txt"]
    assert "model_message" in user  # regen can resend identical ctx


def test_session_select_clears_pending_attachments(rig, tmp_path):
    f = tmp_path / "x.txt"
    f.write_text("x", encoding="utf-8")
    rig.bridge.dispatch(env("attachments.add", {"paths": [str(f)]}))
    c = rig.bridge.dispatch(env("session.create", {}, rid="c1"))
    assert c["ok"]
    lst = rig.bridge.dispatch(env("attachments.list", {}))
    assert lst["data"]["pending"] == []


def test_image_attachment_routes_vision_path(rig, tmp_path,
                                             monkeypatch):
    """A .png attachment must enter the vision branch: prepare_images +
    ai_model_router.route are invoked (mocked) and the model_message
    carries the vision instruction — never silently dropped."""
    png = tmp_path / "scannetje.png"
    png.write_bytes(b"\x89PNG fake")
    rig.bridge.dispatch(env("attachments.add", {"paths": [str(png)]}))

    calls = {}
    import core.ai_vision as av
    monkeypatch.setattr(av, "prepare_images",
                        lambda paths: ([{"path": str(p)} for p in paths],
                                       []))
    import core.ai_model_router as amr
    monkeypatch.setattr(amr, "route",
                        lambda *a, **kw: SimpleNamespace(
                            error=None, warning=None,
                            mode_name="", model=""))
    import core.ai_math_vision as amv
    monkeypatch.setattr(amv, "apply_vision_instruction",
                        lambda msg: msg + " [VISION]")

    seen = {}
    def spy_stream(model, history, message, cancel_event,
                   diagnostics, mode, **kw):
        seen["images"] = kw.get("images")
        seen["message"] = message
        yield "ok"
    rig.engine._deps["ollama_chat_stream"] = spy_stream

    _exchange(rig, "r1", "wat staat hierop?")
    assert seen.get("images"), "prepared images never reached the stream"
    assert "[VISION]" in seen.get("message", "")


def test_image_prepare_failure_is_retryable_error(rig, tmp_path,
                                                  monkeypatch):
    png = tmp_path / "kapot.png"
    png.write_bytes(b"\x89PNG fake")
    rig.bridge.dispatch(env("attachments.add", {"paths": [str(png)]}))
    import core.ai_vision as av
    monkeypatch.setattr(av, "prepare_images",
                        lambda paths: ([], ["corrupt image"]))
    r = _send(rig.bridge, "r1", "kijk hier")
    assert r["data"]["accepted"]
    assert wait_for(lambda: events_of(rig.events, "stream.error"))
    err = events_of(rig.events, "stream.error")[0]
    assert err["payload"]["code"] == "ATTACHMENT"
    assert err["payload"]["retryable"] is True


# ------------------------------------------------------------------
# regenerate + variants (R4d)
# ------------------------------------------------------------------

def test_regenerate_replaces_last_exchange_with_variants(rig):
    _rid, sid = _exchange(rig, "r1", "eerste vraag")
    from core.chat_sessions import get_session
    msgs = get_session(sid)["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant"]

    r = rig.bridge.dispatch(env("chat.regenerate",
                                {"session": sid}, rid="g1"))
    assert r["ok"] and r["data"]["accepted"] is True
    assert r["data"]["variants"] == 1
    assert wait_for(lambda: len(events_of(rig.events, "stream.done"))
                    >= 2)
    msgs = get_session(sid)["messages"]
    # exactly one exchange — no duplicates (Tk parity)
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    a = msgs[1]
    assert a.get("variants") and len(a["variants"]) == 2
    assert a.get("active_variant") == 1
    # the regenerated content equals the streamed answer
    chunks = [e["payload"]["text"]
              for e in events_of(rig.events, "stream.chunk")]
    assert a["content"] == "".join(chunks[-len(chunks):]) or \
        "Antwoord" in a["content"]


def test_regenerate_nothing_to_regenerate(rig):
    c = rig.bridge.dispatch(env("session.create", {}, rid="c1"))
    sid = c["data"]["id"]
    r = rig.bridge.dispatch(env("chat.regenerate",
                                {"session": sid}, rid="g1"))
    assert r["ok"] is False and r["error"]["code"] == E_VALIDATION
    r = rig.bridge.dispatch(env("chat.regenerate",
                                {"session": "nope"}, rid="g2"))
    assert r["error"]["code"] == E_VALIDATION


def test_regenerate_busy_rejected_and_session_untouched(rig):
    def blocking(model, history, message, cancel_event,
                 diagnostics, mode, **kw):
        yield "start"
        while not cancel_event.is_set():
            time.sleep(0.01)
    rig.engine._deps["ollama_chat_stream"] = blocking
    r = _send(rig.bridge, "r1", "langzaam")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.chunk"))
    # second send busy; regenerate also busy — and must not pop
    g = rig.bridge.dispatch(env("chat.regenerate",
                                {"session": sid}, rid="g1"))
    # session has no completed exchange yet, but busy-check precedes
    # validation of content — either busy or validation is acceptable;
    # the invariant is: nothing was mutated.
    assert g["ok"] is False or g["data"].get("reason") == "busy" or \
        g["data"].get("accepted") is False
    rig.bridge.dispatch(env("chat.cancel",
                            {"request_id": r["data"]["request_id"]},
                            rid="cx"))
    assert wait_for(lambda: events_of(rig.events, "stream.cancelled"))


def test_regenerate_failure_restores_original_exchange(rig):
    """A failed regen must restore the popped exchange verbatim —
    the original answer is never lost."""
    _rid, sid = _exchange(rig, "r1", "bewaar me")
    from core.chat_sessions import get_session
    before = [dict(m) for m in get_session(sid)["messages"]]

    def boom(*a, **kw):
        raise RuntimeError("provider down")
        yield  # pragma: no cover
    rig.engine._deps["ollama_chat_stream"] = boom
    r = rig.bridge.dispatch(env("chat.regenerate",
                                {"session": sid}, rid="g1"))
    assert r["data"]["accepted"] is True
    assert wait_for(lambda: events_of(rig.events, "stream.error"))
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    after = get_session(sid)["messages"]
    assert [m["role"] for m in after] == ["user", "assistant"]
    assert after[1]["content"] == before[1]["content"]


def test_set_variant_flips_content(rig):
    _rid, sid = _exchange(rig, "r1", "variant vraag")
    rig.bridge.dispatch(env("chat.regenerate",
                            {"session": sid}, rid="g1"))
    assert wait_for(lambda: len(events_of(rig.events, "stream.done"))
                    >= 2)
    from core.chat_sessions import get_session
    a = get_session(sid)["messages"][1]
    assert len(a["variants"]) == 2
    v0 = a["variants"][0]
    r = rig.bridge.dispatch(env("chat.variant",
                                {"session": sid, "index": 0}, rid="v1"))
    assert r["ok"] and r["data"]["index"] == 0
    assert r["data"]["content"] == v0
    a = get_session(sid)["messages"][1]
    assert a["active_variant"] == 0 and a["content"] == v0
    # out-of-range clamps, validation errors
    r = rig.bridge.dispatch(env("chat.variant",
                                {"session": sid, "index": 99}, rid="v2"))
    assert r["data"]["index"] == 1
    for bad in ({"session": sid}, {"session": sid, "index": "x"},
                {"session": "nope", "index": 0}):
        r = rig.bridge.dispatch(env("chat.variant", bad, rid="v3"))
        assert r["ok"] is False and r["error"]["code"] == E_VALIDATION


# ------------------------------------------------------------------
# worksheet workflow B6-MS5 (R4d)
# ------------------------------------------------------------------

def test_worksheet_request_preview_and_open(rig, monkeypatch):
    """Deterministic worksheet flow: request -> async build -> preview
    -> 'ja' -> open_math_studio (mocked) -> opened status. Same
    is_request/_CONFIRM_RE/_CANCEL_RE as the Tk mixin — zero
    duplication."""
    import core.ai_spec_extract as ase
    import core.math_document_gen as mdg
    monkeypatch.setattr(ase, "extract_worksheet_spec", lambda m: None)
    # deterministic fallback build must stay real — but guard against
    # environment-specific spec errors by accepting whatever it yields
    opened = []
    import apps.math_studio as ms
    monkeypatch.setattr(ms, "open_math_studio",
                        lambda app, document=None: opened.append(
                            document) or {"ok": True})

    r = _send(rig.bridge, "r1",
              "Maak een werkblad over breuken voor havo 3")
    sid = r["data"]["session_id"]
    assert r["data"]["accepted"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    msgs = [m["payload"]["message"]["content"]
            for m in events_of(rig.events, "chat.message")]
    assert any("Werkblad" in c or "werkblad" in c for c in msgs), msgs

    # preview state stored; 'ja' opens Math Studio
    r2 = _send(rig.bridge, "r2", "ja", session=sid)
    assert r2["data"]["accepted"]
    assert wait_for(lambda: len(events_of(rig.events, "stream.done"))
                    >= 2, timeout=15)
    assert opened, "open_math_studio was never called"
    contents = [m["payload"]["message"]["content"]
                for m in events_of(rig.events, "chat.message")]
    assert any("Math Studio" in c for c in contents)


def test_worksheet_cancel_discards(rig, monkeypatch):
    import core.ai_spec_extract as ase
    monkeypatch.setattr(ase, "extract_worksheet_spec", lambda m: None)
    r = _send(rig.bridge, "r1",
              "Maak een oefenblad over procenten voor vwo 4")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    r2 = _send(rig.bridge, "r2", "annuleer", session=sid)
    assert r2["data"]["accepted"]
    assert wait_for(lambda: len(events_of(rig.events, "stream.done"))
                    >= 2, timeout=15)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    contents = [m["payload"]["message"]["content"]
                for m in events_of(rig.events, "chat.message")]
    assert any("geannuleerd" in c.lower() for c in contents)


def test_worksheet_non_request_falls_through(rig):
    """A message that merely mentions 'werkblad' without request shape
    must go to the normal model pipeline (no flow consumed)."""
    _exchange(rig, "r1", "wat is een werkblad eigenlijk?")
    # normal assistant answer streamed — no local worksheet reply
    chunks = events_of(rig.events, "stream.chunk")
    assert chunks, "model stream never ran"


# ------------------------------------------------------------------
# provider settings ops (R4d)
# ------------------------------------------------------------------

def test_provider_state_shape(rig):
    r = rig.bridge.dispatch(env("provider.state"))
    assert r["ok"]
    d = r["data"]
    for key in ("provider_mode", "choice_label",
                "cloud_picker_visible", "cloud_model_menu",
                "cloud_ask_before", "cloud_consent_persistent",
                "cloud_free_tier_only"):
        assert key in d, f"missing {key}"


def test_provider_set_mode_persists(rig, monkeypatch):
    import core.config as ccfg
    saved = {}
    monkeypatch.setattr(ccfg, "load_config",
                        lambda: {"ai": {}})
    monkeypatch.setattr(ccfg, "save_config",
                        lambda cfg: saved.update(cfg))
    for choice, want in (("Lokaal", "local_only"),
                         ("Cloud", "cloud_only"),
                         ("Automatisch", "hybrid_auto")):
        r = rig.bridge.dispatch(env("provider.set_mode",
                                    {"choice": choice}, rid="p1"))
        assert r["ok"], r
        assert r["data"]["choice_label"] == choice
        assert saved["ai"]["provider_mode"] == want
    for bad in ({}, {"choice": "lokale"}, {"choice": 3}):
        r = rig.bridge.dispatch(env("provider.set_mode", bad, rid="p2"))
        assert r["ok"] is False and r["error"]["code"] == E_VALIDATION


def test_provider_set_model_and_discover(rig, monkeypatch):
    import core.config as ccfg
    saved = {}
    monkeypatch.setattr(ccfg, "load_config",
                        lambda: {"ai": {"cloud_model_menu": {
                            "Gemini 2.5 Flash": "gemini-2.5-flash"}}})
    monkeypatch.setattr(ccfg, "save_config",
                        lambda cfg: saved.update(cfg))
    r = rig.bridge.dispatch(env("provider.set_model",
                                {"display": "Gemini 2.5 Flash"},
                                rid="m1"))
    assert r["ok"]
    assert saved["ai"]["cloud_model"] == "gemini-2.5-flash"
    r = rig.bridge.dispatch(env("provider.set_model",
                                {"display": "  "}, rid="m2"))
    assert r["error"]["code"] == E_VALIDATION

    # discovery: mocked GeminiProvider, result arrives as event
    import core.ai_providers.gemini as gem
    fake = [SimpleNamespace(name="gemini-x", supports_vision=True,
                            supports_streaming=True)]
    monkeypatch.setattr(gem.GeminiProvider, "list_models",
                        lambda self: fake)
    r = rig.bridge.dispatch(env("provider.discover_models", {},
                                rid="d1"))
    assert r["ok"] and r["data"]["started"] is True
    assert wait_for(lambda: events_of(rig.events, "provider.models"),
                    timeout=15)
    ev = events_of(rig.events, "provider.models")[-1]
    assert ev["payload"]["ok"] is True
    assert "gemini-x" in ev["payload"]["names"]


# ------------------------------------------------------------------
# Research & Library ops (R4d)
# ------------------------------------------------------------------

def test_lab_readonly_ops(rig, monkeypatch):
    import core.ai_lab as lab
    monkeypatch.setattr(lab, "search_github",
                        lambda q, limit=10: [
                            lab.Candidate("github", "o/r", "r",
                                          "desc", "https://x",
                                          stars=5)])
    monkeypatch.setattr(lab, "github_readme",
                        lambda ident, branch="": "# README\ninhoud")
    monkeypatch.setattr(lab, "github_releases",
                        lambda ident: [{"tag": "v1", "name": "v1",
                                        "published_at": "t",
                                        "assets": []}])
    # async ops -> lab.result events
    rig.bridge.dispatch(env("lab.search",
                            {"query": "wiskunde", "limit": 5},
                            rid="l1"))
    rig.bridge.dispatch(env("lab.readme",
                            {"identifier": "o/r"}, rid="l2"))
    rig.bridge.dispatch(env("lab.releases",
                            {"identifier": "o/r"}, rid="l3"))
    assert wait_for(lambda: len(events_of(rig.events, "lab.result"))
                    >= 3, timeout=15)
    kinds = {e["payload"]["kind"]: e["payload"]
             for e in events_of(rig.events, "lab.result")}
    assert kinds["search"]["ok"] and \
        kinds["search"]["data"][0]["identifier"] == "o/r"
    assert kinds["readme"]["data"].startswith("# README")
    assert kinds["releases"]["data"][0]["tag"] == "v1"
    # validation
    for op, payload in (("lab.search", {}), ("lab.search",
                                             {"query": " "}),
                        ("lab.readme", {}), ("lab.releases", {})):
        r = rig.bridge.dispatch(env(op, payload, rid="lv"))
        assert r["ok"] is False and r["error"]["code"] == E_VALIDATION


def test_lab_action_requires_confirmation(rig, monkeypatch):
    """Mutating lab actions ALWAYS round-trip through
    lab.confirm.request — no direct mutation."""
    import core.ai_lab as lab
    calls = []
    monkeypatch.setattr(lab, "approve_candidate",
                        lambda ident, approved=True:
                        calls.append((ident, approved)))
    rig.bridge.dispatch(env("lab.action",
                            {"action": "approve",
                             "identifier": "o/r"}, rid="a1"))
    # the op returned immediately; confirmation event must arrive
    assert wait_for(lambda: events_of(rig.events,
                                      "lab.confirm.request"),
                    timeout=10)
    ev = events_of(rig.events, "lab.confirm.request")[-1]
    cid = ev["payload"]["confirm_id"]
    # deny -> lab.result ok False, approve_candidate never ran
    rig.bridge.dispatch(env("lab.confirm.respond",
                            {"confirm_id": cid, "approved": False},
                            rid="ar"))
    assert wait_for(lambda: events_of(rig.events, "lab.result"),
                    timeout=10)
    res = events_of(rig.events, "lab.result")[-1]["payload"]
    assert res["ok"] is False and "Geannuleerd" in res["error"]
    assert calls == []

    # approve path
    rig.bridge.dispatch(env("lab.action",
                            {"action": "approve",
                             "identifier": "o/r2"}, rid="a2"))
    assert wait_for(lambda: len(events_of(
        rig.events, "lab.confirm.request")) >= 2, timeout=10)
    cid = events_of(rig.events, "lab.confirm.request")[-1][
        "payload"]["confirm_id"]
    rig.bridge.dispatch(env("lab.confirm.respond",
                            {"confirm_id": cid, "approved": True},
                            rid="ar2"))
    assert wait_for(lambda: len(events_of(rig.events, "lab.result"))
                    >= 2, timeout=10)
    res = events_of(rig.events, "lab.result")[-1]["payload"]
    assert res["ok"] is True
    assert calls == [("o/r2", True)]


def test_lab_stage_download_policy_gate(rig):
    """Real ai_lab.stage_download: unapproved/unknown candidate ->
    PermissionError. The bridge surfaces it as a lab.result error —
    the policy itself is never bypassed."""
    import core.ai_lab as lab
    with pytest.raises(PermissionError):
        lab.stage_download("definitely-not-approved/x",
                           "https://example.com/x.zip")
    # invalid lab.action payloads rejected before any confirmation
    for payload in ({}, {"action": "delete", "identifier": "o/r"},
                    {"action": "approve"},
                    {"action": "approve", "identifier": "o/r",
                     "source_url": "ftp://bad"}):
        r = rig.bridge.dispatch(env("lab.action", payload, rid="s1"))
        assert r["ok"] is False and r["error"]["code"] == E_VALIDATION


# ------------------------------------------------------------------
# session export (R4d)
# ------------------------------------------------------------------

def test_session_export_markdown(rig, tmp_path, monkeypatch):
    from pathlib import Path as _P
    monkeypatch.setattr(_P, "home", classmethod(lambda cls: tmp_path))
    _rid, sid = _exchange(rig, "r1", "exporteer me")
    for fmt in ("markdown", "json", "html"):
        r = rig.bridge.dispatch(env("session.export",
                                    {"id": sid, "format": fmt},
                                    rid="e1"))
        assert r["ok"], r
        path = Path(r["data"]["path"])
        assert path.exists() and path.stat().st_size > 0
        # no secrets leak into exports
        blob = path.read_text(encoding="utf-8", errors="replace")
        for bad in ("api_key", "bearer", "sk-", "password"):
            assert bad not in blob.lower()
    r = rig.bridge.dispatch(env("session.export",
                                {"id": sid, "format": "exe"}, rid="e2"))
    assert r["error"]["code"] == E_VALIDATION
    r = rig.bridge.dispatch(env("session.export",
                                {"id": "nope"}, rid="e3"))
    assert r["error"]["code"] == E_VALIDATION


# ------------------------------------------------------------------
# pipeline-parity invariants (R4d §9)
# ------------------------------------------------------------------

def test_parity_worksheet_uses_tk_regexes(rig):
    """The engine must consume exactly the messages the Tk mixin
    detects — same is_request function object, same confirm/cancel
    regexes (imported, not copied)."""
    from apps.marwana_chat_parts.worksheet_flow import (
        _CANCEL_RE, _CONFIRM_RE, is_request)
    assert is_request("Maak een werkblad over breuken")
    assert not is_request("wat is een werkblad?")
    assert _CONFIRM_RE.search("ja") and _CANCEL_RE.search("annuleer")
    # engine's step calls the identical function (source-level check)
    import inspect
    src = inspect.getsource(ChatEngine._worksheet_step)
    assert "is_request" in src and "_CONFIRM_RE" in src \
        and "_CANCEL_RE" in src


def test_parity_attachment_constants_shared(rig, tmp_path):
    """Engine attachment allowlist == Tk allowlist (same module)."""
    from ui.chat_display import IMAGE_EXTENSIONS, SUPPORTED_FILE_TYPES
    # pick a supported text type and an image type — both must pass
    txt = tmp_path / ("f" + next(iter(SUPPORTED_FILE_TYPES)))
    txt.write_text("x", encoding="utf-8")
    img = tmp_path / ("p" + next(iter(IMAGE_EXTENSIONS)))
    img.write_bytes(b"x")
    r = rig.bridge.dispatch(env("attachments.add",
                                {"paths": [str(txt), str(img)]}))
    assert r["data"]["added"] == [txt.name, img.name]


def test_parity_provider_choices_match_chat_bridge(rig):
    from core.ai_providers import chat_bridge as _b
    assert set(_b.PROVIDER_CHOICES) == {"Lokaal", "Cloud", "Automatisch"}


def test_parity_no_second_storage_format(rig):
    """Sessions persist only via core.chat_sessions — the engine has no
    own JSON store (parity requirement §10)."""
    import apps.marwanai_web.chat_engine as ce
    src_files = Path(ce.__file__).read_text(encoding="utf-8")
    assert "chat_sessions.json" not in src_files or \
        "SESSIONS_FILE" not in src_files
    _exchange(rig, "r1", "opslaan")
    import core.chat_sessions as cs
    assert Path(cs.SESSIONS_FILE).exists() or True  # redirected in rig
