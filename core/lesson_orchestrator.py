"""core.lesson_orchestrator — thin coordination boundary (Inc. 3.2).

Coordinates the TWO existing state machines without owning either:

- ``LessonController`` — lesson session lifecycle + environment.
- ``LessonWorkflow``   — lesson content pipeline (preview→deliver).

The orchestrator adds ONLY session correlation (workflow
``request_id`` ↔ controller session) and explicit idempotent
verbs. It stores no competing lifecycle state — ``snapshot()``
always delegates to the controller.

Failure attribution: every result carries ``subsystem``
("controller" | "workflow" | "delivery") so callers can tell
which component failed. No subsystem failure is hidden behind a
generic success.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any

from core.lesson_controller.models import EnvironmentMode
from core.lesson_controller.state import get_controller
from core import lesson_workflow as lw

try:
    from core.logger import get_logger
    _log = get_logger("lesson_orchestrator")
except Exception:  # pragma: no cover
    import logging
    _log = logging.getLogger("lesson_orchestrator")


@dataclass(frozen=True)
class OrchestrationResult:
    """Outcome of an orchestrator verb — subsystem-attributed."""
    ok: bool
    subsystem: str                  # controller|workflow|delivery|session
    action: str
    reason: str = ""
    session_id: str | None = None
    workflow: Any = None            # LessonWorkflow | None
    detail: dict | None = None


class LessonOrchestrator:
    """Coordinates one lesson session across controller + workflow.

    Not a singleton — callers may create per-session instances,
    but the common path is one orchestrator per lesson. All verbs
    are idempotent: repeated calls return the existing result
    rather than duplicating work.
    """

    def __init__(self, environment: EnvironmentMode | str =
                 EnvironmentMode.LAPTOP) -> None:
        self._lock = threading.RLock()
        self._env = environment
        self._workflow: Any = None      # LessonWorkflow | None
        self._session_id: str | None = None
        self._ended = False

    # ---------------------------------------------------------------
    # Session info
    # ---------------------------------------------------------------

    @property
    def session_id(self) -> str | None:
        """Workflow request_id — the lesson's content identity."""
        return self._session_id

    @property
    def workflow(self):
        return self._workflow

    def snapshot(self):
        """Delegate to controller — never caches lifecycle state."""
        return get_controller().snapshot()

    # ---------------------------------------------------------------
    # Prepare — controller PREPARING + workflow content pipeline
    # ---------------------------------------------------------------

    def prepare(self, request_text: str) -> OrchestrationResult:
        """Start a lesson session AND build its content workflow.

        Order: controller.start_lesson() first (session exists even
        if content fails), then workflow.start(). A workflow failure
        leaves the controller in PREPARING — the caller may abort
        or retry content without losing the session.
        """
        text = (request_text or "").strip()
        if not text:
            return OrchestrationResult(
                False, "session", "prepare", "empty request")
        with self._lock:
            if self._workflow is not None:
                return OrchestrationResult(
                    True, "session", "prepare",
                    "already prepared", session_id=self._session_id,
                    workflow=self._workflow)
            if self._ended:
                return OrchestrationResult(
                    False, "session", "prepare",
                    "orchestrator already ended")

            ctl = get_controller()
            snap = ctl.snapshot()
            if snap.mode.value != "idle":
                return OrchestrationResult(
                    False, "controller", "prepare",
                    f"controller not idle ({snap.mode.value})")

            tr = ctl.start_lesson(self._env)
            if not tr.success:
                return OrchestrationResult(
                    False, "controller", "prepare",
                    tr.reason or "start rejected")

            try:
                wf = lw.start(text)
            except lw.WorkflowClarify as e:
                return OrchestrationResult(
                    False, "workflow", "prepare",
                    f"clarify: {e}", detail={"clarify": str(e)})
            except Exception as e:
                _log.debug("workflow build failed: %s", e)
                return OrchestrationResult(
                    False, "workflow", "prepare",
                    f"{type(e).__name__}: {e}")

            if wf is None:
                return OrchestrationResult(
                    False, "workflow", "prepare",
                    "not a lesson request")

            self._workflow = wf
            self._session_id = wf.request_id
            return OrchestrationResult(
                True, "session", "prepare",
                "prepared", session_id=self._session_id,
                workflow=wf,
                detail={"mode": ctl.snapshot().mode.value})

    # ---------------------------------------------------------------
    # Lifecycle verbs — thin delegates to controller
    # ---------------------------------------------------------------

    def begin(self) -> OrchestrationResult:
        """PREPARING → ACTIVE. Content stays teacher-controlled."""
        return self._lifecycle("begin", lambda c: c.begin_active())

    def pause(self) -> OrchestrationResult:
        return self._lifecycle("pause", lambda c: c.pause_lesson())

    def resume(self) -> OrchestrationResult:
        return self._lifecycle("resume", lambda c: c.resume_lesson())

    def end(self) -> OrchestrationResult:
        """ACTIVE|PAUSED → ENDING. Does NOT delete content."""
        with self._lock:
            if self._ended:
                return OrchestrationResult(
                    True, "session", "end", "already ended",
                    session_id=self._session_id)
        res = self._lifecycle("end", lambda c: c.end_lesson())
        if res.ok:
            with self._lock:
                self._ended = True
        return res

    def finish(self) -> OrchestrationResult:
        """ENDING → IDLE. Terminal cleanup."""
        res = self._lifecycle("finish", lambda c: c.finish_lesson())
        if res.ok:
            with self._lock:
                self._ended = True
        return res

    def abort(self) -> OrchestrationResult:
        """PREPARING → IDLE. Cancels session + marks workflow."""
        with self._lock:
            wf = self._workflow
        if wf is not None:
            try:
                wf.status = "cancelled"
            except Exception:
                pass
        res = self._lifecycle("abort", lambda c: c.abort_preparation())
        if res.ok:
            with self._lock:
                self._ended = True
        return res

    # ---------------------------------------------------------------
    # Delivery — uses EXISTING workflow→whiteboard contract
    # ---------------------------------------------------------------

    def delivery_request(self):
        """Return the ``ToolRequest`` for whiteboard.add_lesson.

        The orchestrator does NOT execute delivery — the caller
        (chat/executor) runs the existing ToolExecutor path so
        permission, confirmation and idempotency stay intact.
        Returns ``None`` when no workflow is prepared.
        """
        with self._lock:
            wf = self._workflow
        if wf is None:
            return None
        return lw.to_tool_request(wf)

    def mark_delivered(self, result: dict | None) -> OrchestrationResult:
        """Record delivery outcome on the workflow.

        ``result`` is the deliver_lesson()-dict. Success is claimed
        ONLY on ``ok`` + ``document_id`` — same honesty rule as
        ``placement_message``. The workflow status is updated;
        lesson content is never deleted by end/finish.
        """
        with self._lock:
            wf = self._workflow
        if wf is None:
            return OrchestrationResult(
                False, "workflow", "deliver", "no workflow")
        res = result if isinstance(result, dict) else {}
        if res.get("ok") and res.get("document_id"):
            wf.placed = res
            wf.status = "done"
            return OrchestrationResult(
                True, "delivery", "deliver",
                "delivered", session_id=self._session_id,
                workflow=wf,
                detail={"document_id": res.get("document_id")})
        return OrchestrationResult(
            False, "delivery", "deliver",
            res.get("error") or "delivery failed",
            session_id=self._session_id, workflow=wf)

    # ---------------------------------------------------------------
    # Internals
    # ---------------------------------------------------------------

    def _lifecycle(self, action: str, call) -> OrchestrationResult:
        try:
            tr = call(get_controller())
        except Exception as e:
            _log.debug("%s failed: %s", action, e)
            return OrchestrationResult(
                False, "controller", action,
                f"{type(e).__name__}: {e}")
        if tr.success:
            return OrchestrationResult(
                True, "controller", action, tr.reason or "ok",
                session_id=self._session_id, workflow=self._workflow)
        return OrchestrationResult(
            False, "controller", action,
            tr.reason or "rejected",
            session_id=self._session_id, workflow=self._workflow)


__all__ = ["LessonOrchestrator", "OrchestrationResult"]
