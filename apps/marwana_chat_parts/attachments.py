"""ChatAttachmentsMixin — MarwanaChat-deelinterface.

Bestands- en afbeeldingsbijlagen + retrieval-context.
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

from ui.chat_display import (
    SUPPORTED_FILE_TYPES,
    IMAGE_EXTENSIONS,
    MAX_TOTAL_ATTACHMENT_CHARS,
    RETRIEVAL_STOPWORDS,
    RETRIEVAL_MAX_CHARS,
    _read_text_file,
)


class ChatAttachmentsMixin:

    def _clear_attachments(self):
        self._attached_files.clear()
        self._pending_attachments = []
        self._update_attachment_bar()

    # ─── File Attachments ─────────────────────────────────────────────────

    def _attach_file(self):
        filetypes = [(tr("mc.ft_images"), "*.png *.jpg *.jpeg *.webp"),
                     (tr("mc.ft_supported"), " ".join(f"*{ext}" for ext in SUPPORTED_FILE_TYPES)),
                     (tr("mc.ft_all"), "*.*")]
        paths = filedialog.askopenfilenames(parent=self.window, title=tr("marwana_chat.add_files"),
                                             filetypes=filetypes)
        if not paths:
            return
        for p in paths:
            fp = Path(p)
            if fp not in self._attached_files:
                self._attached_files.append(fp)
        self._update_attachment_bar()

    def _update_attachment_bar(self):
        for lbl in getattr(self, "_attachment_labels", []):
            lbl.destroy()
        self._attachment_labels = []

        bar = getattr(self, "attachment_bar", None)
        if bar is None:
            return
        if not self._attached_files:
            bar.pack_forget()
            return

        self.attachment_bar.pack(fill="x", padx=16, pady=(4, 0))
        from core.ai_vision import VISION_EXTENSIONS
        for fp in self._attached_files:
            ext = fp.suffix.lower()
            icon = "📄"
            if ext in {".py"}: icon = "🐍"
            elif ext in {".js", ".ts"}: icon = "📜"
            elif ext in {".json"}: icon = "🗃"
            elif ext in {".md"}: icon = "📝"
            elif ext in IMAGE_EXTENSIONS: icon = "🖼"

            frame = ctk.CTkFrame(self.attachment_bar, fg_color="#15212E", corner_radius=6)
            frame.pack(side="left", padx=3, pady=4)
            if ext in VISION_EXTENSIONS:
                photo = self._attachment_photo(fp)
                if photo is not None:
                    ctk.CTkLabel(frame, image=photo, text="").pack(
                        side="left", padx=(6, 1))
            ctk.CTkLabel(frame, text=f"{icon} {fp.name}", text_color=TEXT,
                          font=("Segoe UI", 10)).pack(side="left", padx=6)
            ctk.CTkButton(frame, text="✕", width=20, height=20, fg_color="transparent",
                           hover_color="#69363E", text_color="#D99A9A",
                           command=lambda f=fp: self._remove_attachment(f),
                           font=("Segoe UI", 10)).pack(side="right", padx=2)

    def _remove_attachment(self, fp: Path):
        if fp in self._attached_files:
            self._attached_files.remove(fp)
            cache = getattr(self, "_attachment_photos", None)
            if cache is not None:
                cache.pop(fp, None)
        self._update_attachment_bar()

    def _attachment_photo(self, fp: Path):
        """Cached 28px thumbnail for an image attachment (CTkImage)."""
        cache = getattr(self, "_attachment_photos", None)
        if cache is None:
            cache = self._attachment_photos = {}
        if fp in cache:
            return cache[fp]
        try:
            from PIL import Image
            img = Image.open(fp)
            img.thumbnail((28, 28))
            photo = ctk.CTkImage(light_image=img, dark_image=img, size=(28, 28))
            cache[fp] = photo
            return photo
        except Exception:
            return None

    def _build_attachment_context(self) -> str:
        """Build text context from attached files to prepend to user message."""
        if not self._attached_files:
            return ""
        parts = []
        total = 0
        for fp in self._attached_files:
            ext = fp.suffix.lower()
            if ext in SUPPORTED_FILE_TYPES:
                content = _read_text_file(fp) or ""
                remaining = MAX_TOTAL_ATTACHMENT_CHARS - total
                if remaining <= 0:
                    parts.append(f"[Bijlage overgeslagen (limiet bereikt): {fp.name}]")
                    continue
                if len(content) > remaining:
                    content = content[:remaining] + "\n…[afgekapt: bijlage-limiet bereikt]"
                total += len(content)
                parts.append(f"[Bijlage: {fp.name}]\n```{ext.lstrip('.')}\n{content}\n```")
            elif ext in IMAGE_EXTENSIONS:
                from core.ai_vision import VISION_EXTENSIONS
                if ext in VISION_EXTENSIONS:
                    # Vision-capable images travel in the Ollama payload,
                    # not as text — no note needed in the message body.
                    continue
                parts.append(f"[Afbeelding bijgevoegd: {fp.name} — dit format wordt niet door de vision-pipeline ondersteund]")
            else:
                parts.append(f"[Bijlage: {fp.name} — bestandstype niet ondersteund voor verwerking]")
        return ("\n\n".join(parts) + "\n\n") if parts else ""

    def _retrieval_context(self, message: str) -> str:
        """Surface relevant snippets from the user's own question bank and
        lesson library, so answers can build on course material."""
        words = {w for w in re.findall(r"[a-zà-ÿ]{4,}", message.casefold())} \
            - RETRIEVAL_STOPWORDS
        if len(words) < 2:
            return ""
        hits = []  # (score, label, snippet)

        try:
            from core.math_studio import load_question_bank
            from core.math_content import model as _mc
            for item in load_question_bank() or []:
                if not isinstance(item, dict):
                    continue
                hay = " ".join([_mc.block_prompt_text(item),
                               _mc.block_answer_text(item),
                               str(item.get("topic", "")),
                               str(item.get("level", ""))]).casefold()
                score = len(words & set(re.findall(r"[a-zà-ÿ]{4,}", hay)))
                if score >= 2:
                    topic = item.get("topic") or item.get("level") or ""
                    label = "Vragenbank" + (f" · {topic}" if topic else "")
                    snippet = _mc.block_prompt_text(item)
                    answer = _mc.block_answer_text(item).strip()
                    if answer:
                        snippet += f" → {answer[:120]}"
                    hits.append((score, label, snippet[:220]))
        except Exception:
            pass

        try:
            from core.data_store import read_json
            for rec in read_json("library.json", []) or []:
                if not isinstance(rec, dict):
                    continue
                hay = " ".join(str(rec.get(k, "")) for k in
                               ("name", "category", "notes")).casefold()
                score = len(words & set(re.findall(r"[a-zà-ÿ]{4,}", hay)))
                if score >= 2:
                    hits.append((score, f"Lesmateriaal · {rec.get('name', '')}",
                                 str(rec.get("notes", ""))[:220]))
        except Exception:
            pass

        if not hits:
            return ""
        hits.sort(key=lambda h: -h[0])
        parts, used = [], 0
        for _score, label, snippet in hits[:3]:
            if not snippet.strip():
                continue
            chunk = f"- [{label}] {snippet.strip()}"
            if used + len(chunk) > RETRIEVAL_MAX_CHARS:
                break
            parts.append(chunk)
            used += len(chunk)
        if not parts:
            return ""
        return "[Relevant uit je eigen materiaal]\n" + "\n".join(parts) + "\n\n"
