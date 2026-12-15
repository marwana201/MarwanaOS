"""Lesson Assistant panel — compact, non-intrusive teacher-facing
surface for context-aware recommendations (Fase 2.6).

Design: Elegant Floating Glass. A small collapsible pill in the
bottom-right work area expands into a quiet glass card list. The
panel NEVER steals focus, never blocks the whiteboard, never moves
windows and never performs actions itself — every button forwards to
the RecommendationUiAdapter → existing LessonController API.

Lifecycle: hidden while there are no open recommendations; shows a
count pill when items exist; expands on click; items disappear via
the existing accept/dismiss/expire lifecycle.
"""
from __future__ import annotations

from typing import Any

import customtkinter as ctk

from core.lesson_controller.recommendation_adapter import (
    RecommendationUiAdapter, action_label, category_label,
    environment_label, get_shared_adapter, is_informational,
    lesson_mode_label, priority_level, reliability_label)
from ui.design import MUTED, PANEL_HOVER, TEXT, font, primary
from ui.glass import (
    GLASS_EDGE, GLASS_INTERACTIVE, apply_round_region,
    current_accent, glass_frame, popup_window)

_MAX_CARDS = 3

_PRIORITY_DOTS = {"high": 3, "normal": 2, "low": 1}
_PRIORITY_COLOR = {"high": None, "normal": None, "low": MUTED}
# high/normal use the live accent; low stays muted.


class RecommendationPanel:
    """Floating glass panel bound to a RecommendationUiAdapter.

    ``master`` is the desktop frame/widget used as Tk parent.
    ``adapter`` is injectable for tests; defaults to a subscribed
    adapter on the process LessonController singleton.
    """

    def __init__(self, master: Any, adapter: Any = None) -> None:
        self._master = master
        if adapter is None:
            # Shared view-sync adapter: the Teacher Workspace attaches
            # its own listener to the SAME instance — one cache, one
            # truth (the LessonController engine).
            self._adapter = get_shared_adapter(
                schedule=lambda fn: self._gui_after(fn))
            self._owns_adapter = False
        else:
            self._adapter = adapter
            self._owns_adapter = True
        self._unlisten = None
        self._win = None          # ctk.CTkToplevel (popup_window)
        self._body = None         # inner container frame
        self._cards: dict[str, Any] = {}
        self._expanded = False
        self._details_open: set[str] = set()
        self._closed = False
        # Taskbar-embedded mode: the desktop owns the indicator button;
        # this panel only reports the open-item count and renders the
        # card list when the teacher explicitly opens it.
        self.taskbar_embedded = False
        self.on_count_change = None
        self._taskbar_open = False
        try:
            self._unlisten = self._adapter.add_change_listener(
                lambda: self._gui_after(self._render))
        except Exception:
            self._unlisten = None
        # initial sync on the GUI thread (controller may do first-time
        # context work — never block the caller's construction path)
        self._gui_after(self._initial_sync)

    def _initial_sync(self) -> None:
        if self._closed:
            return
        try:
            self._adapter.refresh()
        except Exception:
            pass
        self._render()

    # ---------------------------------------------------------------
    # Threading helper — everything UI-side runs on the Tk thread
    # ---------------------------------------------------------------

    def _gui_after(self, fn) -> None:
        try:
            self._master.after(0, fn)
        except Exception:
            try:
                fn()
            except Exception:
                pass

    # ---------------------------------------------------------------
    # Render
    # ---------------------------------------------------------------

    def _items(self):
        try:
            return self._adapter.items()
        except Exception:
            return []

    def _render(self) -> None:
        if self._closed or getattr(self, "_creating", False):
            return
        items = self._items()
        count = len(items)
        if self.on_count_change is not None:
            try:
                self.on_count_change(count)
            except Exception:
                pass
        if not items:
            self._taskbar_open = False
            self._hide()
            return
        if self.taskbar_embedded and not self._taskbar_open:
            # Indicator lives on the taskbar — no floating pill.
            self._hide()
            return
        if self._win is None or not self._win.winfo_exists():
            self._ensure_window()
            if self._win is None:
                return
        else:
            try:
                if str(self._win.state()) == "withdrawn":
                    self._win.deiconify()
            except Exception:
                pass
        self._rebuild(items)

    def is_open(self) -> bool:
        return bool(self._taskbar_open)

    def has_open_items(self) -> bool:
        """True while the controller has open recommendations."""
        return bool(self._items())

    # ------------------------------------------------------- taskbar mode

    def toggle_taskbar(self) -> None:
        """Open/close the card list from the taskbar indicator."""
        self._taskbar_open = not self._taskbar_open
        if self._taskbar_open:
            self._expanded = True
            for rec in self._items()[:_MAX_CARDS]:
                try:
                    self._adapter.mark_shown(rec.recommendation_id)
                except Exception:
                    pass
        self._render()

    def _close_taskbar(self) -> None:
        self._taskbar_open = False
        self._render()

    def _ensure_window(self) -> None:
        # popup_window() pumps Tk events (update_idletasks) before it
        # returns — a queued _render can re-enter here while
        # self._win is still None and spawn a duplicate orphan
        # toplevel. Guard both entry points.
        if getattr(self, "_creating", False):
            return
        self._creating = True
        try:
            win, panel = popup_window(
                self._master, level="elevated", radius=16,
                highlight=True)
            self._win = win
            self._panel = panel
            self._body = ctk.CTkFrame(panel, fg_color="transparent")
            self._body.pack(fill="both", expand=True,
                            padx=12, pady=10)
            # Toplevel bind: panel is a CTkFrame whose bind() proxies to a
            # focusless canvas — key events never reach it.
            win.bind("<Escape>",
                     lambda _e: self._close_taskbar())
        finally:
            self._creating = False
        # No focus steal: overrideredirect toplevels receive clicks
        # without activation; we only lift, never grab the keyboard.
        self._place()

    def _place(self) -> None:
        """Position bottom-right inside the work area, above the
        taskbar — physical pixels, clamped to monitor bounds."""
        if self._win is None:
            return
        try:
            from core.display_geometry import (
                primary_monitor_geometry)
            geom = primary_monitor_geometry(self._master)
            mon_x = geom.left
            mon_y = geom.top
            # work area already excludes the taskbar on this stack
            work_right = (geom.work_left or geom.left) + \
                (geom.work_width or geom.width)
            work_bottom = (geom.work_top or geom.top) + \
                (geom.work_height or geom.height)
            # The MarwanaOS taskbar capsule is a plain always-on-top
            # window — SPI work area does NOT exclude it, so the pill
            # would slide underneath it. Cap the bottom edge at the
            # capsule's real top instead (user's taskbar stays put).
            try:
                desk = getattr(self._master, "desktop", None)
                tb = desk.taskbar_phys_rect() if desk is not None else None
                if tb:
                    work_bottom = min(work_bottom, int(tb[1]) - 10)
            except Exception:
                pass
            margin = 14
            w = 360
            # Measure the REAL content height — fixed guesses clipped
            # cards at non-100% DPI. Tk pixels map 1:1 to physical px
            # on this stack (verified on-device, Fase 2.6.1).
            try:
                self._win.update_idletasks()
                req_h = int(self._win.winfo_reqheight())
            except Exception:
                req_h = 0
            work_top = int(geom.work_top or mon_y)
            max_h = int(work_bottom) - work_top - 2 * margin
            h = req_h if req_h > 0 else 44
            h = max(40, min(h, max(120, max_h)))
            x = max(int(mon_x) + margin,
                    int(work_right) - w - margin)
            y = max(work_top + margin,
                    int(work_bottom) - h - margin)
            try:
                from ui.glass import set_physical_geometry
                set_physical_geometry(self._win, int(x), int(y),
                                      int(w), int(h))
            except Exception:
                self._win.geometry(f"{w}x{h}+{int(x)}+{int(y)}")
            apply_round_region(self._win, radius=16)
            try:
                self._win.lift()
            except Exception:
                pass
        except Exception:
            pass

    def _desired_height(self) -> int:
        """Fallback only — ``_place`` prefers measured reqheight."""
        if not self._expanded:
            return 56
        n = min(len(self._items()), _MAX_CARDS)
        return 40 + n * 190 + 8

    def _rebuild(self, items) -> None:
        # clear body
        for child in self._body.winfo_children():
            child.destroy()
        self._cards.clear()

        accent = current_accent()

        # Header row: label + collapse/expand toggle + close-all
        header = ctk.CTkFrame(self._body, fg_color="transparent",
                              height=30)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(
            header, text="LESSENASSISTENT",
            font=font("micro", "bold", mono=True),
            text_color=MUTED).pack(side="left")
        count = len(items)
        ctk.CTkLabel(
            header, text=f"{count} suggestie{'ën' if count != 1 else ''}",
            font=font("micro"), text_color=accent).pack(side="left",
                                                        padx=8)
        embedded_open = self.taskbar_embedded and self._taskbar_open
        toggle = ctk.CTkButton(
            header,
            text="✕" if embedded_open else ("−" if self._expanded else "+"),
            width=26, height=24, corner_radius=7,
            fg_color=GLASS_INTERACTIVE, hover_color=PANEL_HOVER,
            text_color=TEXT, font=font("small", "bold"),
            command=self._close_taskbar if embedded_open else self._toggle)
        toggle.pack(side="right")

        if not self._expanded:
            self._place()
            return

        for rec in items[:_MAX_CARDS]:
            self._cards[rec.recommendation_id] = self._build_card(
                rec, accent)
        extra = count - _MAX_CARDS
        if extra > 0:
            ctk.CTkLabel(
                self._body, text=f"+ {extra} meer — open de volledige "
                                 f"weergave via details",
                font=font("micro"), text_color=MUTED,
                anchor="w").pack(fill="x", pady=(2, 0))
        self._place()

    def _toggle(self) -> None:
        self._expanded = not self._expanded
        if self._expanded:
            # mark currently visible items as shown (existing lifecycle)
            for rec in self._items()[:_MAX_CARDS]:
                try:
                    self._adapter.mark_shown(rec.recommendation_id)
                except Exception:
                    pass
        self._render()

    # ---------------------------------------------------------------
    # Card
    # ---------------------------------------------------------------

    def _build_card(self, rec, accent):
        rid = rec.recommendation_id
        info = is_informational(rec)
        card = glass_frame(self._body, level="base", radius=12,
                           highlight=False)
        card.pack(fill="x", pady=4)

        # Category chip + priority dots (visual levels, no numbers)
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=10, pady=(8, 2))
        ctk.CTkLabel(
            top, text=category_label(rec).upper(),
            font=font("micro", "bold", mono=True),
            text_color=accent).pack(side="left")
        lvl = priority_level(int(getattr(rec, "priority", 50) or 50))
        dots = _PRIORITY_DOTS[lvl]
        dot_color = accent if lvl != "low" else MUTED
        dots_frame = ctk.CTkFrame(top, fg_color="transparent")
        dots_frame.pack(side="right")
        for i in range(3):
            ctk.CTkLabel(
                dots_frame, text="●",
                font=font("micro"),
                text_color=dot_color if i < dots else GLASS_EDGE
            ).pack(side="left", padx=1)

        wrap = 300
        ctk.CTkLabel(
            card, text=getattr(rec, "title", ""),
            font=font("small", "bold"), text_color=TEXT,
            anchor="w", justify="left", wraplength=wrap).pack(
            fill="x", padx=10)
        ctk.CTkLabel(
            card, text=getattr(rec, "description", ""),
            font=font("small"), text_color=MUTED,
            anchor="w", justify="left", wraplength=wrap).pack(
            fill="x", padx=10, pady=(0, 6))

        # Details (inline expand — no second window)
        detail_box = ctk.CTkFrame(card, fg_color="transparent")
        if rid in self._details_open:
            self._fill_details(detail_box, rid)
            detail_box.pack(fill="x", padx=10, pady=(0, 6))

        # Actions
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=(0, 8))

        det_btn = ctk.CTkButton(
            row, text="Details", width=64, height=26,
            corner_radius=8, fg_color=GLASS_INTERACTIVE,
            hover_color=PANEL_HOVER, text_color=TEXT,
            font=font("small"),
            command=lambda r=rid: self._toggle_details(r))
        det_btn.pack(side="left", padx=2)

        if info:
            primary(row, "Sluiten",
                    lambda r=rid: self._dismiss(r),
                    width=76, height=26,
                    fg_color=GLASS_INTERACTIVE,
                    hover_color=PANEL_HOVER, text_color=TEXT,
                    font=font("small", "bold")).pack(side="right",
                                                     padx=2)
        else:
            ctk.CTkButton(
                row, text="Negeren", width=70, height=26,
                corner_radius=8, fg_color="transparent",
                hover_color=PANEL_HOVER, text_color=MUTED,
                border_width=1, border_color=GLASS_EDGE,
                font=font("small"),
                command=lambda r=rid: self._dismiss(r)
            ).pack(side="right", padx=2)
            primary(row, action_label(rec),
                    lambda r=rid: self._accept(r),
                    width=110, height=26,
                    font=font("small", "bold")).pack(side="right",
                                                     padx=2)
        return card

    def _fill_details(self, box, rid):
        for child in box.winfo_children():
            child.destroy()
        d = self._adapter.details(rid) or {}
        lines = []
        kind = d.get("kind")
        lines.append("Soort: " + ("informatief" if kind ==
                                  "informational" else "actiegericht"))
        topic = d.get("topic")
        if topic:
            lines.append(f"Onderwerp: {topic}")
        for key, label in (("display_reliability", "Schermcontext"),
                           ("math_reliability", "Wiskundige context")):
            val = d.get(key)
            if val:
                lines.append(f"{label}: {reliability_label(val)}")
        mode = d.get("lesson_mode")
        env = d.get("environment_mode")
        if mode or env:
            lines.append(
                f"Les: {lesson_mode_label(mode)} · omgeving: "
                f"{environment_label(env)}")
        for i, line in enumerate(lines):
            ctk.CTkLabel(
                box, text=line, font=font("micro"),
                text_color=MUTED, anchor="w", justify="left",
                wraplength=300).pack(fill="x")

    def _toggle_details(self, rid):
        if rid in self._details_open:
            self._details_open.discard(rid)
        else:
            self._details_open.add(rid)
        self._render()

    # ---------------------------------------------------------------
    # Actions — forward only; the controller owns the lifecycle
    # ---------------------------------------------------------------

    def _accept(self, rid):
        try:
            self._adapter.accept(rid)
        except Exception:
            pass
        self._render()

    def _dismiss(self, rid):
        try:
            self._adapter.dismiss(rid)
        except Exception:
            pass
        self._render()

    # ---------------------------------------------------------------
    # Lifecycle
    # ---------------------------------------------------------------

    def _hide(self):
        if self._win is not None and self._win.winfo_exists():
            try:
                self._win.withdraw()
            except Exception:
                pass

    def close(self):
        """Destroy the panel and shut the adapter down cleanly."""
        self._closed = True
        if self._win is not None and self._win.winfo_exists():
            try:
                self._win.destroy()
            except Exception:
                pass
        self._win = None
        # Detach THIS surface's listener; a shared adapter stays alive
        # for other surfaces (Teacher Workspace). Only an adapter this
        # panel was explicitly given is shut down here.
        try:
            if self._unlisten is not None:
                self._unlisten()
        except Exception:
            pass
        try:
            if self._owns_adapter:
                self._adapter.shutdown()
        except Exception:
            pass

    def refresh(self):
        """Public refresh hook (e.g. after lesson lifecycle changes)."""
        try:
            self._adapter.refresh()
        except Exception:
            pass


__all__ = ["RecommendationPanel"]
