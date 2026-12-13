"""G3.3 — provider router & automatic fallback.

Two halves:

``plan_request()`` — deterministic, explainable provider selection.
No arbitrary complexity scores: the decision table is

    local_only   -> Ollama, always
    cloud_only   -> Gemini, always, never falls back
    hybrid_auto  -> Ollama preferred; Gemini only when the user
                    enabled cloud AND consented for this request
                    (``metadata["cloud_consent"]``), the task needs it
                    (local unavailable / RAM / opted-in vision) and
                    budget gates pass. Vision stays local by default.

``stream()`` — executes a plan: up to two cloud-side retries with
bounded backoff for transient errors, then at most one fallback hop.
Hard rules (enforced here, not by callers):

  * ``user_cancel`` never retries and never falls back.
  * ``consent_required`` / ``budget_exceeded`` / ``auth`` never fall
    back — privacy and cost guards are structural, not advisory.
  * Once a provider has emitted visible ``chunk`` events the router
    does NOT silently restart with a second full answer: the request
    terminates with an honest error instead (partial answer stays
    visible, marked incomplete by the message).
  * Fallback only happens on errors BEFORE the first visible token.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from core import ai_model_router
from core.ai_providers import budget
from core.ai_providers.base import ProviderError, ProviderRequest
from core.config import load_config

MODES = ("local_only", "hybrid_auto", "cloud_only")

# Transient, retryable cloud failures -> bounded backoff retries.
RETRYABLE = {"rate_limit", "server", "timeout", "network"}
# These categories must NEVER trigger fallback or retry. Note:
# "unavailable" is deliberately NOT here — a cloud provider that turns
# out unavailable mid-request SHOULD fall back to local in hybrid_auto.
NEVER_FALLBACK = {"user_cancel", "consent_required", "budget_exceeded",
                  "auth", "truncated"}
MAX_PROVIDER_RETRIES = 2
BACKOFF_SECONDS = (1.0, 2.0)


@dataclass(frozen=True)
class ProviderTarget:
    provider: str          # "ollama" | "gemini"
    model: str
    reason: str            # explainable route reason


@dataclass
class RoutePlan:
    mode: str
    primary: ProviderTarget | None
    fallbacks: list = field(default_factory=list)
    diagnostics: dict = field(default_factory=dict)
    error: str | None = None   # user-safe; set when no target exists


def _ai_cfg(config: dict | None) -> dict:
    if config is not None:
        return config.get("ai", {}) if isinstance(config, dict) else {}
    try:
        return load_config().get("ai", {}) or {}
    except Exception:
        return {}


def _cloud_consent(metadata: dict | None) -> bool:
    return bool((metadata or {}).get("cloud_consent"))


def local_target(message: str, images: list | None,
                 config: dict | None) -> tuple[ProviderTarget | None,
                                                str]:
    """Resolve the local Ollama target via the existing G2 model router.

    Returns (target, reason). ``reason`` is a machine string; the
    user-facing text lives on ``ai_model_router.RouteDecision.error``.
    """
    try:
        decision = ai_model_router.route(
            message or "", images, config=config)
    except Exception:
        return None, "router_error"
    if decision.error or not decision.model:
        return None, decision.reason or "local_unavailable"
    return ProviderTarget("ollama", decision.model,
                          f"local_{decision.reason}"), ""


def cloud_target(images: list | None, metadata: dict | None,
                 config: dict | None) -> tuple[ProviderTarget | None,
                                                str]:
    """Resolve the Gemini target — gates evaluated WITHOUT network.

    Returns (target, reason). ``reason`` is '' when usable; otherwise a
    machine string explaining why cloud is not an option.
    """
    ai = _ai_cfg(config)
    if not ai.get("cloud_enabled"):
        return None, "cloud_disabled"
    if not _cloud_consent(metadata):
        return None, "no_consent"
    model = (ai.get("cloud_model") or "").strip()
    if not model:
        return None, "no_cloud_model"
    # G3.5.2-EXTRA: strict free-only mode — only models on the verified
    # free-tier table may be used; 'paid'/'unknown' are blocked.
    if ai.get("cloud_free_tier_only"):
        try:
            from core.ai_catalog import gemini_free_tier
            if gemini_free_tier(model) != "free":
                return None, "cloud_model_not_free"
        except Exception:
            return None, "cloud_model_not_free"
    if images:
        if not ai.get("cloud_vision"):
            return None, "cloud_vision_disabled"
        # The selected model must actually accept image input — checked
        # against discovery-recorded capabilities / name heuristic,
        # never assumed (G3.6).
        try:
            from core.ai_providers.gemini import model_supports_vision
            vision_ok = model_supports_vision(model, ai)
        except Exception:
            vision_ok = False
        if not vision_ok:
            return None, "cloud_model_no_vision"
    try:
        ok, _reason = budget.check_request()
    except Exception:
        ok = False
    if not ok:
        return None, "budget_or_limit"
    return ProviderTarget("gemini", model, "cloud_selected"), ""


def plan_request(*, message: str = "", images: list | None = None,
                 metadata: dict | None = None,
                 config: dict | None = None,
                 mode: str | None = None,
                 prefer_cloud: bool = False) -> RoutePlan:
    """Deterministic provider plan for one request."""
    ai = _ai_cfg(config)
    mode = mode or ai.get("provider_mode") or "local_only"
    if mode not in MODES:
        mode = "local_only"
    has_images = bool(images)
    diag = {
        "mode": mode,
        "vision": has_images,
        "consent": _cloud_consent(metadata),
        "prefer_cloud": bool(prefer_cloud),
    }

    if mode == "local_only":
        target, reason = local_target(message, images, config)
        diag["local_reason"] = reason or (target.reason if target else "")
        if target is None:
            return RoutePlan(mode, None, diagnostics=diag,
                             error="Geen lokaal model beschikbaar.")
        return RoutePlan(mode, target, diagnostics=diag)

    if mode == "cloud_only":
        # Always hand the request to Gemini; the provider itself yields
        # the precise gate error (consent/budget/key). No fallback.
        ai_model = (ai.get("cloud_model") or "").strip()
        target = ProviderTarget("gemini", ai_model, "cloud_only")
        diag["cloud_reason"] = "cloud_only"
        if ai.get("cloud_free_tier_only"):
            try:
                from core.ai_catalog import gemini_free_tier
                free_ok = gemini_free_tier(ai_model) == "free"
            except Exception:
                free_ok = False
            if not free_ok:
                diag["cloud_reason"] = "cloud_model_not_free"
                return RoutePlan(
                    mode, None, diagnostics=diag,
                    error="Geselecteerd cloudmodel is niet bevestigd "
                          "gratis (free-tier-only staat aan).")
        return RoutePlan(mode, target, diagnostics=diag)

    # hybrid_auto -----------------------------------------------------
    local, local_reason = local_target(message, images, config)
    cloud, cloud_reason = cloud_target(images, metadata, config)
    diag["local_reason"] = local_reason or (
        local.reason if local else "")
    diag["cloud_reason"] = cloud_reason or (
        cloud.reason if cloud else "")

    if prefer_cloud and cloud is not None:
        primary, fb = cloud, ([local] if local else [])
        diag["route_reason"] = "user_preference_cloud"
    elif local is not None:
        primary = local
        fb = [cloud] if cloud is not None else []
        diag["route_reason"] = "local_default"
    elif cloud is not None:
        primary, fb = cloud, []
        diag["route_reason"] = "local_unavailable_cloud"
    else:
        diag["route_reason"] = "no_provider"
        return RoutePlan(mode, None, diagnostics=diag,
                         error="Geen AI-provider beschikbaar "
                               "(lokaal en cloud).")

    if primary.provider == "gemini":
        diag["route_reason"] += "_gemini"
    plan = RoutePlan(mode, primary, fallbacks=fb, diagnostics=diag)
    plan.diagnostics["primary_provider"] = primary.provider
    plan.diagnostics["primary_model"] = primary.model
    plan.diagnostics["fallback_provider"] = (
        fb[0].provider if fb else None)
    return plan


# ---------------------------------------------------------------------
# Execution: retries + fallback
# ---------------------------------------------------------------------

def default_providers() -> dict:
    from core.ai_providers.gemini import GeminiProvider
    from core.ai_providers.local_ollama import OllamaProvider
    return {"ollama": OllamaProvider(), "gemini": GeminiProvider()}


def request_for(target: ProviderTarget,
                template: ProviderRequest) -> ProviderRequest:
    """Clone the template request for a different provider/model."""
    return ProviderRequest(
        model=target.model,
        messages=list(template.messages or []),
        system=template.system,
        images=template.images,
        max_tokens=template.max_tokens,
        timeout=template.timeout,
        temperature=template.temperature,
        top_p=template.top_p,
        think=template.think,
        generation_options=template.generation_options,
        metadata=dict(template.metadata or {}),
    )


def _cancelled(cancel_event) -> bool:
    return cancel_event is not None and cancel_event.is_set()


def _sleep_backoff(seconds: float, cancel_event) -> bool:
    """Sleep in small slices; False when cancelled during the wait."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if _cancelled(cancel_event):
            return False
        time.sleep(min(0.05, max(0.0, end - time.monotonic())))
    return not _cancelled(cancel_event)


def _partial_error(category: str) -> ProviderError:
    return ProviderError(
        category,
        "De verbinding werd tijdens het antwoord verbroken. Het "
        "gedeeltelijke antwoord hierboven is onvolledig.")


def stream(plan: RoutePlan, template: ProviderRequest, *,
           providers: dict | None = None,
           cancel_event=None):
    """Execute a RoutePlan, yielding the standard StreamEvents.

    Provider ``done`` events are intercepted and re-emitted once by the
    router with diagnostics merged in — the UI sees exactly one done.
    """
    providers = providers if providers is not None else default_providers()
    diag = dict(plan.diagnostics or {})
    t0 = time.monotonic()
    res_id = None   # one budget reservation per logical request
    if plan.primary is None:
        yield ("error", ProviderError(
            "unavailable",
            plan.error or "Geen AI-provider beschikbaar."))
        return
    targets = ([plan.primary] if plan.primary else []) + list(
        plan.fallbacks or [])
    visible = False          # any "chunk" already reached the consumer
    provider_done = None

    def _final_done():
        metrics = dict(provider_done or {})
        metrics["router"] = {
            "mode": plan.mode,
            "provider": diag.get("last_provider"),
            "model": diag.get("last_model"),
            "route_reason": diag.get("route_reason"),
            "retries": diag.get("retries", 0),
            "fallback": bool(diag.get("fallback")),
            "elapsed_s": round(time.monotonic() - t0, 3),
        }
        return ("done", metrics)

    def _terminal(error: ProviderError):
        # Settle the reservation as unpriced — the request may have
        # reached the provider (timeout/mid-stream) so unknown cost is
        # counted conservatively. No-op when the provider already
        # released a never-sent request or no cloud attempt happened.
        if res_id:
            budget.settle_request(res_id, None)
        error.diagnostics = {**diag,
                             "elapsed_s": round(time.monotonic() - t0, 3)}
        return ("error", error)

    for ti, target in enumerate(targets):
        provider = providers.get(target.provider)
        if provider is None:
            continue
        diag["last_provider"] = target.provider
        diag["last_model"] = target.model
        retries = 0

        while True:
            if _cancelled(cancel_event):
                yield _terminal(ProviderError(
                    "user_cancel", "Verzoek geannuleerd."))
                return
            # Lazily reserve ONE budget slot before the first cloud
            # attempt; retries and the fallback decision reuse it.
            if target.provider == "gemini" and res_id is None:
                ok_r, reason_r, res_id = budget.reserve_request(
                    template.max_tokens)
                if not ok_r:
                    yield _terminal(ProviderError(
                        "budget_exceeded", reason_r))
                    return
            request = request_for(target, template)
            if res_id and target.provider == "gemini":
                request.metadata["budget_reservation"] = res_id
            error = None
            chunks_this_attempt = 0
            nonlocal_provider_done = None
            for kind, payload in provider.chat_stream(
                    request, cancel_event=cancel_event):
                if kind == "chunk":
                    visible = True
                    chunks_this_attempt += 1
                    yield (kind, payload)
                elif kind == "done":
                    nonlocal_provider_done = payload
                    # do NOT forward yet — router emits the final done
                elif kind == "error":
                    error = payload
                    break
                else:
                    yield (kind, payload)
            if nonlocal_provider_done is not None:
                provider_done = nonlocal_provider_done
            if error is None:
                diag["retries"] = retries
                if res_id:
                    usage = (provider_done or {}).get("usage")
                    budget.settle_request(res_id, usage)
                yield _final_done()
                return

            category = getattr(error, "category", "invalid_response")
            # Terminal-by-rule categories: never retry, never fallback.
            if category in NEVER_FALLBACK or category == "user_cancel":
                yield _terminal(error)
                return
            # Visible tokens already streamed: a restart would produce
            # a second, contradictory answer — terminate honestly.
            if visible or chunks_this_attempt:
                yield _terminal(_partial_error(category))
                return
            # Transient cloud failure -> bounded backoff retry.
            if (target.provider == "gemini"
                    and category in RETRYABLE
                    and retries < MAX_PROVIDER_RETRIES):
                retries += 1
                diag["retries"] = retries
                if not _sleep_backoff(
                        BACKOFF_SECONDS[min(
                            retries - 1, len(BACKOFF_SECONDS) - 1)],
                        cancel_event):
                    yield _terminal(ProviderError(
                        "user_cancel", "Verzoek geannuleerd."))
                    return
                continue
            break  # proceed to fallback decision

        # Fallback hop (still before any visible token).
        diag["error_category"] = category
        nxt = targets[ti + 1] if ti + 1 < len(targets) else None
        if nxt is not None and category not in NEVER_FALLBACK:
            diag["fallback"] = True
            diag["fallback_from"] = target.provider
            diag["fallback_to"] = nxt.provider
            yield ("fallback", {
                "from": target.provider, "to": nxt.provider,
                "category": category})
            if target.provider == "gemini" and nxt.provider == "ollama":
                yield ("status",
                       "Cloud tijdelijk niet beschikbaar. Lokaal model "
                       "overgenomen.")
            continue
        yield _terminal(error)
        return

    # No usable provider produced anything.
    yield _terminal(ProviderError(
        "unavailable", "Geen AI-provider was beschikbaar."))


__all__ = [
    "MODES", "RETRYABLE", "NEVER_FALLBACK", "MAX_PROVIDER_RETRIES",
    "BACKOFF_SECONDS", "ProviderTarget", "RoutePlan",
    "local_target", "cloud_target", "plan_request",
    "default_providers", "request_for", "stream",
]
