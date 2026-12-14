"""WP-WHITEBOARD-UX-03 — frozen-build locale-packagingbewaking.

Regressie voor de gap waarbij ``locales/nl.json``/``en.json`` niet in
de ``MarwanaOS-Whiteboard.exe`` (_internal) terechtkwamen: de spec miste
``('locales', 'locales')`` in ``extra_datas`` en ``core.i18n`` viel
terug op de fallback-catalogus.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _spec_datas(spec_name: str) -> list[tuple[str, str]]:
    """Parse de extra_datas-lijst uit een PyInstaller-spec (statisch)."""
    text = (ROOT / spec_name).read_text(encoding="utf-8")
    m = re.search(r"extra_datas\s*=\s*\[(.*?)\]", text, re.S)
    assert m, f"{spec_name}: extra_datas niet gevonden"
    return re.findall(r"\(\s*['\"]([^'\"]+)['\"]\s*,\s*['\"]([^'\"]+)['\"]\s*\)",
                      m.group(1))


class LocalePackagingTests(unittest.TestCase):
    def test_whiteboard_spec_bundles_locales(self):
        datas = _spec_datas("MarwanaOS-Whiteboard.spec")
        self.assertIn(("locales", "locales"), datas,
                      "MarwanaOS-Whiteboard.spec mist ('locales','locales') "
                      "in extra_datas — frozen build verliest NL/EN-catalogi")

    def test_main_spec_still_bundles_locales(self):
        # MarwanaOS.spec had de datas al; bewaak tegen regressie.
        datas = _spec_datas("MarwanaOS.spec")
        self.assertIn(("locales", "locales"), datas)

    def test_locale_files_exist_and_have_key_parity(self):
        nl = json.loads((ROOT / "locales" / "nl.json").read_text(encoding="utf-8"))
        en = json.loads((ROOT / "locales" / "en.json").read_text(encoding="utf-8"))
        self.assertTrue(nl, "nl.json is leeg")
        self.assertTrue(en, "en.json is leeg")
        self.assertEqual(set(nl), set(en),
                         "NL/EN-sleutelsets divergeren — ontbrekende "
                         "vertalingen vallen terug op de sleutelnaam")


if __name__ == "__main__":
    unittest.main()
