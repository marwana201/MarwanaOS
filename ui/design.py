"""MarwanaOS design system: Scientific Minimalism palette, typography and widgets.

Single source of truth for colors, fonts, radii and reusable component
factories so every app and shell surface shares one professional look.
All colors are dark-mode tuned for classroom projectors and low-light use.
"""
import customtkinter as ctk

from core.config import accent_color

# ---------------------------------------------------------------------------
# Palette — layered dark surfaces, one configurable accent
# ---------------------------------------------------------------------------

BG_DEEPEST = "#070B12"      # window / desktop base
BG = "#0A1018"              # app window background
BG_ALT = "#0D1520"          # side panels, taskbar
PANEL = "#111B28"           # cards, list rows
PANEL_HOVER = "#182636"     # hover / elevated
PANEL_ACTIVE = "#1D3145"    # selected / active state
ELEVATED = "#1A2735"        # popovers, inputs resting on panels
BORDER = "#20303F"          # hairline borders
BORDER_STRONG = "#2C4054"   # emphasized borders

NAVY = BG_ALT               # legacy alias
CYAN = accent_color()       # legacy alias -> configured accent
ACCENT = CYAN
ACCENT_SOFT = "#1B3A47"     # accent-tinted surface
TEXT = "#EAF3F8"
MUTED = "#8FA9BB"
FAINT = "#5E7386"

SUCCESS = "#4CC38A"
WARNING = "#FFB454"
DANGER = "#FF6B6B"
DANGER_SOFT = "#3A1E24"

# ---------------------------------------------------------------------------
# Typography
# ---------------------------------------------------------------------------

FONT_UI = "Segoe UI"
FONT_MONO = "Cascadia Mono"

SIZES = {
    "display": 30,
    "title": 20,
    "heading": 15,
    "body": 13,
    "small": 11,
    "micro": 9,
}


def font(size="body", weight=None, mono=False):
    family = FONT_MONO if mono else FONT_UI
    if isinstance(size, str):
        size = SIZES.get(size, 13)
    return ctk.CTkFont(family=family, size=size, weight=weight or "normal")


# ---------------------------------------------------------------------------
# Surfaces
# ---------------------------------------------------------------------------

def card(parent, **kwargs):
    """Standard content card."""
    kwargs.setdefault("fg_color", PANEL)
    kwargs.setdefault("corner_radius", 12)
    kwargs.setdefault("border_width", 1)
    kwargs.setdefault("border_color", BORDER)
    return ctk.CTkFrame(parent, **kwargs)


def panel(parent, **kwargs):
    """Flat panel surface (no border) for sidebars and tool areas."""
    kwargs.setdefault("fg_color", BG_ALT)
    kwargs.setdefault("corner_radius", 12)
    return ctk.CTkFrame(parent, **kwargs)


def section_label(parent, text, **kwargs):
    """Small uppercase section header."""
    kwargs.setdefault("font", font("micro", "bold", mono=True))
    kwargs.setdefault("text_color", MUTED)
    kwargs.setdefault("anchor", "w")
    return ctk.CTkLabel(parent, text=text.upper(), **kwargs)


def icon_badge(parent, icon, size=40, **kwargs):
    """Rounded accent-tinted tile holding a glyph (app icon, category, etc.)."""
    kwargs.setdefault("width", size)
    kwargs.setdefault("height", size)
    kwargs.setdefault("fg_color", ACCENT_SOFT)
    kwargs.setdefault("corner_radius", max(8, size // 4))
    badge = ctk.CTkFrame(parent, **kwargs)
    badge.pack_propagate(False)
    ctk.CTkLabel(
        badge,
        text=icon,
        font=font("heading", "bold"),
        text_color=ACCENT,
    ).place(relx=0.5, rely=0.5, anchor="center")
    return badge


def status_dot(parent, color=SUCCESS, text=None, **kwargs):
    """Small colored status indicator, optionally with a label."""
    frame = ctk.CTkFrame(parent, fg_color="transparent", **kwargs)
    ctk.CTkLabel(frame, text="●", font=font("small"), text_color=color).pack(side="left")
    if text:
        ctk.CTkLabel(frame, text=text, font=font("small"), text_color=MUTED).pack(side="left", padx=(4, 0))
    return frame


def empty_state(parent, icon="◇", title="Nothing here yet", hint=None, **kwargs):
    """Centered placeholder for empty lists/panels."""
    frame = ctk.CTkFrame(parent, fg_color="transparent", **kwargs)
    frame.pack_propagate(False)
    ctk.CTkLabel(frame, text=icon, font=font(28), text_color=FAINT).pack(pady=(24, 6))
    ctk.CTkLabel(frame, text=title, font=font("body", "bold"), text_color=MUTED).pack()
    if hint:
        ctk.CTkLabel(frame, text=hint, font=font("small"), text_color=FAINT, wraplength=260,
                     justify="center").pack(pady=(2, 0))
    return frame


# ---------------------------------------------------------------------------
# Controls
# ---------------------------------------------------------------------------

def style_button(button, kind="ghost", **_ignored):
    """Apply the standard button palette to an existing CTkButton."""
    presets = {
        "primary": dict(fg_color=PANEL_ACTIVE, hover_color="#28536F", text_color=TEXT),
        "accent": dict(fg_color=ACCENT_SOFT, hover_color="#235066", text_color=ACCENT),
        "ghost": dict(fg_color="transparent", hover_color=PANEL_HOVER, text_color=TEXT),
        "danger": dict(fg_color=DANGER_SOFT, hover_color="#4A242B", text_color=DANGER),
    }
    for key, value in presets.get(kind, presets["ghost"]).items():
        button.configure(**{key: value})
    return button


def primary(parent, text, command, kind="ghost", **kwargs):
    kwargs.setdefault("height", 34)
    kwargs.setdefault("corner_radius", 8)
    kwargs.setdefault("font", font("small"))
    if kind == "ghost":
        kwargs.setdefault("fg_color", "transparent")
        kwargs.setdefault("hover_color", PANEL_HOVER)
    button = ctk.CTkButton(parent, text=text, command=command, **kwargs)
    return style_button(button, kind)


def menu_button(parent, text, command):
    return primary(parent, text, command, kind="ghost", anchor="w", height=32)


def style_entry(entry, **kwargs):
    """Normalize an entry/search field to the shared surface palette."""
    entry.configure(
        fg_color=BG_DEEPEST,
        border_color=BORDER_STRONG,
        text_color=TEXT,
        placeholder_text_color=FAINT,
        font=kwargs.pop("font", font("body")),
        corner_radius=10,
        border_width=1,
        **kwargs,
    )
    return entry


def style_scroll(frame, **kwargs):
    """Normalize a CTkScrollableFrame scrollbar/track colors."""
    kwargs.setdefault("fg_color", "transparent")
    kwargs.setdefault("scrollbar_button_color", BORDER_STRONG)
    kwargs.setdefault("scrollbar_button_hover_color", MUTED)
    frame.configure(**kwargs)
    return frame


# ---------------------------------------------------------------------------
# App window chrome
# ---------------------------------------------------------------------------

def style_window(window, bg=BG):
    """Apply the standard app-window background to a CTkToplevel."""
    window.configure(fg_color=bg)
    return window
