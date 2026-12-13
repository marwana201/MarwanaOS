"""ChatTranscriptMixin — MarwanaChat-deelinterface.

Zoeken in transcript, antwoord export/opslag als studie-/PDF-materiaal.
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



class ChatTranscriptMixin:

    def _on_search_key(self, _event=None):
        """Debounce sidebar search; sessions() reads disk, so don't run per keystroke."""
        if self._search_job:
            self.window.after_cancel(self._search_job)
        self._search_job = self.window.after(200, self.refresh_sessions)

    def _copy_last_answer(self):
        if not self.session:
            return
        msgs = self.session.get("messages", [])
        for m in reversed(msgs):
            if m.get("role") == "assistant":
                self.window.clipboard_clear()
                self.window.clipboard_append(m.get("content", ""))
                self.connection.configure(text=tr("marwana_chat.copied_last"), text_color=CYAN)
                return

    # ─── In-transcript search ─────────────────────────────────────────────

    def _toggle_transcript_search(self):
        if self.search_bar.winfo_ismapped():
            self.search_bar.pack_forget()
            self._clear_search_highlights()
            return
        self.search_bar.pack(fill="x", before=self.messages)
        self.search_entry.delete(0, "end")
        self.search_entry.focus_set()
        self._run_transcript_search()

    def _clear_search_highlights(self):
        raw = self.messages._textbox
        for tag in ("search_hit", "search_current"):
            try:
                raw.tag_remove(tag, "1.0", "end")
            except Exception:
                pass
        self._search_matches = []
        self._search_pos = -1
        self.search_count.configure(text="")

    def _run_transcript_search(self):
        raw = self.messages._textbox
        self._clear_search_highlights()
        query = self.search_entry.get().strip()
        if not query:
            return
        raw.tag_configure("search_hit", background="#35597B", foreground="#FFFFFF")
        raw.tag_configure("search_current", background="#C98F3D", foreground="#10141A")
        needle = query.casefold()
        pos = "1.0"
        while True:
            idx = raw.search(needle, pos, stopindex="end-1c", nocase=1)
            if not idx:
                break
            end = raw.index(f"{idx}+{len(query)}c")
            self._search_matches.append((idx, end))
            raw.tag_add("search_hit", idx, end)
            pos = end
        if not self._search_matches:
            self.search_count.configure(text=tr("marwana_chat.zero_found"))
            return
        self._search_pos = 0
        self._paint_search_hit()

    def _paint_search_hit(self):
        raw = self.messages._textbox
        try:
            raw.tag_remove("search_current", "1.0", "end")
        except Exception:
            pass
        if not (0 <= self._search_pos < len(self._search_matches)):
            return
        idx, end = self._search_matches[self._search_pos]
        try:
            raw.tag_add("search_current", idx, end)
            raw.see(idx)
        except Exception:
            self._search_matches = []
            self._search_pos = -1
            self.search_count.configure(text=tr("marwana_chat.retype_search"))
            return
        self.search_count.configure(
            text=f"{self._search_pos + 1}/{len(self._search_matches)}")

    def _search_step(self, delta: int):
        if not self._search_matches:
            self._run_transcript_search()
            return
        self._search_pos = (self._search_pos + delta) % len(self._search_matches)
        self._paint_search_hit()

    # ─── Save answer as study material / PDF ──────────────────────────────

    def _last_answer_record(self):
        if not self.session:
            return None
        msgs = self.session.get("messages", [])
        return msgs[-1] if msgs and msgs[-1].get("role") == "assistant" else None

    def _answer_to_document(self):
        """Turn the last assistant answer into a Math Studio-style document."""
        from core.math_studio import new_block
        from uuid import uuid4
        rec = self._last_answer_record()
        if not rec:
            return None
        title = (self.session.get("title") or tr("marwanai.transcript.answer_fallback"))[:80]
        doc = {"schema_version": 2, "id": uuid4().hex, "kind": "worksheet",
               "title": title,
               "subtitle": tr("marwanai.transcript.generated_by"), "level": tr("marwanai.transcript.level_default"),
               "curriculum": {}, "meta": {}, "blocks": []}
        paragraphs = [p.strip() for p in rec.get("content", "").split("\n\n") if p.strip()]
        for para in paragraphs[:60]:
            doc["blocks"].append(new_block("text", para))
        return doc if doc["blocks"] else None

    def _save_answer_as_material(self):
        doc = self._answer_to_document()
        if not doc:
            self.connection.configure(text=tr("marwana_chat.no_ai_to_save"), text_color="#D99A9A")
            return
        try:
            from core.math_studio import load_documents, save_documents
            docs = load_documents()
            docs.append(doc)
            save_documents(docs)
            self.connection.configure(
                text=tr("marwanai.transcript.saved_material", title=doc["title"]), text_color=CYAN)
        except Exception as e:
            self.connection.configure(text=tr("marwanai.transcript.save_failed", exc=e), text_color="#D99A9A")

    def _export_answer_pdf(self):
        doc = self._answer_to_document()
        if not doc:
            self.connection.configure(text=tr("marwana_chat.no_ai_to_export"), text_color="#D99A9A")
            return
        target = filedialog.asksaveasfilename(
            parent=self.window, title=tr("marwana_chat.export_pdf"),
            defaultextension=".pdf",
            initialfile=re.sub(r"[^\w\- ]+", "", doc["title"])[:60] + ".pdf",
            filetypes=[("PDF", "*.pdf")])
        if not target:
            return
        try:
            from core.math_studio import draw_document_pdf
            draw_document_pdf(doc, target)
            self.connection.configure(text=tr("marwana_chat.pdf_exported"), text_color=CYAN)
        except Exception as e:
            self.connection.configure(text=tr("marwanai.transcript.pdf_failed", exc=e), text_color="#D99A9A")
