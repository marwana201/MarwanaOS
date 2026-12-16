"""Shared glass styling for tutorial surfaces (Phase 8).

Single place that maps the tutorial dialogs/panel onto the existing
``ui.glass`` tokens — no second design system.  Colors resolve at call
time so user accent changes apply immediately.
"""
from __future__ import annotations

from ui import glass

# Readable light text on the dark glass surfaces.
TEXT = "#E8EEF7"
MUTED = "#9FB4D0"
WARNING = "#F0B429"
DANGER = "#7A3030"


def surface_kwargs() -> dict:
    """CTk kwargs for a floating tutorial surface."""
    return {"fg_color": glass.GLASS_ELEVATED}


def accent() -> str:
    return glass.current_accent()


def accent_hover() -> str:
    # Restrained lighten of the accent for hover — deterministic, no
    # dependency on design internals.
    base = accent()
    try:
        r, g, b = (int(base[i:i + 2], 16) for i in (1, 3, 5))
        lift = lambda c: min(255, int(c + (255 - c) * 0.18))
        return f"#{lift(r):02X}{lift(g):02X}{lift(b):02X}"
    except Exception:
        return "#5B8FD0"


def secondary_kwargs() -> dict:
    return {"fg_color": glass.GLASS_INTERACTIVE,
            "hover_color": glass.GLASS_HOVER,
            "border_width": 1,
            "border_color": glass.GLASS_EDGE,
            "text_color": TEXT}
