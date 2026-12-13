"""Reusable localization bridge for HTML/JavaScript WebViews in MarwanaOS.

Provides a lightweight mechanism for Python-hosted WebViews (e.g. Math Editor,
Whiteboard, Formula Editor) to receive the active language and translated strings
from the central `core.i18n` catalogs without duplicating locale files.
"""

from __future__ import annotations

import json
import re
from typing import Iterable

from core.i18n import get_active_language, get_catalog, normalize_language


def get_webview_i18n_payload(
    language: str | None = None,
    prefixes: Iterable[str] | None = None,
) -> dict[str, object]:
    """Return a JSON-serializable payload with `language` and `translations`."""
    lang = normalize_language(language) if language is not None else get_active_language()
    catalog = get_catalog(lang)
    if prefixes is not None:
        prefix_tuple = tuple(prefixes)
        catalog = {k: v for k, v in catalog.items() if k.startswith(prefix_tuple)}
    return {
        "language": lang,
        "translations": catalog,
    }


def render_webview_i18n_script(
    language: str | None = None,
    prefixes: Iterable[str] | None = None,
) -> str:
    """Render an inline `<script>` tag that exposes `window.__MARWANA_LANG__`,
    `window.__MARWANA_I18N__`, and `window.t(key, vars)` in JavaScript.
    """
    payload = get_webview_i18n_payload(language=language, prefixes=prefixes)
    lang_json = json.dumps(payload["language"])
    catalog_json = json.dumps(payload["translations"], ensure_ascii=False)

    return (
        "<script>\n"
        f"window.__MARWANA_LANG__ = {lang_json};\n"
        f"window.__MARWANA_I18N__ = {catalog_json};\n"
        "document.documentElement.lang = window.__MARWANA_LANG__;\n"
        "window.t = function(key, vars) {\n"
        "  var dict = window.__MARWANA_I18N__ || {};\n"
        "  var text = Object.prototype.hasOwnProperty.call(dict, key) ? dict[key] : key;\n"
        "  if (vars && typeof vars === 'object') {\n"
        "    text = text.replace(/\\{([a-zA-Z0-9_]+)\\}/g, function(m, k) {\n"
        "      return Object.prototype.hasOwnProperty.call(vars, k) ? String(vars[k]) : m;\n"
        "    });\n"
        "  }\n"
        "  return text;\n"
        "};\n"
        "</script>"
    )


def inject_webview_i18n(
    html: str,
    language: str | None = None,
    prefixes: Iterable[str] | None = None,
) -> str:
    """Inject the WebView i18n script into an HTML document and update `<html lang=...>`."""
    lang = normalize_language(language) if language is not None else get_active_language()
    script = render_webview_i18n_script(language=lang, prefixes=prefixes)

    # Update <html lang="..."> if present
    updated = re.sub(
        r'(<html\b[^>]*\blang\s*=\s*["\'])[^"\']*(["\'])',
        rf"\g<1>{lang}\g<2>",
        html,
        count=1,
        flags=re.IGNORECASE,
    )

    if "</head>" in updated:
        return updated.replace("</head>", f"{script}\n</head>", 1)
    if "</body>" in updated:
        return updated.replace("</body>", f"{script}\n</body>", 1)
    return script + "\n" + updated
