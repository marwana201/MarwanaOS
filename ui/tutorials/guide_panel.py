"""Minimal tutorial guide panel (Phase 4 pilot UI).

A small non-modal CTk panel bound to a TutorialEngine via its on_event
callback.  Shows current step text (i18n keys resolved at render time),
target-unavailable notices, and Prev/Next/Pause/Exit controls.  No
spotlight, no overlays, no focus steal beyond normal toplevel behavior.
"""
from __future__ import annotations

import customtkinter as ctk

from core.i18n import tr
from ui import a11y
from core.tutorials.engine import (ST_BLOCKED, ST_COMPLETED, ST_PAUSED,
                                   ST_RUNNING)
from ui.tutorials import _style


class GuidePanel:
    """One panel per engine session; destroyed on session end."""

    def __init__(self, engine, parent=None, on_close=None):
        self.engine = engine
        self.on_close = on_close
        self._step = None
        self._win = ctk.CTkToplevel(parent) if parent else ctk.CTkToplevel()
        self._win.title(tr("tutorial.guide.title"))
        self._win.geometry("340x220+60+60")
        self._win.configure(**_style.surface_kwargs())
        self._win.attributes("-topmost", True)
        self._win.protocol("WM_DELETE_WINDOW", self._exit_click)

        self._title = ctk.CTkLabel(self._win, text="", font=("Segoe UI", 13,
                                                          "bold"),
                                   wraplength=300, justify="left",
                                   text_color=_style.TEXT)
        self._title.pack(fill="x", padx=14, pady=(14, 4))
        self._body = ctk.CTkLabel(self._win, text="", font=("Segoe UI", 11),
                                  wraplength=300, justify="left",
                                  text_color=_style.MUTED)
        self._body.pack(fill="both", expand=True, padx=14)
        self._status = ctk.CTkLabel(self._win, text="", font=("Segoe UI", 10),
                                    text_color=_style.WARNING)
        self._status.pack(fill="x", padx=14)

        btns = ctk.CTkFrame(self._win, fg_color="transparent")
        btns.pack(fill="x", padx=14, pady=(6, 14))
        self._prev = ctk.CTkButton(btns, text="◀", width=44,
                                   **_style.secondary_kwargs(),
                                   command=self._prev)
        a11y.label_icon_button(self._prev, tr("a11y.prev_step"))
        self._prev.pack(side="left")
        self._next = ctk.CTkButton(btns, text=tr("tutorial.guide.next"),
                                   fg_color=_style.accent(),
                                   hover_color=_style.accent_hover(),
                                   text_color="#FFFFFF",
                                   command=self._next)
        self._next.pack(side="left", padx=6, expand=True, fill="x")
        self._pause = ctk.CTkButton(btns, text=tr("tutorial.guide.pause"),
                                    width=70,
                                    **_style.secondary_kwargs(),
                                    command=self._pause)
        self._pause.pack(side="left", padx=(0, 6))
        self._exit = ctk.CTkButton(btns, text=tr("tutorial.guide.exit"),
                                   width=60, fg_color=_style.DANGER,
                                   hover_color="#8A3A3A",
                                   text_color="#FFFFFF",
                                   command=self._exit_click)
        self._exit.pack(side="left")

        self._win.after(100, self._pump)

    # -- engine events ------------------------------------------------------
    def _pump(self):
        """Poll engine state (engine is synchronous; panel just reflects)."""
        try:
            prev_state = getattr(self, "_last_state", None)
            self._refresh()
            state = self.engine.state
            # Completion: engine returns to IDLE after a completed session.
            if (prev_state in (ST_RUNNING, ST_BLOCKED, ST_PAUSED)
                    and state not in (ST_RUNNING, ST_BLOCKED, ST_PAUSED)
                    and getattr(self.engine,
                                "last_completed_tutorial_id", None)):
                tid = self.engine.last_completed_tutorial_id
                self.engine.last_completed_tutorial_id = None
                try:
                    from ui.tutorials.completion import show_completion
                    show_completion(parent=self._win)
                except Exception:
                    pass
            self._last_state = state
            if state == ST_COMPLETED:
                self.close()
                return
            if not self._win.winfo_exists():
                return
            self._win.after(150, self._pump)
        except Exception:
            pass

    def _refresh(self):
        step = self.engine.get_current_step()
        state = self.engine.state
        if step != self._step:
            self._step = step
        if step is None:
            return
        self._title.configure(text=tr(step.title_key))
        self._body.configure(text=tr(step.body_key))
        self._status.configure(text="")
        # target-unavailable notice via last emitted state
        if state == ST_BLOCKED:
            self._status.configure(
                text=tr("tutorial.guide.target_unavailable"))
        self._prev.configure(state="normal" if engine_can_prev(self.engine)
                             else "disabled")
        # Re-resolve every tr() key each refresh so a mid-tutorial
        # language switch updates ALL visible text immediately —
        # buttons included — without touching the engine session.
        last = self.engine.get_session() is not None and \
            self.engine.get_session().step_index >= \
            self.engine.get_session().step_count - 1
        self._next.configure(
            text=tr("tutorial.guide.finish") if last
            else tr("tutorial.guide.next"))
        self._pause.configure(
            text=tr("tutorial.guide.resume") if state == ST_PAUSED
            else tr("tutorial.guide.pause"))
        self._exit.configure(text=tr("tutorial.guide.exit"))

    # -- controls ------------------------------------------------------------
    def _prev(self):
        self.engine.previous_step()

    def _next(self):
        self.engine.next_step()

    def _pause(self):
        if self.engine.state == ST_RUNNING:
            self.engine.pause_tutorial()
            self._pause.configure(text=tr("tutorial.guide.resume"))
        else:
            self.engine.resume_tutorial()
            self._pause.configure(text=tr("tutorial.guide.pause"))

    def _exit_click(self):
        self.engine.cancel_tutorial()
        self.close()

    def close(self):
        try:
            if self._win.winfo_exists():
                self._win.destroy()
        except Exception:
            pass
        if self.on_close:
            try:
                self.on_close()
            except Exception:
                pass


def engine_can_prev(engine) -> bool:
    s = engine.get_session()
    return bool(s and s.step_index > 0)
