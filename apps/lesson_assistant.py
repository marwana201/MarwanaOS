"""Lessenassistent — Teacher Workspace section for context-aware
recommendations (Fase 2.7).

A second PRESENTATION surface over the exact same truth as the
desktop Recommendation Panel: the shared RecommendationUiAdapter +
the LessonController engine. This module contains NO recommendation
logic, NO context analysis, NO detector/math calls — only rendering
and forwarding accept/dismiss/details intents through the adapter.

Lifecycle: ``build_lesson_assistant(parent)`` returns a frame. The
section registers its own change-listener on the shared adapter and
removes it when the frame is destroyed (workspace close), so closing
the workspace never affects the desktop pill and vice versa.
"""
from __future__ import annotations

from core.i18n import tr

from typing import Any

import customtkinter as ctk

from core.lesson_controller.recommendation_adapter import (
    action_label, category_label, environment_label,
    get_shared_adapter, is_informational, lesson_mode_label,
    priority_level, reliability_label)
from ui.design import (
    ACCENT_SOFT, BORDER, MUTED, PANEL, PANEL_HOVER, TEXT,
    font, primary, section_label)
from ui.glass import GLASS_EDGE, GLASS_INTERACTIVE

_MAX_ROWS = 4          # compact overview; details expand inline
_PRIORITY_DOTS = {"high": 3, "normal": 2, "low": 1}


class LessonAssistantSection:
    """Self-contained workspace section bound to the shared adapter.

    ``master_after`` marshals UI callbacks onto the Tk thread —
    callers pass a deferred-invoke callable bound to their window.
    """

    def __init__(self, parent: Any, *,
                 adapter: Any = None,
                 master_after=None) -> None:
        self._adapter = adapter or get_shared_adapter()
        self._marshal = master_after or (lambda fn: fn())
        self._closed = False
        self._details_open: set[str] = set()

        self.frame = ctk.CTkFrame(
            parent, fg_color=PANEL, corner_radius=14,
            border_width=1, border_color=BORDER)
        self.frame.pack(fill="x", pady=(0, 4))
        self._build_header(self.frame)
        self._list_host = ctk.CTkFrame(self.frame, fg_color="transparent")
        self._list_host.pack(fill="x", padx=14, pady=(0, 12))

        self._unlisten = None
        try:
            self._unlisten = self._adapter.add_change_listener(
                lambda: self._marshal(self._render))
        except Exception:
            self._unlisten = None
        # initial paint + data sync
        self._marshal(self._initial_sync)

        # cleanup when the workspace (or this frame) is destroyed
        try:
            self.frame.bind("<Destroy>", self._on_destroy)
        except Exception:
            pass

    # ---------------------------------------------------------------
    # Header
    # ---------------------------------------------------------------

    def _build_header(self, parent):
        head = ctk.CTkFrame(parent, fg_color="transparent")
        head.pack(fill="x", padx=14, pady=(12, 4))
        section_label(head, "Lessenassistent").pack(side="left")
        self._count_chip = ctk.CTkLabel(
            head, text="", font=font("micro", "bold", mono=True),
            text_color=ACCENT_SOFT, fg_color=ACCENT_SOFT,
            corner_radius=8)
        self._count_chip.pack(side="left", padx=8)
        self._status = ctk.CTkLabel(
            head, text="", font=font("micro"), text_color=MUTED,
            anchor="e")
        self._status.pack(side="right")

    def _initial_sync(self):
        if self._closed:
            return
        try:
            self._adapter.refresh()
        except Exception:
            pass
        self._render()

    # ---------------------------------------------------------------
    # Render
    # ---------------------------------------------------------------

    def _items(self):
        try:
            return self._adapter.items()
        except Exception:
            return []

    def _render(self):
        if self._closed:
            return
        items = self._items()
        self._paint_header(items)
        for child in self._list_host.winfo_children():
            child.destroy()
        if not items:
            ctk.CTkLabel(
                self._list_host,
                text=tr("lesson_assistant.empty"),
                font=font("small"), text_color=MUTED,
                anchor="w").pack(fill="x", pady=6)
            return
        # Highest priority first (engine order is already sorted);
        # first actionable item gets the highlighted "top" treatment.
        top_done = False
        shown = 0
        for rec in items:
            if shown >= _MAX_ROWS:
                break
            actionable = bool(getattr(rec, "requires_consent", True))
            featured = actionable and not top_done
            if featured:
                top_done = True
            self._row(self._list_host, rec, featured=featured)
            shown += 1
        extra = len(items) - shown
        if extra > 0:
            ctk.CTkLabel(
                self._list_host,
                text=f"+ {extra} meer — zie ook het lesassistent-paneel",
                font=font("micro"), text_color=MUTED,
                anchor="w").pack(fill="x", pady=(2, 0))

    def _paint_header(self, items):
        n = len(items)
        self._count_chip.configure(
            text=f"{n} open" if n else "")
        # compact lesson status — read-only context summary
        try:
            summary = self._adapter.context_summary() or {}
            mode = lesson_mode_label(summary.get("lesson_mode"))
            env = environment_label(summary.get("environment_mode"))
            bits = [b for b in (mode, env) if b]
            self._status.configure(text=" · ".join(bits))
        except Exception:
            pass

    # ---------------------------------------------------------------
    # Row
    # ---------------------------------------------------------------

    def _row(self, parent, rec, *, featured=False):
        rid = rec.recommendation_id
        info = is_informational(rec)
        row = ctk.CTkFrame(
            parent, fg_color=(ACCENT_SOFT if featured else "transparent"),
            corner_radius=10,
            border_width=(1 if featured else 0),
            border_color=GLASS_EDGE)
        row.pack(fill="x", pady=3)

        # category chip + priority dots + featured marker
        top = ctk.CTkFrame(row, fg_color="transparent")
        top.pack(fill="x", padx=10, pady=(7, 1))
        ctk.CTkLabel(
            top, text=category_label(rec).upper(),
            font=font("micro", "bold", mono=True),
            text_color=(ACCENT_SOFT if not featured else TEXT)
            if featured else _accent(),
        ).pack(side="left")
        if featured:
            ctk.CTkLabel(
                top, text=tr("lesson_assistant.top_label"), font=font("micro", "bold",
                                                     mono=True),
                text_color=TEXT).pack(side="left", padx=8)
        lvl = priority_level(int(getattr(rec, "priority", 50) or 50))
        dots = _PRIORITY_DOTS[lvl]
        dot_color = _accent() if lvl != "low" else MUTED
        df = ctk.CTkFrame(top, fg_color="transparent")
        df.pack(side="right")
        for i in range(3):
            ctk.CTkLabel(
                df, text="●", font=font("micro"),
                text_color=dot_color if i < dots else GLASS_EDGE
            ).pack(side="left", padx=1)

        wrap = 520
        ctk.CTkLabel(
            row, text=getattr(rec, "title", ""),
            font=font("small", "bold"), text_color=TEXT,
            anchor="w", justify="left", wraplength=wrap).pack(
            fill="x", padx=10)
        desc = getattr(rec, "description", "")
        ctk.CTkLabel(
            row, text=desc,
            font=font("small"), text_color=MUTED,
            anchor="w", justify="left", wraplength=wrap).pack(
            fill="x", padx=10, pady=(0, 4))

        detail_box = ctk.CTkFrame(row, fg_color="transparent")
        if rid in self._details_open:
            self._fill_details(detail_box, rid)
            detail_box.pack(fill="x", padx=10, pady=(0, 4))

        btns = ctk.CTkFrame(row, fg_color="transparent")
        btns.pack(fill="x", padx=8, pady=(0, 8))
        primary(
            btns, "Details", lambda r=rid: self._toggle_details(r),
            kind="ghost", width=70, height=28,
            font=font("small")).pack(side="left", padx=2)
        if info:
            ctk.CTkButton(
                btns, text=tr("lesson_assistant.close"), width=76, height=28,
                corner_radius=8, fg_color=GLASS_INTERACTIVE,
                hover_color=PANEL_HOVER, text_color=TEXT,
                font=font("small", "bold"),
                command=lambda r=rid: self._dismiss(r)
            ).pack(side="right", padx=2)
        else:
            ctk.CTkButton(
                btns, text=tr("lesson_assistant.dismiss"), width=76, height=28,
                corner_radius=8, fg_color="transparent",
                hover_color=PANEL_HOVER, text_color=MUTED,
                border_width=1, border_color=GLASS_EDGE,
                font=font("small"),
                command=lambda r=rid: self._dismiss(r)
            ).pack(side="right", padx=2)
            primary(
                btns, action_label(rec),
                lambda r=rid: self._accept(r),
                kind="accent", width=120, height=28,
                font=font("small", "bold")).pack(side="right",
                                                 padx=2)

    def _fill_details(self, box, rid):
        for child in box.winfo_children():
            child.destroy()
        d = self._adapter.details(rid) or {}
        lines = ["Soort: " + ("informatief" if d.get("kind") ==
                              "informational" else "actiegericht")]
        if d.get("topic"):
            lines.append(f"Onderwerp: {d['topic']}")
        for key, label in (("display_reliability", "Schermcontext"),
                           ("math_reliability", "Wiskundige context")):
            val = d.get(key)
            if val:
                lines.append(f"{label}: {reliability_label(val)}")
        mode = d.get("lesson_mode")
        env = d.get("environment_mode")
        if mode or env:
            lines.append(
                f"Les: {lesson_mode_label(mode)} · "
                f"omgeving: {environment_label(env)}")
        for line in lines:
            ctk.CTkLabel(
                box, text=line, font=font("micro"),
                text_color=MUTED, anchor="w", justify="left",
                wraplength=520).pack(fill="x")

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

    def refresh(self):
        try:
            self._adapter.refresh()
        except Exception:
            pass

    # ---------------------------------------------------------------
    # Lifecycle
    # ---------------------------------------------------------------

    def _on_destroy(self, _event=None):
        # Fires when the workspace window (or this frame) is destroyed —
        # detach the listener so no updates reach dead widgets.
        self._closed = True
        try:
            if self._unlisten is not None:
                self._unlisten()
        except Exception:
            pass
        self._unlisten = None


def _accent():
    try:
        from ui.glass import current_accent
        return current_accent()
    except Exception:
        return ACCENT_SOFT


def build_lesson_assistant(parent: Any, *, adapter: Any = None,
                           master_after=None) -> LessonAssistantSection:
    """Build the Lessenassistent section inside ``parent``.

    Returns the section object; it cleans itself up on <Destroy>.
    """
    return LessonAssistantSection(
        parent, adapter=adapter, master_after=master_after)


__all__ = ["LessonAssistantSection", "build_lesson_assistant"]
