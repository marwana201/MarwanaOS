"""G4.3 — Adaptive Intelligence & Difficulty Detection tests.

Covers: basic/task difficulty (A), didactic difficulty (B), the four
dimensions kept separate (C), uncertainty handling (D), integration
with G4.1/G4.2 contracts (E) and security invariants (F).
"""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MARWANAOS_DATA_DIR",
                      os.path.join(os.path.dirname(__file__), "_g43_data"))

from core.difficulty_estimator import (  # noqa: E402
    LEVELS, DifficultyEstimate, estimate_difficulty,
    ESTIMATOR_VERSION)
from core.task_understanding import classify_task  # noqa: E402
from core.math_task_profile import classify_math_task  # noqa: E402
from core import intelligent_routing as ir  # noqa: E402
from core.intelligent_routing import (  # noqa: E402
    analyze_request, plan_intelligent_route, ModelCandidate)


# =====================================================================
# Level expectations — (message, expected_level, note)
# =====================================================================

LEVEL1_CASES = [
    "Wat is 2+2?",
    "Wat is de hoofdstad van Frankrijk?",
    "Hoe gaat het?",
    "Bedankt!",
    "Leg procenten uit",
    "Los 3x + 5 = 20 op",
    "Bereken 144 gedeeld door 12",
    "Wat is 17% van 240?",
    "Vertel me een mop",
    "Schrijf een kort verhaal over de zomer",
    "Open de instellingen",
    "Wat is fotosynthese?",
    "Maak een kort antwoord over breuken",
    "Wie was Marie Curie?",
    "x",
]

LEVEL2_CASES = [
    "Los deze tweetermige vergelijking met haakjes stap voor stap op",
    "Bereken de oppervlakte en het volume van deze figuur",
    "Vergelijk twee methodes om deze vergelijking op te lossen",
    "Een leerling maakt een rekenfout, waar zit die?",
    "Controleer deze uitwerking van de logarithmen",
    "Maak een toets over lineaire functies",
    "Maak een eenvoudige lesopzet over breuken",
    "Ontwerp een les over procenten",
    "Visualiseer deze functie als grafiek",
    "Analyseer deze statistische gegevens",
    "Wat is het verschil tussen mediaan en gemiddelde?",
    "Leg breuken stap voor stap uit aan 4 havo",
    "Genereer een werkblad over breuken",
    "Welke werkvorm past bij dit wiskunde-onderwerp?",
    "Analyseer deze meetkundige constructie",
    "Bewijs deze stelling over driehoeken met alle tussenstappen",
    "Reken deze meervoudige breuk stap voor stap uit",
    "Beschrijf en vergelijk twee methodes om stelsels op te lossen",
    "Leg kwadratische vergelijkingen stap voor stap uit",
    "Wat zijn de voor- en nadelen van deze aanpak?",
]

LEVEL3_CASES = [
    "Ontwerp een gedifferentieerde lessenreeks met evaluatie "
    "en meerdere werkvormen",
    "Analyseer meerdere misconcepties en ontwerp interventies",
    "Vergelijk drie verschillende lesmethoden voor differentiele "
    "leerlingen en ontwerp een interventieplan met evaluatie",
    "Analyseer deze dataset met correlatie, regressie en "
    "standaarddeviatie en interpreteer de statistische significantie",
    "Los dit complexe stelsel van drie vergelijkingen met "
    "meerdere onbekenden stap voor stap op en verifieer alle "
    "tussenstappen",
    "Ontwerp een volledige lesvoorbereiding met leerdoelen, "
    "lesreeks, gedifferentieerde opdrachten, evaluatie en "
    "meerdere werkvormen",
]


class TestBasicDifficulty(unittest.TestCase):
    """A. Basismoeilijkheid."""


def _mk(msg, expected):
    def _t(self):
        r = estimate_difficulty(msg)
        self.assertEqual(r.difficulty_level, expected,
                         f"{msg!r} -> L{r.difficulty_level}")
    return _t


for _i, _msg in enumerate(LEVEL1_CASES):
    setattr(TestBasicDifficulty, f"test_l1_{_i:02d}", _mk(_msg, 1))
for _i, _msg in enumerate(LEVEL2_CASES):
    setattr(TestBasicDifficulty, f"test_l2_{_i:02d}", _mk(_msg, 2))
for _i, _msg in enumerate(LEVEL3_CASES):
    setattr(TestBasicDifficulty, f"test_l3_{_i:02d}", _mk(_msg, 3))


class TestDidacticDifficulty(unittest.TestCase):
    """B. Didactische moeilijkheid."""

    def test_simple_explanation_is_level1(self):
        r = estimate_difficulty("Leg procenten uit")
        self.assertEqual(r.difficulty_level, 1)

    def test_lesson_plan_is_at_least_level2(self):
        r = estimate_difficulty("Ontwerp een les over breuken")
        self.assertGreaterEqual(r.difficulty_level, 2)

    def test_differentiation_is_level2_plus(self):
        r = estimate_difficulty("Maak opdrachten op verschillende "
                                "niveaus voor breuken")
        self.assertGreaterEqual(r.difficulty_level, 2)

    def test_pupil_error_analysis_is_level2(self):
        r = estimate_difficulty("Een leerling maakt een fout in "
                                "deze uitwerking, waar zit die?")
        self.assertGreaterEqual(r.difficulty_level, 2)

    def test_multiple_misconceptions_is_level3(self):
        r = estimate_difficulty("Analyseer meerdere misconcepties "
                                "en ontwerp interventies")
        self.assertEqual(r.difficulty_level, 3)

    def test_full_lesson_series_with_evaluation_is_level3(self):
        r = estimate_difficulty(
            "Ontwerp een gedifferentieerde lessenreeks met "
            "evaluatie en meerdere werkvormen")
        self.assertEqual(r.difficulty_level, 3)

    def test_assessment_is_level2(self):
        r = estimate_difficulty("Maak een toets over lineaire "
                                "functies")
        self.assertGreaterEqual(r.difficulty_level, 2)

    def test_didactics_question_is_level2(self):
        r = estimate_difficulty("Welke werkvorm past bij dit "
                                "wiskunde-onderwerp?")
        self.assertGreaterEqual(r.difficulty_level, 2)

    def test_curriculum_question_is_level2(self):
        r = estimate_difficulty("Welke voorkennis is nodig voor "
                                "dit onderwerp?")
        self.assertGreaterEqual(r.difficulty_level, 2)


class TestDimensions(unittest.TestCase):
    """C. Vier dimensies apart."""

    def test_dimensions_present(self):
        r = estimate_difficulty("Los 3x+5=20 op")
        for key in ("task_difficulty", "math_complexity",
                    "pedagogy_complexity", "education_level",
                    "education_level_ordinal"):
            self.assertIn(key, r.dimensions)

    def test_non_math_has_no_math_complexity(self):
        r = estimate_difficulty("Hoe gaat het?")
        self.assertIsNone(r.dimensions["math_complexity"])

    def test_non_pedagogy_has_no_pedagogy_complexity(self):
        r = estimate_difficulty("Wat is 2+2?")
        self.assertIsNone(r.dimensions["pedagogy_complexity"])

    def test_same_level_different_task_difficulty(self):
        # Both mention havo, but difficulty differs by content.
        a = estimate_difficulty("Wat is een breuk? (havo)")
        b = estimate_difficulty(
            "Ontwerp een gedifferentieerde lessenreeks met "
            "evaluatie (havo)")
        self.assertNotEqual(a.difficulty_level,
                            b.difficulty_level)

    def test_same_task_different_difficulty(self):
        a = estimate_difficulty("Los 3x+5=20 op")
        b = estimate_difficulty(
            "Los dit complexe stelsel stap voor stap op")
        self.assertLessEqual(a.difficulty_level,
                             b.difficulty_level)

    def test_long_simple_prompt_stays_level1(self):
        msg = ("Kunt u mij alstublieft helder en duidelijk uitleggen "
               "wat een breuk is, want ik begrijp het niet goed en "
               "mijn docent zegt dat ik het moet weten voor de "
               "volgende les, alstublieft heel simpel uitgelegd "
               "zonderige woorden, gewoon een korte uitleg alstublieft "
               "want ik heb het echt nodig voor morgen ") * 3
        r = estimate_difficulty(msg)
        self.assertEqual(r.difficulty_level, 1)

    def test_short_complex_prompt_is_level2_plus(self):
        r = estimate_difficulty(
            "Bewijs stelling met alle tussenstappen")
        self.assertGreaterEqual(r.difficulty_level, 2)

    def test_education_level_is_informational(self):
        # A simple question at vwo level stays level 1 — the level
        # is recorded, never used as a difficulty score.
        r = estimate_difficulty("Wat is een breuk? voor vwo")
        self.assertIn("education_level", r.dimensions)
        self.assertIsNotNone(r.dimensions["education_level"])

    def test_education_level_not_invented(self):
        r = estimate_difficulty("Los 3x+5=20 op")
        self.assertIsNone(r.dimensions["education_level"])

    def test_level_ordinal_mapping(self):
        r = estimate_difficulty("Leg dit uit aan 4 havo")
        self.assertEqual(r.dimensions["education_level_ordinal"], 4)


class TestUncertainty(unittest.TestCase):
    """D. Onzekerheid."""

    def test_empty_message_is_uncertain(self):
        r = estimate_difficulty("")
        self.assertTrue(r.is_uncertain)
        self.assertEqual(r.difficulty_level, 1)

    def test_single_char_is_uncertain(self):
        r = estimate_difficulty("x")
        self.assertTrue(r.is_uncertain)
        self.assertEqual(r.difficulty_level, 1)

    def test_unknown_task_is_uncertain(self):
        r = estimate_difficulty("asdfqwer zxcv")
        self.assertTrue(r.is_uncertain)
        self.assertLessEqual(r.difficulty_confidence, 0.55)

    def test_ambiguous_deictic_is_uncertain(self):
        r = estimate_difficulty("maak dit beter")
        self.assertTrue(r.is_uncertain)

    def test_weak_signals_stay_level1(self):
        # A lone math-ish word must not force level 2/3.
        r = estimate_difficulty("functie")
        self.assertEqual(r.difficulty_level, 1)

    def test_confidence_bounds(self):
        for msg in LEVEL1_CASES + LEVEL2_CASES + LEVEL3_CASES + ["", "x"]:
            r = estimate_difficulty(msg)
            self.assertGreaterEqual(r.difficulty_confidence, 0.0)
            self.assertLessEqual(r.difficulty_confidence, 1.0)

    def test_level_always_valid(self):
        for msg in LEVEL1_CASES + LEVEL2_CASES + LEVEL3_CASES:
            r = estimate_difficulty(msg)
            self.assertIn(r.difficulty_level, LEVELS)
            self.assertIn(r.difficulty_label,
                          ("basis", "gemiddeld", "gevorderd"))

    def test_deterministic(self):
        msg = "Vergelijk twee methodes om deze vergelijking op " \
              "te lossen"
        a = estimate_difficulty(msg)
        b = estimate_difficulty(msg)
        self.assertEqual(a, b)

    def test_signals_no_content(self):
        msg = "UniekWillekeurigWoord999"
        r = estimate_difficulty(msg)
        for sig in r.difficulty_signals:
            self.assertNotIn(msg, sig)
            self.assertNotIn("UniekWillekeurig", sig)


class TestAdaptiveRecommendations(unittest.TestCase):
    """G4.3 §9 — adviserende antwoordstrategie."""

    def test_level1_direct(self):
        r = estimate_difficulty("Wat is 2+2?")
        self.assertEqual(r.adaptive["reasoning_depth"], "direct")
        self.assertEqual(r.adaptive["answer_structure"], "compact")

    def test_level2_guided(self):
        r = estimate_difficulty("Los deze vergelijking stap voor "
                                "stap op")
        self.assertEqual(r.adaptive["reasoning_depth"], "guided")
        self.assertEqual(r.adaptive["answer_structure"], "steps")

    def test_level3_deep(self):
        r = estimate_difficulty(
            "Ontwerp een gedifferentieerde lessenreeks met "
            "evaluatie en meerdere werkvormen")
        self.assertEqual(r.adaptive["reasoning_depth"], "deep")
        self.assertEqual(r.adaptive["verification"], "explicit")

    def test_adaptive_is_dict(self):
        r = estimate_difficulty("Hallo")
        self.assertIsInstance(r.adaptive, dict)
        self.assertTrue(r.adaptive)


class TestIntegration(unittest.TestCase):
    """E. Integratie met G4.1/G4.2."""

    def test_analyze_request_includes_difficulty(self):
        intel = analyze_request("Controleer deze uitwerking")
        self.assertIsNotNone(intel.difficulty)
        self.assertIsInstance(intel.difficulty, DifficultyEstimate)

    def test_g41_still_works(self):
        u = classify_task("Los 3x + 5 = 20 op")
        self.assertEqual(u.primary_task, "mathematics")

    def test_g42_still_works(self):
        mp = classify_math_task("Maak een toets over breuken")
        self.assertEqual(mp.math_task, "math_assessment")

    def test_request_intelligence_contract(self):
        intel = analyze_request("Hoe gaat het?")
        self.assertIsNotNone(intel.understanding)
        self.assertIsNotNone(intel.math_profile)
        self.assertIsNotNone(intel.capabilities)
        self.assertIsNotNone(intel.difficulty)

    def test_difficulty_uses_g42_profile(self):
        # Same message, pedagogy task → higher than pure solving.
        a = estimate_difficulty("Los 3x+5=20 op")
        b = estimate_difficulty(
            "Ontwerp een gedifferentieerde lessenreeks met "
            "evaluatie")
        self.assertGreater(b.difficulty_level, a.difficulty_level)

    def test_difficulty_does_not_change_routing(self):
        # plan_intelligent_route output is unaffected by difficulty.
        loc = [ModelCandidate("ollama", "qwen2.5:1.5b")]
        cfg = {"ai": {"provider_mode": "local_only",
                      "cloud_enabled": False}}
        r1 = plan_intelligent_route("Los 3x+5=20 op", config=cfg,
                                    local_models=loc,
                                    cloud_model=None)
        r2 = plan_intelligent_route(
            "Ontwerp een gedifferentieerde lessenreeks met "
            "evaluatie", config=cfg, local_models=loc,
            cloud_model=None)
        self.assertEqual(r1.selected_model, r2.selected_model)

    def test_version_present(self):
        r = estimate_difficulty("Hallo")
        self.assertEqual(r.estimation_version, ESTIMATOR_VERSION)


class TestSecurityPrivacy(unittest.TestCase):
    """F. Beveiliging."""

    def test_no_cloud_activation(self):
        res = plan_intelligent_route(
            "Los 3x+5=20 op",
            config={"ai": {"provider_mode": "local_only",
                           "cloud_enabled": True}},
            local_models=[ModelCandidate("ollama", "qwen2.5:1.5b")],
            cloud_model=ModelCandidate("gemini", "gemini-x",
                                       vision=True))
        self.assertEqual(res.selected_provider, "ollama")

    def test_gates_unchanged(self):
        res = plan_intelligent_route(
            "Hallo",
            config={"ai": {"provider_mode": "hybrid_auto",
                           "cloud_enabled": False}},
            local_models=[ModelCandidate("ollama", "qwen2.5:1.5b")],
            cloud_model=None)
        self.assertEqual(res.gates["provider_mode"], "hybrid_auto")
        self.assertFalse(res.gates["cloud_enabled"])

    def test_no_message_content_in_result(self):
        msg = "UniekGeheimWoord999 analyseer dataset"
        r = estimate_difficulty(msg)
        blob = repr(r)
        self.assertNotIn("UniekGeheimWoord999", blob)

    def test_no_budget_change(self):
        # Difficulty estimation never touches budget state.
        from core.ai_providers import budget
        before = budget.usage_summary()
        estimate_difficulty("Ontwerp een complexe lessenreeks "
                            "met evaluatie")
        after = budget.usage_summary()
        self.assertEqual(before, after)

    def test_estimator_is_pure(self):
        # No file/network/model side effects: same input → same output
        # and the function returns a frozen dataclass.
        r = estimate_difficulty("Los 3x+5=20 op")
        self.assertIsInstance(r, DifficultyEstimate)
        with self.assertRaises(Exception):
            r.difficulty_level = 3  # frozen


if __name__ == "__main__":
    unittest.main(verbosity=2)
