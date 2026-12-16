"""Startup coordinator — decides which first-run experience is eligible
(Phase 5).  Tk-free; GUI presentation is injected by the caller.

Priority (never both at once):
  1. pending release introductions (update_welcome)
  2. first-use onboarding offer (welcome) — 'new' profiles only
  3. nothing

All decisions persist through progress.py; the pending release range in
install_history is cleared only after every in-range release has a
durable user choice.
"""
from __future__ import annotations

from typing import Any

from core import install_history
from core.logger import get_logger
from core.tutorials import catalog as _catalog_mod
from core.tutorials import onboarding, progress, release_learning

logger = get_logger("TutorialCoordinator")

KIND_NONE = "none"
KIND_UPDATE_INTRO = "update_intro"
KIND_ONBOARDING = "onboarding"


def evaluate() -> dict[str, Any]:
    """Return the single eligible experience for this startup.

    {"kind": KIND_*, "releases": [ReleaseLearningDefinition...],
     "profile": str, "reason": str}
    """
    pending_range = install_history.get_pending_release_range()
    if pending_range:
        frm, to = pending_range.get("from"), pending_range.get("to")
        releases = release_learning.pending_releases(to, frm)
        if releases:
            return {"kind": KIND_UPDATE_INTRO, "releases": releases,
                    "profile": install_history.profile_class(),
                    "reason": "pending_releases"}
        # Range exists but every release already decided -> acknowledge.
        install_history.clear_pending_release_range()
        logger.info("pending release range fully decided; cleared")

    # First-use onboarding: only 'new' profiles, undecided state.
    if onboarding.should_offer_onboarding():
        return {"kind": KIND_ONBOARDING, "releases": [],
                "profile": "new", "reason": "first_use"}
    return {"kind": KIND_NONE, "releases": [],
            "profile": install_history.profile_class(), "reason": "none"}


def choose_onboarding(choice: str, engine=None) -> dict[str, Any]:
    """Persist the onboarding choice; 'full'/'short' additionally queue
    the matching tour through progress (engine starts it separately)."""
    result = onboarding.choose_onboarding(choice)
    if choice in ("full", "short") and engine is not None:
        start_tour(choice, engine=engine)
    return result


def start_tour(tour_id: str, engine=None) -> dict[str, Any]:
    """Queue an approved tour: mark progress + start its first available
    tutorial through the engine.  The user navigates; nothing launches."""
    if engine is not None:
        try:
            # Beta gate (English UI only): covers tours started outside
            # Settings, e.g. the first-use onboarding choice.
            from ui.beta_gate import ensure_beta_ack
            if not ensure_beta_ack("tutorials"):
                return {"started": False, "reason": "beta_declined"}
        except Exception:
            pass
    cat = _catalog_mod.get_catalog()
    cat.load_builtin()
    tour = cat.tour(tour_id)
    if tour is None:
        logger.warning("unknown tour '%s'", tour_id)
        return {"started": False, "reason": "unknown_tour"}
    tutorial_ids = [t.tutorial_id for t in cat.available_tutorials()
                    if t.tour_eligible and t.tutorial_id
                    in set(tour.tutorial_ids)]
    if not tutorial_ids:
        return {"started": False, "reason": "no_available_tutorials"}
    progress.start_tour(tour_id, tutorial_ids)
    if engine is not None:
        session = engine.start_tutorial(tutorial_ids[0])
        return {"started": session is not None, "tour_id": tour_id,
                "queue": tutorial_ids}
    return {"started": True, "tour_id": tour_id, "queue": tutorial_ids}


def choose_update_intro(versions: list[str], choice: str) -> dict[str, Any]:
    """Persist one choice for EVERY pending release (coalesced intro).

    'full' -> all releases get a full-intro tutorial queue marker;
    'short' -> short intro; 'skip' -> skipped.  After ALL in-range
    releases hold a durable choice, the pending range is acknowledged.
    """
    decided = []
    for version in versions:
        progress.save_release_choice(version, choice)
        decided.append(version)
    # Only clear the watermark range once nothing pending remains inside
    # it — a crash mid-loop leaves undecided releases pending forever.
    pending = install_history.get_pending_release_range()
    if pending:
        still = [v for v in versions
                 if progress.get_release_status(v).get("choice") is None]
        remaining = release_learning.pending_releases(
            pending.get("to"), pending.get("from"))
        if not remaining:
            install_history.clear_pending_release_range()
    return {"decided": decided, "choice": choice}


def resume_state() -> dict[str, Any]:
    """What a restarted app should offer: unfinished tour/tutorial or a
    still-pending introduction (handled by evaluate())."""
    state = progress.get_progress()
    active_tour = state.get("active_tour")
    active_tutorial = state.get("active_tutorial")
    return {"active_tour": active_tour,
            "active_tutorial": active_tutorial,
            "onboarding": onboarding.onboarding_state()}
