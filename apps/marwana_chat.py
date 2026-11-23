"""MARWANA CHAT — Professional, feature-rich local conversation interface for MarwanaOS.

Fase 6 rewrite: chat management, math rendering, syntax highlighting, emoji,
file attachments, settings panel, keyboard shortcuts, and full personalization.
"""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from queue import Empty, Queue
from tkinter import filedialog, messagebox, simpledialog
import tkinter as tk
import customtkinter as ctk

from core.ai_lab import (available_model_modes, latest_chat_diagnostics, ollama_chat_stream,
                         ollama_status, resolve_model_mode, unload_ollama_model)
from core.chat_sessions import (archive_session, date_category,
                                delete_session, delete_sessions, duplicate_session,
                                export_session, export_session_advanced, get_session,
                                import_session, new_session, pin_session, save_session,
                                session_preview, sessions)
from core.config import load_config, save_config
from core.window_manager import register_window
from ui.chat_formatting import configure_tags, insert_markdown, render_transcript
from ui.design import NAVY, PANEL, PANEL_ACTIVE, CYAN, TEXT, MUTED, primary

# ─── Theme Definitions ───────────────────────────────────────────────────────

THEMES = {
    "scientific_dark": {
        "label": "Scientific Dark",
        "bg": "#070E17", "sidebar": "#0B121B", "header": "#0D1621", "chat_bg": "#07101B",
        "input_bg": PANEL, "accent": CYAN, "text": TEXT, "muted": MUTED,
        "user_msg_bg": "#0E1A27", "ai_msg_bg": "#0A1420", "selected": PANEL_ACTIVE,
    },
    "midnight": {
        "label": "Midnight",
        "bg": "#0A0A14", "sidebar": "#0E0E1C", "header": "#12122A", "chat_bg": "#08081A",
        "input_bg": "#161630", "accent": "#7B8CFF", "text": "#E6E6F0", "muted": "#7A7A9E",
        "user_msg_bg": "#111128", "ai_msg_bg": "#0C0C1E", "selected": "#1E1E3C",
    },
    "graphite": {
        "label": "Graphite",
        "bg": "#1A1A1A", "sidebar": "#212121", "header": "#262626", "chat_bg": "#181818",
        "input_bg": "#2A2A2A", "accent": "#8ECAE6", "text": "#E8E8E8", "muted": "#888888",
        "user_msg_bg": "#222222", "ai_msg_bg": "#1E1E1E", "selected": "#333333",
    },
    "high_contrast": {
        "label": "Hoog Contrast",
        "bg": "#000000", "sidebar": "#0A0A0A", "header": "#111111", "chat_bg": "#000000",
        "input_bg": "#1A1A1A", "accent": "#00FF88", "text": "#FFFFFF", "muted": "#AAAAAA",
        "user_msg_bg": "#0D0D0D", "ai_msg_bg": "#050505", "selected": "#1A1A1A",
    },
}

# ─── Common Emoji Categories ────────────────────────────────────────────────

EMOJI_CATEGORIES = {
    "Smileys": ["😀", "😂", "🤣", "😊", "😇", "🙂", "😉", "😍", "🤩", "😎", "🤔", "🤗", "😏", "😢", "😭", "😤", "🤯", "🥳", "😴", "🤮"],
    "Gebaren": ["👍", "👎", "👏", "🙌", "🤝", "✌️", "🤞", "👋", "🖐️", "✊", "💪", "🙏", "👆", "👇", "👈", "👉", "🫡", "🫶", "🤙", "✍️"],
    "Harten": ["❤️", "🧡", "💛", "💚", "💙", "💜", "🖤", "🤍", "💕", "💖", "💗", "💘", "💝", "❣️", "💔", "💟", "♥️", "🫀", "💞", "💓"],
    "Objecten": ["💻", "📱", "⌨️", "🖥️", "🖨️", "📂", "📁", "📊", "📈", "📉", "✏️", "📝", "📎", "🔗", "🔧", "⚙️", "🔬", "📐", "📏", "🧮"],
    "Wiskunde": ["➕", "➖", "✖️", "➗", "♾️", "📐", "📏", "🧮", "🔢", "🆚", "💯", "🔣", "⬆️", "⬇️", "⬅️", "➡️", "↗️", "↘️", "↙️", "↖️"],
    "Natuur": ["🌍", "🌙", "⭐", "🌟", "✨", "⚡", "🔥", "💧", "🌊", "🌈", "☀️", "🌤️", "⛈️", "❄️", "🍀", "🌸", "🌺", "🌻", "🌳", "🌲"],
    "Eten": ["☕", "🍕", "🍔", "🌮", "🍿", "🎂", "🍰", "🧁", "🍩", "🍫", "🍎", "🍊", "🍇", "🍓", "🥤", "🧃", "🍽️", "🥗", "🥐", "🧀"],
    "Activiteit": ["🎮", "🎯", "🏆", "🥇", "🎵", "🎶", "🎬", "📚", "🎨", "✈️", "🚀", "🏠", "🎓", "💡", "🔋", "📡", "🛡️", "⏰", "📅", "🗓️"],
}


# ─── Shortcuts Definition ────────────────────────────────────────────────────

DEFAULT_SHORTCUTS = {
    "new_chat": "<Control-n>",
    "search": "<Control-f>",
    "export": "<Control-Shift-S>",
    "clear_input": "<Control-BackSpace>",
    "stop": "<Escape>",
    "send": "<Control-Return>",
    "copy_answer": "<Control-Shift-C>",
    "settings": "<Control-comma>",
    "shortcuts_help": "<Control-slash>",
}


# ─── File Attachment Support ─────────────────────────────────────────────────

SUPPORTED_FILE_TYPES = {
    ".txt": "Tekstbestand",
    ".md": "Markdown",
    ".py": "Python",
    ".js": "JavaScript",
    ".ts": "TypeScript",
    ".json": "JSON",
    ".csv": "CSV",
    ".xml": "XML",
    ".html": "HTML",
    ".css": "CSS",
    ".sql": "SQL",
    ".sh": "Shell",
    ".ps1": "PowerShell",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".ini": "INI",
    ".log": "Log",
    ".cfg": "Config",
}

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg"}
MAX_FILE_SIZE = 512 * 1024  # 512 KB text read limit


def _read_text_file(path: Path) -> str | None:
    """Safely read text content from a supported file."""
    try:
        if path.stat().st_size > MAX_FILE_SIZE:
            return f"[Bestand te groot: {path.stat().st_size:,} bytes — maximaal {MAX_FILE_SIZE:,} bytes]"
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return f"[Kan bestand niet lezen: {e}]"


# ═══════════════════════════════════════════════════════════════════════════════
# MARWANA CHAT — Main Class
# ═══════════════════════════════════════════════════════════════════════════════

class MarwanaChat:
    def __init__(self, app):
        self.app = app
        self.window = ctk.CTkToplevel(app)
        self.window.title("MarwanaOS // MARWANA CHAT")
        self.window.geometry("1200x780")
        self.window.minsize(860, 560)
        self.window.configure(fg_color=NAVY)
        register_window(self.window, "MARWANA CHAT")

        # State
        self.session = None
        self.sending = False
        self.cancel_event = None
        self.stream_queue = None
        self._poll_job = None
        self._answer = ""
        self._diagnostics = {}
        self._active_model = None
        self._attached_files: list[Path] = []
        self._multi_select_mode = False
        self._selected_session_ids: set[str] = set()
        self._show_archived = False
        self._sort_mode = "updated"  # updated, name, created
        self._theme_config = self._load_theme_config()

        # Build and initialize
        self._build()
        self._bind_shortcuts()
        self.refresh_runtime()
        self.create_session()

        self.window.protocol("WM_DELETE_WINDOW", self.close)

    # ─── Theme & Config ───────────────────────────────────────────────────

    def _load_theme_config(self) -> dict:
        cfg = load_config().get("chat", {})
        theme_name = cfg.get("theme", "scientific_dark")
        theme = THEMES.get(theme_name, THEMES["scientific_dark"])
        return {
            "font_family": cfg.get("font_family", "Segoe UI"),
            "font_size": cfg.get("font_size", 13),
            "code_font_size": cfg.get("code_font_size", 11),
            "show_timestamps": cfg.get("show_timestamps", True),
            "code_line_numbers": cfg.get("code_line_numbers", True),
            "compact_messages": cfg.get("compact_messages", False),
            "auto_scroll": cfg.get("auto_scroll", True),
            "confirm_delete": cfg.get("confirm_delete", True),
            "enter_sends": cfg.get("enter_sends", False),
            "math_rendering": cfg.get("math_rendering", True),
            "emoji_display": cfg.get("emoji_display", True),
            "show_diagnostics": cfg.get("show_diagnostics", True),
            **theme,
        }

    def _save_chat_config(self, **updates):
        config = load_config()
        config.setdefault("chat", {})
        config["chat"].update(updates)
        save_config(config)
        self._theme_config = self._load_theme_config()

    # ─── UI Build ─────────────────────────────────────────────────────────

    def _build(self):
        t = self._theme_config
        body = ctk.CTkFrame(self.window, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=0, pady=0)

        # ── Left Sidebar ──
        self.sidebar = ctk.CTkFrame(body, width=260, fg_color=t["sidebar"], corner_radius=0)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        # Sidebar top row
        sidebar_top = ctk.CTkFrame(self.sidebar, fg_color="transparent", height=52)
        sidebar_top.pack(fill="x", padx=10, pady=(12, 4))
        primary(sidebar_top, "+ Nieuw gesprek", self.create_session, height=36).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ctk.CTkButton(sidebar_top, text="⚙", width=36, height=36, fg_color="transparent",
                       hover_color=t["selected"], command=self._open_settings,
                       font=("Segoe UI", 16)).pack(side="right")

        # Search bar
        search_row = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        search_row.pack(fill="x", padx=10, pady=(2, 4))
        self.search = ctk.CTkEntry(search_row, placeholder_text="🔍 Zoeken...", height=32,
                                    fg_color=t["input_bg"], border_width=0)
        self.search.pack(side="left", fill="x", expand=True)
        self.search.bind("<KeyRelease>", lambda _e: self.refresh_sessions())

        # Sort/filter row
        filter_row = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        filter_row.pack(fill="x", padx=10, pady=(0, 4))
        self.sort_menu = ctk.CTkOptionMenu(filter_row, values=["Laatst bijgewerkt", "Naam A-Z", "Aangemaakt"],
                                            width=145, height=26, command=self._sort_changed,
                                            fg_color=t["input_bg"])
        self.sort_menu.pack(side="left")
        self.archive_btn = ctk.CTkButton(filter_row, text="📦", width=30, height=26,
                                          fg_color="transparent", hover_color=t["selected"],
                                          command=self._toggle_archived, font=("Segoe UI", 12))
        self.archive_btn.pack(side="right", padx=2)

        # Session list
        self.session_list = ctk.CTkScrollableFrame(self.sidebar, fg_color="transparent")
        self.session_list.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        # Sidebar bottom
        bottom_bar = ctk.CTkFrame(self.sidebar, fg_color="transparent", height=38)
        bottom_bar.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkLabel(bottom_bar, text="Lokaal opgeslagen · privé",
                      text_color=t["muted"], font=("Segoe UI", 9)).pack(side="left")
        ctk.CTkButton(bottom_bar, text="⌨", width=28, height=24, fg_color="transparent",
                       hover_color=t["selected"], command=self._show_shortcuts_help,
                       font=("Segoe UI", 12)).pack(side="right")

        # ── Center Chat Area ──
        center = ctk.CTkFrame(body, fg_color=t["bg"], corner_radius=0)
        center.pack(side="left", fill="both", expand=True)

        # Header bar
        header = ctk.CTkFrame(center, fg_color=t["header"], height=56, corner_radius=0)
        header.pack(fill="x")
        self.title = ctk.CTkLabel(header, text="Nieuw gesprek", font=("Segoe UI", 17, "bold"),
                                   text_color=t["text"])
        self.title.pack(side="left", padx=16)
        self.connection = ctk.CTkLabel(header, text="", text_color=t["muted"],
                                        font=("Segoe UI", 10))
        self.connection.pack(side="left", padx=8)

        # Header action buttons (right side)
        btn_cfg = {"fg_color": "transparent", "hover_color": t["selected"],
                   "text_color": t["muted"], "font": ("Segoe UI", 11), "height": 30}
        ctk.CTkButton(header, text="⋯", width=32, command=self._show_chat_menu, **btn_cfg).pack(side="right", padx=4)
        ctk.CTkButton(header, text="📤 Export", width=80, command=self.export, **btn_cfg).pack(side="right", padx=2)
        ctk.CTkButton(header, text="✏ Hernoem", width=85, command=self.rename, **btn_cfg).pack(side="right", padx=2)
        self.fav_btn = ctk.CTkButton(header, text="☆", width=32, command=self.toggle_favorite, **btn_cfg)
        self.fav_btn.pack(side="right", padx=2)
        self.pin_btn = ctk.CTkButton(header, text="📌", width=32, command=self.toggle_pin, **btn_cfg)
        self.pin_btn.pack(side="right", padx=2)

        # Messages area
        self.messages = ctk.CTkTextbox(center, fg_color=t["chat_bg"], text_color=t["text"],
                                        font=(t["font_family"], t["font_size"]), wrap="word")
        self.messages.pack(fill="both", expand=True, padx=0, pady=0)
        self.messages.configure(state="disabled")

        # Diagnostics label
        self.diagnostics = ctk.CTkLabel(center, text="", text_color=t["muted"],
                                         font=("Segoe UI", 10), anchor="w")
        self.diagnostics.pack(fill="x", padx=16, pady=(2, 4))

        # Attachment bar (hidden by default)
        self.attachment_bar = ctk.CTkFrame(center, fg_color=t["header"], height=32, corner_radius=6)
        self._attachment_labels: list[ctk.CTkLabel] = []

        # Compose area
        compose = ctk.CTkFrame(center, fg_color="transparent")
        compose.pack(fill="x", padx=12, pady=(0, 12))

        # Input with left-side buttons
        input_frame = ctk.CTkFrame(compose, fg_color=t["input_bg"], corner_radius=10)
        input_frame.pack(side="left", fill="both", expand=True, padx=(0, 6))

        input_btns = ctk.CTkFrame(input_frame, fg_color="transparent", height=30)
        input_btns.pack(fill="x", padx=6, pady=(4, 0))
        ibtn_cfg = {"width": 28, "height": 26, "fg_color": "transparent",
                    "hover_color": t["selected"], "font": ("Segoe UI", 13)}
        ctk.CTkButton(input_btns, text="📎", command=self._attach_file, **ibtn_cfg).pack(side="left", padx=1)
        ctk.CTkButton(input_btns, text="😊", command=self._open_emoji_picker, **ibtn_cfg).pack(side="left", padx=1)
        ctk.CTkButton(input_btns, text="∑", command=self._open_math_input, **ibtn_cfg).pack(side="left", padx=1)

        self.input = ctk.CTkTextbox(input_frame, height=68, fg_color="transparent",
                                     text_color=t["text"], wrap="word", border_width=0,
                                     font=(t["font_family"], t["font_size"]))
        self.input.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        # Bind enter/shift+enter
        self.input.bind("<Return>", self._handle_enter)
        self.input.bind("<Shift-Return>", self._handle_shift_enter)

        # Right column: mode + send/stop
        right_col = ctk.CTkFrame(compose, fg_color="transparent", width=170)
        right_col.pack(side="right", fill="y")

        self.mode = ctk.CTkOptionMenu(right_col, values=["Balanced+ Mode"], width=155, height=30,
                                       command=self.mode_changed)
        self.mode.pack(pady=(0, 4))
        self.send_button = primary(right_col, "Versturen ➤", self.send, width=155, height=34)
        self.send_button.pack(pady=(0, 4))
        self.stop_button = ctk.CTkButton(right_col, text="■ Stop", width=155, height=30,
                                          state="disabled", command=self.stop,
                                          fg_color="#4D3035", hover_color="#69363E")
        self.stop_button.pack()

        # Footer
        footer_text = "Ctrl+Enter verstuurt · Markdown, wiskunde en code worden lokaal gerenderd"
        ctk.CTkLabel(center, text=footer_text, text_color=t["muted"],
                      font=("Segoe UI", 9)).pack(anchor="w", padx=16, pady=(0, 8))

    # ─── Keyboard Shortcuts ───────────────────────────────────────────────

    def _bind_shortcuts(self):
        shortcuts = DEFAULT_SHORTCUTS
        self.window.bind(shortcuts["new_chat"], lambda _e: self.create_session())
        self.window.bind(shortcuts["search"], lambda _e: self.search.focus_set())
        self.window.bind(shortcuts["export"], lambda _e: self.export())
        self.window.bind(shortcuts["stop"], lambda _e: self._handle_escape())
        self.window.bind(shortcuts["copy_answer"], lambda _e: self._copy_last_answer())
        self.window.bind(shortcuts["settings"], lambda _e: self._open_settings())
        self.window.bind(shortcuts["shortcuts_help"], lambda _e: self._show_shortcuts_help())

    def _handle_enter(self, event):
        cfg = self._theme_config
        if cfg.get("enter_sends", False):
            self.send()
            return "break"
        return None  # default newline

    def _handle_shift_enter(self, event):
        cfg = self._theme_config
        if not cfg.get("enter_sends", False):
            # Shift+Enter sends when enter_sends is off
            self.send()
            return "break"
        return None  # default newline

    def _handle_escape(self):
        if self.sending:
            self.stop()

    def _copy_last_answer(self):
        if not self.session:
            return
        msgs = self.session.get("messages", [])
        for m in reversed(msgs):
            if m.get("role") == "assistant":
                self.window.clipboard_clear()
                self.window.clipboard_append(m.get("content", ""))
                self.connection.configure(text="Laatste antwoord gekopieerd.", text_color=CYAN)
                return

    # ─── Runtime & Model ──────────────────────────────────────────────────

    def refresh_runtime(self):
        available, models, message = ollama_status()
        modes = available_model_modes(models)
        labels = [mode["name"] + ("" if mode["available"] else " · ontbreekt") for mode in modes]
        self.mode.configure(values=labels)
        config = load_config().get("ai", {})
        selected = config.get("last_mode", "Balanced+ Mode")
        current = next((l for l in labels if l.startswith(selected) and "ontbreekt" not in l),
                        next((l for l in labels if "ontbreekt" not in l), labels[0] if labels else ""))
        if current:
            self.mode.set(current)
            self.mode_changed(current)
        self.connection.configure(
            text=("● " + message), text_color=CYAN if available else "#D99A9A"
        )
        self.send_button.configure(
            state="normal" if available and current and "ontbreekt" not in current else "disabled"
        )

    def mode_changed(self, displayed):
        name = displayed.split(" ·")[0]
        mode = resolve_model_mode(name)
        if not mode:
            return
        previous = self._active_model
        self._active_model = mode["model"]
        if previous and previous != self._active_model and not self.sending:
            threading.Thread(target=lambda: unload_ollama_model(previous), daemon=True).start()
        config = load_config()
        config.setdefault("ai", {})["last_mode"] = name
        save_config(config)
        self.connection.configure(
            text=f"{name} · {mode['model']}", text_color=CYAN if mode["available"] else "#D99A9A"
        )

    # ─── Session Management ───────────────────────────────────────────────

    def refresh_sessions(self):
        for child in self.session_list.winfo_children():
            child.destroy()

        query = self.search.get()
        all_sessions = sessions(query=query, include_archived=self._show_archived)

        # Sort
        if self._sort_mode == "name":
            all_sessions = sorted(all_sessions, key=lambda s: s.get("title", "").lower())
        elif self._sort_mode == "created":
            all_sessions = sorted(all_sessions, key=lambda s: s.get("created_at", ""), reverse=True)

        # Group by date
        grouped: dict[str, list] = {}
        for s in all_sessions:
            preview = session_preview(s)
            cat = preview["category"]
            grouped.setdefault(cat, []).append((s, preview))

        t = self._theme_config
        for category in ["Vandaag", "Gisteren", "Deze week", "Deze maand", "Eerder"]:
            items = grouped.get(category, [])
            if not items:
                continue

            # Category header
            ctk.CTkLabel(self.session_list, text=category, text_color=t["muted"],
                          font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x", padx=6, pady=(8, 2))

            for sess, preview in items:
                is_active = self.session and sess["id"] == self.session["id"]
                is_selected = sess["id"] in self._selected_session_ids

                # CTkFrame has no ``hover_color`` option.  Passing it causes
                # CustomTkinter to abort this refresh after the list has been
                # cleared, which made the sidebar appear empty.
                frame = ctk.CTkFrame(
                    self.session_list,
                    fg_color=t["selected"] if is_active else ("transparent" if not is_selected else "#1A2A3C"),
                    corner_radius=8,
                    height=52,
                )
                frame.pack(fill="x", pady=1, padx=2)
                frame.pack_propagate(False)

                # Title row
                title_text = ""
                if preview["is_pinned"]:
                    title_text += "📌 "
                if preview["is_favorite"]:
                    title_text += "★ "
                if preview["is_archived"]:
                    title_text += "📦 "
                title_text += sess.get("title", "Nieuw gesprek")
                if len(title_text) > 32:
                    title_text = title_text[:30] + "…"

                label = ctk.CTkLabel(frame, text=title_text, anchor="w",
                                      text_color=t["text"], font=("Segoe UI", 11))
                label.pack(fill="x", padx=10, pady=(4, 0))

                # Preview snippet + count
                snippet = preview["last_snippet"] or "Leeg gesprek"
                count_text = f"{preview['message_count']} bericht{'en' if preview['message_count'] != 1 else ''}"
                sub = ctk.CTkLabel(frame, text=f"{snippet}  ·  {count_text}", anchor="w",
                                    text_color=t["muted"], font=("Segoe UI", 9))
                sub.pack(fill="x", padx=10, pady=(0, 4))

                # Click handlers
                sid = sess["id"]
                frame.bind("<Button-1>", lambda _e, i=sid: self._session_clicked(i))
                label.bind("<Button-1>", lambda _e, i=sid: self._session_clicked(i))
                sub.bind("<Button-1>", lambda _e, i=sid: self._session_clicked(i))

                # Right-click context menu
                frame.bind("<Button-3>", lambda _e, i=sid: self._session_context_menu(_e, i))
                label.bind("<Button-3>", lambda _e, i=sid: self._session_context_menu(_e, i))
                sub.bind("<Button-3>", lambda _e, i=sid: self._session_context_menu(_e, i))

    def _session_clicked(self, session_id: str):
        if self._multi_select_mode:
            if session_id in self._selected_session_ids:
                self._selected_session_ids.discard(session_id)
            else:
                self._selected_session_ids.add(session_id)
            self.refresh_sessions()
        else:
            self.open_session(session_id)

    def _session_context_menu(self, event, session_id: str):
        menu = tk.Menu(self.window, tearoff=0, bg="#0E1A27", fg=TEXT,
                       activebackground=PANEL_ACTIVE, activeforeground=TEXT,
                       font=("Segoe UI", 10))
        menu.add_command(label="📂 Openen", command=lambda: self.open_session(session_id))
        menu.add_command(label="✏ Hernoemen", command=lambda: self._rename_session(session_id))
        menu.add_command(label="📋 Dupliceren", command=lambda: self._duplicate_session(session_id))
        menu.add_separator()
        menu.add_command(label="★ Favoriet", command=lambda: self._toggle_fav(session_id))
        menu.add_command(label="📌 Vastzetten", command=lambda: self._toggle_pin_session(session_id))
        menu.add_command(label="📦 Archiveren", command=lambda: self._archive_session(session_id))
        menu.add_separator()
        menu.add_command(label="🗑 Verwijderen", command=lambda: self._delete_session_confirm(session_id))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _rename_session(self, session_id: str):
        sess = get_session(session_id)
        if not sess:
            return
        value = simpledialog.askstring("Gesprek hernoemen", "Naam:", initialvalue=sess["title"],
                                        parent=self.window)
        if value and value.strip():
            sess["title"] = value.strip()
            save_session(sess)
            if self.session and self.session["id"] == session_id:
                self.session["title"] = value.strip()
                self.title.configure(text=value.strip())
            self.refresh_sessions()

    def _duplicate_session(self, session_id: str):
        result = duplicate_session(session_id)
        if result:
            self.refresh_sessions()
            self.connection.configure(text="Gesprek gedupliceerd.", text_color=CYAN)

    def _toggle_fav(self, session_id: str):
        sess = get_session(session_id)
        if sess:
            sess["favorite"] = not sess.get("favorite", False)
            save_session(sess)
            if self.session and self.session["id"] == session_id:
                self.session["favorite"] = sess["favorite"]
                self._update_header_buttons()
            self.refresh_sessions()

    def _toggle_pin_session(self, session_id: str):
        sess = get_session(session_id)
        if sess:
            pin_session(session_id, not sess.get("pinned", False))
            if self.session and self.session["id"] == session_id:
                self.session["pinned"] = not self.session.get("pinned", False)
                self._update_header_buttons()
            self.refresh_sessions()

    def _archive_session(self, session_id: str):
        sess = get_session(session_id)
        if sess:
            is_archived = sess.get("archived", False)
            archive_session(session_id, not is_archived)
            if self.session and self.session["id"] == session_id:
                self.create_session()
            self.refresh_sessions()
            action = "hersteld uit archief" if is_archived else "gearchiveerd"
            self.connection.configure(text=f"Gesprek {action}.", text_color=CYAN)

    def _delete_session_confirm(self, session_id: str):
        if self._theme_config.get("confirm_delete", True):
            if not messagebox.askyesno("Gesprek verwijderen",
                                        "Weet je zeker dat je dit gesprek permanent wilt verwijderen?\n\nDit kan niet ongedaan worden gemaakt.",
                                        parent=self.window):
                return
        delete_session(session_id)
        if self.session and self.session["id"] == session_id:
            self.create_session()
        self.refresh_sessions()
        self.connection.configure(text="Gesprek verwijderd.", text_color=CYAN)

    def _sort_changed(self, value: str):
        mapping = {"Laatst bijgewerkt": "updated", "Naam A-Z": "name", "Aangemaakt": "created"}
        self._sort_mode = mapping.get(value, "updated")
        self.refresh_sessions()

    def _toggle_archived(self):
        self._show_archived = not self._show_archived
        self.archive_btn.configure(text="📦✓" if self._show_archived else "📦")
        self.refresh_sessions()

    def create_session(self):
        # A new conversation is a real user document immediately.  Do not
        # remove empty sessions here: users must be able to start a chat and
        # return to it after reopening MARWANA CHAT.
        self.session = new_session()
        self.title.configure(text=self.session["title"])
        self._update_header_buttons()
        render_transcript(self.messages._textbox, [], self._theme_config)
        self.refresh_sessions()

    def open_session(self, identifier_or_session):
        if self.sending:
            return
        self.session = identifier_or_session if isinstance(identifier_or_session, dict) else get_session(identifier_or_session)
        if not self.session:
            return
        self.title.configure(text=self.session["title"])
        self._update_header_buttons()
        render_transcript(self.messages._textbox, self.session["messages"], self._theme_config)
        self.refresh_sessions()

    def _update_header_buttons(self):
        if not self.session:
            return
        self.fav_btn.configure(text="★" if self.session.get("favorite") else "☆")
        self.pin_btn.configure(text="📌✓" if self.session.get("pinned") else "📌")

    # ─── Header Actions ───────────────────────────────────────────────────

    def rename(self):
        if not self.session:
            return
        self._rename_session(self.session["id"])

    def toggle_favorite(self):
        if not self.session:
            return
        self._toggle_fav(self.session["id"])

    def toggle_pin(self):
        if not self.session:
            return
        self._toggle_pin_session(self.session["id"])

    def _show_chat_menu(self):
        """Three-dot menu on current chat."""
        if not self.session:
            return
        menu = tk.Menu(self.window, tearoff=0, bg="#0E1A27", fg=TEXT,
                       activebackground=PANEL_ACTIVE, activeforeground=TEXT,
                       font=("Segoe UI", 10))
        menu.add_command(label="📋 Dupliceren", command=lambda: self._duplicate_session(self.session["id"]))
        menu.add_command(label="📦 Archiveren", command=lambda: self._archive_session(self.session["id"]))
        menu.add_command(label="📥 Importeren...", command=self._import_conversation)
        menu.add_separator()
        menu.add_command(label="🗑 Verwijderen", command=lambda: self._delete_session_confirm(self.session["id"]))
        try:
            menu.tk_popup(
                self.window.winfo_pointerx(), self.window.winfo_pointery()
            )
        finally:
            menu.grab_release()

    def export(self):
        if not self.session:
            return
        target = filedialog.asksaveasfilename(
            parent=self.window, title="Gesprek exporteren",
            defaultextension=".md",
            filetypes=[("Markdown", "*.md"), ("HTML", "*.html"), ("JSON", "*.json"), ("Tekst", "*.txt")]
        )
        if not target:
            return
        ext = Path(target).suffix.lower()
        fmt_map = {".md": "markdown", ".html": "html", ".json": "json", ".txt": "txt"}
        fmt = fmt_map.get(ext, "markdown")
        try:
            export_session_advanced(self.session, target, format_type=fmt)
            self.connection.configure(text=f"Gesprek geëxporteerd als {fmt.upper()}.", text_color=CYAN)
        except Exception as e:
            self.connection.configure(text=f"Exportfout: {e}", text_color="#D99A9A")

    def _import_conversation(self):
        path = filedialog.askopenfilename(
            parent=self.window, title="Gesprek importeren",
            filetypes=[("Ondersteund", "*.json *.md *.txt"), ("JSON", "*.json"),
                       ("Markdown", "*.md"), ("Tekst", "*.txt")]
        )
        if not path:
            return
        try:
            sess = import_session(path)
            self.open_session(sess)
            self.connection.configure(text="Gesprek succesvol geïmporteerd.", text_color=CYAN)
        except Exception as e:
            self.connection.configure(text=f"Importfout: {e}", text_color="#D99A9A")

    # ─── File Attachments ─────────────────────────────────────────────────

    def _attach_file(self):
        filetypes = [("Ondersteunde bestanden", " ".join(f"*{ext}" for ext in SUPPORTED_FILE_TYPES)),
                     ("Alle bestanden", "*.*")]
        paths = filedialog.askopenfilenames(parent=self.window, title="Bestanden toevoegen",
                                             filetypes=filetypes)
        if not paths:
            return
        for p in paths:
            fp = Path(p)
            if fp not in self._attached_files:
                self._attached_files.append(fp)
        self._update_attachment_bar()

    def _update_attachment_bar(self):
        for lbl in self._attachment_labels:
            lbl.destroy()
        self._attachment_labels.clear()

        if not self._attached_files:
            self.attachment_bar.pack_forget()
            return

        self.attachment_bar.pack(fill="x", padx=12, pady=(4, 0))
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
            ctk.CTkLabel(frame, text=f"{icon} {fp.name}", text_color=TEXT,
                          font=("Segoe UI", 10)).pack(side="left", padx=6)
            ctk.CTkButton(frame, text="✕", width=20, height=20, fg_color="transparent",
                           hover_color="#69363E", text_color="#D99A9A",
                           command=lambda f=fp: self._remove_attachment(f),
                           font=("Segoe UI", 10)).pack(side="right", padx=2)

    def _remove_attachment(self, fp: Path):
        if fp in self._attached_files:
            self._attached_files.remove(fp)
        self._update_attachment_bar()

    def _build_attachment_context(self) -> str:
        """Build text context from attached files to prepend to user message."""
        if not self._attached_files:
            return ""
        parts = []
        for fp in self._attached_files:
            ext = fp.suffix.lower()
            if ext in SUPPORTED_FILE_TYPES:
                content = _read_text_file(fp)
                parts.append(f"[Bijlage: {fp.name}]\n```{ext.lstrip('.')}\n{content}\n```")
            elif ext in IMAGE_EXTENSIONS:
                parts.append(f"[Afbeelding bijgevoegd: {fp.name} — beeldverwerking is niet ondersteund door het huidige model]")
            else:
                parts.append(f"[Bijlage: {fp.name} — bestandstype niet ondersteund voor verwerking]")
        return "\n\n".join(parts) + "\n\n"

    # ─── Emoji Picker ─────────────────────────────────────────────────────

    def _open_emoji_picker(self):
        picker = ctk.CTkToplevel(self.window)
        picker.title("Emoji kiezen")
        picker.geometry("420x460")
        picker.configure(fg_color="#0B121B")
        picker.attributes("-topmost", True)
        picker.transient(self.window)

        t = self._theme_config

        # Search
        search_frame = ctk.CTkFrame(picker, fg_color="transparent")
        search_frame.pack(fill="x", padx=10, pady=(10, 4))
        emoji_search = ctk.CTkEntry(search_frame, placeholder_text="Zoek emoji...", height=30)
        emoji_search.pack(fill="x")

        # Recent & favorites
        config = load_config().get("chat", {})
        recent = config.get("recent_emoji", [])
        favorites = config.get("favorite_emoji", [])

        content = ctk.CTkScrollableFrame(picker, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=6, pady=6)

        def insert_emoji(emoji_char):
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

        def render_grid(parent, emojis, label=None):
            if label:
                ctk.CTkLabel(parent, text=label, text_color=t["muted"],
                              font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=4, pady=(4, 2))
            row = ctk.CTkFrame(parent, fg_color="transparent")
            row.pack(fill="x", padx=2)
            col = 0
            for emoji in emojis:
                btn = ctk.CTkButton(row, text=emoji, width=36, height=36, fg_color="transparent",
                                     hover_color=t["selected"], font=("Segoe UI Emoji", 18),
                                     command=lambda e=emoji: insert_emoji(e))
                btn.grid(row=col // 10, column=col % 10, padx=1, pady=1)
                col += 1

        if recent:
            render_grid(content, recent[:20], "Recent")
        if favorites:
            render_grid(content, favorites[:20], "Favorieten")

        for category, emojis in EMOJI_CATEGORIES.items():
            render_grid(content, emojis, category)

    # ─── Math Input Helper ────────────────────────────────────────────────

    def _open_math_input(self):
        picker = ctk.CTkToplevel(self.window)
        picker.title("Wiskundesymbolen invoegen")
        picker.geometry("400x350")
        picker.configure(fg_color="#0B121B")
        picker.attributes("-topmost", True)
        picker.transient(self.window)

        t = self._theme_config

        symbols = {
            "Breuken & Wortels": [
                ("Breuk", r"\frac{}{}"), ("Wortel", r"\sqrt{}"), ("n-de wortel", r"\sqrt[n]{}"),
            ],
            "Machten & Indices": [
                ("Macht", "^{}"), ("Index", "_{}"), ("x²", "x^2"), ("x³", "x^3"), ("xⁿ", "x^n"),
            ],
            "Integralen": [
                ("Integraal", r"\int"), ("Bepaald", r"\int_{}^{}"), ("Dubbel", r"\iint"),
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
                ("Sommatie", r"\sum_{}^{}"), ("Product", r"\prod_{}^{}"),
                ("Limiet", r"\lim_{}"), ("Matrix", r"\begin{pmatrix}  &  \\  &  \end{pmatrix}"),
            ],
        }

        content = ctk.CTkScrollableFrame(picker, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=8, pady=8)

        def insert_tex(tex):
            self.input.insert("end", tex)
            picker.destroy()

        for category, items in symbols.items():
            ctk.CTkLabel(content, text=category, text_color=t["muted"],
                          font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=4, pady=(6, 2))
            row = ctk.CTkFrame(content, fg_color="transparent")
            row.pack(fill="x", padx=2, pady=2)
            for i, (label, tex) in enumerate(items):
                btn = ctk.CTkButton(row, text=label, width=70, height=28,
                                     fg_color=t.get("input_bg", PANEL),
                                     hover_color=t.get("selected", PANEL_ACTIVE),
                                     text_color=t.get("text", TEXT),
                                     font=("Segoe UI", 10),
                                     command=lambda t=tex: insert_tex(t))
                btn.grid(row=i // 5, column=i % 5, padx=2, pady=2)

    # ─── Send / Stream ────────────────────────────────────────────────────

    def send(self):
        if self.sending or not self.session:
            return
        message = self.input.get("1.0", "end-1c").strip()
        if not message:
            return

        # Check intent first — allow local response even without Ollama
        from core.intent_recognizer import classify_social_intent
        history = [{
            "role": item["role"], "content": item["content"]
        } for item in self.session.get("messages", [])]

        # Build full message with file attachments
        attachment_context = self._build_attachment_context()
        full_message = attachment_context + message if attachment_context else message

        mode = resolve_model_mode(self.mode.get().split(" ·")[0])

        # Try local intent first (works even if Ollama is offline)
        social = classify_social_intent(message, history)
        if social is not None:
            self._handle_local_response(message, social.response, social.intent.value)
            return

        # Ollama required from here
        if not mode or not mode["available"]:
            self.refresh_runtime()
            return

        self.sending = True
        self.cancel_event = threading.Event()
        self.stream_queue = Queue()
        self._answer = ""
        self._diagnostics = {}
        self.input.configure(state="disabled")
        self.send_button.configure(state="disabled")
        self.stop_button.configure(state="normal")

        # Insert user message into display
        raw = self.messages._textbox
        self.messages.configure(state="normal")
        configure_tags(raw, self._theme_config)
        raw.insert("end", f"Jij\n{message}\n\n", "user")
        raw.insert("end", "MARWANA AI\n", "assistant")
        self.messages.see("end")
        self.messages.configure(state="disabled")

        # Clear attachments
        self._attached_files.clear()
        self._update_attachment_bar()

        def work():
            try:
                for fragment in ollama_chat_stream(mode["model"], history, full_message,
                                                    self.cancel_event, self._diagnostics, mode):
                    if self.cancel_event.is_set():
                        self.stream_queue.put(("stopped", None))
                        return
                    self.stream_queue.put(("chunk", fragment))
            except Exception as error:
                self.stream_queue.put(("error", error))
            else:
                self.stream_queue.put(("stopped" if self.cancel_event.is_set() else "done", None))

        threading.Thread(target=work, daemon=True).start()
        self.poll(message)

    def _handle_local_response(self, user_message: str, response: str, intent: str):
        """Handle Conversation Intelligence responses without Ollama."""
        # Insert user message
        raw = self.messages._textbox
        self.messages.configure(state="normal")
        configure_tags(raw, self._theme_config)
        raw.insert("end", f"Jij\n{user_message}\n\n", "user")
        raw.insert("end", "MARWANA AI\n", "assistant")
        raw.insert("end", response + "\n\n")
        self.messages.see("end")
        self.messages.configure(state="disabled")

        # Save to session
        self.session["messages"].extend([
            {"role": "user", "content": user_message},
            {"role": "assistant", "content": response}
        ])
        self.session = save_session(self.session)

        # Clear input
        self.input.delete("1.0", "end")
        self._attached_files.clear()
        self._update_attachment_bar()

        # Show local diagnostics
        self._diagnostics = {
            "prompt_tokens": 0,
            "backend": "Conversation Intelligence (geen model)",
        }
        self.show_diagnostics()
        self.refresh_sessions()

    def poll(self, user_message):
        parts = []
        terminal = None
        try:
            while len(parts) < 24:
                event, value = self.stream_queue.get_nowait()
                if event == "chunk":
                    parts.append(value)
                else:
                    terminal = (event, value)
                    break
        except Empty:
            pass

        if parts:
            self.messages.configure(state="normal")
            self.messages._textbox.insert("end", "".join(parts))
            self.messages.see("end")
            self.messages.configure(state="disabled")
            self._answer += "".join(parts)

        if terminal:
            if terminal[0] == "done":
                self.finish(user_message)
            elif terminal[0] == "stopped":
                self.finish_stopped()
            else:
                self.finish_error(terminal[1])
            return

        self._poll_job = self.window.after(30, lambda: self.poll(user_message))

    def finish(self, user_message):
        self.session["messages"].extend([
            {"role": "user", "content": user_message},
            {"role": "assistant", "content": self._answer}
        ])
        self.session = save_session(self.session)
        self.sending = False
        self.input.configure(state="normal")
        self.input.delete("1.0", "end")
        self.send_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self.show_diagnostics()
        self.open_session(self.session)

    def finish_stopped(self):
        self.sending = False
        self.input.configure(state="normal")
        self.send_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self.connection.configure(text="Generatie gestopt; onvolledig antwoord niet opgeslagen.", text_color=MUTED)

    def finish_error(self, error):
        self.sending = False
        self.input.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self.connection.configure(text=f"AI niet bereikbaar: {error}", text_color="#D99A9A")
        self.refresh_runtime()

    def stop(self):
        if self.cancel_event:
            self.cancel_event.set()
            self.connection.configure(text="Generatie wordt gestopt…", text_color=MUTED)

    # ─── Regenerate ───────────────────────────────────────────────────────

    def _regenerate_last(self):
        """Re-generate the most recent AI answer with the same user message."""
        if self.sending or not self.session:
            return
        msgs = self.session.get("messages", [])
        if len(msgs) < 2:
            return

        last_user = None
        for m in reversed(msgs):
            if m["role"] == "user":
                last_user = m["content"]
                break
        if not last_user:
            return

        # Remove last assistant message (keep user message)
        while msgs and msgs[-1]["role"] == "assistant":
            msgs.pop()
        self.session["messages"] = msgs
        self.session = save_session(self.session)

        # Re-render and re-send
        self.open_session(self.session)
        self.input.delete("1.0", "end")
        self.input.insert("1.0", last_user)
        self.send()

    # ─── Diagnostics ──────────────────────────────────────────────────────

    def show_diagnostics(self):
        if not self._theme_config.get("show_diagnostics", True):
            self.diagnostics.configure(text="")
            return

        data = self._diagnostics or latest_chat_diagnostics(self._active_model)
        if not data:
            self.diagnostics.configure(text="")
            return

        if data.get("prompt_tokens") == 0 and data.get("backend") == "Conversation Intelligence (geen model)":
            self.diagnostics.configure(
                text="MARWANA AI (Lokaal) · sociaal antwoord · 0 prompttokens · <0.01s (geen model)"
            )
            return

        prompt = data.get("prompt_tokens") or f"~{data.get('estimated_prompt_tokens', '?')}"
        speed = data.get("generation_tokens_per_second")
        speed_text = f"{speed} tok/s" if speed is not None else "—"
        first = data.get("time_to_first_token_seconds")
        first_text = f"{first}s" if first is not None else "—"

        diag = (f"{data.get('model', '')} · context {data.get('context_size', '?')} · "
                f"prompt {prompt} tokens · TTFT {first_text} · {speed_text}")

        if data.get("math_verifier"):
            diag += f" · {data.get('math_verifier')}"

        self.diagnostics.configure(text=diag)

    # ─── Settings Panel ───────────────────────────────────────────────────

    def _open_settings(self):
        settings_win = ctk.CTkToplevel(self.window)
        settings_win.title("MARWANA CHAT — Instellingen")
        settings_win.geometry("560x620")
        settings_win.configure(fg_color="#0B121B")
        settings_win.attributes("-topmost", True)
        settings_win.transient(self.window)

        config = load_config()
        chat_cfg = config.get("chat", {})
        t = self._theme_config

        content = ctk.CTkScrollableFrame(settings_win, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=16, pady=16)

        def section(title):
            ctk.CTkLabel(content, text=title, text_color=CYAN,
                          font=("Segoe UI", 14, "bold")).pack(anchor="w", pady=(14, 6))

        def setting_row(label, widget_factory):
            row = ctk.CTkFrame(content, fg_color="transparent")
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text=label, text_color=t["text"], font=("Segoe UI", 11),
                          width=200).pack(side="left")
            widget = widget_factory(row)
            widget.pack(side="right", padx=4)
            return widget

        def save_and_apply():
            config = load_config()
            config.setdefault("chat", {})
            config["chat"]["theme"] = theme_var.get()
            config["chat"]["font_size"] = int(font_size_var.get())
            config["chat"]["show_timestamps"] = bool(timestamps_var.get())
            config["chat"]["code_line_numbers"] = bool(lineno_var.get())
            config["chat"]["compact_messages"] = bool(compact_var.get())
            config["chat"]["auto_scroll"] = bool(scroll_var.get())
            config["chat"]["confirm_delete"] = bool(confirm_var.get())
            config["chat"]["enter_sends"] = bool(enter_var.get())
            config["chat"]["math_rendering"] = bool(math_var.get())
            config["chat"]["show_diagnostics"] = bool(diag_var.get())
            save_config(config)
            self._theme_config = self._load_theme_config()
            if self.session:
                self.open_session(self.session)
            self.connection.configure(text="Instellingen opgeslagen en toegepast.", text_color=CYAN)
            settings_win.destroy()

        # ── Thema ──
        section("Thema")
        theme_labels = {k: v["label"] for k, v in THEMES.items()}
        theme_values = list(theme_labels.keys())
        theme_var = ctk.StringVar(value=chat_cfg.get("theme", "scientific_dark"))
        setting_row("Thema", lambda p: ctk.CTkOptionMenu(p, values=theme_values, variable=theme_var, width=180))

        # ── Weergave ──
        section("Weergave")
        font_size_var = ctk.StringVar(value=str(chat_cfg.get("font_size", 13)))
        setting_row("Tekstgrootte", lambda p: ctk.CTkOptionMenu(p, values=["11", "12", "13", "14", "15", "16"],
                                                                   variable=font_size_var, width=100))

        timestamps_var = ctk.IntVar(value=1 if chat_cfg.get("show_timestamps", True) else 0)
        setting_row("Tijdstempels", lambda p: ctk.CTkSwitch(p, text="", variable=timestamps_var, onvalue=1, offvalue=0))

        lineno_var = ctk.IntVar(value=1 if chat_cfg.get("code_line_numbers", True) else 0)
        setting_row("Regelnummers in code", lambda p: ctk.CTkSwitch(p, text="", variable=lineno_var, onvalue=1, offvalue=0))

        compact_var = ctk.IntVar(value=1 if chat_cfg.get("compact_messages", False) else 0)
        setting_row("Compacte berichten", lambda p: ctk.CTkSwitch(p, text="", variable=compact_var, onvalue=1, offvalue=0))

        math_var = ctk.IntVar(value=1 if chat_cfg.get("math_rendering", True) else 0)
        setting_row("Wiskunderendering", lambda p: ctk.CTkSwitch(p, text="", variable=math_var, onvalue=1, offvalue=0))

        diag_var = ctk.IntVar(value=1 if chat_cfg.get("show_diagnostics", True) else 0)
        setting_row("Diagnostiek tonen", lambda p: ctk.CTkSwitch(p, text="", variable=diag_var, onvalue=1, offvalue=0))

        # ── Gedrag ──
        section("Gedrag")
        scroll_var = ctk.IntVar(value=1 if chat_cfg.get("auto_scroll", True) else 0)
        setting_row("Automatisch scrollen", lambda p: ctk.CTkSwitch(p, text="", variable=scroll_var, onvalue=1, offvalue=0))

        confirm_var = ctk.IntVar(value=1 if chat_cfg.get("confirm_delete", True) else 0)
        setting_row("Bevestiging bij verwijderen", lambda p: ctk.CTkSwitch(p, text="", variable=confirm_var, onvalue=1, offvalue=0))

        enter_var = ctk.IntVar(value=1 if chat_cfg.get("enter_sends", False) else 0)
        setting_row("Enter verstuurt bericht", lambda p: ctk.CTkSwitch(p, text="", variable=enter_var, onvalue=1, offvalue=0))

        # ── Buttons ──
        btn_row = ctk.CTkFrame(content, fg_color="transparent")
        btn_row.pack(fill="x", pady=(20, 0))
        primary(btn_row, "Opslaan & Toepassen", save_and_apply, width=180).pack(side="left")
        ctk.CTkButton(btn_row, text="Annuleren", width=100, fg_color="transparent",
                       hover_color=PANEL_ACTIVE, command=settings_win.destroy).pack(side="right")

    # ─── Shortcuts Help ───────────────────────────────────────────────────

    def _show_shortcuts_help(self):
        help_win = ctk.CTkToplevel(self.window)
        help_win.title("Sneltoetsen — MARWANA CHAT")
        help_win.geometry("420x400")
        help_win.configure(fg_color="#0B121B")
        help_win.attributes("-topmost", True)
        help_win.transient(self.window)

        t = self._theme_config
        ctk.CTkLabel(help_win, text="⌨ Sneltoetsen", font=("Segoe UI", 16, "bold"),
                      text_color=CYAN).pack(pady=(16, 12))

        shortcuts = [
            ("Ctrl+N", "Nieuw gesprek"),
            ("Ctrl+F", "Zoeken in gesprekken"),
            ("Ctrl+Shift+S", "Gesprek exporteren"),
            ("Ctrl+Enter / Shift+Enter", "Bericht versturen"),
            ("Escape", "Generatie stoppen"),
            ("Ctrl+Shift+C", "Laatste antwoord kopiëren"),
            ("Ctrl+,", "Instellingen openen"),
            ("Ctrl+/", "Sneltoetsen tonen"),
        ]

        frame = ctk.CTkFrame(help_win, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=20, pady=8)

        for key, desc in shortcuts:
            row = ctk.CTkFrame(frame, fg_color="transparent")
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text=key, text_color=CYAN, font=("Cascadia Mono", 11),
                          width=200, anchor="w").pack(side="left")
            ctk.CTkLabel(row, text=desc, text_color=t["text"],
                          font=("Segoe UI", 11), anchor="w").pack(side="left")

    # ─── Close ────────────────────────────────────────────────────────────

    def close(self):
        if self.cancel_event:
            self.cancel_event.set()
        if self._poll_job:
            try:
                self.window.after_cancel(self._poll_job)
            except Exception:
                pass
        self.window.destroy()


def open_marwana_chat(app):
    return MarwanaChat(app)
