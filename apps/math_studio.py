"""Math Studio: local worksheet, assessment and answer-key authoring."""
from __future__ import annotations

import customtkinter as ctk
from tkinter import filedialog, messagebox

from core.data_store import write_json
from core.math_studio import (blank_document, draw_document_pdf, generate_questions,
                              load_documents, load_question_bank, new_block,
                              save_documents, save_question_bank)
from core.window_manager import register_window
from ui.design import (
    ACCENT, BG, BG_ALT, BORDER, CYAN, MUTED, PANEL, PANEL_HOVER, TEXT, font,
    primary, menu_button, style_entry, style_scroll,
)


TOPICS = ("Breuken", "Procenten", "Verhoudingen", "Negatieve getallen", "Machten en wortels",
          "Lineaire verbanden", "Vergelijkingen", "Meetkunde", "Oppervlakte en inhoud", "Statistiek")
LEVELS = ("Basis", "Standaard", "Uitdaging")


class MathStudio:
    def __init__(self, app, document_id=None):
        self.app = app
        self.window = ctk.CTkToplevel(app)
        self.window.title("MarwanaOS // MATH STUDIO")
        self.window.geometry("1280x780")
        self.window.minsize(1050, 660)
        self.window.configure(fg_color=BG)
        register_window(self.window, "MATH STUDIO")
        self.documents = load_documents()
        self.document = blank_document()
        self.selected = None
        self.mode = "Documenten"
        self._build()
        self._render_document_list()
        self._render_blocks()
        if document_id:
            target = next((doc for doc in self.documents if doc.get("id") == document_id), None)
            if target:
                self.open_document(target)

    def _build(self):
        top = ctk.CTkFrame(self.window, fg_color=BG_ALT, height=60, corner_radius=0)
        top.pack(fill="x")
        ctk.CTkFrame(top, height=1, fg_color=BORDER, corner_radius=0).pack(fill="x", side="bottom")
        ctk.CTkLabel(top, text="∫", font=font("heading", "bold"), text_color=ACCENT).pack(side="left", padx=(18, 8), pady=12)
        ctk.CTkLabel(top, text="Math Studio", font=font("title", "bold"), text_color=TEXT).pack(side="left")
        ctk.CTkLabel(top, text="Werkbladen • toetsen • antwoordmodellen", font=font("small"), text_color=MUTED).pack(side="left", padx=14)
        self.answers_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(top, text="Antw. meesturen", variable=self.answers_var,
                        font=font("small"), text_color=MUTED, fg_color="#1D3145",
                        hover_color=PANEL_HOVER, checkmark_color=ACCENT).pack(side="right", padx=(0, 12), pady=10)
        primary(top, "TOETS", self.start_exam_mode, width=80).pack(side="right", padx=6, pady=10)
        primary(top, "NAKIJKEN", self.start_grading_mode, width=110).pack(side="right", padx=6, pady=10)
        primary(top, "Naar Whiteboard", self.send_to_whiteboard, width=140).pack(side="right", padx=(6, 18), pady=10)
        primary(top, "PDF antwoordmodel", self.export_answers, width=150).pack(side="right", padx=(6, 18), pady=10)
        primary(top, "PDF werkblad", self.export_worksheet, width=130).pack(side="right", padx=6, pady=10)
        primary(top, "Opslaan", self.save_document, width=90).pack(side="right", padx=6, pady=10)

        body = ctk.CTkFrame(self.window, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=14, pady=14)
        self.left = ctk.CTkFrame(body, width=215, fg_color=PANEL, corner_radius=14,
                                 border_width=1, border_color=BORDER)
        self.left.pack(side="left", fill="y", padx=(0, 10)); self.left.pack_propagate(False)
        self.center = ctk.CTkFrame(body, fg_color="#070B12", corner_radius=14,
                                   border_width=1, border_color=BORDER)
        self.center.pack(side="left", fill="both", expand=True, padx=(0, 10))
        self.right = ctk.CTkFrame(body, width=280, fg_color=PANEL, corner_radius=14,
                                  border_width=1, border_color=BORDER)
        self.right.pack(side="left", fill="y"); self.right.pack_propagate(False)

        ctk.CTkLabel(self.left, text="WERKRUIMTE", font=font("micro", "bold", mono=True), text_color=CYAN).pack(anchor="w", padx=14, pady=(16, 6))
        for label in ("Documenten", "Vragenbank", "Opgavengenerator", "Grafieken", "Figuren", "Sjablonen"):
            menu_button(self.left, label, lambda item=label: self.show_mode(item)).pack(fill="x", padx=8, pady=2)
        primary(self.left, "+  Nieuw werkblad", self.new_document, kind="accent", height=36, font=font("small", "bold")).pack(fill="x", padx=12, pady=(18, 8))
        self.document_list = ctk.CTkScrollableFrame(self.left, fg_color="transparent", height=330)
        style_scroll(self.document_list)
        self.document_list.pack(fill="both", expand=True, padx=8, pady=(4, 10))

        self.editor_header = ctk.CTkFrame(self.center, fg_color="transparent")
        self.editor_header.pack(fill="x", padx=18, pady=(18, 8))
        self.title_entry = ctk.CTkEntry(self.editor_header, placeholder_text="Titel van werkblad", height=42)
        style_entry(self.title_entry, font=font("title", "bold"))
        self.title_entry.pack(fill="x")
        self.subtitle_entry = ctk.CTkEntry(self.editor_header, placeholder_text="Ondertitel of instructie", height=34)
        style_entry(self.subtitle_entry, font=font("small"))
        self.subtitle_entry.pack(fill="x", pady=(7, 0))
        self.block_list = ctk.CTkScrollableFrame(self.center, fg_color="transparent")
        style_scroll(self.block_list)
        self.block_list.pack(fill="both", expand=True, padx=16, pady=(0, 12))

        ctk.CTkLabel(self.right, text="VRAAGINSTELLINGEN", font=font("micro", "bold", mono=True), text_color=CYAN).pack(anchor="w", padx=15, pady=(16, 8))
        self.block_prompt = ctk.CTkTextbox(self.right, height=125, fg_color="#070B12", font=font("small"), corner_radius=10, border_width=1, border_color=BORDER)
        self.block_prompt.pack(fill="x", padx=14)
        self.answer = ctk.CTkEntry(self.right, placeholder_text="Correct antwoord", height=36)
        style_entry(self.answer, font=font("small", mono=True))
        self.answer.pack(fill="x", padx=14, pady=(8, 4))
        self.explanation = ctk.CTkTextbox(self.right, height=84, fg_color="#070B12", font=font("small"), corner_radius=10, border_width=1, border_color=BORDER)
        self.explanation.pack(fill="x", padx=14, pady=4)
        self.points = ctk.CTkEntry(self.right, placeholder_text="Punten", width=80, height=34); style_entry(self.points, font=font("small", mono=True)); self.points.pack(anchor="w", padx=14, pady=4); self.points.insert(0, "1")
        self.level = ctk.CTkOptionMenu(self.right, values=list(LEVELS), height=36, fg_color=PANEL, button_color=PANEL_HOVER, text_color=TEXT, font=font("small")); self.level.pack(fill="x", padx=14, pady=4)
        primary(self.right, "Vraag bijwerken", self.update_selected).pack(fill="x", padx=14, pady=(8, 4))
        primary(self.right, "Nieuwe vraag toevoegen", self.add_manual_question).pack(fill="x", padx=14, pady=4)
        primary(self.right, "Bewaar in vragenbank", self.save_selected_to_bank).pack(fill="x", padx=14, pady=4)
        primary(self.right, "Stappen → Whiteboard", self.send_algebra_to_whiteboard).pack(fill="x", padx=14, pady=4)
        ctk.CTkLabel(self.right, text="FORMULES", font=font("micro", "bold", mono=True), text_color=CYAN).pack(anchor="w", padx=14, pady=(12, 4))
        formula_row = ctk.CTkFrame(self.right, fg_color="transparent"); formula_row.pack(fill="x", padx=12)
        for symbol in ("a/b", "x²", "√x", "( )", "≤", "π", "α", "Σ"):
            ctk.CTkButton(formula_row, text=symbol, width=29, height=28, fg_color="#17293B", hover_color=PANEL_HOVER,
                          command=lambda token=symbol: self.insert_formula(token)).pack(side="left", padx=1, pady=1)
        self.status = ctk.CTkLabel(self.right, text="Gereed", text_color=MUTED, wraplength=235, justify="left")
        self.status.pack(anchor="w", padx=14, pady=(12, 0))

    def show_mode(self, mode):
        self.mode = mode
        if mode == "Opgavengenerator": self._show_generator()
        elif mode == "Grafieken": self.add_graph()
        elif mode == "Figuren": self.add_figure()
        elif mode == "Sjablonen": self.apply_template()
        elif mode == "Vragenbank": self._show_question_bank()
        else: self.status.configure(text="Documenteditor actief.")

    def _show_generator(self):
        dialog = ctk.CTkToplevel(self.window); dialog.title("Opgavengenerator"); dialog.geometry("390x320"); dialog.configure(fg_color=BG); dialog.transient(self.window)
        from ui.motion import animate_popup; animate_popup(dialog)
        ctk.CTkLabel(dialog, text="OPGAVENGENERATOR", font=font("title", "bold"), text_color=TEXT).pack(pady=(22, 12))
        topic = ctk.CTkOptionMenu(dialog, values=list(TOPICS), height=36, fg_color=PANEL, button_color=PANEL_HOVER, text_color=TEXT, font=font("small")); topic.pack(fill="x", padx=24, pady=5)
        level = ctk.CTkOptionMenu(dialog, values=list(LEVELS), height=36, fg_color=PANEL, button_color=PANEL_HOVER, text_color=TEXT, font=font("small")); level.pack(fill="x", padx=24, pady=5)
        count = ctk.CTkEntry(dialog, placeholder_text="Aantal opgaven (1-30)", height=36); style_entry(count, font=font("small", mono=True)); count.insert(0, "5"); count.pack(fill="x", padx=24, pady=5)
        def generate():
            try: items = generate_questions(topic.get(), level.get(), int(count.get()))
            except ValueError: self.status.configure(text="Voer een aantal van 1 t/m 30 in.", text_color="#FF6B6B"); return
            self.document["blocks"].extend(items); self.document["level"] = level.get(); self._render_blocks(); self.status.configure(text=f"{len(items)} correcte opgaven toegevoegd.", text_color=CYAN); dialog.destroy()
        primary(dialog, "Opgaven genereren", generate).pack(fill="x", padx=24, pady=14)

    def _show_question_bank(self):
        bank = load_question_bank()
        dialog = ctk.CTkToplevel(self.window); dialog.title("Vragenbank"); dialog.geometry("520x480"); dialog.configure(fg_color=BG); dialog.transient(self.window)
        from ui.motion import animate_popup; animate_popup(dialog)
        frame = ctk.CTkScrollableFrame(dialog, fg_color="transparent"); frame.pack(fill="both", expand=True, padx=14, pady=14)
        if not bank: ctk.CTkLabel(frame, text="De vragenbank is nog leeg. Sla een geselecteerde vraag op vanuit de editor.", wraplength=420).pack(pady=30)
        for item in bank:
            ctk.CTkButton(frame, text=item.get("prompt", "Vraag"), anchor="w", height=46, corner_radius=10, fg_color=PANEL, hover_color=PANEL_HOVER, border_width=1, border_color=BORDER, text_color=TEXT, font=font("small"), command=lambda q=item: self._insert_bank_question(q, dialog)).pack(fill="x", pady=3)

    def _insert_bank_question(self, item, dialog):
        clone = dict(item); clone["id"] = new_block("question", "")["id"]; self.document["blocks"].append(clone); self._render_blocks(); dialog.destroy()

    def add_manual_question(self):
        prompt = self.block_prompt.get("1.0", "end-1c").strip()
        if not prompt: self.status.configure(text="Schrijf eerst een vraag of instructie.", text_color="#FF6B6B"); return
        self.document["blocks"].append(new_block("question", prompt, self.answer.get().strip(), self.explanation.get("1.0", "end-1c").strip(), self._point_value(), level=self.level.get()))
        self._clear_fields(); self._render_blocks(); self.status.configure(text="Vraag toegevoegd.", text_color=CYAN)

    def insert_formula(self, token):
        """Visual formula palette; symbols remain editable Unicode text in a block."""
        substitutions = {"a/b": "□/□", "x²": "x²", "√x": "√(□)", "( )": "(□)", "≤": " ≤ ", "π": "π", "α": "α", "Σ": "Σ"}
        self.block_prompt.insert("insert", substitutions[token])
        self.status.configure(text="Formulesymbool ingevoegd; vervang □ door je eigen waarden.", text_color=CYAN)

    def add_graph(self):
        dialog = ctk.CTkInputDialog(text="Voer helling en startwaarde in als m,b (bijv. 2,-3).", title="Lineaire grafiek")
        value = dialog.get_input()
        try: slope, intercept = (float(x.strip()) for x in value.split(","))
        except (AttributeError, ValueError): self.status.configure(text="Grafiek niet toegevoegd: gebruik m,b.", text_color="#FF6B6B"); return
        prompt = f"Teken de grafiek y = {slope:g}x {'+' if intercept >= 0 else '−'} {abs(intercept):g}."
        self.document["blocks"].append(new_block("graph", prompt, f"y = {slope:g}x {'+' if intercept >= 0 else '−'} {abs(intercept):g}", slope=slope, intercept=intercept))
        self._render_blocks(); self.status.configure(text="Lineaire grafiek toegevoegd.", text_color=CYAN)

    def add_figure(self):
        dialog = ctk.CTkInputDialog(text="Kies: rectangle, triangle, circle of cuboid.", title="Meetkundige figuur")
        figure = (dialog.get_input() or "").strip().lower()
        if figure not in {"rectangle", "triangle", "circle", "cuboid"}: self.status.configure(text="Geen geldige figuur gekozen.", text_color="#FF6B6B"); return
        self.document["blocks"].append(new_block("question", f"Bestudeer de {figure}-figuur en noteer de relevante afmetingen.", "", "", figure=figure))
        self._render_blocks(); self.status.configure(text="Meetkundige figuur toegevoegd.", text_color=CYAN)

    def apply_template(self):
        self.document = blank_document(); self.document.update({"title": "Wiskundewerkblad", "subtitle": "Naam: ____________________   Klas: ______   Datum: __________"})
        self.document["blocks"] = [new_block("text", "Lees elke vraag zorgvuldig. Laat je berekeningen zien."), new_block("question", "Voorbeeldvraag: bereken 3 × 7.", "21", "3 × 7 = 21.")]
        self._load_document_into_editor(); self._render_blocks(); self.status.configure(text="Sjabloon toegepast.", text_color=CYAN)

    def _point_value(self):
        try: return max(0, int(self.points.get()))
        except ValueError: return 1

    def _render_blocks(self):
        for widget in self.block_list.winfo_children(): widget.destroy()
        for index, block in enumerate(self.document["blocks"]):
            selected = block.get("id") == self.selected
            card = ctk.CTkFrame(self.block_list, fg_color="#1D3145" if selected else PANEL, corner_radius=11,
                                border_width=1, border_color=ACCENT if selected else BORDER)
            card.pack(fill="x", pady=4)
            title = "INSTRUCTIE" if block.get("kind") == "text" else "GRAFIEK" if block.get("kind") == "graph" else f"VRAAG {index + 1}"
            ctk.CTkButton(card, text=f"{title}\n{block.get('prompt', '')}", anchor="w", fg_color="transparent", hover_color=PANEL_HOVER, command=lambda b=block: self.select_block(b)).pack(side="left", fill="x", expand=True, padx=8, pady=6)
            ctk.CTkButton(card, text="→", width=28, fg_color="transparent", hover_color=PANEL_HOVER, command=lambda b=block: self.send_block_to_whiteboard(b)).pack(side="right", padx=1)
            for label, action in (("↑", lambda i=index: self.move_block(i, -1)), ("↓", lambda i=index: self.move_block(i, 1)), ("×", lambda i=index: self.delete_block(i))):
                ctk.CTkButton(card, text=label, width=28, fg_color="transparent", hover_color="#3A1E24", command=action).pack(side="right", padx=1)

    def select_block(self, block):
        self.selected = block["id"]; self.block_prompt.delete("1.0", "end"); self.block_prompt.insert("1.0", block.get("prompt", ""))
        self.answer.delete(0, "end"); self.answer.insert(0, block.get("answer", ""))
        self.explanation.delete("1.0", "end"); self.explanation.insert("1.0", block.get("explanation", ""))
        self.points.delete(0, "end"); self.points.insert(0, str(block.get("points", 1))); self.level.set(block.get("level", self.document.get("level", "Standaard"))); self._render_blocks()

    def update_selected(self):
        block = next((b for b in self.document["blocks"] if b["id"] == self.selected), None)
        if not block: self.status.configure(text="Selecteer eerst een vraag.", text_color="#FF6B6B"); return
        block.update(prompt=self.block_prompt.get("1.0", "end-1c").strip(), answer=self.answer.get().strip(), explanation=self.explanation.get("1.0", "end-1c").strip(), points=self._point_value(), level=self.level.get())
        self._render_blocks(); self.status.configure(text="Vraag bijgewerkt.", text_color=CYAN)

    def _clear_fields(self):
        self.selected = None; self.block_prompt.delete("1.0", "end"); self.answer.delete(0, "end"); self.explanation.delete("1.0", "end")

    def delete_block(self, index):
        self.document["blocks"].pop(index); self._clear_fields(); self._render_blocks()

    def move_block(self, index, direction):
        target = index + direction
        if 0 <= target < len(self.document["blocks"]): self.document["blocks"][index], self.document["blocks"][target] = self.document["blocks"][target], self.document["blocks"][index]; self._render_blocks()

    def new_document(self):
        self.document = blank_document(); self._clear_fields(); self._load_document_into_editor(); self._render_blocks(); self.status.configure(text="Nieuw werkblad.")

    def _load_document_into_editor(self):
        self.title_entry.delete(0, "end"); self.title_entry.insert(0, self.document.get("title", "")); self.subtitle_entry.delete(0, "end"); self.subtitle_entry.insert(0, self.document.get("subtitle", ""))

    def _commit_document_fields(self):
        self.document["title"] = self.title_entry.get().strip() or "Naamloos werkblad"; self.document["subtitle"] = self.subtitle_entry.get().strip()

    def save_document(self):
        self._commit_document_fields(); existing = next((i for i, doc in enumerate(self.documents) if doc.get("id") == self.document["id"]), None)
        if existing is None: self.documents.append(self.document)
        else: self.documents[existing] = self.document
        save_documents(self.documents); self._render_document_list(); self.status.configure(text="Werkblad lokaal opgeslagen.", text_color=CYAN)

    def _render_document_list(self):
        for widget in self.document_list.winfo_children(): widget.destroy()
        for doc in self.documents:
            primary(self.document_list, doc.get("title", "Naamloos werkblad"), lambda d=doc: self.open_document(d), height=36, anchor="w", fg_color="transparent", hover_color=PANEL_HOVER, text_color=TEXT, font=font("small")).pack(fill="x", pady=2)

    def open_document(self, document):
        self.document = document; self._clear_fields(); self._load_document_into_editor(); self._render_blocks(); self.status.configure(text="Werkblad geopend.", text_color=CYAN)

    def _export(self, answers):
        self._commit_document_fields(); path = filedialog.asksaveasfilename(parent=self.window, defaultextension=".pdf", filetypes=[("PDF-document", "*.pdf")], initialfile=(self.document["title"] or "werkblad") + (" - antwoorden" if answers else ""))
        if not path: return
        try: draw_document_pdf(self.document, path, answers=answers); self.status.configure(text=f"PDF opgeslagen: {path}", text_color=CYAN)
        except OSError as error: messagebox.showerror("Math Studio", f"PDF kon niet worden opgeslagen.\n{error}", parent=self.window)

    def export_worksheet(self): self._export(False)
    def export_answers(self): self._export(True)

    def send_to_whiteboard(self, block=None):
        """Send the worksheet (or a single block) to the Whiteboard."""
        include_answers = bool(self.answers_var.get())
        if block is not None:
            document = {"title": self.document.get("title", "Werkblad"), "subtitle": "", "blocks": [block]}
        else:
            if not self.document.get("blocks"):
                self.status.configure(text="Voeg eerst blokken toe voordat je naar het whiteboard stuurt.", text_color="#FF6B6B")
                return
            document = self.document
        try:
            from core.math_whiteboard_bridge import document_to_whiteboard_objects
            from apps.whiteboard import open_whiteboard
            objects = document_to_whiteboard_objects(document, include_answers=include_answers)
            if not objects:
                self.status.configure(text="Niets om naar het whiteboard te sturen.", text_color="#FF6B6B")
                return
            open_whiteboard(self.app, objects=objects)
            scope = "blok" if block is not None else "werkblad"
            self.status.configure(text=f"{scope.capitalize()} naar Whiteboard gestuurd ({len(objects)} objecten).", text_color=CYAN)
        except Exception as error:
            messagebox.showerror("Math Studio", f"Kon niet naar Whiteboard sturen.\n{error}", parent=self.window)

    def send_block_to_whiteboard(self, block):
        self.send_to_whiteboard(block=block)

    # ------------------------------------------------------------------
    # Toets-modus & nakijken
    # ------------------------------------------------------------------

    def _exam_blocks(self):
        return [b for b in self.document.get("blocks", []) if b.get("kind") in ("question", "graph")]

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
        # Numerieke vergelijking (breuken, decimalen, wortels)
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
        # Algebraïsche equivalentie via de wiskundige verifier
        try:
            from core.math_verifier import verify_algebraic_equivalence
            if verify_algebraic_equivalence(expected, given).is_verified:
                return True
        except Exception:
            pass
        return False

    def start_exam_mode(self):
        """Fullscreen student view: questions only, no answers or explanations."""
        blocks = self._exam_blocks()
        if not blocks:
            self.status.configure(text="Geen vragen in dit document voor de toetsmodus.", text_color="#FF6B6B")
            return
        screen = ctk.CTkToplevel(self.window)
        screen.title("TOETS — " + (self.document.get("title") or "Werkblad"))
        screen.attributes("-fullscreen", True)
        screen.configure(fg_color="#F7F9FB")
        from ui.motion import fade_in; fade_in(screen, steps=8)
        header = ctk.CTkFrame(screen, fg_color="#09111D", height=64, corner_radius=0)
        header.pack(fill="x")
        ctk.CTkLabel(header, text=(self.document.get("title") or "TOETS").upper(),
                     font=("Segoe UI", 22, "bold"), text_color="#EAF8FF").pack(side="left", padx=24, pady=14)
        ctk.CTkLabel(header, text="Druk op Escape om af te sluiten", text_color="#91AABD").pack(side="right", padx=24)
        body = ctk.CTkScrollableFrame(screen, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=40, pady=24)
        for index, block in enumerate(blocks, 1):
            card = ctk.CTkFrame(body, fg_color="#FFFFFF", corner_radius=10)
            card.pack(fill="x", pady=8)
            text = f"{index}. {block.get('prompt', '')}"
            if block.get("points") not in (None, "", 1):
                text += f"   ({block['points']} pt)"
            ctk.CTkLabel(card, text=text, font=("Segoe UI", 17), text_color="#111820",
                         anchor="w", justify="left", wraplength=1100).pack(anchor="w", padx=20, pady=(14, 4))
            if block.get("kind") == "graph":
                ctk.CTkLabel(card, text="Teken hier je grafiek.", font=("Segoe UI", 13, "italic"),
                             text_color="#666666", anchor="w").pack(anchor="w", padx=20, pady=(0, 12))
            else:
                ctk.CTkLabel(card, text="Antwoord: ______________________________", font=("Segoe UI", 15),
                             text_color="#245E86", anchor="w").pack(anchor="w", padx=20, pady=(0, 14))
        screen.bind("<Escape>", lambda _e: screen.destroy())

    def start_grading_mode(self):
        """Teacher grading dialog: enter student answers, auto-check each item."""
        blocks = self._exam_blocks()
        if not blocks:
            self.status.configure(text="Geen vragen om na te kijken.", text_color="#FF6B6B")
            return
        dialog = ctk.CTkToplevel(self.window)
        dialog.title("Nakijken — " + (self.document.get("title") or "Werkblad"))
        dialog.geometry("760x640")
        dialog.configure(fg_color=BG)
        dialog.transient(self.window)
        from ui.motion import animate_popup; animate_popup(dialog)
        ctk.CTkLabel(dialog, text="ANTWOORDEN VAN DE LEERLING", font=font("title", "bold"),
                     text_color=TEXT).pack(anchor="w", padx=20, pady=(16, 6))
        frame = ctk.CTkScrollableFrame(dialog, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=16, pady=8)
        entries = []
        for index, block in enumerate(blocks, 1):
            card = ctk.CTkFrame(frame, fg_color=PANEL, corner_radius=8)
            card.pack(fill="x", pady=4)
            prompt = f"{index}. {block.get('prompt', '')}"
            ctk.CTkLabel(card, text=prompt, font=font("small", "bold"), text_color=TEXT,
                         anchor="w", wraplength=640, justify="left").pack(anchor="w", padx=12, pady=(8, 2))
            ctk.CTkLabel(card, text=f"Verwacht: {block.get('answer', '—')}  •  {block.get('points', 1)} pt",
                         font=font("small", mono=True), text_color=MUTED, anchor="w").pack(anchor="w", padx=12)
            entry = ctk.CTkEntry(card, placeholder_text="Antwoord leerling", height=36)
            style_entry(entry, font=font("small", mono=True))
            entry.pack(fill="x", padx=12, pady=(4, 2))
            verdict = ctk.CTkLabel(card, text="", font=font("small", "bold"), anchor="w")
            verdict.pack(anchor="w", padx=12, pady=(0, 8))
            entries.append((block, entry, verdict))

        score_label = ctk.CTkLabel(dialog, text="", font=font("heading", "bold"), text_color=CYAN)
        score_label.pack(anchor="w", padx=20, pady=(0, 6))

        def grade():
            total = earned = 0
            for block, entry, verdict in entries:
                points = block.get("points", 1)
                try:
                    points = int(points)
                except (TypeError, ValueError):
                    points = 1
                total += points
                if self._answers_match(block.get("answer", ""), entry.get()):
                    earned += points
                    verdict.configure(text="✓ Juist", text_color="#7EE2A8")
                else:
                    verdict.configure(text="✗ Fout", text_color="#FF6B6B")
            score_label.configure(text=f"Score: {earned}/{total} punten")

        primary(dialog, "CONTROLEER ALLES", grade).pack(fill="x", padx=20, pady=(4, 16))

    def send_algebra_to_whiteboard(self):
        """Solve the selected block's equation and send steps to the Whiteboard."""
        block = next((b for b in self.document["blocks"] if b["id"] == self.selected), None)
        raw = (block.get("prompt", "") if block else "") or self.block_prompt.get("1.0", "end-1c").strip()
        if not raw:
            self.status.configure(text="Selecteer een blok of typ een vergelijking.", text_color="#FF6B6B")
            return
        has_relation = "=" in raw or any(op in raw for op in ("<=", ">=", "<", ">", "≤", "≥"))
        if not has_relation:
            self.status.configure(text="Geen vergelijking of ongelijkheid herkend in de tekst.", text_color="#FF6B6B")
            return
        try:
            from core.whiteboard.algebra_engine import AlgebraEngine
            from core.whiteboard.models import AlgebraBlockObject
            from apps.whiteboard import open_whiteboard
            if any(op in raw for op in ("<=", ">=", "≤", "≥", "<", ">")):
                res = AlgebraEngine.solve_inequality(raw)
            else:
                res = AlgebraEngine.solve_equation(raw)
            if res.error:
                self.status.configure(text=f"Kon niet oplossen: {res.error}", text_color="#FF6B6B")
                return
            step_dicts = [s.to_dict() for s in res.steps]
            blk = AlgebraBlockObject(
                x=0.0, y=0.0, title=f"Algebra ({res.kind})",
                original_expression=res.original, solutions=res.solutions,
                steps=step_dicts, interval_notation=res.interval_notation,
            )
            open_whiteboard(self.app, objects=[blk])
            self.status.configure(text="Algebra-oplossing met stappen naar Whiteboard gestuurd.", text_color=CYAN)
        except Exception as error:
            messagebox.showerror("Math Studio", f"Kon algebra niet naar Whiteboard sturen.\n{error}", parent=self.window)

    def save_selected_to_bank(self):
        block = next((b for b in self.document["blocks"] if b["id"] == self.selected), None)
        if not block: return
        bank = load_question_bank(); bank.append(dict(block)); save_question_bank(bank)


def open_math_studio(app, document_id=None):
    return MathStudio(app, document_id=document_id)
