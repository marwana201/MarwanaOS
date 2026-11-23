"""Math Studio: local worksheet, assessment and answer-key authoring."""
from __future__ import annotations

import customtkinter as ctk
from tkinter import filedialog, messagebox

from core.data_store import write_json
from core.math_studio import (blank_document, draw_document_pdf, generate_questions,
                              load_documents, load_question_bank, new_block,
                              save_documents, save_question_bank)
from core.window_manager import register_window
from ui.design import NAVY, PANEL, PANEL_ACTIVE, CYAN, TEXT, MUTED, primary, menu_button


TOPICS = ("Breuken", "Procenten", "Verhoudingen", "Negatieve getallen", "Machten en wortels",
          "Lineaire verbanden", "Vergelijkingen", "Meetkunde", "Oppervlakte en inhoud", "Statistiek")
LEVELS = ("Basis", "Standaard", "Uitdaging")


class MathStudio:
    def __init__(self, app):
        self.window = ctk.CTkToplevel(app)
        self.window.title("MarwanaOS // MATH STUDIO")
        self.window.geometry("1280x780")
        self.window.minsize(1050, 660)
        self.window.configure(fg_color=NAVY)
        register_window(self.window, "MATH STUDIO")
        self.documents = load_documents()
        self.document = blank_document()
        self.selected = None
        self.mode = "Documenten"
        self._build()
        self._render_document_list()
        self._render_blocks()

    def _build(self):
        top = ctk.CTkFrame(self.window, fg_color="#080E16", height=56, corner_radius=0)
        top.pack(fill="x")
        ctk.CTkLabel(top, text="MATH STUDIO", font=("Segoe UI", 20, "bold"), text_color=TEXT).pack(side="left", padx=20, pady=12)
        ctk.CTkLabel(top, text="Werkbladen • toetsen • antwoordmodellen", text_color=MUTED).pack(side="left")
        primary(top, "PDF antwoordmodel", self.export_answers, width=150).pack(side="right", padx=(6, 18), pady=10)
        primary(top, "PDF werkblad", self.export_worksheet, width=130).pack(side="right", padx=6, pady=10)
        primary(top, "Opslaan", self.save_document, width=90).pack(side="right", padx=6, pady=10)

        body = ctk.CTkFrame(self.window, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=14, pady=14)
        self.left = ctk.CTkFrame(body, width=205, fg_color=PANEL, corner_radius=12)
        self.left.pack(side="left", fill="y", padx=(0, 10)); self.left.pack_propagate(False)
        self.center = ctk.CTkFrame(body, fg_color="#0C1521", corner_radius=12)
        self.center.pack(side="left", fill="both", expand=True, padx=(0, 10))
        self.right = ctk.CTkFrame(body, width=270, fg_color=PANEL, corner_radius=12)
        self.right.pack(side="left", fill="y"); self.right.pack_propagate(False)

        ctk.CTkLabel(self.left, text="WERKRUIMTE", font=("Consolas", 10, "bold"), text_color=CYAN).pack(anchor="w", padx=14, pady=(16, 6))
        for label in ("Documenten", "Vragenbank", "Opgavengenerator", "Grafieken", "Figuren", "Sjablonen"):
            menu_button(self.left, label, lambda item=label: self.show_mode(item)).pack(fill="x", padx=8, pady=2)
        ctk.CTkButton(self.left, text="+ Nieuw werkblad", command=self.new_document, fg_color=PANEL_ACTIVE).pack(fill="x", padx=12, pady=(18, 6))
        self.document_list = ctk.CTkScrollableFrame(self.left, fg_color="transparent", height=330)
        self.document_list.pack(fill="both", expand=True, padx=8, pady=(4, 10))

        self.editor_header = ctk.CTkFrame(self.center, fg_color="transparent")
        self.editor_header.pack(fill="x", padx=18, pady=(18, 8))
        self.title_entry = ctk.CTkEntry(self.editor_header, placeholder_text="Titel van werkblad", height=38, font=("Segoe UI", 17, "bold"))
        self.title_entry.pack(fill="x")
        self.subtitle_entry = ctk.CTkEntry(self.editor_header, placeholder_text="Ondertitel of instructie", height=32)
        self.subtitle_entry.pack(fill="x", pady=(7, 0))
        self.block_list = ctk.CTkScrollableFrame(self.center, fg_color="transparent")
        self.block_list.pack(fill="both", expand=True, padx=16, pady=(0, 12))

        ctk.CTkLabel(self.right, text="VRAAGINSTELLINGEN", font=("Consolas", 10, "bold"), text_color=CYAN).pack(anchor="w", padx=15, pady=(16, 8))
        self.block_prompt = ctk.CTkTextbox(self.right, height=125, fg_color="#07101B")
        self.block_prompt.pack(fill="x", padx=14)
        self.answer = ctk.CTkEntry(self.right, placeholder_text="Correct antwoord")
        self.answer.pack(fill="x", padx=14, pady=(8, 4))
        self.explanation = ctk.CTkTextbox(self.right, height=84, fg_color="#07101B")
        self.explanation.pack(fill="x", padx=14, pady=4)
        self.points = ctk.CTkEntry(self.right, placeholder_text="Punten", width=80); self.points.pack(anchor="w", padx=14, pady=4); self.points.insert(0, "1")
        self.level = ctk.CTkOptionMenu(self.right, values=list(LEVELS)); self.level.pack(fill="x", padx=14, pady=4)
        primary(self.right, "Vraag bijwerken", self.update_selected).pack(fill="x", padx=14, pady=(8, 4))
        primary(self.right, "Nieuwe vraag toevoegen", self.add_manual_question).pack(fill="x", padx=14, pady=4)
        primary(self.right, "Bewaar in vragenbank", self.save_selected_to_bank).pack(fill="x", padx=14, pady=4)
        ctk.CTkLabel(self.right, text="FORMULES", font=("Consolas", 10, "bold"), text_color=CYAN).pack(anchor="w", padx=14, pady=(12, 4))
        formula_row = ctk.CTkFrame(self.right, fg_color="transparent"); formula_row.pack(fill="x", padx=12)
        for symbol in ("a/b", "x²", "√x", "( )", "≤", "π", "α", "Σ"):
            ctk.CTkButton(formula_row, text=symbol, width=29, height=28, fg_color="#17293B", hover_color=PANEL_ACTIVE,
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
        dialog = ctk.CTkToplevel(self.window); dialog.title("Opgavengenerator"); dialog.geometry("390x320"); dialog.configure(fg_color=NAVY); dialog.transient(self.window)
        ctk.CTkLabel(dialog, text="OPGAVENGENERATOR", font=("Segoe UI", 18, "bold")).pack(pady=(22, 12))
        topic = ctk.CTkOptionMenu(dialog, values=list(TOPICS)); topic.pack(fill="x", padx=24, pady=5)
        level = ctk.CTkOptionMenu(dialog, values=list(LEVELS)); level.pack(fill="x", padx=24, pady=5)
        count = ctk.CTkEntry(dialog, placeholder_text="Aantal opgaven (1-30)"); count.insert(0, "5"); count.pack(fill="x", padx=24, pady=5)
        def generate():
            try: items = generate_questions(topic.get(), level.get(), int(count.get()))
            except ValueError: self.status.configure(text="Voer een aantal van 1 t/m 30 in.", text_color="#FF9090"); return
            self.document["blocks"].extend(items); self.document["level"] = level.get(); self._render_blocks(); self.status.configure(text=f"{len(items)} correcte opgaven toegevoegd.", text_color=CYAN); dialog.destroy()
        primary(dialog, "Opgaven genereren", generate).pack(fill="x", padx=24, pady=14)

    def _show_question_bank(self):
        bank = load_question_bank()
        dialog = ctk.CTkToplevel(self.window); dialog.title("Vragenbank"); dialog.geometry("520x480"); dialog.configure(fg_color=NAVY); dialog.transient(self.window)
        frame = ctk.CTkScrollableFrame(dialog, fg_color="transparent"); frame.pack(fill="both", expand=True, padx=14, pady=14)
        if not bank: ctk.CTkLabel(frame, text="De vragenbank is nog leeg. Sla een geselecteerde vraag op vanuit de editor.", wraplength=420).pack(pady=30)
        for item in bank:
            ctk.CTkButton(frame, text=item.get("prompt", "Vraag"), anchor="w", height=46, command=lambda q=item: self._insert_bank_question(q, dialog)).pack(fill="x", pady=3)

    def _insert_bank_question(self, item, dialog):
        clone = dict(item); clone["id"] = new_block("question", "")["id"]; self.document["blocks"].append(clone); self._render_blocks(); dialog.destroy()

    def add_manual_question(self):
        prompt = self.block_prompt.get("1.0", "end-1c").strip()
        if not prompt: self.status.configure(text="Schrijf eerst een vraag of instructie.", text_color="#FF9090"); return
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
        except (AttributeError, ValueError): self.status.configure(text="Grafiek niet toegevoegd: gebruik m,b.", text_color="#FF9090"); return
        prompt = f"Teken de grafiek y = {slope:g}x {'+' if intercept >= 0 else '−'} {abs(intercept):g}."
        self.document["blocks"].append(new_block("graph", prompt, f"y = {slope:g}x {'+' if intercept >= 0 else '−'} {abs(intercept):g}", slope=slope, intercept=intercept))
        self._render_blocks(); self.status.configure(text="Lineaire grafiek toegevoegd.", text_color=CYAN)

    def add_figure(self):
        dialog = ctk.CTkInputDialog(text="Kies: rectangle, triangle, circle of cuboid.", title="Meetkundige figuur")
        figure = (dialog.get_input() or "").strip().lower()
        if figure not in {"rectangle", "triangle", "circle", "cuboid"}: self.status.configure(text="Geen geldige figuur gekozen.", text_color="#FF9090"); return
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
            card = ctk.CTkFrame(self.block_list, fg_color=PANEL_ACTIVE if selected else PANEL, corner_radius=9)
            card.pack(fill="x", pady=4)
            title = "INSTRUCTIE" if block.get("kind") == "text" else "GRAFIEK" if block.get("kind") == "graph" else f"VRAAG {index + 1}"
            ctk.CTkButton(card, text=f"{title}\n{block.get('prompt', '')}", anchor="w", fg_color="transparent", hover_color="#243D55", command=lambda b=block: self.select_block(b)).pack(side="left", fill="x", expand=True, padx=8, pady=6)
            for label, action in (("↑", lambda i=index: self.move_block(i, -1)), ("↓", lambda i=index: self.move_block(i, 1)), ("×", lambda i=index: self.delete_block(i))):
                ctk.CTkButton(card, text=label, width=28, fg_color="transparent", hover_color="#53303A", command=action).pack(side="right", padx=1)

    def select_block(self, block):
        self.selected = block["id"]; self.block_prompt.delete("1.0", "end"); self.block_prompt.insert("1.0", block.get("prompt", ""))
        self.answer.delete(0, "end"); self.answer.insert(0, block.get("answer", ""))
        self.explanation.delete("1.0", "end"); self.explanation.insert("1.0", block.get("explanation", ""))
        self.points.delete(0, "end"); self.points.insert(0, str(block.get("points", 1))); self.level.set(block.get("level", self.document.get("level", "Standaard"))); self._render_blocks()

    def update_selected(self):
        block = next((b for b in self.document["blocks"] if b["id"] == self.selected), None)
        if not block: self.status.configure(text="Selecteer eerst een vraag.", text_color="#FF9090"); return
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
            ctk.CTkButton(self.document_list, text=doc.get("title", "Naamloos werkblad"), anchor="w", fg_color="transparent", hover_color=PANEL_ACTIVE, command=lambda d=doc: self.open_document(d)).pack(fill="x", pady=2)

    def open_document(self, document):
        self.document = document; self._clear_fields(); self._load_document_into_editor(); self._render_blocks(); self.status.configure(text="Werkblad geopend.", text_color=CYAN)

    def _export(self, answers):
        self._commit_document_fields(); path = filedialog.asksaveasfilename(parent=self.window, defaultextension=".pdf", filetypes=[("PDF-document", "*.pdf")], initialfile=(self.document["title"] or "werkblad") + (" - antwoorden" if answers else ""))
        if not path: return
        try: draw_document_pdf(self.document, path, answers=answers); self.status.configure(text=f"PDF opgeslagen: {path}", text_color=CYAN)
        except OSError as error: messagebox.showerror("Math Studio", f"PDF kon niet worden opgeslagen.\n{error}", parent=self.window)

    def export_worksheet(self): self._export(False)
    def export_answers(self): self._export(True)

    def save_selected_to_bank(self):
        block = next((b for b in self.document["blocks"] if b["id"] == self.selected), None)
        if not block: return
        bank = load_question_bank(); bank.append(dict(block)); save_question_bank(bank)


def open_math_studio(app):
    return MathStudio(app)
