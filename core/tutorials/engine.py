"""Tutorial Engine — central, Tk-free session controller (Phase 4).

Drives one tutorial session at a time through the Phase-2 catalog and
progress store, resolving targets through the Phase-3 registry.  All GUI
concerns are injected: ``geometry_fn`` and ``on_event``.  The engine
never clicks, types, opens apps or changes settings — the user stays in
control; steps are declarative instructions only.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any, Callable

from core.logger import get_logger
from core.tutorials import catalog as _catalog_mod
from core.tutorials import capabilities as _capabilities_mod
from core.tutorials import models, progress, targets as _targets

logger = get_logger("TutorialEngine")

# Session states — explicit transition table.
ST_IDLE = "idle"
ST_RUNNING = "running"
ST_PAUSED = "paused"
ST_COMPLETED = "completed"
ST_CANCELLED = "cancelled"
ST_BLOCKED = "blocked"          # required target unavailable

_ALLOWED = {
    ST_IDLE: {ST_RUNNING, ST_CANCELLED},
    ST_RUNNING: {ST_PAUSED, ST_COMPLETED, ST_CANCELLED, ST_BLOCKED,
                 ST_IDLE},
    ST_PAUSED: {ST_RUNNING, ST_CANCELLED, ST_COMPLETED},
    ST_BLOCKED: {ST_RUNNING, ST_PAUSED, ST_CANCELLED, ST_COMPLETED,
                 ST_IDLE},
    ST_COMPLETED: set(),
    ST_CANCELLED: {ST_IDLE},      # explicit reset only via new start
}

# Step-target outcomes reported to the presenter.
TARGET_OK = "ok"
TARGET_NOT_REGISTERED = "not_registered"
TARGET_DESTROYED = "destroyed"
TARGET_HIDDEN = "hidden"
TARGET_WRONG_SCOPE = "wrong_scope"
TARGET_AMBIGUOUS = "ambiguous"
TARGET_UNAVAILABLE = "unavailable"


@dataclass
class TutorialSession:
    tutorial_id: str
    app_id: str
    steps: tuple = ()
    step_index: int = 0
    scope: str | None = None
    started_at: str | None = None
    resume_step_id: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def current_step(self):
        if 0 <= self.step_index < len(self.steps):
            return self.steps[self.step_index]
        return None

    @property
    def step_count(self) -> int:
        return len(self.steps)


class TutorialEngine:
    """One active session per engine instance."""

    def __init__(self,
                 catalog=None,
                 registry=None,
                 capabilities=None,
                 geometry_fn: Callable[..., dict] | None = None,
                 on_event: Callable[[dict], None] | None = None,
                 current_version: str | None = None) -> None:
        self._catalog = catalog or _catalog_mod.get_catalog()
        self._catalog.load_builtin()
        self._registry = registry or _targets.get_registry()
        self._capabilities = capabilities or _capabilities_mod.Capabilities(
            current_version=current_version)
        self._geometry_fn = geometry_fn
        self._on_event = on_event or (lambda _e: None)
        self._lock = threading.RLock()
        self._state = ST_IDLE
        self._session: TutorialSession | None = None
        self._scope_pref: str | None = None
        self.last_completed_tutorial_id: str | None = None

    # ------------------------------------------------------------------ API
    @property
    def state(self) -> str:
        return self._state

    def get_session(self) -> TutorialSession | None:
        return self._session

    def get_current_step(self):
        with self._lock:
            s = self._session
            return s.current_step if s else None

    # ------------------------------------------------------------- helpers
    def _emit(self, kind: str, **payload) -> None:
        try:
            self._on_event({"type": kind, **payload})
        except Exception as exc:
            logger.debug("tutorial event handler failed: %s", exc)

    def _transition(self, new_state: str) -> bool:
        if new_state not in _ALLOWED.get(self._state, set()):
            logger.debug("invalid tutorial transition %s -> %s",
                         self._state, new_state)
            return False
        self._state = new_state
        self._emit("state_changed", state=new_state)
        return True

    def _check_target(self, step) -> tuple[str, dict | None]:
        """Resolve a step's target.  Returns (outcome, geometry|None)."""
        tid = getattr(step, "target_id", None)
        if not tid:
            return TARGET_OK, None
        scope = self._session.scope if self._session else None
        try:
            matches = self._registry.find_targets(tid)
        except Exception:
            return TARGET_UNAVAILABLE, None
        if not matches:
            # distinguish 'never registered' vs 'all destroyed'
            try:
                any_rec = self._registry.get_targets_for_app(
                    self._session.app_id) if self._session else []
            except Exception:
                any_rec = []
            if scope is not None:
                scoped = [r for r in any_rec if r.scope == scope]
                if scoped:
                    return TARGET_DESTROYED, None
            return TARGET_NOT_REGISTERED, None
        scoped = [r for r in matches if scope is None or r.scope == scope]
        if scope is not None and not scoped:
            return TARGET_WRONG_SCOPE, None
        if len(scoped) > 1:
            # Several live windows of the same app register the same
            # target_id (e.g. two Notes windows).  Bind the session to
            # ONE window deterministically: prefer the scope this
            # session already resolved (keeps the tutorial on the same
            # window), else the most recently registered window —
            # registry order is insertion order, so scoped[-1] is the
            # newest.  Ambiguity must never deadlock a tutorial.
            pick = None
            if self._scope_pref is not None:
                pick = next((r for r in reversed(scoped)
                             if r.scope == self._scope_pref), None)
            record = pick or scoped[-1]
            self._scope_pref = record.scope
        else:
            record = scoped[0]
            if scope is None:
                self._scope_pref = record.scope
        widget = record.widget_obj()
        if widget is None:
            return TARGET_DESTROYED, None
        geom = None
        if self._geometry_fn is not None:
            try:
                geom = self._geometry_fn(tid, scope=scope)
            except Exception:
                geom = None
        return TARGET_OK, geom

    def _activate_step(self) -> None:
        """Emit current step + target outcome to the presenter."""
        s = self._session
        step = s.current_step
        if step is None:
            return
        outcome, geom = self._check_target(step)
        requires_target = step.action in ("click", "navigate")
        payload = {
            "tutorial_id": s.tutorial_id,
            "step_index": s.step_index,
            "step_count": s.step_count,
            "step_id": step.step_id,
            "title_key": step.title_key,
            "body_key": step.body_key,
            "action": step.action,
            "target_id": step.target_id,
            "target_status": outcome,
            "geometry": geom,
        }
        if requires_target and outcome != TARGET_OK:
            self._state = ST_BLOCKED
            payload["fallback"] = True
        else:
            if self._state == ST_BLOCKED:
                self._state = ST_RUNNING
        self._emit("step", **payload)
        self._emit("state_changed", state=self._state)
        # persist step position (durable resume point)
        try:
            progress.update_tutorial_step(s.tutorial_id, step.step_id)
        except Exception as exc:
            logger.debug("progress update failed: %s", exc)

    # --------------------------------------------------------------- control
    def start_tutorial(self, tutorial_id: str,
                       context: dict | None = None) -> TutorialSession | None:
        """Start (or resume) a tutorial.  Returns session or None on
        refusal (unknown id, unavailable, active session)."""
        with self._lock:
            if self._state in (ST_RUNNING, ST_PAUSED, ST_BLOCKED):
                logger.info("tutorial start refused: session %s active",
                            self._state)
                return None
            definition = self._catalog.tutorial(tutorial_id)
            if definition is None:
                logger.warning("unknown tutorial '%s'", tutorial_id)
                self._emit("error", reason="unknown_tutorial",
                           tutorial_id=tutorial_id)
                return None
            try:
                definition.validate()
            except Exception as exc:
                logger.warning("invalid tutorial '%s': %s", tutorial_id, exc)
                self._emit("error", reason="invalid_definition",
                           tutorial_id=tutorial_id)
                return None
            if self._capabilities is not None and not \
                    self._capabilities.tutorial_available(definition):
                logger.info("tutorial '%s' unavailable", tutorial_id)
                self._emit("error", reason="unavailable",
                           tutorial_id=tutorial_id)
                return None

            ctx = dict(context or {})
            prior = progress.get_tutorial_progress(tutorial_id)
            resume_step_id = prior.get("last_step_id") \
                if prior.get("status") == progress.ST_IN_PROGRESS else None

            session = TutorialSession(
                tutorial_id=tutorial_id, app_id=definition.app_id,
                steps=definition.steps,
                scope=ctx.get("scope"),
                resume_step_id=resume_step_id,
                meta={"category": definition.category,
                      "title_key": definition.title_key,
                      "body_key": definition.body_key,
                      "min_version": definition.min_version})
            # resume at persisted step when possible
            if resume_step_id:
                for i, st in enumerate(session.steps):
                    if st.step_id == resume_step_id:
                        session.step_index = i
                        break
            self._session = session
            self._scope_pref = None
            progress.start_tutorial(tutorial_id)
            if not self._transition(ST_RUNNING):
                self._state = ST_RUNNING
                self._emit("state_changed", state=self._state)
            self._emit("session_started", tutorial_id=tutorial_id,
                       step_count=session.step_count)
            self._ensure_app_open(definition)
            self._activate_step()
            return session

    def _ensure_app_open(self, definition) -> None:
        """Auto-open the app an app-bound tutorial guides through.

        ``app_available`` means *installed*, but tutorial targets only
        exist while the app window is open — without this, every
        targeted step blocks honestly with target_not_registered and
        the tutorial can never complete.  The engine stays Tk-free:
        the GUI layer injects the launcher via ``set_app_launcher``.
        Skipped for shell surfaces, text-only tutorials, apps whose
        targets are already live, and when no launcher is installed.
        """
        launcher = _APP_LAUNCHER
        app_id = getattr(definition, "app_id", None)
        if launcher is None or not app_id:
            return
        try:
            from core.tutorials.capabilities import SHELL_APP_IDS
            if app_id in SHELL_APP_IDS:
                return
        except Exception:
            pass
        tids = [s.target_id for s in definition.steps
                if getattr(s, "target_id", None)]
        if not tids:
            return  # read-only guidance needs no window
        try:
            if any(self._registry.find_targets(t) for t in tids):
                return  # at least one target live -> window already open
        except Exception:
            pass
        try:
            launcher(app_id)
        except Exception as exc:
            logger.debug("app launcher for '%s' failed: %s", app_id, exc)

    def next_step(self) -> bool:
        with self._lock:
            if self._state not in (ST_RUNNING, ST_BLOCKED):
                return False
            s = self._session
            if s is None:
                return False
            if s.step_index >= s.step_count - 1:
                return self.complete_tutorial()
            s.step_index += 1
            self._state = ST_RUNNING
            self._activate_step()
            return True

    def previous_step(self) -> bool:
        with self._lock:
            if self._state not in (ST_RUNNING, ST_PAUSED, ST_BLOCKED):
                return False
            s = self._session
            if s is None or s.step_index <= 0:
                return False
            s.step_index -= 1
            self._state = ST_RUNNING
            self._activate_step()
            return True

    def skip_step(self) -> bool:
        """Skip current step when permitted (always allowed; the user
        remains in control — skipping never performs the action)."""
        return self.next_step()

    def pause_tutorial(self) -> bool:
        with self._lock:
            if self._state != ST_RUNNING:
                return False
            # persist exact resume point
            s = self._session
            if s and s.current_step is not None:
                try:
                    progress.update_tutorial_step(
                        s.tutorial_id, s.current_step.step_id)
                except Exception:
                    pass
            return self._transition(ST_PAUSED)

    def resume_tutorial(self) -> bool:
        with self._lock:
            if self._state != ST_PAUSED or self._session is None:
                return False
            if not self._transition(ST_RUNNING):
                return False
            self._activate_step()
            return True

    def cancel_tutorial(self) -> bool:
        """Cancel: progress record stays (completed steps kept); only the
        active pointer clears."""
        with self._lock:
            if self._state in (ST_COMPLETED, ST_CANCELLED, ST_IDLE):
                return False
            tid = self._session.tutorial_id if self._session else None
            self._session = None
            if tid:
                try:
                    progress.skip_tutorial(tid)
                except Exception:
                    pass
            return self._transition(ST_CANCELLED)

    def complete_tutorial(self) -> bool:
        with self._lock:
            if self._state not in (ST_RUNNING, ST_BLOCKED, ST_PAUSED):
                return False
            s = self._session
            if s is None:
                return False
            tid = s.tutorial_id
            try:
                progress.complete_tutorial(tid)
            except Exception as exc:
                logger.debug("progress complete failed: %s", exc)
            self._session = None
            self.last_completed_tutorial_id = tid
            self._emit("session_completed", tutorial_id=tid)
            if not self._transition(ST_COMPLETED):
                self._state = ST_COMPLETED
                self._emit("state_changed", state=self._state)
            # completed is terminal; reset to IDLE so a new tutorial can
            # start without an explicit reset call.
            self._state = ST_IDLE
            self._emit("state_changed", state=self._state)
            # Phase 6: advance the active tour queue when the finished
            # tutorial was the tour's current step.  Individual tutorials
            # never disturb tour state.
            self._advance_active_tour(completed_id=tid)
            return True

    # ---------------------------------------------------------- tour queue
    def _advance_active_tour(self, completed_id: str) -> None:
        """After a tutorial completes, continue the active tour queue.

        Reads the authoritative queue from progress.py (single source of
        truth).  Skips tutorials that fail availability; completes the
        tour when the queue drains.  Never repeats completed tutorials —
        progress marks them completed and the queue only holds pending ids.
        """
        try:
            state = progress.get_progress()
        except Exception:
            return
        tour_id = state.get("active_tour")
        if not tour_id:
            return
        tour = progress.get_tour_progress(tour_id)
        # Only advance when the finished tutorial was the tour's current
        # one — an individually-started tutorial must not consume queue.
        if tour.get("current_tutorial") != completed_id:
            return
        # progress.py is the single source of truth: pop the completed
        # head (queue[0] == current by invariant), which also advances
        # current_tutorial or completes the tour when the queue drains.
        try:
            progress.advance_tour(tour_id)
        except Exception as exc:
            logger.debug("tour advance failed: %s", exc)
            return
        tour = progress.get_tour_progress(tour_id)
        if tour.get("status") == progress.TOUR_COMPLETED \
                or not tour.get("queue"):
            if tour.get("status") != progress.TOUR_COMPLETED:
                try:
                    progress.complete_tour(tour_id)
                except Exception:
                    pass
            self._emit("tour_completed", tour_id=tour_id)
            return
        # Skip tutorials that fail availability; continue with next.
        while tour.get("queue"):
            next_id = tour["queue"][0]
            if self.start_tutorial(next_id) is not None:
                self._emit("tour_advanced", tour_id=tour_id,
                           tutorial_id=next_id)
                return
            try:
                progress.advance_tour(tour_id)
            except Exception:
                break
            tour = progress.get_tour_progress(tour_id)
            if tour.get("status") == progress.TOUR_COMPLETED \
                    or not tour.get("queue"):
                if tour.get("status") != progress.TOUR_COMPLETED:
                    try:
                        progress.complete_tour(tour_id)
                    except Exception:
                        pass
                self._emit("tour_completed", tour_id=tour_id)
                return

    # ------------------------------------------------------------- queries
    def can_start(self, tutorial_id: str) -> bool:
        with self._lock:
            if self._state in (ST_RUNNING, ST_PAUSED, ST_BLOCKED):
                return False
            definition = self._catalog.tutorial(tutorial_id)
            if definition is None:
                return False
            if self._capabilities is not None:
                return bool(self._capabilities.tutorial_available(
                    definition))
            return True


_ENGINE: TutorialEngine | None = None
_ENGINE_LOCK = threading.Lock()

# GUI-injected app opener: ``fn(app_id) -> bool``.  Called by
# ``start_tutorial`` when an app-bound tutorial has targeted steps but
# no live targets — i.e. the app window is not open.  Installed once by
# the shell (main.py); tests may set their own.
_APP_LAUNCHER = None


def set_app_launcher(fn) -> None:
    """Install (or clear with ``None``) the app-opening callback."""
    global _APP_LAUNCHER
    _APP_LAUNCHER = fn


def get_engine(**kwargs) -> TutorialEngine:
    """Process-wide engine singleton (lazy)."""
    global _ENGINE
    with _ENGINE_LOCK:
        if _ENGINE is None:
            _ENGINE = TutorialEngine(**kwargs)
        return _ENGINE


def reset_engine_for_tests(**kwargs) -> TutorialEngine:
    global _ENGINE
    with _ENGINE_LOCK:
        _ENGINE = TutorialEngine(**kwargs)
        return _ENGINE
