"""ChatSessionsMixin — MarwanaChat-deelinterface.

Sessiebeheer: lijst, contextmenu, sorteren, archiveren, bulk-acties, import/export, menu.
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



class ChatSessionsMixin:

    # ─── Session Management ───────────────────────────────────────────────

    def refresh_sessions(self):
        # Auto-remove empty draft sessions; the currently open one is spared.
        cleanup_empty_sessions(exclude_id=self.session["id"] if self.session else None)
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
        for category in [tr("marwanai.session.cat_today"), tr("marwanai.session.cat_yesterday"), tr("marwanai.session.cat_week"), tr("marwanai.session.cat_month"), tr("marwanai.session.cat_earlier")]:
            items = grouped.get(category, [])
            if not items:
                continue

            # Category header
            ctk.CTkLabel(self.session_list, text=category, text_color=t["muted"],
                          font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x", padx=6, pady=(8, 2))

            for sess, preview in items:
                is_active = self.session and sess["id"] == self.session["id"]
                is_selected = sess["id"] in self._selected_session_ids
                base_bg = (t["selected"] if is_active
                           else (t["header"] if is_selected else "transparent"))

                # CTkFrame has no ``hover_color`` option.  Passing it causes
                # CustomTkinter to abort this refresh after the list has been
                # cleared, which made the sidebar appear empty.
                frame = ctk.CTkFrame(
                    self.session_list,
                    fg_color=base_bg,
                    corner_radius=8,
                    height=50,
                )
                frame.pack(fill="x", pady=1, padx=2)
                frame.pack_propagate(False)

                # Subtiele hover — ACTIVE en multi-select states blijven
                # onaangeroerd.
                def _hover_on(_e, f=frame, sid=sess["id"]):
                    if self._multi_select_mode or (
                            self.session and self.session.get("id") == sid):
                        return
                    try:
                        f.configure(fg_color=t["header"])
                    except Exception:
                        pass

                def _hover_off(_e, f=frame, sid=sess["id"]):
                    if self._multi_select_mode or (
                            self.session and self.session.get("id") == sid):
                        return
                    try:
                        f.configure(fg_color="transparent")
                    except Exception:
                        pass

                frame.bind("<Enter>", _hover_on)
                frame.bind("<Leave>", _hover_off)

                # Title row — actief gesprek krijgt accentkleur.
                title_text = ""
                if preview["is_pinned"]:
                    title_text += "📌 "
                if preview["is_favorite"]:
                    title_text += "★ "
                if preview["is_archived"]:
                    title_text += "📦 "
                title_text += sess.get("title") or tr("marwanai.session.new_chat")
                if len(title_text) > 32:
                    title_text = title_text[:30] + "…"

                label = ctk.CTkLabel(frame, text=title_text, anchor="w",
                                      text_color=(t.get("accent", CYAN)
                                                  if is_active else t["text"]),
                                      font=("Segoe UI", 11, "bold" if is_active else "normal"))
                label.pack(fill="x", padx=10, pady=(5, 0))

                # Preview snippet + count
                snippet = preview["last_snippet"] or tr("marwanai.session.empty_chat")
                count_text = (tr("marwanai.session.msg_one") if preview["message_count"] == 1 else tr("marwanai.session.msg_other", n=preview["message_count"]))
                sub = ctk.CTkLabel(frame, text=f"{snippet}  ·  {count_text}", anchor="w",
                                    text_color=t["muted"], font=("Segoe UI", 9))
                sub.pack(fill="x", padx=10, pady=(0, 5))

                # Click handlers
                sid = sess["id"]
                frame.bind("<Button-1>", lambda _e, i=sid: self._session_clicked(i))
                label.bind("<Button-1>", lambda _e, i=sid: self._session_clicked(i))
                sub.bind("<Button-1>", lambda _e, i=sid: self._session_clicked(i))
                # Hover ook op de child-labels (anders flikkert het frame).
                for w in (label, sub):
                    w.bind("<Enter>", _hover_on)
                    w.bind("<Leave>", _hover_off)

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
            self._update_ms_bar()
            self.refresh_sessions()
        else:
            self.open_session(session_id)

    def _menu_colors(self):
        t = self._theme_config
        return {"bg": t["sidebar"], "fg": t["text"],
                "activebackground": t["selected"], "activeforeground": t["text"]}

    def _session_context_menu(self, event, session_id: str):
        menu = tk.Menu(self.window, tearoff=0, font=("Segoe UI", 10), **self._menu_colors())
        menu.add_command(label=tr("marwanai.session.open"), command=lambda: self.open_session(session_id))
        menu.add_command(label=tr("marwanai.session.rename"), command=lambda: self._rename_session(session_id))
        menu.add_command(label=tr("marwanai.session.duplicate"), command=lambda: self._duplicate_session(session_id))
        menu.add_separator()
        menu.add_command(label=tr("marwanai.session.favorite"), command=lambda: self._toggle_fav(session_id))
        menu.add_command(label=tr("marwanai.session.pin"), command=lambda: self._toggle_pin_session(session_id))
        menu.add_command(label=tr("marwanai.session.archive"), command=lambda: self._archive_session(session_id))
        menu.add_separator()
        menu.add_command(label=tr("marwanai.session.delete"), command=lambda: self._delete_session_confirm(session_id))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _rename_session(self, session_id: str):
        sess = get_session(session_id)
        if not sess:
            return
        value = simpledialog.askstring(tr("marwanai.session.rename_title"), tr("marwanai.session.name_label"), initialvalue=sess["title"],
                                        parent=self.window)
        if value and value.strip():
            from core import text_limits
            checked = text_limits.validate_text(value.strip(), "title")
            if not checked.ok:
                messagebox.showerror(tr("marwana_chat.name_too_long"), checked.message)
                return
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
            self.connection.configure(text=tr("marwana_chat.duplicated"), text_color=CYAN)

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
        if self.sending and self._gen_sid == session_id:
            self.connection.configure(text=tr("marwanai.session.active_archive_blocked"),
                                       text_color="#D99A9A")
            return
        sess = get_session(session_id)
        if sess:
            is_archived = sess.get("archived", False)
            archive_session(session_id, not is_archived)
            if self.session and self.session["id"] == session_id:
                self.create_session()
            self.refresh_sessions()
            action = tr("marwanai.session.restored") if is_archived else tr("marwanai.session.archived")
            self.connection.configure(text=tr("marwanai.session.action_done", action=action), text_color=CYAN)

    def _delete_session_confirm(self, session_id: str):
        if self.sending and self._gen_sid == session_id:
            self.connection.configure(text=tr("marwanai.session.active_delete_blocked"),
                                       text_color="#D99A9A")
            return
        if self._theme_config.get("confirm_delete", True):
            if not messagebox.askyesno(tr("marwana_chat.delete_chat_title"),
                                        tr("marwanai.session.delete_confirm"),
                                        parent=self.window):
                return
        delete_session(session_id)
        if self.session and self.session["id"] == session_id:
            self.create_session()
        self.refresh_sessions()
        self.connection.configure(text=tr("marwana_chat.deleted"), text_color=CYAN)

    def _sort_changed(self, value: str):
        mapping = {tr("marwanai.session.sort_updated"): "updated", tr("marwanai.session.sort_name"): "name", tr("marwanai.session.sort_created"): "created"}
        self._sort_mode = mapping.get(value, "updated")
        self.refresh_sessions()

    def _toggle_archived(self):
        self._show_archived = not self._show_archived
        self.archive_btn.configure(text="📦✓" if self._show_archived else "📦")
        self.refresh_sessions()

    def _toggle_multiselect(self):
        self._multi_select_mode = not self._multi_select_mode
        if not self._multi_select_mode:
            self._selected_session_ids.clear()
            self.ms_bar.pack_forget()
            self.multi_btn.configure(fg_color="transparent")
        else:
            self.ms_bar.pack(fill="x", pady=(0, 4))
            self.multi_btn.configure(fg_color=self._theme_config["selected"])
        self._update_ms_bar()
        self.refresh_sessions()

    def _update_ms_bar(self):
        count = len(self._selected_session_ids)
        self.ms_count.configure(text=f"{count} geselecteerd")

    def _bulk_archive(self):
        ids = list(self._selected_session_ids)
        if not ids:
            return
        if self.sending and self._gen_sid in ids:
            self.connection.configure(text=tr("marwanai.session.active_in_selection"),
                                       text_color="#D99A9A")
            return
        for sid in ids:
            archive_session(sid, True)
        if self.session and self.session["id"] in ids:
            self.create_session()
        self._selected_session_ids.clear()
        self._update_ms_bar()
        self.refresh_sessions()
        self.connection.configure(text=(tr("marwanai.session.archived_one") if len(ids) == 1 else tr("marwanai.session.archived_many", n=len(ids))), text_color=CYAN)

    def _bulk_delete(self):
        ids = list(self._selected_session_ids)
        if not ids:
            return
        if self.sending and self._gen_sid in ids:
            self.connection.configure(text=tr("marwanai.session.active_in_selection"),
                                       text_color="#D99A9A")
            return
        if self._theme_config.get("confirm_delete", True):
            if not messagebox.askyesno(tr("marwana_chat.delete_chats_title"),
                                        tr("marwanai.session.delete_many_confirm", n=len(ids)),
                                        parent=self.window):
                return
        removed = delete_sessions(ids)
        if self.session and self.session["id"] in ids:
            self.create_session()
        self._selected_session_ids.clear()
        self._update_ms_bar()
        self.refresh_sessions()
        self.connection.configure(text=(tr("marwanai.session.deleted_one") if removed == 1 else tr("marwanai.session.deleted_many", n=removed)), text_color=CYAN)

    def create_session(self):
        # A new conversation is a real user document immediately.  Do not
        # remove empty sessions here: users must be able to start a chat and
        # return to it after reopening MARWANA CHAT.
        old_session = self.session
        self.session = new_session()
        self._clear_attachments()
        self.title.configure(text=self.session["title"])
        self._update_header_buttons()
        render_transcript(self.messages._textbox, [], self._theme_config)
        self._sync_generation_ui()
        self._restore_active_gen_tail()
        self._update_variant_nav()
        self._update_reaction_bar()
        self._update_quality_ui()
        self._swap_session_draft(old_session, self.session)
        self.refresh_sessions()

    def open_session(self, identifier_or_session):
        old_session = self.session
        self.session = identifier_or_session if isinstance(identifier_or_session, dict) else get_session(identifier_or_session)
        if not self.session:
            return
        self._clear_attachments()
        self.title.configure(text=self.session["title"])
        self._update_header_buttons()
        render_transcript(self.messages._textbox, self.session["messages"], self._theme_config)
        self._sync_generation_ui()
        self._restore_active_gen_tail()
        self._update_variant_nav()
        self._update_reaction_bar()
        self._update_quality_ui()
        self._swap_session_draft(old_session, self.session)
        self.refresh_sessions()

    def _swap_session_draft(self, old_session, new_session):
        """Composer-concept per sessie bewaren/herstellen bij het
        wisselen van gesprek — half getypte tekst gaat niet verloren."""
        try:
            drafts = getattr(self, "_drafts", None)
            if drafts is None:
                drafts = self._drafts = {}
            old_id = (old_session or {}).get("id")
            if old_id:
                drafts[old_id] = self.input.get("1.0", "end-1c")
            new_id = (new_session or {}).get("id")
            text = drafts.get(new_id, "") if new_id else ""
            self.input.delete("1.0", "end")
            if text:
                self.input.insert("1.0", text)
            self._schedule_input_autogrow()
        except Exception:
            pass

    def _apply_chat_setting(self, key: str, value, rerender: bool = False):
        """Sneltoets-toepassing van chat-instellingen uit het ⋯-menu —
        zelfde config-sleutels als het Instellingen-venster."""
        config = load_config()
        chat = config.setdefault("chat", {})
        if key == "theme":
            chat["theme"] = value
        elif key == "font_size":
            try:
                delta = int(value)
            except (TypeError, ValueError):
                return
            cur = int(chat.get("font_size", 13))
            chat["font_size"] = max(10, min(18, cur + delta))
        else:
            chat[key] = bool(value)
        save_config(config)
        self._theme_config = self._load_theme_config()
        if key in ("theme", "font_size"):
            self._rebuild_ui()
        elif rerender and self.session:
            self.open_session(self.session)
        self.connection.configure(text=tr("marwana_chat.view_updated"),
                                  text_color=CYAN)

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
        menu = tk.Menu(self.window, tearoff=0, font=("Segoe UI", 10), **self._menu_colors())
        menu.add_command(label=tr("marwanai.session.duplicate"), command=lambda: self._duplicate_session(self.session["id"]))
        menu.add_command(label=tr("marwanai.session.regenerate"), command=self._regenerate_last)
        followups = tk.Menu(menu, tearoff=0, font=("Segoe UI", 10), **self._menu_colors())
        for label, prompt in [
            (tr("marwanai.session.fu_clarify"), "Leg het vorige antwoord uit in eenvoudigere termen."),
            (tr("marwanai.session.fu_summarize"), "Vat het belangrijkste van dit gesprek samen."),
            (tr("marwanai.session.fu_example"), "Geef een concreet voorbeeld bij het vorige antwoord."),
            (tr("marwanai.session.fu_check"), "Controleer het vorige antwoord op fouten of onnauwkeurigheden."),
        ]:
            followups.add_command(label=label, command=lambda p=prompt: self._quick_followup(p))
        menu.add_cascade(label=tr("marwanai.session.followups"), menu=followups)
        # Model comparison: regenerate the last answer with another mode; the
        # result lands as a variant, flippable with ‹ ›.
        compare = tk.Menu(menu, tearoff=0, font=("Segoe UI", 10), **self._menu_colors())
        current_mode = self.mode.get().split(" ·")[0]
        added = 0
        for m in available_model_modes():
            if m["name"] != current_mode and m["available"]:
                compare.add_command(
                    label=f"⚖ {m['name']}",
                    command=lambda n=m["name"]: self._regenerate_last(mode_name=n))
                added += 1
        if not added:
            compare.add_command(label=tr("marwanai.session.no_other_mode"), state="disabled")
        menu.add_cascade(label=tr("marwanai.session.compare_mode"), menu=compare)
        menu.add_command(label=tr("marwanai.session.export"), command=self.export)
        menu.add_command(label=tr("marwanai.session.rename"), command=self.rename)
        menu.add_command(label=tr("marwanai.session.search"), command=self._toggle_transcript_search)
        menu.add_command(label=tr("marwanai.session.save_material"), command=self._save_answer_as_material)
        menu.add_command(label=tr("marwanai.session.export_pdf"), command=self._export_answer_pdf)
        menu.add_command(label=tr("marwanai.session.archive"), command=lambda: self._archive_session(self.session["id"]))
        menu.add_command(label=tr("marwanai.session.import_"), command=self._import_conversation)
        menu.add_separator()
        # Weergave — thema, lettertype en invoer-opties direct hier,
        # zelfde config-bronnen als Instellingen.
        from ui.chat_display import THEMES
        chat_cfg = load_config().get("chat", {})
        cur_theme = chat_cfg.get("theme", "scientific_dark")
        theme_menu = tk.Menu(menu, tearoff=0, font=("Segoe UI", 10),
                             **self._menu_colors())
        for key, spec in THEMES.items():
            theme_menu.add_command(
                label=("✓ " if key == cur_theme else "   ")
                      + spec.get("label", key),
                command=lambda k=key: self._apply_chat_setting("theme", k))
        menu.add_cascade(label=tr("marwanai.session.theme"), menu=theme_menu)
        fonts_menu = tk.Menu(menu, tearoff=0, font=("Segoe UI", 10),
                             **self._menu_colors())
        fonts_menu.add_command(label=tr("marwanai.session.font_smaller"),
                               command=lambda: self._apply_chat_setting(
                                   "font_size", -1))
        fonts_menu.add_command(label=tr("marwanai.session.font_larger"),
                               command=lambda: self._apply_chat_setting(
                                   "font_size", +1))
        menu.add_cascade(label=tr("marwanai.session.font"), menu=fonts_menu)
        view_menu = tk.Menu(menu, tearoff=0, font=("Segoe UI", 10),
                            **self._menu_colors())
        for label, key in [
                (tr("marwanai.session.opt_timestamps"), "show_timestamps"),
                (tr("marwanai.session.opt_compact"), "compact_messages"),
                (tr("marwanai.session.opt_enter"), "enter_sends"),
                (tr("marwanai.session.opt_emoji"), "emoji_display"),
                (tr("marwanai.session.opt_math"), "math_rendering")]:
            var = tk.BooleanVar(
                master=self.window,
                value=bool(self._theme_config.get(key)))
            view_menu.add_checkbutton(
                label=label, variable=var,
                command=lambda k=key, v=var: self._apply_chat_setting(
                    k, bool(v.get()),
                    rerender=k in ("show_timestamps",
                                   "compact_messages",
                                   "math_rendering",
                                   "emoji_display")))
        menu.add_cascade(label=tr("marwanai.session.view"), menu=view_menu)
        menu.add_separator()
        menu.add_command(label=tr("marwanai.session.shortcuts"), command=self._show_shortcuts_help)
        menu.add_separator()
        menu.add_command(label=tr("marwanai.session.delete"), command=lambda: self._delete_session_confirm(self.session["id"]))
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
            parent=self.window, title=tr("marwana_chat.export_chat"),
            defaultextension=".md",
            filetypes=[(tr("marwanai.session.ft_markdown"), "*.md"), (tr("marwanai.session.ft_html"), "*.html"), (tr("marwanai.session.ft_json"), "*.json"), (tr("marwanai.session.ft_text"), "*.txt")]
        )
        if not target:
            return
        ext = Path(target).suffix.lower()
        fmt_map = {".md": "markdown", ".html": "html", ".json": "json", ".txt": "txt"}
        fmt = fmt_map.get(ext, "markdown")
        try:
            export_session_advanced(self.session, target, format_type=fmt)
            self.connection.configure(text=tr("marwanai.session.exported", fmt=fmt.upper()), text_color=CYAN)
        except Exception as e:
            self.connection.configure(text=tr("marwanai.session.export_failed", exc=e), text_color="#D99A9A")

    def _import_conversation(self):
        path = filedialog.askopenfilename(
            parent=self.window, title=tr("marwana_chat.import_chat"),
            filetypes=[("Ondersteund", "*.json *.md *.txt"), ("JSON", "*.json"),
                       ("Markdown", "*.md"), ("Tekst", "*.txt")]
        )
        if not path:
            return
        try:
            sess = import_session(path)
            self.open_session(sess)
            self.connection.configure(text=tr("marwana_chat.imported"), text_color=CYAN)
        except Exception as e:
            self.connection.configure(text=tr("marwanai.session.import_failed", exc=e), text_color="#D99A9A")
