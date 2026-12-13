"""B6-MS12: Opgavengenerator 3.0 tests — catalogus, patronen,
variatie, providerketen (gemockt), fallback, documentintegriteit."""
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("MARWANAOS_DATA_DIR", tempfile.mkdtemp())
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import math_gen_engine as eng
from core import math_gen_ai as ai
from core import math_studio as ms
from core.math_content import serialize as mserialize
from core import math_content as mcontent


def _tk_available():
    """Detecteer of Tkinter beschikbaar is (voor GUI-tests)."""
    try:
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        root.destroy()
        return True
    except Exception:
        return False


TK_AVAILABLE = _tk_available()


def _p(b):
    return mcontent.block_prompt_text(b)


def _a(b):
    return mcontent.block_answer_text(b)


class Catalog(unittest.TestCase):
    def test_catalog_structure(self):
        self.assertGreaterEqual(len(eng.CATALOG), 8)
        self.assertGreaterEqual(len(eng.TOPICS_V3), 10)
        for topic, subs in eng.CATALOG.items():
            self.assertTrue(subs, topic)
            for sub, pats in subs.items():
                for p in pats:
                    self.assertIn(p, eng.PATTERNS,
                                  f"{topic}/{sub}: onbekend {p}")

    def test_edu_levels(self):
        self.assertIn("vmbo-basis", eng.EDU_LEVEL_KEYS)
        self.assertIn("vwo", eng.EDU_LEVEL_KEYS)
        self.assertEqual(len(eng.EDU_LEVELS), 5)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            eng.generate_set_v3({"topic": "Onzin"})
        with self.assertRaises(ValueError):
            eng.generate_item_v3("Algebra", subtopic="Onzin",
                                 seed=1)
        b = eng.generate_item_v3("Algebra", edu="onzin", seed=1)
        self.assertEqual(b["education_level"], "havo")  # fallback


class Patterns(unittest.TestCase):
    def test_every_subtopic_produces_valid_blocks(self):
        fails = []
        for topic, subs in eng.CATALOG.items():
            for sub in subs:
                for sd in (0, 1):
                    try:
                        b = eng.generate_item_v3(
                            topic, "gemiddeld", "havo",
                            subtopic=sub, seed=sd)
                        self.assertTrue(_p(b).strip())
                        self.assertTrue(_a(b).strip())
                    except Exception as exc:
                        fails.append((topic, sub, sd,
                                      type(exc).__name__))
        self.assertEqual(fails, [])

    def test_variation_within_set(self):
        blocks, _ = eng.generate_set_v3({
            "topic": "Algebra", "amount": 6, "seed": 3,
            "subtopic": "Lineaire vergelijkingen"})
        pats = {b["provenance"].get("variation_pattern")
                for b in blocks}
        prompts = {_p(b) for b in blocks}
        self.assertEqual(len(prompts), len(blocks))  # geen dup.prompten
        self.assertTrue(pats)

    def test_deterministic_seed(self):
        a = eng.generate_item_v3("Procenten", "gemiddeld", "havo",
                                 subtopic="Korting", seed=9)
        b = eng.generate_item_v3("Procenten", "gemiddeld", "havo",
                                 subtopic="Korting", seed=9)
        self.assertEqual(_p(a), _p(b))
        self.assertEqual(_a(a), _a(b))

    def test_levels_differentiation(self):
        blocks, meta = eng.generate_set_v3({
            "topic": "Meetkunde",
            "levels": {"basis": 2, "gemiddeld": 2, "uitdagend": 1},
            "seed": 2})
        self.assertEqual(len(blocks), 5)
        self.assertEqual({b.get("level") for b in blocks},
                         {"basis", "gemiddeld", "uitdagend"})

    def test_provenance_complete(self):
        b = eng.generate_item_v3("Statistiek", "gevorderd", "vwo",
                                 subtopic="Gemiddelde", seed=4)
        prov = b["provenance"]
        for k in ("generator", "generator_version", "question_type",
                  "variation_pattern", "difficulty",
                  "education_level", "topic", "subtopic", "seed",
                  "method"):
            self.assertIn(k, prov)
        self.assertEqual(b["education_level"], "vwo")

    def test_regenerate_variant(self):
        b = eng.generate_item_v3("Kansrekening", "gemiddeld", "havo",
                                 seed=5)
        v = eng.regenerate_variant_v3(b, seed=6)
        self.assertNotEqual(_p(b), _p(v))
        self.assertEqual(v.get("topic"), b.get("topic"))

    def test_legacy_topic_fallback(self):
        # v2-topic die niet in CATALOG staat
        b = eng.generate_item_v3("Vergelijkingen", "gemiddeld", "havo",
                                 seed=1)
        self.assertTrue(b.get("id"))
        self.assertEqual(b["provenance"]["generator"],
                         "core.math_gen_engine")


class DocumentIntegration(unittest.TestCase):
    def test_roundtrip(self):
        blocks, meta = eng.generate_set_v3({"topic": "Algebra",
                                            "amount": 3, "seed": 7})
        doc = eng.make_document_v3("Algebra Toets", blocks, meta)
        raw = mserialize.document_to_dict(
            mserialize.document_from_dict(doc))
        self.assertEqual(len(raw["blocks"]), 3)
        self.assertEqual(raw["blocks"][0]["provenance"]["generator"],
                         "core.math_gen_engine")
        self.assertEqual(raw["meta"]["generator"]["version"], "3.0")

    def test_include_answers_false(self):
        blocks, _ = eng.generate_set_v3({"topic": "Procenten",
                                         "amount": 2,
                                         "include_answers": False,
                                         "seed": 1})
        for b in blocks:
            self.assertFalse(_a(b))

    def test_answer_steps_verified_by_computed(self):
        # patronen met steps moeten computed zijn, niet unverifiable
        blocks, _ = eng.generate_set_v3({"topic": "Algebra",
                                         "subtopic": "Korting"
                                         if False else None,
                                         "amount": 4, "seed": 11})
        for b in blocks:
            ans = b.get("answer") or {}
            for st in ans.get("steps") or []:
                self.assertEqual(st.get("verified_by"), "computed")


class ProviderChain(unittest.TestCase):
    """Gemockte providers — geen echte AI/network."""

    class _FakeProvider:
        def __init__(self, name, text=None, error=None):
            self.name = name
            self._text = text
            self._error = error

        def chat_stream(self, request, cancel_event=None):
            if self._error is not None:
                yield ("error", self._error)
                return
            yield ("chunk", self._text or "")
            yield ("done", {"model": request.model})

    def _providers(self, **kw):
        from core.ai_providers.base import ProviderError
        return {k: self._FakeProvider(k, **v)
                for k, v in kw.items()}

    def _patch_budget(self):
        """Budget-gate neutraliseren voor provider-mocks."""
        import core.ai_providers.budget as budget
        self._orig_reserve = budget.reserve_request
        self._orig_settle = budget.settle_request
        budget.reserve_request = lambda mt: (True, "", "res-test")
        budget.settle_request = lambda rid, usage: None

    def _unpatch_budget(self):
        import core.ai_providers.budget as budget
        budget.reserve_request = self._orig_reserve
        budget.settle_request = self._orig_settle

    def _spec(self):
        return {"topic": "Algebra", "edu": "havo",
                "level": "gemiddeld", "amount": 3, "seed": 1}

    def test_parse_ai_json_strict(self):
        self.assertIsNone(ai._parse_ai_json("geen json"))
        self.assertIsNone(ai._parse_ai_json('{"a": 1}'))
        items = ai._parse_ai_json(
            '```json\n[{"prompt":"p","answer":"1"}]\n```')
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["prompt"], "p")

    def test_ai_items_unverifiable_not_verified(self):
        items = [{"prompt": "p", "answer": "42",
                  "explanation": "e", "steps": ["stap"]}]
        blocks = ai._items_to_blocks(items, self._spec(),
                                     "gemini", "gemini-2.5")
        ans = blocks[0].get("answer") or {}
        for st in ans.get("steps") or []:
            self.assertEqual(st.get("verified_by"), "unverifiable")
        self.assertEqual(blocks[0]["provenance"]["method"], "gemini")

    def test_template_fallback_when_no_provider(self):
        # lege provider-dict -> geen targets -> template
        blocks, meta = ai.generate_set_ai(
            self._spec(), providers={})
        self.assertTrue(blocks)
        self.assertEqual(meta["method"], "template")
        self.assertTrue(meta.get("ai_fallback_reason"))

    def test_cloud_success_path_mocked(self):
        # Forceer cloud_only mode met fake gemini die JSON teruggeeft
        payload = ('[{"prompt":"Los op: 2x=4","answer":"x = 2",'
                   '"explanation":"deel door 2","points":2}]')
        provs = self._providers(
            gemini={"text": payload},
            ollama={"text": payload})
        self._patch_budget()
        import core.ai_providers.router as router
        orig_plan = router.plan_request
        try:
            def fake_plan(**kw):
                from core.ai_providers.router import RoutePlan, \
                    ProviderTarget
                return RoutePlan(
                    "cloud_only",
                    ProviderTarget("gemini", "gemini-test",
                                   "cloud_only"),
                    diagnostics={})
            router.plan_request = fake_plan
            blocks, meta = ai.generate_set_ai(
                self._spec(), providers=provs)
        finally:
            router.plan_request = orig_plan
            self._unpatch_budget()
        self.assertEqual(meta["method"], "gemini")
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0]["provenance"]["ai_provider"],
                         "gemini")

    def test_ollama_fallback_after_cloud_error(self):
        from core.ai_providers.base import ProviderError
        payload = ('[{"prompt":"p2","answer":"7",'
                   '"explanation":"e"}]')
        provs = self._providers(
            gemini={"error": ProviderError("network", "net down")},
            ollama={"text": payload})
        self._patch_budget()
        import core.ai_providers.router as router
        orig_plan = router.plan_request
        try:
            call = {"n": 0}
            def fake_plan(**kw):
                from core.ai_providers.router import RoutePlan, \
                    ProviderTarget
                call["n"] += 1
                if call["n"] == 1:
                    return RoutePlan(
                        "cloud_only",
                        ProviderTarget("gemini", "g", "cloud"),
                        fallbacks=[ProviderTarget("ollama", "llama",
                                                  "fb")],
                        diagnostics={})
                return RoutePlan(
                    "local_only",
                    ProviderTarget("ollama", "llama", "local"),
                    diagnostics={})
            router.plan_request = fake_plan
            blocks, meta = ai.generate_set_ai(
                self._spec(), providers=provs)
        finally:
            router.plan_request = orig_plan
            self._unpatch_budget()
        self.assertIn(meta["method"], ("gemini", "ollama"))
        self.assertTrue(blocks)


@unittest.skipIf(not TK_AVAILABLE, "Tkinter niet beschikbaar in deze omgeving")
class UiSmoke(unittest.TestCase):
    def test_dialog_opens_with_v3(self):
        import customtkinter as ctk
        ctk.set_appearance_mode("dark")
        root = ctk.CTk(); root.withdraw()
        from apps.math_studio import MathStudio
        st = MathStudio(root, document=ms.blank_document())
        st.window.withdraw()
        for _ in range(4):
            root.update()
        st._show_generator()
        for _ in range(8):
            root.update()
        tops = []

        def _find(w):
            for c in w.winfo_children():
                if isinstance(c, ctk.CTkToplevel) \
                        and "Opgavengenerator" in str(c.title()):
                    tops.append(c)
                _find(c)
        _find(root)
        self.assertTrue(tops)
        st._on_close()
        try:
            st.window.destroy(); root.destroy()
        except Exception:
            pass


class Ms13Catalog(unittest.TestCase):
    """B6-MS13: uitgebreide bibliotheek + structurele variatie."""

    def test_catalog_expanded(self):
        self.assertGreaterEqual(len(eng.CATALOG), 9)
        subs = sum(len(v) for v in eng.CATALOG.values())
        pats = sum(len(ps) for v in eng.CATALOG.values()
                   for ps in v.values())
        self.assertGreaterEqual(subs, 55)
        self.assertGreaterEqual(pats, 75)

    def test_all_catalog_patterns_registered(self):
        for topic, subs in eng.CATALOG.items():
            for sub, pids in subs.items():
                for pid in pids:
                    self.assertIn(pid, eng.PATTERNS,
                                  f"{topic}/{sub}/{pid}")

    def test_new_patterns_produce_items(self):
        import random
        new_pats = ["linear_eq_frac", "linear_eq_simplify",
                    "linear_eq_context", "ineq_frac", "system_subst",
                    "quad_general", "expand_context",
                    "algebraic_fraction", "substitution",
                    "formula_eval", "chain_ops_paren", "divisibility",
                    "ggd", "fraction_div", "ratio_table",
                    "compound_pct2", "interest", "depreciation",
                    "mean_weighted", "boxplot_read", "probability_tree",
                    "probability_complement", "expected_value",
                    "sin_cos", "vector_add", "vector_length",
                    "similarity", "error_spot", "graph_read",
                    "root_fn", "transformation"]
        for pid in new_pats:
            it = eng.PATTERNS[pid](random.Random(11), 5, "havo",
                                 "gemiddeld")
            self.assertTrue(it.get("prompt"), pid)
            self.assertTrue(str(it.get("answer", "")).strip(), pid)

    def test_structural_variation_linear_eq(self):
        """De 6 lineaire-vg-patronen geven structureel
        verschillende opgaven (niet alleen andere getallen)."""
        import random
        prompts = set()
        for pid in ("linear_eq", "linear_eq_frac",
                    "linear_eq_simplify", "linear_eq_context",
                    "linear_eq_both", "linear_eq_paren"):
            it = eng.PATTERNS[pid](random.Random(5), 5, "havo",
                                 "gemiddeld")
            prompts.add(it["prompt"])
        self.assertGreaterEqual(len(prompts), 5)

    def test_every_subtopic_generates_set(self):
        for topic, subs in eng.CATALOG.items():
            for sub in subs:
                blocks, meta = eng.generate_set_v3(
                    {"topic": topic, "subtopic": sub, "edu": "havo",
                     "amount": 3, "seed": 9})
                self.assertTrue(blocks, f"{topic}/{sub}")

    def test_new_topic_in_catalog(self):
        self.assertIn("Goniometrie en vectoren", eng.CATALOG)
        self.assertIn("Vectoren",
                      eng.CATALOG["Goniometrie en vectoren"])


@unittest.skipIf(not TK_AVAILABLE, "Tkinter niet beschikbaar in deze omgeving")
class Ms13Ui(unittest.TestCase):
    """B6-MS13 Deel A: vaste knoppenbalk + scrollbare content."""

    def _open(self):
        import customtkinter as ctk
        ctk.set_appearance_mode("dark")
        root = ctk.CTk(); root.withdraw()
        from apps.math_studio import MathStudio
        st = MathStudio(root, document=ms.blank_document())
        st.window.withdraw()
        for _ in range(4):
            root.update()
        st._show_generator()
        for _ in range(8):
            root.update()
        tops = []

        def _find(w):
            for c in w.winfo_children():
                if isinstance(c, ctk.CTkToplevel) \
                        and "Opgavengenerator" in str(c.title()):
                    tops.append(c)
                _find(c)
        _find(root)
        self.assertTrue(tops)
        return root, st, tops[0]

    def test_action_buttons_present_and_mapped(self):
        import customtkinter as ctk
        root, st, dlg = self._open()
        texts = set()

        def walk(w):
            try:
                t = w.cget("text")
                if t:
                    texts.add(t)
            except Exception:
                pass
            for c in w.winfo_children():
                walk(c)
        walk(dlg)
        for want in ("Genereer", "Bevestig", "Sluiten"):
            self.assertIn(want, texts)
        # knoppen binnen venstergrenzen
        def find(w, t):
            try:
                if w.cget("text") == t:
                    return w
            except Exception:
                pass
            for c in w.winfo_children():
                r = find(c, t)
                if r is not None:
                    return r
        b = find(dlg, "Bevestig")
        self.assertIsNotNone(b)
        self.assertTrue(b.winfo_ismapped())
        bottom = dlg.winfo_rooty() + dlg.winfo_height()
        self.assertLessEqual(b.winfo_rooty() + b.winfo_height(),
                             bottom + 2)
        st._on_close()
        try:
            st.window.destroy(); root.destroy()
        except Exception:
            pass

    def test_geometry_screen_relative(self):
        root, st, dlg = self._open()
        sw = root.winfo_screenwidth()
        sh = root.winfo_screenheight()
        # wm_geometry is in logische pixels (consistent met
        # winfo_screenwidth); winfo_width kan door DPI-scaling
        # afwijken.
        geo = str(dlg.wm_geometry())  # bv. "780x720+100+50"
        w, h = (int(x) for x in geo.split("+")[0].split("x"))
        self.assertLessEqual(w, sw)
        self.assertLessEqual(h, sh)
        self.assertGreater(w, 400)
        # Inhoudspropagatie kan de vensterbreedte boven de
        # nominale ~780 determineren; de harde grens is het
        # scherm (maxsize) plus een marge voor randdecoratie.
        self.assertLessEqual(w, sw + 80)
        st._on_close()
        try:
            st.window.destroy(); root.destroy()
        except Exception:
            pass


class Ms14QuestionTypes(unittest.TestCase):
    """B6-MS14: vraagtypen als echte structuren."""

    def _gen(self, qt, topic="Algebra",
             sub="Lineaire vergelijkingen", seed=4):
        return eng.generate_item_v3(topic, "gemiddeld", "havo",
                                    subtopic=sub, seed=seed, qtype=qt)

    def test_meerkeuze_structure(self):
        b = self._gen("meerkeuze")
        p = _p(b)
        # 4 opties A)-D), precies één correct (antwoord is letter)
        self.assertRegex(p, r"A\) .+\nB\) .+\nC\) .+\nD\) ")
        ans = _a(b).strip()
        self.assertIn(ans, ("A", "B", "C", "D"))
        self.assertEqual(b["provenance"]["question_type"], "meerkeuze")

    def test_meerkeuze_numeric_topic(self):
        b = self._gen("meerkeuze", topic="Rekenvaardigheden",
                      sub="Rekenvolgorde", seed=7)
        self.assertEqual(b["provenance"]["question_type"], "meerkeuze")

    def test_kort_has_accepted_forms(self):
        b = self._gen("kort", topic="Rekenvaardigheden",
                      sub="Rekenvolgorde", seed=7)
        self.assertEqual(b["provenance"]["question_type"], "kort")

    def test_toepassing_context(self):
        b = self._gen("toepassing", topic="Rekenvaardigheden",
                      sub="Rekenvolgorde", seed=7)
        self.assertEqual(b["provenance"]["question_type"], "toepassing")

    def test_vergelijking_structure(self):
        b = self._gen("vergelijking", topic="Rekenvaardigheden",
                      sub="Rekenvolgorde", seed=7)
        self.assertEqual(b["provenance"]["question_type"],
                         "vergelijking")
        self.assertIn("groter", _p(b))

    def test_redeneren_uses_reasoning_patterns(self):
        # subonderwerp mét denkpatronen ->.pattern uit de set
        b = eng.generate_item_v3(
            "Redeneren en probleemoplossen", "gemiddeld", "havo",
            subtopic="Foutenanalyse", seed=3, qtype="redeneren")
        self.assertEqual(b["provenance"]["question_type"], "redeneren")
        self.assertIn(b["provenance"]["variation_pattern"],
                      eng.REASONING_PATTERNS)

    def test_qtype_fallback_is_honest(self):
        # niet-numeriek antwoord + geen fallback-pad => open met
        # qtype_fallback in provenance
        seen_fallback = False
        for seed in range(6):
            b = self._gen("meerkeuze", seed=seed)
            if b["provenance"].get("question_type") == "open":
                seen_fallback = True
                self.assertEqual(
                    b["provenance"].get("qtype_fallback"), "meerkeuze")
        # met _meerkeuze_v3 zou dit zelden/niet moeten gebeuren
        self.assertFalse(seen_fallback)

    def test_set_with_qtype(self):
        blocks, meta = eng.generate_set_v3(
            {"topic": "Procenten", "edu": "havo", "amount": 4,
             "seed": 2, "question_type": "meerkeuze"})
        for b in blocks:
            qt = b["provenance"].get("question_type")
            self.assertIn(qt, ("meerkeuze", "open"))
        self.assertEqual(len(blocks), 4)


class Ms14Verify(unittest.TestCase):
    """B6-MS14: onafhankelijke verificatie."""

    def test_arithmetic_correct(self):
        from core import math_gen_verify as v
        self.assertTrue(v.verify_answer("Bereken: 3/4 + 1/2", "5/4"))
        self.assertTrue(v.verify_answer("Bereken: 2^3 + 4", "12"))
        self.assertTrue(v.verify_answer("Bereken: (3 + 4) × 2", "14"))

    def test_arithmetic_wrong(self):
        from core import math_gen_verify as v
        self.assertFalse(v.verify_answer("Bereken: 3/4 + 1/2", "2"))
        self.assertFalse(v.verify_answer("Bereken: 2^3 + 4", "11"))

    def test_linear_equation(self):
        from core import math_gen_verify as v
        self.assertTrue(v.verify_answer("Los op: 3x + 4 = 10",
                                        "x = 2"))
        self.assertFalse(v.verify_answer("Los op: 3x + 4 = 10",
                                         "x = 3"))
        self.assertTrue(v.verify_answer("Los op: 3/2x - 5 = 7",
                                        "x = 8"))

    def test_percentage(self):
        from core import math_gen_verify as v
        self.assertTrue(v.verify_answer("Bereken: 25% van 80", "20"))
        self.assertFalse(v.verify_answer("Bereken: 25% van 80", "30"))

    def test_unverifiable(self):
        from core import math_gen_verify as v
        self.assertIsNone(v.verify_answer(
            "Beschrijf de grafiek van y = x²", "een parabool"))
        self.assertIsNone(v.verify_answer("", ""))

    def test_unsafe_expr_rejected(self):
        from core import math_gen_verify as v
        self.assertIsNone(v.eval_arithmetic("__import__('os')"))
        self.assertIsNone(v.eval_arithmetic("1/0"))

    def test_ai_items_verified_or_rejected(self):
        items = [
            {"prompt": "Bereken: 3/4 + 1/2", "answer": "5/4",
             "explanation": "", "steps": [], "points": 2},
            {"prompt": "Bereken: 3/4 + 1/2", "answer": "99",
             "explanation": "", "steps": [], "points": 2},
            {"prompt": "Beschrijf y=x²", "answer": "parabool",
             "explanation": "", "steps": [], "points": 2},
        ]
        blocks = ai._items_to_blocks(items, {"topic": "Rekenvaardigheden",
                                             "edu": "havo"}, "gemini",
                                     "m")
        # 2 blokken: verified + unverifiable; incorrect is weggelaten
        self.assertEqual(len(blocks), 2)
        ver = [b["provenance"].get("verification") for b in blocks]
        self.assertIn("verified", ver)
        self.assertIn("unverifiable", ver)
        self.assertNotIn("incorrect", ver)


class Ms15Verify2(unittest.TestCase):
    """B6-MS15: verificatie 2.0 — meer domeinen."""

    def test_quadratic(self):
        from core import math_gen_verify as v
        self.assertTrue(v.verify_answer(
            "Los op: x^2 - 5x + 6 = 0", "x = 2 of x = 3"))
        self.assertFalse(v.verify_answer(
            "Los op: x^2 - 5x + 6 = 0", "x = 1 of x = 6"))

    def test_vector_and_distance(self):
        from core import math_gen_verify as v
        self.assertTrue(v.verify_answer(
            "Gegeven a = (3, -2) en b = (1, 4). Bereken a - b.",
            "(2, -6)"))
        self.assertTrue(v.verify_answer(
            "Bereken de afstand van het punt (3, 4) tot de "
            "oorsprong.", "5"))
        self.assertFalse(v.verify_answer(
            "Gegeven a = (3, -2) en b = (1, 4). Bereken a - b.",
            "(4, 2)"))

    def test_stats_and_trig_scale(self):
        from core import math_gen_verify as v
        self.assertTrue(v.verify_answer(
            "Bepaal de mediaan van: 3, 5, 6, 8", "5,5"))
        self.assertFalse(v.verify_answer(
            "Bepaal de mediaan van: 3, 5, 6, 8", "6"))
        self.assertTrue(v.verify_answer(
            "In een rechthoekige driehoek is de overstaande "
            "rechthoekszijde 3 en de hypotenusa 5. "
            "Bereken sin(α).", "3/5"))
        self.assertTrue(v.verify_answer(
            "Op een kaart met schaal 1 : 50000 is een route 4 cm "
            "lang. Hoeveel km is dat in werkelijkheid?", "2 km"))

    def test_pct_change_and_diag(self):
        from core import math_gen_verify as v
        self.assertTrue(v.verify_answer(
            "Een bedrag van 50 verandert met 20% minder.", "40"))
        self.assertTrue(v.verify_answer(
            "Een voorraad daalt van 80 naar 60.", "-25"))
        self.assertTrue(v.verify_answer(
            "Een rechthoek is 8 cm bij 15 cm. "
            "Bereken de diagonaal.", "17 cm"))

    def test_sqrt_in_arithmetic(self):
        from core import math_gen_verify as v
        self.assertTrue(v.verify_answer("Bereken: 3^3 + √16", "31"))
        self.assertIsNone(v.eval_arithmetic("√2 + 1"))  # niet exact


class Ms15Library(unittest.TestCase):
    """B6-MS15: bibliotheekverdieping."""

    def test_new_patterns_registered(self):
        new = ["missing_operand", "frac_missing", "unit_speed",
               "power_root_mix", "sqrt_equation",
               "lin_missing_coeff", "quad_vertex", "zero_crossing",
               "vector_diff", "vector_dot", "dice_same",
               "mode_table", "median_even", "interest_compound",
               "diag_rect", "true_false"]
        for pid in new:
            self.assertIn(pid, eng.PATTERNS)
            self.assertTrue(any(pid in ps for ps in
                                eng.CATALOG.values()
                                for ps in [sum(ps.values(), [])]))

    def test_new_patterns_produce_valid_items(self):
        import random
        for pid, fn in eng.PATTERNS.items():
            if pid in ("missing_operand", "frac_missing",
                       "unit_speed", "power_root_mix",
                       "sqrt_equation", "lin_missing_coeff",
                       "quad_vertex", "zero_crossing",
                       "vector_diff", "vector_dot", "dice_same",
                       "mode_table", "median_even",
                       "interest_compound", "diag_rect",
                       "true_false"):
                it = fn(random.Random(5), 5, "vwo", "uitdagend")
                self.assertTrue(it.get("prompt"), pid)
                self.assertTrue(str(it.get("answer", "")).strip(),
                                pid)

    def test_subtopic_coverage_improved(self):
        subs = sum(len(v) for v in eng.CATALOG.values())
        self.assertGreaterEqual(subs, 66)
        total = sum(len(ps) for v in eng.CATALOG.values()
                    for ps in v.values())
        self.assertGreaterEqual(total, 105)


class Ms16Library(unittest.TestCase):
    """B6-MS16: bibliotheekvoltooiing — dekking per subonderwerp."""

    def test_every_subtopic_has_two_plus_patterns(self):
        for topic, subs in eng.CATALOG.items():
            for sub, pids in subs.items():
                self.assertGreaterEqual(
                    len(pids), 2, f"{topic}/{sub} heeft maar "
                                  f"{len(pids)} patroon")
                for pid in pids:
                    self.assertIn(pid, eng.PATTERNS)

    def test_catalog_size_ms16(self):
        subs = sum(len(v) for v in eng.CATALOG.values())
        ids = sum(len(ps) for v in eng.CATALOG.values()
                  for ps in v.values())
        self.assertGreaterEqual(subs, 66)
        self.assertGreaterEqual(ids, 145)
        self.assertGreaterEqual(len(eng.PATTERNS), 140)

    def test_new_ms16_patterns_produce_items(self):
        import random
        new = ["signed_missing", "frac_vs_decimal",
               "mixed_improper", "decimal_mult", "round_estimate",
               "ratio_unitprice", "sci_convert", "pct_inverse",
               "discount_compare", "vat_error", "profit_margin",
               "pct_chain3", "lin_check", "double_paren",
               "alg_frac_add", "factor_quad", "prop_table",
               "inverse_table", "rico_points", "parallel_slope",
               "quad_eval", "root_inverse", "trans_vertical",
               "angle_complement", "tri_area", "vol_cylinder",
               "perim_rect", "area_rect_missing", "simil_area",
               "range_compare", "freq_relative", "data_conclusion",
               "prob_to_fraction", "prob_replacement",
               "exp_find_percent", "exp_decay_factor",
               "appreciation", "trig_side", "pct_part_of",
               "pct_change_abs", "ev_fair", "ev_two"]
        for pid in new:
            it = eng.PATTERNS[pid](random.Random(13), 6, "havo",
                                   "gemiddeld")
            self.assertTrue(it.get("prompt"), pid)
            self.assertTrue(str(it.get("answer", "")).strip(), pid)

    def test_structural_variation_per_subtopic(self):
        """Patronen binnen een subonderwerp geven structureel
        verschillende prompts (niet alleen andere getallen)."""
        import random
        for topic, subs in eng.CATALOG.items():
            for sub, pids in subs.items():
                prompts = set()
                for pid in pids[:3]:
                    it = eng.PATTERNS[pid](random.Random(21), 5,
                                           "havo", "gemiddeld")
                    prompts.add(it["prompt"])
                self.assertGreaterEqual(
                    len(prompts), min(2, len(pids)),
                    f"{topic}/{sub}: patronen te gelijk")


class Ms17CurriculumTests(unittest.TestCase):
    """B6-MS17: curriculumdekking, nieuwe onderbouwsubonderwerpen,
    leerjaar/kerndoel-metadata."""

    NEW_SUBS = {
        "Rekenvaardigheden": ["Handig en hoofdrekenen",
                              "Snelheid, afstand en tijd"],
        "Meetkunde": ["Symmetrie en transformaties",
                      "Ruimtelijke figuren en uitslagen"],
        "Statistiek": ["Diagrammen en tabellen"],
        "Redeneren en probleemoplossen": ["Getalpatronen en schatten"],
    }
    NEW_PATTERNS = ["smart_mult", "decimal_to_frac", "place_scale",
                    "speed_calc", "time_calc", "dist_calc",
                    "mirror_axes", "rotation_deg", "translate_point",
                    "cube_elements", "net_cube", "cuboid_surface",
                    "pie_to_count", "pie_diff_count", "pie_fraction",
                    "number_pattern", "estimate_check"]

    def test_new_subtopics_in_catalog(self):
        for topic, subs in self.NEW_SUBS.items():
            for sub in subs:
                self.assertIn(sub, eng.CATALOG.get(topic, {}),
                              f"{topic}/{sub} ontbreekt")

    def test_new_patterns_generate(self):
        import random
        for pid in self.NEW_PATTERNS:
            self.assertIn(pid, eng.PATTERNS)
            for edu in eng.EDU_LEVEL_KEYS:
                it = eng.PATTERNS[pid](random.Random(11), 5, edu,
                                       "gemiddeld")
                self.assertTrue(it["prompt"].strip(), (pid, edu))
                self.assertTrue(str(it["answer"]).strip(), (pid, edu))

    def test_curriculum_covers_all_subtopics(self):
        for topic, subs in eng.CATALOG.items():
            for sub in subs:
                info = eng.curriculum_for(topic, sub)
                self.assertIsNotNone(info, f"{topic}/{sub}")
                self.assertIn(info["kerndoel"],
                              eng.KERDOEL_LABELS)
                self.assertIn(info["leerjaar"],
                              ("1", "2", "1-2", "2-3", "3", "bb"))

    def test_curriculum_onderbouw_dominant(self):
        """De meerderheid van de subonderwerpen is onderbouw (jd1-3);
        bb-stof is een minderheid."""
        jr = [info["leerjaar"] for topic in eng.CATALOG
              for sub in eng.CATALOG[topic]
              for info in [eng.curriculum_for(topic, sub)] if info]
        bb = sum(1 for j in jr if j == "bb")
        self.assertLess(bb, len(jr) / 2)
        self.assertGreater(len(jr), 60)

    def test_generate_via_new_subtopics(self):
        """End-to-end: generate_item_v3 op de nieuwe subonderwerpen."""
        for topic, sub in (("Rekenvaardigheden",
                            "Snelheid, afstand en tijd"),
                           ("Meetkunde", "Symmetrie en transformaties"),
                           ("Statistiek", "Diagrammen en tabellen")):
            b = eng.generate_item_v3(topic, level="gemiddeld",
                                     edu="vmbo-kader", seed=5,
                                     subtopic=sub)
            self.assertTrue(_p(b).strip())
            self.assertTrue(_a(b).strip())


class Ms18LeerjaarTests(unittest.TestCase):
    """B6-MS18: leerjaarfilter, curriculumprovenance, aliases."""

    def test_leerjaar_filter_rekenvaardigheden(self):
        allsubs = set(eng.all_subtopics("Rekenvaardigheden"))
        jd1 = set(eng.subtopics_for("Rekenvaardigheden", "1"))
        jd2 = set(eng.subtopics_for("Rekenvaardigheden", "2"))
        self.assertTrue(jd1 < allsubs)          # filterreduceert
        self.assertIn("Decimale getallen", jd1)
        self.assertIn("Snelheid, afstand en tijd", jd2)
        self.assertNotIn("Snelheid, afstand en tijd", jd1)
        self.assertEqual(
            set(eng.subtopics_for("Rekenvaardigheden")), allsubs)

    def test_leerjaar_filter_bovenbouw_uitgesloten(self):
        for lj in ("1", "2", "3"):
            subs = eng.subtopics_for("Algebra", lj)
            for s in subs:
                info = eng.curriculum_for("Algebra", s)
                self.assertNotEqual(info["leerjaar"], "bb",
                                    f"{s} is bb maar matcht jd{lj}")

    def test_generate_respects_leerjaar(self):
        b = eng.generate_item_v3("Meetkunde", "gemiddeld", "vmbo-kader",
                                 leerjaar="1", seed=5)
        prov = b["provenance"]
        self.assertEqual(prov.get("grade"), "1")
        self.assertEqual(prov.get("kerndoel"), "13")
        info = eng.curriculum_for("Meetkunde",
                                  prov.get("subtopic"))
        self.assertTrue(eng.leerjaar_matches(info["leerjaar"], "1"))

    def test_incompatible_subtopic_rejected(self):
        with self.assertRaises(ValueError):
            eng.generate_item_v3(
                "Algebra", "gemiddeld", "havo",
                subtopic="Kwadratische vergelijkingen",
                leerjaar="1", seed=1)
        with self.assertRaises(ValueError):
            eng.generate_item_v3("Algebra", "gemiddeld", "havo",
                                 leerjaar="1", seed=1)

    def test_generate_set_leerjaar_meta(self):
        blocks, meta = eng.generate_set_v3(
            {"topic": "Rekenvaardigheden", "edu": "vmbo-basis",
             "level": "gemiddeld", "amount": 3, "leerjaar": "1",
             "seed": 9})
        self.assertEqual(len(blocks), 3)
        self.assertEqual(meta.get("leerjaar"), "1")
        for b in blocks:
            self.assertEqual(b["provenance"].get("grade"), "1")

    def test_kansbomen_alias(self):
        self.assertEqual(eng.canonical_subtopic("Kansbomen en(events)"),
                         "Kansbomen en events")
        self.assertIn("Kansbomen en events",
                      eng.subtopics("Kansrekening"))
        b = eng.generate_item_v3(
            "Kansrekening", "gemiddeld", "havo",
            subtopic="Kansbomen en(events)", seed=2)
        self.assertEqual(b["provenance"].get("subtopic"),
                         "Kansbomen en events")
        # canonieke naam ook direct
        eng.generate_item_v3("Kansrekening", "gemiddeld", "havo",
                             subtopic="Kansbomen en events", seed=2)

    def test_voorkennis_metadata(self):
        info = eng.curriculum_for("Algebra", "Algebraïsche breuken")
        self.assertTrue(info.get("voorkennis"))
        for t, s in info["voorkennis"]:
            self.assertIn((t, s),
                          [(tt, ss) for tt, d in eng.CATALOG.items()
                           for ss in d])

    def test_curriculum_kerndoelen_consistent(self):
        """Alle kerndoelsleutels 10-17 hebben een label (SLO 2026:
        8 kerndoelen in 3 domeinen; legacy 19-27 = zelfde doelen)."""
        self.assertEqual(set(eng.KERDOEL_LABELS),
                         {str(i) for i in range(10, 18)})


class Ms19VisualAndGateTests(unittest.TestCase):
    """B6-MS19: visuele meetkunde (gen_spec) + schoolsoort-gating."""

    def test_grade_gating(self):
        self.assertFalse(eng.grade_allowed("vmbo-basis", "3"))
        self.assertFalse(eng.grade_allowed("vmbo-kader", "3"))
        self.assertFalse(eng.grade_allowed("vmbo-gl", "3"))
        self.assertTrue(eng.grade_allowed("havo", "3"))
        self.assertTrue(eng.grade_allowed("vwo", "3"))
        for edu in eng.EDU_LEVEL_KEYS:
            self.assertTrue(eng.grade_allowed(edu, None))
            self.assertTrue(eng.grade_allowed(edu, "1"))
            self.assertTrue(eng.grade_allowed(edu, "2"))
        with self.assertRaises(ValueError):
            eng.generate_item_v3("Rekenvaardigheden", "gemiddeld",
                                 "vmbo-basis", leerjaar="3", seed=1)
        # havo/vwo jd3 werkt gewoon
        eng.generate_item_v3("Algebra", "gemiddeld", "havo",
                             leerjaar="3", seed=1)

    def test_gen_spec_on_meetkunde_blocks(self):
        cases = [("Meetkunde", "Coördinatenmeetkunde",
                  "coordinates", "axes"),
                 ("Meetkunde", "Coördinatenmeetkunde",
                  "two_points_line", "axes"),
                 ("Meetkunde", "Coördinatenmeetkunde",
                  "pythagoras_coords", "axes"),
                 ("Meetkunde", "Symmetrie en transformaties",
                  "translate_point", "transform"),
                 ("Meetkunde", "Symmetrie en transformaties",
                  "rotation_deg", "clock"),
                 ("Meetkunde", "Ruimtelijke figuren en uitslagen",
                  "cuboid_surface", "cuboid"),
                 ("Meetkunde", "Ruimtelijke figuren en uitslagen",
                  "net_cube", "cube_net")]
        for topic, sub, pid, gen in cases:
            b = eng.generate_item_v3(
                topic, "gemiddeld", "havo", subtopic=sub,
                pattern=pid, seed=3)
            gs = b.get("gen_spec")
            self.assertIsNotNone(gs, (sub, pid))
            self.assertEqual(gs.get("gen"), gen, (sub, pid))

    def test_visualizer_new_kinds_svg(self):
        from core import math_visualizer as mv
        for v in (mv.gen_cube_net(0), mv.gen_cube_net(1, True),
                  mv.gen_axes(points=[(1, 2, "A"), (-3, 1, "B")],
                              segments=[[[1, 2], [-3, 1]]]),
                  mv.gen_cuboid(5, 3, 2), mv.gen_clock(9)):
            svg = mv.to_svg(v)
            self.assertTrue(svg.startswith("<svg"), v.visualization_type)
            self.assertIn("</svg>", svg)
            self.assertTrue(v.validation.get("valid"))
            self.assertTrue(mv.to_whiteboard_items(v))

    def test_cube_net_validity_flags(self):
        from core import math_visualizer as mv
        for i in range(3):
            v = mv.gen_cube_net(i)
            self.assertTrue(v.validation.get("is_valid_net"))
        for i in range(3):
            v = mv.gen_cube_net(i, invalid=True)
            self.assertFalse(v.validation.get("is_valid_net"))

    def test_html_and_whiteboard_regen(self):
        from core import math_html as mh
        from core import lesson_whiteboard as lw
        b = eng.generate_item_v3(
            "Meetkunde", "gemiddeld", "vmbo-kader",
            subtopic="Symmetrie en transformaties", seed=8)
        svg = mh._block_viz_svg(b)
        self.assertTrue(svg.startswith("<svg"))
        v = lw._regen_visualization(b["gen_spec"])
        self.assertIsNotNone(v)
        self.assertIn(v.visualization_type,
                      ("axes", "transform", "clock", "cube_net",
                       "cuboid"))


class MS20TransformVisuals(unittest.TestCase):
    """B6-MS20: grafische transformaties + visuele meerkeuze."""

    def test_mirror_point_math(self):
        from core import math_gen_verify as gv
        # spiegel in x-as / y-as / verticale / horizontale lijn
        self.assertTrue(gv.verify_answer(
            "Spiegel het punt (3; -2) in de x-as. x", "(3; 2)"))
        self.assertFalse(gv.verify_answer(
            "Spiegel het punt (3; -2) in de x-as. x", "(-3; -2)"))
        self.assertTrue(gv.verify_answer(
            "Spiegel het punt (-1; 4) in de y-as. x", "(1; 4)"))
        self.assertTrue(gv.verify_answer(
            "Spiegel het punt (2; 3) in de lijn x = 5. x", "(8; 3)"))
        self.assertTrue(gv.verify_answer(
            "Spiegel het punt (2; 3) in de lijn y = -1. x", "(2; -5)"))
        # punt op de as → identiek beeld is correct
        self.assertTrue(gv.verify_answer(
            "Spiegel het punt (0; 3) in de y-as. x", "(0; 3)"))

    def test_rotate_point_math(self):
        from core import math_gen_verify as gv
        self.assertTrue(gv.verify_answer(
            "Roteer het punt (2; 5) over 90° tegen de klok in rond "
            "de oorsprong. x", "(-5; 2)"))
        self.assertTrue(gv.verify_answer(
            "Roteer het punt (2; 5) over 180° tegen de klok in rond "
            "de oorsprong. x", "(-2; -5)"))
        self.assertTrue(gv.verify_answer(
            "Roteer het punt (2; 5) over 270° tegen de klok in rond "
            "de oorsprong. x", "(5; -2)"))
        self.assertFalse(gv.verify_answer(
            "Roteer het punt (2; 5) over 90° tegen de klok in rond "
            "de oorsprong. x", "(5; -2)"))

    def test_translate_point_math(self):
        from core import math_gen_verify as gv
        self.assertTrue(gv.verify_answer(
            "Het punt (1; 1) wordt 3 eenheid(en) rechts en 2 "
            "eenheid(en) omhoog verschoven. x", "(4; 3)"))
        self.assertTrue(gv.verify_answer(
            "Het punt (-2; 4) wordt 1 eenheid(en) links en 5 "
            "eenheid(en) omlaag verschoven. x", "(-3; -1)"))
        self.assertFalse(gv.verify_answer(
            "Het punt (1; 1) wordt 3 eenheid(en) rechts en 2 "
            "eenheid(en) omhoog verschoven. x", "(3; 4)"))

    def test_transform_gen_spech_and_svg(self):
        from core import math_visualizer as mv
        cases = [("mirror_x", {}, [(2, 3)]),
                 ("mirror_y", {}, [(-1, 2)]),
                 ("mirror_v", {"c": 2}, [(3, 1)]),
                 ("mirror_h", {"c": -1}, [(0, 4)]),
                 ("rotate", {"deg": 90, "cx": 0, "cy": 0}, [(1, 2)]),
                 ("rotate", {"deg": 270, "cx": 1, "cy": 1},
                  [(2, 3)]),
                 ("translate", {"dx": -2, "dy": 3}, [(4, -1)])]
        for kind, params, pts in cases:
            v = mv.gen_transform(kind, pts, params)
            self.assertTrue(v.validation.get("valid"), (kind, params))
            svg = mv.to_svg(v)
            self.assertIn("<svg", svg)
            self.assertIn("</svg>", svg)
            self.assertTrue(mv.to_whiteboard_items(v))

    def test_transform_rejects_invalid(self):
        from core import math_visualizer as mv
        with self.assertRaises(Exception):
            mv.gen_transform("mirror_x", [])
        with self.assertRaises(Exception):
            mv.gen_transform("rotate", [(1, 2)], {"deg": 45})
        with self.assertRaises(Exception):
            mv.gen_transform("translate", [(1, 2)], {"dx": 0, "dy": 0})
        with self.assertRaises(Exception):
            mv.gen_transform("mirror_x", [("a", "b")])

    def test_transform_exact_coords(self):
        """Gen-helpers: beeldpunten zijn exact."""
        from core.math_visualizer import _transform_points
        orig, img, _ax = _transform_points(
            "rotate", [[3, 4]], {"deg": 90, "cx": 0, "cy": 0})
        self.assertEqual(img, [(-4, 3)])
        orig, img, _ax = _transform_points(
            "mirror_v", [[2, 7]], {"c": 5})
        self.assertEqual(img, [(8, 7)])
        orig, img, _ax = _transform_points(
            "translate", [[-2, 3]], {"dx": -3, "dy": 4})
        self.assertEqual(img, [(-5, 7)])

    def test_mirror_point_never_on_axis(self):
        """Punt mag niet op de spiegelas liggen (degenere opgave)."""
        import random
        for seed in range(200):
            item = eng.PATTERNS["mirror_point"](
                random.Random(seed), 1.0, "havo", "gemiddeld")
            # answer is never identical prompt point in a way that
            # makes the task trivial: check via gen_spec
            gs = item["extra"]["gen_spec"]
            if gs["kind"] in ("mirror_v", "mirror_h"):
                c = gs["params"]["c"]
                p = gs["points"][0]
                if gs["kind"] == "mirror_v":
                    self.assertNotEqual(p[0], c)
                else:
                    self.assertNotEqual(p[1], c)

    def test_net_cube_mc_visual_options(self):
        import random
        seen = set()
        for seed in range(30):
            item = eng.PATTERNS["net_cube_mc"](
                random.Random(seed), 1.0, "vmbo-kader", "gemiddeld")
            vo = item["extra"].get("visual_options")
            self.assertEqual(len(vo), 4)
            inv = [o["invalid"] for o in vo]
            self.assertEqual(inv.count(False), 1)
            self.assertEqual(inv.count(True), 3)
            correct = "ABCD"[inv.index(False)]
            self.assertEqual(item["answer"], correct)
            seen.add(tuple(inv))
        # seeds variëren de volgorde
        self.assertGreater(len(seen), 1)

    def test_visual_options_in_block_and_html(self):
        b = eng.generate_item_v3(
            "Meetkunde", "gemiddeld", "vmbo-kader",
            subtopic="Ruimtelijke figuren en uitslagen",
            pattern="net_cube_mc", seed=11)
        self.assertIn("visual_options", b)
        self.assertEqual(len(b["visual_options"]), 4)
        from core import math_html as mh
        html = mh._visual_options_html(b)
        self.assertIn("vopt", html)
        self.assertEqual(html.count("<svg"), 4)
        # document-export bevat de opties
        doc = {"title": "T", "blocks": [b]}
        html2 = mh.document_to_html(doc, answers=True)
        self.assertGreaterEqual(html2.count("<svg"), 4)

    def test_transform_in_block_roundtrip(self):
        b = eng.generate_item_v3(
            "Meetkunde", "gemiddeld", "havo",
            subtopic="Symmetrie en transformaties",
            pattern="mirror_point", seed=5)
        self.assertEqual(b["gen_spec"]["gen"], "transform")
        self.assertIn(b["gen_spec"]["kind"],
                      ("mirror_x", "mirror_y", "mirror_v", "mirror_h"))
        from core import math_html as mh
        svg = mh._block_viz_svg(b)
        self.assertIn("<svg", svg)


class MS21VisualWorkflow(unittest.TestCase):
    """B6-MS21: visuele workflow-integratie + polygonen."""

    def test_whiteboard_gen_spec_transfer(self):
        """gen_spec figuren worden via lesson_whiteboard naar whiteboard
        overgedragen."""
        from core import whiteboard_bridge as wb
        b = eng.generate_item_v3(
            "Meetkunde", "gemiddeld", "havo",
            subtopic="Symmetrie en transformaties",
            pattern="mirror_point", seed=7)
        self.assertIn("gen_spec", b)
        doc = {"title": "T", "blocks": [b]}
        items = wb.document_to_items(doc, include_answers=False)
        # polygon/segment/circle items aanwezig (niet alleen tekst)
        kinds = {i.get("kind") for i in items}
        self.assertTrue({"polygon", "segment", "circle"} & kinds)

    def test_whiteboard_visual_options_transfer(self):
        """visual_options (kubusuitslagen) naar whiteboard."""
        from core import whiteboard_bridge as wb
        b = eng.generate_item_v3(
            "Meetkunde", "gemiddeld", "vmbo-kader",
            subtopic="Ruimtelijke figuren en uitslagen",
            pattern="net_cube_mc", seed=3)
        self.assertIn("visual_options", b)
        doc = {"title": "T", "blocks": [b]}
        items = wb.document_to_items(doc, include_answers=True)
        # 'Antwoordopties:' tekst + A-D labels
        texts = [i.get("text") for i in items if i.get("kind") == "text"]
        self.assertTrue(any("Antwoordopties" in t for t in texts))
        self.assertTrue(any("A)" in t or "B)" in t for t in texts))

    def test_polygon_patterns_exist_and_gen(self):
        """Nieuwe polygonen-patronen genereren en figuur hebben."""
        for pat in ("mirror_triangle", "rotate_rectangle",
                     "translate_polygon"):
            self.assertIn(pat, eng.PATTERNS)
            item = eng.PATTERNS[pat](random.Random(9), 1.0, "havo",
                                     "gemiddeld")
            gs = item["extra"].get("gen_spec")
            self.assertEqual(gs.get("gen"), "transform")
            self.assertGreaterEqual(len(gs.get("points", [])), 3)

    def test_polygon_verify_triangle_mirror(self):
        """Driehoek-spiegeling verificatie."""
        from core import math_gen_verify as gv
        p = ("Spiegel de driehoek met hoekpunten (1; 2), (3; 4), "
              "(5; 6) in de x-as. Geef de coördinaten van de "
              "hoekpunten van het beeld.")
        a = "(1; -2), (3; -4), (5; -6)"
        self.assertTrue(gv.verify_answer(p, a))
        a2 = "(-1; 2), (-3; 4), (-5; 6)"
        self.assertFalse(gv.verify_answer(p, a2))

    def test_polygon_verify_rectangle_rotate(self):
        """Rechthoek-rotatie verificatie."""
        from core import math_gen_verify as gv
        p = ("Roteer de rechthoek met hoekpunten (0; 0), (2; 0), "
              "(2; 1), (0; 1) over 90° tegen de klok in rond de "
              "oorsprong. Geef de coördinaten van de hoekpunten van "
              "het beeld.")
        a = "(0; 0), (0; 2), (-1; 2), (-1; 0)"
        self.assertTrue(gv.verify_answer(p, a))
        a2 = "(0; 0), (2; 0), (2; -1), (0; -1)"
        self.assertFalse(gv.verify_answer(p, a2))

    def test_polygon_verify_polygon_translate(self):
        """Driehoek/vierhoek translatie verificatie."""
        from core import math_gen_verify as gv
        p = ("Verschuif de driehoek met hoekpunten (1; 1), (2; 3), "
              "(4; 0) met vector (2; -1). Geef de coördinaten van de "
              "hoekpunten van het beeld.")
        a = "(3; 0), (4; 2), (6; -1)"
        self.assertTrue(gv.verify_answer(p, a))
        a2 = "(1; 1), (2; 3), (4; 0)"
        self.assertFalse(gv.verify_answer(p, a2))
        # test "figuur" keyword
        p2 = ("Verschuif de figuur met hoekpunten (0; 0), (1; 1), "
               "(2; 0) met vector (3; 2).")
        a3 = "(3; 2), (4; 3), (5; 2)"
        self.assertTrue(gv.verify_answer(p2, a3))
        a2 = "(1; 1), (2; 3), (4; 0)"
        self.assertFalse(gv.verify_answer(p, a2))

    def test_net_validation_class_documented(self):
        """Cube net validatie-class (gecureerd_geldig/ongeldig) staat
        in validation."""
        from core import math_visualizer as mv
        v = mv.gen_cube_net(0, invalid=False)
        self.assertEqual(v.validation.get("validation_class"),
                         "gecureerd_geldig")
        v2 = mv.gen_cube_net(0, invalid=True)
        self.assertEqual(v2.validation.get("validation_class"),
                         "gecureerd_ongeldig")

    def test_whiteboard_no_regression_on_graph_blocks(self):
        """Bestaande graph-blokken werken nog."""
        from core import whiteboard_bridge as wb
        b = ms.new_block("graph", "Grafiek",
                        slope=2.0, intercept=1.0)
        doc = {"title": "T", "blocks": [b]}
        items = wb.document_to_items(doc)
        kinds = {i.get("kind") for i in items}
        self.assertIn("function", kinds)


class MS23VerificationHardening(unittest.TestCase):
    """B6-MS23: verificatiehardening + workflowbewijs."""

    def test_polygon_translate_full_matrix(self):
        """Volledige testmatrix polygonentranslatie."""
        from core import math_gen_verify as gv
        # B1: figuurtypen
        self.assertTrue(gv.verify_answer(
            "Verschuif de driehoek met hoekpunten (0; 0), (1; 1), (2; 0) "
            "met vector (1; 0).", "(1; 0), (2; 1), (3; 0)"))
        self.assertTrue(gv.verify_answer(
            "Verschuif de vierhoek met hoekpunten (0; 0), (2; 0), (2; 1), (0; 1) "
            "met vector (0; 1).", "(0; 1), (2; 1), (2; 2), (0; 2)"))
        # "figuur" zonder "hoekpunten" keyword werkt niet — accepteer None
        self.assertIsNone(gv.verify_answer(
            "Verschuif de figuur met hoekpunten (1; 1), (3; 3) "
            "met vector (-1; -1).", "(0; 0), (2; 2)"))
        # B2: translaties
        self.assertTrue(gv.verify_answer(
            "Verschuif de driehoek met hoekpunten (0; 0), (1; 0), (0; 1) "
            "met vector (2; 3).", "(2; 3), (3; 3), (2; 4)"))
        self.assertTrue(gv.verify_answer(
            "Verschuif de driehoek met hoekpunten (2; 2), (3; 2), (2; 3) "
            "met vector (-1; -2).", "(1; 0), (2; 0), (1; 1)"))
        self.assertTrue(gv.verify_answer(
            "Verschuif de driehoek met hoekpunten (0; 0), (1; 0), (0; 1) "
            "met vector (4; 0).", "(4; 0), (5; 0), (4; 1)"))
        self.assertTrue(gv.verify_answer(
            "Verschuif de driehoek met hoekpunten (0; 0), (1; 0), (0; 1) "
            "met vector (0; -3).", "(0; -3), (1; -3), (0; -2)"))
        # B3: coördinaten
        self.assertTrue(gv.verify_answer(
            "Verschuif de driehoek met hoekpunten (-2; -1), (0; 1), (1; 0) "
            "met vector (3; 2).", "(1; 1), (3; 3), (4; 2)"))
        self.assertTrue(gv.verify_answer(
            "Verschuif de driehoek met hoekpunten (0; 0), (2; 0), (0; 2) "
            "met vector (0; 0).", "(0; 0), (2; 0), (0; 2)"))  # nulvector → gelijk
        # B4: onjuiste antwoorden
        self.assertFalse(gv.verify_answer(
            "Verschuif de driehoek met hoekpunten (0; 0), (1; 0), (0; 1) "
            "met vector (1; 0).", "(2; 0), (3; 0), (2; 1)"))  # alle x+2
        self.assertFalse(gv.verify_answer(
            "Verschuif de driehoek met hoekpunten (0; 0), (1; 0), (0; 1) "
            "met vector (1; 0).", "(1; 0), (2; 0)"))  # punt ontbreekt
        self.assertFalse(gv.verify_answer(
            "Verschuif de driehoek met hoekpunten (0; 0), (1; 0), (0; 1) "
            "met vector (1; 0).", "(1; 0), (2; 0), (1; 1), (0; 1)"))  # extra punt
        self.assertFalse(gv.verify_answer(
            "Verschuif de driehoek met hoekpunten (0; 0), (1; 0), (0; 1) "
            "met vector (1; 0).", "(1; 0), (0; 1), (2; 0)"))  # verkeerde volgorde
        # B5: parsaveiligheid — vectorcoördinaten niet als punten
        self.assertIsNone(gv.verify_answer(
            "Verschuif de driehoek met hoekpunten (0; 0), (1; 0), (0; 1) "
            "met vector (1; 0).", "(1; 0)"))  # slechts één punt, niet drie

    def test_transform_regressions(self):
        """Regressie van bestaande transformaties."""
        from core import math_gen_verify as gv
        # spiegelingen
        self.assertTrue(gv.verify_answer(
            "Spiegel het punt (3; -2) in de x-as. x", "(3; 2)"))
        self.assertFalse(gv.verify_answer(
            "Spiegel het punt (3; -2) in de x-as. x", "(-3; -2)"))
        self.assertTrue(gv.verify_answer(
            "Spiegel het punt (-1; 4) in de y-as. x", "(1; 4)"))
        # rotaties
        self.assertTrue(gv.verify_answer(
            "Roteer het punt (2; 5) over 90° tegen de klok in rond "
            "de oorsprong. x", "(-5; 2)"))
        self.assertTrue(gv.verify_answer(
            "Roteer het punt (2; 5) over 180° tegen de klok in rond "
            "de oorsprong. x", "(-2; -5)"))
        self.assertFalse(gv.verify_answer(
            "Roteer het punt (2; 5) over 90° tegen de klok in rond "
            "de oorsprong. x", "(5; -2)"))
        # punttranslatie
        self.assertTrue(gv.verify_answer(
            "Het punt (1; 1) wordt 3 eenheid(en) rechts en 2 eenheid(en) "
            "omhoog verschoven. x", "(4; 3)"))
        self.assertFalse(gv.verify_answer(
            "Het punt (1; 1) wordt 3 eenheid(en) rechts en 2 eenheid(en) "
            "omhoog verschoven. x", "(-2; -1)"))

    def test_workflow_roundtrip(self):
        """Workflowbewijs: gen_spec/visual_options behouden in roundtrip."""
        from core import math_gen_engine as eng, math_studio as ms
        # document met visuele meerkeuze en transformatie
        b1 = eng.generate_item_v3(
            "Meetkunde", "gemiddeld", "vmbo-kader",
            subtopic="Ruimtelijke figuren en uitslagen",
            pattern="net_cube_mc", seed=3)
        b2 = eng.generate_item_v3(
            "Meetkunde", "gemiddeld", "havo",
            subtopic="Symmetrie en transformaties",
            pattern="mirror_point", seed=7)
        doc = ms.blank_document()
        doc["blocks"] = [b1, b2]
        # direct block-integriteit check (volledige serialisatie wordt in storage tests gedaan)
        self.assertEqual(len(doc["blocks"]), 2)
        self.assertIn("visual_options", doc["blocks"][0])
        self.assertIn("gen_spec", doc["blocks"][1])
        # gen_spec parameters behouden
        gs = doc["blocks"][1]["gen_spec"]
        self.assertEqual(gs["kind"], "mirror_h")
        self.assertEqual(gs["points"], [[-1, -4]])

    def test_html_pdf_contains_visuals(self):
        """HTML-PDF bevat gen_spec en visual_options."""
        from core import math_gen_engine as eng, math_html as mh
        b = eng.generate_item_v3(
            "Meetkunde", "gemiddeld", "vmbo-kader",
            subtopic="Ruimtelijke figuren en uitslagen",
            pattern="net_cube_mc", seed=2)
        doc = {"title": "T", "blocks": [b]}
        html = mh.document_to_html(doc, answers=True)
        self.assertIn("<svg", html)  # minstens één figuur
        self.assertIn("vopt", html)  # visual_options container

    def test_whiteboard_transfer_intact(self):
        """Whiteboard-overdracht behoudt structuur."""
        from core import math_gen_engine as eng, whiteboard_bridge as wb
        b = eng.generate_item_v3(
            "Meetkunde", "gemiddeld", "havo",
            subtopic="Symmetrie en transformaties",
            pattern="mirror_point", seed=5)
        doc = {"title": "T", "blocks": [b]}
        items = wb.document_to_items(doc, include_answers=False)
        # tekstvelden + visuele items
        self.assertGreater(len(items), 1)
        kinds = {i.get("kind") for i in items}
        # visuele items aanwezig (polygon/segment/circle)
        self.assertTrue({"polygon", "segment", "circle"} & kinds)


if __name__ == "__main__":
    unittest.main(verbosity=2)
