"""MARWANA CHAT — Professional, feature-rich local conversation interface for MarwanaOS.

Fase 6 rewrite: chat management, math rendering, syntax highlighting, emoji,
file attachments, settings panel, keyboard shortcuts, and full personalization.
"""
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
from apps.marwana_chat_parts.conversation import ChatConversationMixin
from apps.marwana_chat_parts.memory import ChatMemoryMixin
from apps.marwana_chat_parts.reactions import ChatReactionsMixin
from apps.marwana_chat_parts.commands import ChatCommandsMixin
from apps.marwana_chat_parts.transcript import ChatTranscriptMixin
from apps.marwana_chat_parts.dialogs import ChatDialogsMixin
from apps.marwana_chat_parts.attachments import ChatAttachmentsMixin
from apps.marwana_chat_parts.sessions import ChatSessionsMixin
from apps.marwana_chat_parts.providers import ChatProvidersMixin
from apps.marwana_chat_parts.lesson_flow import ChatLessonFlowMixin
from apps.marwana_chat_parts.worksheet_flow import ChatWorksheetFlowMixin
from apps.marwana_chat_parts.quality import ChatQualityMixin

from ui.chat_display import (
    THEMES,
    EMOJI_CATEGORIES,
    DEFAULT_SHORTCUTS,
    SUPPORTED_FILE_TYPES,
    IMAGE_EXTENSIONS,
    MAX_FILE_SIZE,
    MAX_TOTAL_ATTACHMENT_CHARS,
    COMPACT_MIN_UNCOVERED,
    COMPACT_KEEP_RECENT,
    COMPACT_MAX_SOURCE_CHARS,
    REACTION_EMOJIS,
    MAX_REACTIONS,
    PROMPT_TEMPLATES,
    CORRECTION_HINTS,
    RETRIEVAL_STOPWORDS,
    RETRIEVAL_MAX_CHARS,
    _looks_like_correction,
    _last_assistant_exists,
    _read_text_file,
    _ANSWER_TYPE_NL,
    _OVERALL_NL,
    _OVERALL_EXPLAIN,
    _MATH_NL,
    _TASK_INTENT_NL,
    _TASK_RESPONSE_NL,
    _TASK_CONF_NL,
    _TASK_WARN_NL,
    _STRUCT_STATE_NL,
    _DIDACTIC_RESULT_NL,
    _STRUCTURE_LABEL_NL,
    _RULE_LABEL_NL,
    _AI_CRITERIA_NL,
    _AI_VALUE_NL,
    _AI_VERDICT_NL,
    _TONE_COLOR,
    _tone_for_status,
    _fmt_seconds,
    _quality_ai_review_status,
    _quality_error_status,
    _quality_report_model,
    _task_metadata_section,
)

# ═══════════════════════════════════════════════════════════════════════════════
# MARWANA CHAT — Main Class
# ═══════════════════════════════════════════════════════════════════════════════

class MarwanaChat(ChatTranscriptMixin, ChatSessionsMixin, ChatAttachmentsMixin, ChatDialogsMixin, ChatConversationMixin, ChatLessonFlowMixin, ChatWorksheetFlowMixin, ChatMemoryMixin, ChatProvidersMixin, ChatCommandsMixin, ChatReactionsMixin, ChatQualityMixin):
    def __init__(self, app):
        self.app = app
        self.window = ctk.CTkToplevel(app)
        self.window.title("MarwanaOS // MarwanAI")
        self.window.geometry("1200x780")
        self.window.minsize(860, 560)
        self.window.configure(fg_color=NAVY)
        register_window(self.window, "MarwanAI")
        # Open maximized via the custom WindowManager so the maximize/restore
        # chrome state stays consistent; 1200x780 remains the restore size.
        self.window.after_idle(lambda: maximize_window(self.window))

        # State
        self.session = None
        self.sending = False
        self.cancel_event = None
        self.stream_queue = None
        self._poll_job = None
        self._answer = ""
        self._diagnostics = {}
        self._tool_executor = None
        self._tool_results = []
        # Active-generation binding: which session owns the running stream.
        # Navigation is allowed mid-generation; all stream writes go to
        # _gen_sid, never to whatever chat happens to be displayed.
        self._gen_sid = None
        self._gen_user_message = None
        self._gen_attachments: list = []
        self._gen_model_message = None
        self._gen_vision = False
        # Live-progress state (G2.5 ext): real backend phases only —
        # thinking fragments are counted/timed, never displayed raw.
        self._gen_started = 0.0
        self._first_event_at = None
        self._thinking_active = False
        self._think_start = 0.0
        self._think_chars = 0
        self._content_started = False
        self._last_progress = ""
        self._active_model = None
        self._attached_files: list[Path] = []
        self._multi_select_mode = False
        self._selected_session_ids: set[str] = set()
        self._show_archived = False
        self._sort_mode = "updated"  # updated, name, created
        self._theme_config = self._load_theme_config()
        self._pending_attachments: list[str] = []
        self._search_job = None
        self._popup_open = 0
        self._attachment_labels: list = []
        self._auto_title: str | None = None
        self._record_model_message: str | None = None
        self._pending_variants: list[str] = []

        # Build and initialize
        self._build()
        self._bind_shortcuts()
        # M6-6 Fase 4: hooks voor async formule-rendering — de poller
        # draait op de UI-thread; workerthreads raken Tk nooit.
        import ui.chat_formatting as _cf
        _cf.set_render_hook(self._arm_render_poll)
        _cf.set_visual_click_hook(
            lambda ev, latex: self._show_math_context(ev, latex))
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
        sidebar_top = ctk.CTkFrame(self.sidebar, fg_color="transparent", height=48)
        sidebar_top.pack(fill="x", padx=10, pady=(10, 4))
        primary(sidebar_top, "+ " + tr("marwana_chat.new_chat"), self.create_session, height=34).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ctk.CTkButton(sidebar_top, text="⚙", width=36, height=36, fg_color="transparent",
                       hover_color=t["selected"], command=self._open_settings,
                       font=("Segoe UI", 16)).pack(side="right")

        # Search bar
        search_row = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        search_row.pack(fill="x", padx=10, pady=(2, 4))
        self.search = ctk.CTkEntry(search_row, placeholder_text=tr("marwana_chat.search_placeholder"), height=30,
                                    fg_color=t["input_bg"], border_width=0)
        self.search.pack(side="left", fill="x", expand=True)
        try:
            from core import text_limits
            text_limits.guard_paste(self.search, "search")
        except Exception:
            pass
        self.search.bind("<KeyRelease>", self._on_search_key)

        # Sort/filter row
        filter_row = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        filter_row.pack(fill="x", padx=10, pady=(0, 4))
        self.sort_menu = ctk.CTkOptionMenu(filter_row, values=[tr("marwanai.session.sort_updated"), tr("marwanai.session.sort_name"), tr("marwanai.session.sort_created")],
                                            width=140, height=24, command=self._sort_changed,
                                            fg_color=t["input_bg"])
        self.sort_menu.pack(side="left")
        self.multi_btn = ctk.CTkButton(filter_row, text="☑", width=28, height=24,
                                        fg_color="transparent", hover_color=t["selected"],
                                        command=self._toggle_multiselect, font=("Segoe UI", 12))
        self.multi_btn.pack(side="right", padx=2)
        self.archive_btn = ctk.CTkButton(filter_row, text="📦", width=28, height=24,
                                          fg_color="transparent", hover_color=t["selected"],
                                          command=self._toggle_archived, font=("Segoe UI", 12))
        self.archive_btn.pack(side="right", padx=2)

        # Multi-select action bar (hidden by default).  ms_slot stays packed
        # permanently so the bar can toggle without reordering pack slaves —
        # CTkScrollableFrame cannot be used as a pack ``before`` reference.
        self.ms_slot = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.ms_slot.pack(fill="x", padx=10)
        t = self._theme_config
        self.ms_bar = ctk.CTkFrame(self.ms_slot, fg_color=t["header"], corner_radius=8)
        self.ms_count = ctk.CTkLabel(self.ms_bar, text=tr("marwana_chat.selected_count", count=0),
                                     text_color=t["text"], font=("Segoe UI", 10))
        self.ms_count.pack(side="left", padx=8)
        ib = {"height": 24, "fg_color": "transparent", "hover_color": t["selected"],
              "text_color": t["text"], "font": ("Segoe UI", 10)}
        ctk.CTkButton(self.ms_bar, text="📦", width=30, command=self._bulk_archive, **ib).pack(side="right", padx=2)
        ctk.CTkButton(self.ms_bar, text="🗑", width=30, command=self._bulk_delete, **ib).pack(side="right", padx=2)
        ctk.CTkButton(self.ms_bar, text="✕", width=30, command=self._toggle_multiselect, **ib).pack(side="right", padx=2)

        # Session list
        self.session_list = ctk.CTkScrollableFrame(
            self.sidebar, fg_color="transparent",
            scrollbar_button_color=t["selected"],
            scrollbar_button_hover_color=t["header"])
        self.session_list.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        # Sidebar bottom
        bottom_bar = ctk.CTkFrame(self.sidebar, fg_color="transparent", height=38)
        bottom_bar.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkLabel(bottom_bar, text=tr("marwana_chat.local_private"),
                      text_color=t["muted"], font=("Segoe UI", 9)).pack(side="left")
        ctk.CTkButton(bottom_bar, text="⌨", width=28, height=24, fg_color="transparent",
                       hover_color=t["selected"], command=self._show_shortcuts_help,
                       font=("Segoe UI", 12)).pack(side="right")

        # ── Center Chat Area ──
        center = ctk.CTkFrame(body, fg_color=t["bg"], corner_radius=0)
        center.pack(side="left", fill="both", expand=True)

        # Header bar
        header = ctk.CTkFrame(center, fg_color=t["header"], height=50, corner_radius=0)
        header.pack(fill="x")
        header.pack_propagate(False)
        self.title = ctk.CTkLabel(header, text=tr("marwana_chat.new_chat"), font=("Segoe UI", 16, "bold"),
                                   text_color=t["text"])
        self.title.pack(side="left", padx=16, pady=8)
        self.connection = ctk.CTkLabel(header, text="", text_color=t["muted"],
                                        font=("Segoe UI", 10))
        self.connection.pack(side="left", padx=8)

        # Header action buttons (right side) — alleen de veelgebruikte;
        # Export/Hernoem enz. leven in het ⋯-menu.
        btn_cfg = {"fg_color": "transparent", "hover_color": t["selected"],
                   "text_color": t["muted"], "font": ("Segoe UI", 11), "height": 30}
        ctk.CTkButton(header, text="⋯", width=32, command=self._show_chat_menu, **btn_cfg).pack(side="right", padx=4)
        self.fav_btn = ctk.CTkButton(header, text="☆", width=32, command=self.toggle_favorite, **btn_cfg)
        self.fav_btn.pack(side="right", padx=2)
        self.pin_btn = ctk.CTkButton(header, text="📌", width=32, command=self.toggle_pin, **btn_cfg)
        self.pin_btn.pack(side="right", padx=2)

        # In-transcript search bar (hidden until Ctrl+F / ⋯ menu)
        t = self._theme_config
        self.search_bar = ctk.CTkFrame(center, fg_color=t["header"], height=34, corner_radius=0)
        self.search_entry = ctk.CTkEntry(self.search_bar, placeholder_text=tr("marwana_chat.search_in_chat"),
                                         height=26, fg_color=t["input_bg"], border_width=0,
                                         font=(t["font_family"], t["font_size"]))
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(10, 6), pady=4)
        try:
            from core import text_limits
            text_limits.guard_paste(self.search_entry, "search")
        except Exception:
            pass
        self.search_entry.bind("<Return>", lambda _e: self._search_step(1))
        self.search_entry.bind("<Shift-Return>", lambda _e: self._search_step(-1))
        self.search_entry.bind("<Escape>", lambda _e: self._toggle_transcript_search())
        self.search_count = ctk.CTkLabel(self.search_bar, text="", text_color=t["muted"],
                                         font=("Segoe UI", 10), width=70)
        self.search_count.pack(side="left")
        sib = {"width": 26, "height": 24, "fg_color": "transparent",
               "hover_color": t["selected"], "text_color": t["text"], "font": ("Segoe UI", 10)}
        ctk.CTkButton(self.search_bar, text="↑", command=lambda: self._search_step(-1), **sib).pack(side="left", padx=1)
        ctk.CTkButton(self.search_bar, text="↓", command=lambda: self._search_step(1), **sib).pack(side="left", padx=1)
        ctk.CTkButton(self.search_bar, text="✕", command=self._toggle_transcript_search, **sib).pack(side="left", padx=(1, 8))
        self.search_bar.pack_forget()
        self._search_matches: list[str] = []
        self._search_pos = -1

        # Messages area
        self.messages = ctk.CTkTextbox(center, fg_color=t["chat_bg"], text_color=t["text"],
                                        font=(t["font_family"], t["font_size"]), wrap="word",
                                        scrollbar_button_color=t["selected"],
                                        scrollbar_button_hover_color=t["header"])
        self.messages.pack(fill="both", expand=True, padx=0, pady=0)
        self.messages.configure(state="disabled")
        # Selectie/cursor in thema-accent i.p.v. fellblauw
        try:
            self.messages._textbox.configure(
                selectbackground=t.get("accent", "#3D5A80"),
                selectforeground="#0B0F14",
                inactiveselectbackground="#22303F")
        except Exception:
            pass

        # Meta row: diagnostics (left) + variant navigation + reactions (right)
        meta_row = ctk.CTkFrame(center, fg_color="transparent")
        meta_row.pack(fill="x", padx=16, pady=(0, 4))
        self.diagnostics = ctk.CTkLabel(meta_row, text="", text_color=t["muted"],
                                         font=("Segoe UI", 10), anchor="w")
        self.diagnostics.pack(side="left", fill="x", expand=True)
        self.quality_label = ctk.CTkLabel(meta_row, text="", text_color=t["muted"],
                                           font=("Segoe UI", 10), anchor="e",
                                           cursor="hand2")
        self.quality_label.pack(side="left", padx=(8, 4))
        self.quality_label.bind("<Button-1>", lambda _e: self._show_quality_report())
        self.variant_frame = ctk.CTkFrame(meta_row, fg_color="transparent")
        self.variant_frame.pack(side="right", padx=(8, 0))
        self.react_frame = ctk.CTkFrame(meta_row, fg_color="transparent")
        self.react_frame.pack(side="right")

        # Attachment bar (hidden by default)
        self.attachment_bar = ctk.CTkFrame(center, fg_color=t["header"], height=32, corner_radius=6)
        self._attachment_labels: list[ctk.CTkLabel] = []

        # Model bar: provider + modus + cloud-model in één nette rij
        # direct boven de composer — alle modelkeuzes op één plek.
        model_bar = ctk.CTkFrame(center, fg_color="transparent")
        model_bar.pack(fill="x", padx=16, pady=(0, 6))
        # G3.5.2: provider selector — writes ai.provider_mode direct,
        # dezelfde bron als Instellingen. "Cloud" = cloud_only.
        self.provider_var = ctk.StringVar(
            value=self._provider_choice_label())
        self.provider_menu = ctk.CTkOptionMenu(
            model_bar, values=["Lokaal", "Cloud", "Automatisch"],
            variable=self.provider_var, width=112, height=26,
            command=self._on_provider_pick)
        self.provider_menu.pack(side="left", padx=(0, 4))
        self.mode = ctk.CTkOptionMenu(model_bar, values=["Balanced+ Mode"],
                                       width=135, height=26,
                                       command=self.mode_changed)
        self.mode.pack(side="left", padx=(0, 4))
        # G3.5.2: cloud model picker — zichtbaar voor Cloud & Automatisch.
        self.cloud_model_var = ctk.StringVar(value="")
        self.cloud_model_menu = ctk.CTkOptionMenu(
            model_bar, values=["— geen —"],
            variable=self.cloud_model_var, width=150, height=26,
            command=self._on_cloud_model_pick)
        self.cloud_model_menu.pack(side="left", padx=(0, 4))
        self._cloud_model_names = {}
        self._cloud_discovered = None
        self._cloud_models_requested = False
        self._actual_provider = None
        self._sync_selector_state()
        # Compact provider-indicator — toont de GESELECTEERDE route;
        # de echte provider per request staat in de statusregel.
        self.provider_badge = ctk.CTkLabel(
            model_bar, text="", font=("Segoe UI", 9),
            text_color=t["muted"], anchor="e")
        self.provider_badge.pack(side="right")
        self._update_provider_badge()

        # Compose area
        compose = ctk.CTkFrame(center, fg_color="transparent")
        compose.pack(fill="x", padx=16, pady=(0, 10))

        # Prompt-template chips: click inserts a ready-made prompt phrase
        self.chip_row = ctk.CTkFrame(compose, fg_color="transparent")
        self.chip_row.pack(fill="x", pady=(0, 4))
        chip_cfg = {"height": 20, "fg_color": t["input_bg"],
                    "hover_color": t["selected"], "text_color": t["muted"],
                    "font": ("Segoe UI", 9)}
        for label, phrase in PROMPT_TEMPLATES:
            ctk.CTkButton(self.chip_row, text=label,
                          command=lambda p=phrase: self._insert_template(p),
                          **chip_cfg).pack(side="left", padx=(0, 4))

        # Input card: iconenrij + textbox + onderbalk (hint + Verzenden/Stop)
        input_frame = ctk.CTkFrame(compose, fg_color=t["input_bg"], corner_radius=12)
        input_frame.pack(fill="both", expand=True)

        input_btns = ctk.CTkFrame(input_frame, fg_color="transparent", height=28)
        input_btns.pack(fill="x", padx=8, pady=(6, 0))
        ibtn_cfg = {"width": 26, "height": 24, "fg_color": "transparent",
                    "hover_color": t["selected"], "font": ("Segoe UI", 12)}
        ctk.CTkButton(input_btns, text="📎", command=self._attach_file, **ibtn_cfg).pack(side="left", padx=1)
        ctk.CTkButton(input_btns, text="😊", command=self._open_emoji_picker, **ibtn_cfg).pack(side="left", padx=1)
        ctk.CTkButton(input_btns, text="fx", command=self._open_math_input,
                      **ibtn_cfg).pack(side="left", padx=1)
        # G3.5: explicit per-message "prefer cloud" toggle — only ever
        # honoured when every consent/budget/key gate also passes.
        self.cloud_btn = ctk.CTkButton(
            input_btns, text="☁", command=self._toggle_prefer_cloud,
            **ibtn_cfg)
        self.cloud_btn.pack(side="left", padx=1)

        self.input = ctk.CTkTextbox(input_frame, height=68, fg_color="transparent",
                                     text_color=t["text"], wrap="word", border_width=0,
                                     font=(t["font_family"], t["font_size"]),
                                     scrollbar_button_color=t["selected"],
                                     scrollbar_button_hover_color=t["header"])
        self.input.pack(fill="both", expand=True, padx=8, pady=(0, 4))
        try:
            self.input._textbox.configure(
                selectbackground=t.get("accent", "#3D5A80"),
                selectforeground="#0B0F14",
                inactiveselectbackground="#22303F",
                insertbackground=t["text"])
        except Exception:
            pass
        # M6-6: composer auto-grow (68px min → 220px max, daarna scroll)
        self._input_height_px = 68
        self._input_autogrow_job = None
        self.input.bind("<KeyRelease>", lambda _e: self._schedule_input_autogrow())
        self.input.bind("<Control-v>", lambda _e: self.window.after(
            60, self._schedule_input_autogrow))
        # M6-6: per-bericht contextmenu (rechtermuisklik op transcript)
        try:
            raw_text = getattr(self.messages, "_textbox", self.messages)
            raw_text.bind("<Button-3>", self._on_messages_context)
            # Klikbare welkomst-voorstellen + hover-actiebalk
            raw_text.bind("<Motion>", self._on_transcript_motion)
            raw_text.bind("<Leave>", lambda _e: self._hover_bar_hide())
            raw_text.bind("<Button-1>", self._on_transcript_click)
        except Exception:
            pass

        # Bind enter/shift+enter
        self.input.bind("<Return>", self._handle_enter)
        self.input.bind("<Shift-Return>", self._handle_shift_enter)
        # Prompt-geschiedenis: pijl-omhoog/-omlaag in de composer
        self.input.bind("<Up>", lambda e: self._prompt_history_nav(e, -1))
        self.input.bind("<Down>", lambda e: self._prompt_history_nav(e, 1))
        try:
            from core import text_limits
            text_limits.guard_paste(self.input, "ai_prompt")
        except Exception:
            pass

        # Onderbalk in de composer: subtiele hint links, acties rechts.
        bottom_row = ctk.CTkFrame(input_frame, fg_color="transparent", height=32)
        bottom_row.pack(fill="x", padx=8, pady=(0, 6))
        ctk.CTkLabel(bottom_row, text=tr("marwana_chat.ctrl_enter_send"),
                     text_color=t["muted"], font=("Segoe UI", 9)
                     ).pack(side="left")
        self.send_button = primary(bottom_row, "Versturen ➤", self.send,
                                   width=118, height=30)
        self.send_button.pack(side="right")
        self.stop_button = ctk.CTkButton(bottom_row, text=tr("marwana_chat.stop"), width=76, height=30,
                                          state="disabled", command=self.stop,
                                          fg_color="#4D3035", hover_color="#69363E")
        self.stop_button.pack(side="right", padx=(0, 4))

    # ─── Keyboard Shortcuts ───────────────────────────────────────────────

    def _bind_shortcuts(self):
        shortcuts = DEFAULT_SHORTCUTS
        self.window.bind(shortcuts["new_chat"], lambda _e: self.create_session())
        self.window.bind(shortcuts["search"], lambda _e: self._toggle_transcript_search())
        self.window.bind(shortcuts["export"], lambda _e: self.export())
        self.window.bind(shortcuts["stop"], lambda _e: self._handle_escape())
        self.window.bind(shortcuts["copy_answer"], lambda _e: self._copy_last_answer())
        self.window.bind(shortcuts["regenerate"], lambda _e: self._regenerate_last())
        self.window.bind(shortcuts["settings"], lambda _e: self._open_settings())
        self.window.bind(shortcuts["shortcuts_help"], lambda _e: self._show_shortcuts_help())

    # ─── M6-6: composer auto-grow + per-bericht contextmenu ───────────────

    def _schedule_input_autogrow(self):
        job = getattr(self, "_input_autogrow_job", None)
        if job is not None:
            try:
                self.window.after_cancel(job)
            except Exception:
                pass
        try:
            self._input_autogrow_job = self.window.after(
                60, self._auto_grow_input)
        except Exception:
            pass

    def _auto_grow_input(self):
        """Pas composer-hoogte aan inhoud aan: 68px min → 220px max.

        Boven de max krijgt de CTkTextbox interne scroll (tk.Text
        scrollt automatisch mee bij invoegen). Tekst blijft altijd
        behouden; Enter/Shift+Enter-shortcuts ongewijzigd."""
        self._input_autogrow_job = None
        try:
            tb = getattr(self.input, "_textbox", self.input)
            lines = int(tb.count("1.0", "end", "displaylines")[0] or 1)
            try:
                import tkinter.font as tkfont
                f = tkfont.Font(font=tb.cget("font"))
                line_h = f.metrics("linespace") or 18
            except Exception:
                line_h = 20
            desired = min(220, max(68, lines * line_h + 18))
            if abs(desired - getattr(self, "_input_height_px", 68)) > 4:
                self._input_height_px = desired
                self.input.configure(height=int(desired))
        except Exception:
            pass

    def _on_messages_context(self, event):
        """Rechtermuisklik op transcript → kopieer-/LaTeX-acties."""
        try:
            text = getattr(self.messages, "_textbox", self.messages)
            idx = text.index(f"@{event.x},{event.y}")
        except Exception:
            return
        # M6-6 Fase 3: klik binnen een gerenderde formule → dedicated
        # formule-acties (LaTeX-bron exact, leesbaar, MathLive-bewerking).
        math_src = self._math_source_at(text, idx)
        if math_src is not None:
            self._show_math_context(event, math_src)
            return
        contents = getattr(text, "_msg_contents", []) or []
        target = None  # (tag_index, role)
        for i, content in enumerate(contents):
            for tag in (f"msguser_{i}", f"msgasst_{i}"):
                try:
                    rng = text.tag_ranges(tag)
                except Exception:
                    rng = ()
                if len(rng) == 2 and \
                        text.compare(idx, ">=", rng[0]) and \
                        text.compare(idx, "<", rng[1]):
                    target = (i, "assistant" if tag.startswith("msgasst")
                              else "user")
                    break
            if target:
                break
        menu = tk.Menu(self.window, tearoff=0)
        if target:
            i, role = target
            content = contents[i]
            menu.add_command(
                label=tr("marwana_chat.copy_message"),
                command=lambda c=content: self._ctx_copy(c))
            if role == "assistant":
                latex = self._extract_latex_sources(content)
                menu.add_command(
                    label=tr("marwana_chat.copy_formulas"),
                    command=lambda l=latex: self._ctx_copy(
                        "\n".join(l) if l else content),
                    state="normal" if latex else "disabled")
        else:
            menu.add_command(
                label=tr("marwana_chat.copy_last_answer"),
                command=self._copy_last_answer)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _math_source_at(self, text, idx):
        """LaTeX-bron van de mathsrc_N-tag op idx, of None."""
        try:
            srcs = getattr(text, "_math_sources", None) or []
            for tag in text.tag_names():
                if not tag.startswith("mathsrc_"):
                    continue
                rng = text.tag_ranges(tag)
                if len(rng) == 2 and \
                        text.compare(idx, ">=", rng[0]) and \
                        text.compare(idx, "<", rng[1]):
                    n = int(tag[len("mathsrc_"):])
                    if 0 <= n < len(srcs):
                        return srcs[n]
        except Exception:
            pass
        return None

    def _show_math_context(self, event, latex: str):
        from ui.chat_formatting import latex_to_readable
        menu = tk.Menu(self.window, tearoff=0)
        menu.add_command(
            label=tr("marwana_chat.copy_formula"),
            command=lambda: self._ctx_copy(latex))
        try:
            readable = latex_to_readable(latex,
                                         is_display="\\[" in latex or "$$" in latex)
        except Exception:
            readable = ""
        menu.add_command(
            label=tr("marwana_chat.copy_readable"),
            command=lambda: self._ctx_copy(readable or latex),
            state="normal" if readable else "disabled")
        menu.add_separator()
        menu.add_command(
            label=tr("marwana_chat.edit_mathlive"),
            command=lambda: self._open_math_editor_latex(latex))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _ctx_copy(self, text):
        try:
            self.window.clipboard_clear()
            self.window.clipboard_append(text)
        except Exception:
            pass

    # ─── Hover-actiebalk per bericht ──────────────────────────────────────

    def _on_transcript_click(self, event):
        """Klik in het transcript: hover-balk sluiten én
        welkomst-voorstellen detecteren (tag-binds worden op een
        disabled Text niet afgevuurd — daarom op widget-niveau)."""
        self._hover_bar_hide()
        try:
            text = self.messages._textbox
            idx = text.index(f"@{event.x},{event.y}")
            for tag in text.tag_names(idx):
                if not tag.startswith("welcome_s"):
                    continue
                suffix = tag[len("welcome_s"):]
                if not suffix.isdigit():
                    continue
                phrases = getattr(text, "_welcome_phrases", ()) or ()
                i = int(suffix)
                if 0 <= i < len(phrases):
                    self._insert_template(phrases[i])
                return
        except Exception:
            pass

    def _msg_target_at(self, text, idx):
        """(berichtindex, rol) van het transcriptbericht dat ``idx``
        bevat, of None. Gebruikt de msguser_N/msgasst_N-tags."""
        contents = getattr(text, "_msg_contents", []) or []
        for i in range(len(contents)):
            for tag in (f"msguser_{i}", f"msgasst_{i}"):
                try:
                    rng = text.tag_ranges(tag)
                except Exception:
                    rng = ()
                if len(rng) == 2 and \
                        text.compare(idx, ">=", rng[0]) and \
                        text.compare(idx, "<", rng[1]):
                    return i, ("assistant"
                               if tag.startswith("msgasst") else "user")
        return None

    def _on_transcript_motion(self, event):
        """<Motion> op het transcript → debounce de hover-actiebalk."""
        job = getattr(self, "_hover_job", None)
        if job is not None:
            try:
                self.window.after_cancel(job)
            except Exception:
                pass
        self._hover_job = self.window.after(
            90, lambda: self._hover_bar_at(event.x, event.y))

    def _hover_bar_at(self, x: int, y: int):
        """Bepaal welk bericht onder de muis ligt en toon de balk."""
        self._hover_job = None
        try:
            text = self.messages._textbox
            idx = text.index(f"@{x},{y}")
        except Exception:
            self._hover_bar_hide()
            return
        # binnen een formule → geen berichtacties
        if self._math_source_at(text, idx) is not None:
            self._hover_bar_hide()
            return
        target = self._msg_target_at(text, idx)
        if not target:
            self._hover_bar_hide()
            return
        self._hover_bar_show(text, idx, target[0], target[1])

    def _hover_bar_show(self, text, idx, msg_i: int, role: str):
        """Klein zwevend paneeltje boven het bericht: kopiëren,
        hergenereren (laatste assistant) en reacties."""
        msgs = (self.session or {}).get("messages", [])
        if msg_i >= len(msgs):
            self._hover_bar_hide()
            return
        content = msgs[msg_i].get("content", "")
        last_asst_idx = -1
        for j, m in enumerate(msgs):
            if m.get("role") == "assistant":
                last_asst_idx = j
        is_last_asst = (role == "assistant" and msg_i == last_asst_idx)

        bar = getattr(self, "_hover_win", None)
        if bar is None:
            bar = tk.Toplevel(self.window)
            bar.overrideredirect(True)
            bar.attributes("-topmost", True)
            bar.withdraw()
            self._hover_win = bar
        for ch in bar.winfo_children():
            ch.destroy()
        t = self._theme_config
        fr = tk.Frame(bar, bg=t["header"], bd=0, highlightthickness=1,
                      highlightbackground=t["selected"])
        fr.pack()

        def _btn(label, cmd):
            b = tk.Button(fr, text=label, command=cmd,
                          bg=t["header"], fg=t["text"],
                          activebackground=t["selected"],
                          activeforeground=t["text"],
                          relief="flat", bd=0, padx=8, pady=2,
                          font=("Segoe UI", 9), cursor="hand2")
            b.pack(side="left", padx=2, pady=2)
            return b

        _btn(tr("marwana_chat.hover_copy"),
             lambda: (self._ctx_copy(content), self._hover_bar_hide()))
        if is_last_asst and not self.sending:
            _btn(tr("marwana_chat.hover_regen"),
                 lambda: (self._regenerate_last(),
                          self._hover_bar_hide()))
            active = set(msgs[msg_i].get("reactions", []))
            for emo in ("👍", "👎"):
                mark = "●" if emo in active else "○"
                _btn(mark + emo,
                     lambda e=emo: (self._toggle_reaction(e),
                                    self._hover_bar_hide()))
        try:
            bbox = text.bbox(idx)
        except Exception:
            bbox = None
        if not bbox:
            self._hover_bar_hide()
            return
        x0 = text.winfo_rootx() + int(bbox[0])
        y0 = text.winfo_rooty() + int(bbox[1])
        bar.geometry(f"+{x0}+{max(0, y0 - 30)}")
        bar.deiconify()

    def _hover_bar_hide(self):
        win = getattr(self, "_hover_win", None)
        if win is not None:
            try:
                win.withdraw()
            except Exception:
                pass

    @staticmethod
    def _extract_latex_sources(content: str) -> list:
        """Alle $…$ / $$…$$ / (…​) / […​] formules als LaTeX-bron."""
        import re as _re
        out = []
        for m in _re.finditer(
                r"\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|"
                r"\\\(([\s\S]+?)\\\)|\$([^$\n]+?)\$", content or ""):
            src = next(g for g in m.groups() if g is not None).strip()
            if src:
                out.append(src)
        return out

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
        if self._popup_open:
            return
        if self.sending:
            self.stop()

    def _track_popup(self, popup):
        """Count open transient windows so Escape doesn't stop generation behind them."""
        self._popup_open += 1
        popup.bind("<Destroy>", lambda _e: setattr(self, "_popup_open", max(0, self._popup_open - 1)), add="+")

    # ─── Runtime & Model ──────────────────────────────────────────────────

    def refresh_runtime(self):
        available, models, message = ollama_status()
        modes = available_model_modes(models)
        labels = []
        unavailable = set()
        for mode in modes:
            lbl = mode["name"]
            if not mode["available"]:
                lbl += tr("marwana_chat.mode_missing")
                unavailable.add(lbl)
            if mode.get("vision") and mode["available"]:
                lbl += tr("marwana_chat.mode_vision")
            labels.append(lbl)
        self.mode.configure(values=labels)
        config = load_config().get("ai", {})
        selected = config.get("last_mode", "Balanced+ Mode")
        current = next((l for l in labels if l.startswith(selected) and l not in unavailable),
                        next((l for l in labels if l not in unavailable), labels[0] if labels else ""))
        if current:
            self.mode.set(current)
            self.mode_changed(current)
        self.connection.configure(
            text=("● " + message), text_color=CYAN if available else "#D99A9A"
        )
        self.send_button.configure(
            state="normal" if available and current and current not in unavailable else "disabled"
        )

    def mode_changed(self, displayed):
        name = displayed.split(" ·")[0]
        mode = resolve_model_mode(name)
        if not mode:
            return
        # No explicit unload here: switching modes back and forth would force a
        # full model reload each time. Ollama's keep_alive expires idle models.
        self._active_model = mode["model"]
        config = load_config()
        if config.get("ai", {}).get("last_mode") != name:
            config.setdefault("ai", {})["last_mode"] = name
            save_config(config)
        self.connection.configure(
            text=f"{name} · {mode['model']}", text_color=CYAN if mode["available"] else "#D99A9A"
        )

    # ─── Diagnostics ──────────────────────────────────────────────────────

    def show_diagnostics(self):
        if not self._theme_config.get("show_diagnostics", True):
            self.diagnostics.configure(text="")
            return

        data = self._diagnostics or latest_chat_diagnostics(self._active_model)
        if not data:
            self.diagnostics.configure(text="")
            return

        if data.get("prompt_tokens") == 0 and data.get("backend") == tr("marwanai.engine.backend_local"):
            self.diagnostics.configure(
                text=tr("marwana_chat.diag_social")
            )
            return

        prompt = data.get("prompt_tokens") or f"~{data.get('estimated_prompt_tokens', '?')}"
        speed = data.get("generation_tokens_per_second")
        speed_text = f"{speed} tok/s" if speed is not None else "—"
        first = data.get("time_to_first_token_seconds")
        first_text = f"{first}s" if first is not None else "—"
        think_s = data.get("thinking_seconds")
        think_text = tr("marwana_chat.diag_think", s=think_s) if think_s is not None else ""

        diag = (f"{data.get('model', '')} · context {data.get('context_size', '?')} · "
                f"prompt {prompt} tokens · TTFT {first_text}{think_text} · {speed_text}")

        # G3.5: compact provider badge — cloud usage is always visible.
        prov = data.get("provider")
        if prov == "gemini":
            diag = f"☁ Gemini{(' · ' + data['provider_model']) if data.get('provider_model') else ''} · " + diag
        elif data.get("provider_fallback"):
            diag = "↻ " + diag

        if data.get("math_verifier"):
            diag += f" · {data.get('math_verifier')}"

        # G4.2: compact task label — only when it adds information.
        _task = data.get("math_task") or data.get("task_type")
        if _task and _task not in ("general_chat", "unknown"):
            diag += f" · {_task}"

        if self.session and self.session.get("digest"):
            diag += tr("marwana_chat.diag_digest")

        self.diagnostics.configure(text=diag)

    def _rebuild_ui(self):
        """Rebuild all widgets so theme/font changes apply everywhere, not just the transcript."""
        clear_window_content(self.window)
        self._build()
        self.refresh_runtime()
        self.refresh_sessions()
        self._update_attachment_bar()
        self._sync_generation_ui()
        if self.session:
            render_transcript(self.messages._textbox, self.session.get("messages", []), self._theme_config)
        self._restore_active_gen_tail()
        self._update_variant_nav()
        self._update_reaction_bar()
        self._update_quality_ui()

    # ─── Settings Panel ───────────────────────────────────────────────────

    def _open_settings(self):
        settings_win = ctk.CTkToplevel(self.window)
        settings_win.title(tr("marwana_chat.settings_title"))
        settings_win.geometry(clamp_geometry_to_work_area(settings_win, "560x620"))
        settings_win.configure(fg_color=self._theme_config["sidebar"])
        settings_win.attributes("-topmost", True)
        from ui.motion import animate_popup; animate_popup(settings_win)
        settings_win.transient(self.window)
        self._track_popup(settings_win)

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
            config["chat"]["theme"] = theme_key_var.get()
            config["chat"]["font_size"] = int(font_size_var.get())
            config["chat"]["code_font_size"] = int(code_size_var.get())
            config["chat"]["show_timestamps"] = bool(timestamps_var.get())
            config["chat"]["code_line_numbers"] = bool(lineno_var.get())
            config["chat"]["compact_messages"] = bool(compact_var.get())
            config["chat"]["auto_scroll"] = bool(scroll_var.get())
            config["chat"]["confirm_delete"] = bool(confirm_var.get())
            config["chat"]["enter_sends"] = bool(enter_var.get())
            config["chat"]["math_rendering"] = bool(math_var.get())
            config["chat"]["emoji_display"] = bool(emoji_var.get())
            config["chat"]["show_diagnostics"] = bool(diag_var.get())
            config.setdefault("ai", {})["quality_checks"] = bool(qa_var.get())
            try:
                config["ai"]["max_review_rounds"] = max(0, min(2, int(rounds_var.get())))
            except (TypeError, ValueError):
                config["ai"]["max_review_rounds"] = 1
            save_config(config)
            self._theme_config = self._load_theme_config()
            settings_win.destroy()
            self._rebuild_ui()
            self.connection.configure(text=tr("marwana_chat.settings_saved"), text_color=CYAN)

        # ── Thema ──
        section(tr("marwana_chat.sec_theme"))
        theme_labels = {k: v["label"] for k, v in THEMES.items()}
        label_to_key = {v: k for k, v in theme_labels.items()}
        current_theme = chat_cfg.get("theme", "scientific_dark")
        theme_var = ctk.StringVar(value=theme_labels.get(current_theme, current_theme))
        theme_key_var = ctk.StringVar(value=current_theme)

        def _theme_changed(label):
            theme_key_var.set(label_to_key.get(label, label))

        setting_row(tr("marwana_chat.set_theme"), lambda p: ctk.CTkOptionMenu(p, values=list(theme_labels.values()),
                                                         variable=theme_var, width=180,
                                                         command=_theme_changed))

        # ── Weergave ──
        section(tr("marwana_chat.sec_display"))
        font_size_var = ctk.StringVar(value=str(chat_cfg.get("font_size", 13)))
        setting_row(tr("marwana_chat.set_font_size"), lambda p: ctk.CTkOptionMenu(p, values=["11", "12", "13", "14", "15", "16"],
                                                                   variable=font_size_var, width=100))

        code_size_var = ctk.StringVar(value=str(chat_cfg.get("code_font_size", 11)))
        setting_row(tr("marwana_chat.set_code_size"), lambda p: ctk.CTkOptionMenu(p, values=["9", "10", "11", "12", "13", "14"],
                                                                        variable=code_size_var, width=100))

        timestamps_var = ctk.IntVar(value=1 if chat_cfg.get("show_timestamps", True) else 0)
        setting_row(tr("marwana_chat.set_timestamps"), lambda p: ctk.CTkSwitch(p, text="", variable=timestamps_var, onvalue=1, offvalue=0))

        lineno_var = ctk.IntVar(value=1 if chat_cfg.get("code_line_numbers", True) else 0)
        setting_row(tr("marwana_chat.set_line_numbers"), lambda p: ctk.CTkSwitch(p, text="", variable=lineno_var, onvalue=1, offvalue=0))

        compact_var = ctk.IntVar(value=1 if chat_cfg.get("compact_messages", False) else 0)
        setting_row(tr("marwana_chat.set_compact"), lambda p: ctk.CTkSwitch(p, text="", variable=compact_var, onvalue=1, offvalue=0))

        math_var = ctk.IntVar(value=1 if chat_cfg.get("math_rendering", True) else 0)
        setting_row(tr("marwana_chat.set_math"), lambda p: ctk.CTkSwitch(p, text="", variable=math_var, onvalue=1, offvalue=0))

        emoji_var = ctk.IntVar(value=1 if chat_cfg.get("emoji_display", True) else 0)
        setting_row(tr("marwana_chat.set_emoji"), lambda p: ctk.CTkSwitch(p, text="", variable=emoji_var, onvalue=1, offvalue=0))

        diag_var = ctk.IntVar(value=1 if chat_cfg.get("show_diagnostics", True) else 0)
        setting_row(tr("marwana_chat.set_diagnostics"), lambda p: ctk.CTkSwitch(p, text="", variable=diag_var, onvalue=1, offvalue=0))

        # ── Gedrag ──
        section(tr("marwana_chat.sec_behavior"))
        scroll_var = ctk.IntVar(value=1 if chat_cfg.get("auto_scroll", True) else 0)
        setting_row(tr("marwana_chat.set_autoscroll"), lambda p: ctk.CTkSwitch(p, text="", variable=scroll_var, onvalue=1, offvalue=0))

        confirm_var = ctk.IntVar(value=1 if chat_cfg.get("confirm_delete", True) else 0)
        setting_row(tr("marwana_chat.set_confirm_delete"), lambda p: ctk.CTkSwitch(p, text="", variable=confirm_var, onvalue=1, offvalue=0))

        enter_var = ctk.IntVar(value=1 if chat_cfg.get("enter_sends", False) else 0)
        setting_row(tr("marwana_chat.set_enter_sends"), lambda p: ctk.CTkSwitch(p, text="", variable=enter_var, onvalue=1, offvalue=0))

        # ── Kwaliteitscontrole ──
        section(tr("marwana_chat.sec_quality"))
        ai_cfg = config.get("ai", {})
        qa_var = ctk.IntVar(value=1 if ai_cfg.get("quality_checks", True) else 0)
        setting_row(tr("marwana_chat.set_qa"), lambda p: ctk.CTkSwitch(p, text="", variable=qa_var, onvalue=1, offvalue=0))
        rounds_var = ctk.StringVar(value=str(ai_cfg.get("max_review_rounds", 1)))
        setting_row(tr("marwana_chat.set_rounds"), lambda p: ctk.CTkOptionMenu(
            p, values=["0", "1", "2"], variable=rounds_var, width=80))

        # ── Geheugen ──
        section(tr("marwana_chat.sec_memory"))
        from core.ai_lab import load_user_memory, forget_memory
        memories = load_user_memory()
        if not memories:
            ctk.CTkLabel(content, text=tr("marwana_chat.no_memories"),
                          text_color=t["muted"], font=("Segoe UI", 10),
                          wraplength=460, justify="left").pack(anchor="w", pady=2)
        else:
            mem_box = ctk.CTkScrollableFrame(content, fg_color=t["input_bg"], height=120)
            mem_box.pack(fill="x", pady=4)
            for i, fact in enumerate(memories, 1):
                row = ctk.CTkFrame(mem_box, fg_color="transparent")
                row.pack(fill="x", padx=6, pady=2)
                ctk.CTkLabel(row, text=f"{i}. {fact}", text_color=t["text"],
                              font=("Segoe UI", 10), anchor="w",
                              wraplength=360, justify="left").pack(side="left", fill="x", expand=True)
                ctk.CTkButton(row, text="✕", width=24, height=22,
                              fg_color="transparent", hover_color="#4D3035",
                              text_color="#D99A9A", font=("Segoe UI", 10),
                              command=lambda idx=i: self._forget_memory_from_settings(idx, settings_win)).pack(side="right")
            def wipe_memory():
                if messagebox.askyesno(tr("marwana_chat.clear_memory_title"),
                                       tr("marwana_chat.wipe_confirm"),
                                       parent=settings_win):
                    forget_memory("alles")
                    settings_win.destroy()
                    self._open_settings()
            ctk.CTkButton(content, text=tr("marwana_chat.clear_all_memories"), width=200, height=28,
                          fg_color="#4D3035", hover_color="#69363E",
                          command=wipe_memory).pack(anchor="w", pady=(4, 0))

        # ── Buttons ──
        btn_row = ctk.CTkFrame(content, fg_color="transparent")
        btn_row.pack(fill="x", pady=(20, 0))
        primary(btn_row, tr("marwana_chat.save_apply"), save_and_apply, width=180).pack(side="left")
        ctk.CTkButton(btn_row, text=tr("marwana_chat.cancel"), width=100, fg_color="transparent",
                       hover_color=PANEL_ACTIVE, command=settings_win.destroy).pack(side="right")

    def _forget_memory_from_settings(self, index: int, settings_win):
        from core.ai_lab import forget_memory
        forget_memory(str(index))
        settings_win.destroy()
        self._open_settings()

    # ─── Shortcuts Help ───────────────────────────────────────────────────

    def _show_shortcuts_help(self):
        help_win = ctk.CTkToplevel(self.window)
        help_win.title(tr("marwana_chat.shortcuts_title"))
        help_win.geometry(clamp_geometry_to_work_area(help_win, "420x400"))
        help_win.configure(fg_color=self._theme_config["sidebar"])
        help_win.attributes("-topmost", True)
        from ui.motion import animate_popup; animate_popup(help_win)
        help_win.transient(self.window)
        self._track_popup(help_win)

        t = self._theme_config
        ctk.CTkLabel(help_win, text=tr("marwana_chat.shortcuts_title"), font=("Segoe UI", 16, "bold"),
                      text_color=CYAN).pack(pady=(16, 12))

        shortcuts = [
            ("Ctrl+N", tr("marwana_chat.new_chat")),
            ("Ctrl+F", tr("marwana_chat.sc_search")),
            ("Ctrl+Shift+S", tr("marwana_chat.sc_export")),
            ("Ctrl+Enter / Shift+Enter", tr("marwana_chat.sc_send")),
            ("Escape", tr("marwana_chat.sc_stop")),
            ("Ctrl+Shift+C", tr("marwana_chat.sc_copy")),
            ("Ctrl+R", tr("marwana_chat.sc_regen")),
            ("Ctrl+,", tr("marwana_chat.sc_settings")),
            ("Ctrl+/", tr("marwana_chat.sc_help")),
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
        if getattr(self, "_quality_cancel", None) is not None:
            self._quality_cancel.set()
        if self.cancel_event:
            self.cancel_event.set()
        if self._poll_job:
            try:
                self.window.after_cancel(self._poll_job)
            except Exception:
                pass
        if self._search_job:
            try:
                self.window.after_cancel(self._search_job)
            except Exception:
                pass
        self.window.destroy()


def open_marwana_chat(app):
    from ui.beta_gate import ensure_beta_ack
    if not ensure_beta_ack("marwana_chat", parent=app):
        return None
    # R4f controlled migration: the WebView2 workspace is the default
    # UI (absent config key = migrated/new install). It runs as a child
    # process with a verified handshake; any startup failure falls back
    # to the classic Tkinter interface WITHOUT touching the stored
    # preference. "tk" remains an explicit, supported choice.
    try:
        from apps.marwanai_web import launcher as _mw_launch
        if _mw_launch.ui_engine_pref() == "web":
            # WP-UNIFIED-APP-EXPERIENCE-01: een lopende spawn+handshake
            # nooit dupliceren — de lopende launch toont het venster
            # zelf. return None = "niets te doen", géén Tk-fallback.
            if _mw_launch.launch_in_progress():
                return None
            proc = _mw_launch.start_web_workspace(app)
            if proc is not None:
                return proc
            _mw_launch.notify_fallback(app)
    except Exception:
        pass
    return MarwanaChat(app)
