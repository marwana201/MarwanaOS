"""WP-U-5A — Focus Pane: single active pane surface in the desktop shell.

Hosts at most one pane-capable app at a time (Notes is the pilot).
The pane is a *view host*, not a second app surface: apps keep their
registry entry, storage layer and standalone window; navigation arrives
exclusively through ``core.app_navigation.activate_app(...,
surface="pane")`` which degrades to the normal window path when no
pane host exists.

Rebuild-on-focus rule (WP-U-4 §3): every ``show()`` destroys the
previous content and rebuilds it fresh — pane apps reload their JSON
store on open, so closing/reopening or switching apps never shows
stale data. Before teardown the content's ``_pane_flush`` hook runs
(save + drain the persist thread), matching window-close semantics.
"""

from __future__ import annotations

import customtkinter as ctk

from core.i18n import tr
from ui import a11y, glass
from ui.design import ACCENT, TEXT, font, icon_button

_PANE_MAX_WIDTH = 460
_PANE_MIN_WIDTH = 320
_PANE_MARGIN = 14


def _build_notes(app, host, nav_kwargs):
    from apps.notes import open_notes
    return open_notes(app, container=host, **nav_kwargs)


def _build_lesson_planner(app, host, nav_kwargs):
    from apps.lesson_planner import open_lesson_planner
    return open_lesson_planner(app, container=host, sidebar_width=140,
                               **nav_kwargs)


def _build_teaching_library(app, host, nav_kwargs):
    from apps.teaching_library import open_teaching_library
    return open_teaching_library(app, container=host, **nav_kwargs)


def _build_math_toolbox(app, host, nav_kwargs):
    from apps.math_toolbox import open_math_toolbox
    return open_math_toolbox(app, container=host, **nav_kwargs)


# app_id -> builder(app, host_frame, nav_kwargs) -> content widget.
# Only apps explicitly evaluated as pane-capable belong here; the
# standalone window path is never affected by this table.
_BUILDERS = {
    "Notes": _build_notes,
    "Lesson Planner": _build_lesson_planner,
    "Teaching Library": _build_teaching_library,
    "Math Toolbox": _build_math_toolbox,
}

_TITLES = {
    "Notes": "notes.title",
    "Lesson Planner": "lesson_planner.title",
    "Teaching Library": "teaching_library.title",
    "Math Toolbox": "math_toolbox.title",
}


class FocusPane:
    """Right-edge glass pane docked inside ``desktop.frame``.

    Hidden until ``show()`` is called; ``close()``/``toggle()`` restore
    the normal desktop. Exactly one pane app is active at a time —
    showing another app tears the previous one down first.
    """

    def __init__(self, desktop):
        self.desktop = desktop
        self.last_app_id = None
        self._open = False
        self._current = None  # {"app_id", "host", "flush"}
        self._relayout_job = None
        self._build_chrome()
        try:
            self.desktop.frame.bind("<Configure>",
                                    self._on_frame_configure, add="+")
        except Exception:
            pass

    # ------------------------------------------------------------ chrome

    def _build_chrome(self):
        self._frame = glass.glass_frame(
            self.desktop.frame, level="elevated", radius=16,
            width=_PANE_MAX_WIDTH, height=600)
        self._frame.place_forget()

        header = ctk.CTkFrame(self._frame, fg_color="transparent")
        header.pack(fill="x", padx=14, pady=(8, 4))

        self._icon = ctk.CTkLabel(header, text="▤",
                                  font=font("heading", "bold"),
                                  text_color=ACCENT)
        self._icon.pack(side="left", padx=(2, 8))
        self._title = ctk.CTkLabel(header, text="",
                                   font=font("body", "bold"),
                                   text_color=TEXT)
        self._title.pack(side="left")

        self._open_btn = icon_button(
            header, "↗", command=self._open_in_window,
            size=28, kind="ghost")
        a11y.label_icon_button(self._open_btn,
                               tr("focus_pane.open_window"))
        self._open_btn.pack(side="right", padx=(4, 0))

        self._close_btn = icon_button(
            header, "✕", command=self.close,
            size=28, kind="danger")
        a11y.label_icon_button(self._close_btn, tr("focus_pane.close"))
        self._close_btn.pack(side="right")

        self._body = ctk.CTkFrame(self._frame, fg_color="transparent")
        self._body.pack(fill="both", expand=True,
                        padx=10, pady=(0, 10))

    # ------------------------------------------------------------ layout

    @property
    def is_open(self) -> bool:
        return self._open

    @property
    def active_app_id(self):
        return self.last_app_id if self._open else None

    def _on_frame_configure(self, _event=None):
        if not self._open:
            return
        try:
            # Debounce: cancel a pending relayout before scheduling the
            # next — rapid Configure bursts coalesce into one pass.
            if self._relayout_job is not None:
                self.desktop.frame.after_cancel(self._relayout_job)
            self._relayout_job = self.desktop.frame.after(
                60, self._relayout)
        except Exception:
            pass

    def _relayout(self):
        self._relayout_job = None
        if not self._open or not self._frame.winfo_exists():
            return
        try:
            fw = self.desktop.frame.winfo_width()
            fh = self.desktop.frame.winfo_height()
        except Exception:
            return
        width = max(_PANE_MIN_WIDTH,
                    min(_PANE_MAX_WIDTH, int(fw * 0.40)))
        try:
            from ui.desktop_widgets import _taskbar_footprint
            foot = _taskbar_footprint()
        except Exception:
            foot = 90
        height = max(240, fh - foot - (_PANE_MARGIN * 2))
        try:
            # CTk.place() rejects width/height kwargs — size goes through
            # configure() (the widget's requested geometry for place).
            self._frame.configure(width=width, height=height)
            self._frame.place(relx=1.0, x=-_PANE_MARGIN, y=_PANE_MARGIN,
                              anchor="ne")
            self._frame.lift()
        except Exception:
            pass

    # ------------------------------------------------------------ content

    def _teardown(self):
        cur = self._current
        self._current = None
        self._open = False
        if cur is None:
            return
        flush = cur.get("flush")
        if callable(flush):
            try:
                flush()
            except Exception:
                pass
        host = cur.get("host")
        try:
            if host is not None and host.winfo_exists():
                host.destroy()
        except Exception:
            pass

    def show(self, app, app_id, nav_kwargs=None):
        """Show ``app_id`` in the pane; returns the content widget.

        Rebuild-on-focus: any previously shown pane app is flushed and
        destroyed first, then the new content is built fresh (apps
        reload their store on open). Returns ``None`` for apps without
        a registered pane builder.
        """
        builder = _BUILDERS.get(app_id)
        if builder is None:
            return None
        self._teardown()

        host = ctk.CTkFrame(self._body, fg_color="transparent")
        host.pack(fill="both", expand=True)
        try:
            widget = builder(app, host, dict(nav_kwargs or {}))
        except Exception:
            # Leave the pane hidden and clean — activate_app degrades
            # to the window path, and a half-built pane must never stay
            # visible with _open=True and no content.
            try:
                host.destroy()
            except Exception:
                pass
            self.close()
            raise

        flush = getattr(widget, "_pane_flush", None)
        self._current = {"app_id": app_id, "host": host, "flush": flush}
        self.last_app_id = app_id
        title_key = _TITLES.get(app_id)
        self._title.configure(
            text=tr(title_key) if title_key else str(app_id))
        self._open = True
        self._relayout()
        return widget

    def close(self):
        """Flush + tear down the pane content and hide the pane."""
        self._teardown()
        self._open = False
        try:
            self._frame.place_forget()
        except Exception:
            pass

    def toggle(self, app, app_id=None):
        if self._open:
            self.close()
            return None
        return self.show(app, app_id or self.last_app_id or "Notes")

    def _open_in_window(self):
        """Pane → window transition: activate the same app as a window."""
        app_id = self.last_app_id
        if not app_id:
            return
        try:
            from core.app_navigation import activate_app
            activate_app(self.desktop.master, app_id)
        except Exception:
            pass
