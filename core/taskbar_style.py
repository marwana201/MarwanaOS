"""Desktop 4.0 — taskbar personalization metrics.

Single reader for the ``taskbar`` config section so the desktop, the
window-manager tab renderer and Quick Settings all agree on one model.
Every value falls back to the balanced default on missing/invalid data.
"""
from __future__ import annotations

from core.config import load_config

DENSITY = {
    # taskbar height, button height, vertical padding inside the taskbar
    "compact":  {"taskbar_h": 48, "btn_h": 32, "pady": 8},
    "balanced": {"taskbar_h": 58, "btn_h": 38, "pady": 11},
    "spacious": {"taskbar_h": 68, "btn_h": 44, "pady": 13},
}
DEFAULT_DENSITY = "balanced"

# Floating-bar margin: the taskbar no longer sits flush on the screen
# edge — Modern Glass draws it as a rounded capsule MARGIN px above the
# bottom and MARGIN px in from each side. ``footprint()`` is the total
# vertical space the bar + margin occupy, for widget-area math.
MARGIN = 10


def footprint() -> int:
    return metrics()["taskbar_h"] + MARGIN


def _section() -> dict:
    try:
        section = load_config().get("taskbar", {})
        return section if isinstance(section, dict) else {}
    except Exception:
        return {}


def density() -> str:
    value = _section().get("density", DEFAULT_DENSITY)
    return value if value in DENSITY else DEFAULT_DENSITY


def metrics() -> dict:
    return dict(DENSITY[density()])


def clock_24h() -> bool:
    return bool(_section().get("clock_24h", True))


def show_date() -> bool:
    return bool(_section().get("show_date", True))


def show_battery() -> bool:
    return bool(_section().get("show_battery", True))


def acrylic_glass() -> bool:
    """8.1 feature flag: native acrylic taskbar surface.

    Defaults ON — the acrylic path self-falls-back to the solid 7.2
    surface when the Win32 call is unavailable, so enabling by default
    is safe. Set ``taskbar.acrylic_glass: false`` to force the solid
    taskbar.
    """
    return bool(_section().get("acrylic_glass", True))


# Taskbar 8.2 — user-selectable acrylic tint presets.
# Values are ABGR for ACCENT_ENABLE_ACRYLICBLURBEHIND; only the alpha
# byte differs (tint opacity). Blur radius stays DWM-managed.
ACRYLIC_TINT_PRESETS = {
    "subtle": 0x4D40271B,    # ~30% tint opacity — darker glass
    "standard": 0x3340271B,  # ~20% — balanced (8.1.3 default)
    "bright": 0x2640271B,    # ~15% — most see-through
}
ACRYLIC_TINT_DEFAULT = "standard"


def acrylic_tint_name() -> str:
    """Configured preset name; missing/invalid -> ``standard`` (20%)."""
    value = str(_section().get("acrylic_tint", ACRYLIC_TINT_DEFAULT))
    return value if value in ACRYLIC_TINT_PRESETS else ACRYLIC_TINT_DEFAULT


def acrylic_tint_abgr() -> int:
    return ACRYLIC_TINT_PRESETS[acrylic_tint_name()]


# Taskbar 8.3 — selectable glass effect. Both map to real DWM backdrop
# blur via different ACCENT_POLICY.AccentState values; "frosted" uses
# the classic BlurBehind (softer, milkier) instead of Acrylic.
GLASS_EFFECTS = {"acrylic": 4, "frosted": 3}
GLASS_EFFECT_DEFAULT = "acrylic"


def glass_effect() -> str:
    """Configured glass effect; missing/invalid -> ``acrylic``."""
    value = str(_section().get("glass_effect", GLASS_EFFECT_DEFAULT))
    return value if value in GLASS_EFFECTS else GLASS_EFFECT_DEFAULT


def glass_effect_state() -> int:
    return GLASS_EFFECTS[glass_effect()]
