"""Combined Lesson Context — deterministic fusion of the two
independent read-only context sources (Fase 2.4).

``combine_lesson_context`` merges a ``DisplayContext`` (screen
environment), a ``MathContentContext`` (lesson content) and the
``LessonState`` (lifecycle/environment) into one immutable,
descriptive snapshot.

Hard rules:
- NO new classification, math analysis, screen detection, AI/LLM
  call, polling thread, GUI import, display mutation or automatic
  transition of any kind.
- The function is pure: same inputs → same outputs (except the
  explicit ``detected_at`` timestamp, which is excluded from
  ``fingerprint()``).
- Source objects are never mutated and never copied wholesale —
  only the scalar fields needed for interpretation are lifted.

Reliability:
- ``display_reliability`` / ``math_reliability`` are passed through
  unchanged — uncertainty is never averaged away.
- ``overall_reliability`` is the WEAKEST of the two sources on the
  ladder UNKNOWN < DEGRADED < PARTIAL < RELIABLE. It can never exceed
  the least reliable essential source.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from core.lesson_controller.display_context import (
    DisplayContext, DisplayReliability)
from core.lesson_controller.math_context import (
    MathContentContext, MathReliability)
from core.lesson_controller.models import LessonState

try:
    from core.logger import get_logger
    _log = get_logger("lesson_controller.combined_context")
except Exception:  # pragma: no cover
    import logging
    _log = logging.getLogger("lesson_controller.combined_context")


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class OverallReliability(str, enum.Enum):
    """Combined trust level — always bounded by the weakest source."""

    RELIABLE = "reliable"
    PARTIAL = "partial"
    DEGRADED = "degraded"
    UNKNOWN = "unknown"


# Shared ladder across DisplayReliability / MathReliability /
# OverallReliability (all str-enums with identical values).
_RANK = {
    "unknown": 0,
    "degraded": 1,
    "partial": 2,
    "reliable": 3,
}

_RELIABLE_ENOUGH = ("reliable", "partial")


def _rank(reliability: Any) -> int:
    return _RANK.get(getattr(reliability, "value", reliability), 0)


def _overall(display_rel: Any, math_rel: Any) -> OverallReliability:
    worst = min(_rank(display_rel), _rank(math_rel))
    for rel in OverallReliability:
        if _RANK[rel.value] == worst:
            return rel
    return OverallReliability.UNKNOWN


# ---------------------------------------------------------------------------
# Derived signals — descriptive only, evidence-gated, deterministic
# ---------------------------------------------------------------------------

_GEOMETRY_HINTS = ("meet", "geom")   # meetkunde / geometry / …


def _is_geometry_topic(topic: str | None) -> bool:
    if not topic:
        return False
    t = topic.lower()
    return any(h in t for h in _GEOMETRY_HINTS)


def derive_signals(display: DisplayContext,
                   math: MathContentContext,
                   state: LessonState) -> tuple[str, ...]:
    """Deterministic descriptive signals from the fused context.

    A signal is emitted ONLY when the underlying evidence is present
    and the relevant source reliability is sufficient. Signals never
    trigger actions — they are labels for later consumers (2.5+).
    """
    sig: list[str] = []

    display_ok = display.reliability.value in _RELIABLE_ENOUGH
    math_ok = (math.is_mathematical
               and math.reliability.value in _RELIABLE_ENOUGH)

    if math_ok:
        sig.append("math_context_available")
    if display.reliability == DisplayReliability.RELIABLE:
        sig.append("display_context_reliable")
    if display.reliability in (DisplayReliability.DEGRADED,
                               DisplayReliability.UNKNOWN):
        sig.append("display_context_unreliable")
    if display.reliability == DisplayReliability.PARTIAL:
        sig.append("display_context_partial")

    if (display_ok and display.external_available
            and math_ok and math.visualization_available):
        sig.append("external_display_with_math_visualization")
    if (display_ok and display.interactive_board_likely
            and math_ok and _is_geometry_topic(math.topic)):
        sig.append("interactive_board_with_geometry_context")
    if (display_ok and math_ok
            and display.monitor_count <= 1
            and not display.external_available):
        sig.append("math_lesson_single_screen")
    if (display.reliability == DisplayReliability.PARTIAL
            and math.reliability == MathReliability.PARTIAL):
        sig.append("both_contexts_partial")
    if (display.reliability == DisplayReliability.DEGRADED
            or math.reliability == MathReliability.DEGRADED):
        sig.append("context_source_degraded")

    return tuple(sorted(sig))


# ---------------------------------------------------------------------------
# CombinedLessonContext
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CombinedLessonContext:
    """One descriptive snapshot of lesson environment + content.

    Deliberately stores ONLY lifted scalar fields — not the full
    DisplayContext/MathContentContext objects — so the combined view
    stays compact and cannot silently couple consumers to source
    internals. Source reliabilities are preserved verbatim.
    """

    # lifecycle / environment (from LessonState)
    lesson_mode: str = "idle"
    environment_mode: str = "laptop"
    lesson_revision: int = 0

    # display source (lifted)
    display_reliability: str = "unknown"
    monitor_count: int = 0
    external_available: bool = False
    projector_likely: bool = False
    interactive_board_likely: bool = False
    display_confidence: str = "unknown"

    # math source (lifted)
    math_reliability: str = "unknown"
    is_mathematical: bool = False
    subject_area: str | None = None
    topic: str | None = None
    task_type: str | None = None
    lesson_phase: str | None = None
    representations: tuple[str, ...] = ()
    visualization_available: bool = False
    visualization_type: str | None = None
    difficulty_level: int | None = None
    education_level: str | None = None

    # fusion results
    overall_reliability: str = "unknown"
    context_warnings: tuple[str, ...] = ()
    signals: tuple[str, ...] = ()

    detected_at: str = ""

    def fingerprint(self) -> str:
        """Stable signature — excludes volatile ``detected_at``."""
        return "|".join([
            self.lesson_mode, self.environment_mode,
            str(self.lesson_revision),
            self.display_reliability, str(self.monitor_count),
            str(self.external_available), str(self.projector_likely),
            str(self.interactive_board_likely),
            self.display_confidence,
            self.math_reliability, str(self.is_mathematical),
            str(self.topic), str(self.task_type),
            str(self.lesson_phase),
            ",".join(self.representations),
            str(self.visualization_type),
            str(self.difficulty_level), str(self.education_level),
            self.overall_reliability,
            ";".join(self.context_warnings),
            ",".join(self.signals),
        ])

    def relevance_fingerprint(self) -> str:
        """Signature of ONLY the fields the recommendation rules read.

        Fase 2.8: suppression decisions must survive irrelevant
        metadata churn (lesson_revision bumps, warning/signal list
        ordering, difficulty/education-level drift) while still
        re-evaluating when a rule input materially changes. This is a
        strict projection of ``fingerprint()`` — it never replaces it.
        """
        return "|".join([
            self.lesson_mode, self.environment_mode,
            self.display_reliability, str(self.monitor_count),
            str(self.external_available), str(self.projector_likely),
            str(self.interactive_board_likely),
            self.display_confidence,
            self.math_reliability, str(self.is_mathematical),
            str(self.topic), str(self.visualization_available),
            str(self.lesson_phase),
        ])

    def to_dict(self) -> dict[str, Any]:
        return {
            "lesson_mode": self.lesson_mode,
            "environment_mode": self.environment_mode,
            "lesson_revision": self.lesson_revision,
            "display_reliability": self.display_reliability,
            "monitor_count": self.monitor_count,
            "external_available": self.external_available,
            "projector_likely": self.projector_likely,
            "interactive_board_likely": self.interactive_board_likely,
            "display_confidence": self.display_confidence,
            "math_reliability": self.math_reliability,
            "is_mathematical": self.is_mathematical,
            "subject_area": self.subject_area,
            "topic": self.topic,
            "task_type": self.task_type,
            "lesson_phase": self.lesson_phase,
            "representations": list(self.representations),
            "visualization_available": self.visualization_available,
            "visualization_type": self.visualization_type,
            "difficulty_level": self.difficulty_level,
            "education_level": self.education_level,
            "overall_reliability": self.overall_reliability,
            "context_warnings": list(self.context_warnings),
            "signals": list(self.signals),
            "detected_at": self.detected_at,
        }


# ---------------------------------------------------------------------------
# Fusion entry point — pure, deterministic, side-effect free
# ---------------------------------------------------------------------------

def combine_lesson_context(
        display: DisplayContext | None,
        math: MathContentContext | None,
        state: LessonState | None) -> CombinedLessonContext:
    """Merge the two independent contexts + lesson state.

    ``None`` inputs are treated as their UNKNOWN defaults — a missing
    source degrades the combination, it is never guessed.
    """
    if display is None:
        display = DisplayContext()
    if math is None:
        math = MathContentContext()
    if state is None:
        state = LessonState()

    overall = _overall(display.reliability, math.reliability)

    warnings: list[str] = []
    if display.reliability != DisplayReliability.RELIABLE:
        warnings.append(f"display:{display.reliability.value}")
    if math.reliability != MathReliability.RELIABLE:
        warnings.append(f"math:{math.reliability.value}")
    warnings.extend(str(w) for w in math.warnings)
    warnings.extend(str(e) for e in display.errors[:3])

    signals = derive_signals(display, math, state)

    return CombinedLessonContext(
        lesson_mode=state.mode.value,
        environment_mode=state.environment.value,
        lesson_revision=state.revision,
        display_reliability=display.reliability.value,
        monitor_count=display.monitor_count,
        external_available=display.external_available,
        projector_likely=display.projector_likely,
        interactive_board_likely=display.interactive_board_likely,
        display_confidence=display.confidence.value,
        math_reliability=math.reliability.value,
        is_mathematical=math.is_mathematical,
        subject_area=math.subject_area,
        topic=math.topic,
        task_type=math.task_type,
        lesson_phase=math.lesson_phase,
        representations=tuple(math.representations),
        visualization_available=math.visualization_available,
        visualization_type=math.visualization_type,
        difficulty_level=math.difficulty_level,
        education_level=math.education_level,
        overall_reliability=overall.value,
        context_warnings=tuple(warnings),
        signals=signals,
        detected_at=_utcnow(),
    )


# ---------------------------------------------------------------------------
# Event publisher — compact payload, post-update only
# ---------------------------------------------------------------------------

def publish_combined_context_changed(ctx: CombinedLessonContext) -> None:
    try:
        from core.event_bus import event_bus
        from core.event_catalog import LessonEvents
        event_bus.publish(
            LessonEvents.COMBINED_CONTEXT_CHANGED,
            data={
                "lesson_mode": ctx.lesson_mode,
                "environment_mode": ctx.environment_mode,
                "overall_reliability": ctx.overall_reliability,
                "display_reliability": ctx.display_reliability,
                "math_reliability": ctx.math_reliability,
                "topic": ctx.topic,
                "is_mathematical": ctx.is_mathematical,
                "signals": list(ctx.signals),
                "at": _utcnow(),
            },
            publisher="lesson_controller.combined_context")
    except Exception:
        pass


__all__ = [
    "CombinedLessonContext", "OverallReliability",
    "combine_lesson_context", "derive_signals",
    "publish_combined_context_changed",
]
