"""Personalized desktop greeting — pure, Tk-free helpers.

Chooses the time-of-day greeting and appends the signed-in account's
display name (falling back to username) when available. Used by the
desktop wallpaper baker and covered by unit tests; never touches
Tkinter or the network.
"""

from __future__ import annotations

from typing import Any

from core.i18n import tr


def display_name_for(user: dict[str, Any] | None) -> str:
    """Return the greeting name: display_name preferred, then username."""
    if not isinstance(user, dict):
        return ""
    name = str(user.get("display_name") or "").strip()
    if not name:
        name = str(user.get("username") or "").strip()
    # Never greet with an e-mail address or handle — those are not names.
    if not name or "@" in name:
        return ""
    return name


def daypart(hour: int) -> str:
    """'morning' (<12), 'afternoon' (<18), 'evening' otherwise."""
    if hour < 12:
        return "morning"
    if hour < 18:
        return "afternoon"
    return "evening"


def greeting_text(hour: int, name: str = "") -> str:
    """Localized greeting, e.g. 'Goedemorgen, Marwana' or 'Goedenavond'."""
    base = tr(f"greet.{daypart(hour)}")
    name = (name or "").strip()
    if name:
        return tr("greet.named", greeting=base, name=name)
    return base
