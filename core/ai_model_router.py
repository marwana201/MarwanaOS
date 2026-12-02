"""MarwanAI model router — picks the right local Ollama model per request.

Decisions are made per message, so a vision turn never "switches" the
assistant permanently: the next text-only message routes back to the
configured text mode automatically. The router never downloads models,
never silently substitutes a text model for a vision request, and
reports availability problems as user-safe reasons.
"""
from __future__ import annotations

from dataclasses import dataclass

# Estimated resident memory (weights + context headroom) per vision tag.
_VISION_RAM_MB = {
    "qwen3-vl:2b": 3072,
    "qwen3-vl:4b": 5120,
    "qwen3-vl:8b": 8192,
}
_DEFAULT_VISION_RAM_MB = 6144


@dataclass(frozen=True)
class RouteDecision:
    model: str | None
    mode_name: str
    vision: bool
    reason: str
    warning: str | None = None
    error: str | None = None      # user-safe; model is None when set


def _config_ai(config=None) -> dict:
    if config is not None:
        return config.get("ai", {}) if isinstance(config, dict) else {}
    try:
        from core.config import load_config
        return load_config().get("ai", {})
    except Exception:
        return {}


def _installed_models() -> tuple[dict, str | None]:
    """name -> capabilities, plus a user-safe error when Ollama is absent."""
    try:
        from core.ai_lab import ollama_models_detailed
        models = ollama_models_detailed()
    except Exception:
        models = []
    if models is None:
        return {}, "Ollama is niet bereikbaar."
    return {m["name"]: set(m.get("capabilities") or []) for m in models}, None


def _ram_available_mb() -> int | None:
    try:
        import psutil
        return int(psutil.virtual_memory().available / 1024 / 1024)
    except Exception:
        return None


def _mode_entries(models: dict) -> list[dict]:
    try:
        from core.ai_lab import MODEL_MODES
    except Exception:
        return []
    out = []
    for name, details in MODEL_MODES.items():
        model = details.get("model")
        caps = models.get(model, set())
        installed = model in models
        out.append({
            "mode": name, "model": model,
            "vision": bool(details.get("vision")),
            "installed": installed,
            "supports_vision": "vision" in caps,
        })
    return out


def _pick_vision_mode(entries: list[dict], preferred: str | None) -> dict | None:
    """Best installed vision-capable mode; prefers the configured choice."""
    vision_modes = [e for e in entries if e["vision"] and e["supports_vision"]
                    and e["installed"]]
    if not vision_modes:
        return None
    if preferred:
        for e in vision_modes:
            if e["mode"] == preferred:
                return e
    return vision_modes[0]


def route(message: str, images: list | None = None, *,
          mode_label: str | None = None, config: dict | None = None,
          ram_available_mb: int | None = None) -> RouteDecision:
    """Choose a model for one request.

    ``images`` is a list of prepared/encoded images (truthy = vision
    required). ``mode_label`` is the user's manual mode choice when set;
    otherwise the configured ``ai.last_mode`` applies for text.
    """
    ai = _config_ai(config)
    has_images = bool(images)
    models, ollama_error = _installed_models()
    if ollama_error:
        return RouteDecision(None, "", has_images, "ollama_unavailable",
                             error=ollama_error)
    entries = _mode_entries(models)

    if has_images:
        preferred = ai.get("vision_model") or ai.get("last_vision_mode")
        pick = _pick_vision_mode(entries, preferred)
        if pick is None:
            return RouteDecision(
                None, "", True, "vision_model_missing",
                error="Er is geen vision-model geïnstalleerd. "
                      "Installeer bijv. qwen3-vl:2b met Ollama.")
        need = _VISION_RAM_MB.get(pick["model"], _DEFAULT_VISION_RAM_MB)
        free = _ram_available_mb() if ram_available_mb is None else ram_available_mb
        if free is not None and free < need:
            return RouteDecision(
                None, pick["mode"], True, "insufficient_memory",
                error=f"Te weinig vrij geheugen voor {pick['model']} "
                      f"( Nodig ~{need} MB, vrij {free} MB).")
        warning = None
        manual = mode_label and mode_label != pick["mode"]
        if manual:
            warning = (f"Handmatig gekozen tekstmodus '{mode_label}' "
                       f"ondersteunt geen afbeeldingen; vision-model "
                       f"'{pick['mode']}' wordt gebruikt.")
        return RouteDecision(pick["model"], pick["mode"], True,
                             "vision_required", warning=warning)

    # Text-only: honour manual choice, then last_mode, then first mode.
    wanted = mode_label or ai.get("last_mode")
    by_name = {e["mode"]: e for e in entries}
    chosen = by_name.get(wanted)
    if chosen is None or not chosen["installed"]:
        # Fall back to any installed mode — same behaviour as before,
        # but prefer non-vision text modes for plain text.
        text_modes = [e for e in entries
                      if e["installed"] and not e["vision"]]
        chosen = (text_modes[0] if text_modes
                  else next((e for e in entries if e["installed"]), None))
        if chosen is None:
            return RouteDecision(None, wanted or "", False,
                                 "no_model_installed",
                                 error="Geen Ollama-model is geïnstalleerd.")
        reason = "fallback_mode"
    else:
        reason = "manual_mode" if mode_label else "configured_mode"
    return RouteDecision(chosen["model"], chosen["mode"], False, reason)


__all__ = ["RouteDecision", "route"]
