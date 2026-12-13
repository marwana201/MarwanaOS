"""ChatQualityMixin — MarwanaChat-deelinterface.

Teacher-intelligence kwaliteitscontrole, worker en rapportweergave.
Geëxtraheerd uit apps/marwana_chat.py (M6-2); methoden zijn
ongewijzigd verplaatst — alle state blijft op de MarwanaChat-
instantie (self.*).
"""

from __future__ import annotations

from __future__ import annotations
from core.i18n import tr

import re
import threading
import time
import unicodedata
from pathlib import Path
from queue import Empty, Queue
from tkinter import filedialog, messagebox, simpledialog
import tkinter as tk
import customtkinter as ctk

from core.ai_lab import (available_model_modes, latest_chat_diagnostics, ollama_chat_stream,
                         ollama_status, resolve_model_mode)
from core.chat_sessions import (archive_session, cleanup_empty_sessions, delete_session,
                                delete_sessions, duplicate_session, export_session_advanced,
                                get_session, import_session, new_session, pin_session,
                                save_session, session_preview, sessions)
from core.config import load_config, save_config
from core.window_manager import (clear_window_content, maximize_window,
                                 clamp_geometry_to_work_area, register_window)
from ui.chat_formatting import configure_tags, render_messages, render_transcript
from ui.design import BG, BG_ALT, BG_DEEPEST, CYAN, DANGER, DANGER_SOFT, MUTED, NAVY, PANEL, PANEL_ACTIVE, primary, TEXT

from ui.chat_display import (
    _quality_report_model,
)


class ChatQualityMixin:
    # ─── Teacher Intelligence / Kwaliteitscontrole ───────────────────────

    def _quality_config(self):
        cfg = load_config().get("ai", {})
        enabled = bool(cfg.get("quality_checks", True))
        try:
            rounds = int(cfg.get("max_review_rounds", 1) or 1)
        except (TypeError, ValueError):
            rounds = 1
        return enabled, max(0, min(2, rounds))

    def _maybe_quality_check(self, user_message: str):
        """Schedule the QA pipeline for the just-finished model answer.

        Runs on a daemon thread; yields to an active generation via
        _wait_for_idle inside the worker.  The original answer is never
        touched here — adoption happens only for a successful improved
        version, with the original preserved as a variant.
        """
        enabled, max_rounds = self._quality_config()
        if not enabled or not self.session or self.sending:
            return
        msgs = self.session.get("messages", [])
        last = msgs[-1] if msgs and msgs[-1].get("role") == "assistant" else None
        if not last or last.get("quality"):
            return
        answer = last.get("content", "")
        if len(answer) < 60:
            return
        mode = resolve_model_mode(self.mode.get().split(" ·")[0])
        if not mode or not mode["available"]:
            return
        session_id = self.session["id"]
        msg_id = last.get("id")
        model = mode["model"]
        # Fase 6.5: bounded context snapshot for task-intent classification.
        # Everything before the produced answer (user + assistant turns);
        # primitives only — no widget/session objects cross the thread.
        context = [
            {"role": m.get("role"), "content": m.get("content", "")}
            for m in msgs[:-1]
            if m.get("role") in {"user", "assistant"}
            and isinstance(m.get("content"), str)
        ][-24:]
        self._quality_running = True
        self._quality_session_id = session_id
        self._quality_cancel = threading.Event()
        self._update_quality_ui()
        threading.Thread(
            target=self._quality_worker,
            args=(session_id, msg_id, user_message, answer, model, max_rounds,
                  self._quality_cancel, context),
            daemon=True,
        ).start()

    @staticmethod
    def _task_metadata(question, answer, context):
        """Fase 6.5: classify intent/response/strategy -> compact dict.

        Advisory metadata only; classification failure returns None and
        must never break the quality pipeline.
        """
        try:
            from core.task_intent import classify_task_intent
            from core.response_classifier import classify_response
            from core.quality_strategy import (
                build_quality_strategy, task_metadata)
            intent = classify_task_intent(question, context)
            response = classify_response(answer)
            strategy = build_quality_strategy(intent, response)
            return task_metadata(intent, response, strategy)
        except Exception:
            return None

    def _quality_worker(self, session_id, msg_id, question, answer, model,
                        max_rounds, cancel_event=None, context=None):
        report = None
        try:
            self._wait_for_idle()
            if self.sending:
                # Another generation started meanwhile — abort honestly.
                def abort():
                    self._quality_running = False
                    self._update_quality_ui()
                self.window.after(0, abort)
                return
            from core.teacher_intel import QualityReport, run_quality_pipeline
            report = run_quality_pipeline(model, question, answer,
                                          max_rounds=max_rounds,
                                          cancel_event=cancel_event)
            # Fase 6.5: attach compact task metadata — separate guard so a
            # classification failure can never discard a good report.
            report.task = self._task_metadata(question, answer, context)
        except Exception as exc:
            from core.teacher_intel import QualityReport
            report = QualityReport(error=tr("marwanai.quality.check_failed", exc=exc))

        def apply():
            self._quality_running = False
            sess = get_session(session_id)
            if not sess:
                return
            target = None
            for m in reversed(sess.get("messages", [])):
                if m.get("role") != "assistant":
                    continue
                if m.get("id") == msg_id or m.get("content") == answer:
                    target = m
                    break
            if target is None:
                return
            target["quality"] = report.to_dict()
            # Adopt the improved version only when the pipeline verified it;
            # the original stays recoverable as a variant (‹ ›).
            if report.improved and report.improved_text:
                original = target.get("content", "")
                variants = list(target.get("variants") or [original])
                if not variants or variants[-1] != original:
                    variants.append(original)
                variants.append(report.improved_text)
                target["variants"] = variants
                target["active_variant"] = len(variants) - 1
                target["content"] = report.improved_text
            save_session(sess)
            if self.session and self.session.get("id") == session_id:
                self.session = sess
                if not self.sending:
                    self.open_session(sess)
                else:
                    self._update_quality_ui()
                self.refresh_sessions()
        try:
            self.window.after(0, apply)
        except Exception:
            # Chat window closed while the worker ran — nothing to update.
            pass

    _QUALITY_COMPACT_NL = {
        "approved": tr("marwanai.quality.approved"),
        "attention": tr("marwanai.quality.attention"),
        "insufficient": tr("marwanai.quality.insufficient"),
        "failed": tr("marwanai.quality.failed"),
        # not_checked stays quiet — nothing was actually checked.
    }

    def _update_quality_ui(self):
        if not self.session:
            self.quality_label.configure(text="")
            return
        msgs = self.session.get("messages", [])
        last = msgs[-1] if msgs and msgs[-1].get("role") == "assistant" else None
        q = (last or {}).get("quality")
        if q is None:
            if (getattr(self, "_quality_running", False)
                    and getattr(self, "_quality_session_id", None) == self.session.get("id")):
                self.quality_label.configure(text=tr("marwana_chat.quality_checking"),
                                             text_color=MUTED)
            else:
                self.quality_label.configure(text="")
            return
        # Fase 5B.8B: compact indicator from overall_status — a technical
        # error is never shown as a content verdict.
        q = q if isinstance(q, dict) else {}
        err = str(q.get("error") or "")
        overall = str(q.get("overall_status") or "")
        improved = bool(q.get("improved"))
        if q.get("cancelled") or (err and ("annuleerd" in err.casefold() or "geannuleerd" in err.casefold() or "cancel" in err.casefold())):
            self.quality_label.configure(text=tr("marwana_chat.quality_cancelled"), text_color=MUTED)
            return
        if err:
            self.quality_label.configure(text=tr("marwana_chat.quality_failed"),
                                         text_color="#D99A9A")
            return
        label = self._QUALITY_COMPACT_NL.get(overall, "")
        if not label:
            self.quality_label.configure(text="")
            return
        text = ("✨ " if improved else "") + label
        if improved or overall == "approved":
            color = CYAN
        elif overall in ("attention", "failed"):
            color = "#D99A9A"
        else:
            color = MUTED
        self.quality_label.configure(text=text, text_color=color)

    def _show_quality_report(self):
        if not self.session:
            return
        last = self._last_assistant_message()
        q = (last or {}).get("quality")
        if not q:
            self.connection.configure(
                text=tr("marwana_chat.quality_none"), text_color=MUTED)
            return
        win = ctk.CTkToplevel(self.window)
        win.title(tr("marwanai.quality.window_title"))
        win.geometry(clamp_geometry_to_work_area(win, "560x640"))
        win.configure(fg_color=self._theme_config["sidebar"])
        win.attributes("-topmost", True)
        from ui.motion import animate_popup; animate_popup(win)
        win.transient(self.window)
        self._track_popup(win)
        t = self._theme_config
        content = ctk.CTkScrollableFrame(win, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=16, pady=16)

        tone_colors = {"": t["text"], "muted": t["muted"], "good": CYAN,
                       "warn": "#E0B36A", "bad": "#D99A9A", "cyan": CYAN}

        def section(title):
            ctk.CTkLabel(content, text=title, text_color=CYAN,
                          font=("Segoe UI", 13, "bold")).pack(anchor="w", pady=(12, 4))

        def row(parent, label, value, tone=""):
            frame = ctk.CTkFrame(parent, fg_color="transparent")
            frame.pack(fill="x", pady=2)
            ctk.CTkLabel(frame, text=label, text_color=t["muted"],
                          font=("Segoe UI", 10), width=190,
                          anchor="w").pack(side="left")
            ctk.CTkLabel(frame, text=value,
                          text_color=tone_colors.get(tone, t["text"]),
                          font=("Segoe UI", 10), anchor="w",
                          wraplength=320, justify="left").pack(
                              side="left", fill="x", expand=True)

        def render_section(sec, parent):
            for label, value, tone in sec["rows"]:
                row(parent, label, value, tone)
            # Fase 5B.8D: rejected improvement proposal — read-only
            # preview, never selectable via the ‹ › variant navigation.
            cmp_ = sec.get("compare")
            if cmp_:
                ctk.CTkLabel(parent, text=cmp_["label"],
                              text_color=t["muted"],
                              font=("Segoe UI", 10, "bold")).pack(
                                  anchor="w", pady=(6, 2))
                box = ctk.CTkTextbox(parent, height=140, wrap="word",
                                     font=("Segoe UI", 10),
                                     fg_color=t["sidebar"])
                box.pack(fill="x", pady=(0, 2))
                box.insert("1.0", str(cmp_.get("text") or ""))
                box.configure(state="disabled")
                if cmp_.get("note"):
                    ctk.CTkLabel(parent, text=cmp_["note"],
                                  text_color=t["muted"],
                                  font=("Segoe UI", 9), wraplength=500,
                                  justify="left").pack(anchor="w",
                                                      pady=(0, 4))

        # Fase 5B.8B: render the pure display model — robust against old
        # or partial QualityReport dicts. Fase 6.6: collapsible sections
        # render closed by default (metadata must not overshadow results).
        for sec in _quality_report_model(q):
            if sec.get("collapsible"):
                state = {"open": False}
                body = ctk.CTkFrame(content, fg_color="transparent")
                hdr = ctk.CTkButton(
                    content, text="▸ " + sec["title"], anchor="w",
                    fg_color="transparent", hover_color=t["sidebar"],
                    text_color=CYAN, font=("Segoe UI", 12, "bold"))

                def toggle(st=state, b=body, s=sec, h=hdr):
                    if st["open"]:
                        b.pack_forget()
                        st["open"] = False
                        h.configure(text="▸ " + s["title"])
                    else:
                        b.pack(fill="x", pady=(0, 4))
                        st["open"] = True
                        h.configure(text="▾ " + s["title"])
                        if not getattr(b, "_rendered", False):
                            render_section(s, b)
                            b._rendered = True

                hdr.configure(command=toggle)
                hdr.pack(anchor="w", pady=(12, 2), fill="x")
                continue
            section(sec["title"])
            render_section(sec, content)
        ctk.CTkLabel(content,
                     text=tr("marwanai.quality.variant_note"),
                     text_color=t["muted"], font=("Segoe UI", 9),
                     wraplength=500, justify="left").pack(anchor="w", pady=(14, 4))
