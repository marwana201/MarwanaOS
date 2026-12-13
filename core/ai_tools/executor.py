"""G4.6 — Tool Execution Engine.

De **enige** route voor AI-geïnitieerde tooluitvoering:
- ToolRequest → registry lookup → schema-validatie → policy →
  (eventueel) bevestiging → handler → ToolResult.
- Nooit directe uitvoering vanuit modeloutput; arguments zijn
  gevalideerde dicts, geen code.
- Timeouts via daemon-thread; annulering via threading.Event.
- Idempotency: clients kunnen een ``idempotency_key`` meegeven;
  voltooide keys worden kort gecached (best-effort).
"""
from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable

from .policy import (ConfirmationBroker, evaluate)
from .registry import (ToolDefinition, ToolRegistry,
                       ToolRequest, ToolResult,
                       audit_event, validate_arguments)

MAX_OUTPUT_CHARS = 8000
_MAX_DEPTH = 6


def _sanitize_for_log(value: Any, depth: int = 0) -> Any:
    """Recursief args klonen met afkap; keys die op secrets
    lijken worden gehasht."""
    if depth > _MAX_DEPTH:
        return "…"
    if isinstance(value, dict):
        out = {}
        for k, v in list(value.items())[:40]:
            kl = str(k).lower()
            if any(s in kl for s in
                   ("key", "token", "secret", "password", "pass")):
                out[str(k)] = "<redacted>"
            else:
                out[str(k)] = _sanitize_for_log(v, depth + 1)
        return out
    if isinstance(value, (list, tuple)):
        return [_sanitize_for_log(v, depth + 1)
                for v in list(value)[:40]]
    if isinstance(value, str) and len(value) > 200:
        return value[:200] + "…"
    return value


def _truncate_output(output: Any) -> Any:
    """Output normaliseren + begrenzen; dicts/lijsten worden
    gerecurseerd, strings afgekapt."""
    try:
        blob = json.dumps(output, ensure_ascii=False, default=str)
    except Exception:
        return str(output)[:MAX_OUTPUT_CHARS]
    if len(blob) <= MAX_OUTPUT_CHARS:
        return output
    if isinstance(output, str):
        return output[:MAX_OUTPUT_CHARS] + "…[afgekapt]"
    # te groot: samenvatting i.p.v. halve JSON
    return {"_truncated": True,
            "_preview": blob[:MAX_OUTPUT_CHARS] + "…"}


class ToolExecutor:
    """Central executor. Bevat optioneel een ConfirmationBroker
    en een register van completed idempotency keys."""

    def __init__(self, registry: ToolRegistry,
                 broker: ConfirmationBroker | None = None):
        self.registry = registry
        self.broker = broker or ConfirmationBroker()
        self._cancel_events: dict[str, threading.Event] = {}
        self._idem_done: dict[str, str] = {}   # key → request_id
        self._idem_lock = threading.Lock()
        self._lock = threading.Lock()

    # --------------------------- public API ---------------------------

    def execute(self, request: ToolRequest,
                confirm_token: str | None = None,
                on_confirm: Callable[[ToolDefinition,
                                      ToolRequest], bool] | None = None
                ) -> ToolResult:
        """Voer één toolrequest uit.

        ``on_confirm`` is de UI-hook: voor tools die bevestiging
        vereisen wordt ``on_confirm(tool, request) -> bool``
        aangeroepen; ``False`` = annuleren. Geen hook → de request
        komt terug als ``confirmation_required`` (follow-up).
        """
        t0 = time.perf_counter()
        tool = self.registry.get(request.tool_id)

        def _res(status, success=False, output=None, error=None,
                 followup=False):
            return ToolResult(
                success=success, status=status, output=output,
                error=error, tool_id=request.tool_id,
                request_id=request.request_id,
                duration_ms=(time.perf_counter() - t0) * 1000,
                requires_followup=followup)

        # --- idempotency: zelfde key + voltooide request → replay ---
        with self._idem_lock:
            prev = self._idem_done.get(request.idempotency_key)
        if prev == request.request_id:
            return _res("completed", success=True,
                        output={"idempotent_replay": True,
                                "request_id": prev})

        if tool is None:
            audit_event({"event": "tool_denied",
                         "tool_id": request.tool_id,
                         "reason": "unknown_tool",
                         "request_id": request.request_id})
            return _res("denied", error="onbekende tool")

        # --- argumentvalidatie ---
        errors = validate_arguments(tool.input_schema,
                                    request.arguments)
        if errors:
            audit_event({"event": "tool_denied",
                         "tool_id": tool.tool_id,
                         "reason": "invalid_arguments",
                         "errors": errors[:5],
                         "request_id": request.request_id})
            return _res("denied",
                        error="ongeldige argumenten: "
                              + "; ".join(errors[:3]))

        # --- policy ---
        decision = evaluate(tool, request)
        if not decision.allowed:
            audit_event({"event": "tool_denied",
                         "tool_id": tool.tool_id,
                         "reason": decision.reason,
                         "level": decision.level,
                         "request_id": request.request_id})
            return _res("denied", error=decision.reason)

        # --- bevestiging ---
        if decision.requires_confirmation:
            approved = False
            if confirm_token and self.broker.consume(
                    confirm_token, request):
                approved = True
            elif on_confirm is not None:
                try:
                    approved = bool(on_confirm(tool, request))
                except Exception:
                    approved = False
            if not approved:
                # Als er een broker is: registreer pending zodat de
                # UI later kan resolven; anders dry-run denied.
                if self.broker is not None:
                    self.broker.request_confirmation(
                        request, tool,
                        f"{tool.name}: {request.tool_id} "
                        f"{_sanitize_for_log(request.arguments)}")
                return _res("confirmation_required",
                            followup=True,
                            output={"tool_id": tool.tool_id,
                                    "arguments":
                                        _sanitize_for_log(
                                            request.arguments),
                                    "permission_level":
                                        decision.level},
                            error="bevestiging vereist")

        # --- annulering vóór start ---
        cancel = self._cancel_events.get(request.request_id)
        if cancel is not None and cancel.is_set():
            return _res("cancelled", error="geannuleerd vóór start")

        # --- uitvoering met timeout ---
        box: dict[str, Any] = {}
        done = threading.Event()

        def _run():
            try:
                out = tool.handler(**dict(request.arguments))
                box["out"] = out
                box["ok"] = True
            except Exception as exc:  # noqa: BLE001
                box["err"] = f"{type(exc).__name__}: {exc}"
            finally:
                done.set()

        th = threading.Thread(target=_run, daemon=True,
                              name=f"tool-{tool.tool_id}")
        th.start()
        finished = done.wait(timeout=max(0.05, tool.timeout))
        # M6-4:(cancel)eventis na afloop niet meer nodig — opschonen
        # zodat _cancel_events niet oneindig groeit.
        self.release(request.request_id)
        if not finished:
            self.request_cancel(request.request_id)
            self.release(request.request_id)  # markeren + direct opruimen
            audit_event({"event": "tool_timeout",
                         "tool_id": tool.tool_id,
                         "request_id": request.request_id})
            return _res("timeout",
                        error=f"timeout na {tool.timeout}s")
        if box.get("ok"):
            output = _truncate_output(box["out"])
            with self._idem_lock:
                # M6-4: FIFO-evictie i.p.v. clear-all — een volle
                # cache mag niet álle idempotency forgetten.
                while len(self._idem_done) >= 512:
                    self._idem_done.pop(next(iter(self._idem_done)))
                self._idem_done[request.idempotency_key] = \
                    request.request_id
            audit_event({"event": "tool_completed",
                         "tool_id": tool.tool_id,
                         "level": decision.level,
                         "duration_ms": round(
                             (time.perf_counter() - t0) * 1000, 2),
                         "request_id": request.request_id})
            return _res("completed", success=True, output=output)
        audit_event({"event": "tool_failed",
                     "tool_id": tool.tool_id,
                     "error": str(box.get("err"))[:200],
                     "request_id": request.request_id})
        return _res("failed", error=box.get("err", "onbekende fout"))

    # ------------------------- cancellation ---------------------------

    def request_cancel(self, request_id: str) -> bool:
        """Markeer een request als geannuleerd. Werkt voor
        lopende én nog-startende requests."""
        with self._lock:
            ev = self._cancel_events.setdefault(
                request_id, threading.Event())
            # M6-4: harde bovengrens — een late cancel op een
            # afgeronde request mag de map niet oneindig laten groeien.
            while len(self._cancel_events) > 256:
                self._cancel_events.pop(next(iter(self._cancel_events)))
        ev.set()
        return True

    def release(self, request_id: str) -> None:
        with self._lock:
            self._cancel_events.pop(request_id, None)


__all__ = ["ToolExecutor", "MAX_OUTPUT_CHARS"]
