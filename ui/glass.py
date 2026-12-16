"""Glass Surfaces 6.0 — shared glass design system.

CTk has no real backdrop blur. The glass look here is a *layered
surface treatment*: a slightly-lighter-than-desktop base, a thin edge,
a restrained top highlight, and tonal variation between surface levels.
The accent is read LIVE from config (never frozen at import) so
Personalization changes propagate to panels built after the change.
"""

from __future__ import annotations

import ctypes
import os
import time

import customtkinter as ctk

from ui.design import (
    ACCENT, ACCENT_SOFT, BG, BG_ALT,
    BORDER, MUTED, PANEL, PANEL_ACTIVE, PANEL_HOVER, SUCCESS, WARNING,
)

# ---------------------------------------------------------------------------
# Glass tokens (§3)
# ---------------------------------------------------------------------------

# 7.1 Layered Glass: the old ladder (PANEL→#1B2A44→BG_ALT) spanned ~15
# luminance levels against a lum≈24 wallpaper — surfaces were
# indistinguishable. New ladder targets measured separation:
#   base ≈ lum 42 · elevated ≈ 55 · interactive ≈ 66 (vs wallpaper 24).
GLASS_BASE = "#1B2740"      # widget surfaces — clearly above wallpaper
GLASS_ELEVATED = "#243452"  # floating panels / taskbar — visibly raised
GLASS_INTERACTIVE = "#2C3F63"  # controls inside panels
GLASS_HOVER = "#34496F"
GLASS_PRESSED = "#2A3A5E"
GLASS_SELECTED = ACCENT_SOFT
GLASS_EDGE = "#3D5278"      # hairline perimeter — visible, restrained
GLASS_HIGHLIGHT = "#4A6A96" # upper-edge reflection — actually visible
GLASS_RIM = "#0B1119"       # darker lower/perimeter edge — depth cue
GLASS_DIVIDER = "#2A3A55"   # internal separators
GLASS_SHADOW = "#05080F"    # separation tone (used as outer rim)

# Elegant Floating Glass — light theme palette (WP-U-2). Same layered
# treatment, inverted luminance: bright canvas, white elevated surfaces,
# quiet slate edges. Resolved at call time; dark values above are the
# single source for the default theme and stay byte-identical.
_GLASS_LIGHT = {
    "base": "#EEF1F5",
    "elevated": "#FFFFFF",
    "interactive": "#E4EAF1",
    "hover": "#D9E1EA",
    "pressed": "#CBD5E0",
    "edge": "#C3CEDB",
    "highlight": "#FFFFFF",
    "rim": "#BCC8D6",
    "divider": "#D5DDE7",
    "shadow": "#8E9BAB",
}
_GLASS_DARK = {
    "base": GLASS_BASE,
    "elevated": GLASS_ELEVATED,
    "interactive": GLASS_INTERACTIVE,
    "hover": GLASS_HOVER,
    "pressed": GLASS_PRESSED,
    "edge": GLASS_EDGE,
    "highlight": GLASS_HIGHLIGHT,
    "rim": GLASS_RIM,
    "divider": GLASS_DIVIDER,
    "shadow": GLASS_SHADOW,
}


def _glass_palette() -> dict:
    """Active glass palette — light tokens when ``appearance="light"``."""
    try:
        from ui.design import theme_name
        if theme_name() == "light":
            return _GLASS_LIGHT
    except Exception:
        pass
    return _GLASS_DARK


def current_accent() -> str:
    """Live accent from config — NOT the import-time ACCENT constant."""
    try:
        from core.config import accent_color
        return accent_color()
    except Exception:
        return ACCENT


def accent_soft() -> str:
    try:
        from core.config import accent_color
        a = accent_color()
        r, g, b = int(a[1:3], 16), int(a[3:5], 16), int(a[5:7], 16)
        return f"#{int(r*0.35+17*0.65):02X}{int(g*0.35+27*0.65):02X}{int(b*0.35+40*0.65):02X}"
    except Exception:
        return ACCENT_SOFT


# ---------------------------------------------------------------------------
# Surface primitive
# ---------------------------------------------------------------------------

def glass_frame(parent, *, level: str = "base", radius: int = 14,
                highlight: bool = True, **kwargs):
    """A glass surface: layered base + hairline edge + top highlight.

    level: 'base' | 'elevated' | 'interactive'
    Returns the CTkFrame (highlight is an inner strip the caller may
    ignore — it is packed at the top automatically).
    """
    pal = _glass_palette()
    colors = {"base": pal["base"], "elevated": pal["elevated"],
              "interactive": pal["interactive"]}
    fg = colors.get(level, pal["base"])
    frame = ctk.CTkFrame(
        parent, fg_color=fg, corner_radius=radius,
        border_width=kwargs.pop("border_width", 1),
        border_color=kwargs.pop("border_color", pal["edge"]), **kwargs)
    # Two-tone rim as packed 1px rows: they claim the top/bottom parcels
    # before the caller packs content — deterministic render, and the
    # padx keeps strips clear of the rounded corners.
    if highlight:
        try:
            ctk.CTkFrame(frame, height=2, fg_color=pal["highlight"],
                         corner_radius=0).pack(fill="x",
                                               padx=max(6, radius // 2))
            ctk.CTkFrame(frame, height=2, fg_color=pal["rim"],
                         corner_radius=0).pack(side="bottom", fill="x",
                                               padx=max(6, radius // 2))
        except Exception:
            pass
    return frame


# ---------------------------------------------------------------------------
# Floating panels as real toplevels
# ---------------------------------------------------------------------------
#
# A CTkFrame child can only *draw* rounded corners — the corner pixels still
# belong to the parent and show its solid background (the ugly dark "bite").
# A borderless toplevel lets us clip the actual window region via Win32
# SetWindowRgn, so the corners are genuinely transparent.

def apply_round_region(widget, radius: int = 16) -> bool:
    """Clip a toplevel to rounded corners via Win32 ``SetWindowRgn``.

    ``radius`` is in logical px and is scaled by the widget's DPI factor.
    The region radius must be >= the drawn corner_radius or a thin ring of
    the widget's canvas background stays visible in the corners. Returns
    True when the region was applied; always False off Windows.
    """
    import sys
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        hwnd = int(widget.winfo_id())
        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32

        class _RECT(ctypes.Structure):
            _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                        ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

        rc = _RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rc)):
            return False
        w = rc.right - rc.left
        h = rc.bottom - rc.top
        if w < 16 or h < 16:
            return False
        try:
            scale = float(widget._get_window_scaling()) or 1.0
        except Exception:
            scale = 1.0
        d = max(8, int(round(2 * radius * scale)))  # ellipse diameter
        hrgn = gdi32.CreateRoundRectRgn(0, 0, w, h, d, d)
        if not hrgn:
            return False
        return bool(user32.SetWindowRgn(hwnd, hrgn, True))
    except Exception:
        return False


def popup_window(master, *, level: str = "elevated", radius: int = 18,
                 highlight: bool = True, **kwargs):
    """Borderless toplevel hosting a glass panel with true rounded corners.

    Returns ``(toplevel, panel)`` — ``panel`` is a normal CTkFrame, so all
    content code keeps working unchanged; only creation/close/positioning
    differ from the old in-desktop ``place()`` panels.
    """
    win = ctk.CTkToplevel(master)
    win.overrideredirect(True)
    # Transient to the main shell: an override-redirect toplevel WITHOUT a
    # WM parent is treated by Windows as a foreign activation — opening it
    # can iconify the fullscreen root (whole desktop + app windows appear
    # minimized). Transient keeps the panel owned by the shell: it stays
    # above it, hides with it, and cannot orphan the activation.
    try:
        win.transient(master.winfo_toplevel())
    except Exception:
        pass
    try:
        win.attributes("-topmost", False)
    except Exception:
        pass
    # Tk transient() does not reliably hold z-order for an
    # overrideredirect toplevel (same failure the acrylic taskbar hit:
    # GW_OWNER stayed 0, and any later root.lift()/fullscreen re-assert —
    # e.g. popup_window's own _reassert_shell — buries the panel under
    # the fullscreen root, making it unclickable-invisible). Force Win32
    # ownership to the shell root instead: an owned window structurally
    # cannot sit below its owner, so panels always stack above the
    # desktop and hide together with it.
    try:
        import ctypes
        u32 = ctypes.windll.user32
        win.update_idletasks()
        panel_hwnd = u32.GetAncestor(int(win.winfo_id()), 2) \
            or int(win.winfo_id())
        top = master.winfo_toplevel()
        root_hwnd = u32.GetAncestor(int(top.winfo_id()), 2) \
            or int(top.winfo_id())
        if panel_hwnd and root_hwnd and panel_hwnd != root_hwnd:
            u32.SetWindowLongPtrW(panel_hwnd, -8, root_hwnd)
            u32.SetWindowPos(panel_hwnd, 0, 0, 0, 0, 0,
                             0x0001 | 0x0002 | 0x0010 | 0x0200)
    except Exception:
        pass
    panel = glass_frame(win, level=level, radius=radius,
                        highlight=highlight, **kwargs)
    panel.pack(fill="both", expand=True)

    # Defensive: an override-redirect popup stealing Win32 activation can
    # make Windows iconify the fullscreen shell on some builds (the whole
    # desktop + managed app windows appear minimized). Re-assert the main
    # window once focus has settled — cheap no-op when nothing happened.
    try:
        top = master.winfo_toplevel()
    except Exception:
        top = None
    if top is not None and top is not win:
        def _reassert_shell(_top=top):
            try:
                if not _top.winfo_exists():
                    return
                restored = False
                if _top.state() == "iconic":
                    _top.deiconify()
                    _top.lift()
                    restored = True
                if restored and getattr(_top, "fullscreen_active", False):
                    try:
                        _top._apply_fullscreen_geometry()
                    except Exception:
                        pass
                desk = getattr(_top, "desktop", None)
                if desk is not None:
                    try:
                        desk.raise_taskbar()
                    except Exception:
                        pass
            except Exception:
                pass
        try:
            win.after(250, _reassert_shell)
            win.after(700, _reassert_shell)
        except Exception:
            pass
    return win, panel


def surface_rect(widget):
    """Screen rect ``(x, y, w, h)`` of any widget — physical pixels on
    this stack (``winfo_*`` reports physical; CTk ctor/place args are the
    scaled ones)."""
    try:
        return (widget.winfo_rootx(), widget.winfo_rooty(),
                widget.winfo_width(), widget.winfo_height())
    except Exception:
        return (0, 0, 1920, 1080)


def widget_phys_rect(widget):
    """Physical-pixel screen rect ``(x, y, w, h)`` of any widget, or None."""
    try:
        return (int(widget.winfo_rootx()), int(widget.winfo_rooty()),
                int(widget.winfo_width()), int(widget.winfo_height()))
    except Exception:
        return None


def _monitor_bounds(widget):
    """Physical monitor rect ``(x, y, w, h)`` under ``widget``."""
    try:
        from core.display_geometry import primary_monitor_geometry
        mon = primary_monitor_geometry(widget)
        return (mon.left, mon.top, mon.width, mon.height)
    except Exception:
        return (0, 0, 1920, 1080)


def _taskbar_footprint_fallback(widget=None):
    """Physical taskbar height when no explicit avoid-rect is available.

    ``core.taskbar_style.footprint()`` is in logical units — scale by the
    monitor DPI factor to get physical pixels.
    """
    try:
        from core.taskbar_style import footprint
        fp = int(footprint())
    except Exception:
        fp = 68
    try:
        from core.display_geometry import primary_monitor_geometry
        dpi = primary_monitor_geometry(widget).dpi if widget else 96
        fp = int(round(fp * max(1.0, dpi / 96.0)))
    except Exception:
        pass
    return max(48, fp)


def ctk_px(widget, value):
    """Convert a CTk-logical px value to PHYSICAL px for ``widget``.

    CustomTkinter multiplies constructor dims by its widget scaling
    (1.25 at 125% DPI); ``winfo_*``/Win32 work in physical pixels.
    """
    try:
        s = float(widget._get_widget_scaling()) or 1.0
    except Exception:
        s = 1.0
    return int(round(value * s))


def position_floating_panel(win, panel, *, anchor="bottom_right",
                            gap=10, margin=16, bounds=None,
                            avoid=None, center_on=None, width=None,
                            height=None, radius=18):
    """Size, place, round and raise a popup toplevel — PHYSICAL pixels only.

    Single positioning system for floating desktop panels (Start Menu,
    Quick Settings, Window Overview, Notification Center, widget library).

    ``anchor``: ``bottom_left`` | ``bottom_center`` | ``bottom_right`` |
    ``top_right`` | ``center``.
    ``avoid``:  physical rect (the taskbar) the panel must not cover —
               bottom anchors end ``gap`` px above its top edge, right
               anchors align their right edge ``margin`` px inside its
               right edge, ``center`` shifts up on overlap. When omitted,
               bottom anchors still stop above the taskbar footprint.
    ``bounds``: physical monitor rect; defaults to the monitor under
               ``win`` (multi-monitor safe via MonitorFromWindow).
    ``center_on``: widget whose horizontal center anchors a
               ``bottom_center`` panel (e.g. the Start button).
    ``width``/``height``: optional PHYSICAL-px size overrides (use
               ``ctk_px`` to convert CTk-logical dims). ``None`` measures
               the panel's requested size — call only after layout
               (``update_idletasks`` is done here). Fixed-size panels
               MUST pass explicit dims: ``winfo_req*`` is content-driven
               and can shrink/grow away from the designed size.
    Placement goes through ``set_physical_geometry`` — self-calibrating
    across DPI-awareness modes — so the final rect is exact physical px
    and always clamped inside ``bounds``.
    """
    try:
        win.update_idletasks()
        pw = max(80, int(width) if width else
                 int(panel.winfo_reqwidth() or 80))
        ph = max(80, int(height) if height else
                 int(panel.winfo_reqheight() or 80))
        bx, by, bw, bh = bounds or _monitor_bounds(win)
        mx = max(0, int(margin))
        gp = max(0, int(gap))
        has_avoid = bool(avoid) and len(avoid) == 4
        ax, ay, aw, ah = avoid if has_avoid else (0, 0, 0, 0)

        # Vertical envelope. Bottom-anchored panels stop above the taskbar
        # (explicit avoid-rect, else the taskbar footprint fallback).
        top_lim = by + mx
        if anchor.startswith("bottom"):
            if has_avoid:
                bottom_lim = ay - gp
            else:
                bottom_lim = by + bh - _taskbar_footprint_fallback(win) - gp
        else:
            bottom_lim = by + bh - mx
        avail_h = max(80, bottom_lim - top_lim)
        ph = min(ph, avail_h, max(80, bh - 2 * mx))
        pw = min(pw, max(80, bw - 2 * mx))

        # Horizontal placement per anchor.
        if anchor == "bottom_center":
            if center_on is not None:
                cr = widget_phys_rect(center_on)
                cx = (cr[0] + cr[2] // 2) if cr else (bx + bw // 2)
                x = cx - pw // 2
            else:
                x = bx + (bw - pw) // 2
        elif anchor in ("bottom_right", "top_right"):
            rx = (ax + aw - mx) if has_avoid else (bx + bw - mx)
            x = rx - pw
        elif anchor == "center":
            x = bx + (bw - pw) // 2
        else:  # bottom_left
            x = bx + mx

        # Vertical placement per anchor.
        if anchor in ("bottom_left", "bottom_center", "bottom_right"):
            y = bottom_lim - ph
        elif anchor == "top_right":
            y = by + mx
        else:  # center — shift up when it would cover the taskbar
            y = by + (bh - ph) // 2
            if has_avoid and y < ay + ah and y + ph > ay - gp:
                y = ay - gp - ph

        # Hard clamp: the panel can never leave the monitor bounds.
        x = max(bx, min(int(x), bx + bw - pw))
        y = max(by, min(int(y), by + bh - ph))

        if not set_physical_geometry(win, int(x), int(y), int(pw), int(ph)):
            try:
                win.geometry(f"{pw}x{ph}+{int(x)}+{int(y)}")
            except Exception:
                pass
        apply_round_region(win, radius=radius)
        win.lift()

        def _focus():
            try:
                if win.winfo_exists():
                    win.focus_force()
                    panel.focus_set()
            except Exception:
                pass

        try:
            win.after_idle(_focus)
        except Exception:
            _focus()
    except Exception:
        pass


# Tijdstip van de laatste scroll-beweging van een gebonden panel
# (monotonic seconds). animated_hover () consults panel_scroll_active()
# om kleur-tweens tijdens de glide te onderdrukken.
_scroll_activity = [0.0]
_SCROLL_QUIET_S = 0.14


def panel_scroll_active() -> bool:
    """True terwijl een panel nog nazweeft na wheel-input (~140 ms).

    Cards die onder de stilstaande cursor scrollen vuren anders een
    Enter/Leave-storm per widget → hover-tweens laten de tegels flitsen.
    """
    try:
        return (time.monotonic() - _scroll_activity[0]) < _SCROLL_QUIET_S
    except Exception:
        return False


def bind_panel_scroll(container, canvas, *, direct=False):
    """Mouse-wheel scrolling for popup panels — works over EVERY widget.

    Bound ONCE on the panel's toplevel: Tk dispatch runs widget → class
    → toplevel → all, so a single toplevel binding covers every current
    AND future descendant (cards re-render constantly — per-widget
    binds silently died on refresh, which made scroll feel different
    per panel). Returning "break" stops CTkScrollableFrame's own
    ``bind_all("<MouseWheel>")`` handler so exactly one scroll fires.

    ``direct=True`` skips the eased glide entirely: every wheel delta is
    applied instantly (100% direct + 0% animation). That is the most
    responsive mode — zero input lag, no trailing motion — and is used
    by panels that must feel native (start menu).
    """
    try:
        import customtkinter as ctk
        _skip = (ctk.CTkSlider, ctk.CTkTextbox)
    except Exception:
        _skip = ()

    def _inside_skip(widget):
        """True when the event landed on (or inside) a native-scroll
        widget — those must keep their own scroll, not the panel's."""
        w = widget
        for _ in range(12):
            if _skip and isinstance(w, _skip):
                return True
            try:
                w = w.master
            except Exception:
                return False
            if w is None:
                return False
        return False

    # --- vloeiende scroll -------------------------------------------------
    # Vóór dit was elke notch een instant sprong van een vast aantal
    # canvas-units — op precision-touchpads (kleine delta's, hoge
    # frequentie) voelde dat als haperige mini-animaties. Nu accumuleren
    # wheel-events naar een fraction-target en een exponential-ease
    # animeert er in ~16 ms-stappen vloeiend naartoe — Windows-achtig.
    _PX_PER_NOTCH = 110.0     # ~110 px per volle muis-notch (delta 120)
    _state = {"cur": None, "target": None, "job": None}

    def _mark_scroll():
        _scroll_activity[0] = time.monotonic()

    def _scroll_height():
        """Hoogte van de scrollregion in px — de noemer voor
        fraction-rekeningen (yview-fraction = offset / scrollHeight).
        None als er niets te scrollen valt."""
        try:
            parts = (canvas.cget("scrollregion") or "").split()
            if len(parts) < 4:
                return None
            height = float(parts[3]) - float(parts[1])
            view_h = max(1.0, float(canvas.winfo_height()))
            return height if height > view_h + 1.0 else None
        except Exception:
            return None

    def _clamp01(v):
        return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)

    def _animate():
        st = _state
        st["job"] = None
        try:
            if st["cur"] is None or st["target"] is None:
                return
            diff = st["target"] - st["cur"]
            if abs(diff) < 0.0006:
                canvas.yview_moveto(st["target"])
                st["cur"], st["target"] = st["target"], None
                _mark_scroll()
                return
            # exponential ease: ~35% van de resterende afstand per tick —
            # snapStart snel, decel aan het eind, framedrop-vrij.
            st["cur"] += diff * 0.35
            canvas.yview_moveto(st["cur"])
            _mark_scroll()
            st["job"] = canvas.after(16, _animate)
        except Exception:
            pass

    def _on_wheel(event):
        try:
            if _inside_skip(getattr(event, "widget", None)):
                return None  # native widget scrolls itself
            height = _scroll_height()
            if height is None:
                return "break"  # content past niet scrollen
            try:
                top, bottom = canvas.yview()
            except Exception:
                return "break"
            view_frac = max(0.001, bottom - top)
            max_top = max(0.0, 1.0 - view_frac)

            if direct:
                # Direct mode: elke delta wordt direct toegepast — geen
                # animatie-job, geen na-loop, nul input-lag.
                px = -float(event.delta) * (_PX_PER_NOTCH / 120.0)
                try:
                    canvas.yview_moveto(_clamp01(
                        min(max_top, max(0.0, top + px / height))))
                    _mark_scroll()
                except Exception:
                    pass
                return "break"

            st = _state
            if st["job"] is None:
                # Animatie idle → cur/target kunnen stale zijn na een
                # scrollbar-drag of content-refresh; resync op de echte
                # positie voordat de nieuwe delta erop komt.
                st["cur"] = st["target"] = top
            elif st["cur"] is None:
                st["cur"] = top
            if st["target"] is None:
                st["target"] = top

            # delta>0 = wiel van je af → content omhoog (target daalt).
            # Kleine precisie-delta's scrollen proporcional.
            #
            # Direct + glide: ~65% van elke delta springt DIRECT mee —
            #:null input-lag, vloelt als native scroll; de resterende
            # 35%_joint de eased animatie die vloeiend bijtrekt. Pure
            # ease_only had ~50-80 ms na-loop — dat was de "nog niet
            # vloeiend"-klacht.
            px = -float(event.delta) * (_PX_PER_NOTCH / 120.0)
            st["cur"] = _clamp01(
                min(max_top, max(0.0, st["cur"] + px * 0.65 / height)))
            st["target"] = _clamp01(
                min(max_top, max(0.0,
                                 st["target"] + px * 0.35 / height)))
            try:
                canvas.yview_moveto(st["cur"])
                _mark_scroll()
            except Exception:
                pass

            if st["job"] is None:
                st["job"] = canvas.after(16, _animate)
        except Exception:
            pass
        return "break"

    try:
        container.winfo_toplevel().bind("<MouseWheel>", _on_wheel, add="+")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Acrylic surface (Taskbar 8.x) — real DWM backdrop blur on a dedicated
# transparent toplevel. Undocumented-but-stable Win32 API, guarded by
# callers with a solid-surface fallback.
# ---------------------------------------------------------------------------

ACRYLIC_KEY = "#010203"  # -transparentcolor key; must not appear in UI

# ABGR tint for ACCENT_ENABLE_ACRYLICBLURBEHIND. Alpha byte tunes the
# tint opacity independently of the (system-managed) blur radius.
# 0x4D ≈ 30% tint opacity over the blurred backdrop (~70% see-through).
# 8.1.3 tuning: alpha lowered 0x4D (~30%) -> 0x33 (~20%) after user
# feedback that 30% read as too frosted/opaque. Blur radius itself is
# DWM-managed and has no supported knob (see VISUAL_TUNING_REPORT.md).
ACRYLIC_TINT_ABGR = 0x3340271B  # #1B2740 at ~20% alpha


def acrylic_tint() -> int:
    """Effective ABGR tint.

    Priority (Taskbar 8.2):
      1. ``MARWANA_TB_TINT`` env override — dev/verification only, accepts
         a full ABGR hex value (e.g. ``0x3340271B``).
      2. Saved user setting ``taskbar.acrylic_tint`` preset
         (subtle/standard/bright) via ``core.taskbar_style``.
      3. Default preset ``standard`` (~20% tint opacity).
    """
    try:
        raw = os.environ.get("MARWANA_TB_TINT", "").strip()
        if raw:
            return int(raw, 0) & 0xFFFFFFFF
    except Exception:
        pass
    try:
        from core.taskbar_style import acrylic_tint_abgr
        return acrylic_tint_abgr()
    except Exception:
        return ACRYLIC_TINT_ABGR


class _ACCENT_POLICY(ctypes.Structure):
    _fields_ = [
        ("AccentState", ctypes.c_int),
        ("AccentFlags", ctypes.c_int),
        ("GradientColor", ctypes.c_uint32),
        ("AnimationId", ctypes.c_int),
    ]


class _WINDOW_COMPOSITION_ATTRIB(ctypes.Structure):
    _fields_ = [
        ("Attribute", ctypes.c_int),
        ("Data", ctypes.POINTER(_ACCENT_POLICY)),
        ("SizeOfData", ctypes.c_size_t),
    ]


# AccentState values for ACCENT_ENABLE_*BLURBEHIND. Both are REAL DWM
# backdrop blur — acrylic (4) is the modern noise-tinted variant,
# blurbehind (3) is the classic, softer/diffuse blur used for the
# "Soft Frosted Glass" taskbar effect (Taskbar 8.3).
ACCENT_ACRYLIC = 4
ACCENT_BLURBEHIND = 3


def apply_acrylic(win, abgr: int = ACRYLIC_TINT_ABGR,
                  accent_state: int = ACCENT_ACRYLIC) -> bool:
    """Enable a DWM backdrop-blur effect behind ``win``'s client area.

    ``accent_state`` selects the composition method:
      - ``ACCENT_ACRYLIC`` (4): acrylic blur — current default.
      - ``ACCENT_BLURBEHIND`` (3): classic blur — softer, milkier look.

    Both are genuine DWM blur, not simulated. Re-applying on the same
    HWND simply swaps the policy — no window recreation needed.

    Returns False (never raises) when the API rejects the call so the
    caller can fall back to the solid 7.2 surface.
    """
    try:
        hwnd = win.winfo_id()
        # Tk's winfo_id can be a child HWND inside the toplevel frame;
        # the accent policy must target the root window (GA_ROOT=2).
        root_hwnd = ctypes.windll.user32.GetAncestor(hwnd, 2)
        if root_hwnd:
            hwnd = root_hwnd
        policy = _ACCENT_POLICY()
        policy.AccentState = accent_state
        policy.AccentFlags = 0
        policy.GradientColor = abgr
        policy.AnimationId = 0
        data = _WINDOW_COMPOSITION_ATTRIB()
        data.Attribute = 19  # WCA_ACCENT_POLICY
        data.Data = ctypes.pointer(policy)
        data.SizeOfData = ctypes.sizeof(policy)
        return bool(ctypes.windll.user32.SetWindowCompositionAttribute(
            hwnd, ctypes.byref(data)))
    except Exception:
        return False


def window_phys_rect(widget):
    """Physical-pixel screen rect ``(x, y, w, h)`` of a toplevel.

    Uses GA_ROOT because Tk's ``winfo_id`` can be a child HWND. Returns
    None off Windows or on failure.
    """
    try:
        import ctypes
        user32 = ctypes.windll.user32

        class _RECT(ctypes.Structure):
            _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                        ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

        hwnd = user32.GetAncestor(int(widget.winfo_id()), 2) or int(widget.winfo_id())
        rc = _RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rc)):
            return None
        return (rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top)
    except Exception:
        return None


def set_physical_geometry(win, x: int, y: int, w: int, h: int,
                          max_passes: int = 3) -> bool:
    """Place a toplevel at an exact PHYSICAL-pixel rect.

    Tk's ``geometry()`` string mixes unit spaces depending on the
    process DPI-awareness (observed: offsets behave as physical px while
    width/height pick up the Tk DPI scale). Rather than guessing the
    mapping, this sets a first guess, measures the real rect via
    ``GetWindowRect`` and corrects once per axis — self-calibrating on
    any DPI/awareness combination, no hardcoded scale factor.
    """
    try:
        # First guess: treat all args as physical px. The measured
        # actual/arg ratio per axis then gives the true unit gain, and
        # the second pass lands on target (mapping is linear).
        ax, ay, aw, ah = int(x), int(y), int(w), int(h)
        for _ in range(max(1, max_passes)):
            win.geometry(f"{aw}x{ah}+{ax}+{ay}")
            win.update_idletasks()
            actual = window_phys_rect(win)
            if actual is None:
                return False
            ax0, ay0, aw0, ah0 = actual
            if (ax0, ay0, aw0, ah0) == (x, y, w, h):
                return True
            gx = (ax0 / ax) if ax else ((aw0 / aw) if aw else 1.0)
            gy = (ay0 / ay) if ay else ((ah0 / ah) if ah else 1.0)
            gw = (aw0 / aw) if aw else 1.0
            gh = (ah0 / ah) if ah else 1.0
            ax = int(round(x / gx)) if gx else ax
            ay = int(round(y / gy)) if gy else ay
            aw = int(round(w / gw)) if gw else aw
            ah = int(round(h / gh)) if gh else ah
            if min(aw, ah) < 8:
                return False
        actual = window_phys_rect(win)
        return actual is not None and actual == (x, y, w, h)
    except Exception:
        return False
