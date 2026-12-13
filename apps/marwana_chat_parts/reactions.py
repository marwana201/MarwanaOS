"""ChatReactionsMixin — MarwanaChat-deelinterface.

Antwoordvarianten en reactie-emoji's.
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
    REACTION_EMOJIS,
    MAX_REACTIONS,
)


class ChatReactionsMixin:

    def _update_variant_nav(self):
        for child in self.variant_frame.winfo_children():
            child.destroy()
        last = self._last_assistant_message()
        variants = (last or {}).get("variants") or []
        if len(variants) < 2:
            return
        idx = int(last.get("active_variant", len(variants) - 1))
        t = self._theme_config
        ib = {"width": 26, "height": 22, "fg_color": "transparent",
              "hover_color": t["selected"], "text_color": t["muted"],
              "font": ("Segoe UI", 10)}
        prev_btn = ctk.CTkButton(self.variant_frame, text="‹", command=lambda: self._switch_variant(-1), **ib)
        prev_btn.pack(side="left", padx=1)
        if idx <= 0:
            prev_btn.configure(state="disabled")
        ctk.CTkLabel(self.variant_frame, text=f"{idx + 1}/{len(variants)}",
                     text_color=t["muted"], font=("Segoe UI", 9)).pack(side="left", padx=3)
        next_btn = ctk.CTkButton(self.variant_frame, text="›", command=lambda: self._switch_variant(1), **ib)
        next_btn.pack(side="left", padx=1)
        if idx >= len(variants) - 1:
            next_btn.configure(state="disabled")

    def _switch_variant(self, delta: int):
        last = self._last_assistant_message()
        if not last or self.sending:
            return
        variants = last.get("variants") or []
        if len(variants) < 2:
            return
        idx = int(last.get("active_variant", len(variants) - 1)) + delta
        idx = max(0, min(idx, len(variants) - 1))
        last["active_variant"] = idx
        last["content"] = variants[idx]
        self.session = save_session(self.session)
        self.open_session(self.session)
        self._update_reaction_bar()

    def _update_reaction_bar(self):
        for child in self.react_frame.winfo_children():
            child.destroy()
        last = self._last_assistant_message()
        if not last:
            return
        active = set(last.get("reactions", []))
        t = self._theme_config
        for emoji in REACTION_EMOJIS:
            is_on = emoji in active
            ctk.CTkButton(
                self.react_frame, text=emoji, width=30, height=22,
                fg_color=t["selected"] if is_on else "transparent",
                hover_color=t["selected"], font=("Segoe UI", 11),
                command=lambda e=emoji: self._toggle_reaction(e),
            ).pack(side="left", padx=1)

    def _toggle_reaction(self, emoji: str):
        last = self._last_assistant_message()
        if not last or self.sending:
            return
        reactions = list(last.get("reactions", []))
        if emoji in reactions:
            reactions.remove(emoji)
        else:
            if len(reactions) >= MAX_REACTIONS:
                reactions.pop(0)
            reactions.append(emoji)
        last["reactions"] = reactions
        self.session = save_session(self.session)
        self.open_session(self.session)
        self._update_reaction_bar()
