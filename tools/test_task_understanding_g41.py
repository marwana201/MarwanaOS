"""G4.1 — task_understanding tests (offline, deterministic).

Groups: A basiscategorieën, B conflicterende signalen,
C ambiguïteit, D attachments, E robustheid, F contract,
plus performance-benchmark.
"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ["MARWANAOS_DATA_DIR"] = tempfile.mkdtemp(
    prefix="marwanaos-g41-")

from core.task_understanding import (
    TASKS, TaskUnderstanding, classify_task, CLASSIFIER_VERSION)


def check(msg, expected, **kw):
    r = classify_task(msg, **kw)
    return r


# =====================================================================
# A. Basiscategorieën
# =====================================================================

class TestBasicCategories(unittest.TestCase):
    CASES = [
        ("Wat is fotosynthese?", "general_knowledge"),
        ("Leg uit hoe een electromotor werkt", "general_knowledge"),
        ("Los 3x + 5 = 20 op", "mathematics"),
        ("Bereken de integraal van x^2 van 0 tot 1", "mathematics"),
        ("Differentieer f(x) = 3x^2 + 2x", "mathematics"),
        ("Waarom werkt deze Python-functie niet?", "programming"),
        ("Help me een REST API te-debuggen", "programming"),
        ("Schrijf een JavaScript functie voor sorting", "programming"),
        ("Vat dit document samen", "document_analysis"),
        ("Analyseer deze PDF op hoofdlijnen", "document_analysis"),
        ("Wat staat er op deze afbeelding?", "vision"),
        ("Beschrijf wat je op de foto ziet", "vision"),
        ("Maak een lesvoorbereiding over breuken", "education"),
        ("Ontwerp een toets voor 3VWO wiskunde", "education"),
        ("Vergelijk deze twee bewijsvoeringen", "reasoning"),
        ("Wat zijn de voor- en nadelen van deze aanpak?", "reasoning"),
        ("Bedenk een origineel verhaalconcept", "creative"),
        ("Schrijf een gedicht over de herfst", "creative"),
        ("Open de instellingen", "system_task"),
        ("Start de whiteboard-app", "system_task"),
        ("Hoe gaat het?", "general_chat"),
        ("Bedankt, tot ziens!", "general_chat"),
        ("hallo", "general_chat"),
    ]

    def test_all_categories(self):
        for msg, expected in self.CASES:
            with self.subTest(msg=msg):
                r = classify_task(msg)
                self.assertEqual(r.primary_task, expected,
                                 f"{msg!r} → {r.primary_task}")
                self.assertIn(r.primary_task, TASKS)

    def test_unknown_empty(self):
        r = classify_task("")
        self.assertEqual(r.primary_task, "unknown")
        self.assertTrue(r.is_ambiguous)

    def test_unknown_whitespace(self):
        r = classify_task("   \n\t  ")
        self.assertEqual(r.primary_task, "unknown")

    def test_unknown_vague_deictic(self):
        r = classify_task("Maak dit beter")
        self.assertEqual(r.primary_task, "unknown")
        self.assertTrue(r.is_ambiguous)


# =====================================================================
# B. Conflicterende signalen
# =====================================================================

class TestConflictingSignals(unittest.TestCase):
    def test_math_plus_education(self):
        # Math content inside a lesson request → education (task is
        # teaching, not solving).
        r = classify_task(
            "Maak een lesplan met een oefening: los 2x+4=10 op")
        self.assertIn(r.primary_task, ("education", "mathematics"))
        self.assertTrue(r.secondary_tasks or
                        r.primary_task == "education")

    def test_programming_plus_document(self):
        r = classify_task("Analyseer deze Python-code in het document")
        self.assertIn(r.primary_task,
                      ("programming", "document_analysis"))

    def test_vision_plus_math(self):
        # Image attached + math-looking text → vision wins (seeing
        # the image IS the task).
        r = classify_task("Los deze opgave op", attachments=["opgave.png"])
        self.assertEqual(r.primary_task, "vision")

    def test_creative_plus_education(self):
        r = classify_task("Bedenk een verhaalschets voor de les")
        self.assertIn(r.primary_task, ("creative", "education"))

    def test_system_plus_question(self):
        r = classify_task("Open de instellingen en leg uit wat MQTT is")
        self.assertIn(r.primary_task, ("system_task",
                                       "general_knowledge"))


# =====================================================================
# C. Ambiguïteit
# =====================================================================

class TestAmbiguity(unittest.TestCase):
    def test_very_short(self):
        r = classify_task("ok")
        self.assertTrue(r.is_ambiguous or
                        r.primary_task in ("general_chat", "unknown"))

    def test_incomplete_question(self):
        r = classify_task("Wat is de")
        self.assertTrue(r.is_ambiguous or
                        r.primary_task in ("unknown",
                                           "general_knowledge",
                                           "general_chat"))

    def test_contradictory_signals(self):
        # Creative + programming equally strong → ambiguous flag.
        r = classify_task("Schrijf een Python-dicht")
        # Either way must be honest about uncertainty.
        self.assertTrue(r.is_ambiguous)
        self.assertLessEqual(r.confidence, 0.6)

    def test_emoji_only(self):
        r = classify_task("😊🎉👍")
        self.assertEqual(r.primary_task, "general_chat")
        self.assertTrue(r.is_ambiguous)
        self.assertLess(r.confidence, 0.5)

    def test_unrecognized(self):
        r = classify_task("asdfghjkl qwerty")
        self.assertIn(r.primary_task,
                      ("unknown", "general_chat", "general_knowledge"))

    def test_deictic_without_object(self):
        for msg in ("Analyseer dit", "Bekijk deze", "Verbeter dit"):
            r = classify_task(msg)
            self.assertTrue(r.is_ambiguous, msg)
            self.assertLessEqual(r.confidence, 0.6)


# =====================================================================
# D. Attachments
# =====================================================================

class TestAttachments(unittest.TestCase):
    def test_image_with_question(self):
        r = classify_task("Wat zie je hier?",
                          attachments=["foto.png"])
        self.assertEqual(r.primary_task, "vision")

    def test_image_with_path_object(self):
        r = classify_task("Beschrijf dit",
                          attachments=[{"name": "C:\\pics\\a.jpg"}])
        self.assertEqual(r.primary_task, "vision")

    def test_pdf_with_summary(self):
        r = classify_task("Vat dit samen",
                          attachments=["rapport.pdf"])
        self.assertEqual(r.primary_task, "document_analysis")

    def test_code_file_with_debug(self):
        r = classify_task("Waarom crasht deze code?",
                          attachments=["script.py"])
        self.assertEqual(r.primary_task, "programming")

    def test_attachment_without_question(self):
        r = classify_task("hier is het bestand",
                          attachments=["data.csv"])
        self.assertIn(r.primary_task,
                      ("document_analysis", "general_knowledge",
                       "unknown"))

    def test_multiple_attachments(self):
        r = classify_task("Bekijk alles",
                          attachments=["a.png", "b.pdf", "c.py"])
        self.assertIn(r.primary_task,
                      ("vision", "document_analysis", "programming",
                       "unknown"))

    def test_image_alone_still_vision(self):
        r = classify_task("", attachments=["img.png"])
        self.assertEqual(r.primary_task, "vision")

    def test_unknown_extension_ignored(self):
        r = classify_task("Wat is python?",
                          attachments=["bestand.xyz123"])
        self.assertIn(r.primary_task,
                      ("programming", "general_knowledge"))


# =====================================================================
# E. Robustheid
# =====================================================================

class TestRobustness(unittest.TestCase):
    def test_english_input(self):
        cases = [
            ("What is photosynthesis?", "general_knowledge"),
            ("Solve 3x + 5 = 20", "mathematics"),
            ("Debug this Python function", "programming"),
            ("Write a poem about autumn", "creative"),
            ("Open the settings", "system_task"),
            ("Summarize this document", "document_analysis"),
        ]
        for msg, expected in cases:
            with self.subTest(msg=msg):
                r = classify_task(msg)
                self.assertEqual(r.primary_task, expected)

    def test_uppercase(self):
        r = classify_task("LOs 3X + 5 = 20 OP")
        self.assertEqual(r.primary_task, "mathematics")

    def test_accents(self):
        r = classify_task("Wat is de betekenis vanót상의?")
        # unknown-ish but must not crash; primary must be valid.
        self.assertIn(r.primary_task, TASKS)

    def test_punctuation_heavy(self):
        r = classify_task("Los   3x+5=20   op!!! ???")
        self.assertEqual(r.primary_task, "mathematics")

    def test_long_prompt(self):
        msg = ("Ik ben bezig met een complex project en heb een "
               "vraag over wiskunde: kun je de afgeleide berekenen "
               "van de functie f(x) = x^3 - 2x^2 + 5x - 7? Alvast "
               "bedankt voor je hulp, het is belangrijk voor mijn "
               "examentraining volgende week.") * 3
        r = classify_task(msg)
        self.assertEqual(r.primary_task, "mathematics")

    def test_special_characters(self):
        r = classify_task("🚀💻 code: print('hello') → werkt niet?!")
        self.assertIn(r.primary_task, TASKS)

    def test_determinism(self):
        msg = "Vergelijk deze twee methoden voor analyse"
        r1 = classify_task(msg)
        r2 = classify_task(msg)
        self.assertEqual(r1, r2)

    def test_no_mutation_of_input(self):
        msg = "Wat is 2+2?"
        snapshot = msg
        classify_task(msg, attachments=["a.png"])
        self.assertEqual(msg, snapshot)


# =====================================================================
# F. Contract
# =====================================================================

class TestContract(unittest.TestCase):
    def test_confidence_range(self):
        for msg in ("", "hallo", "Los 2x=4 op",
                    "Maak een lesplan over linguïstiek"):
            r = classify_task(msg)
            self.assertGreaterEqual(r.confidence, 0.0)
            self.assertLessEqual(r.confidence, 1.0)

    def test_valid_category_always(self):
        for msg in ("", "asdf", "Los 3x=12 op", "Open settings",
                    "😊", "Wat is de mitochondriën?"):
            r = classify_task(msg)
            self.assertIn(r.primary_task, TASKS)

    def test_unknown_has_low_confidence(self):
        r = classify_task("")
        self.assertLessEqual(r.confidence, 0.3)

    def test_no_prompt_content_in_signals(self):
        msg = "Secretieve prompt metlol tokens"
        r = classify_task(msg)
        for sig in r.signals:
            self.assertNotIn("Secretieve", sig)
            self.assertNotIn("prompt", sig.lower())

    def test_version_present(self):
        r = classify_task("test")
        self.assertEqual(r.classifier_version, CLASSIFIER_VERSION)

    def test_result_is_frozen(self):
        r = classify_task("test")
        with self.assertRaises(Exception):
            r.primary_task = "hacked"  # type: ignore

    def test_secondary_tasks_valid(self):
        r = classify_task("Vergelijk deze twee Python-oplossingen")
        for t in r.secondary_tasks:
            self.assertIn(t, TASKS)


# =====================================================================
# Performance benchmark
# =====================================================================

class TestPerformance(unittest.TestCase):
    SAMPLE = [
        "Wat is fotosynthese?",
        "Los 3x + 5 = 20 op",
        "Waarom werkt deze Python-functie niet?",
        "Maak een lesvoorbereiding over breuken",
        "Vergelijk deze twee methoden",
        "Bedenk een verhaalconcept",
        "Open de instellingen",
        "Hoe gaat het?",
        "Analyseer dit document",
        "Beschrijf deze afbeelding",
    ] * 10

    def test_average_under_5ms(self):
        # warmup
        for m in self.SAMPLE[:10]:
            classify_task(m)
        t0 = time.perf_counter()
        for m in self.SAMPLE:
            classify_task(m)
        elapsed = (time.perf_counter() - t0) / len(self.SAMPLE)
        self.assertLess(elapsed * 1000, 5.0,
                        f"avg {elapsed*1000:.2f}ms > 5ms")

    def test_p95_under_15ms(self):
        times = []
        for m in self.SAMPLE:
            t0 = time.perf_counter()
            classify_task(m)
            times.append((time.perf_counter() - t0) * 1000)
        times.sort()
        p95 = times[int(len(times) * 0.95)]
        self.assertLess(p95, 15.0, f"p95 {p95:.2f}ms > 15ms")




# =====================================================================
# Extra directed cases (G4.1 minimum coverage)
# =====================================================================

class TestExtraCases(unittest.TestCase):
    CASES = [
        # mathematics
        ("Wat is de afgeleide van sin(x)?", "mathematics"),
        ("Bereken 144 / 12", "mathematics"),
        ("Los de ongelijkheid 2x - 3 > 7 op", "mathematics"),
        # programming
        ("Deze SQL query geeft een syntax error", "programming"),
        ("Hoe maak ik een docker container?", "programming"),
        ("Refactor deze functie naar async/await", "programming"),
        # document_analysis
        ("Vat de kernpunten van dit artikel samen", "document_analysis"),
        ("Extraheer de namen uit dit contract", "document_analysis"),
        # vision
        ("Wat is dit voor een diagram?", "vision"),
        ("Lees de tekst op deze schermafbeelding", "vision"),
        # education
        ("Maak oefenopdrachten over breuken voor brugklassers", "education"),
        ("Geef feedback op deze lesbeschrijving", "education"),
        # reasoning
        ("Welk scenario is hier het beste?", "reasoning"),
        ("Analyseer de voor- en nadelen van deze strategie", "reasoning"),
        # creative
        ("Bedenk een tagline voor een sustainability-app", "creative"),
        ("Schrijf een blogpost over remote work", "creative"),
        # system_task
        ("Sluit het dashboard venster", "system_task"),
        ("Verander het thema naar donker", "system_task"),
        # general_knowledge
        ("Wie was Marie Curie?", "general_knowledge"),
        ("Hoe werkt het_coordinationstelsel van de EU?", "general_knowledge"),
        # general_chat
        ("Alles goed?", "general_chat"),
        ("Fijne dag verder!", "general_chat"),
    ]

    def test_extra_cases(self):
        for msg, expected in self.CASES:
            with self.subTest(msg=msg):
                r = classify_task(msg)
                self.assertEqual(r.primary_task, expected,
                                 f"{msg!r} -> {r.primary_task}")

    def test_attachment_combinations(self):
        combos = [
            (["a.png"], "Wat zie je?", "vision"),
            (["b.pdf"], "Vat samen", "document_analysis"),
            (["c.py"], "Debug deze", "programming"),
            (["d.txt"], "Lees dit bestand", "document_analysis"),
        ]
        for atts, msg, expected in combos:
            with self.subTest(atts=atts):
                r = classify_task(msg, attachments=atts)
                self.assertEqual(r.primary_task, expected)

    def test_confidence_never_nan_or_negative(self):
        import math
        for msg in ("", "x", "Los 1+1=2 op", "😊🎉", "Analyseer dit"):
            r = classify_task(msg)
            self.assertFalse(math.isnan(r.confidence))
            self.assertGreaterEqual(r.confidence, 0.0)

    def test_signals_never_contain_raw_message(self):
        msg = "UniekWillekeurigWoord123"
        r = classify_task(msg)
        for sig in r.signals:
            self.assertNotIn(msg, sig)

    def test_long_attachment_list(self):
        r = classify_task("bekijk", attachments=[f"f{i}.png" for i in range(20)])
        self.assertIn(r.primary_task, TASKS)



class TestAdditionalG41(unittest.TestCase):
    def test_misc_cases_1(self):
        cases = [
            ("Hoe gaat het met je?", "general_chat"),
            ("Bedankt!", "general_chat"),
            ("Vertel me een mop", "creative"),
            ("Reken 144 gedeeld door 12 uit", "mathematics"),
        ]
        for msg, exp in cases:
            r = classify_task(msg)
            self.assertEqual(r.primary_task, exp, msg)

    def test_misc_cases_2(self):
        cases = [
            ("Schrijf een JavaScript-functie die een lijst sorteert", "programming"),
            ("Lees dit contract en markeer de clausules over opzegging", "document_analysis"),
            ("Wat is het verschil tussen een transmis-sie en een transmissie?", "general_knowledge"),
        ]
        for msg, exp in cases:
            r = classify_task(msg)
            self.assertEqual(r.primary_task, exp, f"{msg!r} -> {r.primary_task}")

    def test_misc_cases_3(self):
        cases = [
            ("Som？", "unknown"),
            ("12345 67890", "unknown"),
            ("Vertel me over fotosynthese", "general_knowledge"),
            ("Schets een users flow voor de onboarding", "creative"),
        ]
        for msg, exp in cases:
            r = classify_task(msg)
            self.assertEqual(r.primary_task, exp, f"{msg!r} -> {r.primary_task}")

    def test_misc_cases_4(self):
        cases = [
            ("Alles goed hier?", "general_chat"),
            ("Analyseren en categoriseren van deze dataset", "document_analysis"),
            ("Help mij met mijn huiswerk", "education"),
            ("Geef een strategisch advies over pricing", "reasoning"),
        ]
        for msg, exp in cases:
            r = classify_task(msg)
            self.assertEqual(r.primary_task, exp, f"{msg!r} -> {r.primary_task}")

    def test_secondary_tasks_present_on_conflict(self):
        r = classify_task("Los deze wiskunde-opdracht stap voor stap op")
        self.assertEqual(r.primary_task, "mathematics")
        self.assertIn("education", r.secondary_tasks)

    def test_ambiguous_short_deictic(self):
        r = classify_task("maak dit beter")
        self.assertTrue(r.is_ambiguous)
        self.assertIn(r.primary_task, ("unknown", "general_chat", "general_knowledge"))

    def test_empty_attachments_list(self):
        r1 = classify_task("Wat is fotosynthese?")
        r2 = classify_task("Wat is fotosynthese?", attachments=[])
        self.assertEqual(r1.primary_task, r2.primary_task)
        self.assertEqual(r1.confidence, r2.confidence)

    def test_attachment_case_insensitive(self):
        r = classify_task("samenvatten", attachments=["DOC.PDF"])
        self.assertEqual(r.primary_task, "document_analysis")

    def test_unicode_math_symbols(self):
        r = classify_task("Los x² + 5x + 6 = 0 op")
        self.assertEqual(r.primary_task, "mathematics")

    def test_no_exception_on_very_long_input(self):
        r = classify_task("vraag " * 5000 + "wat is fotosynthese")
        self.assertEqual(r.primary_task, "general_knowledge")


if __name__ == "__main__":
    unittest.main(verbosity=2)
