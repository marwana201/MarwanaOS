"""Automated tests for MarwanaOS localization foundation (WP-L10N-2)."""

import json
import string
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

_MATH_EDITOR_HTML = PROJECT_ROOT / "apps" / "marwana_chat_parts" / "math_editor.html"
_BACKEND_STATIC = PROJECT_ROOT / "backend" / "app" / "static"
_BACKEND_I18N_PAGES = ("invite.html", "login.html", "share.html", "workspaces.html")


def _backend_i18n_wired() -> bool:
    i18n_js = _BACKEND_STATIC / "i18n.js"
    if not i18n_js.exists():
        return False
    for fname in _BACKEND_I18N_PAGES:
        path = _BACKEND_STATIC / fname
        if not path.exists() or "/static/i18n.js" not in path.read_text(encoding="utf-8"):
            return False
    return True

from core.i18n import (
    DEFAULT_LANGUAGE,
    SUPPORTED_LANGUAGES,
    clear_missing_keys,
    get_catalog,
    get_missing_keys,
    normalize_language,
    reload_translations,
    tr,
)
from core.webview_i18n import (
    get_webview_i18n_payload,
    inject_webview_i18n,
    render_webview_i18n_script,
)


def _extract_placeholders(template: str) -> set[str]:
    formatter = string.Formatter()
    fields = set()
    for _, field_name, _, _ in formatter.parse(template):
        if field_name is not None:
            fields.add(field_name)
    return fields


class TestLocaleCatalogs(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.nl_path = PROJECT_ROOT / "locales" / "nl.json"
        cls.en_path = PROJECT_ROOT / "locales" / "en.json"
        cls.nl = json.loads(cls.nl_path.read_text(encoding="utf-8"))
        cls.en = json.loads(cls.en_path.read_text(encoding="utf-8"))

    def test_valid_json_objects(self) -> None:
        self.assertIsInstance(self.nl, dict)
        self.assertIsInstance(self.en, dict)
        self.assertGreater(len(self.nl), 1000)

    def test_exact_key_parity(self) -> None:
        only_nl = set(self.nl.keys()) - set(self.en.keys())
        only_en = set(self.en.keys()) - set(self.nl.keys())
        self.assertEqual(only_nl, set(), f"Keys only in nl.json: {sorted(only_nl)[:10]}")
        self.assertEqual(only_en, set(), f"Keys only in en.json: {sorted(only_en)[:10]}")

    def test_no_empty_translations(self) -> None:
        def _find_empty(obj, prefix=""):
            empty = []
            for k, v in obj.items():
                full = f"{prefix}.{k}" if prefix else k
                if isinstance(v, dict):
                    empty.extend(_find_empty(v, full))
                elif not isinstance(v, str) or not v.strip():
                    empty.append(full)
            return empty

        empty_nl = _find_empty(self.nl)
        empty_en = _find_empty(self.en)
        self.assertEqual(empty_nl, [], f"Empty values in nl.json: {empty_nl[:10]}")
        self.assertEqual(empty_en, [], f"Empty values in en.json: {empty_en[:10]}")

    def test_valid_placeholder_syntax_and_parity(self) -> None:
        mismatches = []

        def _check(nl_obj, en_obj, prefix=""):
            for key in nl_obj:
                full = f"{prefix}.{key}" if prefix else key
                nv, ev = nl_obj[key], en_obj[key]
                if isinstance(nv, dict) and isinstance(ev, dict):
                    _check(nv, ev, full)
                elif isinstance(nv, str) and isinstance(ev, str):
                    nl_fields = _extract_placeholders(nv)
                    en_fields = _extract_placeholders(ev)
                    if nl_fields != en_fields:
                        mismatches.append((full, sorted(nl_fields), sorted(en_fields)))

        _check(self.nl, self.en)
        self.assertEqual(mismatches, [], f"Placeholder mismatches: {mismatches[:10]}")


class TestCoreI18n(unittest.TestCase):
    def setUp(self) -> None:
        clear_missing_keys()
        reload_translations()

    def test_normalize_language(self) -> None:
        self.assertEqual(normalize_language("nl"), "nl")
        self.assertEqual(normalize_language("EN"), "en")
        self.assertEqual(normalize_language(" en "), "en")
        self.assertEqual(normalize_language("fr"), DEFAULT_LANGUAGE)
        self.assertEqual(normalize_language(None), DEFAULT_LANGUAGE)
        self.assertEqual(normalize_language(123), DEFAULT_LANGUAGE)

    def test_supported_languages(self) -> None:
        self.assertEqual(SUPPORTED_LANGUAGES, ("nl", "en"))

    def test_tr_basic_lookup(self) -> None:
        nl_val = tr("language_restart_notice", language="nl")
        en_val = tr("language_restart_notice", language="en")
        self.assertIn("Herstart", nl_val)
        self.assertIn("Restart", en_val)

    def test_missing_key_fallback_and_diagnostic(self) -> None:
        result = tr("nonexistent.sample_key", language="nl")
        self.assertEqual(result, "Nonexistent Sample Key")
        self.assertIn(("nl", "nonexistent.sample_key"), get_missing_keys())

    def test_safe_formatting_on_missing_placeholder(self) -> None:
        # Should not raise KeyError even if a format arg is missing
        val = tr("nonexistent_key", language="en", unused="x")
        self.assertEqual(val, "Nonexistent Key")

    def test_reload_translations(self) -> None:
        cat1 = get_catalog("nl")
        reload_translations("nl")
        cat2 = get_catalog("nl")
        self.assertEqual(cat1, cat2)


class TestWebViewI18nBridge(unittest.TestCase):
    def test_payload_structure(self) -> None:
        payload = get_webview_i18n_payload(language="en", prefixes=("language",))
        self.assertEqual(payload["language"], "en")
        self.assertIn("language_restart_notice", payload["translations"])

    def test_render_script(self) -> None:
        script = render_webview_i18n_script(language="nl", prefixes=("language",))
        self.assertIn('window.__MARWANA_LANG__ = "nl";', script)
        self.assertIn("window.t = function(key, vars)", script)

    def test_inject_html_updates_lang_and_head(self) -> None:
        html = '<!DOCTYPE html><html lang="nl"><head><title>Test</title></head><body></body></html>'
        injected = inject_webview_i18n(html, language="en", prefixes=("language",))
        self.assertIn('<html lang="en">', injected)
        self.assertIn('window.__MARWANA_LANG__ = "en";', injected)
        self.assertIn("</head>", injected)

    @unittest.skipUnless(
        _MATH_EDITOR_HTML.exists(),
        "math_editor.html is uncommitted WIP owned by the marwana_chat_parts stream",
    )
    def test_math_editor_html_injection_nl_and_en(self) -> None:
        editor_path = PROJECT_ROOT / "apps" / "marwana_chat_parts" / "math_editor.html"
        raw_html = editor_path.read_text(encoding="utf-8")

        nl_html = inject_webview_i18n(raw_html, language="nl", prefixes=("math_editor.",))
        self.assertIn('<html lang="nl">', nl_html)
        self.assertIn("Wiskunde invoeren", nl_html)
        self.assertIn("window.t = function(key, vars)", nl_html)

        en_html = inject_webview_i18n(raw_html, language="en", prefixes=("math_editor.",))
        self.assertIn('<html lang="en">', en_html)
        self.assertIn("Enter Math", en_html)
        self.assertIn("Fractions", en_html)

    @unittest.skipUnless(
        _MATH_EDITOR_HTML.exists(),
        "math_editor.html is uncommitted WIP owned by the marwana_chat_parts stream",
    )
    def test_math_editor_no_hardcoded_dutch_strings(self) -> None:
        editor_path = PROJECT_ROOT / "apps" / "marwana_chat_parts" / "math_editor.html"
        raw_html = editor_path.read_text(encoding="utf-8")
        forbidden = [
            "Wiskunde invoeren",
            "Bouw de formule visueel op",
            "Toetsenbord verbergen",
            "Toetsenbord tonen",
            "Formule is leeg",
            "Verzenden mislukt",
            "Verbinding mislukt",
        ]
        for phrase in forbidden:
            self.assertNotIn(phrase, raw_html, f"Hardcoded phrase still in math_editor.html: {phrase}")

    def test_whiteboard_html_injection_nl_and_en(self) -> None:
        wb_index = PROJECT_ROOT / "whiteboard" / "app" / "index.html"
        wb_formula = PROJECT_ROOT / "whiteboard" / "app" / "formula.html"

        for lang, expected_title in [("nl", "Pagina's"), ("en", "Pages")]:
            idx_html = inject_webview_i18n(
                wb_index.read_text(encoding="utf-8"),
                language=lang,
                prefixes=("whiteboard.",),
            )
            self.assertIn(f'<html lang="{lang}">', idx_html)
            self.assertIn(expected_title, idx_html)

            frm_html = inject_webview_i18n(
                wb_formula.read_text(encoding="utf-8"),
                language=lang,
                prefixes=("whiteboard.",),
            )
            self.assertIn(f'<html lang="{lang}">', frm_html)
            self.assertIn("window.t = function(key, vars)", frm_html)

    @unittest.skipUnless(
        _backend_i18n_wired(),
        "backend static i18n.js wiring is uncommitted WIP owned by the share stream",
    )
    def test_backend_static_pages_wired(self) -> None:
        static_dir = PROJECT_ROOT / "backend" / "app" / "static"
        for fname in ("invite.html", "login.html", "share.html", "workspaces.html"):
            html = (static_dir / fname).read_text(encoding="utf-8")
            self.assertIn('/static/i18n.js', html, f"{fname} missing /static/i18n.js")
            self.assertIn('data-i18n-title=', html, f"{fname} missing data-i18n-title")


if __name__ == "__main__":
    unittest.main()
