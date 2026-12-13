"""MarwanaOS design system: Scientific Minimalism palette, typography and widgets.

Single source of truth for colors, fonts, radii and reusable component
factories so every app and shell surface shares one professional look.
All colors are dark-mode tuned for classroom projectors and low-light use.
"""
import customtkinter as ctk

from core.config import accent_color


# ---------------------------------------------------------------------------
# Color math — shared derivation helpers (used by accent tokens below and
# by animated_hover further down)
# ---------------------------------------------------------------------------

def _hex_to_rgb(value):
    value = str(value).lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    if len(value) != 6:
        return None
    try:
        return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return None


def _rgb_to_hex(rgb):
    return "#{:02X}{:02X}{:02X}".format(
        *[max(0, min(255, int(round(c)))) for c in rgb])


def _lerp_color(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def _mix_hex(a, b, t):
    """Blend ``#RRGGBB`` colors; ``t`` is the weight of ``b`` (0..1)."""
    ra, rb = _hex_to_rgb(a), _hex_to_rgb(b)
    if ra is None or rb is None:
        return a
    return _rgb_to_hex(_lerp_color(ra, rb, max(0.0, min(1.0, t))))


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


def accent_soft() -> str:
    """Accent-tinted surface derived from the configured accent.

    Blends the accent ~20% over ``BG_ALT`` — the same dark tint family
    as the legacy ``#1B2A45`` for the default blue accent, but it now
    follows accent changes instead of staying hardcoded blue.
    """
    return _mix_hex(BG_ALT, accent_color(), 0.20)


def accent_soft_hover() -> str:
    """Slightly stronger accent tint for hover states on soft surfaces."""
    return _mix_hex(BG_ALT, accent_color(), 0.32)


# Import-time alias: existing ``from ui.design import ACCENT_SOFT``
# consumers automatically get the accent-derived value (same lifecycle
# as ACCENT — applies on next app start, live for newly created widgets
# via accent_soft()).
ACCENT_SOFT = accent_soft()

# Interactive-state tokens shared by design presets and apps — these
# values were previously duplicated as literals across files.
PANEL_ACTIVE_HOVER = "#28536F"    # hover on PANEL_ACTIVE surfaces
DANGER_HOVER = "#4A242E"          # hover on DANGER_SOFT surfaces
DANGER_HOVER_STRONG = "#5A2B36"   # hover on transparent danger buttons
SUCCESS_SOFT = "#17352A"          # success-tinted badge surface
WARNING_SOFT = "#3D3320"          # warning-tinted badge surface

TEXT = "#EAF3F8"
MUTED = "#8FA9BB"
FAINT = "#5E7386"
# VLOEIENDHEID F-17: FAINT fails WCAG 4.5:1 for normal text on every
# surface (2.7-4.0:1) — fine for decorative glyphs, not for readable
# hints/placeholders. FAINT_TEXT is the readable tier (~4.8:1 on the
# darkest active surface, ~6.2:1 on panels) while staying dimmer
# than MUTED to preserve hierarchy.
FAINT_TEXT = "#8A9DB0"

SUCCESS = "#4CC38A"
WARNING = "#FFB454"
DANGER = "#FF6B6B"
DANGER_SOFT = "#3A1E24"

# ---------------------------------------------------------------------------
# Semantic tokens — "Balanced Futuristic" layer
#
# The constants above remain the canonical values consumed by existing apps.
# COLORS maps the semantic names from the design specification onto those
# values so new code can use intent-based tokens while legacy constant
# imports keep working unchanged.
# ---------------------------------------------------------------------------

COLORS = {
    "background": BG_DEEPEST,
    "background_secondary": BG,
    "surface": PANEL,
    "surface_secondary": BG_ALT,
    "surface_elevated": ELEVATED,
    "surface_hover": PANEL_HOVER,
    "surface_active": PANEL_ACTIVE,
    "accent": ACCENT,
    "accent_hover": "#6C9FDF" if ACCENT.upper() in ("#58D6E8", "#568DD1") else ACCENT,
    "accent_subtle": accent_soft(),
    "cyan": "#35B9D2",
    "text_primary": TEXT,
    "text_secondary": MUTED,
    "text_muted": FAINT,
    "border": BORDER,
    "border_subtle": "#1C293A",
    "border_strong": BORDER_STRONG,
    "success": SUCCESS,
    "warning": WARNING,
    "error": DANGER,
    "focus": "#67A8FF",
    # ---- AURORA GLASS surface levels (additive; legacy keys unchanged)
    "glass_desktop": BG_DEEPEST,
    "glass_primary": PANEL,
    "glass_elevated": ELEVATED,
    "glass_interactive": PANEL_HOVER,
    "glass_active": PANEL_ACTIVE,
    "aurora_ambient": "#568DD1",   # soft accent glow baked into wallpaper
    "aurora_vignette": "#04080E",  # bottom legibility gradient
}

SPACING = {
    "xs": 4,
    "sm": 8,
    "md": 12,
    "lg": 16,
    "xl": 24,
    "2xl": 32,
    "3xl": 48,
}

RADII = {
    "sm": 6,
    "md": 8,
    "lg": 12,
    "xl": 18,
}

# Elevation ramp (subtle, dark-surface tuned)
GLASS_HIGHLIGHT = "#22334D"  # top-edge light catch on floating glass

ELEVATION = {
    "0": "transparent",
    "1": PANEL_HOVER,
    "2": PANEL_ACTIVE,
    "3": BORDER_STRONG,
}


def color(name, default=None):
    """Look up a semantic color token by name (case-insensitive).

    Accent-derived keys resolve live on every call so personalization
    changes propagate to new lookups without an app restart.
    """
    key = str(name).lower().replace("-", "_")
    if key == "accent_subtle":
        return accent_soft()
    if key == "accent_hover":
        return COLORS.get("accent_hover", ACCENT)
    return COLORS.get(key, default)


# ---------------------------------------------------------------------------
# Typography
# ---------------------------------------------------------------------------

FONT_UI = "Segoe UI"
FONT_MONO = "Cascadia Mono"

SIZES = {
    "display": 30,
    "title": 20,
    "page_title": 20,       # alias of title per spec hierarchy
    "heading": 15,
    "section": 15,          # alias of heading
    "subsection": 13,       # alias of body
    "body": 13,
    "secondary": 12,        # secondary body
    "small": 11,
    "caption": 10,          # between small and micro
    "micro": 9,
    "metadata": 9,          # alias of micro
    "button": 11,           # alias of small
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
    kwargs.setdefault("fg_color", resolve("surface"))
    kwargs.setdefault("corner_radius", 12)
    kwargs.setdefault("border_width", 1)
    kwargs.setdefault("border_color", resolve("border"))
    return ctk.CTkFrame(parent, **kwargs)


def panel(parent, **kwargs):
    """Flat panel surface (no border) for sidebars and tool areas."""
    kwargs.setdefault("fg_color", resolve("surface_secondary"))
    kwargs.setdefault("corner_radius", 12)
    return ctk.CTkFrame(parent, **kwargs)


def section_label(parent, text, **kwargs):
    """Small uppercase section header."""
    kwargs.setdefault("font", font("micro", "bold", mono=True))
    kwargs.setdefault("text_color", resolve("text_secondary"))
    kwargs.setdefault("anchor", "w")
    return ctk.CTkLabel(parent, text=text.upper(), **kwargs)


def icon_badge(parent, icon, size=40, **kwargs):
    """Rounded accent-tinted tile holding a glyph (app icon, category, etc.)."""
    kwargs.setdefault("width", size)
    kwargs.setdefault("height", size)
    kwargs.setdefault("fg_color", accent_soft())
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
    ctk.CTkLabel(frame, text=icon, font=font(28), text_color=resolve("text_faint")).pack(pady=(24, 6))
    ctk.CTkLabel(frame, text=title, font=font("body", "bold"), text_color=resolve("text_secondary")).pack()
    if hint:
        ctk.CTkLabel(frame, text=hint, font=font("small"), text_color=resolve("text_muted"), wraplength=260,
                     justify="center").pack(pady=(2, 0))
    return frame


def status_badge(parent, text, kind="neutral", **kwargs):
    """Small pill for status/metadata labels.

    ``kind``: ``neutral`` | ``accent`` | ``success`` | ``warning`` |
    ``danger``. Text uses the matching status color on a soft tint.
    """
    palettes = {
        "neutral": (resolve("text_secondary"), resolve("surface_active")),
        "accent": (ACCENT, accent_soft()),
        "success": (SUCCESS, SUCCESS_SOFT),
        "warning": (WARNING, WARNING_SOFT),
        "danger": (DANGER, DANGER_SOFT),
    }
    fg, bg = palettes.get(kind, palettes["neutral"])
    kwargs.setdefault("fg_color", bg)
    kwargs.setdefault("corner_radius", RADII["sm"])
    kwargs.setdefault("height", 20)
    badge = ctk.CTkLabel(parent, text=text, font=font("micro", "bold"),
                         text_color=fg, **kwargs)
    badge.pack_propagate(False)
    return badge


def list_row(parent, title, subtitle=None, icon=None, *, selected=False,
             on_click=None, on_context=None, badge=None, **kwargs):
    """Standard selectable list row used across apps and shell surfaces.

    Returns the row frame. Rows get consistent hover/selection colors,
    optional accent icon badge, secondary line and a right-side badge.
    """
    kwargs.setdefault("fg_color", resolve("surface_active" if selected else "surface"))
    kwargs.setdefault("corner_radius", RADII["md"])
    kwargs.setdefault("border_width", 1)
    kwargs.setdefault("border_color", ACCENT if selected else resolve("border"))
    row = ctk.CTkFrame(parent, height=52, **kwargs)
    row.pack_propagate(False)

    inner = ctk.CTkFrame(row, fg_color="transparent")
    inner.pack(fill="both", expand=True, padx=10)
    if icon:
        icon_badge(inner, icon, size=30).pack(side="left", padx=(0, 10))
    text_col = ctk.CTkFrame(inner, fg_color="transparent")
    text_col.pack(side="left", fill="both", expand=True)
    ctk.CTkLabel(text_col, text=title, font=font("small", "bold"),
                 text_color=resolve("text_primary"), anchor="w").pack(anchor="w")
    if subtitle:
        ctk.CTkLabel(text_col, text=subtitle, font=font("micro"),
                     text_color=resolve("text_secondary"), anchor="w").pack(anchor="w")
    if badge is not None:
        if isinstance(badge, tuple):
            status_badge(row, badge[0], kind=badge[1]).place(relx=1.0, x=-8,
                                                           rely=0.5, anchor="e")
        else:
            ctk.CTkLabel(row, text=str(badge), font=font("micro", "bold"),
                         text_color=resolve("text_secondary")).place(relx=1.0, x=-8, rely=0.5,
                                                 anchor="e")

    if on_click or on_context:
        def _click(_e=None):
            if on_click:
                on_click()
        def _context(e):
            if on_context:
                on_context(e)
        def _walk(w):
            w.bind("<Button-1>", _click)
            w.bind("<Button-3>", _context)
            for child in w.winfo_children():
                _walk(child)
        _walk(row)

    animated_hover(row, row.cget("fg_color"),
                   resolve("surface_active" if selected else "surface_hover"),
                   recursive=True)
    return row


# ---------------------------------------------------------------------------
# Controls
# ---------------------------------------------------------------------------

def style_button(button, kind="ghost", **_ignored):
    """Apply the standard button palette to an existing CTkButton."""
    presets = {
        "primary": dict(fg_color=resolve("surface_active"), hover_color=resolve("surface_active_hover"), text_color=resolve("text_primary")),
        "accent": dict(fg_color=accent_soft(), hover_color=accent_soft_hover(), text_color=ACCENT),
        "ghost": dict(fg_color="transparent", hover_color=resolve("surface_hover"), text_color=resolve("text_primary")),
        "danger": dict(fg_color=DANGER_SOFT, hover_color=DANGER_HOVER, text_color=DANGER),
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


def icon_button(parent, glyph, command=None, *, size=30, kind="ghost",
                font_kw=None, **kwargs):
    """Square glyph button for chrome rows (panel close, window controls).

    Defaults match the window-chrome convention: transparent resting
    state, ``PANEL_HOVER`` hover, ``MUTED`` glyph. ``kind="danger"``
    gives the close-button treatment (soft red hover, ``DANGER`` glyph).
    """
    kwargs.setdefault("width", size)
    kwargs.setdefault("height", size)
    kwargs.setdefault("corner_radius", 8)
    kwargs.setdefault("border_width", 0)
    presets = {
        "ghost": dict(fg_color="transparent", hover_color=resolve("surface_hover"),
                      text_color=resolve("text_secondary")),
        "danger": dict(fg_color="transparent", hover_color=DANGER_HOVER_STRONG,
                       text_color=DANGER),
    }
    preset = presets.get(kind, presets["ghost"])
    for key in ("fg_color", "hover_color", "text_color"):
        kwargs.setdefault(key, preset[key])
    kwargs.setdefault("font", (font_kw or font("body", "bold")))
    return ctk.CTkButton(parent, text=glyph, command=command, **kwargs)


def style_segmented(seg, **kwargs):
    """Normalize a CTkSegmentedButton to the shared surface palette."""
    seg.configure(
        fg_color=resolve("background"),
        selected_color=resolve("surface_active"),
        selected_hover_color=resolve("surface_active_hover"),
        unselected_color="transparent",
        unselected_hover_color=resolve("surface_hover"),
        text_color=resolve("text_primary"),
        selected_text_color=resolve("text_primary"),
        font=kwargs.pop("font", font("small")),
        corner_radius=8,
        **kwargs,
    )
    return seg


def style_entry(entry, **kwargs):
    """Normalize an entry/search field to the shared surface palette."""
    entry.configure(
        fg_color=resolve("background"),
        border_color=resolve("border_strong"),
        text_color=resolve("text_primary"),
        placeholder_text_color=resolve("text_muted"),
        font=kwargs.pop("font", font("body")),
        corner_radius=10,
        border_width=1,
        **kwargs,
    )
    return entry


def style_scroll(frame, **kwargs):
    """Normalize a CTkScrollableFrame scrollbar/track colors."""
    kwargs.setdefault("fg_color", "transparent")
    kwargs.setdefault("scrollbar_button_color", resolve("border_strong"))
    kwargs.setdefault("scrollbar_button_hover_color", resolve("text_secondary"))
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
        # Scroll-glide: cards die onder de cursor langs gaan vuren
        # Enter/Leave — elke tween dan is flitsen. Eerst de lopende tween
        # stoppen, dan even wachten tot de glide pauzeert; de retry
        # constructeert de eindkleur zodra de scroll gestopt is.
        try:
            from ui import glass as _glass
            if _glass.panel_scroll_active():
                try:
                    widget.after(160, lambda: apply(target_rgb))
                except Exception:
                    pass
                return
        except Exception:
            pass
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


# ---------------------------------------------------------------------------
# Theme layer (WP-DS-01) — Elegant Floating Glass, light + dark
#
# The constants above remain the canonical DARK values consumed by legacy
# code. This layer adds theme-aware resolution for new and shared
# components: ``resolve()`` returns the surface/text/border token for the
# active theme (``config["appearance"]``: "dark" default, "light" opt-in).
# Accent and status colors stay theme-independent — the configured accent
# (#568DD1 family) reads correctly on both surfaces.
# ---------------------------------------------------------------------------


def theme_name() -> str:
    """Active theme name: ``"dark"`` (default) or ``"light"``.

    Reads ``config["appearance"]`` live so a settings change applies to
    newly built components without an app restart. Unknown values fall
    back to dark — the historically only supported theme.
    """
    try:
        from core.config import load_config
        value = str(load_config().get("appearance", "dark")
                    or "dark").strip().lower()
    except Exception:
        value = "dark"
    return "light" if value == "light" else "dark"


# Surface/text/border roles per theme. The dark entry references the
# existing constants — single source of truth, no duplicated values.
_THEME_TOKENS = {
    "dark": {
        "background": BG_DEEPEST,
        "background_secondary": BG,
        "surface": PANEL,
        "surface_secondary": BG_ALT,
        "surface_elevated": ELEVATED,
        "surface_hover": PANEL_HOVER,
        "surface_active": PANEL_ACTIVE,
        "surface_active_hover": PANEL_ACTIVE_HOVER,
        "text_primary": TEXT,
        "text_secondary": MUTED,
        "text_muted": FAINT_TEXT,
        "text_faint": FAINT,
        "border": BORDER,
        "border_subtle": "#1C293A",
        "border_strong": BORDER_STRONG,
    },
    # Elegant Floating Glass — light: calm off-white desktop, white
    # floating surfaces, quiet slate text, restrained borders. The
    # primary accent #568DD1 carries interactive meaning on both themes.
    "light": {
        "background": "#EDF0F4",
        "background_secondary": "#F5F7FA",
        "surface": "#FFFFFF",
        "surface_secondary": "#F0F3F7",
        "surface_elevated": "#FFFFFF",
        "surface_hover": "#E7ECF2",
        "surface_active": "#DDE5EE",
        "surface_active_hover": "#CFD9E4",
        "text_primary": "#17212B",
        "text_secondary": "#45566B",
        "text_muted": "#66788C",
        "text_faint": "#93A1B1",
        "border": "#D2DAE3",
        "border_subtle": "#E1E7EE",
        "border_strong": "#BFCAD6",
    },
}


def resolve(name, default=None):
    """Theme-aware token lookup for shared/new components.

    Resolution order: active theme's surface/text/border token → the
    existing semantic ``COLORS`` map (accent stays live via ``color()``)
    → ``default``. Legacy ``from ui.design import BG`` style constants
    remain dark-theme values — migrate call sites to ``resolve()`` when
    a surface is touched for light-mode support.
    """
    key = str(name).lower().replace("-", "_")
    theme = _THEME_TOKENS.get(theme_name()) or _THEME_TOKENS["dark"]
    if key in theme:
        return theme[key]
    return color(key, default)


def theme_palette() -> dict:
    """Snapshot of the active theme's surface/text/border tokens."""
    theme = _THEME_TOKENS.get(theme_name()) or _THEME_TOKENS["dark"]
    return dict(theme)
