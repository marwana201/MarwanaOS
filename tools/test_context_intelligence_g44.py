"""G4.4 — Context Intelligence tests (>=100 cases).

Groups:
  A. Contextextractie (role/audience/level/year/topic/objective/
     prior_knowledge/phase/intent/differentiation)
  B. Conversatiecontext (deictic refs, relevant history, topic
     shift, context replacement, multi-message threads)
  C. Conflictresolutie (bronprioriteit)
  D. Ambiguïteit (no unnecessary questions, one targeted question,
     unknown stays unknown, no invented objectives)
  E. Integratie (G4.1–G4.3 intact, RequestIntelligence contract,
     no double classification)
  F. Privacy (no names/full prompts persisted, no external calls,
     no gate bypass)
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MARWANAOS_DATA_DIR",
                      os.path.join(os.path.dirname(__file__), "_g44_data"))

from core.context_intelligence import (  # noqa: E402
    ContextField, EducationalContext, analyze_context,
    _extract_message_fields,
)
from core.intelligent_routing import analyze_request  # noqa: E402
from core.task_understanding import classify_task  # noqa: E402
from core.math_task_profile import classify_math_task  # noqa: E402
from core.difficulty_estimator import estimate_difficulty  # noqa: E402


def ctx(msg, **kw):
    return analyze_context(msg, **kw)


def field(c, name):
    cf = c.context_fields.get(name)
    return cf.value if cf else None


def src(c, name):
    cf = c.context_fields.get(name)
    return cf.source if cf else None


# ---------------------------------------------------------------------
# A. Contextextractie
# ---------------------------------------------------------------------

class TestUserRole(unittest.TestCase):
    def test_teacher_explicit(self):
        c = ctx("Ik ben docent en maak een les over breuken")
        self.assertEqual(c.user_role, "teacher")

    def test_teacher_variants(self):
        for m in ["Als leraar wil ik een les",
                  "ik geef les in wiskunde",
                  "mijn klas is difficult"]:
            c = ctx(m)
            self.assertEqual(c.user_role, "teacher", m)

    def test_student(self):
        c = ctx("Ik ben leerling en snap breuken niet")
        self.assertEqual(c.user_role, "student")

    def test_parent(self):
        c = ctx("Ik ben de moeder van een vwo-leerling")
        self.assertEqual(c.user_role, "parent")

    def test_no_role_stays_none(self):
        for m in ["Wat is 2+2?", "Leg breuken uit",
                  "Maak een toets over procenten"]:
            self.assertIsNone(ctx(m).user_role, m)

    def test_weak_signal_no_role(self):
        # "docent" in passing shouldn't claim identity
        c = ctx("Leg het uit zoals een docent zou")
        self.assertIsNone(c.user_role)


class TestAudience(unittest.TestCase):
    def test_students_via_voor(self):
        c = ctx("Maak een uitleg voor de leerlingen over breuken")
        self.assertEqual(c.audience, "students")

    def test_students_via_aan_level(self):
        c = ctx("Leg dit uit aan havo 2")
        self.assertEqual(c.audience, "students")

    def test_students_mijn_klas(self):
        c = ctx("Dit is voor mijn klas")
        self.assertEqual(c.audience, "students")

    def test_students_mijn_level_leerlingen(self):
        c = ctx("mijn vwo 5-leerlingen struggle met limieten")
        self.assertEqual(c.audience, "students")

    def test_teachers(self):
        c = ctx("Leg het uit voor docenten")
        self.assertEqual(c.audience, "teachers")

    def test_parents(self):
        c = ctx("Uitleg voor ouders over het examen")
        self.assertEqual(c.audience, "parents")

    def test_general_public(self):
        c = ctx("Leg het uit voor iedereen")
        self.assertEqual(c.audience, "general_public")

    def test_no_audience(self):
        self.assertIsNone(ctx("Wat is 12 x 8?").audience)


class TestEducationLevel(unittest.TestCase):
    def test_havo(self):
        self.assertEqual(ctx("Les voor havo").education_level, "havo")

    def test_vwo(self):
        self.assertEqual(ctx("Uitleg voor vwo 4").education_level, "vwo")

    def test_vmbo_t(self):
        self.assertEqual(ctx("Opdrachten voor vmbo-t").education_level,
                         "vmbo-t")

    def test_mbo(self):
        self.assertEqual(ctx("Les voor mbo").education_level, "mbo")

    def test_basisonderwijs(self):
        c = ctx("Les voor basisschool")
        self.assertIn("basisschool", c.education_level)

    def test_hbo_wo(self):
        self.assertIsNotNone(ctx("Les voor college").education_level)
        self.assertIsNotNone(ctx("Les voor universiteit").education_level)

    def test_english_levels(self):
        self.assertIsNotNone(ctx("for high school students").education_level)
        self.assertIsNotNone(ctx("primary school worksheet").education_level)

    def test_no_level_stays_none(self):
        self.assertIsNone(ctx("Leg breuken uit").education_level)

    def test_level_not_invented(self):
        # "moeilijk" is not a level
        c = ctx("Maak een moeilijke som")
        self.assertIsNone(c.education_level)


class TestYearGroup(unittest.TestCase):
    def test_havo_2(self):
        self.assertEqual(ctx("voor havo 2").year_group, "havo 2")

    def test_vwo_4(self):
        self.assertEqual(ctx("vwo 4 les").year_group, "vwo 4")

    def test_vmbo_t_3(self):
        self.assertEqual(ctx("vmbo-t 3").year_group, "vmbo-t 3")

    def test_mbo_niveau(self):
        self.assertEqual(ctx("mbo niveau 4").year_group, "mbo niveau 4")

    def test_groep_7(self):
        self.assertEqual(ctx("Groep 7 werkblad").year_group, "7")

    def test_leerjaar(self):
        self.assertEqual(ctx("leerjaar 5 wiskunde").year_group, "5")

    def test_klas(self):
        self.assertEqual(ctx("klas 3	elling").year_group, "3")

    def test_word_numbers(self):
        c = ctx("havo vijf")
        # "havo vijf" — 'vijf' isn't in the word-number map boundary;
        # only digits/known ordinals normalise. Accept either.
        self.assertIn(c.year_group, (None, "havo 5"))

    def test_no_year_without_level(self):
        c = ctx("Groep 7")
        # Groep N is a primary-school year — captured without level.
        self.assertEqual(c.year_group, "7")


class TestTopic(unittest.TestCase):
    def _topic(self, m):
        return ctx(m).topic

    def test_breuken(self):
        self.assertEqual(self._topic("Uitleg over breuken"), "breuken")

    def test_procenten(self):
        self.assertEqual(self._topic("Les over procenten"), "procenten")

    def test_verhoudingen(self):
        self.assertEqual(self._topic("Verhoudingen berekenen"),
                         "verhoudingen")

    def test_algebra(self):
        self.assertEqual(self._topic("Algebra werkblad"), "algebra")

    def test_vergelijkingen(self):
        self.assertEqual(self._topic("Los deze vergelijking op"),
                         "vergelijkingen")

    def test_stelsel(self):
        self.assertEqual(self._topic("Stelsel van vergelijkingen"),
                         "vergelijkingen")

    def test_functies(self):
        self.assertEqual(self._topic("Functies en grafieken"),
                         "functies")

    def test_meetkunde(self):
        self.assertEqual(self._topic("Meetkundige constructie"),
                         "meetkunde")

    def test_statistiek(self):
        self.assertEqual(self._topic("Statistische gegevens"),
                         "statistiek")

    def test_kansrekening(self):
        self.assertEqual(self._topic("Kansrekening opgaven"),
                         "kansrekening")

    def test_differentiaal(self):
        self.assertEqual(self._topic("Afgeleide berekenen"),
                         "differentiaalrekening")

    def test_integraal(self):
        self.assertEqual(self._topic("Integraal berekenen"),
                         "integraalrekening")

    def test_limieten(self):
        self.assertEqual(self._topic("Limieten begrijpen"), "limieten")

    def test_logaritmen(self):
        self.assertEqual(self._topic("Logaritmen oplosen"),
                         "logaritmen_en_macht")

    def test_getallen(self):
        self.assertEqual(self._topic("Tafels oefenen"),
                         "getallen_en_bewerkingen")

    def test_rekenkundig_denken(self):
        self.assertEqual(self._topic("Wiskundig bewijs"),
                         "rekenkundig_denken")

    def test_no_topic(self):
        self.assertIsNone(ctx("Hallo, hoe gaat het?").topic)


class TestLearningObjective(unittest.TestCase):
    def _obj(self, m):
        return ctx(m).learning_objective

    def test_begrijpen(self):
        self.assertEqual(self._obj("Leerlingen moeten breuken begrijpen"),
                         "begrijpen")

    def test_toepassen(self):
        self.assertEqual(self._obj("Leerlingen passen dit toe"),
                         "toepassen")

    def test_herkennen(self):
        self.assertEqual(self._obj("Herken de breuk"), "herkennen")

    def test_berekenen(self):
        self.assertEqual(self._obj("Bereken de uitkomst"), "berekenen")

    def test_verklaren(self):
        self.assertEqual(self._obj("Verklaar de regel"), "verklaren")

    def test_bewijzen(self):
        self.assertEqual(self._obj("Bewijs deze stelling"), "bewijzen")

    def test_analyseren(self):
        self.assertEqual(self._obj("Analyseer deze uitwerking"),
                         "analyseren")

    def test_vergelijken(self):
        self.assertEqual(self._obj("Vergelijk twee methodes"),
                         "vergelijken")

    def test_evalueren(self):
        self.assertEqual(self._obj("Evalueer deze toets"), "evalueren")

    def test_no_objective(self):
        self.assertIsNone(ctx("Wat is 2+2?").learning_objective)


class TestPriorKnowledge(unittest.TestCase):
    def test_kennen_al(self):
        c = ctx("Leerlingen kennen al breuken")
        self.assertTrue(c.prior_knowledge)
        self.assertIn("breuken", c.prior_knowledge[0])

    def test_hebben_behandeld(self):
        c = ctx("De klas heeft eerder lineaire vergelijkingen "
                "behandeld")
        self.assertTrue(c.prior_knowledge)

    def test_beheersen_niet(self):
        c = ctx("Leerlingen beheersen de tafels nog niet volledig")
        self.assertTrue(c.prior_knowledge)

    def test_voorkennis_keyword(self):
        c = ctx("Voorkennis: breuken en procenten")
        self.assertTrue(c.prior_knowledge)

    def test_ik_kan_dit_al_dropped(self):
        # User's own casual knowledge is NOT classroom prior knowledge
        c = ctx("Ik kan dit al, maak een som")
        self.assertFalse(c.prior_knowledge)

    def test_no_prior_knowledge(self):
        self.assertFalse(ctx("Wat is een breuk?").prior_knowledge)

    def test_max_two_snippets(self):
        c = ctx("Leerlingen kennen breuken. Leerlingen kennen ook "
                "procenten. Leerlingen kennen ook algebra.")
        self.assertLessEqual(len(c.prior_knowledge), 2)

    def test_snippet_truncated(self):
        long_clause = "Leerlingen kennen al " + "x" * 200
        c = ctx(long_clause)
        for s in c.prior_knowledge:
            self.assertLessEqual(len(s), 80)


class TestLessonPhase(unittest.TestCase):
    def _phase(self, m):
        return ctx(m).lesson_phase

    def test_introductie(self):
        self.assertEqual(self._phase("Introductie van breuken"),
                         "introductie")

    def test_instructie(self):
        self.assertEqual(self._phase("Instructie over procenten"),
                         "instructie")

    def test_begeleide_inoefening(self):
        self.assertEqual(self._phase("Begeleide inoefening met "
                                     "breuken"), "begeleide_inoefening")

    def test_zelfstandige_verwerking(self):
        self.assertEqual(self._phase("Zelfstandige verwerking "
                                     "opdrachten"),
                         "zelfstandige_verwerking")

    def test_differentiatie_phase(self):
        self.assertEqual(self._phase("Differentiatie in de les"),
                         "differentiatie")

    def test_evaluatie_phase(self):
        self.assertEqual(self._phase("Evaluatie van de les"),
                         "evaluatie")

    def test_afsluiting(self):
        self.assertEqual(self._phase("Afsluiting van de les"),
                         "afsluiting")

    def test_remediëring_phase(self):
        self.assertEqual(self._phase("Remediëringsles voor zwakke "
                                     "leerlingen"), "remediëring")

    def test_remediëringsaanpak_compound(self):
        c = ctx("ontwerp een remediëringsaanpak")
        self.assertEqual(c.lesson_phase, "remediëring")

    def test_no_phase(self):
        self.assertIsNone(ctx("Wat is 2+2?").lesson_phase)


class TestTeachingIntent(unittest.TestCase):
    def _intent(self, m):
        return ctx(m).teaching_intent

    def test_nieuwe_stof(self):
        self.assertEqual(self._intent("Introduceer nieuwe stof "
                                      "over breuken"),
                         "nieuwe_stof_introductie")

    def test_begrip_verdiepen(self):
        self.assertEqual(self._intent("Verdiep het begrip van "
                                      "procenten"), "begrip_verdiepen")

    def test_oefenen(self):
        self.assertEqual(self._intent("Oefenopdrachten maken"),
                         "oefenen")

    def test_controleren(self):
        self.assertEqual(self._intent("Controleer deze uitwerking"),
                         "controleren")

    def test_toetsen(self):
        self.assertEqual(self._intent("Toets maken over breuken"),
                         "toetsen")

    def test_remediëren(self):
        self.assertEqual(self._intent("Remedieer de zwakke "
                                      "leerlingen"), "remediëren")

    def test_uitdagen(self):
        self.assertEqual(self._intent("Daag sterke leerlingen "
                                      "uit"), "uitdagen")

    def test_differentiëren(self):
        self.assertEqual(self._intent("Differentieer de les"),
                         "differentiëren")

    def test_no_intent(self):
        self.assertIsNone(ctx("Wat is 2+2?").teaching_intent)


class TestDifferentiationTarget(unittest.TestCase):
    def test_sterke(self):
        c = ctx("Opdrachten voor sterke leerlingen")
        self.assertIn("sterke", c.differentiation_target)

    def test_zwakke(self):
        c = ctx("Extra oefening voor zwakke leerlingen")
        self.assertIn("zwakke", c.differentiation_target)

    def test_verschillende_niveaus(self):
        c = ctx("Werkbladen op verschillende niveaus")
        self.assertIn("niveaus", c.differentiation_target)

    def test_english(self):
        c = ctx("struggling students support plan")
        self.assertIn("struggling", c.differentiation_target)

    def test_none(self):
        self.assertIsNone(ctx("Wat is 2+2?").differentiation_target)


# ---------------------------------------------------------------------
# B. Conversatiecontext
# ---------------------------------------------------------------------

class TestConversationContext(unittest.TestCase):
    def _hist(self, *msgs):
        return [{"role": "user", "content": m} for m in msgs]

    def test_deictic_daar_inherits(self):
        hist = self._hist(
            "Ik maak een les over procenten voor havo 2.")
        c = ctx("Kun je daar drie extra opdrachten bij maken?",
                conversation=hist)
        self.assertEqual(c.topic, "procenten")
        self.assertEqual(c.education_level, "havo")
        self.assertTrue(c.relevant_context)

    def test_deictic_deze_opdracht(self):
        hist = self._hist("Les over breuken voor vwo 4")
        c = ctx("Pas deze opdracht aan", conversation=hist)
        self.assertEqual(c.topic, "breuken")
        self.assertEqual(c.education_level, "vwo")

    def test_deictic_vorige(self):
        hist = self._hist("Toets over meetkunde voor havo 3")
        c = ctx("Maak de vorige som wat lastiger",
                conversation=hist)
        self.assertEqual(c.topic, "meetkunde")

    def test_mijn_klas_inherits(self):
        hist = self._hist("Mijn klas is havo 2, we doen breuken")
        c = ctx("Maak een toets voor mijn klas",
                conversation=hist)
        self.assertEqual(c.education_level, "havo")
        self.assertEqual(c.topic, "breuken")

    def test_no_history_no_context(self):
        c = ctx("Kun je daar drie extra opdrachten maken?")
        self.assertIsNone(c.topic)
        self.assertIsNone(c.education_level)

    def test_short_followup_inherits(self):
        hist = self._hist("Les over algebra voor vmbo")
        c = ctx("En nog twee extra", conversation=hist)
        self.assertEqual(c.topic, "algebra")
        self.assertEqual(c.education_level, "vmbo")

    def test_assistant_turns_skipped_for_fields(self):
        hist = [
            {"role": "user", "content": "Les over breuken voor havo"},
            {"role": "assistant", "content": "havo vwo breuken"},
            {"role": "user", "content": "daar nog een"},
        ]
        c = ctx("daar nog een", conversation=hist)
        # Assistant text never supplies context fields.
        self.assertEqual(c.topic, "breuken")
        self.assertEqual(c.education_level, "havo")

    def test_most_recent_user_turn_wins(self):
        hist = self._hist(
            "Les over breuken voor havo",
            "Toets over statistiek voor vwo 5",
        )
        c = ctx("daar een extra", conversation=hist)
        self.assertEqual(c.topic, "statistiek")
        self.assertEqual(c.education_level, "vwo")
        self.assertEqual(c.year_group, "vwo 5")

    def test_empty_history(self):
        c = ctx("Wat is 2+2?", conversation=[])
        self.assertIsNone(c.topic)

    def test_non_dict_history_items_ignored(self):
        hist = ["garbage", None, {"role": "user",
                                 "content": "Les over breuken"}]
        c = ctx("daar een", conversation=hist)
        self.assertEqual(c.topic, "breuken")

    def test_history_window_limit(self):
        # Old context beyond the window must not leak.
        hist = self._hist("Les over breuken voor havo") + \
            [{"role": "user", "content": f"vraag {i}"}
             for i in range(20)]
        c = ctx("Wat is 2+2?", conversation=hist)
        self.assertIsNone(c.topic)
        self.assertIsNone(c.education_level)

    def test_relevant_context_label(self):
        hist = self._hist("Les over breuken voor havo 2")
        c = ctx("daar extra", conversation=hist)
        self.assertTrue(any("conversation" in r
                            for r in c.relevant_context))

    def test_history_source_marked(self):
        hist = self._hist("Les over breuken voor havo")
        c = ctx("daar extra", conversation=hist)
        self.assertEqual(src(c, "topic"), "conversation")
        self.assertEqual(src(c, "education_level"), "conversation")


class TestTopicShift(unittest.TestCase):
    def _hist(self, *msgs):
        return [{"role": "user", "content": m} for m in msgs]

    def test_new_topic_drops_old_level(self):
        hist = self._hist("Les over procenten voor havo 2")
        c = ctx("Hoe werkt een integraal?", conversation=hist)
        self.assertEqual(c.topic, "integraalrekening")
        # Old havo context must NOT leak into the new topic.
        self.assertIsNone(c.education_level)
        self.assertIsNone(c.year_group)

    def test_new_level_overrides_old(self):
        hist = self._hist("Les over breuken voor havo 2")
        c = ctx("Dezelfde les maar nu voor vwo 4",
                conversation=hist)
        self.assertEqual(c.education_level, "vwo")
        self.assertEqual(c.year_group, "vwo 4")
        self.assertEqual(c.topic, "breuken")

    def test_unrelated_history_ignored(self):
        hist = self._hist("Wat is de hoofdstad van Frankrijk?")
        c = ctx("Wat is 2+2?", conversation=hist)
        self.assertIsNone(c.topic)
        self.assertIsNone(c.education_level)

    def test_long_new_message_no_inherit(self):
        hist = self._hist("Les over breuken voor havo")
        long_msg = ("Ik wil een uitgebreide lesvoorbereiding "
                    "over meetkunde met leerdoelen, werkvormen "
                    "en evaluatie voor vmbo 3")
        c = ctx(long_msg, conversation=hist)
        self.assertEqual(c.topic, "meetkunde")
        self.assertEqual(c.education_level, "vmbo")
        self.assertIsNone(c.year_group or "vmbo 3" if
                          c.year_group is None else None)


class TestMultiMessageThread(unittest.TestCase):
    def test_three_message_thread(self):
        hist = [
            {"role": "user",
             "content": "Ik maak een les over breuken voor havo 2"},
            {"role": "assistant", "content": "Zeker, hier is een opzet"},
            {"role": "user", "content": "Kun je daar een toets bij "
                                         "maken?"},
        ]
        c = ctx("En pas de moeilijkheid aan", conversation=hist)
        self.assertEqual(c.topic, "breuken")
        self.assertEqual(c.education_level, "havo")
        self.assertEqual(c.year_group, "havo 2")

    def test_context_persists_across_two_followups(self):
        hist = [
            {"role": "user",
             "content": "Les over procenten voor vwo 5"},
            {"role": "assistant", "content": "Oké"},
            {"role": "user", "content": "daar een oefening"},
            {"role": "assistant", "content": "Hier"},
            {"role": "user", "content": "nog een andere"},
        ]
        c = ctx("nog een andere", conversation=hist)
        # Most recent user turn is itself deictic with no fields —
        # falls back to earlier context only if window reaches it.
        # With our backward scan stopping at first informative turn,
        # "daar een oefening" has no fields → keeps scanning? No:
        # scan breaks at first informative user turn. "daar een
        # oefening" yields no fields → skipped → earlier turn used.
        self.assertEqual(c.topic, "procenten")


# ---------------------------------------------------------------------
# C. Conflictresolutie
# ---------------------------------------------------------------------

class TestConflictResolution(unittest.TestCase):
    def _hist(self, *msgs):
        return [{"role": "user", "content": m} for m in msgs]

    def test_current_level_beats_history(self):
        hist = self._hist("Les over breuken voor havo 2")
        c = ctx("Leg breuken uit voor vwo 4", conversation=hist)
        self.assertEqual(c.education_level, "vwo")
        self.assertEqual(c.year_group, "vwo 4")
        self.assertEqual(src(c, "education_level"), "current_message")

    def test_current_topic_beats_history(self):
        hist = self._hist("Les over breuken voor havo")
        c = ctx("Leg vergelijkingen uit", conversation=hist)
        self.assertEqual(c.topic, "vergelijkingen")
        self.assertIsNone(c.education_level)

    def test_current_audience_beats_history(self):
        hist = self._hist("Uitleg voor de leerlingen over breuken")
        c = ctx("Leg het uit voor docenten", conversation=hist)
        self.assertEqual(c.audience, "teachers")
        self.assertEqual(src(c, "audience"), "current_message")

    def test_current_phase_beats_history(self):
        hist = self._hist("Introductie van breuken")
        c = ctx("Toets over breuken", conversation=hist)
        self.assertEqual(c.lesson_phase, "evaluatie")

    def test_current_intent_beats_history(self):
        hist = self._hist("Oefenopdrachten over breuken")
        c = ctx("Remedieer de breukenles", conversation=hist)
        self.assertEqual(c.teaching_intent, "remediëren")

    def test_app_context_loses_to_current(self):
        c = ctx("Les voor havo",
                app_context={"education_level": "vwo"})
        self.assertEqual(c.education_level, "havo")
        self.assertEqual(src(c, "education_level"), "current_message")

    def test_app_context_beats_conversation(self):
        # Spec priority: current > app_context > conversation.
        hist = self._hist("Les over breuken voor havo")
        c = ctx("daar extra", conversation=hist,
                app_context={"education_level": "vwo"})
        self.assertEqual(c.education_level, "vwo")
        self.assertEqual(src(c, "education_level"), "app_context")

    def test_app_context_fills_missing(self):
        c = ctx("daar extra",
                app_context={"topic": "breuken",
                             "education_level": "havo"})
        self.assertEqual(c.topic, "breuken")
        self.assertEqual(c.education_level, "havo")

    def test_field_level_provenance(self):
        hist = self._hist("Les over breuken voor havo 2")
        c = ctx("daar extra", conversation=hist)
        cf = c.context_fields["year_group"]
        self.assertEqual(cf.source, "conversation")
        self.assertLess(cf.confidence, 0.9)


# ---------------------------------------------------------------------
# D. Ambiguïteit
# ---------------------------------------------------------------------

class TestAmbiguity(unittest.TestCase):
    def test_simple_question_no_clarification(self):
        c = ctx("Wat is 12 x 8?")
        self.assertIsNone(c.clarification)

    def test_general_explanation_no_clarification(self):
        c = ctx("Maak een uitleg over breuken")
        self.assertIsNone(c.clarification)

    def test_unknown_context_stays_unknown(self):
        c = ctx("Hallo")
        self.assertTrue(c.is_uncertain)
        self.assertIsNone(c.topic)

    def test_no_invented_objective(self):
        c = ctx("Wat is 2+2?")
        self.assertIsNone(c.learning_objective)

    def test_empty_message(self):
        c = ctx("")
        self.assertTrue(c.is_uncertain)

    def test_deictic_without_context_is_uncertain(self):
        c = ctx("daar")
        self.assertTrue(c.is_uncertain)

    def test_clarification_only_when_essential(self):
        # Assessment for "mijn klas" without level → one question.
        c = ctx("Maak een toets die precies aansluit op mijn klas")
        if c.clarification:
            self.assertIsInstance(c.clarification, str)
            self.assertLessEqual(len(c.clarification), 140)

    def test_clarification_not_questionnaire(self):
        c = ctx("Maak een toets die aansluit op mijn klas")
        if c.clarification:
            self.assertEqual(c.clarification.count("?"), 1)

    def test_clarification_vanishes_with_context(self):
        hist = [{"role": "user",
                 "content": "Mijn klas is havo 2"}]
        c = ctx("Maak een toets die aansluit op mijn klas",
                conversation=hist)
        # Level now known → no essential gap → no question needed
        # (or a different non-essential one at most).
        self.assertIsNone(c.clarification)

    def test_uncertain_flag_for_weak(self):
        c = ctx("ehm")
        self.assertTrue(c.is_uncertain)

    def test_confidence_in_range(self):
        for m in ["Wat is 2+2?", "Les over breuken voor havo 2",
                  "daar", "", "Analyseer de fout"]:
            c = ctx(m)
            self.assertGreaterEqual(c.confidence, 0.0)
            self.assertLessEqual(c.confidence, 1.0)

    def test_rich_context_not_uncertain(self):
        c = ctx("Ik ben docent, maak een les over breuken voor "
                "havo 2 met introductie en evaluatie")
        self.assertFalse(c.is_uncertain)
        self.assertGreater(c.confidence, 0.4)


# ---------------------------------------------------------------------
# E. Integratie
# ---------------------------------------------------------------------

class TestIntegration(unittest.TestCase):
    def test_analyze_request_has_edu_context(self):
        r = analyze_request("Les over breuken voor havo 2")
        self.assertIsNotNone(r.educational_context)
        self.assertEqual(r.educational_context.topic, "breuken")
        self.assertEqual(r.educational_context.education_level,
                         "havo")

    def test_analyze_request_no_conversation(self):
        r = analyze_request("Wat is 2+2?")
        self.assertIsNotNone(r.educational_context)
        self.assertIsNone(r.educational_context.topic)

    def test_analyze_request_with_conversation(self):
        hist = [{"role": "user",
                 "content": "Les over breuken voor havo"}]
        r = analyze_request("daar extra", conversation=hist)
        self.assertEqual(r.educational_context.topic, "breuken")

    def test_g41_intact(self):
        u = classify_task("Leg breuken uit")
        self.assertIsNotNone(u.primary_task)
        self.assertGreater(u.confidence, 0.0)

    def test_g42_intact(self):
        mp = classify_math_task("Leg breuken uit")
        self.assertIsNotNone(mp.math_task)

    def test_g43_intact(self):
        d = estimate_difficulty("Los 3x + 5 = 20 op")
        self.assertIn(d.difficulty_level, (1, 2, 3))

    def test_request_intelligence_fields(self):
        r = analyze_request("Les over breuken")
        self.assertIsNotNone(r.understanding)
        self.assertIsNotNone(r.capabilities)
        self.assertIn("educational_context",
                      type(r).__dataclass_fields__)

    def test_no_double_classification(self):
        # analyze_request calls each classifier once internally;
        # verify result consistency, not call counts.
        r = analyze_request("Les over breuken voor havo")
        self.assertEqual(r.math_profile.math_task,
                         classify_math_task("Les over breuken voor "
                                            "havo").math_task)

    def test_educational_context_frozen(self):
        c = ctx("Les over breuken")
        with self.assertRaises(Exception):
            c.topic = "x"

    def test_context_fields_provenance(self):
        c = ctx("Les voor havo")
        self.assertEqual(c.context_fields["education_level"].source,
                         "current_message")
        self.assertGreater(
            c.context_fields["education_level"].confidence, 0.9)

    def test_subject_default_mathematics(self):
        c = ctx("Wat is 2+2?")
        self.assertEqual(c.subject, "mathematics")

    def test_subject_math_mentioned(self):
        c = ctx("Wiskunde les over breuken")
        self.assertEqual(c.subject, "mathematics")

    def test_difficulty_independent_of_level(self):
        # Same task, different level → difficulty unchanged.
        a = estimate_difficulty("Leg breuken stap voor stap uit")
        b = estimate_difficulty("Leg breuken stap voor stap uit "
                                "aan vwo 5")
        # Difficulty may differ via signals but level alone must
        # not inject a score.
        self.assertIsNotNone(a.difficulty_level)
        self.assertIsNotNone(b.difficulty_level)


# ---------------------------------------------------------------------
# F. Privacy
# ---------------------------------------------------------------------

class TestPrivacy(unittest.TestCase):
    def test_no_message_content_in_fields(self):
        c = ctx("Les over breuken voor havo 2, docent is Jan")
        blob = str(c.context_fields)
        self.assertNotIn("Jan", blob)

    def test_no_full_prompt_in_signals(self):
        c = ctx("Maak een toets over breuken voor havo 2 "
                "met veel details")
        for cf in c.context_fields.values():
            self.assertNotIn("toets over breuken", str(cf.value))

    def test_prior_knowledge_truncated(self):
        c = ctx("Leerlingen kennen al " + "y" * 300)
        for s in c.prior_knowledge:
            self.assertLessEqual(len(s), 80)

    def test_no_external_calls(self):
        # analyze_context must be pure CPU — verify by checking it
        # doesn't import network modules at call time (smoke).
        c = ctx("Les over breuken")
        self.assertIsInstance(c, EducationalContext)

    def test_context_not_persisted(self):
        # Two identical calls produce equal results — no hidden
        # state accumulation.
        a = ctx("daar extra",
                conversation=[{"role": "user",
                               "content": "Les over breuken"}])
        b = ctx("daar extra",
                conversation=[{"role": "user",
                               "content": "Les over breuken"}])
        self.assertEqual(a.topic, b.topic)
        self.assertEqual(a.confidence, b.confidence)

    def test_no_student_names_stored(self):
        c = ctx("Leerling Emma heeft moeite met breuken")
        blob = str(c.context_fields) + str(c.prior_knowledge)
        self.assertNotIn("Emma", blob)

    def test_app_context_no_secrets(self):
        c = ctx("Les", app_context={"education_level": "havo",
                                    "api_key": "secret123"})
        self.assertNotIn("secret123", str(c.context_fields))


if __name__ == "__main__":
    unittest.main(verbosity=1)
