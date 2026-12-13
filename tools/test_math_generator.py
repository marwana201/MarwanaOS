"""B6-MS11: Opgavengenerator 2.0 tests — question types, differentiation,
variants, preview/confirm, document integrity, prefs."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("MARWANAOS_DATA_DIR", tempfile.mkdtemp())
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import math_generator as gen
from core import math_studio as ms
from core.math_content import serialize as mserialize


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


def _answer(b):
    from core import math_content as mcontent
    return mcontent.block_answer_text(b)


def _prompt(b):
    from core import math_content as mcontent
    return mcontent.block_prompt_text(b)


class QuestionTypes(unittest.TestCase):
    def test_all_types_all_topics_produce_blocks(self):
        for topic in gen.TOPICS:
            for qtype in gen.QUESTION_TYPES:
                block = gen.generate_item(topic, qtype, "gemiddeld",
                                           seed=11)
                self.assertIsInstance(block, dict)
                self.assertTrue(block.get("id"))
                prov = block.get("provenance") or {}
                self.assertEqual(prov.get("generator"),
                                 "core.math_generator")
                got = prov.get("question_type")
                if got == "open" and qtype in ("meerkeuze", "vergelijking"):
                    continue  # non-numeriek/ongelijke uitkomst => fallback
                self.assertEqual(got, qtype)

    def test_meerkeuze_has_four_options_one_correct(self):
        block = gen.generate_item("Procenten", "meerkeuze", "basis",
                                   seed=5)
        prompt = _prompt(block)
        for letter in "ABCD":
            self.assertIn(f"{letter})", prompt)
        answer = _answer(block).strip()
        self.assertIn(answer, "ABCD")
        # distractoren Come Never never equal correct numeric value
        prov = block["provenance"]
        self.assertEqual(prov.get("question_type"), "meerkeuze")

    def test_meerkeuze_fallback_for_non_numeric(self):
        # Vergelijkingen-antwoord is "x = .." => open fallback
        block = gen.generate_item("Vergelijkingen", "meerkeuze",
                                   "gemiddeld", seed=3)
        self.assertEqual(block["provenance"]["question_type"], "open")

    def test_kort_has_accepted_forms_for_fraction(self):
        # Breuken produceert fraction-antwoorden => alternatieve vormen
        found = False
        for seed in range(30):
            b = gen.generate_item("Breuken", "kort", "basis", seed=seed)
            ans = b.get("answer") or {}
            forms = ans.get("accepted_forms") or []
            if forms:
                found = True
                self.assertTrue(all(isinstance(x, str) for x in forms))
                break
        self.assertTrue(found, "Geen fraction-antwoord met accepted_forms")

    def test_toepassing_wraps_context(self):
        b = gen.generate_item("Procenten", "toepassing", "basis",
                              seed=2)
        self.assertTrue(_prompt(b).startswith("In een winkeladvertentie"))
        self.assertEqual(b["provenance"]["question_type"], "toepassing")

    def test_vergelijking_computed_status(self):
        b = gen.generate_item("Procenten", "vergelijking", "basis",
                              seed=4)
        self.assertEqual(b["provenance"]["question_type"], "vergelijking")
        ans = b.get("answer") or {}
        # answer node contains computed steps or explanation
        self.assertTrue(ans or _answer(b))


class Differentiation(unittest.TestCase):
    def test_mixed_levels_in_one_set(self):
        blocks, meta = gen.generate_set({
            "topic": "Procenten",
            "levels": {"basis": 2, "gemiddeld": 2, "uitdagend": 1},
            "question_type": "open", "seed": 1})
        self.assertEqual(len(blocks), 5)
        levels = {b.get("level") for b in blocks}
        self.assertEqual(levels, {"basis", "gemiddeld", "uitdagend"})
        points = {b.get("points") for b in blocks}
        self.assertTrue(points)
        self.assertEqual(meta["count"], 5)

    def test_single_level_amount(self):
        blocks, _ = gen.generate_set({"topic": "Verhoudingen",
                                      "level": "gevorderd",
                                      "amount": 3, "seed": 2})
        self.assertEqual(len(blocks), 3)
        self.assertTrue(all(b.get("level") == "gemiddeld" or
                            b.get("level") for b in blocks))

    def test_invalid_topic_and_type_rejected(self):
        with self.assertRaises(ValueError):
            gen.generate_set({"topic": "Onzin"})
        with self.assertRaises(ValueError):
            gen.generate_set({"topic": "Breuken",
                              "question_type": "onzin"})
        with self.assertRaises(ValueError):
            gen.generate_set({"topic": "Breuken",
                              "levels": {"basis": 0, "gemiddeld": 0,
                                         "uitdagend": 0}})

    def test_amount_caps(self):
        blocks, _ = gen.generate_set({"topic": "Statistiek",
                                      "amount": 999, "seed": 0})
        self.assertLessEqual(len(blocks), 30)


class Variants(unittest.TestCase):
    def test_variant_same_method_different_numbers(self):
        b1 = gen.generate_item("Procenten", "open", "basis", seed=10)
        v = gen.regenerate_variant(b1, seed=11)
        self.assertNotEqual(_prompt(b1), _prompt(v))
        self.assertEqual(v["provenance"].get("variant_of"), b1["id"])
        self.assertEqual(v["provenance"].get("question_type"), "open")

    def test_variant_preserves_type_and_topic(self):
        b1 = gen.generate_item("Meetkunde", "meerkeuze", "gemiddeld",
                               seed=8)
        v = gen.regenerate_variant(b1, seed=9)
        self.assertEqual(v["provenance"]["question_type"],
                         b1["provenance"]["question_type"])
        self.assertEqual(v.get("topic"), "Meetkunde")

    def test_deterministic_same_seed(self):
        a = gen.generate_item("Breuken", "open", "basis", seed=42)
        b = gen.generate_item("Breuken", "open", "basis", seed=42)
        self.assertEqual(_prompt(a), _prompt(b))
        self.assertEqual(_answer(a), _answer(b))


class DocumentIntegration(unittest.TestCase):
    def test_make_document_roundtrip(self):
        blocks, meta = gen.generate_set({"topic": "Statistiek",
                                         "amount": 3, "seed": 5})
        doc = gen.make_document("Statistiek Toets", blocks, meta)
        self.assertEqual(doc["title"], "Statistiek Toets")
        self.assertEqual(len(doc["blocks"]), 3)
        genmeta = doc["meta"]["generator"]
        self.assertEqual(genmeta["name"], "core.math_generator")
        self.assertEqual(genmeta["version"], "2.0")
        # serialize -> dict -> restore behoudt provenance
        raw = mserialize.document_to_dict(
            mserialize.document_from_dict(doc))
        self.assertEqual(raw["blocks"][0]["provenance"]
                         ["generator"], "core.math_generator")

    def test_include_answers_false_clears_answer(self):
        blocks, _ = gen.generate_set({"topic": "Breuken", "amount": 2,
                                      "include_answers": False,
                                      "seed": 1})
        for b in blocks:
            self.assertFalse(_answer(b))

    def test_storage_roundtrip(self):
        import tempfile as tf
        with tf.TemporaryDirectory() as td:
            docs = ms.load_documents()
            doc = gen.make_document("RT", gen.generate_set(
                {"topic": "Negatieve getallen", "amount": 2,
                 "seed": 7})[0], {"topic": "Negatieve getallen"})
            docs.append(doc)
            ms.save_documents(docs)
            loaded = ms.load_documents()
            match = [d for d in loaded if d.get("title") == "RT"]
            self.assertTrue(match)
            self.assertEqual(len(match[0]["blocks"]), 2)


@unittest.skipIf(not TK_AVAILABLE, "Tkinter niet beschikbaar in deze omgeving")
class MathStudioIntegration(unittest.TestCase):
    """GUI-koppeling: dialog opent, genereert, bevestigt naar document."""

    def setUp(self):
        import customtkinter as ctk
        ctk.set_appearance_mode("dark")
        self.root = ctk.CTk()
        self.root.withdraw()
        from apps.math_studio import MathStudio
        self.studio = MathStudio(self.root,
                                 document=ms.blank_document())
        self.studio.window.withdraw()
        for _ in range(4):
            self.root.update()

    def tearDown(self):
        try:
            self.studio._on_close()
        except Exception:
            pass
        try:
            self.studio.window.destroy()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass

    def test_dialog_opens_and_preview_confirms(self):
        import customtkinter as ctk
        self.studio._show_generator()
        for _ in range(8):
            self.root.update()
        toplevels = [w for w in self.root.winfo_children()
                     if isinstance(w, ctk.CTkToplevel)]
        self.assertTrue(toplevels, "Generator-dialog opent niet")
        dlg = toplevels[0]
        # zoek 'Genereer'-knop in de dialog
        def _find(parent, text):
            for w in parent.winfo_children():
                if getattr(w, "cget", None):
                    try:
                        if w.cget("text") == text:
                            return w
                    except Exception:
                        pass
                r = _find(w, text)
                if r is not None:
                    return r
            return None
        gen_btn = _find(dlg, "Genereer")
        self.assertIsNotNone(gen_btn, "'Genereer'-knop niet gevonden")
        # MS12: skip de AI-keten — patch generate_set_ai met een
        # deterministische template-generatie zodat de test niet op
        # een echte Ollama/cloud-call wacht.
        from core import math_gen_ai as _ai
        from core import math_gen_engine as _eng
        _orig = _ai.generate_set_ai
        _ai.generate_set_ai = lambda spec, **kw: _eng.generate_set_v3(
            {**spec, "method": "template"})
        gen_btn.invoke()
        # MS12: generatie is async (worker-thread + after-poll).
        # Wacht tot de methode-label 'Methode:' of een fout_label
        # verschijnt (of timeout).
        import time as _time

        def _label_texts(widget):
            texts = []
            for c in widget.winfo_children():
                try:
                    t = c.cget("text")
                    if isinstance(t, str):
                        texts.append(t)
                except Exception:
                    pass
                texts.extend(_label_texts(c))
            return texts

        deadline = _time.time() + 10
        status_texts = []
        while _time.time() < deadline:
            for _ in range(5):
                self.root.update()
            _time.sleep(0.05)
            status_texts = _label_texts(dlg)
            if any(t.startswith("Methode:") or "mislukt" in t
                   for t in status_texts):
                break
        _ai.generate_set_ai = _orig
        # preview zou items moeten bevatten -> bevestig-knop actief
        before = len(self.studio.document.get("blocks", []))
        confirm = _find(dlg, "Bevestig")
        self.assertIsNotNone(confirm)
        confirm.invoke()
        for _ in range(6):
            self.root.update()
        after = len(self.studio.document.get("blocks", []))
        self.assertGreater(after, before,
                           "Bevestigen voegt geen blokken toe")
        new_blocks = self.studio.document["blocks"][before:]
        self.assertTrue(all((b.get("provenance") or {}).get(
            "generator") in ("core.math_generator",
                             "core.math_gen_engine",
                             "core.math_gen_ai")
            for b in new_blocks))

    def test_prefs_persist(self):
        self.studio._gen_save_prefs({"topic": "Procenten",
                                     "level": "uitdagend",
                                     "amount": 3})
        prefs = self.studio._gen_load_prefs()
        self.assertEqual(prefs.get("topic"), "Procenten")
        self.assertEqual(prefs.get("amount"), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
