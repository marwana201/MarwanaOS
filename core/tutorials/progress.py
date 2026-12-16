"""Tutorial progress persistence — sole owner of
data/tutorial_progress.json (Tk-free).

Never touches install_history.json or marwanaos.json.  Corrupt files are
quarantined; future schema_versions are never overwritten.
"""
from __future__ import annotations

from datetime import datetime
import time
from typing import Any

from core.data_store import data_dir
from core.logger import get_logger
from core.storage import read_json as _read_json_file, write_json as _write_json_file

logger = get_logger("TutorialProgress")

SCHEMA_VERSION = 1
PROGRESS_NAME = "tutorial_progress.json"

# tutorial statuses
ST_NOT_STARTED = "not_started"
ST_IN_PROGRESS = "in_progress"
ST_COMPLETED = "completed"
ST_SKIPPED = "skipped"

# tour statuses
TOUR_NOT_STARTED = "not_started"
TOUR_ACTIVE = "active"
TOUR_COMPLETED = "completed"
TOUR_SKIPPED = "skipped"

# release intro statuses / choices
REL_ELIGIBLE = "eligible"
REL_SHOWN = "shown"
REL_COMPLETED = "completed"
REL_SKIPPED = "skipped"
CHOICE_FULL = "full"
CHOICE_SHORT = "short"
CHOICE_SKIP = "skip"

# onboarding statuses
ON_NOT_OFFERED = "not_offered"
ON_OFFERED = "offered"
ON_COMPLETED = "completed"
ON_SKIPPED = "skipped"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _defaults() -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "onboarding": {"status": ON_NOT_OFFERED, "choice": None,
                       "tour_id": None, "offered_at": None,
                       "decided_at": None},
        "tutorials": {},
        "tours": {},
        "releases": {},
        "active_tutorial": None,
        "active_tour": None,
        "updated_at": None,
    }


def _path():
    return data_dir("data") / PROGRESS_NAME


def _empty_tutorial() -> dict[str, Any]:
    return {"status": ST_NOT_STARTED, "last_step_id": None,
            "completed_at": None, "starts": 0, "last_started_at": None,
            "resume": {}}


def _empty_tour() -> dict[str, Any]:
    return {"status": TOUR_NOT_STARTED, "current_tutorial": None,
            "queue": [], "completed_at": None}


def _empty_release() -> dict[str, Any]:
    return {"status": REL_ELIGIBLE, "choice": None, "chosen_at": None,
            "completed_at": None}


def _merge_tutorial(raw: Any) -> dict[str, Any]:
    base = _empty_tutorial()
    if isinstance(raw, dict):
        base.update(raw)
        if not isinstance(base.get("resume"), dict):
            base["resume"] = {}
    return base


def load_progress() -> dict[str, Any]:
    path = _path()
    if not path.is_file():
        return _defaults()
    stored = _read_json_file(path, default=None)
    if stored is None or not isinstance(stored, dict):
        try:
            target = path.with_name(
                f"tutorial_progress.corrupt-{int(time.time())}.json")
            path.replace(target)
            logger.warning("Corrupt tutorial progress quarantined.")
        except OSError as err:
            logger.error("Tutorial progress quarantine failed: %s", err)
        return _defaults()
    state = _defaults()
    try:
        version = int(stored.get("schema_version", 0) or 0)
    except (TypeError, ValueError):
        version = 0
    state["schema_version"] = version if version > 0 else SCHEMA_VERSION
    for key in ("onboarding", "tutorials", "tours", "releases",
                "active_tutorial", "active_tour", "updated_at"):
        if key in stored:
            state[key] = stored[key]
    if not isinstance(state["onboarding"], dict):
        state["onboarding"] = _defaults()["onboarding"]
    if not isinstance(state["tutorials"], dict):
        state["tutorials"] = {}
    if not isinstance(state["tours"], dict):
        state["tours"] = {}
    if not isinstance(state["releases"], dict):
        state["releases"] = {}
    state["tutorials"] = {k: _merge_tutorial(v)
                          for k, v in state["tutorials"].items()}
    state["tours"] = {k: ({**_empty_tour(), **v}
                          if isinstance(v, dict) else _empty_tour())
                      for k, v in state["tours"].items()}
    state["releases"] = {k: ({**_empty_release(), **v}
                             if isinstance(v, dict) else _empty_release())
                         for k, v in state["releases"].items()}
    for key, value in stored.items():
        if key not in state:
            state[key] = value
    return state


def _save(state: dict[str, Any]) -> bool:
    if int(state.get("schema_version") or 0) > SCHEMA_VERSION:
        logger.warning("Tutorial progress schema newer than supported; "
                       "refusing write.")
        return False
    state["schema_version"] = SCHEMA_VERSION
    state["updated_at"] = _now()
    return _write_json_file(_path(), state, indent=2)


def get_progress() -> dict[str, Any]:
    return load_progress()


def _tut(state: dict[str, Any], tutorial_id: str) -> dict[str, Any]:
    rec = state["tutorials"].setdefault(tutorial_id, _empty_tutorial())
    merged = _merge_tutorial(rec)
    state["tutorials"][tutorial_id] = merged
    return merged


# --- tutorials -------------------------------------------------------------

def get_tutorial_progress(tutorial_id: str) -> dict[str, Any]:
    return _merge_tutorial(load_progress()["tutorials"].get(tutorial_id))


def start_tutorial(tutorial_id: str) -> dict[str, Any]:
    state = load_progress()
    rec = _tut(state, tutorial_id)
    rec["status"] = ST_IN_PROGRESS
    rec["starts"] = int(rec.get("starts") or 0) + 1
    rec["last_started_at"] = _now()
    state["active_tutorial"] = tutorial_id
    _save(state)
    return rec


def update_tutorial_step(tutorial_id: str, step_id: str) -> dict[str, Any]:
    state = load_progress()
    rec = _tut(state, tutorial_id)
    rec["status"] = ST_IN_PROGRESS
    rec["last_step_id"] = step_id
    rec.setdefault("resume", {})["last_step_id"] = step_id
    _save(state)
    return rec


def complete_tutorial(tutorial_id: str) -> dict[str, Any]:
    state = load_progress()
    rec = _tut(state, tutorial_id)
    rec["status"] = ST_COMPLETED
    rec["completed_at"] = _now()
    rec["last_step_id"] = None
    rec["resume"] = {}
    if state.get("active_tutorial") == tutorial_id:
        state["active_tutorial"] = None
    _save(state)
    return rec


def skip_tutorial(tutorial_id: str) -> dict[str, Any]:
    state = load_progress()
    rec = _tut(state, tutorial_id)
    rec["status"] = ST_SKIPPED
    if state.get("active_tutorial") == tutorial_id:
        state["active_tutorial"] = None
    _save(state)
    return rec


# --- tours -----------------------------------------------------------------

def start_tour(tour_id: str, tutorial_ids: list[str]) -> dict[str, Any]:
    state = load_progress()
    tour = state["tours"].setdefault(tour_id, _empty_tour())
    if not isinstance(tour, dict):
        tour = _empty_tour()
        state["tours"][tour_id] = tour
    tour.update({**_empty_tour(), **tour})
    tour["status"] = TOUR_ACTIVE
    tour["queue"] = list(tutorial_ids)
    tour["current_tutorial"] = tutorial_ids[0] if tutorial_ids else None
    state["active_tour"] = tour_id
    _save(state)
    return tour


def advance_tour(tour_id: str) -> dict[str, Any]:
    """Move to the next queued tutorial; completes the tour when empty."""
    state = load_progress()
    tour = state["tours"].get(tour_id)
    if not isinstance(tour, dict):
        return _empty_tour()
    queue = [q for q in (tour.get("queue") or [])]
    if queue:
        queue.pop(0)
    tour["queue"] = queue
    tour["current_tutorial"] = queue[0] if queue else None
    if not queue:
        tour["status"] = TOUR_COMPLETED
        tour["completed_at"] = _now()
        if state.get("active_tour") == tour_id:
            state["active_tour"] = None
    _save(state)
    return tour


def complete_tour(tour_id: str) -> dict[str, Any]:
    state = load_progress()
    tour = state["tours"].setdefault(tour_id, _empty_tour())
    tour.update({**_empty_tour(), **(tour if isinstance(tour, dict)
                                     else {})})
    tour["status"] = TOUR_COMPLETED
    tour["completed_at"] = _now()
    tour["queue"] = []
    tour["current_tutorial"] = None
    if state.get("active_tour") == tour_id:
        state["active_tour"] = None
    _save(state)
    return tour


def get_tour_progress(tour_id: str) -> dict[str, Any]:
    tour = load_progress()["tours"].get(tour_id)
    if not isinstance(tour, dict):
        return _empty_tour()
    return {**_empty_tour(), **tour}


# --- releases ---------------------------------------------------------------

def mark_release_eligible(version: str) -> dict[str, Any]:
    state = load_progress()
    rec = state["releases"].setdefault(version, _empty_release())
    if not isinstance(rec, dict):
        rec = _empty_release()
        state["releases"][version] = rec
    rec.update({**_empty_release(), **rec})
    if rec["status"] == REL_ELIGIBLE:
        pass  # keep eligible until shown/decided
    _save(state)
    return rec


def mark_release_shown(version: str) -> dict[str, Any]:
    state = load_progress()
    rec = state["releases"].setdefault(version, _empty_release())
    if isinstance(rec, dict):
        rec.update({**_empty_release(), **rec})
        if rec["status"] in (REL_ELIGIBLE,):
            rec["status"] = REL_SHOWN
        _save(state)
    return rec if isinstance(rec, dict) else _empty_release()


def save_release_choice(version: str, choice: str) -> dict[str, Any]:
    """Persist the user's intro choice; only 'completed' after durable save."""
    if choice not in (CHOICE_FULL, CHOICE_SHORT, CHOICE_SKIP):
        raise ValueError(f"invalid release choice '{choice}'")
    state = load_progress()
    rec = state["releases"].setdefault(version, _empty_release())
    if not isinstance(rec, dict):
        rec = _empty_release()
        state["releases"][version] = rec
    rec.update({**_empty_release(), **rec})
    rec["choice"] = choice
    rec["chosen_at"] = _now()
    rec["status"] = REL_SKIPPED if choice == CHOICE_SKIP else REL_COMPLETED
    if choice != CHOICE_SKIP:
        rec["completed_at"] = _now()
    _save(state)
    return rec


def get_release_status(version: str) -> dict[str, Any]:
    rec = load_progress()["releases"].get(version)
    if not isinstance(rec, dict):
        return _empty_release()
    return {**_empty_release(), **rec}


# --- onboarding -------------------------------------------------------------

def get_onboarding() -> dict[str, Any]:
    state = load_progress()
    ob = state.get("onboarding")
    return ob if isinstance(ob, dict) else _defaults()["onboarding"]


def set_onboarding_status(status: str, choice: str | None = None,
                          tour_id: str | None = None) -> dict[str, Any]:
    state = load_progress()
    ob = state.setdefault("onboarding", dict(_defaults()["onboarding"]))
    ob["status"] = status
    if choice is not None:
        ob["choice"] = choice
    if tour_id is not None:
        ob["tour_id"] = tour_id
    if status == ON_OFFERED and not ob.get("offered_at"):
        ob["offered_at"] = _now()
    if status in (ON_COMPLETED, ON_SKIPPED):
        ob["decided_at"] = _now()
    _save(state)
    return ob


# --- reset ------------------------------------------------------------------

def reset_tutorial_progress() -> bool:
    """Delete ONLY tutorial_progress.json.  Never touches
    install_history.json or marwanaos.json."""
    path = _path()
    try:
        if path.is_file():
            path.unlink()
        return True
    except OSError as err:
        logger.error("Tutorial progress reset failed: %s", err)
        return False
