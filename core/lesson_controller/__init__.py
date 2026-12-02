"""MarwanaOS Lesson Controller — core package (Fase 2.1).

Headless lesson state machine: lifecycle modes, environment modes,
declarative profiles, guarded transitions, EventBus events and
preferences. No GUI, no app imports, no display mutations.
"""
from core.lesson_controller.models import (
    EnvironmentMode,
    LessonMode,
    LessonProfile,
    LessonState,
    Recommendation,
    TransitionKind,
    TransitionResult,
)
from core.lesson_controller.state import (
    LessonController,
    get_controller,
    reset_controller,
)
from core.lesson_controller.combined_context import (
    CombinedLessonContext,
    OverallReliability,
    combine_lesson_context,
    derive_signals,
)

__all__ = [
    "CombinedLessonContext",
    "EnvironmentMode",
    "LessonController",
    "LessonMode",
    "LessonProfile",
    "LessonState",
    "OverallReliability",
    "Recommendation",
    "TransitionKind",
    "TransitionResult",
    "combine_lesson_context",
    "derive_signals",
    "get_controller",
    "reset_controller",
]
