"""Onboarding decision logic (Tk-free, Phase 2).

Rules (Architecture v2.2):
  * ``new`` profile may be offered first-use onboarding.
  * ``existing`` / ``unknown`` are NEVER auto-offered.
  * A declined onboarding is not re-offered automatically.
  * Settings may restart onboarding later (progress-only, no settings reset).
  * The user navigates; no app is ever launched by this layer.
"""
from __future__ import annotations

from typing import Any

from core.install_history import profile_class as _profile_class
from core.tutorials import progress as _progress

CHOICE_FULL = "full"
CHOICE_SHORT = "short"
CHOICE_SKIP = "skip"
VALID_CHOICES = frozenset({CHOICE_FULL, CHOICE_SHORT, CHOICE_SKIP})

# progress statuses (mirrors progress.py constants)
ON_NOT_OFFERED = _progress.ON_NOT_OFFERED
ON_OFFERED = _progress.ON_OFFERED
ON_COMPLETED = _progress.ON_COMPLETED
ON_SKIPPED = _progress.ON_SKIPPED


def _profile() -> str:
    try:
        return _profile_class()
    except Exception:
        # Failure to classify => treat as existing (default-deny).
        return "unknown"


def should_offer_onboarding(profile: str | None = None,
                            progress_state: dict[str, Any] | None = None
                            ) -> bool:
    """True only when a first-use offer is appropriate right now."""
    cls = profile or _profile()
    if cls != "new":
        return False
    ob = (progress_state or _progress.get_onboarding())
    status = ob.get("status")
    # Offered-but-undecided may resume; decided states never re-offer.
    return status in (ON_NOT_OFFERED, ON_OFFERED)


def offer_onboarding() -> dict[str, Any]:
    """Mark onboarding as offered (call only when UI may show it)."""
    return _progress.set_onboarding_status(ON_OFFERED)


def choose_onboarding(choice: str) -> dict[str, Any]:
    """Persist the user's onboarding choice.

    'full'/'short' -> completed + tour_id recorded (engine starts the
    tour via progress.start_tour); 'skip' -> skipped, never re-offered.
    """
    if choice not in VALID_CHOICES:
        raise ValueError(f"invalid onboarding choice '{choice}'")
    tour_id = {CHOICE_FULL: "full", CHOICE_SHORT: "short"}.get(choice)
    status = ON_SKIPPED if choice == CHOICE_SKIP else ON_COMPLETED
    return _progress.set_onboarding_status(
        status, choice=choice, tour_id=tour_id)


def skip_onboarding() -> dict[str, Any]:
    return choose_onboarding(CHOICE_SKIP)


def restart_onboarding() -> dict[str, Any]:
    """User-initiated restart from Settings.  Clears the decision so the
    welcome flow may run again; does NOT reset tutorial progress or any
    settings."""
    return _progress.set_onboarding_status(ON_NOT_OFFERED)


def onboarding_state() -> dict[str, Any]:
    return _progress.get_onboarding()


def is_onboarding_decided() -> bool:
    return _progress.get_onboarding().get("status") in (
        ON_COMPLETED, ON_SKIPPED)
