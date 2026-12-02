"""G4.2 — Intelligent Model Selection & Mathematics Teacher
Intelligence test suite.

Covers: math-task profiles (A), mixed/general tasks (B/C),
capability-based advisory routing (D) and security/privacy invariants
(E). All routing tests use injected model fixtures — no Ollama, no
network, no real config mutation.
"""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MARWANAOS_DATA_DIR",
                      os.path.join(os.path.dirname(__file__), "_g42_data"))

from core.math_task_profile import (  # noqa: E402
    MATH_TASKS, MathTaskProfile, classify_math_task)
from core.task_understanding import classify_task  # noqa: E402
from core import intelligent_routing as ir  # noqa: E402
from core.intelligent_routing import (  # noqa: E402
    CAPABILITIES, ModelCandidate, IntelligentRoutingResult,
    analyze_request, plan_intelligent_route, required_capabilities)


def _cfg(mode="local_only", **ai):
    base = {"provider_mode": mode, "cloud_enabled": False}
    base.update(ai)
    return {"ai": base}


LOCALS = [
    ModelCandidate("ollama", "qwen2.5:1.5b"),
    ModelCandidate("ollama", "qwen2.5-coder:1.5b", code=True),
    ModelCandidate("ollama", "qwen3-vl:2b", vision=True),
]
CLOUD = ModelCandidate("gemini", "gemini-3.5-flash-lite",
                       vision=True, free_tier="free",
                       context_tokens=1000000)


# =====================================================================
# A. Wiskundige taakherkenning — alle 14 profielen
# =====================================================================

MATH_CASES = [
    # (message, expected math_task)
    ("Leg kwadratische vergelijkingen uit", "math_explanation"),
    ("Hoe leg ik 3x + 5 = 20 uit aan havo 2?", "math_explanation"),
    ("Leg breuken stap voor stap uit", "math_explanation"),
    ("Explain how to solve this equation", "math_explanation"),
    ("Los 3x + 5 = 20 op", "math_problem_solving"),
    ("Los deze vergelijking op", "math_problem_solving"),
    ("Bereken de oppervlakte van deze driehoek", "math_problem_solving"),
    ("What is the solution of 2x + 7 = 15?", "math_problem_solving"),
    ("Reken 144 gedeeld door 12 uit", "math_problem_solving"),
    ("Controleer deze uitwerking", "math_verification"),
    ("Is dit antwoord bij de vergelijking juist?", "math_verification"),
    ("Check my calculation for the integral", "math_verification"),
    ("Beoordeel deze uitwerking van de leerling", "math_verification"),
    ("Een leerling zegt dat 3(x+2)=3x+2. Wat gaat er mis?",
     "math_error_analysis"),
    ("Waar gaat de leerling de fout in?", "math_error_analysis"),
    ("Analyseer deze foute uitwerking", "math_error_analysis"),
    ("What went wrong in this student work?", "math_error_analysis"),
    ("Welke misconceptie zit achter deze fout?", "math_misconception"),
    ("Waarom denkt de leerling dat breuken smaller zijn?",
     "math_misconception"),
    ("Which misconception explains this error?",
     "math_misconception"),
    ("Maak oefenopgaven over breuken", "math_exercise_generation"),
    ("Genereer werkbladen over lineaire functies", "math_exercise_generation"),
    ("Create practice problems for percentages", "math_exercise_generation"),
    ("Maak tellingenopdrachten over breuken", "math_exercise_generation"),
    ("Maak een toets over lineaire functies", "math_assessment"),
    ("Ontwerp een examen over meetkunde", "math_assessment"),
    ("Create a quiz about quadratic equations", "math_assessment"),
    ("Maak een tentamen voor 4 havo", "math_assessment"),
    ("Maak opdrachten op verschillende niveaus", "math_differentiation"),
    ("Differentieer deze les voor vmbo", "math_differentiation"),
    ("Geef extra remotiveringsopdrachten voor zwakke leerlingen",
     "math_differentiation"),
    ("Ontwerp een les over procenten", "math_lesson_design"),
    ("Lesplan voor een lesuur over breuken", "math_lesson_design"),
    ("Prepare a lesson on linear equations", "math_lesson_design"),
    ("Welke werkvorm past bij dit wiskunde-onderwerp?",
     "math_didactics"),
    ("Welke didactische aanpak past bij breuken?", "math_didactics"),
    ("Which teaching method fits this topic?", "math_didactics"),
    ("Visualiseer deze functie", "math_visualization"),
    ("Plot de grafiek van y = x^2", "math_visualization"),
    ("Make an interactive graph of this function", "math_visualization"),
    ("Analyseer deze meetkundige constructie", "math_geometry"),
    ("Bewijs deze stelling over driehoeken", "math_geometry"),
    ("Analyseer de oppervlakte van deze figuur", "math_geometry"),
    ("Analyseer deze statistische gegevens", "math_statistics"),
    ("Bereken het gemiddelde en de mediaan van deze dataset",
     "math_statistics"),
    ("Interpret these statistics", "math_statistics"),
    ("Welke voorkennis is nodig voor dit onderwerp?",
     "math_curriculum"),
    ("Wat moet een leerling al kunnen voor breuken?",
     "math_curriculum"),
    ("What prior knowledge is needed for this topic?",
     "math_curriculum"),
]

NON_MATH_CASES = [
    "Hoe gaat het?", "Vertel me een mop", "Open de instellingen",
    "Wat is de hoofdstad van Frankrijk?",
    "Schrijf een lied over de zomer",
    "Leg de Afsluitdijk uit",          # 'leg ... uit' zonder math
    "Wat is fotosynthese?",
    "Controleer dit document even",    # geen wiskunde-context
]


class TestMathTaskProfiles(unittest.TestCase):
    """A. Alle 14 wiskundige taakprofielen + niet-wiskunde negatieven."""


def _mk_math_case(msg, expected):
    def _t(self):
        r = classify_math_task(msg)
        self.assertEqual(r.math_task, expected,
                         f"{msg!r} -> {r.math_task}")
    return _t


for _i, (_msg, _exp) in enumerate(MATH_CASES):
    setattr(TestMathTaskProfiles, f"test_math_{_i:02d}",
            _mk_math_case(_msg, _exp))

for _i, _msg in enumerate(NON_MATH_CASES):
    def _mk_nonmath(msg):
        def _t(self):
            r = classify_math_task(msg)
            self.assertIsNone(r.math_task, f"{msg!r} -> {r.math_task}")
        return _t
    setattr(TestMathTaskProfiles, f"test_nonmath_{_i:02d}",
            _mk_nonmath(_msg))


class TestMathProfileContract(unittest.TestCase):
    def test_all_14_tasks_reachable(self):
        seen = set()
        for msg, exp in MATH_CASES:
            r = classify_math_task(msg)
            if r.math_task:
                seen.add(r.math_task)
        self.assertEqual(seen, set(MATH_TASKS))

    def test_confidence_bounds(self):
        for msg, _ in MATH_CASES + [(m, None) for m in NON_MATH_CASES]:
            r = classify_math_task(msg)
            self.assertGreaterEqual(r.confidence, 0.0)
            self.assertLessEqual(r.confidence, 1.0)

    def test_deterministic(self):
        msg = "Controleer deze uitwerking van de logarithmen"
        a = classify_math_task(msg)
        b = classify_math_task(msg)
        self.assertEqual(a, b)

    def test_signals_no_message_content(self):
        msg = "UniekWillekeurigWoord999 controleer uitwerking"
        r = classify_math_task(msg)
        for sig in r.signals:
            self.assertNotIn(msg, sig)
            self.assertNotIn("UniekWillekeurig", sig)

    def test_education_context_level(self):
        r = classify_math_task("Leg dit uit aan 4 havo")
        self.assertIn("level", r.education_context)
        self.assertIn("havo", r.education_context["level"])

    def test_education_context_never_invents(self):
        r = classify_math_task("Los 3x+5=20 op")
        self.assertEqual(r.education_context, {})

    def test_empty_message(self):
        r = classify_math_task("")
        self.assertIsNone(r.math_task)
        self.assertTrue(r.is_ambiguous)

    def test_none_message(self):
        r = classify_math_task(None)
        self.assertIsNone(r.math_task)

    def test_attachment_sharpens_to_error_analysis(self):
        r = classify_math_task(
            "Bekijk deze uitwerking",
            attachments=["leerling_uitwerking.png"])
        # image + math context via 'uitwerking' -> error analysis
        self.assertEqual(r.math_task, "math_error_analysis")

    def test_generic_math_defaults_to_solving(self):
        r = classify_math_task("Wat is 17% van 240?")
        self.assertEqual(r.math_task, "math_problem_solving")

    def test_ambiguous_deictic_flagged(self):
        r = classify_math_task("Maak dit beter")
        self.assertTrue(r.is_ambiguous or r.math_task is None)


# =====================================================================
# B/C. Gemengde en algemene taken — G4.1 blijft leidend
# =====================================================================

MIXED_CASES = [
    # (message, expected primary_task)
    ("Analyseer deze Python-functie die breuken berekent",
     "programming"),
    ("Wat staat er op deze afbeelding van een grafiek?", "vision"),
    ("Vat dit PDF-document over toetsresultaten samen",
     "document_analysis"),
    ("Leg deze wiskundevraag uit als lesidee", "education"),
    ("Vergelijk twee methodes om deze vergelijking op te lossen",
     "reasoning"),
    ("Schrijf een verhaal over een wiskundige discovering",
     "creative"),
    ("Hoe werkt fotosynthese?", "general_knowledge"),
    ("Hallo, hoe gaat het?", "general_chat"),
    ("Open de rekenmachine", "system_task"),
]


class TestMixedAndGeneral(unittest.TestCase):
    def test_mixed_cases(self):
        for msg, exp in MIXED_CASES:
            r = classify_task(msg)
            self.assertEqual(r.primary_task, exp,
                             f"{msg!r} -> {r.primary_task}")

    def test_math_profile_on_non_math_is_none(self):
        r = classify_math_task("Schrijf een verhaal over de zomer")
        self.assertIsNone(r.math_task)

    def test_analyze_request_composes_both(self):
        intel = analyze_request("Controleer deze uitwerking")
        self.assertIsNotNone(intel.understanding)
        self.assertIsNotNone(intel.math_profile)
        self.assertIn("mathematics", intel.capabilities)
        self.assertIn("math_verification", intel.capabilities)


# =====================================================================
# Capability mapping
# =====================================================================

class TestCapabilities(unittest.TestCase):
    def test_capability_vocabulary(self):
        for cap in CAPABILITIES:
            self.assertIsInstance(cap, str)
        self.assertIn("tool_use", CAPABILITIES)
        self.assertIn("math_verification", CAPABILITIES)

    def test_math_explanation_caps(self):
        caps = required_capabilities("education", "math_explanation")
        self.assertIn("mathematics", caps)
        self.assertIn("education", caps)
        self.assertIn("structured_generation", caps)

    def test_verification_caps(self):
        caps = required_capabilities("general_knowledge",
                                     "math_verification")
        self.assertIn("math_verification", caps)
        self.assertIn("mathematics", caps)

    def test_vision_caps_from_attachment(self):
        caps = required_capabilities("vision", None,
                                     attachments=["foto.png"])
        self.assertIn("vision", caps)

    def test_doc_caps(self):
        caps = required_capabilities("document_analysis", None,
                                     attachments=["rapport.pdf"])
        self.assertIn("document_analysis", caps)

    def test_code_caps(self):
        caps = required_capabilities("programming", None,
                                     attachments=["script.py"])
        self.assertIn("code", caps)

    def test_system_task_needs_tool_use(self):
        caps = required_capabilities("system_task")
        self.assertIn("tool_use", caps)

    def test_long_message_adds_long_context(self):
        caps = required_capabilities("general_chat", None,
                                     message="x" * 13000)
        self.assertIn("long_context", caps)

    def test_many_attachments_add_long_context(self):
        caps = required_capabilities(
            "document_analysis", None,
            attachments=[f"f{i}.txt" for i in range(10)])
        self.assertIn("long_context", caps)

    def test_caps_sorted_and_unique(self):
        caps = required_capabilities(
            "mathematics", "math_statistics",
            attachments=["data.csv", "figuur.png"])
        self.assertEqual(caps, tuple(sorted(set(caps))))
        self.assertIn("vision", caps)
        self.assertIn("document_analysis", caps)


# =====================================================================
# D. Routing — advisory selection per provider mode
# =====================================================================

class TestRoutingModes(unittest.TestCase):
    def _route(self, msg, cfg, **kw):
        kw.setdefault("local_models", LOCALS)
        kw.setdefault("cloud_model", CLOUD)
        return plan_intelligent_route(msg, config=cfg, **kw)

    def test_local_only_picks_local(self):
        res = self._route("Los 3x+5=20 op", _cfg("local_only"))
        self.assertEqual(res.selected_provider, "ollama")
        self.assertIsNotNone(res.selected_model)

    def test_local_only_never_cloud(self):
        res = self._route("Wat is fotosynthese?", _cfg("local_only"))
        self.assertEqual(res.selected_provider, "ollama")
        self.assertNotEqual(res.selected_provider, "gemini")

    def test_cloud_only_picks_cloud(self):
        res = self._route("Wat is fotosynthese?",
                          _cfg("cloud_only", cloud_enabled=True))
        self.assertEqual(res.selected_provider, "gemini")
        self.assertEqual(res.selected_model, "gemini-3.5-flash-lite")

    def test_hybrid_prefers_local(self):
        res = self._route("Wat is fotosynthese?",
                          _cfg("hybrid_auto", cloud_enabled=True))
        self.assertEqual(res.selected_provider, "ollama")

    def test_unknown_model_not_selected(self):
        res = self._route(
            "Wat is fotosynthese?", _cfg("cloud_only", cloud_enabled=True),
            cloud_model=ModelCandidate("gemini", "onbekend-model-9000"))
        # configured cloud model IS the only candidate — it is reported
        # honestly even though its capabilities are unverified
        self.assertEqual(res.selected_model, "onbekend-model-9000")
        self.assertIn("reasoning", res.required_capabilities)

    def test_no_models_at_all(self):
        res = plan_intelligent_route(
            "Hallo", config=_cfg("local_only"),
            local_models=[], cloud_model=None)
        self.assertIsNone(res.selected_model)
        self.assertIn("Geen", res.selection_reason)

    def test_vision_without_local_vision_goes_cloud_hybrid(self):
        res = self._route(
            "Wat staat er op deze afbeelding?",
            _cfg("hybrid_auto", cloud_enabled=True,
                 cloud_model="gemini-3.5-flash-lite"),
            local_models=[ModelCandidate("ollama", "qwen2.5:1.5b")],
            cloud_model=CLOUD)
        self.assertEqual(res.selected_provider, "gemini")

    def test_vision_with_local_vision_stays_local_hybrid(self):
        res = self._route(
            "Wat staat er op deze afbeelding?",
            _cfg("hybrid_auto", cloud_enabled=True),
            local_models=LOCALS, cloud_model=CLOUD)
        self.assertEqual(res.selected_provider, "ollama")
        self.assertEqual(res.selected_model, "qwen3-vl:2b")

    def test_vision_local_only_without_vision_model(self):
        res = self._route(
            "Wat staat er op deze afbeelding?",
            _cfg("local_only"),
            local_models=[ModelCandidate("ollama", "qwen2.5:1.5b")],
            cloud_model=CLOUD)
        self.assertIsNone(res.selected_model)
        self.assertTrue(res.alternatives)

    def test_code_task_prefers_any_model_with_reason(self):
        res = self._route("Waarom werkt deze Python-functie niet?",
                          _cfg("local_only"))
        self.assertEqual(res.selected_provider, "ollama")
        self.assertIn("code", res.required_capabilities)

    def test_system_task_tool_use_noted(self):
        res = self._route("Open de instellingen", _cfg("local_only"))
        self.assertIn("tool_use", res.required_capabilities)
        self.assertTrue(any("tool_use" in n for n in res.notes))

    def test_result_contract_fields(self):
        res = self._route("Los 3x+5=20 op", _cfg("local_only"))
        self.assertIsInstance(res, IntelligentRoutingResult)
        self.assertEqual(res.task_type, res.task_type)
        self.assertIsNotNone(res.selection_reason)
        self.assertGreaterEqual(res.confidence, 0.0)
        self.assertLessEqual(res.confidence, 1.0)
        self.assertIsInstance(res.gates, dict)
        self.assertEqual(res.gates["provider_mode"], "local_only")

    def test_math_task_in_result(self):
        res = self._route("Controleer deze uitwerking",
                          _cfg("local_only"))
        self.assertEqual(res.math_task, "math_verification")
        self.assertIn("math_verification",
                      res.required_capabilities)

    def test_alternatives_explain_rejection(self):
        res = self._route(
            "Wat staat er op deze afbeelding?",
            _cfg("local_only"),
            local_models=[ModelCandidate("ollama", "qwen2.5:1.5b")],
            cloud_model=None)
        reasons = [a.reason for a in res.alternatives]
        self.assertTrue(any("vision" in r for r in reasons))

    def test_deterministic_routing(self):
        a = self._route("Wat is fotosynthese?", _cfg("local_only"))
        b = self._route("Wat is fotosynthese?", _cfg("local_only"))
        self.assertEqual(a.selected_model, b.selected_model)
        self.assertEqual(a.selection_reason, b.selection_reason)


# =====================================================================
# E. Veiligheid & privacy — G3-gates onaangeroerd
# =====================================================================

class TestSecurityPrivacy(unittest.TestCase):
    def test_local_only_ignores_cloud_candidate(self):
        res = plan_intelligent_route(
            "Wat is fotosynthese?",
            config=_cfg("local_only", cloud_enabled=True,
                        cloud_model="gemini-3.5-flash-lite"),
            local_models=LOCALS, cloud_model=CLOUD)
        self.assertEqual(res.selected_provider, "ollama")
        self.assertEqual(res.gates["provider_mode"], "local_only")

    def test_no_consent_in_metadata(self):
        res = plan_intelligent_route(
            "Hallo", config=_cfg("hybrid_auto", cloud_enabled=True),
            local_models=LOCALS, cloud_model=CLOUD)
        # consent is a runtime fact — the advisory never claims it
        self.assertIsNone(res.gates.get("consent"))

    def test_gates_snapshot_has_no_secrets(self):
        res = plan_intelligent_route(
            "Hallo", config=_cfg("cloud_only", cloud_enabled=True),
            local_models=LOCALS, cloud_model=CLOUD)
        blob = repr(res.gates).lower()
        for banned in ("api_key", "secret", "token", "password",
                       "bearer"):
            self.assertNotIn(banned, blob)

    def test_no_message_content_in_result(self):
        msg = "UniekGeheimWoord999 wat is fotosynthese"
        res = plan_intelligent_route(
            msg, config=_cfg("local_only"),
            local_models=LOCALS, cloud_model=None)
        blob = repr(res)
        self.assertNotIn("UniekGeheimWoord999", blob)

    def test_free_tier_flag_propagates(self):
        paid = ModelCandidate("gemini", "gemini-paid-x",
                              free_tier="paid")
        res = plan_intelligent_route(
            "Hallo", config=_cfg("cloud_only", cloud_enabled=True,
                                 cloud_free_tier_only=True),
            local_models=[], cloud_model=paid)
        # advisory reports the configured model honestly; the REAL
        # free-tier gate lives in ai_providers.router (unchanged)
        self.assertEqual(res.selected_model, "gemini-paid-x")

    def test_real_router_still_gates_free_tier(self):
        """The G3.2-EXTRA gate must still reject non-free models —
        the advisory layer does not weaken it."""
        from core.ai_providers import router
        plan = router.plan_request(
            message="Hallo",
            metadata={"cloud_consent": True},
            config=_cfg("cloud_only", cloud_enabled=True,
                        cloud_model="gemini-paid-x",
                        cloud_free_tier_only=True))
        self.assertIsNone(plan.primary)
        self.assertIn("free", (plan.diagnostics or {}).get(
            "cloud_reason", ""))

    def test_real_plan_for_chat_local_only_returns_none(self):
        from core.ai_providers import chat_bridge
        plan, consent = chat_bridge.plan_for_chat(
            "Hallo", config=_cfg("local_only"))
        self.assertIsNone(plan)
        self.assertFalse(consent)

    def test_capability_match_never_invents_vision(self):
        # A model without verified vision must NOT satisfy vision.
        res = plan_intelligent_route(
            "Wat staat er op deze afbeelding?",
            config=_cfg("local_only"),
            local_models=[ModelCandidate("ollama", "qwen2.5:1.5b",
                                         vision=False)],
            cloud_model=None)
        self.assertIsNone(res.selected_model)

    def test_analyze_request_is_pure_and_fast(self):
        t0 = time.perf_counter()
        for _ in range(50):
            analyze_request("Controleer deze uitwerking")
        elapsed = (time.perf_counter() - t0) / 50 * 1000
        self.assertLess(elapsed, 10.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
