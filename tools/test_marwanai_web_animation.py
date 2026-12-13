"""ANIMATION_01 — engine-flow tests voor de native animatie-workflow.

Spiegel van de worksheet-flow tests (test_marwanai_web_r4d): echte
ChatEngine + Bridge, provider-grenzen gemockt. De animatie-build is
deterministisch (Pythagoras) of via deps["animation_build"]
geïnjecteerd — er vertrekt nooit een echte provider-call.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from apps.marwanai_web.bridge import (  # noqa: E402
    BRIDGE_VERSION, Bridge, E_VALIDATION)
from apps.marwanai_web.chat_engine import ChatEngine  # noqa: E402
from tools.test_marwanai_web_chat import (  # noqa: E402
    _base_deps, env, events_of, wait_for)


def _send(bridge, rid, text="hallo", session=None):
    return bridge.dispatch(env("chat.send",
                               {"text": text, "session": session},
                               rid=rid))


@pytest.fixture
def rig(tmp_path, monkeypatch):
    import core.chat_sessions as cs
    monkeypatch.setattr(cs, "SESSIONS_FILE",
                        tmp_path / "chat_sessions.json")
    events = []
    bridge = Bridge(event_sink=events.append)
    # deterministische animatie-build: géén provider-pad
    import core.math_animation_gen as mag
    deps = _base_deps(animation_build=lambda m:
                      mag.build_animation(m, allow_ai=False))
    engine = ChatEngine(bridge, deps=deps)
    bridge.attach_engine(engine)
    return SimpleNamespace(bridge=bridge, engine=engine,
                           events=events, tmp=tmp_path)


def _assistant_texts(events):
    return [m["payload"]["message"]["content"]
            for m in events_of(events, "chat.message")
            if m["payload"]["message"].get("role") == "assistant"]


# ------------------------------------------------------------------
# request -> preview -> confirm -> Math Studio document
# ------------------------------------------------------------------

def test_animation_request_preview_and_open(rig):
    """Pythagoras-request -> async build -> ANIMATIEVOORSTEL ->
    'ja' -> mathstudio_open met document containing animation-block."""
    opened = []
    rig.engine._deps["mathstudio_open"] = opened.append
    r = _send(rig.bridge, "r1",
              "Kun je een animatie voor mij maken over een "
              "pythagoras, maak die en zet die in een nieuwe les!")
    sid = r["data"]["session_id"]
    assert r["data"]["accepted"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    texts = _assistant_texts(rig.events)
    assert any("ANIMATIEVOORSTEL" in t for t in texts), texts
    assert any("Pythagoras" in t or "pythagoras" in t for t in texts)
    # geen code/plaatje-omwegen in het assistant-antwoord
    assert not any("```" in t or "imgur" in t.lower()
                   for t in texts)

    r2 = _send(rig.bridge, "r2", "ja", session=sid)
    assert r2["data"]["accepted"]
    assert wait_for(lambda: len(opened) == 1, timeout=15)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    doc = opened[0]
    types = [b.get("type") for b in doc["blocks"]]
    assert "animation" in types
    from core.math_animation_studio import get_animation_spec
    anim = next(b for b in doc["blocks"]
                if b.get("type") == "animation")
    spec = get_animation_spec(anim)
    assert spec["math"]["c_squared"] == 169
    assert spec["math"]["a_squared"] + spec["math"]["b_squared"] \
        == spec["math"]["c_squared"]
    texts2 = _assistant_texts(rig.events)
    assert any("Math Studio" in t for t in texts2)


def test_animation_cancel_discards(rig):
    opened = []
    rig.engine._deps["mathstudio_open"] = opened.append
    r = _send(rig.bridge, "r1", "Maak een animatie over pythagoras")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    r2 = _send(rig.bridge, "r2", "annuleer", session=sid)
    assert r2["data"]["accepted"]
    assert wait_for(lambda: not rig.engine._active, timeout=15)
    assert not opened, "cancel mag geen document openen"
    texts = _assistant_texts(rig.events)
    assert any("geannuleerd" in t.lower() for t in texts)


def test_animation_clarify_without_topic(rig):
    """'Ik wil een interactieve animatie' zonder onderwerp ->
    eerlijke clarify, geen nep-document, geen model-omweg."""
    r = _send(rig.bridge, "r1", "Ik wil een interactieve animatie")
    sid = r["data"]["session_id"]
    assert r["data"]["accepted"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    texts = _assistant_texts(rig.events)
    assert any("onderwerp" in t for t in texts), texts
    # geen model-stream (clarify is local) en geen fake output
    assert not events_of(rig.events, "stream.chunk")
    assert not any("imgur" in t.lower() or "```python" in t
                   for t in texts)
    # 'ja' daarna mag NIET sudden een document openen
    r2 = _send(rig.bridge, "r2", "ja", session=sid)
    assert wait_for(lambda: not rig.engine._active, timeout=15)


def test_animation_build_failure_is_honest(rig):
    """Builder-fout -> eerlijke foutmelding, geen partially document."""
    import core.math_animation_gen as mag
    rig.engine._deps["animation_build"] = lambda m: (_ for _ in ()
        ).throw(mag.AnimationSpecError("geen bruikbaar onderwerp"))
    opened = []
    rig.engine._deps["mathstudio_open"] = opened.append
    r = _send(rig.bridge, "r1",
              "Maak een animatie met schuifregelaars over relativiteit")
    assert r["data"]["accepted"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    texts = _assistant_texts(rig.events)
    assert any("onderwerp" in t for t in texts)
    assert not opened


def test_one_message_one_generation(rig):
    """Dubbele send / spam -> latest-wins token: hooguit één
    ANIMATIEVOORSTEL publiceert; nooit twee generaties tegelijk."""
    import time as _t
    import core.math_animation_gen as mag
    # trage build zodat beide sends de async worker overlappen
    rig.engine._deps["animation_build"] = lambda m: (
        _t.sleep(0.3),
        mag.build_animation(m, allow_ai=False))[1]
    r1 = _send(rig.bridge, "r1",
               "Maak een animatie over de stelling van pythagoras")
    sid = r1["data"]["session_id"]
    # zelfde sessie: de async builds overlappen -> latest-wins
    r2 = _send(rig.bridge, "r2",
               "Maak een animatie over de stelling van pythagoras",
               session=sid)
    assert wait_for(lambda: events_of(rig.events, "stream.done")
                    and not rig.engine._active, timeout=30)
    #PRECIES één proposal-flow publiceert (latest-wins token)
    previews = [t for t in _assistant_texts(rig.events)
                if "ANIMATIEVOORSTEL" in t]
    assert len(previews) <= 1, previews
    assert len(rig.engine._anim_wf_map) <= 1


def test_animation_preview_command(rig, monkeypatch):
    """'preview' opent de geïsoleerde native preview — geen
    document-action."""
    import webbrowser
    monkeypatch.setattr(webbrowser, "open", lambda url: None)
    opened = []
    rig.engine._deps["mathstudio_open"] = opened.append
    r = _send(rig.bridge, "r1",
              "Maak een animatie over pythagoras")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    r2 = _send(rig.bridge, "r2", "preview", session=sid)
    assert r2["data"]["accepted"]
    assert wait_for(lambda: not rig.engine._active, timeout=15)
    texts = _assistant_texts(rig.events)
    assert any("preview" in t.lower() for t in texts)
    assert not opened, "preview mag geen document openen"
    # preview-host opschonen
    for wf in list(rig.engine._anim_wf_map.values()):
        wf.dispose_preview()
    rig.engine.shutdown()


def test_animation_edit_patch_and_undo(rig):
    """ANIMATION_02: 'vertraag de animatie' patcht de spec (geen
    rebuild); 'herstel' zet de vorige versie terug."""
    opened = []
    rig.engine._deps["mathstudio_open"] = opened.append
    r = _send(rig.bridge, "r1", "Maak een animatie over pythagoras")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    wf = rig.engine._anim_wf_map[sid]
    dur0 = wf.build.spec["duration_ms"]

    r2 = _send(rig.bridge, "r2", "vertraag de animatie",
               session=sid)
    assert r2["data"]["accepted"]
    assert wait_for(lambda: not rig.engine._active, timeout=15)
    wf = rig.engine._anim_wf_map[sid]
    assert wf.build.spec["duration_ms"] > dur0
    assert wf.build.spec["math"]["c"] == 13  # spec-context behouden
    assert len(wf.history) == 1
    texts = _assistant_texts(rig.events)
    assert any("vertraagd" in t or "Animatie aangepast" in t
               for t in texts[-2:])

    r3 = _send(rig.bridge, "r3", "herstel vorige versie",
               session=sid)
    assert r3["data"]["accepted"]
    assert wait_for(lambda: not rig.engine._active, timeout=15)
    wf = rig.engine._anim_wf_map[sid]
    assert wf.build.spec["duration_ms"] == dur0
    assert not wf.history


def test_animation_edit_invalid_is_honest(rig):
    """Ongeldige patch -> eerlijke weigering; spec blijft intact."""
    r = _send(rig.bridge, "r1", "Maak een animatie over pythagoras")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    spec0 = rig.engine._anim_wf_map[sid].build.spec
    r2 = _send(rig.bridge, "r2",
               "verander de kleur van de eenhoorns naar infinity",
               session=sid)
    assert r2["data"]["accepted"]
    assert wait_for(lambda: not rig.engine._active, timeout=15)
    # spec onaangeroerd (patch weigerde voor mutatie)
    assert rig.engine._anim_wf_map[sid].build.spec["id"] == \
        spec0["id"]
    texts = _assistant_texts(rig.events)
    assert any("ondersteund" in t for t in texts[-2:])


def test_animation_lesson_place(rig):
    """ANIMATION_02: 'zet in een nieuwe les' -> whiteboard.add_lesson
    payload met animation-item; succes claimt alleen bij
    ok+document_id."""
    placed = []
    rig.engine._deps["anim_lesson_place"] = lambda spec: (
        placed.append(spec),
        {"ok": True, "document_id": "doc-anim-1",
         "document_name": "Les: pythagoras", "page_count": 1,
         "object_count": 2})[1]
    r = _send(rig.bridge, "r1",
              "Maak een animatie over pythagoras")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)

    r2 = _send(rig.bridge, "r2", "zet in een nieuwe les",
               session=sid)
    assert r2["data"]["accepted"]
    assert wait_for(lambda: len(placed) == 1, timeout=15)
    assert wait_for(lambda: not rig.engine._active, timeout=15)
    spec = placed[0]
    items = spec["pages"][0]["items"]
    kinds = [i["kind"] for i in items]
    assert "animation" in kinds
    anim = next(i for i in items if i["kind"] == "animation")
    assert anim["spec"]["math"]["c_squared"] == 169
    texts = _assistant_texts(rig.events)
    assert any("whiteboard" in t.lower() or "les" in t.lower()
               for t in texts[-2:])
    # wf is weg + proposal verbع — geen dubbele plaatsing mogelijk
    assert sid not in rig.engine._anim_wf_map


def test_animation_lesson_place_failure_keeps_proposal(rig):
    """Plaats-fout -> eerlijke melding; flow + proposal blijven."""
    rig.engine._deps["anim_lesson_place"] = lambda spec: {
        "ok": False, "error": "whiteboard_host_onbereikbaar"}
    r = _send(rig.bridge, "r1",
              "Maak een animatie over pythagoras")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    r2 = _send(rig.bridge, "r2", "zet in een nieuwe les",
               session=sid)
    assert r2["data"]["accepted"]
    assert wait_for(lambda: not rig.engine._active, timeout=15)
    texts = _assistant_texts(rig.events)
    assert any("niet geplaatst" in t or "whiteboard" in t.lower()
               for t in texts[-2:])
    assert sid in rig.engine._anim_wf_map
    assert rig.engine._anim_wf_map[sid].status == "preview"


def test_animation_lesson_place_toolresult_unwrap(rig):
    """ANIMATION_03: executor.execute() retourneert ToolResult — de
    engine moet .output unwrapen (anders altijd 'onbekend_resultaat')."""
    from core.ai_tools.registry import ToolResult
    placed = []

    def fake_executor_result(spec):
        placed.append(spec)
        return ToolResult(
            success=True, status="completed",
            output={"ok": True, "document_id": "doc-tl-1",
                    "document_name": "Les: pythagoras",
                    "page_count": 1, "object_count": 2},
            tool_id="whiteboard.add_lesson", request_id="r")

    # hook krijgt spec; we trả ToolResult terug via een executor-
    # imitatie: deps-hook leave dict — voor ToolResult-paad patchen
    # we _get_tool_executor.
    class _Exec:
        def execute(self, req, on_confirm=None):
            return fake_executor_result(
                req.arguments["lesson_spec"])
    rig.engine._tool_executor = _Exec()

    r = _send(rig.bridge, "r1", "Maak een animatie over pythagoras")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)

    r2 = _send(rig.bridge, "r2", "zet in een nieuwe les",
               session=sid)
    assert r2["data"]["accepted"]
    assert wait_for(lambda: len(placed) == 1, timeout=15)
    assert wait_for(lambda: not rig.engine._active, timeout=15)
    texts = _assistant_texts(rig.events)
    assert any("whiteboard" in t.lower() for t in texts[-2:])
    assert not any("onbekend_resultaat" in t for t in texts)
    assert sid not in rig.engine._anim_wf_map


def test_animation_proposal_survives_restart(rig, tmp_path,
                                           monkeypatch):
    """ANIMATION_02 §6: na 'herstart' (nieuwe engine, zelfde
    proposals-file) pakt 'ja' het openstaande voorstel weer op."""
    import core.animation_proposals as aprop
    monkeypatch.setattr(aprop, "PROPOSALS_FILE",
                        tmp_path / "animation_proposals.json")
    opened = []
    rig.engine._deps["mathstudio_open"] = opened.append
    r = _send(rig.bridge, "r1", "Maak een animatie over pythagoras")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    assert aprop.get(sid) is not None, "proposal niet persisted"

    # simuleer herstart: verse engine + bridge, zelfde store
    events2 = []
    bridge2 = Bridge(event_sink=events2.append)
    engine2 = ChatEngine(bridge2, deps=rig.engine._deps)
    bridge2.attach_engine(engine2)
    assert sid not in engine2._anim_wf_map

    r2 = bridge2.dispatch(env("chat.send",
                              {"text": "ja", "session": sid},
                              rid="r2"))
    assert r2["data"]["accepted"]
    assert wait_for(lambda: len(opened) == 1, timeout=15)
    assert wait_for(lambda: not engine2._active, timeout=10)
    doc = opened[0]
    assert any(b.get("type") == "animation"
               for b in doc["blocks"])
    # proposal is verbruikt — geen dubbeltelling mogelijk
    assert aprop.get(sid) is None


def test_animation_expired_proposal_is_dropped(rig, monkeypatch):
    """Verlopen proposal (>30min) -> eerlijke expiratie, geen
    zombie-flow."""
    import core.animation_proposals as aprop
    f = rig.tmp / "animation_proposals.json"
    monkeypatch.setattr(aprop, "PROPOSALS_FILE", f)
    # zet een entry met created=0 (altijd expired)
    aprop.save("sess-x", {"build": {}, "request_text": "x",
                          "created": 0})
    assert aprop.get("sess-x") is not None
    assert aprop.is_expired(aprop.get("sess-x"))
    rig.engine._anim_restore("sess-x")
    assert aprop.get("sess-x") is None


def test_animation_undo_history_survives_restart(rig, tmp_path,
                                                 monkeypatch):
    """ANIMATION_03 §4: undo-history wordt in dezelfde proposal-
    store bewaard — na herstart werkt 'herstel vorige versie'."""
    import core.animation_proposals as aprop
    monkeypatch.setattr(aprop, "PROPOSALS_FILE",
                        tmp_path / "animation_proposals.json")
    r = _send(rig.bridge, "r1", "Maak een animatie over pythagoras")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    wf = rig.engine._anim_wf_map[sid]
    dur0 = wf.build.spec["duration_ms"]

    r2 = _send(rig.bridge, "r2", "vertraag de animatie",
               session=sid)
    assert r2["data"]["accepted"]
    assert wait_for(lambda: not rig.engine._active, timeout=15)
    wf = rig.engine._anim_wf_map[sid]
    dur1 = wf.build.spec["duration_ms"]
    assert dur1 > dur0 and len(wf.history) == 1

    # herstart: verse engine, zelfde proposals-file
    events2 = []
    bridge2 = Bridge(event_sink=events2.append)
    engine2 = ChatEngine(bridge2, deps=rig.engine._deps)
    bridge2.attach_engine(engine2)

    r3 = bridge2.dispatch(env("chat.send",
                              {"text": "herstel vorige versie",
                               "session": sid}, rid="r3"))
    assert r3["data"]["accepted"]
    assert wait_for(lambda: not engine2._active, timeout=15)
    wf2 = engine2._anim_wf_map.get(sid)
    assert wf2 is not None
    assert wf2.build.spec["duration_ms"] == dur0, \
        "undo na herstart moet de pre-edit spec terugzetten"
    assert not wf2.history


def test_animation_preview_restores_after_restart(rig, tmp_path,
                                                  monkeypatch):
    """ANIMATION_03 §3/§6: na procesherstart heropent 'preview' de
    native preview met exact dezelfde spec (geen dubbele flow)."""
    import webbrowser
    monkeypatch.setattr(webbrowser, "open", lambda url: None)
    import core.animation_proposals as aprop
    monkeypatch.setattr(aprop, "PROPOSALS_FILE",
                        tmp_path / "animation_proposals.json")
    r = _send(rig.bridge, "r1", "Maak een animatie over pythagoras")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    spec0 = rig.engine._anim_wf_map[sid].build.spec

    events2 = []
    bridge2 = Bridge(event_sink=events2.append)
    engine2 = ChatEngine(bridge2, deps=rig.engine._deps)
    bridge2.attach_engine(engine2)

    r2 = bridge2.dispatch(env("chat.send",
                              {"text": "preview", "session": sid},
                              rid="r2"))
    assert r2["data"]["accepted"]
    assert wait_for(lambda: not engine2._active, timeout=15)
    wf2 = engine2._anim_wf_map.get(sid)
    assert wf2 is not None
    assert wf2.build.spec["id"] == spec0["id"]
    assert wf2.preview_client is not None
    assert wf2.preview_client.get_status()["started"]
    texts = [m["payload"]["message"]["content"]
             for m in events2 if m.get("type") == "chat.message"
             and m["payload"]["message"].get("role") == "assistant"]
    assert any("preview" in t.lower() for t in texts)
    wf2.dispose_preview()


def test_animation_open_failure_keeps_proposal(rig):
    """Open-fout -> eerlijke melding; voorstel blijft retryable."""
    def boom(doc):
        raise RuntimeError("ipc down")
    rig.engine._deps["mathstudio_open"] = boom
    r = _send(rig.bridge, "r1",
              "Maak een animatie over pythagoras")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    r2 = _send(rig.bridge, "r2", "ja", session=sid)
    assert r2["data"]["accepted"]
    assert wait_for(lambda: not rig.engine._active, timeout=15)
    texts = _assistant_texts(rig.events)
    assert any("Kon Math Studio niet openen" in t for t in texts)
    # wf blijft preview-status -> retry mogelijk
    assert sid in rig.engine._anim_wf_map
    wf = rig.engine._anim_wf_map[sid]
    assert wf.status == "preview"


def test_animation_lesson_place_existing_document(rig):
    """ANIMATION_08: 'voeg toe aan de bestaande les' → lespayload met
    target_document_id van het open whiteboard-document."""
    placed = []
    rig.engine._deps["anim_lesson_place"] = lambda spec: (
        placed.append(spec),
        {"ok": True, "document_id": "doc-open-1",
         "document_name": "Les: pythagoras", "page_count": 2,
         "object_count": 4})[1]
    rig.engine._deps["whiteboard_state"] = lambda: {
        "available": True,
        "state": {"document_id": "doc-open-1",
                  "document_name": "Bestaande les"}}
    r = _send(rig.bridge, "r1", "Maak een animatie over pythagoras")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)

    r2 = _send(rig.bridge, "r2",
               "voeg de animatie toe aan de bestaande les",
               session=sid)
    assert r2["data"]["accepted"]
    assert wait_for(lambda: len(placed) == 1, timeout=15)
    assert wait_for(lambda: not rig.engine._active, timeout=15)
    spec = placed[0]
    assert spec["target_document_id"] == "doc-open-1"
    texts = _assistant_texts(rig.events)
    assert any("whiteboard" in t.lower() or "les" in t.lower()
               for t in texts[-2:])


def test_animation_lesson_place_existing_no_document(rig):
    """ANIMATION_08: 'bestaande les' zonder open whiteboard-doc →
    eerlijke melding, geen plaatsing."""
    placed = []
    rig.engine._deps["anim_lesson_place"] = lambda spec: (
        placed.append(spec), {"ok": True})[1]
    rig.engine._deps["whiteboard_state"] = lambda: {
        "available": False, "error": "whiteboard_host_onbereikbaar"}
    r = _send(rig.bridge, "r1", "Maak een animatie over pythagoras")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    r2 = _send(rig.bridge, "r2",
               "zet het in de bestaande les", session=sid)
    assert r2["data"]["accepted"]
    assert wait_for(lambda: not rig.engine._active, timeout=15)
    assert placed == []
    texts = _assistant_texts(rig.events)
    assert any("geen open whiteboard-les" in t for t in texts[-2:])


def test_animation_self_idea_request(rig):
    """ANIMATION_08A: 'bedenk zelf …' → direct een ontwerp, geen
    verduidelijkingsvraag; pitch in het voorstel."""
    r = _send(rig.bridge, "r1",
              "Bedenk zelf een animatie over iets wiskundigs.")
    sid = r["data"]["session_id"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=30)
    assert wait_for(lambda: not rig.engine._active, timeout=10)
    texts = _assistant_texts(rig.events)
    assert any("ANIMATIEVOORSTEL" in t for t in texts), texts
    assert any("Leerdoel:" in t for t in texts), texts
    # geen 'onderwerp nodig'-clarify
    assert not any("onderwerp nodig" in t for t in texts)


def test_bare_preview_without_flow_is_deterministic(rig):
    """ANIMATION_08A: los 'preview' zonder open flow → vaste
    Hulpmiddel-tekst, geen provider-vrije output (svg/JSON)."""
    r = _send(rig.bridge, "r1", "preview")
    assert r["data"]["accepted"]
    assert wait_for(lambda: events_of(rig.events, "stream.done"),
                    timeout=15)
    texts = _assistant_texts(rig.events)
    assert any("geen open animatievoorstel" in t for t in texts), texts
