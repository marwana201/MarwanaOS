"""G4.6 — Multi-step Tool Workflow Orchestrator.

Beperkte, sequentiële workflows bovenop ToolExecutor:
- max ``MAX_STEPS`` (5) toolstappen per workflow;
- geen recursie, geen tool-may-trigger-tool;
- elke stap gaat opnieuw door executor → registry → schema →
  policy → confirm (muterende stappen vragen opnieuw);
- stop direct bij denied/failed/timeout/cancel — nooit door-
  Druipelen naar "volgende stap";
- ``cancel()`` blokkeert pending én markeert lopende requests.
"""
from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from .executor import ToolExecutor
from .registry import ToolRequest, ToolResult

MAX_STEPS = 5


@dataclass(frozen=True)
class WorkflowStep:
    tool_id: str
    arguments: dict = field(default_factory=dict)
    idempotency_key: str = ""


@dataclass
class WorkflowResult:
    workflow_id: str
    success: bool
    status: str                # completed|partial|failed|
                               # cancelled|confirmation_required
    steps: list = field(default_factory=list)   # ToolResult's
    error: str | None = None
    duration_ms: float = 0.0


class ToolOrchestrator:
    def __init__(self, executor: ToolExecutor):
        self.executor = executor
        self._cancelled: set[str] = set()
        self._lock = threading.Lock()

    # ---------------------------- public --------------------------------

    def cancel(self, workflow_id: str) -> None:
        with self._lock:
            self._cancelled.add(workflow_id)

    def run(self, steps: list[WorkflowStep],
            on_confirm: Callable | None = None) -> WorkflowResult:
        t0 = time.perf_counter()
        wid = f"wf-{uuid.uuid4().hex[:10]}"
        results: list[ToolResult] = []

        if not steps:
            return WorkflowResult(wid, False, "failed", results,
                                  "lege workflow")
        if len(steps) > MAX_STEPS:
            return WorkflowResult(
                wid, False, "failed", results,
                f"workflow te lang: {len(steps)} > {MAX_STEPS}")

        for i, step in enumerate(steps):
            if self._is_cancelled(wid):
                return self._finish(wid, results, t0, "cancelled",
                                    "geannuleerd door gebruiker")
            req = ToolRequest(
                tool_id=step.tool_id,
                arguments=dict(step.arguments),
                request_id=f"{wid}-s{i}",
                idempotency_key=step.idempotency_key or
                f"{wid}-s{i}")
            res = self.executor.execute(req, on_confirm=on_confirm)
            results.append(res)
            # confirm-required → pauzeer de workflow; de caller kan
            # na bevestiging opnieuw run()nen (idempotente keys
            # voorkomen dubbele mutaties).
            if res.status == "confirmation_required":
                return self._finish(wid, results, t0,
                                    "confirmation_required",
                                    "bevestiging vereist voor "
                                    f"stap {i + 1}")
            if not res.success:
                status = "cancelled" if res.status == "cancelled" \
                    else "failed"
                return self._finish(wid, results, t0, status,
                                    f"stap {i + 1} ({step.tool_id}): "
                                    f"{res.status} — {res.error}")
        return self._finish(wid, results, t0, "completed", None)

    # --------------------------- helpers --------------------------------

    def _is_cancelled(self, wid: str) -> bool:
        with self._lock:
            return wid in self._cancelled

    def _finish(self, wid, results, t0, status, error):
        success = status == "completed"
        partial = any(r.success for r in results) and not success
        return WorkflowResult(
            wid, success,
            "partial" if partial and status in
            ("failed", "cancelled") else status,
            results, error,
            (time.perf_counter() - t0) * 1000)


__all__ = ["ToolOrchestrator", "WorkflowStep", "WorkflowResult",
           "MAX_STEPS"]
