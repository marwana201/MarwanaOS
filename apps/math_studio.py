"""Math Studio: document-centric worksheet editor (Fase 2.1).

Layout: compacte topbar · linker navigatierail · documentcanvas ·
contextueel eigenschappenpaneel · statusbar. Inline editing op
blokniveau, debounced autosave en document-undo/redo (Ctrl+Z/Ctrl+Y).
"""
from __future__ import annotations
from core.i18n import tr

import json
import webbrowser
from tkinter import Menu, filedialog, messagebox
from uuid import uuid4

import customtkinter as ctk

from core.math_content import model as mcontent
from core.math_content import display as mdisplay
from core.math_studio import (FORMULA_FIELDS, blank_document,
                              draw_document_pdf, edit_text_to_segments,
                              field_edit_text, field_formula,
                              field_segments, generate_questions,
                              load_documents, load_question_bank, new_block,
                              save_documents, save_question_bank,
                              set_block_formula, set_block_segment_formula,
                              update_block_segment_fields)
from core.math_animation_studio import (animation_block, get_animation_spec,
                                        set_animation_spec, replace_entity,
                                        remove_entity, duplicate_entity,
                                        replace_timeline_event, remove_timeline_event,
                                        edit_animation_spec, update_entity_properties,
                                        move_timeline_event, duplicate_timeline_event)
from core.window_manager import (clamp_geometry_to_work_area,
                                 register_window)
from ui.design import (ACCENT,
    BG,
    BG_ALT,
    BG_DEEPEST,
    BORDER,
    CYAN,
    DANGER,
    DANGER_SOFT,
    MUTED,
    PANEL,
    PANEL_ACTIVE,
    PANEL_HOVER,
    TEXT,
    empty_state,
    font,
    icon_button,
    primary,
    status_badge,
    style_entry,
    style_scroll)


TOPICS = ("Breuken", "Procenten", "Verhoudingen", "Negatieve getallen", "Machten en wortels",
          "Lineaire verbanden", "Vergelijkingen", "Meetkunde", "Oppervlakte en inhoud", "Statistiek")
LEVELS = ("Basis", "Standaard", "Uitdaging")
ROLES = ("exercise", "instruction", "example", "challenge", "solution")
ROLE_LABELS = {"exercise": "Oefening", "instruction": "Instructie",
               "example": "Voorbeeld", "challenge": "Uitdaging",
               "solution": "Uitwerking"}
BLOCK_LABELS = {"text": "TEKST", "question": "VRAAG", "graph": "GRAFIEK",
                "geometry": "FIGUUR", "stats": "STATISTIEK",
                "animation": tr("math_studio.block_animation").upper(),
                "steps": "UITWERKING", "hint": "HINT"}
EXAM_TYPES = ("question", "graph", "geometry")
DOC_ACTIONS = ("PDF werkblad", "PDF antwoordmodel",
               "PDF werkblad (formules)", "PDF antwoorden (formules)",
               "Naar Whiteboard", "Nakijken", "Toetsweergave", "Opslaan")
INSERT_ACTIONS = ("Tekstblok", "Vraag", "Grafiek", "Figuur",
                  tr("math_studio.insert_animation"),
                  "Sjabloon", "Opgavengenerator", "Vragenbank")
UNDO_LIMIT = 50
AUTOSAVE_MS = 1500

_SAVE_LABELS = {"saved": ("Opgeslagen", "success"),
                "dirty": ("Niet-opgeslagen", "warning"),
                "saving": ("Opslaan…", "neutral"),
                "failed": ("Opslaan mislukt", "danger"),
                "empty": ("Klaar", "neutral")}


class MathStudio:
    def __init__(self, app, document_id=None):
        self.app = app
        self.window = ctk.CTkToplevel(app)
        self.window.title("MarwanaOS // MATH STUDIO")
        self.window.geometry("1360x840")
        self.window.minsize(1000, 620)
        self.window.configure(fg_color=BG)
        register_window(self.window, "MATH STUDIO")
        self.window.protocol("WM_DELETE_WINDOW", self._on_close)

        self.documents = load_documents()
        self.document = blank_document()
        self.selected = None
        self.mode = "editor"
        self._dirty = False
        self._save_job = None
        self._retry_job = None
        self._undo = []
        self._redo = []
        self._editors = None          # {"block":…, "widgets":{…}}
        self._formula_req = None      # actief formuleverzoek
        self._formula_poll_job = None
        self._formula_gen = 0         # ongeldigmaking van oude requests
        self._build()
        self._render_document_list()
        self._render_bank()
        self._load_document_into_editor()
        self._show_mode("editor")
        self._set_save_state("empty")
        if document_id:
            target = next((doc for doc in self.documents
                           if doc.get("id") == document_id), None)
            if target:
                self.open_document(target)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build(self):
        self._build_topbar()
        body = ctk.CTkFrame(self.window, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=12, pady=(0, 0))
        self._build_rail(body)
        self.content = ctk.CTkFrame(body, fg_color="transparent")
        self.content.pack(side="left", fill="both", expand=True)
        self._build_editor_view()
        self._build_library_view()
        self._build_bank_view()
        self._build_statusbar()

    def _build_topbar(self):
        top = ctk.CTkFrame(self.window, fg_color=BG_ALT, height=54,
                           corner_radius=0)
        top.pack(fill="x")
        ctk.CTkFrame(top, height=1, fg_color=BORDER,
                     corner_radius=0).pack(fill="x", side="bottom")
        ctk.CTkLabel(top, text="∫", font=font("heading", "bold"),
                     text_color=ACCENT).pack(side="left", padx=(16, 6), pady=12)
        ctk.CTkLabel(top, text="Math Studio", font=font("title", "bold"),
                     text_color=TEXT).pack(side="left")
        self.title_entry = ctk.CTkEntry(top, placeholder_text="Naamloos werkblad",
                                        height=34, width=320)
        style_entry(self.title_entry, font=font("small", "bold"))
        self.title_entry.pack(side="left", padx=(18, 8), pady=10)
        from core import text_limits
        text_limits.guard_paste(self.title_entry, "title")
        self.title_entry.bind("<FocusOut>", lambda _e: self._commit_title())
        self.title_entry.bind("<Return>", lambda _e: self._commit_title())

        self.save_badge = status_badge(top, "Klaar", kind="neutral")
        self.save_badge.pack(side="right", padx=(0, 10), pady=17)
        self.answers_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(top, text="Antw.", variable=self.answers_var,
                        font=font("small"), text_color=MUTED,
                        fg_color=PANEL_ACTIVE, hover_color=PANEL_HOVER,
                        checkmark_color=ACCENT,
                        command=self._on_answers_toggle).pack(
            side="right", padx=4, pady=17)
        self.doc_menu = ctk.CTkOptionMenu(
            top, values=list(DOC_ACTIONS), width=118, height=32,
            fg_color=PANEL, button_color=PANEL_HOVER, text_color=TEXT,
            font=font("small"), command=self._doc_action)
        self.doc_menu.set("Document")
        self.doc_menu.pack(side="right", padx=4, pady=11)
        self.insert_menu = ctk.CTkOptionMenu(
            top, values=list(INSERT_ACTIONS), width=104, height=32,
            fg_color=PANEL, button_color=PANEL_HOVER, text_color=TEXT,
            font=font("small"), command=self._insert_action)
        self.insert_menu.set("Invoegen")
        self.insert_menu.pack(side="right", padx=4, pady=11)
        primary(top, "Opslaan", self.save_now, width=86,
                height=32).pack(side="right", padx=(4, 10), pady=11)

    def _rail_button(self, rail, glyph, label, command):
        btn = ctk.CTkButton(rail, text=f"{glyph}\n{label}", width=52,
                            height=46, corner_radius=10,
                            fg_color="transparent", hover_color=PANEL_HOVER,
                            text_color=MUTED, font=font("micro"))
        btn.configure(command=command)
        btn.pack(fill="x", padx=5, pady=2)
        return btn

    def _build_rail(self, body):
        rail = ctk.CTkFrame(body, width=62, fg_color=BG_ALT, corner_radius=0)
        rail.pack(side="left", fill="y")
        rail.pack_propagate(False)
        ctk.CTkFrame(rail, height=1, fg_color=BORDER,
                     corner_radius=0).pack(fill="x", side="bottom")
        self._rail_buttons = {}
        self._rail_buttons["editor"] = self._rail_button(
            rail, "✎", "Editor", lambda: self._show_mode("editor"))
        self._rail_buttons["library"] = self._rail_button(
            rail, "▤", "Documenten", lambda: self._show_mode("library"))
        self._rail_buttons["bank"] = self._rail_button(
            rail, "≡", "Bank", lambda: self._show_mode("bank"))
        self._rail_buttons["wb"] = self._rail_button(
            rail, "⇥", "Whiteboard", self.send_to_whiteboard)
        ctk.CTkFrame(rail, fg_color="transparent", height=8).pack(fill="x")
        self._rail_buttons["insert"] = self._rail_button(
            rail, "+", "Invoegen", self._open_insert_menu)

    def _build_editor_view(self):
        view = ctk.CTkFrame(self.content, fg_color="transparent")
        self.editor_view = view
        wrap = ctk.CTkFrame(view, fg_color="transparent")
        wrap.pack(fill="both", expand=True)
        head = ctk.CTkFrame(wrap, fg_color="transparent")
        head.pack(fill="x", padx=6, pady=(4, 6))
        self.subtitle_entry = ctk.CTkEntry(head,
            placeholder_text="Ondertitel of instructie", height=32)
        style_entry(self.subtitle_entry, font=font("small"))
        self.subtitle_entry.pack(fill="x")
        from core import text_limits
        text_limits.guard_paste(self.subtitle_entry, "title")
        self.subtitle_entry.bind("<FocusOut>",
                                 lambda _e: self._commit_title())
        self.subtitle_entry.bind("<Return>",
                                 lambda _e: self._commit_title())
        mid = ctk.CTkFrame(wrap, fg_color="transparent")
        mid.pack(fill="both", expand=True)
        self.props = ctk.CTkFrame(mid, width=252, fg_color=PANEL,
                                  corner_radius=14, border_width=1,
                                  border_color=BORDER)
        # packed only when a block is selected (before= canvas_area)
        self.canvas_area = ctk.CTkFrame(mid, fg_color="transparent")
        self.canvas_area.pack(side="left", fill="both", expand=True)
        self.canvas = ctk.CTkScrollableFrame(self.canvas_area,
                                             fg_color=BG_DEEPEST,
                                             corner_radius=14,
                                             border_width=1,
                                             border_color=BORDER)
        style_scroll(self.canvas)
        self.canvas.pack(fill="both", expand=True, padx=6, pady=6)

    def _build_library_view(self):
        view = ctk.CTkFrame(self.content, fg_color="transparent")
        self.library_view = view
        head = ctk.CTkFrame(view, fg_color="transparent")
        head.pack(fill="x", padx=6, pady=(8, 6))
        ctk.CTkLabel(head, text="Documenten", font=font("title", "bold"),
                     text_color=TEXT).pack(side="left")
        self.library_count = ctk.CTkLabel(head, text="", font=font("small"),
                                          text_color=MUTED)
        self.library_count.pack(side="left", padx=12)
        primary(head, "+  Nieuw werkblad", self.new_document,
                kind="accent", height=32).pack(side="right")
        self.library_list = ctk.CTkScrollableFrame(view, fg_color=BG_DEEPEST,
                                                   corner_radius=14,
                                                   border_width=1,
                                                   border_color=BORDER)
        style_scroll(self.library_list)
        self.library_list.pack(fill="both", expand=True, padx=6, pady=(0, 6))

    def _build_bank_view(self):
        view = ctk.CTkFrame(self.content, fg_color="transparent")
        self.bank_view = view
        head = ctk.CTkFrame(view, fg_color="transparent")
        head.pack(fill="x", padx=6, pady=(8, 6))
        ctk.CTkLabel(head, text="Vragenbank", font=font("title", "bold"),
                     text_color=TEXT).pack(side="left")
        self.bank_count = ctk.CTkLabel(head, text="", font=font("small"),
                                       text_color=MUTED)
        self.bank_count.pack(side="left", padx=12)
        self.bank_search = ctk.CTkEntry(head, placeholder_text="Zoeken…",
                                        width=240, height=32)
        style_entry(self.bank_search, font=font("small"))
        self.bank_search.pack(side="right")
        self.bank_search.bind("<KeyRelease>", lambda _e: self._render_bank())
        self.bank_list = ctk.CTkScrollableFrame(view, fg_color=BG_DEEPEST,
                                                corner_radius=14,
                                                border_width=1,
                                                border_color=BORDER)
        style_scroll(self.bank_list)
        self.bank_list.pack(fill="both", expand=True, padx=6, pady=(0, 6))

    def _build_statusbar(self):
        bar = ctk.CTkFrame(self.window, fg_color=BG_ALT, height=26,
                           corner_radius=0)
        bar.pack(fill="x", side="bottom")
        ctk.CTkFrame(bar, height=1, fg_color=BORDER,
                     corner_radius=0).pack(fill="x", side="top")
        self.status = ctk.CTkLabel(bar, text="Gereed", font=font("small"),
                                   text_color=MUTED, anchor="w")
        self.status.pack(side="left", padx=14)
        ctk.CTkLabel(bar, text="Ctrl+Z ongedaan maken · Ctrl+Y opnieuw",
                     font=font("micro"), text_color=MUTED).pack(side="right",
                                                                 padx=14)
        self.window.bind("<Control-z>", self._on_undo_key)
        self.window.bind("<Control-Z>", self._on_undo_key)
        self.window.bind("<Control-y>", self._on_redo_key)
        self.window.bind("<Control-Y>", self._on_redo_key)

    # ------------------------------------------------------------------
    # Modes / views
    # ------------------------------------------------------------------

    def _show_mode(self, mode):
        self._commit_edit()
        self.mode = mode
        for name, view in (("editor", self.editor_view),
                           ("library", self.library_view),
                           ("bank", self.bank_view)):
            if name == mode:
                view.pack(fill="both", expand=True, padx=6, pady=6)
            else:
                view.pack_forget()
        if mode == "library":
            self._render_document_list()
        elif mode == "bank":
            self._render_bank()
        else:
            self._render_blocks()
        self._sync_rail()

    def _sync_rail(self):
        for name, btn in self._rail_buttons.items():
            if name == "insert" or name == "wb":
                continue
            active = name == self.mode
            try:
                btn.configure(fg_color=PANEL_ACTIVE if active
                               else "transparent",
                               text_color=ACCENT if active else MUTED)
            except Exception:
                pass

    def _open_insert_menu(self):
        menu = Menu(self.window, tearoff=0)
        for action in INSERT_ACTIONS:
            menu.add_command(label=action,
                             command=lambda a=action: self._insert_action(a))
        try:
            menu.tk_popup(self.window.winfo_pointerx(),
                          self.window.winfo_pointery())
        finally:
            menu.grab_release()

    # ------------------------------------------------------------------
    # Document state: dirty / autosave / save
    # ------------------------------------------------------------------

    def _set_save_state(self, state):
        label, kind = _SAVE_LABELS.get(state, _SAVE_LABELS["empty"])
        try:
            self.save_badge.configure(text=label)
            # status_badge colours are fixed at creation; rebuild tint
            self.save_badge.configure(fg_color={
                "success": "#17352A", "warning": "#3D3320",
                "danger": DANGER_SOFT, "neutral": PANEL_ACTIVE,
                "accent": "#1B2A45"}.get(kind, PANEL_ACTIVE))
            self.save_badge.configure(text_color={
                "success": "#7EE2A8", "warning": "#E8C97A",
                "danger": DANGER, "neutral": MUTED,
                "accent": ACCENT}.get(kind, MUTED))
        except Exception:
            pass

    def _mark_dirty(self, message=None):
        self._ensure_registered()
        self._dirty = True
        self._set_save_state("dirty")
        self._schedule_save()
        if message:
            self.status.configure(text=message, text_color=MUTED)

    def _schedule_save(self):
        if self._save_job is not None:
            try:
                self.window.after_cancel(self._save_job)
            except Exception:
                pass
        self._save_job = self.window.after(AUTOSAVE_MS, self._autosave)

    def _autosave(self):
        self._save_job = None
        if self._dirty:
            self._save_now()

    def _save_now(self):
        """Flush edits en sla op. Retourneert True bij succes."""
        if self._save_job is not None:
            try:
                self.window.after_cancel(self._save_job)
            except Exception:
                pass
            self._save_job = None
        self._commit_edit()
        self._commit_title()
        if not self._dirty:
            return True
        self._set_save_state("saving")
        self._ensure_registered()
        try:
            ok = save_documents(self.documents)
            if ok is False:
                raise OSError("write_json keerde False terug")
        except Exception as error:
            self._dirty = True
            self._set_save_state("failed")
            self.status.configure(
                text=f"Opslaan mislukt: {error}", text_color=DANGER)
            # één terechte retry; bij aanhoudende fout blijft dirty
            if self._retry_job is None:
                self._retry_job = self.window.after(10000, self._retry_save)
            return False
        self._dirty = False
        self._set_save_state("saved")
        self.status.configure(text="Werkblad opgeslagen.", text_color=CYAN)
        self._render_document_list()
        return True

    def _retry_save(self):
        self._retry_job = None
        if self._dirty:
            self._save_now()

    def save_now(self):
        self._save_now()

    def _on_answers_toggle(self):
        pass  # flag read at export time; nothing to persist

    def _on_close(self):
        self._invalidate_formula()
        if self._save_job is not None:
            try:
                self.window.after_cancel(self._save_job)
            except Exception:
                pass
        self._commit_edit()
        self._commit_title()
        if self._dirty:
            if not self._save_now():
                messagebox.showwarning(
                    "Math Studio",
                    "Het document kon niet worden opgeslagen.\n"
                    "Je invoer is wel vastgelegd in deze sessie.",
                    parent=self.window)
        client = getattr(self, "_animation_preview_client", None)
        if client is not None:
            client.dispose()
        self.window.destroy()

    # ------------------------------------------------------------------
    # Undo / redo
    # ------------------------------------------------------------------

    @staticmethod
    def _snapshot(document):
        try:
            return json.loads(json.dumps(document, ensure_ascii=False))
        except (TypeError, ValueError):
            import copy
            return copy.deepcopy(document)

    def _push_undo(self):
        self._undo.append(self._snapshot(self.document))
        if len(self._undo) > UNDO_LIMIT:
            del self._undo[:-UNDO_LIMIT]
        self._redo.clear()

    def _restore_history(self, stack, other):
        if not stack:
            return False
        other.append(self._snapshot(self.document))
        self.document = stack.pop()
        # vervang het document in de registry (zelfde id)
        for i, doc in enumerate(self.documents):
            if doc.get("id") == self.document.get("id"):
                self.documents[i] = self.document
                break
        else:
            self.documents.append(self.document)
        self._commit_edit_silent()
        self.selected = None
        self._editors = None
        self._invalidate_formula()
        self._load_document_into_editor()
        self._render_blocks()
        self._sync_properties()
        self._dirty = True
        self._set_save_state("dirty")
        self._schedule_save()
        return True

    def undo(self):
        if self._restore_history(self._undo, self._redo):
            self.status.configure(text="Ongedaan gemaakt.", text_color=MUTED)
        else:
            self.status.configure(text="Niets om ongedaan te maken.",
                                  text_color=MUTED)

    def redo(self):
        if self._restore_history(self._redo, self._undo):
            self.status.configure(text="Opnieuw uitgevoerd.", text_color=MUTED)
        else:
            self.status.configure(text="Niets om opnieuw uit te voeren.",
                                  text_color=MUTED)

    def _on_undo_key(self, event=None):
        if self._text_focus():
            self._native_text_undo("undo")
            return "break"
        self.undo()
        return "break"

    def _on_redo_key(self, event=None):
        if self._text_focus():
            self._native_text_undo("redo")
            return "break"
        self.redo()
        return "break"

    def _text_focus(self):
        try:
            import tkinter as tk
            fw = self.window.focus_get()
            return isinstance(fw, (tk.Text, tk.Entry))
        except Exception:
            return False

    def _native_text_undo(self, which):
        try:
            import tkinter as tk
            fw = self.window.focus_get()
            if isinstance(fw, tk.Text):
                getattr(fw, "edit_" + which)()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Inline editing
    # ------------------------------------------------------------------

    def _editor_texts(self, ed):
        """(prompt, answer, expl) uit de editorwidgets, als bewerktoken-tekst."""
        widgets = ed.get("widgets") or {}
        prompt = widgets["prompt"].get("1.0", "end-1c")
        answer = widgets["answer"].get("1.0", "end-1c")
        expl = widgets["expl"].get("1.0", "end-1c")
        prompt = prompt[:-1] if prompt.endswith("\n") else prompt
        answer = answer[:-1] if answer.endswith("\n") else answer
        expl = expl[:-1] if expl.endswith("\n") else expl
        return prompt, answer.strip(), expl

    def _changed_segment_fields(self, block, prompt, answer, expl,
                                baseline=None):
        """Per veldsegmenten die echt veranderd zijn (Fase 2.3).

        Vergelijkt de bewerktoken-tekst met ``field_edit_text``; bij een
        verschil wordt de tekst teruggeparseerd naar segmenten die de
        origin-extra/mathjson inheren. Zo kan een gewone tekstcorrectie
        nooit een latex/expr-segment stilletjes vernietigen.

        ``baseline`` is de ``field_edit_text``-snapshot uit het moment van
        renderen. Is de widgettekst nog precies die baseline terwijl het
        veld intussen extern muteerde, dan is de widget stale en wordt
        het veld niet overschreven — een destructieve downgrade is
        nooit stilzwijgend.
        """
        changed = {}
        baseline = baseline or {}
        for field, text in (("prompt", prompt), ("answer", answer),
                            ("explanation", expl)):
            orig = field_segments(block, field)
            cur = field_edit_text(block, field)
            if text == cur:
                continue
            base = baseline.get(field)
            if base is not None and text == base and cur != base:
                continue  # stale widget: veld is extern gewijzigd
            new_segs = edit_text_to_segments(text, orig)
            if new_segs != orig:
                changed[field] = new_segs
        return changed

    def _commit_edit(self):
        """Schrijf lopende editor-waarden segment-bewust; markeert dirty."""
        ed = self._editors
        self._editors = None
        if not ed:
            return
        block = ed.get("block")
        if not isinstance(block, dict):
            return
        bid = block.get("id")
        if not any(isinstance(b, dict) and b.get("id") == bid
                   for b in self.document.get("blocks", [])):
            return
        try:
            prompt, answer, expl = self._editor_texts(ed)
        except Exception:
            return
        changed = self._changed_segment_fields(
            block, prompt, answer, expl, ed.get("baseline"))
        if not changed:
            return
        self._push_undo()
        update_block_segment_fields(block, changed)
        self._mark_dirty("Wijziging verwerkt.")

    def _commit_edit_silent(self):
        """Commit zonder dirty-markering (gebruikt bij undo/redo)."""
        ed = self._editors
        self._editors = None
        if not ed:
            return
        block = ed.get("block")
        if not isinstance(block, dict):
            return
        try:
            prompt, answer, expl = self._editor_texts(ed)
        except Exception:
            return
        changed = self._changed_segment_fields(
            block, prompt, answer, expl, ed.get("baseline"))
        if changed:
            update_block_segment_fields(block, changed)

    # ------------------------------------------------------------------
    # Formule-editor (MathLive via whiteboard-host, request-specifiek)
    # ------------------------------------------------------------------

    FORMULA_TIMEOUT_S = 300.0
    FORMULA_POLL_MS = 800

    def _invalidate_formula(self):
        """Maak een lopend formuleverzoek ongeldig (doc/blok gewisseld,
        venster sluit, nieuw verzoek). Het resultaat wordt genegeerd."""
        if self._formula_poll_job is not None:
            try:
                self.window.after_cancel(self._formula_poll_job)
            except Exception:
                pass
            self._formula_poll_job = None
        self._formula_req = None
        self._formula_gen += 1

    def _open_formula(self, field, seg_index=None):
        """Open de MathLive-formule-editor voor ``field`` van het
        geselecteerde blok. Werkt request-specifiek: het resultaat
        komt pas terug als request_id én context nog geldig zijn.

        ``seg_index`` (optioneel) target precies één latex-segment —
        gebruikt door de inline ƒ-chips zodat meerdere formules in één
        veld afzonderlijk bewerkbaar zijn."""
        if field not in FORMULA_FIELDS:
            return
        self._commit_edit()
        block = self._selected_block()
        if block is None:
            self.status.configure(text="Selecteer eerst een blok.",
                                  text_color=DANGER)
            return
        target = None
        if seg_index is not None:
            segs = field_segments(block, field)
            if not (isinstance(seg_index, int)
                    and 0 <= seg_index < len(segs)):
                self.status.configure(
                    text="Formulesegment niet meer aanwezig.",
                    text_color=DANGER)
                return
            seg = segs[seg_index]
            if seg.get("t") != "latex":
                self.status.configure(
                    text="Alleen latex-segmenten zijn hier bewerkbaar.",
                    text_color=DANGER)
                return
            latex = str(seg.get("v") or "")
            target = {"index": seg_index, "t": seg.get("t"),
                      "v": seg.get("v")}
        else:
            latex, _mj = field_formula(block, field)
        rid = "fx-" + uuid4().hex[:12]
        doc_id = self.document.get("id")
        extra = {"document_id": doc_id, "block_id": block.get("id"),
                 "field": field}
        try:
            from apps.whiteboard import formula_editor_url
            got = formula_editor_url(rid, latex or "", extra=extra)
        except Exception as error:
            self.status.configure(
                text=f"Formule-editor niet beschikbaar: {error}",
                text_color=DANGER)
            return
        if not got:
            self.status.configure(
                text="Formule-editor niet beschikbaar: whiteboard-host "
                     "kon niet starten. LaTeX kan handmatig worden "
                     "ingetypt.", text_color=DANGER)
            return
        url, port = got
        # Vorig verzoek wordt ongeldig — een oud resultaat mag nooit
        # in een nieuw veld belanden.
        self._invalidate_formula()
        self._formula_req = {"rid": rid, "port": port, "doc": doc_id,
                             "block_id": block.get("id"), "field": field,
                             "target": target,
                             "gen": self._formula_gen,
                             "started": self._now()}
        try:
            webbrowser.open(url)
        except Exception as error:
            self._formula_req = None
            self.status.configure(
                text=f"Kon formule-editor niet openen: {error}",
                text_color=DANGER)
            return
        self.status.configure(
            text="Formule-editor geopend — bevestig of annuleer "
                 "in het browservenster.", text_color=CYAN)
        self._schedule_formula_poll()

    @staticmethod
    def _now():
        import time
        return time.time()

    def _schedule_formula_poll(self):
        if self._formula_poll_job is not None:
            try:
                self.window.after_cancel(self._formula_poll_job)
            except Exception:
                pass
        self._formula_poll_job = self.window.after(
            self.FORMULA_POLL_MS, self._poll_formula)

    def _poll_formula(self):
        self._formula_poll_job = None
        req = self._formula_req
        if not req:
            return
        try:
            from apps.whiteboard import get_formula_result
            res = get_formula_result(req["port"], req["rid"], timeout=2)
        except Exception:
            res = None
        if res is None:
            if self._now() - req["started"] > self.FORMULA_TIMEOUT_S:
                self._formula_req = None
                self.status.configure(
                    text="Formule-editor timeout — er is niets "
                         "gewijzigd.", text_color=DANGER)
                return
            self._schedule_formula_poll()
            return
        self._formula_req = None
        self._handle_formula_result(req, res)

    def _handle_formula_result(self, req, res):
        """Verwerk een formule-response; valideer request én context."""
        if not isinstance(res, dict):
            return
        if res.get("request_id") != req["rid"]:
            return  # geen match — negeer (verdacht of verouderd)
        if req.get("gen") != self._formula_gen:
            return  # request is intussen ongeldig verklaard
        if (res.get("document_id") != req["doc"]
                or res.get("block_id") != req["block_id"]
                or res.get("field") != req["field"]):
            self.status.configure(
                text="Formule niet toegepast: de context is "
                     "veranderd.", text_color=DANGER)
            return
        if not res.get("ok"):
            if res.get("cancelled"):
                self.status.configure(text="Formule geannuleerd.",
                                      text_color=MUTED)
            else:
                self.status.configure(
                    text="Formule-editor fout: "
                         f"{res.get('error') or 'onbekend'}",
                    text_color=DANGER)
            return
        latex = str(res.get("latex") or "").strip()
        if not latex:
            self.status.configure(text="Lege formule genegeerd.",
                                  text_color=MUTED)
            return
        mj = res.get("mathjson")
        mj = mj if isinstance(mj, dict) else None
        block = next((b for b in self.document.get("blocks", [])
                      if isinstance(b, dict)
                      and b.get("id") == req["block_id"]), None)
        if block is None:
            self.status.configure(
                text="Formule niet toegepast: het blok bestaat "
                     "niet meer.", text_color=DANGER)
            return
        self._commit_edit()
        self._push_undo()
        target = req.get("target")
        if target:
            # Gerichte chip-edit: valideer dat het segment op de
            # verwachte index nog exact hetzelfde is.
            segs = field_segments(block, req["field"])
            i = target.get("index")
            ctx_ok = (isinstance(i, int) and 0 <= i < len(segs)
                      and segs[i].get("t") == target.get("t")
                      and str(segs[i].get("v")) == str(target.get("v")))
            if not ctx_ok:
                self.status.configure(
                    text="Formule niet toegepast: het segment is "
                         "intussen gewijzigd.", text_color=DANGER)
                return
            changed = set_block_segment_formula(
                block, req["field"], i, latex, mj)
        else:
            changed = set_block_formula(
                block, req["field"], latex, mj,
                replace=(req["field"] == "answer"))
        if changed:
            self._mark_dirty("Formule bijgewerkt.")
            self._render_blocks()
            self._sync_properties()
        else:
            self.status.configure(text="Formule ongewijzigd.",
                                  text_color=MUTED)

    # ------------------------------------------------------------------
    # Document fields
    # ------------------------------------------------------------------

    def _commit_title(self):
        try:
            title = self.title_entry.get().strip() or "Naamloos werkblad"
            subtitle = self.subtitle_entry.get().strip()
        except Exception:
            return
        if (self.document.get("title") == title
                and self.document.get("subtitle", "") == subtitle):
            return
        self._push_undo()
        self.document["title"] = title
        self.document["subtitle"] = subtitle
        self._mark_dirty("Documenttitel bijgewerkt.")

    def _load_document_into_editor(self):
        try:
            self.title_entry.delete(0, "end")
            self.title_entry.insert(0, self.document.get("title", ""))
            self.subtitle_entry.delete(0, "end")
            self.subtitle_entry.insert(0, self.document.get("subtitle", ""))
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Blocks
    # ------------------------------------------------------------------

    def _exam_number(self, block):
        """Volgnummer onder exam-types; None voor tekst/hint/steps."""
        if mcontent.block_type(block) not in EXAM_TYPES:
            return None
        n = 0
        for b in self.document.get("blocks", []):
            if mcontent.block_type(b) in EXAM_TYPES:
                n += 1
                if b.get("id") == block.get("id"):
                    return n
        return None

    def _render_blocks(self):
        self._commit_edit()
        for widget in self.canvas.winfo_children():
            widget.destroy()
        blocks = self.document.get("blocks", [])
        if not blocks:
            empty_state(self.canvas, icon="◇",
                        title="Leeg document",
                        hint="Voeg tekst, vragen of grafieken toe via "
                             "Invoegen of + in de rail.").pack(
                fill="both", expand=True, pady=40)
        for block in blocks:
            self._render_block_card(block)
        self._sync_properties()

    def _render_block_card(self, block):
        bid = block.get("id")
        selected = bid == self.selected
        card = ctk.CTkFrame(self.canvas, fg_color=PANEL_ACTIVE if selected
                            else PANEL, corner_radius=11, border_width=1,
                            border_color=ACCENT if selected else BORDER)
        card.pack(fill="x", pady=4, padx=4)

        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=10, pady=(8, 2))
        btype = mcontent.block_type(block)
        label = BLOCK_LABELS.get(btype, btype.upper())
        num = self._exam_number(block)
        title = f"{label} {num}" if num else label
        ctk.CTkLabel(head, text=title, font=font("micro", "bold", mono=True),
                     text_color=ACCENT if num else MUTED).pack(side="left")
        pts = mcontent.block_points(block)
        if pts:
            ctk.CTkLabel(head, text=f"{pts} pt", font=font("micro"),
                         text_color=MUTED).pack(side="left", padx=8)
        ctk.CTkButton(head, text="⋯", width=26, height=24,
                      fg_color="transparent", hover_color=PANEL_HOVER,
                      text_color=MUTED,
                      command=lambda b=block: self._block_menu(b)
                      ).pack(side="right", padx=1)
        ctk.CTkButton(head, text="→", width=26, height=24,
                      fg_color="transparent", hover_color=PANEL_HOVER,
                      text_color=MUTED,
                      command=lambda b=block: self.send_block_to_whiteboard(b)
                      ).pack(side="right", padx=1)

        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="x", padx=10, pady=(0, 4))
        if selected:
            self._render_block_editors(body, block)
        else:
            prompt = mdisplay.block_field_display(block, "prompt") or "(leeg)"
            lbl = ctk.CTkLabel(body, text=prompt, font=font("small"),
                              text_color=TEXT, anchor="w",
                              justify="left", wraplength=680)
            lbl.pack(fill="x", pady=(2, 6))
            ans = mdisplay.block_field_display(block, "answer")
            if ans:
                ctk.CTkLabel(body, text=f"Antwoord: {ans}",
                             font=font("micro", mono=True),
                             text_color="#7EE2A8", anchor="w",
                             wraplength=680, justify="left").pack(
                    fill="x", pady=(0, 6))
            else:
                ctk.CTkFrame(body, height=6, fg_color="transparent").pack()
            #selectie via de body ( bevat alleen labels; ⋯/→ blijven vrij)
            body.bind("<Button-1>",
                      lambda _e, b=block: self.select_block(b))

    def _formula_button(self, parent, field, seg_index=None):
        """Klein 'ƒx'-knopje dat de formule-editor voor ``field`` opent.

        ``seg_index`` target precies één latex-segment (chips/panel
        bij multi-formule-velden); default is de eerste/upsert."""
        return ctk.CTkButton(
            parent, text="ƒx", width=30, height=20, corner_radius=6,
            fg_color="transparent", hover_color=PANEL_HOVER,
            text_color=MUTED, font=font("micro", "bold"),
            command=lambda f=field, i=seg_index:
            self._open_formula(f, seg_index=i))

    # ------------------------------------------------------------------
    # Token-highlighting + inline formule-chips (Fase 2.4B/C)
    # ------------------------------------------------------------------

    _TOKEN_TAG = "fx_token"

    @staticmethod
    def _token_spans(text):
        """(start,end) absolute offsets van bewerkingstokens."""
        import re
        return [(m.start(), m.end()) for m in re.finditer(
            r"⟦(?:latex|expr|ref):.*?⟧", str(text or ""), re.DOTALL)]

    @staticmethod
    def _offset_to_index(text, off):
        """Absolute offset → tk-index ('regel.kolom')."""
        line = str(text).count("\n", 0, off) + 1
        col = off - (str(text).rfind("\n", 0, off) + 1)
        return f"{line}.{col}"

    def _style_formula_tokens(self, w):
        """Markeer ⟦t:v⟧-tokens visueel en maak ze klik-selecteerbaar."""
        try:
            w.tag_config(self._TOKEN_TAG, foreground=ACCENT,
                         underline=True)
        except Exception:
            return
        text = w.get("1.0", "end-1c")
        for s, e in self._token_spans(text):
            w.tag_add(self._TOKEN_TAG,
                      self._offset_to_index(text, s),
                      self._offset_to_index(text, e))
        try:
            w._textbox.bind("<ButtonRelease-1>",
                            self._make_token_click(w))
        except Exception:
            pass

    def _token_index_spans(self, w):
        """(start,end) tk-indexen van tokens in textbox ``w``."""
        text = w.get("1.0", "end-1c")
        return [(self._offset_to_index(text, s),
                 self._offset_to_index(text, e))
                for s, e in self._token_spans(text)]

    def _make_token_click(self, w):
        def _on_click(event):
            tb = getattr(w, "_textbox", w)
            try:
                pos = tb.index(f"@{event.x},{event.y}")
            except Exception:
                return None
            for s, e in self._token_index_spans(w):
                if tb.compare(pos, ">=", s) and tb.compare(pos, "<", e):
                    tb.tag_add("sel", s, e)
                    tb.mark_set("insert", s)
                    return "break"
            return None
        return _on_click

    def _formula_chips(self, parent, block, field):
        """Compacte ƒ-chips per latex-segment: preview + gerichte edit."""
        try:
            segs = field_segments(block, field)
        except Exception:
            return
        chips = [(i, s) for i, s in enumerate(segs)
                 if s.get("t") == "latex" and str(s.get("v") or "").strip()]
        if not chips:
            return
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=(0, 2))
        for i, seg in chips:
            preview = mdisplay.latex_to_text(str(seg.get("v") or ""))
            if len(preview) > 30:
                preview = preview[:29] + "…"
            chip = ctk.CTkLabel(
                row, text=f"ƒ {preview or '…'}", font=font("micro"),
                text_color=ACCENT, cursor="hand2")
            chip.pack(side="left", padx=(2, 10), pady=1)
            chip.bind("<Button-1>",
                      lambda _e, f=field, ix=i:
                      self._open_formula(f, seg_index=ix))

    def _render_block_editors(self, parent, block):
        widgets = {}

        bar = ctk.CTkFrame(parent, fg_color="transparent")
        bar.pack(fill="x", pady=(4, 0))
        ctk.CTkLabel(bar, text="INHOUD", font=font("micro", "bold", mono=True),
                     text_color=MUTED).pack(side="left")
        self._formula_button(bar, "prompt").pack(side="right")

        prompt = ctk.CTkTextbox(parent, height=64, fg_color=BG_DEEPEST,
                                font=font("small"), corner_radius=8,
                                border_width=1, border_color=BORDER)
        prompt.insert("1.0", field_edit_text(block, "prompt"))
        prompt.pack(fill="x", pady=(2, 2))
        widgets["prompt"] = prompt
        self._formula_chips(parent, block, "prompt")
        self._style_formula_tokens(prompt)

        bar = ctk.CTkFrame(parent, fg_color="transparent")
        bar.pack(fill="x")
        ctk.CTkLabel(bar, text="ANTWOORD", font=font("micro", "bold", mono=True),
                     text_color=MUTED).pack(side="left")
        self._formula_button(bar, "answer").pack(side="right")

        answer = ctk.CTkTextbox(parent, height=34, fg_color=BG_DEEPEST,
                                font=font("small", mono=True),
                                corner_radius=8, border_width=1,
                                border_color=BORDER)
        answer.insert("1.0", field_edit_text(block, "answer"))
        answer.pack(fill="x", pady=(2, 2))
        widgets["answer"] = answer
        self._formula_chips(parent, block, "answer")
        self._style_formula_tokens(answer)

        bar = ctk.CTkFrame(parent, fg_color="transparent")
        bar.pack(fill="x")
        ctk.CTkLabel(bar, text="UITWERKING", font=font("micro", "bold", mono=True),
                     text_color=MUTED).pack(side="left")
        self._formula_button(bar, "explanation").pack(side="right")

        expl = ctk.CTkTextbox(parent, height=44, fg_color=BG_DEEPEST,
                              font=font("small"), corner_radius=8,
                              border_width=1, border_color=BORDER)
        expl.insert("1.0", field_edit_text(block, "explanation"))
        expl.pack(fill="x", pady=(2, 2))
        widgets["expl"] = expl
        self._formula_chips(parent, block, "explanation")
        self._style_formula_tokens(expl)

        for w in (prompt, answer, expl):
            w.bind("<FocusOut>", lambda _e: self._commit_edit())
        self._editors = {
            "block": block, "widgets": widgets,
            "baseline": {f: field_edit_text(block, f)
                         for f in ("prompt", "answer", "explanation")}}

    def select_block(self, block):
        self._commit_edit()
        self.selected = block.get("id")
        self._render_blocks()

    # ------------------------------------------------------------------
    # Block context menu
    # ------------------------------------------------------------------

    def _block_menu(self, block):
        bid = block.get("id")
        index = next((i for i, b in enumerate(
            self.document.get("blocks", [])) if b.get("id") == bid), None)
        if index is None:
            return
        menu = Menu(self.window, tearoff=0)
        menu.add_command(label="Bewerken", command=lambda: self.select_block(block))
        menu.add_command(label="Dupliceren",
                         command=lambda: self.duplicate_block(index))
        menu.add_command(label="Omhoog", command=lambda: self.move_block(index, -1))
        menu.add_command(label="Omlaag", command=lambda: self.move_block(index, 1))
        menu.add_separator()
        menu.add_command(label="Naar Whiteboard",
                         command=lambda: self.send_block_to_whiteboard(block))
        menu.add_command(label="In vragenbank opslaan",
                         command=lambda: self.save_block_to_bank(block))
        menu.add_separator()
        menu.add_command(label="Verwijderen",
                         command=lambda: self.delete_block(index))
        try:
            menu.tk_popup(self.window.winfo_pointerx(),
                          self.window.winfo_pointery())
        finally:
            menu.grab_release()

    def _block_index(self, block):
        bid = block.get("id")
        return next((i for i, b in enumerate(
            self.document.get("blocks", [])) if b.get("id") == bid), None)

    def add_block(self, kind="question", prompt="", answer="",
                  explanation="", points=1, **extra):
        self._commit_edit()
        self._push_undo()
        block = new_block(kind, prompt, answer, explanation,
                          points=points, **extra)
        self.document.setdefault("blocks", []).append(block)
        self.selected = block.get("id")
        self._mark_dirty("Blok toegevoegd.")
        self._render_blocks()
        self._sync_properties()

    def duplicate_block(self, index):
        blocks = self.document.get("blocks", [])
        if not (0 <= index < len(blocks)):
            return
        self._commit_edit()
        self._push_undo()
        clone = json.loads(json.dumps(blocks[index], ensure_ascii=False))
        clone["id"] = new_block("question", "")["id"]
        blocks.insert(index + 1, clone)
        self.selected = clone.get("id")
        self._mark_dirty("Blok gedupliceerd.")
        self._render_blocks()

    def delete_block(self, index):
        blocks = self.document.get("blocks", [])
        if not (0 <= index < len(blocks)):
            return
        self._commit_edit()
        self._push_undo()
        removed = blocks.pop(index)
        if removed.get("id") == self.selected:
            self.selected = None
        req = self._formula_req
        if req and req.get("block_id") == removed.get("id"):
            self._invalidate_formula()
        self._mark_dirty("Blok verwijderd.")
        self._render_blocks()

    def move_block(self, index, direction):
        blocks = self.document.get("blocks", [])
        target = index + direction
        if not (0 <= index < len(blocks)) or not (0 <= target < len(blocks)):
            return
        self._commit_edit()
        self._push_undo()
        blocks[index], blocks[target] = blocks[target], blocks[index]
        self._mark_dirty("Blok verplaatst.")
        self._render_blocks()

    # ------------------------------------------------------------------
    # Properties panel
    # ------------------------------------------------------------------

    def _sync_properties(self):
        try:
            for w in self.props.winfo_children():
                w.destroy()
        except Exception:
            return
        block = self._selected_block()
        if self.mode != "editor" or block is None:
            self.props.pack_forget()
            return
        self.props.pack(side="right", fill="y", padx=(0, 6), pady=6,
                        before=self.canvas_area)
        ctk.CTkLabel(self.props, text="EIGENSCHAPPEN",
                     font=font("micro", "bold", mono=True),
                     text_color=CYAN).pack(anchor="w", padx=14, pady=(14, 8))
        btype = mcontent.block_type(block)
        num = self._exam_number(block)
        ctk.CTkLabel(self.props,
                     text=f"{BLOCK_LABELS.get(btype, btype.upper())}"
                          + (f" {num}" if num else ""),
                     font=font("small", "bold"), text_color=TEXT,
                     anchor="w").pack(fill="x", padx=14)
        ctk.CTkLabel(self.props, text="PUNTEN", font=font("micro"),
                     text_color=MUTED).pack(anchor="w", padx=14, pady=(12, 2))
        pts = ctk.CTkEntry(self.props, height=30)
        style_entry(pts, font=font("small", mono=True))
        pts.insert(0, str(mcontent.block_points(block)))
        pts.pack(fill="x", padx=14)
        pts.bind("<FocusOut>", lambda _e: self._panel_points(block, pts.get()))
        pts.bind("<Return>", lambda _e: self._panel_points(block, pts.get()))

        ctk.CTkLabel(self.props, text="NIVEAU", font=font("micro"),
                     text_color=MUTED).pack(anchor="w", padx=14, pady=(10, 2))
        lvl = ctk.CTkOptionMenu(self.props, values=list(LEVELS), height=30,
                                fg_color=PANEL_HOVER, button_color=PANEL,
                                text_color=TEXT, font=font("small"))
        lvl.set(block.get("level") or self.document.get("level", "Standaard"))
        lvl.pack(fill="x", padx=14)
        lvl.configure(command=lambda v, b=block: self._panel_set(b, level=v))

        ctk.CTkLabel(self.props, text="ROL", font=font("micro"),
                     text_color=MUTED).pack(anchor="w", padx=14, pady=(10, 2))
        role = ctk.CTkOptionMenu(self.props, values=list(ROLE_LABELS.values()),
                                 height=30, fg_color=PANEL_HOVER,
                                 button_color=PANEL, text_color=TEXT,
                                 font=font("small"))
        role.set(ROLE_LABELS.get(block.get("role"),
                                 ROLE_LABELS["exercise"]))
        role.pack(fill="x", padx=14)
        role.configure(command=lambda v, b=block:
                       self._panel_set(b, role=self._role_key(v)))

        ctk.CTkLabel(self.props, text="TAGS (komma)", font=font("micro"),
                     text_color=MUTED).pack(anchor="w", padx=14, pady=(10, 2))
        tags = ctk.CTkEntry(self.props, height=30)
        style_entry(tags, font=font("small"))
        tags.insert(0, ", ".join(str(t) for t in (block.get("tags") or [])))
        tags.pack(fill="x", padx=14)
        tags.bind("<FocusOut>",
                  lambda _e: self._panel_tags(block, tags.get()))
        tags.bind("<Return>", lambda _e: self._panel_tags(block, tags.get()))

        formula_rows = []
        for f in FORMULA_FIELDS:
            first = True
            for i, s in enumerate(field_segments(block, f)):
                if s.get("t") == "latex" \
                        and str(s.get("v") or "").strip():
                    formula_rows.append((f, i, str(s.get("v")), first))
                    first = False
        if formula_rows:
            ctk.CTkLabel(self.props, text="FORMULE",
                         font=font("micro", "bold", mono=True),
                         text_color=CYAN).pack(anchor="w", padx=14,
                                              pady=(12, 2))
            field_names = {"prompt": "Inhoud", "answer": "Antwoord",
                           "explanation": "Uitwerking"}
            for f, i, fl, first in formula_rows:
                row = ctk.CTkFrame(self.props, fg_color="transparent")
                row.pack(fill="x", padx=14, pady=1)
                ctk.CTkLabel(row,
                             text=field_names.get(f, f) if first else "",
                             font=font("micro"), text_color=MUTED,
                             width=62, anchor="w").pack(side="left")
                shown = mdisplay.latex_to_text(fl) or fl
                if len(shown) > 30:
                    shown = shown[:29] + "…"
                ctk.CTkLabel(row, text=shown, font=font("small", mono=True),
                             text_color=TEXT, anchor="w").pack(
                    side="left", fill="x", expand=True)
                self._formula_button(row, f, seg_index=i).pack(
                    side="right")

        if btype == "graph":
            self._panel_graph_fields(self.props, block)
        elif btype == "animation":
            spec = block.get("animation") or {}
            scene = spec.get("scene") if isinstance(spec, dict) else {}
            entities = scene.get("entities") if isinstance(scene, dict) else []
            ctk.CTkLabel(
                self.props,
                text=tr("math_studio.animation_summary",
                        duration=spec.get("duration_ms", 0),
                        entities=len(entities) if isinstance(entities, list) else 0),
                font=font("small"), text_color=MUTED, justify="left", anchor="w"
            ).pack(fill="x", padx=14, pady=(12, 3))
            primary(self.props, tr("math_studio.animation_edit"),
                    lambda b=block: self.edit_animation(b), kind="ghost",
                    height=28).pack(fill="x", padx=14, pady=(0, 2))
            primary(self.props, tr("math_studio.animation_preview"),
                    lambda b=block: self.send_block_to_whiteboard(b), kind="ghost",
                    height=28).pack(fill="x", padx=14, pady=(0, 2))
        elif btype in ("geometry",) or block.get("figure"):
            fig = block.get("figure") or "—"
            ctk.CTkLabel(self.props, text=f"Figuur: {fig}",
                         font=font("small"), text_color=MUTED,
                         anchor="w").pack(anchor="w", padx=14, pady=(12, 0))

        ctk.CTkFrame(self.props, fg_color=BORDER, height=1,
                     corner_radius=0).pack(fill="x", padx=14, pady=12)
        row = ctk.CTkFrame(self.props, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(0, 12))
        primary(row, "Dupliceren",
                lambda: self.duplicate_block(self._block_index(block)),
                kind="ghost", height=28).pack(side="left", padx=2)
        primary(row, "Verwijder",
                lambda: self.delete_block(self._block_index(block)),
                kind="danger", height=28).pack(side="left", padx=2)
        primary(row, "→ WB",
                lambda: self.send_block_to_whiteboard(block),
                kind="ghost", height=28).pack(side="left", padx=2)

    def _selected_block(self):
        if self.selected is None:
            return None
        return next((b for b in self.document.get("blocks", [])
                     if b.get("id") == self.selected), None)

    @staticmethod
    def _role_key(label):
        for key, text in ROLE_LABELS.items():
            if text == label:
                return key
        return "exercise"

    def _panel_set(self, block, **fields):
        changed = any(block.get(k) != v for k, v in fields.items())
        if not changed:
            return
        self._push_undo()
        block.update(fields)
        self._mark_dirty("Eigenschappen bijgewerkt.")
        self._render_blocks()

    def _panel_points(self, block, raw):
        try:
            value = max(0, int(str(raw).strip()))
        except (TypeError, ValueError):
            self.status.configure(text="Ongeldige puntenwaarde.",
                                  text_color=DANGER)
            return
        if value == mcontent.block_points(block):
            return
        self._push_undo()
        block["points"] = value
        self._mark_dirty()
        self._render_blocks()

    def _panel_tags(self, block, raw):
        tags = [t.strip() for t in str(raw).split(",") if t.strip()]
        if list(block.get("tags") or []) == tags:
            return
        self._push_undo()
        block["tags"] = tags
        self._mark_dirty()
        self._render_blocks()

    def _panel_graph_fields(self, parent, block):
        ctk.CTkLabel(parent, text="GRAFIEK y = m·x + b", font=font("micro"),
                     text_color=MUTED).pack(anchor="w", padx=14, pady=(12, 2))
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=14)
        for key, placeholder in (("slope", "m"), ("intercept", "b")):
            ent = ctk.CTkEntry(row, placeholder_text=placeholder, height=30,
                               width=90)
            style_entry(ent, font=font("small", mono=True))
            ent.insert(0, str(block.get(key, "")))
            ent.pack(side="left", padx=(0, 6))
            ent.bind("<FocusOut>",
                     lambda _e, b=block, k=key, w=ent:
                     self._panel_graph_value(b, k, w.get()))
            ent.bind("<Return>",
                     lambda _e, b=block, k=key, w=ent:
                     self._panel_graph_value(b, k, w.get()))

    def _panel_graph_value(self, block, key, raw):
        try:
            value = float(str(raw).strip())
        except (TypeError, ValueError):
            self.status.configure(text="Voer een getal in.",
                                  text_color=DANGER)
            return
        if block.get(key) == value:
            return
        self._push_undo()
        block[key] = value
        self._mark_dirty("Grafiek bijgewerkt.")
        self._render_blocks()

    # ------------------------------------------------------------------
    # Document actions (menu)
    # ------------------------------------------------------------------

    def _doc_action(self, action):
        try:
            self.doc_menu.set("Document")
        except Exception:
            pass
        self._commit_edit()
        if action == "Opslaan":
            self.save_now()
        elif action == "PDF werkblad":
            self.export_worksheet()
        elif action == "PDF antwoordmodel":
            self.export_answers()
        elif action == "PDF werkblad (formules)":
            self.export_worksheet(engine="html")
        elif action == "PDF antwoorden (formules)":
            self.export_answers(engine="html")
        elif action == "Naar Whiteboard":
            self.send_to_whiteboard()
        elif action == "Nakijken":
            self.start_grading_mode()
        elif action == "Toetsweergave":
            self.start_exam_mode()

    def _insert_action(self, action):
        try:
            self.insert_menu.set("Invoegen")
        except Exception:
            pass
        self._commit_edit()
        if action == "Tekstblok":
            self.add_block("text", "Nieuwe instructie…")
            self._show_mode("editor")
        elif action == "Vraag":
            self.add_block("question", "")
            self._show_mode("editor")
        elif action == "Grafiek":
            self.add_graph()
        elif action == "Figuur":
            self.add_figure()
        elif action == tr("math_studio.insert_animation"):
            self.add_animation()
        elif action == "Sjabloon":
            self.apply_template()
        elif action == "Opgavengenerator":
            self._show_generator()
        elif action == "Vragenbank":
            self._show_mode("bank")

    # ------------------------------------------------------------------
    # Library / bank views
    # ------------------------------------------------------------------

    def _render_document_list(self):
        for widget in self.library_list.winfo_children():
            widget.destroy()
        docs = [d for d in self.documents if isinstance(d, dict)]
        self.library_count.configure(text=f"{len(docs)} document(en)")
        if not docs:
            empty_state(self.library_list, icon="▤",
                        title="Nog geen werkbladen",
                        hint="Maak een nieuw werkblad of open een "
                             "bestaand document.").pack(fill="both",
                                                       expand=True,
                                                       pady=40)
            return
        for doc in docs:
            title = doc.get("title") or "Naamloos werkblad"
            n = len(doc.get("blocks", []))
            updated = str((doc.get("meta") or {}).get("updated", ""))[:10]
            sub = f"{n} blok(ken)" + (f" · {updated}" if updated else "")
            row = ctk.CTkFrame(self.library_list, fg_color=PANEL,
                               corner_radius=10, border_width=1,
                               border_color=BORDER, height=46)
            row.pack(fill="x", pady=3, padx=4)
            row.pack_propagate(False)
            ctk.CTkLabel(row, text=title, font=font("small", "bold"),
                         text_color=TEXT, anchor="w").pack(side="left",
                                                            padx=12)
            ctk.CTkLabel(row, text=sub, font=font("micro"),
                         text_color=MUTED).pack(side="right", padx=(0, 34))
            for w in row.winfo_children():
                w.bind("<Button-1>",
                       lambda _e, d=doc: self.open_document(d))
            del_btn = icon_button(row, "×",
                                  lambda d=doc: self._delete_document(d),
                                  size=22)
            del_btn.place(relx=1.0, x=-6, rely=0.5, anchor="e")

    def _delete_document(self, doc):
        if not messagebox.askyesno(
                "Math Studio",
                f"Document '{doc.get('title', 'Naamloos')}' verwijderen?",
                parent=self.window):
            return
        was_current = self.document is doc
        self._editors = None
        self._invalidate_formula()
        self.documents = [d for d in self.documents if d is not doc]
        save_documents(self.documents)
        if was_current:
            self.document = blank_document()
            self._undo.clear()
            self._redo.clear()
            self.selected = None
            self._load_document_into_editor()
            self._render_blocks()
            self._set_save_state("empty")
            self._show_mode("editor")
        self._render_document_list()
        self.status.configure(text="Document verwijderd.", text_color=MUTED)

    def _bank_items(self):
        try:
            return load_question_bank()
        except Exception:
            return []

    def _render_bank(self):
        for widget in self.bank_list.winfo_children():
            widget.destroy()
        items = self._bank_items()
        query = ""
        try:
            query = self.bank_search.get().strip().lower()
        except Exception:
            pass
        if query:
            items = [b for b in items
                     if query in mcontent.block_prompt_text(b).lower()
                     or query in mcontent.block_answer_text(b).lower()
                     or query in str(b.get("topic", "")).lower()]
        self.bank_count.configure(text=f"{len(items)} vraag/vragen")
        if not items:
            if query:
                empty_state(self.bank_list, icon="⌕",
                            title=f"Geen resultaten voor '{query}'",
                            hint="Probeer een andere zoekterm.").pack(
                    fill="both", expand=True, pady=40)
            else:
                empty_state(self.bank_list, icon="≡",
                            title="Vragenbank is leeg",
                            hint="Sla vragen op vanuit een blok via het "
                                 "⋯-menu.").pack(fill="both", expand=True,
                                                pady=40)
            return
        for item in items:
            prompt = mcontent.block_prompt_text(item) or "(leeg)"
            meta = f"{mcontent.block_points(item)} pt"
            lvl = item.get("level") or ""
            topic = item.get("topic") or ""
            extras = " · ".join(x for x in (lvl, topic) if x)
            if extras:
                meta += f" · {extras}"
            card = ctk.CTkFrame(self.bank_list, fg_color=PANEL,
                                corner_radius=10, border_width=1,
                                border_color=BORDER)
            card.pack(fill="x", pady=3, padx=4)
            ctk.CTkLabel(card, text=prompt, font=font("small"),
                         text_color=TEXT, anchor="w", justify="left",
                         wraplength=640).pack(anchor="w", padx=12,
                                              pady=(8, 0))
            ctk.CTkLabel(card, text=meta, font=font("micro"),
                         text_color=MUTED, anchor="w").pack(anchor="w",
                                                            padx=12,
                                                            pady=(0, 8))
            card.bind("<Button-1>",
                      lambda _e, b=item: self._insert_bank_question(b))
            for w in card.winfo_children():
                w.bind("<Button-1>",
                       lambda _e, b=item: self._insert_bank_question(b))

    def _insert_bank_question(self, item):
        self._commit_edit()
        self._push_undo()
        clone = json.loads(json.dumps(item, ensure_ascii=False))
        clone["id"] = new_block("question", "")["id"]
        self.document.setdefault("blocks", []).append(clone)
        self.selected = clone.get("id")
        self._mark_dirty("Vraag uit bank toegevoegd.")
        self._show_mode("editor")

    # ------------------------------------------------------------------
    # Generator / graph / figure / template (bestaande functionaliteit)
    # ------------------------------------------------------------------

    def _show_generator(self):
        self._show_mode("editor")
        dialog = ctk.CTkToplevel(self.window)
        dialog.title("Opgavengenerator")
        dialog.geometry("390x320")
        dialog.configure(fg_color=BG)
        dialog.transient(self.window)
        from ui.motion import animate_popup
        animate_popup(dialog)
        ctk.CTkLabel(dialog, text="OPGAVENGENERATOR",
                     font=font("title", "bold"),
                     text_color=TEXT).pack(pady=(22, 12))
        topic = ctk.CTkOptionMenu(dialog, values=list(TOPICS), height=36,
                                  fg_color=PANEL, button_color=PANEL_HOVER,
                                  text_color=TEXT, font=font("small"))
        topic.pack(fill="x", padx=24, pady=5)
        level = ctk.CTkOptionMenu(dialog, values=list(LEVELS), height=36,
                                  fg_color=PANEL, button_color=PANEL_HOVER,
                                  text_color=TEXT, font=font("small"))
        level.pack(fill="x", padx=24, pady=5)
        count = ctk.CTkEntry(dialog, placeholder_text="Aantal opgaven (1-30)",
                             height=36)
        style_entry(count, font=font("small", mono=True))
        count.insert(0, "5")
        count.pack(fill="x", padx=24, pady=5)

        def generate():
            try:
                items = generate_questions(topic.get(), level.get(),
                                           int(count.get()))
            except ValueError:
                self.status.configure(
                    text="Voer een aantal van 1 t/m 30 in.",
                    text_color=DANGER)
                return
            self._commit_edit()
            self._push_undo()
            self.document.setdefault("blocks", []).extend(items)
            self.document["level"] = level.get()
            self._mark_dirty(f"{len(items)} opgaven toegevoegd.")
            self._render_blocks()
            dialog.destroy()

        primary(dialog, "Opgaven genereren", generate).pack(
            fill="x", padx=24, pady=14)

    def add_graph(self):
        self._commit_edit()
        dialog = ctk.CTkInputDialog(
            text="Voer helling en startwaarde in als m,b (bijv. 2,-3).",
            title="Lineaire grafiek")
        from core import text_limits
        text_limits.guard_paste(dialog.entry, "formula")
        value = dialog.get_input()
        try:
            slope, intercept = (float(x.strip()) for x in value.split(","))
        except (AttributeError, ValueError):
            self.status.configure(text="Grafiek niet toegevoegd: gebruik m,b.",
                                  text_color=DANGER)
            return
        prompt = (f"Teken de grafiek y = {slope:g}x "
                  f"{'+' if intercept >= 0 else '−'} {abs(intercept):g}.")
        self._push_undo()
        self.document.setdefault("blocks", []).append(
            new_block("graph", prompt,
                      f"y = {slope:g}x {'+' if intercept >= 0 else '−'} "
                      f"{abs(intercept):g}", slope=slope, intercept=intercept))
        self._mark_dirty("Lineaire grafiek toegevoegd.")
        self._render_blocks()

    def add_figure(self):
        self._commit_edit()
        dialog = ctk.CTkInputDialog(
            text="Kies: rectangle, triangle, circle of cuboid.",
            title="Meetkundige figuur")
        from core import text_limits
        text_limits.guard_paste(dialog.entry, "title")
        figure = (dialog.get_input() or "").strip().lower()
        if figure not in {"rectangle", "triangle", "circle", "cuboid"}:
            self.status.configure(text="Geen geldige figuur gekozen.",
                                  text_color=DANGER)
            return
        self._push_undo()
        self.document.setdefault("blocks", []).append(
            new_block("question",
                      f"Bestudeer de {figure}-figuur en noteer de relevante "
                      "afmetingen.", "", "", figure=figure))
        self._mark_dirty("Meetkundige figuur toegevoegd.")
        self._render_blocks()

    def add_animation(self):
        """Create a validated animation block within the ordinary document flow."""
        self._commit_edit()
        self._push_undo()
        block = animation_block(title=tr("math_studio.animation_untitled"))
        self.document.setdefault("blocks", []).append(block)
        self.selected = block["id"]
        self._mark_dirty(tr("math_studio.animation_added"))
        self._render_blocks()
        self.edit_animation(block)

    def open_animation_preview(self, block):
        """Open the isolated preview; it never touches a Whiteboard document."""
        try:
            from core.math_animation_preview_client import MathAnimationPreviewClient
            client = getattr(self, "_animation_preview_client", None)
            if client is None:
                client = MathAnimationPreviewClient()
                self._animation_preview_client = client
            client.start_preview()
            client.initialize_animation(get_animation_spec(block))
            self.status.configure(text=tr("math_studio.animation_preview_opened"),
                                  text_color=CYAN)
        except Exception as error:
            self.status.configure(text=tr("math_studio.animation_preview_error", error=error),
                                  text_color=DANGER)

    def edit_animation(self, block):
        """Edit a compact safe subset; rendering remains in the Whiteboard runtime."""
        try:
            spec = get_animation_spec(block)
        except ValueError as error:
            self.status.configure(text=str(error), text_color=DANGER)
            return
        dialog = ctk.CTkToplevel(self.window)
        dialog.title(tr("math_studio.animation_editor_title"))
        dialog.geometry(clamp_geometry_to_work_area(dialog, "980x700"))
        dialog.transient(self.window)
        dialog.grab_set()
        dialog.configure(fg_color=BG)
        fields = ctk.CTkFrame(dialog, fg_color="transparent")
        fields.pack(fill="both", expand=True, padx=22, pady=18)
        values = {}

        def entry(key, label, value):
            ctk.CTkLabel(fields, text=label, font=font("micro"),
                         text_color=MUTED).pack(anchor="w", pady=(7, 2))
            widget = ctk.CTkEntry(fields, height=32)
            style_entry(widget, font=font("small"))
            widget.insert(0, str(value))
            widget.pack(fill="x")
            values[key] = widget

        existing = (spec.get("scene") or {}).get("entities") or []
        curve = next((e.get("expression", "") for e in existing
                      if isinstance(e, dict) and e.get("type") == "curve"), "")
        parameters = (spec.get("scene") or {}).get("parameters") or {}
        entry("title", tr("math_studio.animation_title"),
              mdisplay.block_field_display(block, "prompt") or
              tr("math_studio.animation_untitled"))
        entry("duration", tr("math_studio.animation_duration"),
              spec.get("duration_ms", 4000))
        entry("expression", tr("math_studio.animation_expression"), curve)
        entry("parameter", tr("math_studio.animation_parameter"),
              next(iter(parameters.keys()), ""))
        loop = ctk.BooleanVar(value=bool(spec.get("loop")))
        ctk.CTkCheckBox(fields, text=tr("math_studio.animation_loop"),
                        variable=loop, text_color=TEXT).pack(anchor="w", pady=(12, 8))
        feedback = ctk.CTkLabel(fields, text="", font=font("micro"),
                                text_color=DANGER, justify="left", wraplength=460)
        feedback.pack(fill="x")

        workspace = ctk.CTkFrame(fields, fg_color="transparent")
        workspace.pack(fill="both", expand=True, pady=(10, 0))
        objects = ctk.CTkFrame(workspace, fg_color=PANEL, corner_radius=10)
        objects.pack(side="left", fill="both", expand=True, padx=(0, 5))
        timeline = ctk.CTkFrame(workspace, fg_color=PANEL, corner_radius=10)
        timeline.pack(side="left", fill="both", expand=True, padx=5)
        parameters_panel = ctk.CTkFrame(workspace, fg_color=PANEL, corner_radius=10)
        parameters_panel.pack(side="left", fill="both", expand=True, padx=(5, 0))
        selected_entity = [None]
        selected_event = [None]
        object_rows = ctk.CTkScrollableFrame(objects, fg_color="transparent", height=190)
        object_rows.pack(fill="both", expand=True, padx=8, pady=8)
        event_rows = ctk.CTkScrollableFrame(timeline, fg_color="transparent", height=190)
        event_rows.pack(fill="both", expand=True, padx=8, pady=8)

        def preview_update(play=False):
            try:
                from core.math_animation_preview_client import MathAnimationPreviewClient
                client = getattr(self, "_animation_preview_client", None)
                if client is None:
                    client = MathAnimationPreviewClient(); self._animation_preview_client = client
                client.start_preview()
                if client.host.session.commands:
                    client.update_animation(spec)
                else:
                    client.initialize_animation(spec)
                if play: client.play()
            except Exception as error:
                feedback.configure(text=tr("math_studio.animation_preview_error", error=error))

        def refresh_workspace():
            for parent in (object_rows, event_rows, parameters_panel):
                for child in parent.winfo_children(): child.destroy()
            ctk.CTkLabel(objects, text=tr("math_studio.animation_objects"), font=font("micro", "bold"), text_color=CYAN).place(x=10, y=8)
            for entity in spec["scene"]["entities"]:
                ident, typ = entity["id"], entity["type"]
                ctk.CTkButton(object_rows, text=f"● {ident} · {typ}", anchor="w", height=27,
                    fg_color=PANEL_HOVER if selected_entity[0] == ident else "transparent",
                    command=lambda value=ident: (selected_entity.__setitem__(0, value), refresh_workspace())).pack(fill="x", pady=1)
            row = ctk.CTkFrame(objects, fg_color="transparent"); row.place(relx=.5, rely=1, anchor="s", y=-7)
            primary(row, "+", lambda: add_entity("point"), kind="ghost", width=30, height=26).pack(side="left", padx=1)
            primary(row, "ƒ", lambda: add_entity("curve"), kind="ghost", width=30, height=26).pack(side="left", padx=1)
            primary(row, "⧉", duplicate_selected, kind="ghost", width=30, height=26).pack(side="left", padx=1)
            primary(row, "×", remove_selected, kind="danger", width=30, height=26).pack(side="left", padx=1)
            ctk.CTkLabel(timeline, text=tr("math_studio.animation_timeline"), font=font("micro", "bold"), text_color=CYAN).place(x=10, y=8)
            playhead = ctk.CTkSlider(timeline, from_=0, to=max(1, spec["duration_ms"]), number_of_steps=max(1, spec["duration_ms"] // 100))
            playhead.set(0); playhead.pack(fill="x", padx=10, pady=(30, 3))
            playhead.configure(command=lambda value: seek_preview(value))
            for index, event in enumerate(spec["timeline"]):
                ctk.CTkButton(event_rows, text=f"{event['at_ms']} ms · {event['action']} · {event['target']}", anchor="w", height=26,
                    fg_color=PANEL_HOVER if selected_event[0] == index else "transparent",
                    command=lambda value=index: (selected_event.__setitem__(0, value), refresh_workspace())).pack(fill="x", pady=1)
            controls = ctk.CTkFrame(timeline, fg_color="transparent"); controls.place(relx=.5, rely=1, anchor="s", y=-7)
            primary(controls, "+", add_event, kind="ghost", width=30, height=26).pack(side="left", padx=1)
            primary(controls, "⧉", duplicate_event, kind="ghost", width=30, height=26).pack(side="left", padx=1)
            primary(controls, "×", remove_event, kind="danger", width=30, height=26).pack(side="left", padx=1)
            ctk.CTkLabel(parameters_panel, text=tr("math_studio.animation_parameters"), font=font("micro", "bold"), text_color=CYAN).pack(anchor="w", padx=10, pady=(8, 4))
            entity = next((item for item in spec["scene"]["entities"] if item["id"] == selected_entity[0]), None)
            if entity:
                ctk.CTkLabel(parameters_panel, text=tr("math_studio.animation_properties"), font=font("micro", "bold"), text_color=CYAN).pack(anchor="w", padx=10, pady=(8, 2))
                prop_values = {}
                for key, value in (("x", (entity.get("position") or {}).get("x", "")),
                                   ("y", (entity.get("position") or {}).get("y", "")),
                                   ("expression", entity.get("expression", "")),
                                   ("color", (entity.get("style") or {}).get("color", "#568DD1"))):
                    ctk.CTkLabel(parameters_panel, text=key, font=font("micro"), text_color=MUTED).pack(anchor="w", padx=10)
                    field = ctk.CTkEntry(parameters_panel, height=26); style_entry(field, font=font("micro")); field.insert(0, str(value)); field.pack(fill="x", padx=10, pady=(0, 2)); prop_values[key] = field
                primary(parameters_panel, tr("math_studio.animation_apply_properties"),
                        lambda ident=entity["id"], values=prop_values: apply_properties(ident, values),
                        kind="ghost", height=26).pack(fill="x", padx=10, pady=(3, 6))
            for name, definition in spec["scene"].get("parameters", {}).items():
                ctk.CTkLabel(parameters_panel, text=name, font=font("micro"), text_color=MUTED).pack(anchor="w", padx=10)
                slider = ctk.CTkSlider(parameters_panel, from_=definition["min"], to=definition["max"], number_of_steps=max(1, round((definition["max"]-definition["min"])/definition["step"])))
                slider.set(definition["value"]); slider.pack(fill="x", padx=10, pady=(0, 5))
                slider.configure(command=lambda value, key=name: set_parameter(key, value))

        def add_entity(kind):
            nonlocal spec
            ident = "obj_" + uuid4().hex[:8]
            entity = {"id": ident, "type": kind, "position": {"x": 0, "y": 0}}
            if kind == "curve": entity.update({"expression": "x", "style": {"color": "#568DD1"}})
            spec = replace_entity(spec, entity); selected_entity[0] = ident; refresh_workspace(); preview_update()

        def duplicate_selected():
            nonlocal spec
            if selected_entity[0]:
                ident = "obj_" + uuid4().hex[:8]; spec = duplicate_entity(spec, selected_entity[0], ident); selected_entity[0] = ident; refresh_workspace(); preview_update()

        def remove_selected():
            nonlocal spec
            if selected_entity[0]: spec = remove_entity(spec, selected_entity[0]); selected_entity[0] = None; refresh_workspace(); preview_update()

        def add_event():
            nonlocal spec
            if selected_entity[0]: spec = replace_timeline_event(spec, None, {"at_ms": 0, "action": "show", "target": selected_entity[0]}); refresh_workspace(); preview_update()

        def remove_event():
            nonlocal spec
            index = selected_event[0] if selected_event[0] is not None else len(spec["timeline"]) - 1
            if spec["timeline"]: spec = remove_timeline_event(spec, index); selected_event[0] = None; refresh_workspace(); preview_update()

        def duplicate_event():
            nonlocal spec
            if selected_event[0] is not None:
                event = spec["timeline"][selected_event[0]]
                spec = duplicate_timeline_event(spec, selected_event[0], min(spec["duration_ms"], event["at_ms"] + 100))
                refresh_workspace(); preview_update()

        def seek_preview(value):
            try:
                client = getattr(self, "_animation_preview_client", None)
                if client is not None: client.seek(int(value))
            except Exception as error:
                feedback.configure(text=tr("math_studio.animation_preview_error", error=error))

        def apply_properties(ident, fields):
            nonlocal spec
            try:
                entity = next(item for item in spec["scene"]["entities"] if item["id"] == ident)
                changes = {"position": {"x": float(fields["x"].get()), "y": float(fields["y"].get())},
                           "style": {**(entity.get("style") or {}), "color": fields["color"].get().strip()}}
                if fields["expression"].get().strip(): changes["expression"] = fields["expression"].get().strip()
                spec = update_entity_properties(spec, ident, **changes)
            except (ValueError, KeyError) as error:
                feedback.configure(text=tr("math_studio.animation_invalid", error=error)); return
            refresh_workspace(); preview_update()

        def set_parameter(name, value):
            nonlocal spec
            parameters = dict(spec["scene"].get("parameters") or {}); definition = dict(parameters[name]); definition["value"] = value; parameters[name] = definition
            spec = edit_animation_spec(spec, parameters=parameters); preview_update()

        refresh_workspace()

        def save():
            nonlocal spec
            try:
                duration = int(values["duration"].get().strip())
                scene = dict(spec.get("scene") or {})
                entities = [dict(entity) for entity in scene.get("entities", [])]
                expression = values["expression"].get().strip()
                if expression:
                    curve_entity = next((entity for entity in entities if entity.get("type") == "curve"), None)
                    if curve_entity is None:
                        entities.append({"id": "curve_main", "type": "curve", "expression": expression,
                                         "style": {"color": "#568DD1"}})
                    else:
                        curve_entity["expression"] = expression
                name = values["parameter"].get().strip()
                parameters = dict(scene.get("parameters") or {})
                if name and name not in parameters:
                    parameters[name] = {"min": -5, "max": 5, "value": 1, "step": 0.1}
                spec = edit_animation_spec(spec, entities=entities, parameters=parameters,
                                           duration_ms=duration, loop=bool(loop.get()))
                self._push_undo()
                set_animation_spec(block, spec)
                title = (values["title"].get().strip()
                         or tr("math_studio.animation_untitled"))
                block["content"] = {"format": "inline",
                                    "segments": [{"t": "text", "v": title}]}
            except (TypeError, ValueError) as error:
                feedback.configure(text=tr("math_studio.animation_invalid", error=str(error)))
                return
            self._mark_dirty(tr("math_studio.animation_updated"))
            self._render_blocks()
            preview_update()
            dialog.destroy()

        buttons = ctk.CTkFrame(fields, fg_color="transparent")
        buttons.pack(fill="x", pady=(12, 0))
        primary(buttons, tr("math_studio.animation_preview"),
                lambda: self.open_animation_preview(block), kind="ghost",
                height=30).pack(side="left")
        primary(buttons, tr("math_studio.save"), save, height=30).pack(side="right")

    def apply_template(self):
        self._commit_edit()
        self._invalidate_formula()
        self._push_undo()
        old_id = self.document.get("id")
        self.document = blank_document()
        # behoud het document-id zodat registry en undo consistent blijven
        self.document["id"] = old_id
        self.document.update({
            "title": "Wiskundewerkblad",
            "subtitle": "Naam: ____________________   Klas: ______   "
                        "Datum: __________"})
        self.document["blocks"] = [
            new_block("text",
                      "Lees elke vraag zorgvuldig. Laat je berekeningen zien."),
            new_block("question", "Voorbeeldvraag: bereken 3 × 7.", "21",
                      "3 × 7 = 21.")]
        for i, doc in enumerate(self.documents):
            if doc.get("id") == self.document.get("id"):
                self.documents[i] = self.document
                break
        self.selected = None
        self._editors = None
        self._load_document_into_editor()
        self._mark_dirty("Sjabloon toegepast.")
        self._render_blocks()

    def new_document(self):
        self._commit_edit()
        self._invalidate_formula()
        if self._dirty:
            self._save_now()
        self.document = blank_document()
        self._undo.clear()
        self._redo.clear()
        self.selected = None
        self._editors = None
        self._load_document_into_editor()
        self._render_blocks()
        self._set_save_state("empty")
        self.status.configure(text="Nieuw werkblad.", text_color=MUTED)
        self._show_mode("editor")

    def open_document(self, document):
        self._commit_edit()
        self._invalidate_formula()
        if self._dirty:
            self._save_now()
        self.document = document
        self._undo.clear()
        self._redo.clear()
        self.selected = None
        self._editors = None
        self._load_document_into_editor()
        self._render_blocks()
        self.status.configure(text="Werkblad geopend.", text_color=CYAN)
        self._show_mode("editor")

    def _ensure_registered(self):
        """Zorg dat het huidige document in self.documents staat."""
        did = self.document.get("id")
        if any(d.get("id") == did for d in self.documents):
            return
        self.documents.append(self.document)

    # ------------------------------------------------------------------
    # Exam / grading / whiteboard / bank / export
    # ------------------------------------------------------------------

    def _exam_blocks(self):
        return [b for b in self.document.get("blocks", [])
                if mcontent.block_type(b) in EXAM_TYPES]

    @staticmethod
    def _normalize_answer(text):
        import re
        t = str(text or "").strip().lower()
        t = t.replace("−", "-").replace("×", "*").replace("÷", "/").replace(",", ".")
        t = re.sub(r"\s+", "", t)
        t = t.replace("x^2", "x**2").replace("^", "**")
        return t.rstrip(".")

    @classmethod
    def _answers_match(cls, expected, given):
        exp, got = cls._normalize_answer(expected), cls._normalize_answer(given)
        if not exp or not got:
            return False
        if exp == got:
            return True
        try:
            from fractions import Fraction
            fe = Fraction(exp) if "/" in exp else Fraction(exp)
            fg = Fraction(got) if "/" in got else Fraction(got)
            if fe == fg:
                return True
        except Exception:
            pass
        try:
            if abs(float(exp) - float(got)) < 1e-6:
                return True
        except Exception:
            pass
        try:
            from core.math_verifier import verify_algebraic_equivalence
            if verify_algebraic_equivalence(expected, given).is_verified:
                return True
        except Exception:
            pass
        return False

    def start_exam_mode(self):
        self._commit_edit()
        blocks = self._exam_blocks()
        if not blocks:
            self.status.configure(
                text="Geen vragen in dit document voor de toetsmodus.",
                text_color=DANGER)
            return
        screen = ctk.CTkToplevel(self.window)
        screen.title("TOETS — " + (self.document.get("title") or "Werkblad"))
        screen.attributes("-fullscreen", True)
        screen.configure(fg_color="#F7F9FB")
        from ui.motion import fade_in
        fade_in(screen, steps=8)
        header = ctk.CTkFrame(screen, fg_color="#09111D", height=64,
                              corner_radius=0)
        header.pack(fill="x")
        ctk.CTkLabel(header,
                     text=(self.document.get("title") or "TOETS").upper(),
                     font=("Segoe UI", 22, "bold"),
                     text_color="#EAF8FF").pack(side="left", padx=24, pady=14)
        ctk.CTkLabel(header, text="Druk op Escape om af te sluiten",
                     text_color="#91AABD").pack(side="right", padx=24)
        body = ctk.CTkScrollableFrame(screen, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=40, pady=24)
        for index, block in enumerate(blocks, 1):
            card = ctk.CTkFrame(body, fg_color="#FFFFFF", corner_radius=10)
            card.pack(fill="x", pady=8)
            text = (f"{index}. "
                    f"{mdisplay.block_field_display(block, 'prompt')}")
            if block.get("points") not in (None, "", 1):
                text += f"   ({block['points']} pt)"
            ctk.CTkLabel(card, text=text, font=("Segoe UI", 17),
                         text_color="#111820", anchor="w", justify="left",
                         wraplength=1100).pack(anchor="w", padx=20,
                                               pady=(14, 4))
            if mcontent.block_type(block) == "graph":
                ctk.CTkLabel(card, text="Teken hier je grafiek.",
                             font=("Segoe UI", 13, "italic"),
                             text_color="#666666", anchor="w").pack(
                    anchor="w", padx=20, pady=(0, 12))
            else:
                ctk.CTkLabel(card,
                             text="Antwoord: ______________________________",
                             font=("Segoe UI", 15), text_color="#245E86",
                             anchor="w").pack(anchor="w", padx=20,
                                              pady=(0, 14))
        screen.bind("<Escape>", lambda _e: screen.destroy())

    def start_grading_mode(self):
        self._commit_edit()
        blocks = self._exam_blocks()
        if not blocks:
            self.status.configure(text="Geen vragen om na te kijken.",
                                  text_color=DANGER)
            return
        dialog = ctk.CTkToplevel(self.window)
        dialog.title("Nakijken — " + (self.document.get("title") or "Werkblad"))
        dialog.geometry("760x640")
        dialog.configure(fg_color=BG)
        dialog.transient(self.window)
        from ui.motion import animate_popup
        animate_popup(dialog)
        ctk.CTkLabel(dialog, text="ANTWOORDEN VAN DE LEERLING",
                     font=font("title", "bold"),
                     text_color=TEXT).pack(anchor="w", padx=20, pady=(16, 6))
        frame = ctk.CTkScrollableFrame(dialog, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=16, pady=8)
        entries = []
        for index, block in enumerate(blocks, 1):
            card = ctk.CTkFrame(frame, fg_color=PANEL, corner_radius=8)
            card.pack(fill="x", pady=4)
            prompt = (f"{index}. "
                      f"{mdisplay.block_field_display(block, 'prompt')}")
            expected = (mdisplay.block_field_display(block, "answer")
                        or "—")
            ctk.CTkLabel(card, text=prompt, font=font("small", "bold"),
                         text_color=TEXT, anchor="w", wraplength=640,
                         justify="left").pack(anchor="w", padx=12,
                                              pady=(8, 2))
            ctk.CTkLabel(card,
                         text=f"Verwacht: {expected}  •  "
                              f"{mcontent.block_points(block)} pt",
                         font=font("small", mono=True), text_color=MUTED,
                         anchor="w").pack(anchor="w", padx=12)
            entry = ctk.CTkEntry(card, placeholder_text="Antwoord leerling",
                                 height=36)
            style_entry(entry, font=font("small", mono=True))
            entry.pack(fill="x", padx=12, pady=(4, 2))
            from core import text_limits
            text_limits.guard_paste(entry, "formula")
            verdict = ctk.CTkLabel(card, text="", font=font("small", "bold"),
                                   anchor="w")
            verdict.pack(anchor="w", padx=12, pady=(0, 8))
            entries.append((block, entry, verdict))

        score_label = ctk.CTkLabel(dialog, text="",
                                   font=font("heading", "bold"),
                                   text_color=CYAN)
        score_label.pack(anchor="w", padx=20, pady=(0, 6))

        def grade():
            total = earned = 0
            for block, entry, verdict in entries:
                points = mcontent.block_points(block)
                total += points
                if self._answers_match(mcontent.block_answer_text(block),
                                       entry.get()):
                    earned += points
                    verdict.configure(text="✓ Juist", text_color="#7EE2A8")
                else:
                    verdict.configure(text="✗ Fout", text_color=DANGER)
            score_label.configure(text=f"Score: {earned}/{total} punten")

        primary(dialog, "CONTROLEER ALLES", grade).pack(
            fill="x", padx=20, pady=(4, 16))

    def send_to_whiteboard(self, block=None):
        self._commit_edit()
        include_answers = bool(self.answers_var.get())
        if block is not None:
            document = {"title": self.document.get("title", "Werkblad"),
                        "subtitle": "", "blocks": [block]}
        else:
            if not self.document.get("blocks"):
                self.status.configure(
                    text="Voeg eerst blokken toe voordat je naar het "
                         "whiteboard stuurt.", text_color=DANGER)
                return
            document = self.document
        try:
            from core.whiteboard_bridge import document_to_items
            from apps.whiteboard import open_whiteboard
            items = document_to_items(document,
                                      include_answers=include_answers)
            if not items:
                self.status.configure(
                    text="Niets om naar het whiteboard te sturen.",
                    text_color=DANGER)
                return
            open_whiteboard(self.app, objects=items)
            scope = "blok" if block is not None else "werkblad"
            self.status.configure(
                text=f"{scope.capitalize()} naar Whiteboard gestuurd "
                     f"({len(items)} items).", text_color=CYAN)
        except Exception as error:
            messagebox.showerror("Math Studio",
                                 f"Kon niet naar Whiteboard sturen.\n{error}",
                                 parent=self.window)

    def send_block_to_whiteboard(self, block):
        self.send_to_whiteboard(block=block)

    def send_algebra_to_whiteboard(self):
        block = self._selected_block()
        raw = mcontent.block_prompt_text(block) if block else ""
        if not raw:
            self.status.configure(
                text="Selecteer een blok met een vergelijking.",
                text_color=DANGER)
            return
        has_relation = "=" in raw or any(
            op in raw for op in ("<=", ">=", "<", ">", "≤", "≥"))
        if not has_relation:
            self.status.configure(
                text="Geen vergelijking of ongelijkheid herkend in de tekst.",
                text_color=DANGER)
            return
        try:
            from core.algebra_engine import AlgebraEngine
            from core.whiteboard_bridge import algebra_result_to_items
            from apps.whiteboard import open_whiteboard
            if any(op in raw for op in ("<=", ">=", "≤", "≥", "<", ">")):
                res = AlgebraEngine.solve_inequality(raw)
            else:
                res = AlgebraEngine.solve_equation(raw)
            if res.error:
                self.status.configure(text=f"Kon niet oplossen: {res.error}",
                                      text_color=DANGER)
                return
            items = algebra_result_to_items(res)
            open_whiteboard(self.app, objects=items)
            self.status.configure(
                text="Algebra-oplossing met stappen naar Whiteboard "
                     "gestuurd.", text_color=CYAN)
        except Exception as error:
            messagebox.showerror(
                "Math Studio",
                f"Kon algebra niet naar Whiteboard sturen.\n{error}",
                parent=self.window)

    def save_block_to_bank(self, block):
        try:
            bank = load_question_bank()
            bank.append(json.loads(json.dumps(block, ensure_ascii=False)))
            save_question_bank(bank)
            self.status.configure(text="Vraag in vragenbank opgeslagen.",
                                  text_color=CYAN)
        except Exception as error:
            messagebox.showerror("Math Studio",
                                 f"Kon niet in bank opslaan.\n{error}",
                                 parent=self.window)

    def save_selected_to_bank(self):
        block = self._selected_block()
        if block:
            self.save_block_to_bank(block)

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------

    def _export(self, answers, engine="pillow"):
        self._commit_edit()
        self._commit_title()
        path = filedialog.asksaveasfilename(
            parent=self.window, defaultextension=".pdf",
            filetypes=[("PDF-document", "*.pdf")],
            initialfile=(self.document.get("title") or "werkblad")
            + (" - antwoorden" if answers else ""))
        if not path:
            return
        try:
            if engine == "html":
                try:
                    from core.math_html import draw_document_pdf_html
                    draw_document_pdf_html(self.document, path,
                                           answers=answers)
                    self.status.configure(
                        text=f"PDF (formules) opgeslagen: {path}",
                        text_color=CYAN)
                    return
                except Exception as html_error:
                    # Formule-route mislukt → nooit dataverlies:
                    # degradeer naar de beproefde Pillow-export.
                    draw_document_pdf(self.document, path,
                                      answers=answers)
                    self.status.configure(
                        text="Formule-PDF niet beschikbaar "
                             f"({html_error}); Pillow-export gebruikt.",
                        text_color=MUTED)
                    return
            draw_document_pdf(self.document, path, answers=answers)
            self.status.configure(text=f"PDF opgeslagen: {path}",
                                  text_color=CYAN)
        except OSError as error:
            messagebox.showerror("Math Studio",
                                 f"PDF kon niet worden opgeslagen.\n{error}",
                                 parent=self.window)

    def export_worksheet(self, engine="pillow"):
        self._export(False, engine=engine)

    def export_answers(self, engine="pillow"):
        self._export(True, engine=engine)


def open_math_studio(app, document_id=None):
    return MathStudio(app, document_id=document_id)
