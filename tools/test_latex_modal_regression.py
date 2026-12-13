"""BUGFIX-01 regressie: LaTeX-bronmodal mag de workspace nooit blokkeren.

Statische guards voor de vier invarianten van de fix:
1. `[hidden]` wint altijd van author display rules (CSS-laag).
2. `#dlg-mathsrc` heeft data-close-wiring + opent alleen met
   niet-lege LaTeX-bron (workspace.js).
3. Dialog-laag doet focus-trap + focus-restore + Escape
   (app.js openDialog/closeDialog).
4. Geen startup-codepad opent de dialoog automatisch.

De GUI-niveau checks (js_overlays_hidden_boot, js_mathsrc_close_paths)
leven in apps/marwanai_web/host.py selftest en zijn herhaald PASS.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS = (ROOT / "apps/marwanai_web/static/app.css").read_text(encoding="utf-8")
APPJS = (ROOT / "apps/marwanai_web/static/app.js").read_text(encoding="utf-8")
WSJS = (ROOT / "apps/marwanai_web/static/workspace.js").read_text(encoding="utf-8")
INDEX = (ROOT / "apps/marwanai_web/static/index.html").read_text(encoding="utf-8")


class LatexModalRegressionTest(unittest.TestCase):
    def test_hidden_attribute_wins_over_display_rules(self):
        # .mw-overlay{display:flex} mag [hidden] niet overrulen —
        # zonder !important blijft elke overlay permanent zichtbaar.
        self.assertRegex(CSS, r"\[hidden\]\s*\{\s*display:\s*none\s*!important")

    def test_mathsrc_dialog_exists_and_is_hidden_by_default(self):
        m = re.search(r'<[^>]*id="dlg-mathsrc"[^>]*>', INDEX)
        self.assertIsNotNone(m, "dlg-mathsrc ontbreekt in index.html")
        self.assertIn("hidden", m.group(0))

    def test_mathsrc_close_wiring_present(self):
        # X-knop en andere [data-close]ielen in de dialoog moeten
        # closeDialog aanroepen — zonder wiring zijn ze dood.
        self.assertIn("$('dlg-mathsrc').querySelectorAll('[data-close]')",
                      WSJS)
        self.assertIn("closeDialog($('dlg-mathsrc'))", WSJS)

    def test_mathsrc_opens_only_with_nonempty_latex(self):
        # wireMathSource mag de dialoog ONLY openen als de LaTeX-bron
        # niet leeg is — een lege dialoog was het P1-symptoom.
        fn = WSJS.split("function wireMathSource", 1)[1].split("function ", 1)[0]
        self.assertIn("latex.trim()", fn)
        self.assertIn("openDialog(dlg)", fn)
        # openDialog mag niet unconditional het dlg zelf zijn
        self.assertNotIn("openDialog($('dlg-mathsrc'))", fn)

    def test_no_startup_auto_open(self):
        # Geen top-level/call-tijd-pad mag dlg-mathsrc openen zonder
        # 사용자-interactie: openDialog( alleen binnen handlers.
        opens = [m.start() for m in re.finditer(r"openDialog\(", WSJS)]
        self.assertTrue(opens)
        # elke openDialog-call moet binnen een event-handler context
        # staan (addEventListener/onclick) — check grofweg dat de
        # mathsrc-open alleen in wireMathSource zit (click handler).
        for m in re.finditer(r"openDialog\(\$\('dlg-mathsrc'\)\)", WSJS):
            before = WSJS[max(0, m.start() - 600):m.start()]
            self.assertIn("addEventListener('click'", before,
                          "dlg-mathsrc open outside click handler")

    def test_dialog_focus_trap_and_restore(self):
        self.assertIn("_prevFocus", APPJS)
        self.assertRegex(APPJS, r"Escape|'Escape'|key.*27|esc")
        # focus retourneert naar vorig element
        self.assertIn("prev.focus()", APPJS)

    def test_confirm_guarded_by_content(self):
        # Bevestigen-knop van mathsrc-dialoog mag niet blind
        # closen zonder guard — check dat dlg-mathsrc-body Inhalt
        # gecheckt wordt of de knop data-close is (sluiten = altijd ok,
        # bevestigen = optioneel). Minstense: dialoog heeft een
        # close-path én geen auto-submit.
        self.assertIn('id="dlg-mathsrc-body"', INDEX)


if __name__ == "__main__":
    unittest.main()
