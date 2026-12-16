"""MarwanaOS 1.0.0 app release-status — enige bron van waarheid.

Drie statussen:

* ``stable``         — geschikt voor de 1.0.0-release (ontwikkeling
                       mag na 1.0.0 doorgaan).
* ``beta``           — MarwanAI.
* ``in_development`` — Connected-suite apps die nog niet zijn
                       afgerond.

Elke app die hier niet expliciet stabiel of in ontwikkeling is,
valt standaard onder ``beta`` — onbekende/niet-geregistreerde apps
worden nooit per ongeluk als stabiel behandeld.
"""
from __future__ import annotations

STATUS_STABLE = "stable"
STATUS_BETA = "beta"
STATUS_IN_DEVELOPMENT = "in_development"

# WP-RELEASE-1.0.0-FINAL-READINESS WP-01 — definitieve stabiele set.
STABLE_APPS = frozenset({
    "Digital Whiteboard",
    "Settings",
    "Calculator",
    "Terminal",
    "File Manager",
    "System Monitor",
    "Task Manager",
    "Display Guard",
    "Calendar",
    "Classroom Timer",
    "Teacher Workspace",
    "Notes",
    "Teaching Library",
    "Math Studio",
    "Lesson Planner",
    "Math Toolbox",
})

BETA_APPS = frozenset({
    "MarwanAI",
})

# Connected-suite apps die nog in ontwikkeling zijn. Registry-namen:
# "MarwanaOS Share" dekt spec-item "Share"; "Workspaces" dekt
# spec-item "Workspace".
IN_DEVELOPMENT_APPS = frozenset({
    "Connected",
    "My Account",
    "MarwanaOS Share",
    "Notifications",
    "Chat",
    "Workspaces",
})


def status_for(app_name: str | None) -> str:
    """Release-status van een app-naam; onbekend → ``beta``."""
    name = str(app_name or "")
    if name in STABLE_APPS:
        return STATUS_STABLE
    if name in IN_DEVELOPMENT_APPS:
        return STATUS_IN_DEVELOPMENT
    return STATUS_BETA


def is_stable(app_name: str | None) -> bool:
    return status_for(app_name) == STATUS_STABLE


def needs_warning(app_name: str | None) -> bool:
    """True wanneer de app een bèta-/ontwikkelingswaarschuwing nodig heeft."""
    return status_for(app_name) != STATUS_STABLE


__all__ = [
    "STATUS_STABLE", "STATUS_BETA", "STATUS_IN_DEVELOPMENT",
    "STABLE_APPS", "BETA_APPS", "IN_DEVELOPMENT_APPS",
    "status_for", "is_stable", "needs_warning",
]
