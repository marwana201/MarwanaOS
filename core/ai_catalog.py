"""G3.5.1 — model catalog & provider-status helpers (pure logic).

UI-free so the catalog rules stay unit-testable. No invented
benchmarks: categories derive from model NAME tokens, reported size and
Ollama-reported capabilities only. Cloud pricing is NEVER asserted —
``free_tier`` is always "unknown" unless verified externally.
"""
from __future__ import annotations

# ---------------------------------------------------------------------
# Local (Ollama) catalog
# ---------------------------------------------------------------------

# Hardware reference: Samsung Galaxy Book4 Edge, Snapdragon X Plus,
# 16 GB RAM, Windows ARM64. Models above ~9 GB are flagged as heavy —
# they may not fit comfortably alongside the OS and apps.
HW_TOTAL_RAM_GB = 16
RAM_WARNING_GB = 9.0

_CODE_HINTS = ("coder", "code", "deepseek-coder", "codellama", "starcoder")
_FAST_HINTS = ("0.5b", "1b", "1.5b", "2b", "3b", "mini", "lite", "flash")
_POWER_HINTS = ("7b", "8b", "14b", "32b", "70b", "405b", "pro", "max")

CATEGORIES = ("snel", "standaard", "krachtig", "vision", "code")


def _size_gb(size_bytes) -> float:
    try:
        return (size_bytes or 0) / (1024 ** 3)
    except (TypeError, ValueError):
        return 0.0


def categorize_local(model: dict) -> list:
    """Return the catalog categories a local model belongs to.

    ``model`` is an ``ollama_models_detailed`` entry: name, size,
    capabilities. A model can be in several categories (e.g. a vision
    coder).
    """
    name = (model.get("name") or "").lower()
    caps = set(model.get("capabilities") or [])
    cats = []
    if "vision" in caps or "vl" in name:
        cats.append("vision")
    if any(h in name for h in _CODE_HINTS):
        cats.append("code")
    size_gb = _size_gb(model.get("size"))
    if any(h in name for h in _POWER_HINTS) or size_gb >= 6.0:
        cats.append("krachtig")
    elif size_gb <= 2.5 or any(h in name for h in _FAST_HINTS):
        cats.append("snel")
    else:
        cats.append("standaard")
    if not cats:
        cats.append("standaard")
    return cats


def local_entry(model: dict) -> dict:
    """Normalized catalog entry for one installed Ollama model."""
    name = model.get("name") or ""
    size_gb = _size_gb(model.get("size"))
    caps = sorted(set(model.get("capabilities") or []))
    return {
        "provider": "ollama",
        "name": name,
        "display": name.split(":")[0],
        "size_gb": round(size_gb, 1),
        "size_mb": round((model.get("size") or 0) / 1024 / 1024),
        "capabilities": caps,
        "vision": "vision" in caps,
        "categories": categorize_local(model),
        "ram_warning": size_gb > RAM_WARNING_GB,
        "context_tokens": None,      # Ollama does not report it via /api/tags
        "available": True,           # it IS installed
    }


def local_catalog(models: list | None) -> list:
    return [local_entry(m) for m in (models or []) if m.get("name")]


def recommended_local(models: list | None) -> dict:
    """Pick ONE recommended model per category — deterministic, from
    installed models only. Never invents availability."""
    entries = local_catalog(models)
    out = {}
    for cat in CATEGORIES:
        candidates = [e for e in entries if cat in e["categories"]]
        if not candidates:
            continue
        # prefer smallest suitable model (fits 16 GB), then name order
        candidates.sort(key=lambda e: (e["size_gb"], e["name"]))
        out[cat] = candidates[0]["name"]
    return out


# ---------------------------------------------------------------------
# Cloud (Gemini) catalog
# ---------------------------------------------------------------------

# Verified free-tier table (Google AI Studio pricing, checked Nov 2026
# — see docs/marwanai_g3_providers.md). Only these IDs are KNOWN free;
# everything else is "paid" (known paid families) or "unknown".
# A model appearing in /models discovery is NEVER proof of free access.
GEMINI_FREE_TIER = {
    "gemini-3.8-flash": "free",
    "gemini-3.5-flash-lite": "free",
    "gemini-3.6-flash": "free",
    "gemini-3.1-flash-lite": "free",
}
# Name families that require billing per the official pricing page.
_GEMINI_PAID_HINTS = ("gemini-4", "pro", "image", "veo", "lyria",
                      "omni", "robotics")


def gemini_free_tier(name: str) -> str:
    """'free' | 'paid' | 'unknown' — conservative, table-first."""
    n = (name or "").lower()
    if n in GEMINI_FREE_TIER:
        return GEMINI_FREE_TIER[n]
    if any(h in n for h in _GEMINI_PAID_HINTS):
        return "paid"
    return "unknown"


_AGENT_HINTS = ("live", "robotics", "computer-use", "agent", "aqa",
                "deep-research", "antigravity")
_MEDIA_HINTS = ("image", "veo", "lyria", "omni", "tts", "transcribe",
                "embed", "banana")
_EXPERIMENTAL_HINTS = ("preview", "experimental", "exp-")


def classify_gemini(models: list | None) -> dict:
    """Classify raw Gemini discovery into functional categories.

    Input: ``ModelInfo`` objects (or dicts with the same attributes)
    from ``GeminiProvider.list_models`` — already filtered to
    generation-capable models, but classification re-checks streaming
    because MarwanAI's adapter REQUIRES ``streamGenerateContent``.

    Returns ``{"chat": [...], "vision": [...], "experimenteer": [...],
    "gemma": [...], "agents": [...], "media": [...], "overig": [...]}``
    plus ``"all"`` — deduplicated by canonical API id. Chat entries are
    the ONLY ones eligible for the chat model selector.
    """
    out = {"chat": [], "vision": [], "experimenteel": [], "gemma": [],
           "agents": [], "media": [], "overig": [], "all": []}
    seen = set()
    for m in models or []:
        name = getattr(m, "name", "") or (
            m.get("name") if isinstance(m, dict) else "") or ""
        if not name or name in seen:
            continue
        seen.add(name)
        low = name.lower()
        streaming = bool(getattr(m, "supports_streaming", False))
        vision = bool(getattr(m, "supports_vision", False))
        e = cloud_entry(m)
        e["free_tier"] = gemini_free_tier(name)
        e["preview"] = any(h in low for h in _EXPERIMENTAL_HINTS)
        e["gemma"] = "gemma" in low
        cats = set(e.get("categories") or [])
        if any(h in low for h in _AGENT_HINTS):
            e["categories"] = sorted(cats | {"agents"})
            out["agents"].append(e)
            out["all"].append(e)
            continue
        if any(h in low for h in _MEDIA_HINTS):
            e["categories"] = sorted(cats | {"media"})
            out["media"].append(e)
            out["all"].append(e)
            continue
        if not streaming:
            e["categories"] = sorted(cats | {"overig"})
            out["overig"].append(e)
            out["all"].append(e)
            continue
        # Chat-compatible: streaming generation confirmed.
        e["categories"] = sorted(cats | {"chat"})
        out["chat"].append(e)
        out["all"].append(e)
        if vision:
            out["vision"].append(e)
        if e["preview"]:
            out["experimenteel"].append(e)
            e["categories"] = sorted(set(e["categories"]) | {"experimenteel"})
        if e["gemma"]:
            out["gemma"].append(e)
            e["categories"] = sorted(set(e["categories"]) | {"gemma"})
    return out


def recommended_chat(chat_entries: list, n: int = 3) -> list:
    """Top-N recommended chat models — deterministic, capability-based.

    Order: verified-free first, non-preview, 'flash' family, then
    canonical name. Models with unknown capabilities are NEVER
    auto-recommended beyond this ordering — nothing is invented.
    """
    def score(e):
        low = (e.get("name") or "").lower()
        return (0 if e.get("free_tier") == "free" else 1,
                1 if e.get("preview") else 0,
                0 if "flash" in low else 1,
                e.get("name") or "")
    return sorted(chat_entries or [], key=score)[:n]


def cloud_entry(model_info) -> dict:
    """Normalized entry from a ``ModelInfo`` (gemini.list_models)."""
    name = getattr(model_info, "name", "") or ""
    vision = bool(getattr(model_info, "supports_vision", False))
    streaming = bool(getattr(model_info, "supports_streaming", False))
    cats = ["snel"] if "lite" in name.lower() or "flash" in name.lower() \
        else ["krachtig"]
    if vision:
        cats.append("vision")
    return {
        "provider": "gemini",
        "name": name,
        "display": getattr(model_info, "display_name", "") or name,
        "size_gb": None,
        "size_mb": None,
        "capabilities": (["vision"] if vision else []) +
                        (["streaming"] if streaming else []),
        "vision": vision,
        "categories": cats,
        "ram_warning": False,
        "context_tokens": getattr(model_info, "context_tokens", None),
        "available": True,           # listed by the API
        # Pricing is account/project dependent; only the verified table
        # above may claim 'free' — discovery alone proves nothing.
        "free_tier": gemini_free_tier(name),
    }


def cloud_catalog(models: list | None) -> list:
    return [cloud_entry(m) for m in (models or [])]


# ---------------------------------------------------------------------
# Unified filtering / favorites
# ---------------------------------------------------------------------

def filter_catalog(entries: list, *, query: str = "",
                   provider: str | None = None,
                   category: str | None = None,
                   vision_only: bool = False,
                   sort: str = "name") -> list:
    q = (query or "").strip().lower()
    out = []
    for e in entries or []:
        if provider and e.get("provider") != provider:
            continue
        if category and category not in (e.get("categories") or []):
            continue
        if vision_only and not e.get("vision"):
            continue
        if q and q not in (e.get("name") or "").lower() \
                and q not in (e.get("display") or "").lower():
            continue
        out.append(e)
    if sort == "size":
        out.sort(key=lambda e: (e.get("size_gb") is None,
                                e.get("size_gb") or 0,
                                e.get("name") or ""))
    else:
        out.sort(key=lambda e: (e.get("provider") or "",
                                e.get("name") or ""))
    return out


def get_favorites(ai: dict | None) -> list:
    favs = (ai or {}).get("favorite_models")
    return [f for f in favs if isinstance(f, str)] if isinstance(
        favs, list) else []


def toggle_favorite(ai: dict, provider: str, name: str) -> bool:
    """Toggle ``provider:name`` in ai.favorite_models.

    Mutates and returns the dict; caller persists via save_config.
    Returns True when the entry is now a favorite.
    """
    key = f"{provider}:{name}"
    favs = get_favorites(ai)
    if key in favs:
        favs.remove(key)
    else:
        favs.append(key)
    ai["favorite_models"] = favs
    return key in favs


def is_favorite(ai: dict | None, provider: str, name: str) -> bool:
    return f"{provider}:{name}" in get_favorites(ai)


def cloud_model_choice(display: str, names: dict,
                       empty_labels=("— geen —", "Automatisch")
                       ) -> tuple[str, str]:
    """Map a menu display label to ``(api_name, display_name)``.

    ``names`` is the display->api map built from model discovery.
    Empty/auto labels yield ``("", "")``. An unknown display is kept
    as the API name (never silently mapped to something else) and the
    stored display falls back to the API name.
    """
    if display in empty_labels:
        return "", ""
    api = names.get(display, display)
    stored_display = display if display in names else api
    return api, stored_display


# ---------------------------------------------------------------------
# Provider status snapshot (single source for UI + chat badge)
# ---------------------------------------------------------------------

def provider_status_snapshot(ai: dict | None = None,
                             local_connected: bool | None = None,
                             key_status: str | None = None,
                             last_check: str | None = None) -> dict:
    """Distinguish SELECTED provider, PREFERRED mode and what the
    router would do — never conflated.

    ``local_connected``/``key_status`` are injected by the caller
    (network/DPAPI checks stay out of this pure function). ``None``
    means 'not checked'.
    """
    ai = ai if ai is not None else {}
    mode = ai.get("provider_mode")
    if mode not in ("local_only", "hybrid_auto", "cloud_only"):
        mode = "local_only"
    cloud_on = bool(ai.get("cloud_enabled"))
    cloud_ready = cloud_on and key_status == "connected"
    # What a plain text request would route to RIGHT NOW (no consent —
    # consent is per-request, so 'would involve cloud' is the honest
    # answer for hybrid).
    if mode == "cloud_only":
        effective = "gemini" if cloud_on else "none"
    elif mode == "hybrid_auto":
        effective = "gemini?" if cloud_ready else "ollama"
    else:
        effective = "ollama"
    return {
        "mode": mode,
        "cloud_enabled": cloud_on,
        "local_connected": local_connected,
        "key_status": key_status,
        "cloud_ready": cloud_ready,
        "cloud_model": ai.get("cloud_model") or "",
        "cloud_model_display": ai.get("cloud_model_display") or "",
        "local_mode": ai.get("last_mode") or "",
        "effective_provider": effective,
        "last_check": last_check,
    }


__all__ = [
    "HW_TOTAL_RAM_GB", "RAM_WARNING_GB", "CATEGORIES",
    "categorize_local", "local_entry", "local_catalog",
    "recommended_local", "cloud_entry", "cloud_catalog",
    "filter_catalog", "get_favorites", "toggle_favorite",
    "is_favorite", "provider_status_snapshot", "cloud_model_choice",
]
