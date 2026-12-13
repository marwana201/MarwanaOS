"""ChatMemoryMixin — MarwanaChat-deelinterface.

Automatische titels en contextcompactie.
Geëxtraheerd uit apps/marwana_chat.py (M6-2); methoden zijn
ongewijzigd verplaatst — alle state blijft op de MarwanaChat-
instantie (self.*).
"""

from __future__ import annotations

from __future__ import annotations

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

from ui.chat_display import (
    COMPACT_MIN_UNCOVERED,
    COMPACT_KEEP_RECENT,
    COMPACT_MAX_SOURCE_CHARS,
)


class ChatMemoryMixin:

    def _maybe_autotitle(self, first_user_message: str):
        """Name a still-untitled session after its first user message."""
        if not self.session:
            return
        title = (self.session.get("title") or "").strip()
        if title and title != tr("marwanai.engine.new_chat"):
            return
        user_msgs = [m for m in self.session.get("messages", []) if m.get("role") == "user"]
        if len(user_msgs) != 1:
            return
        snippet = " ".join(first_user_message.split())[:60].rstrip(" ,.;:")
        if not snippet:
            return
        if len(snippet) >= 60:
            snippet = snippet.rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"
        self.session["title"] = snippet[:1].upper() + snippet[1:]
        self.session = save_session(self.session)
        self.title.configure(text=self.session["title"])
        self.refresh_sessions()
        self._auto_title = self.session["title"]
        mode_label = self.mode.get()
        threading.Thread(target=self._generate_model_title, args=(mode_label,), daemon=True).start()

    def _wait_for_idle(self, timeout: float = 180.0):
        """Background AI work yields to an active generation so the user's next
        message is never queued behind a title or digest request."""
        deadline = time.time() + timeout
        while self.sending and time.time() < deadline:
            time.sleep(1.5)

    def _generate_model_title(self, mode_label: str):
        """Ask the active model for a concise title; falls back silently."""
        try:
            self._wait_for_idle()
            if self.sending or not self.session:
                return
            mode = resolve_model_mode(mode_label.split(" ·")[0])
            if not mode or not mode["available"] or not self.session:
                return
            session_id = self.session["id"]
            excerpt = "\n".join(
                f"{m.get('role')}: {m.get('content', '')[:400]}"
                for m in self.session.get("messages", [])[:4]
            )
            if not excerpt.strip():
                return
            from core.ai_lab import ollama_chat
            raw = ollama_chat(mode["model"], [],
                              "Geef een korte titel (maximaal 5 woorden, Nederlands, "
                              "geen aanhalingstekens, geen punt aan het eind) voor dit "
                              f"gesprek:\n{excerpt}", check_intent=False)
            title = " ".join(str(raw).split()).strip("\"'“”‘’ .")
            if not title or len(title) > 60:
                return
            def apply():
                # Only replace the heuristic title; never override a user rename
                # or a title that changed while the model was thinking.
                if (self.session and self.session.get("id") == session_id
                        and self.session.get("title") == getattr(self, "_auto_title", None)):
                    self.session["title"] = title[:1].upper() + title[1:]
                    self.session = save_session(self.session)
                    self.title.configure(text=self.session["title"])
                    self.refresh_sessions()
            self.window.after(0, apply)
        except Exception:
            pass

    def _maybe_compact(self):
        """Schedule a background digest of old middle turns when enough
        uncovered messages have accumulated."""
        if not self.session or self.sending:
            return
        msgs = self.session.get("messages", [])
        covered = int(self.session.get("digest_covered", 1) or 1)
        middle_end = len(msgs) - COMPACT_KEEP_RECENT
        if middle_end - covered < COMPACT_MIN_UNCOVERED:
            return
        mode = resolve_model_mode(self.mode.get().split(" ·")[0])
        if not mode or not mode["available"]:
            return
        session_id = self.session["id"]
        middle = msgs[covered:middle_end]
        middle_text = "\n\n".join(
            f"{m.get('role')}: {m.get('content', '')[:1200]}" for m in middle
        )[:COMPACT_MAX_SOURCE_CHARS]
        threading.Thread(
            target=self._compact_worker,
            args=(session_id, mode["model"], covered, middle_end,
                  self.session.get("digest") or "", middle_text),
            daemon=True,
        ).start()

    def _compact_worker(self, session_id, model, covered, middle_end,
                        prior_digest, middle_text):
        """Summarize compacted turns into the session digest (background)."""
        try:
            self._wait_for_idle()
            if self.sending:
                return
            from core.ai_lab import ollama_chat, remember_fact
            prompt = (
                "Vat dit deel van een gesprek samen in maximaal 120 woorden "
                "(Nederlands). Behoud feiten, namen, getallen, bestands- en "
                "code-beslissingen en open vragen. Wees bondig.\n\n"
                "Als de gebruiker in dit deel iets blijvends over zichzelf of "
                "voorkeuren deelt (studie, doelen, technische voorkeuren), "
                "zet die feiten onder een aparte regel 'FEITEN:' als "
                "streepjeslijst (max 5, elk max 15 woorden). Als er geen "
                "blijvende feiten zijn, zet 'GEEN' op die regel.\n\n"
            )
            if prior_digest:
                prompt += f"Eerdere samenvatting:\n{prior_digest}\n\n"
            prompt += f"Gesprek:\n{middle_text}"
            raw_digest = ollama_chat(model, [], prompt, check_intent=False)
            digest_part, sep, facts_part = raw_digest.partition("FEITEN:")
            digest = " ".join(digest_part.split())[:1500]
            if not digest:
                return
            # Persist durable user facts discovered while compacting so the
            # cross-session memory learns passively from long conversations.
            if sep:
                for line in facts_part.splitlines():
                    fact = line.strip().lstrip("-*•").strip()
                    if fact and fact.upper() != "GEEN":
                        try:
                            remember_fact(fact[:200])
                        except Exception:
                            pass

            def apply():
                sess = get_session(session_id)
                if not sess:
                    return
                # The covered prefix must be unchanged or the digest would
                # describe a different slice of the conversation.
                if int(sess.get("digest_covered", 1) or 1) != covered:
                    return
                sess["digest"] = digest
                sess["digest_covered"] = middle_end
                save_session(sess)
                if self.session and self.session.get("id") == session_id:
                    self.session = sess
                    self.refresh_sessions()
            self.window.after(0, apply)
        except Exception:
            pass
