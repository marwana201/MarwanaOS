"""G4.6 — Permission & Confirmation Engine.

Decideert of een ToolRequest uitgevoerd mag worden en of een
expliciete gebruikersbevestiging vereist is. Pure functie van
(ToolDefinition, arguments) — geen state, geen model-input.

Regels:
- permission_level is eigendom van de registry; een tool kan
  die nooit zelf verlagen (wordt afgedwongen in __post_init__).
- Level 3 (gevoelig/destructief) is standaard niet uitvoerbaar.
- Bevestiging is single-use en bound aan request_id.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .registry import (LEVEL_APP, LEVEL_MUTATING, LEVEL_READONLY,
                       LEVEL_SENSITIVE, ToolDefinition,
                       ToolRequest)


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    requires_confirmation: bool
    reason: str
    level: int = LEVEL_READONLY


def evaluate(tool: ToolDefinition,
             request: ToolRequest | None = None) -> PolicyDecision:
    """Evalueer of deze tool voor dit request mag draaien."""
    if not tool.enabled:
        return PolicyDecision(False, False, "tool is uitgeschakeld",
                              tool.permission_level)
    lvl = tool.permission_level
    if lvl == LEVEL_SENSITIVE:
        return PolicyDecision(
            False, False,
            "gevoelige/destructieve tools zijn niet beschikbaar "
            "in G4.6", lvl)
    needs_confirm = tool.requires_confirmation or \
        lvl >= LEVEL_MUTATING
    reason = {
        LEVEL_READONLY: "read-only — geen bevestiging vereist",
        LEVEL_APP: "applicatie-actie — beperkt, geen confirm "
                   "tenzij tool dat eist",
        LEVEL_MUTATING: "muteert bestaande data — bevestiging "
                        "vereist",
    }.get(lvl, "onbekend niveau")
    return PolicyDecision(True, needs_confirm, reason, lvl)


class ConfirmationBroker:
    """Single-use bevestigingen, bound aan request_id.

    De UI roept ``request_confirmation`` aan om een pending
    token te registreren en ``resolve`` met de keuze van de
    gebruiker. Een confirm geldt uitsluitend voor dat ene
    request; replay of andere args faalt.
    """

    def __init__(self):
        self._pending: dict[str, dict] = {}
        # M6-4: _used als geordende dict i.p.v. set — FIFO-evictie
        # houdt de broker gebounded zonder alle tokens te vergeten.
        self._used: dict[str, bool] = {}

    def request_confirmation(self, request: ToolRequest,
                             tool: ToolDefinition,
                             summary: str) -> str:
        token = f"cfm-{request.request_id}"
        # M6-4: pending-bevestigingen zijn kortstondig; bij extreme
        # druk de oudste droppen (nooit de nieuwe).
        while len(self._pending) >= 256:
            self._pending.pop(next(iter(self._pending)))
        self._pending[token] = {
            "request_id": request.request_id,
            "tool_id": tool.tool_id,
            "arguments": dict(request.arguments),
            "summary": summary[:300],
        }
        return token

    def resolve(self, token: str, approved: bool) -> bool:
        """Keur een pending confirm goed/af. Retourneert of de
        token geldig was (en nu verbruikt is)."""
        if token in self._used or token not in self._pending:
            return False
        self._used[token] = True
        while len(self._used) > 4096:
            self._used.pop(next(iter(self._used)))
        del self._pending[token]
        return approved

    def consume(self, token: str,
                request: ToolRequest) -> bool:
        """Valideer dat ``token`` bij exact dit request hoort
        (zelfde request_id én argumenten)."""
        if token in self._used or token not in self._pending:
            return False
        p = self._pending[token]
        if p["request_id"] != request.request_id or \
                p["arguments"] != dict(request.arguments):
            return False
        return self.resolve(token, True)

    def pending(self) -> list[dict]:
        return [dict(v) for v in self._pending.values()]


__all__ = ["PolicyDecision", "evaluate", "ConfirmationBroker"]
