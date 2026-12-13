"""ChatCommandsMixin — MarwanaChat-deelinterface.

Regenereren, prompt-templates, slash-commando's, follow-ups.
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
                                 register_window)
from ui.chat_formatting import configure_tags, render_messages, render_transcript
from ui.design import BG, BG_ALT, BG_DEEPEST, CYAN, DANGER, DANGER_SOFT, MUTED, NAVY, PANEL, PANEL_ACTIVE, primary, TEXT



class ChatCommandsMixin:

    # ─── Regenerate ───────────────────────────────────────────────────────

    def _regenerate_last(self, mode_name=None):
        """Re-generate the most recent AI answer with the same user message.
        ``mode_name`` regenerates with a different model mode; the result is
        stored as a variant so the user can compare answers with ‹ ›."""
        if self.sending or not self.session:
            return
        msgs = self.session.get("messages", [])
        if len(msgs) < 2:
            return

        last_user_record = None
        for m in reversed(msgs):
            if m["role"] == "user":
                last_user_record = m
                break
        if not last_user_record:
            return
        last_user = last_user_record["content"]

        # Remove the last exchange (assistant answers, then the user message
        # itself) so send() re-adds the user turn exactly once.  Previous
        # answers are kept as variants so the user can flip back and forth.
        self._pending_variants = []
        popped_assistants = []
        while msgs and msgs[-1]["role"] == "assistant":
            popped_assistants.insert(0, msgs.pop())
        if msgs and msgs[-1]["role"] == "user":
            msgs.pop()
        for old in popped_assistants:
            self._pending_variants.extend(old.get("variants") or [old.get("content", "")])
        self._pending_variants = [v for v in self._pending_variants if v]
        self.session["messages"] = msgs
        self.session = save_session(self.session)

        # Re-render and re-send.  model_message preserves the original
        # attachment context so a regenerate sends identical model input.
        self.open_session(self.session)
        self.input.delete("1.0", "end")
        self.input.insert("1.0", last_user)
        self.send(model_message=last_user_record.get("model_message"),
                  mode_override=mode_name)

    def _insert_template(self, phrase: str):
        """Insert a prompt-template phrase into the input box for editing."""
        self.input.configure(state="normal")
        current = self.input.get("1.0", "end-1c").strip()
        self.input.delete("1.0", "end")
        self.input.insert("1.0", (current + " " + phrase).strip() if current else phrase)
        self.input.focus_set()

    def _handle_slash_command(self, message: str):
        """Process /-commands locally; returns a reply string or None."""
        from core.ai_lab import load_user_memory, remember_fact, forget_memory
        parts = message.strip().split(None, 1)
        cmd = parts[0].casefold()
        arg = parts[1].strip() if len(parts) > 1 else ""

        if cmd in {"/onthoud", "/onth"}:
            if not arg:
                return tr("marwanai.engine.slash_remember_usage")
            try:
                added = remember_fact(arg)
            except ValueError as exc:
                return str(exc)
            return (tr("marwanai.engine.remembered", arg=arg) if added
                    else tr("marwanai.engine.already_knew", arg=arg))

        if cmd in {"/vergeet", "/verget"}:
            if not arg:
                return tr("marwanai.engine.slash_forget_usage")
            removed = forget_memory(arg)
            if removed:
                return tr("marwanai.engine.forgotten", removed=removed)
            return tr("marwanai.engine.nothing_to_forget")

        if cmd in {"/geheugen", "/memory"}:
            entries = load_user_memory()
            if not entries:
                return tr("marwanai.engine.memory_empty")
            listing = "\n".join(f"{i + 1}. {e}" for i, e in enumerate(entries))
            return tr("marwanai.engine.memory_listing", n=len(entries)) + listing

        if cmd in {"/modus", "/mode"}:
            from core.ai_lab import resolve_model_mode
            mode = resolve_model_mode(self.mode.get().split(" ·")[0])
            if not mode:
                return tr("marwanai.engine.no_mode")
            status = tr("marwanai.engine.mode_available") if mode.get("available") else tr("marwanai.engine.mode_not_installed")
            return tr("marwanai.engine.mode_status", label=self.mode.get(), model=mode["model"], status=status, context=mode.get("context_size"), temp=mode.get("temperature"))

        if cmd in {"/models", "/modellen"}:
            from core.ai_lab import ollama_models, available_model_modes
            installed = {m["name"] for m in ollama_models()}
            if not installed:
                return tr("marwanai.engine.no_ollama")
            from core.ai_lab import resolve_model_mode
            active_model = (resolve_model_mode(self.mode.get().split(" ·")[0]) or {}).get("model")
            lines = []
            for m in available_model_modes():
                mark = tr("marwanai.engine.active_mark") if m["model"] == active_model else ""
                lines.append(f"{'✓' if m['available'] else '✗'} {m['name']} — {m['model']}{mark}")
            return tr("marwanai.engine.modes_header") + "\n".join(lines)

        if cmd in {"/help", "/hulp", "/?"}:
            return tr("marwanai.engine.help_text")

        return None

    def _quick_followup(self, prompt: str):
        """Send a canned follow-up prompt without typing it manually."""
        if self.sending or not self.session:
            return
        msgs = self.session.get("messages", [])
        if not any(m.get("role") == "assistant" for m in msgs):
            self.connection.configure(text=tr("marwana_chat.no_answer_to_continue"), text_color=MUTED)
            return
        self.input.delete("1.0", "end")
        self.input.insert("1.0", prompt)
        self.send()

    # ─── Variants & Reactions ─────────────────────────────────────────────

    def _last_assistant_message(self):
        if not self.session:
            return None
        msgs = self.session.get("messages", [])
        return msgs[-1] if msgs and msgs[-1].get("role") == "assistant" else None
