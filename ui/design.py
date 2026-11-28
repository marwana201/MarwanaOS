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
        "danger": dict(fg_color=DANGER_SOFT, hover_color="#4A242E", text_color=DANGER),
    }
    for key, value in presets.get(kind, presets["ghost"]).items():
        button.configure(**{key: value})
    return button


def primary(parent, text, command, kind="primary", **kwargs):
    """Standard button factory. ``kind`` is one of primary/accent/ghost/danger.

    Explicit ``fg_color``/``hover_color``/``text_color``/``border_color``
    kwargs always win over the preset so callers keep full control.
    """
    overrides = {key: kwargs.pop(key) for key in
                 ("fg_color", "hover_color", "text_color", "border_color") if key in kwargs}
    kwargs.setdefault("height", 34)
    kwargs.setdefault("corner_radius", 8)
    kwargs.setdefault("font", font("small"))
    button = ctk.CTkButton(parent, text=text, command=command, **kwargs)
    style_button(button, kind)
    if overrides:
        button.configure(**overrides)
    return button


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
# Global scroll normalization
# ---------------------------------------------------------------------------

def _install_scroll_theme() -> None:
    """Give every CTkScrollableFrame the MarwanaOS scrollbar colors by default.

    Runs at import time so all apps — including ones that build raw
    ``ctk.CTkScrollableFrame`` widgets — share one scrollbar look.
    Explicit per-instance kwargs always win.
    """
    original_init = ctk.CTkScrollableFrame.__init__

    def themed_init(self, *args, **kwargs):
        kwargs.setdefault("scrollbar_button_color", BORDER_STRONG)
        kwargs.setdefault("scrollbar_button_hover_color", MUTED)
        original_init(self, *args, **kwargs)

    ctk.CTkScrollableFrame.__init__ = themed_init


_install_scroll_theme()


# ---------------------------------------------------------------------------
# Micro-interactions: smooth hover color tweens
# ---------------------------------------------------------------------------

def _hex_to_rgb(value):
    value = value.lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    if len(value) != 6:
        return None
    try:
        return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return None


def _rgb_to_hex(rgb):
    return "#{:02X}{:02X}{:02X}".format(*[max(0, min(255, int(round(c)))) for c in rgb])


def _lerp_color(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def animated_hover(widget, normal, hover, *, attr="fg_color", steps=6,
                   step_ms=22, recursive=False):
    """Tween ``attr`` between two ``#RRGGBB`` colors on pointer enter/leave.

    ``recursive=True`` treats the widget and all descendants as one hover
    surface (for cards made of frames/labels). Falls back to an instant
    swap for non-hex colors like ``"transparent"`` or when motion is off.
    """
    rgb_a, rgb_b = _hex_to_rgb(str(normal)), _hex_to_rgb(str(hover))
    if rgb_a is None or rgb_b is None:
        return widget

    state = {"job": None}

    def motion_off():
        try:
            from ui.motion import motion_enabled
            return not motion_enabled()
        except Exception:
            return False

    def apply(target_rgb):
        if state["job"] is not None:
            try:
                widget.after_cancel(state["job"])
            except Exception:
                pass
            state["job"] = None
        try:
            start_rgb = _hex_to_rgb(str(widget.cget(attr))) or rgb_a
        except Exception:
            start_rgb = rgb_a
        if motion_off() or start_rgb == target_rgb:
            try:
                widget.configure(**{attr: _rgb_to_hex(target_rgb)})
            except Exception:
                pass
            return

        def tick(i):
            try:
                if not widget.winfo_exists():
                    return
                t = min(1.0, i / steps)
                eased = 1 - (1 - t) ** 3
                widget.configure(**{attr: _rgb_to_hex(_lerp_color(start_rgb, target_rgb, eased))})
                if t < 1.0:
                    state["job"] = widget.after(step_ms, lambda: tick(i + 1))
                else:
                    state["job"] = None
            except Exception:
                pass

        state["job"] = widget.after(step_ms, lambda: tick(1))

    def inside():
        try:
            px, py = widget.winfo_pointerxy()
            x0, y0 = widget.winfo_rootx(), widget.winfo_rooty()
            return x0 <= px <= x0 + widget.winfo_width() and y0 <= py <= y0 + widget.winfo_height()
        except Exception:
            return False

    def on_enter(_event=None):
        apply(rgb_b)

    def on_leave(_event=None):
        if not recursive:
            apply(rgb_a)
            return
        # Children fire their own Leave; only fade out once the pointer is
        # truly outside the whole card.
        def check():
            if widget.winfo_exists() and not inside():
                apply(rgb_a)
        widget.after(70, check)

    targets = [widget]
    if recursive:
        stack = [widget]
        while stack:
            try:
                children = stack.pop().winfo_children()
            except Exception:
                continue
            for child in children:
                targets.append(child)
                stack.append(child)
    for target in targets:
        try:
            target.bind("<Enter>", on_enter, add="+")
            target.bind("<Leave>", on_leave, add="+")
        except Exception:
            pass
    return widget
