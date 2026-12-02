"""Math Content Context — read-only Mathematics Intelligence bridge
(Fase 2.3).

Translates the EXISTING pipeline output (``MathResponsePlan`` built by
``core.math_intelligence.plan_math_response`` / ``plan_for_message``,
optionally enriched with the ``RequestIntelligence`` it was built
from) into a normalized, immutable ``MathContentContext``.

Hard rules:
- NO second math engine, task classifier, difficulty estimator,
  LLM/cloud call, or visualization generator.
- The adapter never mutates its input (MathResponsePlan is frozen
  anyway) and never invents fields the pipeline did not produce.
- Missing data stays missing: ``topic=None`` stays ``None`` and drops
  reliability to PARTIAL — it is never guessed.

Reliability:
- RELIABLE: math context present and reasonably grounded.
- PARTIAL:  math context present but key enrichments absent
  (e.g. plan-only input without RequestIntelligence → no topic).
- DEGRADED: the pipeline call raised; a minimal context is returned.
- UNKNOWN: no usable mathematics context at all.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

try:
    from core.logger import get_logger
    _log = get_logger("lesson_controller.math_context")
except Exception:  # pragma: no cover
    import logging
    _log = logging.getLogger("lesson_controller.math_context")


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class MathReliability(str, enum.Enum):
    RELIABLE = "reliable"
    PARTIAL = "partial"
    DEGRADED = "degraded"
    UNKNOWN = "unknown"


# visualization_type → representation kinds the math pipeline can
# actually emit. Fixed map — no inference, no invention.
_VIZ_REPRESENTATIONS = {
    "function_graph": ("formula", "graph"),
    "number_line": ("number_line",),
    "fraction_model": ("fraction_model",),
    "geometry": ("geometry_construction",),
    "algebra_tiles": ("algebra_tiles",),
}


def _viz_representations(viz_type: str | None) -> tuple[str, ...]:
    if not viz_type:
        return ()
    if viz_type.startswith("statistics_"):
        return ("statistics_chart",)
    return _VIZ_REPRESENTATIONS.get(viz_type, (viz_type,))


@dataclass(frozen=True)
class MathContentContext:
    """Normalized snapshot of the mathematics content of a lesson.

    Every field traces to an existing pipeline output; ``None`` means
    "the pipeline did not provide this" — never "unknown value".
    """

    is_mathematical: bool = False

    subject_area: str | None = None        # EducationalContext.subject
    topic: str | None = None               # EducationalContext.topic
    subtopic: str | None = None            # no source → always None
    math_task: str | None = None           # MathTaskProfile.math_task
    task_type: str | None = None           # TaskUnderstanding.primary_task

    representations: tuple[str, ...] = ()  # generated-repr kinds
    visualization_available: bool = False
    visualization_type: str | None = None
    visualization_renderer: str | None = None
    verification_targets: tuple[str, ...] = ()

    difficulty_level: int | None = None    # G4.3
    difficulty_confidence: float | None = None
    difficulty_uncertain: bool | None = None

    learning_objective: str | None = None
    lesson_phase: str | None = None
    education_level: str | None = None
    explanation_strategy: str | None = None
    didactic_notes: tuple[str, ...] = ()

    confidence: float = 0.0                # plan.confidence (0..1)
    is_uncertain: bool = True

    source: str = ""
    plan_version: str | None = None
    detected_at: str = ""
    warnings: tuple[str, ...] = ()
    reliability: MathReliability = MathReliability.UNKNOWN

    def fingerprint(self) -> str:
        """Stable signature for change detection / event dedup."""
        return "|".join([
            str(self.is_mathematical),
            str(self.topic), str(self.math_task), str(self.task_type),
            ",".join(self.representations),
            str(self.visualization_type),
            str(self.difficulty_level),
            str(self.learning_objective),
            str(round(self.confidence, 3)),
            self.reliability.value,
        ])

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_mathematical": self.is_mathematical,
            "subject_area": self.subject_area,
            "topic": self.topic,
            "subtopic": self.subtopic,
            "math_task": self.math_task,
            "task_type": self.task_type,
            "representations": list(self.representations),
            "visualization_available": self.visualization_available,
            "visualization_type": self.visualization_type,
            "visualization_renderer": self.visualization_renderer,
            "verification_targets": list(self.verification_targets),
            "difficulty_level": self.difficulty_level,
            "difficulty_confidence": self.difficulty_confidence,
            "difficulty_uncertain": self.difficulty_uncertain,
            "learning_objective": self.learning_objective,
            "lesson_phase": self.lesson_phase,
            "education_level": self.education_level,
            "explanation_strategy": self.explanation_strategy,
            "didactic_notes": list(self.didactic_notes),
            "confidence": self.confidence,
            "is_uncertain": self.is_uncertain,
            "source": self.source,
            "plan_version": self.plan_version,
            "detected_at": self.detected_at,
            "warnings": list(self.warnings),
            "reliability": self.reliability.value,
        }


# ---------------------------------------------------------------------------
# Extraction helpers — read-only attribute access, never assume shapes
# ---------------------------------------------------------------------------

def _g(obj: Any, name: str, default: Any = None) -> Any:
    return getattr(obj, name, default) if obj is not None else default


def _str_or_none(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    return s or None


# ---------------------------------------------------------------------------
# Adapters
# ---------------------------------------------------------------------------

def context_from_plan(plan: Any,
                      *, warnings: tuple[str, ...] = ()
                      ) -> MathContentContext:
    """Build a context from a MathResponsePlan alone.

    Plan-only input lacks RequestIntelligence enrichments (topic,
    education_level, difficulty detail) → reliability PARTIAL when a
    math task exists, UNKNOWN otherwise.
    """
    if plan is None:
        return MathContentContext(
            source="none", detected_at=_utcnow(),
            warnings=("no MathResponsePlan provided",))

    math_task = _str_or_none(_g(plan, "math_task"))
    task_type = _str_or_none(_g(plan, "task_type"))
    viz = _g(plan, "visualization")
    viz_type = _str_or_none(_g(viz, "visualization_type"))
    viz_renderer = _str_or_none(_g(viz, "renderer"))

    is_math = bool(math_task) or (
        task_type is not None and "math" in str(task_type))
    notes = tuple(str(n) for n in (_g(plan, "didactic_notes") or ()))

    warns = list(warnings)
    if is_math and math_task:
        warns.append("topic/education_level unavailable "
                     "(plan-only input)")

    if not is_math:
        reliability = MathReliability.UNKNOWN
    elif math_task and viz_type:
        reliability = MathReliability.PARTIAL
    else:
        reliability = MathReliability.PARTIAL

    return MathContentContext(
        is_mathematical=is_math,
        math_task=math_task,
        task_type=task_type,
        representations=_viz_representations(viz_type),
        visualization_available=viz is not None,
        visualization_type=viz_type,
        visualization_renderer=viz_renderer,
        verification_targets=tuple(
            str(t) for t in (_g(plan, "verification_targets") or ())),
        explanation_strategy=_str_or_none(
            _g(plan, "explanation_strategy")),
        didactic_notes=notes,
        confidence=float(_g(plan, "confidence", 0.0) or 0.0),
        is_uncertain=True,   # plan-only: edu uncertainty unknown → safe
        source="math_intelligence.plan",
        plan_version=_str_or_none(_g(plan, "plan_version")),
        detected_at=_utcnow(),
        warnings=tuple(warns),
        reliability=reliability,
    )


def context_from_request_intelligence(
        ri: Any,
        *, message: str | None = None,
        plan: Any | None = None) -> MathContentContext:
    """Build a context from RequestIntelligence (G4.1–G4.4 result).

    Uses ``plan`` when given; otherwise builds one via the existing
    ``plan_math_response`` (and ``plan_for_message`` when a message is
    supplied so visualization specs are included). Never mutates ``ri``.
    """
    try:
        if plan is None:
            from core.math_intelligence import (
                plan_for_message, plan_math_response)
            if message:
                plan = plan_for_message(message, ri)
            else:
                plan = plan_math_response(ri)
        return _context_from_ri_and_plan(ri, plan)
    except Exception as exc:
        _log.debug("math context build failed: %s", exc)
        return MathContentContext(
            source="error", detected_at=_utcnow(),
            warnings=(f"pipeline error: {exc}"[:200],),
            reliability=MathReliability.DEGRADED)


def _context_from_ri_and_plan(ri: Any, plan: Any
                              ) -> MathContentContext:
    edu = _g(ri, "educational_context")
    diff = _g(ri, "difficulty")
    math_profile = _g(ri, "math_profile")

    math_task = _str_or_none(_g(plan, "math_task")) \
        or _str_or_none(_g(math_profile, "math_task"))
    task_type = _str_or_none(_g(plan, "task_type")) \
        or _str_or_none(_g(_g(ri, "understanding"), "primary_task"))

    topic = _str_or_none(_g(edu, "topic"))
    subject = _str_or_none(_g(edu, "subject")) or "mathematics"

    viz = _g(plan, "visualization")
    viz_type = _str_or_none(_g(viz, "visualization_type"))

    is_math = bool(math_task) or (
        task_type is not None and "math" in str(task_type))

    diff_level = _g(diff, "difficulty_level")
    diff_conf = _g(diff, "difficulty_confidence")
    diff_unc = _g(diff, "is_uncertain")
    edu_unc = _g(edu, "is_uncertain", True)

    confidence = float(_g(plan, "confidence", 0.0) or 0.0)
    is_uncertain = bool(edu_unc) if edu_unc is not None else True
    if diff_unc:
        is_uncertain = True

    # Reliability ladder.
    if not is_math:
        reliability = MathReliability.UNKNOWN
    elif math_task and topic and confidence > 0:
        reliability = MathReliability.RELIABLE
    elif math_task:
        reliability = MathReliability.PARTIAL
    else:
        reliability = MathReliability.PARTIAL

    warns: list[str] = []
    if is_math and not topic:
        warns.append("topic niet gedetecteerd")
    if is_math and edu is None:
        warns.append("educational_context niet beschikbaar")
    if viz is None and math_task == "math_visualization":
        warns.append("visualisatieopdracht zonder spec "
                     "(veilige afwijzing upstream)")

    return MathContentContext(
        is_mathematical=is_math,
        subject_area=subject,
        topic=topic,
        math_task=math_task,
        task_type=task_type,
        representations=_viz_representations(viz_type),
        visualization_available=viz is not None,
        visualization_type=viz_type,
        visualization_renderer=_str_or_none(_g(viz, "renderer")),
        verification_targets=tuple(
            str(t) for t in (_g(plan, "verification_targets") or ())),
        difficulty_level=(int(diff_level)
                          if isinstance(diff_level, int) else None),
        difficulty_confidence=(float(diff_conf)
                               if diff_conf is not None else None),
        difficulty_uncertain=(bool(diff_unc)
                              if diff_unc is not None else None),
        learning_objective=_str_or_none(_g(edu, "learning_objective")),
        lesson_phase=_str_or_none(_g(edu, "lesson_phase")),
        education_level=_str_or_none(_g(edu, "education_level")),
        explanation_strategy=_str_or_none(
            _g(plan, "explanation_strategy")),
        didactic_notes=tuple(
            str(n) for n in (_g(plan, "didactic_notes") or ())),
        confidence=confidence,
        is_uncertain=is_uncertain,
        source="math_intelligence.request_intelligence",
        plan_version=_str_or_none(_g(plan, "plan_version")),
        detected_at=_utcnow(),
        warnings=tuple(warns),
        reliability=reliability,
    )


# ---------------------------------------------------------------------------
# Event publisher — compact payload, post-commit only
# ---------------------------------------------------------------------------

def publish_math_context_changed(ctx: MathContentContext) -> None:
    try:
        from core.event_bus import event_bus
        from core.event_catalog import LessonEvents
        event_bus.publish(
            LessonEvents.MATH_CONTEXT_CHANGED,
            data={
                "is_mathematical": ctx.is_mathematical,
                "topic": ctx.topic,
                "math_task": ctx.math_task,
                "visualization_type": ctx.visualization_type,
                "difficulty_level": ctx.difficulty_level,
                "confidence": round(ctx.confidence, 3),
                "reliability": ctx.reliability.value,
                "at": _utcnow(),
            },
            publisher="lesson_controller.math_context")
    except Exception:
        pass


__all__ = [
    "MathContentContext", "MathReliability",
    "context_from_plan", "context_from_request_intelligence",
    "publish_math_context_changed",
]
