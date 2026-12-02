"""Declarative environment profiles for the Lesson Controller.

Profiles are pure data: they describe which apps a mode *prefers*,
which layout hints apply and which notification policy fits. They
perform no actions — Fase 2.4 integrations will consume them.
"""
from __future__ import annotations

from core.lesson_controller.models import (
    EnvironmentMode,
    LessonProfile,
)

PROFILES: dict[EnvironmentMode, LessonProfile] = {
    EnvironmentMode.LAPTOP: LessonProfile(
        profile_id="laptop",
        environment=EnvironmentMode.LAPTOP,
        desired_apps=(
            "teacher_workspace",
            "whiteboard",
            "math_studio",
            "classroom_timer",
            "display_guard",
        ),
        layout_preferences={
            "teacher_panel": "left",
            "content_area": "right",
            "compact_ui": True,
        },
        notification_policy="normal",
        hints=("self_study", "lesson_prep", "single_screen"),
    ),
    EnvironmentMode.PRESENTATION: LessonProfile(
        profile_id="presentation",
        environment=EnvironmentMode.PRESENTATION,
        desired_apps=(
            "whiteboard",
            "math_studio",
            "classroom_timer",
            "display_guard",
            "teacher_workspace",
        ),
        layout_preferences={
            "content_display": "external_primary",
            "teacher_controls": "laptop_secondary",
            "notifications_on_content": "quiet",
            "large_readable_text": True,
        },
        notification_policy="lesson",
        hints=("projector", "external_monitor", "classroom"),
    ),
    EnvironmentMode.INTERACTIVE_BOARD: LessonProfile(
        profile_id="interactive_board",
        environment=EnvironmentMode.INTERACTIVE_BOARD,
        desired_apps=(
            "whiteboard",
            "math_studio",
            "classroom_timer",
            "display_guard",
            "teacher_workspace",
        ),
        layout_preferences={
            "whiteboard": "fullscreen_external",
            "teacher_panel": "laptop_secondary",
            "pen_input_expected": True,
            "math_objects_priority": True,
        },
        notification_policy="lesson",
        hints=("interactive_display", "digibord", "classroom"),
    ),
}


def get_profile(environment: EnvironmentMode) -> LessonProfile | None:
    """Return the declarative profile for an environment, or None."""
    try:
        return PROFILES.get(EnvironmentMode(environment))
    except (ValueError, TypeError):
        return None


def all_profiles() -> tuple[LessonProfile, ...]:
    return tuple(PROFILES.values())


def validate_all() -> list[str]:
    """Aggregate validation problems across built-in profiles."""
    problems: list[str] = []
    for env, profile in PROFILES.items():
        for problem in profile.validate():
            problems.append(f"{env.value}: {problem}")
    return problems
