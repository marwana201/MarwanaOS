"""Typed, immutable models for the Lesson Controller core.

Two separate dimensions (Fase 2.1 architecture correction):

- ``LessonMode`` — *lifecycle* of a lesson session
  (IDLE → PREPARING → ACTIVE ⇄ PAUSED → ENDING → IDLE).
- ``EnvironmentMode`` — *where* the lesson happens
  (LAPTOP / PRESENTATION / INTERACTIVE_BOARD). It can change freely
  while ACTIVE; Mathematics is content context, not an environment.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class LessonMode(str, Enum):
    """Lesson lifecycle status — the ONLY lesson truth source."""

    IDLE = "idle"
    PREPARING = "preparing"
    ACTIVE = "active"
    PAUSED = "paused"
    ENDING = "ending"


class EnvironmentMode(str, Enum):
    """Where the lesson takes place (screen environment)."""

    LAPTOP = "laptop"
    PRESENTATION = "presentation"
    INTERACTIVE_BOARD = "interactive_board"


class TransitionKind(str, Enum):
    """What kind of state change a transition performs."""

    LIFECYCLE = "lifecycle"          # mode changes (start/pause/end/...)
    ENVIRONMENT = "environment"      # environment switch while ACTIVE


@dataclass(frozen=True)
class LessonProfile:
    """Declarative profile for an environment mode.

    Profiles describe *preferences and capabilities only* — they never
    open apps, move windows or change display settings themselves.
    """

    profile_id: str
    environment: EnvironmentMode
    desired_apps: tuple[str, ...] = ()
    layout_preferences: dict[str, Any] = field(default_factory=dict)
    notification_policy: str = "normal"   # "quiet" | "normal" | "lesson"
    hints: tuple[str, ...] = ()

    def validate(self) -> list[str]:
        """Return a list of problems; empty means valid."""
        problems: list[str] = []
        if not self.profile_id:
            problems.append("profile_id is empty")
        if not isinstance(self.environment, EnvironmentMode):
            problems.append("environment is not an EnvironmentMode")
        if self.notification_policy not in (
                "quiet", "normal", "lesson"):
            problems.append(
                f"unknown notification_policy {self.notification_policy!r}")
        if not isinstance(self.desired_apps, tuple):
            problems.append("desired_apps must be a tuple")
        return problems


@dataclass(frozen=True)
class TransitionResult:
    """Outcome of a transition attempt — always returned, never raised
    for *rejected* transitions (guards are normal control flow)."""

    success: bool
    previous_state: LessonMode
    current_state: LessonMode
    environment: EnvironmentMode
    kind: TransitionKind
    reason: str = ""
    error: str | None = None
    revision: int = 0


@dataclass(frozen=True)
class LessonState:
    """Immutable snapshot of the lesson lifecycle + environment."""

    mode: LessonMode = LessonMode.IDLE
    environment: EnvironmentMode = EnvironmentMode.LAPTOP
    previous_environment: EnvironmentMode | None = None
    started_at: str | None = None
    last_transition_at: str | None = None
    pending_transition: str | None = None   # name of in-flight op (future)
    revision: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode.value,
            "environment": self.environment.value,
            "previous_environment": (
                self.previous_environment.value
                if self.previous_environment else None),
            "started_at": self.started_at,
            "last_transition_at": self.last_transition_at,
            "pending_transition": self.pending_transition,
            "revision": self.revision,
        }


@dataclass(frozen=True)
class Recommendation:
    """A single advisory suggestion.

    Lifecycle (Fase 2.2): ``status`` moves new → shown →
    accepted | dismissed | expired. Accepting records the teacher's
    choice ONLY — it never executes the suggested action itself.
    """

    recommendation_id: str
    type: str                     # e.g. "environment.presentation"
    title: str
    description: str = ""
    source_context: str = ""      # which context produced it
    confidence: str = "low"       # "high" | "medium" | "low"
    requires_consent: bool = True
    expires_at: str | None = None
    status: str = "new"           # new|shown|accepted|dismissed|expired
    created_at: str = ""
    responded_at: str | None = None
    # Fase 2.5 — deterministic ordering + provenance (defaults keep
    # Fase 2.2 items source-compatible).
    priority: int = 50            # higher = more relevant (100>90>40>10)
    category: str = ""            # "environment" | "lesson" | "status"
    context_fingerprint: str = "" # CombinedLessonContext.fingerprint()

    def to_dict(self) -> dict[str, Any]:
        return {
            "recommendation_id": self.recommendation_id,
            "type": self.type,
            "title": self.title,
            "description": self.description,
            "source_context": self.source_context,
            "confidence": self.confidence,
            "requires_consent": self.requires_consent,
            "expires_at": self.expires_at,
            "status": self.status,
            "created_at": self.created_at,
            "responded_at": self.responded_at,
            "priority": self.priority,
            "category": self.category,
            "context_fingerprint": self.context_fingerprint,
        }
