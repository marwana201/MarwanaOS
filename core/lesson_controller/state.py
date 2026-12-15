"""Lesson Controller — the single source of truth for lesson status.

Headless by design (Fase 2.1): no tkinter, no apps.* imports, no Win32
display APIs, no window/display mutations. The controller manages ONLY
the lesson lifecycle state machine and environment mode; profiles are
declarative data consumed by later integration phases.

Thread-safety: all state access goes through one RLock. Guards and the
state commit run inside the lock; events are collected and published
AFTER the lock is released so subscribers can safely call back into
the controller (RLock would allow it anyway, but publishing outside
the critical section keeps subscriber latency off the state path).
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable

from core.lesson_controller import events as lesson_events
from core.lesson_controller import profiles, transitions
from core.lesson_controller.models import (
    EnvironmentMode,
    LessonMode,
    LessonState,
    TransitionKind,
    TransitionResult,
)
from core.lesson_controller.transitions import Guard

try:
    from core.logger import get_logger
    _log = get_logger("lesson_controller")
except Exception:  # pragma: no cover
    import logging
    _log = logging.getLogger("lesson_controller")


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class LessonController:
    """Central lesson state machine.

    Lifecycle::

        IDLE → PREPARING → ACTIVE ⇄ PAUSED → ENDING → IDLE

    ``EnvironmentMode`` may change while ACTIVE via
    ``request_environment_change`` — Mathematics content is context,
    not an environment (Fase 2.1 architecture correction).
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._state = LessonState()
        self._started_monotonic = 0.0
        self._transitions_ok = 0
        self._transitions_failed = 0
        self._last_success: dict[str, Any] | None = None
        self._last_rejected: dict[str, Any] | None = None
        self._closed = False
        # Fase 2.2 — lazily created read-only environment intelligence.
        self._display_adapter = None
        self._reco_engine = None
        self._display_adapter_factory = None
        self._reco_engine_factory = None
        # Fase 2.3 — normalized math content context (never the raw plan)
        self._math_context = None
        self._math_context_fp = ""
        # Fase 2.4 — fused context cache + display-event subscription
        self._combined = None
        self._combined_fp = ""
        self._combined_sub = None
        # Fase 2/beta.6 — shared display watcher hold (lesson-bound)
        self._dg_watcher_held = False

    # ---------------------------------------------------------------
    # Fase 2.2 — display context + recommendations (read-only)
    # ---------------------------------------------------------------

    def _get_display_adapter(self):
        if self._display_adapter is None:
            from core.lesson_controller.display_context import (
                DisplayContextAdapter)
            factory = self._display_adapter_factory or (
                lambda: DisplayContextAdapter())
            self._display_adapter = factory()
            self._subscribe_combined_source()
            # Fase 2/beta.6: display intelligence is now actually in
            # use — if a lesson is already running, the shared
            # watcher must feed display.* events for it.
            if self.snapshot().mode != LessonMode.IDLE:
                self._acquire_display_watcher()
        return self._display_adapter

    # ---------------------------------------------------------------
    # Fase 2/beta.6 — lesson-bound shared display watcher
    # ---------------------------------------------------------------

    def _acquire_display_watcher(self) -> None:
        """Hold the shared DisplayWatcher while a lesson runs.

        The watcher is the ONLY producer of display.* events; without
        it the DisplayContextAdapter can never see topology changes.
        Reference-counted in core.display_guard.runtime — the Display
        Guard app may hold it simultaneously.
        """
        if self._dg_watcher_held or self._closed:
            return
        try:
            from core.display_guard import runtime as dg_runtime
            dg_runtime.acquire()
            self._dg_watcher_held = True
        except Exception as exc:
            _log.debug("display watcher acquire failed: %s", exc)

    def _release_display_watcher(self) -> None:
        if not self._dg_watcher_held:
            return
        self._dg_watcher_held = False
        try:
            from core.display_guard import runtime as dg_runtime
            dg_runtime.release()
        except Exception as exc:
            _log.debug("display watcher release failed: %s", exc)

    def _sync_display_watcher(self, prev_mode, new_mode) -> None:
        """Start/stop the shared watcher on lesson lifecycle edges.

        Only acts when the display adapter exists — pure lifecycle
        use without display intelligence must not spin up detection.
        """
        if prev_mode == new_mode or self._display_adapter is None:
            return
        if new_mode == LessonMode.IDLE:
            self._release_display_watcher()
        elif prev_mode == LessonMode.IDLE:
            self._acquire_display_watcher()
            # Fresh topology for the new lesson — deferred, the
            # transition itself never blocks on Windows detection.
            try:
                self._display_adapter.schedule_refresh()
            except Exception:
                pass

    def _subscribe_combined_source(self) -> None:
        """One-shot subscription so async display refreshes also update
        the combined context. Idempotent; cleaned up in shutdown()."""
        if self._combined_sub is not None or self._closed:
            return
        try:
            from core.event_bus import event_bus
            from core.event_catalog import LessonEvents
            self._combined_sub = event_bus.subscribe(
                LessonEvents.DISPLAY_CONTEXT_CHANGED,
                self._on_display_context_event)
        except Exception:
            self._combined_sub = None

    def _on_display_context_event(self, event) -> None:
        """Adapter published a new DisplayContext — refusion."""
        if self._closed:
            return
        try:
            self._refresh_combined()
        except Exception as exc:
            _log.debug("combined refresh on display event failed: %s",
                       exc)

    def _get_reco_engine(self):
        if self._reco_engine is None:
            from core.lesson_controller.recommendations import (
                RecommendationEngine)
            factory = self._reco_engine_factory or (
                lambda: RecommendationEngine())
            self._reco_engine = factory()
        return self._reco_engine

    def display_context(self):
        """Current DisplayContext (cached; UNKNOWN before first refresh)."""
        try:
            return self._get_display_adapter().context()
        except Exception:
            from core.lesson_controller.display_context import (
                DisplayContext)
            return DisplayContext()

    def refresh_display_context(self):
        """Force an authoritative re-detection (off the state lock)."""
        try:
            ctx = self._get_display_adapter().refresh()
        except Exception:
            ctx = self.display_context()
        self._refresh_combined()
        return ctx

    def recommendations(self, *, refresh: bool = True):
        """Current open recommendations (rule-evaluated, deduplicated).

        Fase 2.5/2.9: when CombinedLessonContext is available it is
        the ONLY proposal source — its rules are strictly richer
        (geometry/math gating, merged A+C, phase awareness). The
        legacy display-only rules run ONLY as fallback when the
        combined path is disabled (``context_aware_recommendations``
        pref off), so their weaker conditions can never bypass the
        stricter combined rules. Dedup/suppression uses the combined
        fingerprint when available (falls back to the display
        fingerprint for pure-display contexts).
        """
        from core.lesson_controller import preferences as lc_prefs
        from core.lesson_controller.recommendations import (
            _context_fingerprint, _safe_int)

        ctx = self.display_context()
        state = self.snapshot()
        prefs = lc_prefs.load_preferences()

        engine = self._get_reco_engine()
        combined = (self.combined_context()
                    if prefs.get("context_aware_recommendations", True)
                    else None)
        if refresh:
            proposals: list = []
            if combined is not None:
                proposals += engine.generate_combined(combined, prefs)
            else:
                # Legacy fallback ONLY — never alongside combined.
                proposals += engine.generate(ctx, state, prefs)
            # Teacher gates applied to the merged proposal set.
            if not prefs.get("show_informational_recommendations",
                             True):
                proposals = [p for p in proposals
                             if p.requires_consent]
            min_prio = _safe_int(prefs.get(
                "minimum_recommendation_priority", 0))
            if min_prio:
                proposals = [p for p in proposals
                             if p.priority >= min_prio]
            fp = (combined.fingerprint() if combined is not None
                  else _context_fingerprint(ctx))
            engine.set_context_fingerprint(fp)
            # Fase 2.8: suppression is keyed on the rule-relevant
            # projection — irrelevant metadata churn must not
            # silently re-arm dismissed/accepted recommendations.
            engine.set_relevance_fingerprint(
                combined.relevance_fingerprint()
                if combined is not None
                else _context_fingerprint(ctx))
            engine.collect(proposals, fp)
        return engine.open_items()

    def respond_to_recommendation(self, recommendation_id: str,
                                  accepted: bool):
        """Record accept/dismiss — NEVER executes the suggestion."""
        try:
            return self._get_reco_engine().respond(
                recommendation_id, accepted)
        except Exception:
            return None

    def mark_recommendation_shown(self, recommendation_id: str) -> bool:
        try:
            return self._get_reco_engine().mark_shown(recommendation_id)
        except Exception:
            return False

    # ---------------------------------------------------------------
    # Fase 2.3 — Mathematics Intelligence context (read-only)
    # ---------------------------------------------------------------

    def math_context(self):
        """Current MathContentContext (UNKNOWN before first update)."""
        with self._lock:
            if self._math_context is None:
                from core.lesson_controller.math_context import (
                    MathContentContext, MathReliability)
                return MathContentContext(
                    reliability=MathReliability.UNKNOWN,
                    source="none", detected_at=_utcnow())
            return self._math_context

    def update_math_context(self, source, *, message: str | None = None):
        """Update the math context from existing pipeline output.

        ``source`` may be a ``MathResponsePlan`` or a
        ``RequestIntelligence`` (G4.1–G4.4). The controller stores ONLY
        the normalized MathContentContext — never the raw plan.

        Returns the new context, or ``None`` when the update failed
        (a previous valid context is preserved). Publishes
        ``lesson.math_context.changed`` only when the fingerprint
        actually changed. No lesson/environment transition is ever
        triggered by this call.
        """
        from core.lesson_controller import math_context as mc

        try:
            # Duck-typing: RequestIntelligence carries
            # educational_context/difficulty; a bare plan does not.
            if hasattr(source, "educational_context") or hasattr(
                    source, "math_profile"):
                ctx = mc.context_from_request_intelligence(
                    source, message=message)
            else:
                ctx = mc.context_from_plan(source)
        except Exception as exc:
            _log.debug("math context update failed: %s", exc)
            return None

        fp = ctx.fingerprint()
        with self._lock:
            changed = fp != self._math_context_fp
            self._math_context = ctx
            self._math_context_fp = fp
        if changed:
            mc.publish_math_context_changed(ctx)
        self._refresh_combined()
        return ctx

    def refresh_math_context(self, message: str):
        """Run the EXISTING G4.1–G4.5 pipeline for ``message`` and store
        the resulting context. Returns the context or ``None`` on
        pipeline failure (previous context preserved)."""
        if not message or not str(message).strip():
            return None
        try:
            from core.intelligent_routing import analyze_request
            ri = analyze_request(str(message))
            # Pass the RequestIntelligence itself: the adapter builds
            # the plan via plan_for_message (keeps visualization specs
            # AND the G4.4 topic/level enrichments).
            return self.update_math_context(ri, message=message)
        except Exception as exc:
            _log.debug("math context refresh failed: %s", exc)
            return None

    # ---------------------------------------------------------------
    # Fase 2.4 — Combined Lesson Context (read-only fusion)
    # ---------------------------------------------------------------

    def combined_context(self):
        """Current CombinedLessonContext (cached; built lazily)."""
        with self._lock:
            ctx = self._combined
        if ctx is None:
            ctx = self._refresh_combined()
            if ctx is None:
                from core.lesson_controller.combined_context import (
                    CombinedLessonContext)
                return CombinedLessonContext()
        return ctx

    def refresh_combined_context(self):
        """Force a recombination from the current sources."""
        return self._refresh_combined()

    def _refresh_combined(self):
        """Recompute the fused context; publish on fingerprint change.

        Reads the three sources WITHOUT holding the state lock (the
        display adapter and math pipeline have their own), then stores
        under the lock. Never raises; a failed fusion keeps the
        previous combined context.
        """
        from core.lesson_controller import combined_context as cc
        from core.lesson_controller.display_context import (
            DisplayContext)
        try:
            # Read the display adapter ONLY if it already exists —
            # fusion must never trigger adapter/detector creation as a
            # side effect of a math or lifecycle update.
            adapter = self._display_adapter
            if adapter is not None:
                try:
                    disp = adapter.context()
                except Exception:
                    disp = DisplayContext()
            else:
                disp = DisplayContext()
            ctx = cc.combine_lesson_context(
                disp, self.math_context(), self.snapshot())
        except Exception as exc:
            _log.debug("combined context build failed: %s", exc)
            with self._lock:
                return self._combined
        fp = ctx.fingerprint()
        with self._lock:
            if fp == self._combined_fp:
                return self._combined
            self._combined = ctx
            self._combined_fp = fp
        try:
            cc.publish_combined_context_changed(ctx)
        except Exception:
            pass
        return ctx

    def shutdown(self) -> None:
        """Mark controller closed; unsubscribe display adapter too."""
        with self._lock:
            self._closed = True
        sub = self._combined_sub
        self._combined_sub = None
        if sub is not None:
            try:
                from core.event_bus import event_bus
                event_bus.unsubscribe(sub)
            except Exception:
                pass
        adapter = self._display_adapter
        if adapter is not None:
            try:
                adapter.shutdown()
            except Exception:
                pass
        self._release_display_watcher()

    @property
    def closed(self) -> bool:
        return self._closed

    def snapshot(self) -> LessonState:
        """Immutable copy of the current lesson state."""
        with self._lock:
            return self._state

    def get_profile(self, environment) -> Any:
        """Declarative profile for an environment mode (or None)."""
        return profiles.get_profile(environment)

    def describe(self) -> dict[str, Any]:
        """Compact diagnostics for UI/tests (see diagnostics.py)."""
        from core.lesson_controller import diagnostics
        return diagnostics.describe(self)

    # ---------------------------------------------------------------
    # Lifecycle transitions
    # ---------------------------------------------------------------

    def start_lesson(self, environment: EnvironmentMode | str =
                     EnvironmentMode.LAPTOP) -> TransitionResult:
        """IDLE → PREPARING with the requested environment."""
        env = self._coerce_env(environment)
        if env is None:
            return self._reject("start", self.snapshot(),
                                f"unknown environment {environment!r}")
        if self._closed:
            return self._reject("start", self.snapshot(),
                                "controller is shut down")

        def build(state: LessonState) -> LessonState:
            return LessonState(
                mode=LessonMode.PREPARING,
                environment=env,
                started_at=_utcnow(),
                last_transition_at=_utcnow(),
                revision=state.revision + 1,
            )

        return self._transition(
            "start", TransitionKind.LIFECYCLE,
            transitions.LIFECYCLE_GUARDS["start"],
            build_state=build, events=("mode_changed",))

    def begin_active(self) -> TransitionResult:
        """PREPARING → ACTIVE (the lesson is officially running)."""
        if self._closed:
            return self._reject("begin_active", self.snapshot(),
                                "controller is shut down")

        def build(state: LessonState) -> LessonState:
            return LessonState(
                mode=LessonMode.ACTIVE,
                environment=state.environment,
                previous_environment=state.previous_environment,
                started_at=state.started_at,
                last_transition_at=_utcnow(),
                revision=state.revision + 1,
            )

        def _side_effect() -> None:
            self._started_monotonic = time.monotonic()

        return self._transition(
            "begin_active", TransitionKind.LIFECYCLE,
            transitions.LIFECYCLE_GUARDS["begin_active"],
            build_state=build,
            events=("started", "mode_changed"),
            on_commit=_side_effect)

    def pause_lesson(self) -> TransitionResult:
        """ACTIVE → PAUSED."""
        if self._closed:
            return self._reject("pause", self.snapshot(),
                                "controller is shut down")
        return self._simple_lifecycle(
            "pause", LessonMode.PAUSED,
            transitions.LIFECYCLE_GUARDS["pause"],
            events=("paused", "mode_changed"))

    def resume_lesson(self) -> TransitionResult:
        """PAUSED → ACTIVE."""
        if self._closed:
            return self._reject("resume", self.snapshot(),
                                "controller is shut down")
        return self._simple_lifecycle(
            "resume", LessonMode.ACTIVE,
            transitions.LIFECYCLE_GUARDS["resume"],
            events=("resumed", "mode_changed"))

    def end_lesson(self) -> TransitionResult:
        """ACTIVE|PAUSED → ENDING."""
        if self._closed:
            return self._reject("end", self.snapshot(),
                                "controller is shut down")
        return self._simple_lifecycle(
            "end", LessonMode.ENDING,
            transitions.LIFECYCLE_GUARDS["end"],
            events=("ending", "mode_changed"))

    def finish_lesson(self) -> TransitionResult:
        """ENDING → IDLE (terminal cleanup step)."""
        if self._closed:
            return self._reject("finish", self.snapshot(),
                                "controller is shut down")

        def build(state: LessonState) -> LessonState:
            return LessonState(
                mode=LessonMode.IDLE,
                environment=EnvironmentMode.LAPTOP,
                previous_environment=state.environment,
                started_at=None,
                last_transition_at=_utcnow(),
                revision=state.revision + 1,
            )

        return self._transition(
            "finish", TransitionKind.LIFECYCLE,
            transitions.LIFECYCLE_GUARDS["finish"],
            build_state=build,
            events=("ended", "mode_changed"))

    def abort_preparation(self) -> TransitionResult:
        """PREPARING → IDLE (cancel before the lesson started)."""
        if self._closed:
            return self._reject("abort", self.snapshot(),
                                "controller is shut down")

        def build(state: LessonState) -> LessonState:
            return LessonState(
                mode=LessonMode.IDLE,
                environment=EnvironmentMode.LAPTOP,
                previous_environment=state.environment,
                started_at=None,
                last_transition_at=_utcnow(),
                revision=state.revision + 1,
            )

        return self._transition(
            "abort", TransitionKind.LIFECYCLE,
            transitions.LIFECYCLE_GUARDS["abort"],
            build_state=build,
            events=("mode_changed",))

    # ---------------------------------------------------------------
    # Environment transitions (only while ACTIVE)
    # ---------------------------------------------------------------

    def request_environment_change(
            self, environment: EnvironmentMode | str) -> TransitionResult:
        """Switch environment while ACTIVE (e.g. LAPTOP→PRESENTATION)."""
        env = self._coerce_env(environment)
        name = getattr(environment, "value", str(environment))
        if env is None:
            return self._reject(f"environment.{name}", self.snapshot(),
                                f"unknown environment {environment!r}")
        if self._closed:
            return self._reject(f"environment.{name}", self.snapshot(),
                                "controller is shut down")

        def build(state: LessonState) -> LessonState:
            return LessonState(
                mode=state.mode,
                environment=env,
                previous_environment=state.environment,
                started_at=state.started_at,
                last_transition_at=_utcnow(),
                revision=state.revision + 1,
            )

        return self._transition(
            f"environment.{name}", TransitionKind.ENVIRONMENT,
            transitions.ENVIRONMENT_GUARDS, env,
            build_state=build, events=("environment_changed",))

    # ---------------------------------------------------------------
    # Internals
    # ---------------------------------------------------------------

    @staticmethod
    def _coerce_env(environment) -> EnvironmentMode | None:
        try:
            return EnvironmentMode(environment)
        except (ValueError, TypeError):
            return None

    def _simple_lifecycle(self, name: str, target: LessonMode,
                          guards: list[Guard],
                          events: tuple[str, ...]) -> TransitionResult:
        """Lifecycle hop that keeps environment/started_at intact."""

        def build(state: LessonState) -> LessonState:
            return LessonState(
                mode=target,
                environment=state.environment,
                previous_environment=state.previous_environment,
                started_at=state.started_at,
                last_transition_at=_utcnow(),
                revision=state.revision + 1,
            )

        return self._transition(name, TransitionKind.LIFECYCLE,
                                guards, build_state=build,
                                events=events)

    def _transition(self, name: str, kind: TransitionKind,
                    guards: list[Guard], *guard_args,
                    build_state: Callable[[LessonState], LessonState],
                    events: tuple[str, ...] = (),
                    on_commit: Callable[[], None] | None = None
                    ) -> TransitionResult:
        """Generic guarded transition: guards → build → commit → publish.

        Guards and the commit happen under the lock; event publishing
        and ``on_commit`` run after it is released.
        """
        with self._lock:
            if self._closed:
                return self._reject_locked(name, self._state,
                                           "controller is shut down")
            state = self._state
            reason = transitions.run_guards(guards, state, *guard_args)
            if reason:
                return self._reject_locked(name, state, reason)
            new_state = build_state(state)
            previous = state
            self._state = new_state
            self._transitions_ok += 1
            self._last_success = {
                "transition": name,
                "at": new_state.last_transition_at,
                "mode": new_state.mode.value,
                "environment": new_state.environment.value,
            }
            result = TransitionResult(
                success=True,
                previous_state=previous.mode,
                current_state=new_state.mode,
                environment=new_state.environment,
                kind=kind,
                reason=name,
                revision=new_state.revision,
            )
        if on_commit is not None:
            try:
                on_commit()
            except Exception as exc:
                _log.debug("on_commit failed: %s", exc)
        self._publish_events(events, previous, new_state)
        self._refresh_combined()
        self._sync_display_watcher(previous.mode, new_state.mode)
        return result

    def _reject(self, name: str, state: LessonState,
                reason: str) -> TransitionResult:
        with self._lock:
            return self._reject_locked(name, state, reason)

    def _reject_locked(self, name: str, state: LessonState,
                       reason: str) -> TransitionResult:
        self._transitions_failed += 1
        self._last_rejected = {
            "transition": name,
            "reason": reason,
            "at": _utcnow(),
            "mode": state.mode.value,
        }
        _log.debug("transition rejected: %s — %s", name, reason)
        return TransitionResult(
            success=False,
            previous_state=state.mode,
            current_state=state.mode,
            environment=state.environment,
            kind=TransitionKind.LIFECYCLE,
            reason=reason,
            revision=state.revision,
        )

    def _publish_events(self, events: tuple[str, ...],
                        previous: LessonState,
                        current: LessonState) -> None:
        for ev in events:
            try:
                if ev == "started":
                    lesson_events.publish_started(current)
                elif ev == "paused":
                    lesson_events.publish_paused(current)
                elif ev == "resumed":
                    lesson_events.publish_resumed(current)
                elif ev == "ending":
                    lesson_events.publish_ending(current)
                elif ev == "ended":
                    lesson_events.publish_ended(current)
                elif ev == "mode_changed":
                    lesson_events.publish_mode_changed(previous, current)
                elif ev == "environment_changed":
                    lesson_events.publish_environment_changed(
                        previous.environment.value, current)
            except Exception as exc:  # publishing must never break state
                _log.debug("event publish failed (%s): %s", ev, exc)

    # ---------------------------------------------------------------
    # Lifecycle / shutdown — implemented above (Fase 2.2 section).
    # ---------------------------------------------------------------


# ---------------------------------------------------------------------------
# Singleton accessor
# ---------------------------------------------------------------------------

_controller: LessonController | None = None
_controller_lock = threading.Lock()


def get_controller() -> LessonController:
    """Return the process-wide LessonController (lazy singleton)."""
    global _controller
    if _controller is None:
        with _controller_lock:
            if _controller is None:
                _controller = LessonController()
    return _controller


def reset_controller() -> None:
    """Test helper: drop the singleton so a fresh one is created."""
    global _controller
    with _controller_lock:
        if _controller is not None:
            _controller.shutdown()
        _controller = None
