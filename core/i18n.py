"""JSON-backed translations with validation, caching, and safe fallbacks."""

from __future__ import annotations

import json
import logging
import threading
from typing import Any

from core.config import PROJECT_ROOT, load_config

logger = logging.getLogger("MarwanaOS.i18n")

SUPPORTED_LANGUAGES: tuple[str, ...] = ("nl", "en")
DEFAULT_LANGUAGE: str = "nl"

_cache_lock = threading.RLock()
_cache: dict[str, dict[str, str]] = {}
_missing_keys: set[tuple[str, str]] = set()


def normalize_language(language: Any) -> str:
    """Validate and normalize a language code to a supported language ('nl' or 'en')."""
    if not isinstance(language, str):
        return DEFAULT_LANGUAGE
    cleaned = language.strip().lower()
    if cleaned in SUPPORTED_LANGUAGES:
        return cleaned
    return DEFAULT_LANGUAGE


_lang_diag_logged = False


def get_active_language() -> str:
    """Return the currently configured language, validated against SUPPORTED_LANGUAGES."""
    global _lang_diag_logged
    try:
        cfg = load_config()
        lang = normalize_language(cfg.get("language", DEFAULT_LANGUAGE))
        if not _lang_diag_logged:
            _lang_diag_logged = True
            try:
                from core.config import config_file as _cf
                _cpath = str(_cf())
            except Exception:
                _cpath = "<unavailable>"
            try:
                import json as _j
                _raw = _j.loads(open(_cpath, encoding="utf-8").read())
                _filelang = _raw.get("language") if isinstance(_raw, dict) else "<non-dict>"
            except Exception as _e:
                _filelang = f"<read-error {_e!r}>"
            logger.info(
                "i18n diag: resolved language=%s raw_config_language=%r file_language=%r config_file=%s",
                lang, cfg.get("language"), _filelang, _cpath)
        return lang
    except Exception as exc:
        if not _lang_diag_logged:
            _lang_diag_logged = True
            logger.warning("i18n diag: language resolution failed: %r", exc)
        return DEFAULT_LANGUAGE


def _load_catalog_from_disk(language: str) -> dict[str, str]:
    path = PROJECT_ROOT / "locales" / f"{language}.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return {str(k): str(v) for k, v in raw.items()}
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Failed to load locale catalog '%s': %s", language, exc)
    return {}


def _catalog(language: str) -> dict[str, str]:
    lang = normalize_language(language)
    with _cache_lock:
        if lang not in _cache:
            _cache[lang] = _load_catalog_from_disk(lang)
        return _cache[lang]


def get_catalog(language: str | None = None) -> dict[str, str]:
    """Return a shallow copy of the translation catalog for the given or active language."""
    lang = normalize_language(language) if language is not None else get_active_language()
    return dict(_catalog(lang))


def reload_translations(language: str | None = None) -> None:
    """Clear cached translation catalogs so they are reloaded from disk on next access."""
    with _cache_lock:
        if language is None:
            _cache.clear()
        else:
            _cache.pop(normalize_language(language), None)


def get_missing_keys() -> set[tuple[str, str]]:
    """Return a copy of (language, key) pairs that were missing during lookup."""
    with _cache_lock:
        return set(_missing_keys)


def clear_missing_keys() -> None:
    """Reset recorded missing translation keys."""
    with _cache_lock:
        _missing_keys.clear()


def tr(key: str, language: str | None = None, **values: Any) -> str:
    """Translate `key` into `language` (or active config language) with safe formatting."""
    lang = normalize_language(language) if language is not None else get_active_language()
    primary = _catalog(lang)
    template = primary.get(key)

    if template is None:
        with _cache_lock:
            _missing_keys.add((lang, key))
        logger.debug("Missing translation key '%s' for language '%s'", key, lang)
        template = _catalog("en").get(key)

    if template is None:
        template = key.replace(".", " ").replace("_", " ").title()

    if not values:
        return template

    try:
        return template.format(**values)
    except (KeyError, ValueError, IndexError) as exc:
        logger.warning("Formatting error for key '%s' (%s): %s", key, lang, exc)
        return template
