"""JSON-backed translations; missing labels fall back safely."""
import json
from core.config import PROJECT_ROOT, load_config
_cache = {}
def _catalog(language):
    if language not in _cache:
        try: _cache[language] = json.loads((PROJECT_ROOT / "locales" / f"{language}.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError): _cache[language] = {}
    return _cache[language]
def tr(key, language=None, **values):
    language = language or load_config().get("language", "nl")
    return (_catalog(language).get(key) or _catalog("en").get(key) or key.replace(".", " ").title()).format(**values)
def missing_keys():
    en, nl = _catalog("en"), _catalog("nl")
    return {"nl": sorted(set(en)-set(nl)), "en": sorted(set(nl)-set(en))}
