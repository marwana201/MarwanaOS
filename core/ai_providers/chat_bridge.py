"""G3.5 — glue between the provider router and the chat/settings UIs.

Pure, UI-free helpers so the integration logic stays unit-testable:
request building, provider status labels, consent decisions and
user-safe route descriptions. No tkinter imports here.
"""
from __future__ import annotations

from core.ai_providers.base import ProviderRequest
from core.config import load_config


def cloud_config() -> dict:
    try:
        return load_config().get("ai", {}) or {}
    except Exception:
        return {}


def provider_mode() -> str:
    mode = cloud_config().get("provider_mode", "local_only")
    return mode if mode in ("local_only", "hybrid_auto", "cloud_only") \
        else "local_only"


def cloud_candidate(ai: dict | None = None) -> bool:
    """Cheap, network-free check: could this request POSSIBLY reach a
    cloud provider? Used to decide whether a consent prompt is needed —
    never a substitute for the real plan/budget/key gates."""
    ai = ai if ai is not None else cloud_config()
    if not ai.get("cloud_enabled"):
        return False
    if provider_mode() == "local_only":
        return False
    try:
        from core.ai_providers import secrets
        return secrets.key_status() == "connected"
    except Exception:
        return False


def plan_involves_cloud(plan) -> bool:
    """True when the plan's primary OR any fallback is a cloud target."""
    if plan is None:
        return False
    targets = ([plan.primary] if plan.primary else []) + list(
        plan.fallbacks or [])
    return any(t.provider == "gemini" for t in targets)


def build_provider_request(history: list, message: str,
                           images: list | None = None,
                           metadata: dict | None = None,
                           generation_options: dict | None = None,
                           timeout: float = 180.0,
                           system: str | None = None) -> ProviderRequest:
    """ProviderRequest from the chat's model-facing history.

    ``history`` items are already model-facing (attachments/digest
    applied by the caller). The final user turn is appended so the
    request is API-ordered for every provider.
    """
    msgs = []
    for item in history or []:
        if isinstance(item, dict) and item.get("role") in (
                "user", "assistant") and item.get("content"):
            msgs.append({"role": item["role"],
                         "content": item["content"]})
    msgs.append({"role": "user", "content": message or ""})
    return ProviderRequest(
        model="",               # router fills per-target
        messages=msgs,
        system=system,
        images=images,
        timeout=timeout,
        generation_options=generation_options,
        metadata=dict(metadata or {}))


def provider_label(provider: str | None, model: str | None) -> str:
    """Compact chat status label, e.g. '● Ollama · qwen3:1.7b'."""
    if provider == "gemini":
        return f"● Gemini · {model or 'cloud'}"
    if provider == "ollama":
        return f"● Ollama · {model or 'lokaal'}"
    return ""


def fallback_label(info: dict | None) -> str:
    """'↻ Teruggevallen op lokaal model' style message for the UI."""
    if not info:
        return ""
    to = (info or {}).get("to")
    if to == "ollama":
        return "↻ Teruggevallen op lokaal model"
    if to == "gemini":
        return "↻ Overgeschakeld naar Gemini"
    return ""


def route_error_text(plan) -> str:
    """User-safe explanation when a plan has no usable provider."""
    if plan is not None and plan.error:
        return plan.error
    diag = (plan.diagnostics if plan else {}) or {}
    if diag.get("cloud_reason") == "no_consent":
        return ("Cloud_AI is ingeschakeld maar er is geen toestemming "
                "gegeven voor deze request.")
    return "Geen AI-provider beschikbaar."


def vision_cloud_possible(ai: dict | None = None) -> bool:
    """G3.6: could a request WITH images reach cloud vision?

    Cheap, network-free pre-check used when the local vision router has
    no model — decides whether the send path may continue to provider
    planning (which re-checks consent/budget/key for real). Never a
    substitute for those gates.
    """
    ai = ai if ai is not None else cloud_config()
    if not ai.get("cloud_enabled") or not ai.get("cloud_vision"):
        return False
    if ai.get("provider_mode", "local_only") not in (
            "hybrid_auto", "cloud_only"):
        return False
    try:
        from core.ai_providers import secrets
        return secrets.key_status() == "connected"
    except Exception:
        return False


def cloud_consent_text(has_images: bool = False) -> str:
    """Consent-dialog body; explicitly names image upload when relevant."""
    base = ("Deze request kan via Google Gemini (cloud) lopen.\n\n"
            "Je vraag en de recente context worden dan naar een "
            "externe dienst gestuurd.")
    if has_images:
        base += ("\nDe bijgevoegde afbeelding(en) worden ter analyse "
                 "naar Google verzonden.")
    else:
        base += (" Afbeeldingen blijven lokaal "
                 "tenzij cloud-vision is ingeschakeld.")
    return base + "\n\nLokaal (Ollama) blijft altijd beschikbaar."


def verify_math_answer(message: str, answer: str,
                       provider: str | None) -> dict | None:
    """G3.6: independent Math Verifier pass for provider-path answers.

    The local Ollama path verifies inline inside ``ollama_chat_stream``;
    cloud answers bypass that code path, so the check runs here once the
    answer is complete — BEFORE it is persisted. A Gemini answer is
    NEVER assumed mathematically correct: this is the same independent
    verifier, producing the same badge/diagnostics contract.

    Returns ``{"badge", "diagnostics", "status", "verified"}`` or None
    when verification does not apply / fails.
    """
    if provider != "gemini" or not answer:
        return None
    try:
        from core.math_verifier import (
            VerificationStatus, verify_math_response)
        result = verify_math_response(message or "", answer)
    except Exception:
        return None
    if result is None:
        return None
    badge = ""
    if result.status == VerificationStatus.INCORRECT:
        badge = (
            f"\n\n---\n> **Math Verifier (Correctie):** "
            f"Onafhankelijke controle toont een afwijking. "
            f"Verwacht: **{result.expected}** (gevonden: {result.found}). "
            f"{result.details}")
    elif result.status == VerificationStatus.VERIFIED:
        badge = (
            f"\n\n---\n> **Math Verifier:** ✓ "
            f"Onafhankelijk gecontroleerd ({result.topic}: "
            f"{result.expected}).")
    return {
        "badge": badge,
        "diagnostics": result.to_diagnostics_string(),
        "status": result.status.value,
        "verified": result.status == VerificationStatus.VERIFIED,
    }


# G3.5.2 — in-chat provider selection. The chat selector writes
# ``provider_mode`` directly: ONE source of truth shared with Settings.
#   "Lokaal"      -> local_only   (Ollama, never cloud)
#   "Cloud"       -> cloud_only   (Gemini or a CLEAR gate error — never
#                                  a silent local answer)
#   "Automatisch" -> hybrid_auto  (existing intelligent routing)
PROVIDER_CHOICES = {
    "Lokaal": "local_only",
    "Cloud": "cloud_only",
    "Automatisch": "hybrid_auto",
}
_MODE_TO_CHOICE = {v: k for k, v in PROVIDER_CHOICES.items()}


def provider_choice_label(mode: str | None) -> str:
    return _MODE_TO_CHOICE.get(mode or "", "Automatisch")


def apply_provider_choice(choice: str,
                          config: dict | None = None) -> dict:
    """Persist the chat provider selection into ``ai.provider_mode``.

    Returns the config dict (mutated). Unknown choices are ignored —
    the current mode is never clobbered by a bad UI value.
    """
    mode = PROVIDER_CHOICES.get(choice)
    if mode is None:
        return config if config is not None else load_config()
    cfg = config if config is not None else load_config()
    cfg.setdefault("ai", {})["provider_mode"] = mode
    return cfg


def cloud_model_menu_values(ai: dict | None = None,
                            discovered: list | None = None,
                            names: dict | None = None) -> list:
    """Compact cloud-model menu: "— geen —", favorites, stored model,
    up to 3 recommendations, discovered models, "Meer modellen…".

    ``discovered``/``names`` come from GeminiProvider.list_models();
    ``names`` maps display->api for selection persistence. Returns
    (values, names) where names covers every selectable value.
    """
    from core import ai_catalog
    ai = ai if ai is not None else cloud_config()
    names = dict(names or {})
    values = []

    def _add(display, api):
        if display and display not in values:
            values.append(display)
            if api:
                names[display] = api

    # G3.5.2-EXTRA: classify raw discovery — ONLY chat-compatible
    # models (streaming generateContent/streamGenerateContent, text
    # chat I/O) may appear in the selector. Agents, media models and
    # non-streaming entries are never selectable here.
    chat = ai_catalog.classify_gemini(discovered or [])["chat"]
    chat_apis = {e.get("name") for e in chat}

    stored_api = ai.get("cloud_model") or ""
    stored_disp = ai.get("cloud_model_display") or ""
    if stored_api:
        _add(stored_disp or stored_api, stored_api)
    # favorites first (explicit user preference) — chat-compatible only
    for fav in ai_catalog.get_favorites(ai):
        if fav.startswith("gemini:"):
            api = fav.split(":", 1)[1]
            if api not in chat_apis:
                continue
            disp = next(
                (e.get("display") or e.get("name") for e in chat
                 if e.get("name") == api), api)
            _add(disp, api)
    # recommendations: at most 3 — verified-free first, non-preview,
    # flash family; capabilities never invented.
    for e in ai_catalog.recommended_chat(chat, 3):
        _add(e.get("display") or e.get("name"), e.get("name"))
    # remaining chat-compatible models, deterministic order
    rec_apis = {e.get("name")
                for e in ai_catalog.recommended_chat(chat, 3)}
    rest = sorted(
        (e for e in chat if e.get("name") not in rec_apis),
        key=lambda e: e.get("name") or "")
    for e in rest:
        _add(e.get("display") or e.get("name"), e.get("name"))
    values = (["— geen —"] + values + ["Meer modellen…"])
    return values, names


def plan_for_chat(message: str, images: list | None = None,
                  prefer_cloud: bool = False,
                  ask_consent=None,
                  config: dict | None = None):
    """Full G3.5 routing decision for one chat message.

    1. Plans with hypothetical consent to detect whether cloud COULD
       be involved at all.
    2. If it could, asks ``ask_consent()`` (UI callback) — but only when
       ``cloud_ask_before`` is on; otherwise consent is implicit.
    3. On decline, re-plans without consent so cloud targets vanish.

    Returns ``(plan, consent_given)``. ``plan`` may be None when the
    provider mode is local_only or an error occurred — callers then use
    the legacy local path.
    """
    from core.ai_providers import router
    ai = (config or {}).get("ai", {}) if isinstance(config, dict) \
        else cloud_config()
    if ai.get("provider_mode", "local_only") not in (
            "hybrid_auto", "cloud_only"):
        return None, False
    cfg = config if config is not None else None
    probe = router.plan_request(
        message=message, images=images,
        metadata={"cloud_consent": True}, config=cfg,
        prefer_cloud=prefer_cloud)
    if not plan_involves_cloud(probe):
        return probe, False
    consent = True
    # G3.5.3: standing consent (explicitly granted once, revocable in
    # Settings) skips the per-request dialog. It never bypasses any
    # other gate — consent is still required, just remembered.
    persistent = bool(ai.get("cloud_consent_persistent"))
    if not persistent and ai.get("cloud_ask_before", True) \
            and ask_consent is not None:
        consent = bool(ask_consent())
    if not consent:
        probe = router.plan_request(
            message=message, images=images,
            metadata={"cloud_consent": False}, config=cfg,
            prefer_cloud=False)
        return probe, False
    return probe, True


def cloud_picker_visible(provider_label: str | None) -> bool:
    """G3.5.3: the cloud-model picker is only relevant for Cloud and
    Automatisch — hidden entirely under Lokaal."""
    return provider_label in ("Cloud", "Automatisch")


def usage_line() -> str:
    """One-line cloud usage summary for Settings (counts only)."""
    try:
        from core.ai_providers import budget
        s = budget.usage_summary()
        parts = [f"Vandaag: {s['today_requests']} requests"]
        if s["month_cost_usd"]:
            parts.append(f"Kosten deze maand (geschat): "
                         f"${s['month_cost_usd']:.4f}")
        if s["month_unpriced_requests"]:
            parts.append(f"{s['month_unpriced_requests']}x gebruik "
                         f"onbekend (unpriced)")
        return " · ".join(parts)
    except Exception:
        return ""


__all__ = [
    "cloud_config", "provider_mode", "cloud_candidate",
    "plan_involves_cloud", "plan_for_chat", "build_provider_request",
    "provider_label", "fallback_label", "route_error_text",
    "cloud_picker_visible",
    "usage_line", "vision_cloud_possible", "cloud_consent_text",
    "verify_math_answer", "PROVIDER_CHOICES", "provider_choice_label",
    "apply_provider_choice", "cloud_model_menu_values",
]
