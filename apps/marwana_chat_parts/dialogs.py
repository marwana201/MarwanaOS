"""ChatDialogsMixin — MarwanaChat-deelinterface.

Emoji-picker en wiskunde-invoerdialoog (WYSIWYG).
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
    EMOJI_CATEGORIES,
)


class ChatDialogsMixin:

    # ─── Emoji Picker ─────────────────────────────────────────────────────

    def _open_emoji_picker(self):
        picker = ctk.CTkToplevel(self.window)
        picker.title(tr("marwanai.chat.emoji_picker"))
        picker.geometry("420x460")
        picker.configure(fg_color=self._theme_config["sidebar"])
        picker.attributes("-topmost", True)
        picker.transient(self.window)
        self._track_popup(picker)
        from ui.motion import animate_popup; animate_popup(picker)

        t = self._theme_config

        # Search
        search_frame = ctk.CTkFrame(picker, fg_color="transparent")
        search_frame.pack(fill="x", padx=10, pady=(10, 4))
        emoji_search = ctk.CTkEntry(search_frame, placeholder_text=tr("marwana_chat.search_emoji"), height=30)
        emoji_search.pack(fill="x")

        # Recent & favorites
        config = load_config().get("chat", {})
        recent = config.get("recent_emoji", [])
        favorites = config.get("favorite_emoji", [])

        content = ctk.CTkScrollableFrame(picker, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=6, pady=6)

        def insert_emoji(emoji_char):
            if self.sending:
                self.connection.configure(text=tr("marwanai.chat.wait_generation"), text_color=MUTED)
                return
            self.input.insert("end", emoji_char)
            # Update recent
            cfg = load_config()
            cfg.setdefault("chat", {})
            rec = cfg["chat"].get("recent_emoji", [])
            if emoji_char in rec:
                rec.remove(emoji_char)
            rec.insert(0, emoji_char)
            cfg["chat"]["recent_emoji"] = rec[:30]
            save_config(cfg)
            picker.destroy()

        def emoji_keywords(emoji_char, category=""):
            names = []
            for ch in emoji_char:
                if unicodedata.combining(ch) or ch in {"\ufe0f", "\u200d"}:
                    continue
                try:
                    names.append(unicodedata.name(ch))
                except ValueError:
                    pass
            return (" ".join(names) + " " + category).casefold()

        def render_grid(parent, emojis, label=None):
            if not emojis:
                return
            if label:
                ctk.CTkLabel(parent, text=label, text_color=t["muted"],
                              font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=4, pady=(4, 2))
            row = ctk.CTkFrame(parent, fg_color="transparent")
            row.pack(fill="x", padx=2)
            for col, emoji in enumerate(emojis):
                btn = ctk.CTkButton(row, text=emoji, width=36, height=36, fg_color="transparent",
                                     hover_color=t["selected"], font=("Segoe UI Emoji", 18),
                                     command=lambda e=emoji: insert_emoji(e))
                btn.grid(row=col // 10, column=col % 10, padx=1, pady=1)

        def render_all(query=""):
            for child in content.winfo_children():
                child.destroy()
            needle = query.strip().casefold()
            recent = config.get("recent_emoji", [])
            favorites = config.get("favorite_emoji", [])

            def matches(emoji, category=""):
                return not needle or needle in emoji or needle in emoji_keywords(emoji, category)

            if not needle:
                if recent:
                    render_grid(content, recent[:20], "Recent")
                if favorites:
                    render_grid(content, favorites[:20], "Favorieten")
                for category, emojis in EMOJI_CATEGORIES.items():
                    render_grid(content, emojis, category)
            else:
                hits = []
                seen = set()
                for category, emojis in EMOJI_CATEGORIES.items():
                    for emoji in emojis:
                        if matches(emoji, category) and emoji not in seen:
                            seen.add(emoji)
                            hits.append(emoji)
                for emoji in list(recent) + list(favorites):
                    if matches(emoji) and emoji not in seen:
                        seen.add(emoji)
                        hits.insert(0, emoji)
                if hits:
                    render_grid(content, hits[:200], f"Resultaten ({min(len(hits), 200)})")
                else:
                    ctk.CTkLabel(content, text=tr("marwana_chat.no_emoji_found"), text_color=t["muted"],
                                  font=("Segoe UI", 11)).pack(pady=20)

        render_all()
        emoji_search.bind("<KeyRelease>", lambda _e: render_all(emoji_search.get()))

    # ─── Math Input (M6-6: MathLive-browser + fallback-dialoog) ─────────

    def _math_input_selection(self):
        """Selectie in de invoer → (latex, replace_range) of (None, None)."""
        try:
            tb = getattr(self.input, "textbox", self.input)
            if not tb.selection_get():
                return None, None
            sel = tb.selection_get()
            first, last = tb.index("sel.first"), tb.index("sel.last")
        except Exception:
            return None, None
        try:
            from apps.math_input_server import (
                extract_math_selection)
            latex = extract_math_selection(sel)
        except Exception:
            latex = None
        if not latex:
            return None, None
        return latex, (first, last)

    def _open_math_input(self):
        """Open de visuele MathLive-editor in de browser.

        M6-6: vendored MathLive 0.111.4 via een tijdelijke
        in-process HTTP-server (whiteboard-fallbackpatroon). De
        dialoog is niet-blokkerend: elke 'Invoegen'-POST wordt via
        een UI-thread-poller op de cursorpositie ingevoegd.
        Faalt de browser/server → debewese palet-dialoog als
        fallback."""
        try:
            from apps.math_input_server import (
                MathInputRegistry, build_math_snippet)
        except Exception:
            self._open_math_input_fallback()
            return
        if not hasattr(self, "_math_registry"):
            self._math_registry = MathInputRegistry()
        latex, replace = self._math_input_selection()
        try:
            srv = self._math_registry.open(
                initial_latex=latex or "", replace_range=replace)
        except Exception:
            srv = None
        if srv is None:
            self._open_math_input_fallback()
            return
        try:
            import webbrowser
            webbrowser.open(srv.url)
        except Exception:
            try:
                srv.close()
            except Exception:
                pass
            self._math_registry.sweep()
            self._open_math_input_fallback()
            return
        # poller: 결과 삽입 UI-thread에서 (M6-4-patroon)
        self._arm_math_poll()

    def _arm_math_poll(self):
        """Eén poller per chat — voorkom dubbele na herhaald fx-klikken."""
        if getattr(self, "_math_poll_armed", False):
            return
        try:
            self._math_poll_armed = True
            self.window.after(150, self._math_poll)
        except Exception:
            self._math_poll_armed = False

    def _open_math_editor_latex(self, latex: str):
        """M6-6 Fase 3: heropen een bestaande assistant-formule in
        MathLive. Resultaat gaat naar de composer (hergebruik);
        het historische bericht wordt NIET gewijzigd."""
        try:
            from apps.math_input_server import MathInputRegistry
        except Exception:
            return
        if not hasattr(self, "_math_registry"):
            self._math_registry = MathInputRegistry()
        try:
            srv = self._math_registry.open(initial_latex=latex or "")
        except Exception:
            srv = None
        if srv is None:
            return
        try:
            import webbrowser
            webbrowser.open(srv.url)
        except Exception:
            try:
                srv.close()
            except Exception:
                pass
            return
        self._arm_math_poll()

    def _math_poll(self):
        """Drain open editor-sessies; inserteer resultaten op cursor."""
        try:
            reg = getattr(self, "_math_registry", None)
            if reg is not None:
                reg.sweep()
                for srv, res in reg.poll_all():
                    self._insert_math_result(srv, res)
        except Exception:
            pass
        try:
            if getattr(self, "window", None) is not None:
                self.window.after(150, self._math_poll)
        except Exception:
            pass

    # ─── M6-6 Fase 4: async formule-rendering (core.math_render) ──────

    def _arm_render_poll(self):
        """Arm de render-poller eenmalig; chat_formatting roept dit
        aan zodra een async render is aangevraagd."""
        if getattr(self, "_render_poll_armed", False):
            return
        try:
            self._render_poll_armed = True
            self.window.after(200, self._render_poll)
        except Exception:
            self._render_poll_armed = False

    def _render_poll(self):
        """Drain voltooide renders en vervang placeholders op de
        UI-thread. Renderfouten laten de leesbare placeholder staan."""
        try:
            from core import math_render
            from ui import chat_formatting as _cf
            for req_id, path in math_render.drain_results():
                widgets = math_render._PENDING_LABELS.pop(req_id, [])
                for w in widgets:
                    try:
                        if getattr(w, "winfo_exists", lambda: False)() \
                                and path:
                            _cf.apply_math_image(w, path)
                    except Exception:
                        pass
            if math_render.pending_count() > 0:
                self.window.after(200, self._render_poll)
            else:
                self._render_poll_armed = False
        except Exception:
            try:
                self._render_poll_armed = False
            except Exception:
                pass

    def _insert_math_result(self, srv, res):
        from apps.math_input_server import (
            build_math_snippet)
        if self.sending:
            # invoegen tijdens generatie: onderin de invoer, niet
            # de cursor — consistente, veilige plek
            idx = "end"
        else:
            idx = "insert"
        snippet = build_math_snippet(res.get("latex", ""),
                                     bool(res.get("display")))
        # vervang-selectie bij bewerken van bestaande formule
        rr = getattr(srv, "replace_range", None)
        try:
            if rr:
                first, last = rr
                tb = getattr(self.input, "textbox", self.input)
                # indices kunnen verschoven zijn; alleen vervangen
                # als de range nog math-achtig is
                cur = tb.get(first, last)
                if cur.strip().startswith(("$", "\\(" , "\\[")):
                    tb.delete(first, last)
                    tb.insert(first, snippet + " ")
                    srv.replace_range = None
                    self._schedule_input_autogrow()
                    return
        except Exception:
            pass
        try:
            self.input.insert(idx, snippet + " ")
            try:
                self.input.see("end")
            except Exception:
                pass
        except Exception:
            return
        self._schedule_input_autogrow()

    # ─── Math Input Fallback (oorspronkelijke palet-dialoog) ────────────

    def _open_math_input_fallback(self):
        """WYSIWYG math editor: type LaTeX, see it rendered live, insert
        $...$ or $$...$$ into the chat input."""
        from ui.chat_formatting import latex_to_readable

        editor = ctk.CTkToplevel(self.window)
        editor.title("Wiskunde-editor (WYSIWYG)")
        editor.geometry("640x520")
        editor.configure(fg_color=self._theme_config["sidebar"])
        editor.attributes("-topmost", True)
        from ui.motion import animate_popup; animate_popup(editor)
        editor.transient(self.window)
        self._track_popup(editor)

        t = self._theme_config

        # ── Symbol palette (inserts LaTeX source at the cursor) ──
        symbols = {
            "Breuken & Wortels": [
                ("Breuk", r"\frac{a}{b}"), ("Wortel", r"\sqrt{x}"), ("n-de wortel", r"\sqrt[n]{x}"),
            ],
            "Machten & Indices": [
                ("Macht", "x^{2}"), ("Index", "x_{i}"), ("x²", "x^2"), ("x³", "x^3"), ("xⁿ", "x^n"),
            ],
            "Integralen": [
                ("Integraal", r"\int"), ("Bepaald", r"\int_{a}^{b}"), ("Dubbel", r"\iint"),
            ],
            "Operatoren": [
                ("±", r"\pm"), ("×", r"\times"), ("÷", r"\div"), ("·", r"\cdot"),
                ("≤", r"\leq"), ("≥", r"\geq"), ("≠", r"\neq"), ("≈", r"\approx"),
                ("∞", r"\infty"), ("∂", r"\partial"), ("∇", r"\nabla"),
            ],
            "Grieks": [
                ("α", r"\alpha"), ("β", r"\beta"), ("γ", r"\gamma"), ("δ", r"\delta"),
                ("θ", r"\theta"), ("λ", r"\lambda"), ("π", r"\pi"), ("σ", r"\sigma"),
                ("φ", r"\phi"), ("ω", r"\omega"), ("Δ", r"\Delta"), ("Σ", r"\Sigma"),
            ],
            "Structuur": [
                ("Sommatie", r"\sum_{i=1}^{n}"), ("Product", r"\prod_{i=1}^{n}"),
                ("Limiet", r"\lim_{x \to 0}"), ("Stelsel", r"\begin{cases} x & x\ge0 \\ -x & x<0 \end{cases}"),
                ("Matrix", r"\begin{pmatrix} a & b \\ c & d \end{pmatrix}"),
            ],
        }

        palette = ctk.CTkScrollableFrame(editor, fg_color="transparent", height=110)
        palette.pack(fill="x", padx=10, pady=(10, 4))

        source_box = ctk.CTkTextbox(
            editor, height=110, font=("Cascadia Mono", 12),
            fg_color=t["input_bg"], text_color=t["text"], wrap="none",
        )
        source_box.pack(fill="x", padx=10, pady=4)

        preview = tk.Text(
            editor, height=10, wrap="word", bd=0,
            bg=t["chat_bg"], fg=t["text"], font=("Cambria Math", 14),
            insertbackground=t["text"], relief="flat",
        )
        preview.pack(fill="both", expand=True, padx=10, pady=4)
        preview.configure(state="disabled")

        def refresh_preview(_event=None):
            src = source_box.get("1.0", "end-1c").strip()
            preview.configure(state="normal")
            preview.delete("1.0", "end")
            if src:
                try:
                    rendered = latex_to_readable(src, is_display=True)
                except Exception:
                    rendered = src
                preview.insert("end", rendered if rendered else tr("marwanai.chat.empty_paren"))
            else:
                preview.insert("end", tr("marwanai.chat.latex_placeholder"), "dim")
            preview.tag_configure("dim", foreground=t["muted"], font=("Segoe UI", 11, "italic"))
            preview.configure(state="disabled")

        source_box.bind("<KeyRelease>", refresh_preview)

        def insert_tex(tex):
            if self.sending:
                self.connection.configure(text=tr("marwanai.chat.wait_generation"), text_color=MUTED)
                return
            source_box.insert("insert", tex)
            refresh_preview()
            source_box.focus_set()

        for category, items in symbols.items():
            ctk.CTkLabel(palette, text=category, text_color=t["muted"],
                          font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=4, pady=(4, 1))
            row = ctk.CTkFrame(palette, fg_color="transparent")
            row.pack(fill="x", padx=2, pady=1)
            for label, tex in items:
                ctk.CTkButton(row, text=label, width=64, height=24,
                              fg_color=t.get("input_bg", PANEL),
                              hover_color=t.get("selected", PANEL_ACTIVE),
                              text_color=t.get("text", TEXT),
                              font=("Segoe UI", 9),
                              command=lambda x=tex: insert_tex(x)).pack(side="left", padx=2)

        def use_expression(delimiter):
            src = source_box.get("1.0", "end-1c").strip()
            if not src:
                return
            snippet = f"${src}$" if delimiter == "inline" \
                else f"$${src}$$"
            self.input.insert("insert", snippet + " ")
            self._schedule_input_autogrow()
            editor.destroy()

        btn_row = ctk.CTkFrame(editor, fg_color="transparent")
        btn_row.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkButton(btn_row, text=tr("marwana_chat.inline_math"), width=110, height=30,
                      command=lambda: use_expression("inline")).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btn_row, text=tr("marwana_chat.display_math"), width=140, height=30,
                      command=lambda: use_expression("display")).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btn_row, text=tr("marwana_chat.clear"), width=80, height=30, fg_color="transparent",
                      hover_color=t["selected"], text_color=t["muted"],
                      command=editor.destroy).pack(side="right")

        refresh_preview()
        source_box.focus_set()
