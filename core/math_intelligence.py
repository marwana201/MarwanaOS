"""G4.5 — Mathematical Intelligence 2.0: rekenplan bovenop G4.1–G4.4.

GEEN parallelle taakclassificatie: dit is een dunne, adviserende
orchestrator die de bestaande outputs samenbrengt tot een
``MathResponsePlan``:

- ``math_task`` / ``task_type``      ← G4.1/G4.2 (ongewijzigd)
- ``required_capabilities``         ← G4.2
- ``difficulty``                    ← G4.3
- ``educational_context``           ← G4.4
- ``verification``                  ← wat Math Verifier 2.0 kan
                                      controleren (advisory)
- ``visualization``                 ← MathVisualization-spec of
                                      None (alleen echte,
                                      gevalideerde specs)
- ``explanation_strategy``          ← difficulty-gestuurde
                                      antwoordstructuur (advisory)

De planlaag kiest nooit provider/model en wijzigt nooit gates.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

PLAN_VERSION = "1.0"


@dataclass(frozen=True)
class MathResponsePlan:
    math_task: object = None
    task_type: object = None
    verification: tuple = ()        # bijv. ("step_chain",)
    verification_targets: tuple = ()  # bv. "equation","statistics"
    visualization: object = None    # MathVisualization of None
    explanation_strategy: str = "direct"
    didactic_notes: tuple = ()
    confidence: float = 0.0
    plan_version: str = PLAN_VERSION


_VERIFY_BY_TASK = {
    "math_problem_solving": ("step_chain", "equation"),
    "math_verification": ("step_chain", "equation"),
    "math_error_analysis": ("step_chain", "equation",
                            "statistics", "geometry"),
    "math_exercise_generation": ("statistics",),
    "math_assessment": ("statistics",),
    "math_visualization": (),
}

_VERIFY_BY_TOPIC = {
    "statistiek": ("statistics",),
    "kansrekening": ("statistics",),
    "meetkunde": ("geometry",),
    "vergelijkingen": ("equation",),
    "algebra": ("equation",),
    "functies": ("equation",),
}

_STRATEGY_BY_LEVEL = {
    1: "compact",
    2: "steps",
    3: "deep",
}

_TOPIC_TO_VIS = {
    "vergelijkingen": "function_graph",
    "functies": "function_graph",
    "algebra": "function_graph",
    "breuken": "fraction_model",
    "procenten": "fraction_model",
    "verhoudingen": "fraction_model",
    "meetkunde": "geometry",
    "statistiek": "statistics",
    "kansrekening": "statistics",
}


def _verification_targets(math_task, edu_ctx) -> tuple:
    targets = set(_VERIFY_BY_TASK.get(math_task or "", ()))
    topic = getattr(edu_ctx, "topic", None) if edu_ctx else None
    if topic in _VERIFY_BY_TOPIC:
        targets.update(_VERIFY_BY_TOPIC[topic])
    # visualisatie taken zelf niet verifiëren via Verifier 2.0
    targets.discard("visualization")
    return tuple(sorted(targets))


def _didactic_notes(edu_ctx, difficulty) -> tuple:
    notes = []
    if edu_ctx is not None:
        if getattr(edu_ctx, "prior_knowledge", None):
            notes.append("houd rekening met Genoemde Voorkennis")
        if getattr(edu_ctx, "lesson_phase", None):
            notes.append(f"lesfase: {edu_ctx.lesson_phase}")
        if getattr(edu_ctx, "learning_objective", None):
            notes.append(f"leerdoel: {edu_ctx.learning_objective}")
    if difficulty is not None:
        lvl = getattr(difficulty, "difficulty_level", None)
        if lvl:
            notes.append(f"moeilijkheid L{lvl}")
    return tuple(notes)


def plan_math_response(request_intelligence) -> MathResponsePlan:
    """Stel een adviserend rekenplan op uit RequestIntelligence.

    ``request_intelligence`` is het G4.1–G4.4-resultaat
    (``analyze_request``). Faalt de visualisatie-generatie,
    dan blijft de rest van het plan intact — nooit een halve
    of verzonnen spec.
    """
    ri = request_intelligence
    math_profile = getattr(ri, "math_profile", None)
    math_task = getattr(math_profile, "math_task", None) \
        if math_profile is not None else None
    understanding = getattr(ri, "understanding", None)
    task_type = getattr(understanding, "primary_task", None) \
        if understanding is not None else None
    difficulty = getattr(ri, "difficulty", None)
    edu_ctx = getattr(ri, "educational_context", None)

    # Visualisatie: alleen een échte, gevalideerde spec.
    viz = None
    try:
        from core.math_visualizer import generate_visualization
        # message is niet direct beschikbaar op ri — gebruik
        # understanding-signals als proxy? Nee: visualize vereist
        # de originele tekst. De caller kan message meegeven via
        # attribute; anders geen spec.
        msg = getattr(ri, "message", None)
        if msg:
            viz = generate_visualization(
                msg, math_profile=math_profile,
                educational_context=edu_ctx, difficulty=difficulty)
    except Exception:
        viz = None

    lvl = getattr(difficulty, "difficulty_level", None) \
        if difficulty is not None else None
    strategy = _STRATEGY_BY_LEVEL.get(lvl, "direct")

    targets = _verification_targets(math_task, edu_ctx)
    verification = ("step_chain",) if "step_chain" in \
        _VERIFY_BY_TASK.get(math_task or "", ()) else ()
    if "equation" in targets or "statistics" in targets or \
            "geometry" in targets:
        verification = tuple(sorted(set(
            verification + tuple(t for t in targets
                                 if t != "step_chain"))))

    conf = 0.0
    if math_task:
        conf += 0.4
    if difficulty is not None:
        conf += 0.3 * getattr(difficulty, "difficulty_confidence",
                             0.0)
    if edu_ctx is not None:
        conf += 0.3 * getattr(edu_ctx, "confidence", 0.0)

    return MathResponsePlan(
        math_task=math_task,
        task_type=task_type,
        verification=verification,
        verification_targets=targets,
        visualization=viz,
        explanation_strategy=strategy,
        didactic_notes=_didactic_notes(edu_ctx, difficulty),
        confidence=min(1.0, conf))


def plan_for_message(message: str, request_intelligence) -> MathResponsePlan:
    """Handig voor aanroep direct na analyze_request: iseert
    de message in ri (frozen dataclass kan niet mutated worden —
    we werken met een wrapper via object.__setattr__ NIET; in
    plaats daarvan roept deze functie generate_visualization
    direct aan en voegt die toe via replace())."""
    from dataclasses import replace
    # RequestIntelligence is frozen — maak een(lightweight)
    # conv-object met message, of roep generate_visualization
    # apart aan en stop hem in het plan.
    ri = request_intelligence
    base = plan_math_response(ri)
    viz = base.visualization
    if viz is None:
        try:
            from core.math_visualizer import generate_visualization
            mp = getattr(ri, "math_profile", None)
            ec = getattr(ri, "educational_context", None)
            df = getattr(ri, "difficulty", None)
            viz = generate_visualization(
                message, math_profile=mp,
                educational_context=ec, difficulty=df)
        except Exception:
            viz = None
    if viz is base.visualization:
        return base
    return MathResponsePlan(
        math_task=base.math_task, task_type=base.task_type,
        verification=base.verification,
        verification_targets=base.verification_targets,
        visualization=viz,
        explanation_strategy=base.explanation_strategy,
        didactic_notes=base.didactic_notes,
        confidence=base.confidence)


__all__ = ["MathResponsePlan", "plan_math_response",
           "plan_for_message", "PLAN_VERSION"]
