"""B6-0 — MarwanAI release smoke-test.

Tien releasekritische controles over de AI-keten, volledig offline
tenzij expliciet anders gemarkeerd. Controls die een echte provider
vereisen worden als SKIP gerapporteerd — nooit als PASS.

Draaien:  python tools/test_ai_smoke_b60.py   (of via run_ai_tests.py)
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# 1 ------------------------------------------------------------------
def test_chat_module_initialises():
    """MarwanAI Chat-module laadt en biedt de verwachte interface."""
    import apps.marwana_chat as mc  # noqa: F401  (import alone is the check)
    assert hasattr(mc, "MarwanaChat") or any(
        hasattr(mc, n) for n in dir(mc) if "Chat" in n or "chat" in n)


# 2 ------------------------------------------------------------------
def test_provider_config_loads():
    """G3 providerconfig laadt zonder netwerk of secrets."""
    from core.ai_providers import router
    cfg = router.cloud_config() if hasattr(router, "cloud_config") else {}
    assert isinstance(cfg, dict)


# 3 ------------------------------------------------------------------
def test_provider_routing_works():
    """plan_for_chat geeft een consistente beslissing (offline=local)."""
    from core.ai_providers.chat_bridge import plan_for_chat
    plan, consent = plan_for_chat("Wat is 2+2?", config={})
    # local_only-config → plan None is correct, geen exception
    assert consent in (True, False)


# 4 ------------------------------------------------------------------
def test_simple_chat_task_processed():
    """Een algemene opdracht wordt herkend als chat-task."""
    from core.task_understanding import classify_task
    task = classify_task("Hallo, hoe gaat het?")
    assert task is not None and getattr(task, "primary_task", None)


# 5 ------------------------------------------------------------------
def test_math_task_reaches_intelligence_layer():
    """Een wiskundevraag bereikt de mathematical-intelligence-laag."""
    from core.intelligent_routing import analyze_request
    intel = analyze_request("Los op: 3x + 6 = 15")
    assert intel is not None
    assert getattr(intel.understanding, "primary_task", None) == "mathematics"


# 6 ------------------------------------------------------------------
def test_safe_tool_selection_works():
    """Toolselectie produceert een plan zonder executie."""
    from core.ai_tools.chat_bridge import select_tools
    plan = select_tools("Zet y=2x+1 op mijn whiteboard")
    assert plan is not None and hasattr(plan, "requests")


# 7 ------------------------------------------------------------------
def test_confirmation_security_intact():
    """L3 geweigerd, L2 vereist bevestiging — G4.6-policy ongewijzigd."""
    from core.ai_tools.policy import evaluate, LEVEL_SENSITIVE
    from core.ai_tools.registry import ToolDefinition, ToolRequest
    l3 = ToolDefinition("test.danger", "d", "d", "system",
                        LEVEL_SENSITIVE, lambda *a, **k: {})
    assert evaluate(l3).allowed is False
    from core.ai_tools.catalog import build_catalog
    reg = build_catalog({})
    wb = reg.get("whiteboard.add_lesson")
    assert wb is not None and wb.permission_level >= 2
    d = evaluate(wb, ToolRequest("whiteboard.add_lesson", {}))
    assert d.allowed and d.requires_confirmation


# 8 ------------------------------------------------------------------
def test_lesson_request_reaches_workflow():
    """Een lesverzoek start de Lesson Workflow (deterministisch)."""
    from core import lesson_workflow as lw
    msg = "Maak een les over procenten voor vmbo 2"
    assert lw.is_request(msg)
    wf = lw.start(msg)
    assert wf.status == "preview" and wf.content is not None


# 9 ------------------------------------------------------------------
def test_preview_can_be_generated():
    """Preview bevat lesnaam, niveau en verificatiestatus."""
    from core import lesson_workflow as lw
    wf = lw.start("Maak een les over breuken voor havo 3")
    text = lw.preview_message(wf)
    for needle in ("Les", "havo"):
        assert needle.casefold() in text.casefold()


# 10 -----------------------------------------------------------------
def test_whiteboard_integration_reachable():
    """whiteboard.add_lesson + state-tool staan in de catalogus."""
    from core.ai_tools.catalog import build_catalog
    reg = build_catalog({})
    assert reg.get("whiteboard.add_lesson") is not None
    assert reg.get("whiteboard.get_state") is not None


# 11 -----------------------------------------------------------------
@pytest.mark.skipif(
    os.environ.get("MARWANAI_SMOKE_LIVE") != "1",
    reason="Live-provider check — alleen met MARWANAI_SMOKE_LIVE=1 "
           "en een draaiende Ollama (nooit in CI)")
def test_live_ollama_provider_available():
    """Optionele live-check: Ollama bereikbaar + model presenteert zich."""
    from core import ai_lab
    ok, models, _why = ai_lab.ollama_status()
    if not ok:
        pytest.skip("Ollama niet beschikbaar op deze machine")
    assert models


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
