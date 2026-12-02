import copy
from datetime import date

import customtkinter as ctk

from core.data_store import read_json, write_json
from core.window_manager import register_window
from ui.design import (ACCENT,
    BG,
    BG_DEEPEST,
    BORDER,
    MUTED,
    PANEL,
    PANEL_ACTIVE,
    PANEL_HOVER,
    TEXT,
    empty_state,
    font,
    primary,
    section_label,
    style_entry,
    style_scroll)


def open_lesson_planner(app, lesson_index=None):
    window = ctk.CTkToplevel(app)
    window.title("MarwanaOS // LESPLANNER")
    window.geometry("960x660")
    window.minsize(760, 560)
    window.configure(fg_color=BG)
    register_window(window, "LESPLANNER")
    lessons = read_json("lessons.json", [])
    selected = {"index": None}

    left = ctk.CTkScrollableFrame(window, width=250, fg_color=BG_DEEPEST, corner_radius=0)
    left.pack(side="left", fill="y")
    style_scroll(left)
    main = ctk.CTkFrame(window, fg_color="transparent")
    main.pack(side="left", fill="both", expand=True, padx=18, pady=18)

    ctk.CTkLabel(main, text="Lesplanner", font=font("title", "bold"),
                 text_color=TEXT).pack(anchor="w")
    section_label(main, "Les-overzicht", text_color=MUTED).pack(anchor="w", pady=(2, 10))

    section_label(main, "Wat", text_color=MUTED).pack(anchor="w", pady=(10, 0))
    title = ctk.CTkEntry(main, placeholder_text="Titel van de les", height=40)
    style_entry(title)
    title.pack(fill="x", pady=(0, 8))
    lesson_date = ctk.CTkEntry(main, placeholder_text="Datum (JJJJ-MM-DD)", height=40)
    style_entry(lesson_date)
    lesson_date.insert(0, str(date.today()))
    lesson_date.pack(fill="x", pady=6)

    section_label(main, "Lesdoelen", text_color=MUTED).pack(anchor="w", pady=(8, 0))
    goals = ctk.CTkTextbox(main, height=75, font=font("small"), corner_radius=10,
                           border_width=1, border_color=BORDER, fg_color=BG_DEEPEST, text_color=TEXT)
    goals.pack(fill="x", pady=6)
    goals.insert("1.0", "Lesdoelen (één per regel)")
    section_label(main, "Lesfasen", text_color=MUTED).pack(anchor="w")
    phases = ctk.CTkTextbox(main, height=115, font=font("small"), corner_radius=10,
                            border_width=1, border_color=BORDER, fg_color=BG_DEEPEST, text_color=TEXT)
    phases.pack(fill="x", pady=6)
    phases.insert("1.0", "Lesfasen: fase | minuten (één per regel)")
    section_label(main, "Notities", text_color=MUTED).pack(anchor="w")
    notes = ctk.CTkTextbox(main, height=130, font=font("small"), corner_radius=10,
                           border_width=1, border_color=BORDER, fg_color=BG_DEEPEST, text_color=TEXT)
    notes.pack(fill="both", expand=True, pady=6)
    notes.insert("1.0", "Notities")

    from core import text_limits
    text_limits.guard_paste(title, "title")
    text_limits.guard_paste(goals, "lesson_text")
    text_limits.guard_paste(phases, "lesson_text")
    text_limits.guard_paste(notes, "lesson_text")

    def clear():
        selected["index"] = None
        for field in (title, lesson_date):
            field.delete(0, "end")
        lesson_date.insert(0, str(date.today()))
        for field, hint in ((goals, "Lesdoelen (één per regel)"),
                            (phases, "Lesfasen: fase | minuten (één per regel)"),
                            (notes, "Notities")):
            field.delete("1.0", "end")
            field.insert("1.0", hint)

    def load(index):
        selected["index"] = index
        item = lessons[index]
        title.delete(0, "end")
        title.insert(0, item["title"])
        lesson_date.delete(0, "end")
        lesson_date.insert(0, item["date"])
        for field, key in ((goals, "goals"), (phases, "phases"), (notes, "notes")):
            field.delete("1.0", "end")
            field.insert("1.0", item[key])

    def render():
        for child in left.winfo_children():
            child.destroy()
        pad = ctk.CTkFrame(left, fg_color="transparent")
        pad.pack(fill="x", padx=14, pady=(14, 8))
        primary(pad, "+  Nieuwe les", clear, kind="primary", height=36,
                fg_color=PANEL_ACTIVE, hover_color="#28536F").pack(fill="x")
        section_label(pad, "Bewaarde lessen", text_color=MUTED).pack(anchor="w", pady=(12, 6))
        if not lessons:
            empty_state(left, icon="▤", title="Nog geen lessen",
                        hint="Maak een nieuwe les om te beginnen.").pack(fill="x", padx=8)
        for index, item in enumerate(lessons):
            btn = primary(left, f"{item['date']}\n{item['title']}",
                          lambda i=index: load(i), height=54, anchor="w")
            btn.configure(fg_color=PANEL_ACTIVE if selected["index"] == index else PANEL,
                          hover_color=PANEL_HOVER,
                          border_width=1,
                          border_color=ACCENT if selected["index"] == index else BORDER,
                          text_color=TEXT)
            btn.pack(fill="x", padx=14, pady=3)

    _HINTS = {"goals": "Lesdoelen (één per regel)",
              "phases": "Lesfasen: fase | minuten (één per regel)",
              "notes": "Notities"}

    def _field_text(field, key):
        """Textbox content with the placeholder hint treated as empty."""
        text = field.get("1.0", "end-1c").strip()
        return "" if text == _HINTS[key] else text

    def save():
        item = {"title": title.get().strip() or "Naamloze les", "date": lesson_date.get().strip(),
                "goals": _field_text(goals, "goals"),
                "phases": _field_text(phases, "phases"),
                "notes": _field_text(notes, "notes")}
        if selected["index"] is None:
            lessons.append(item)
            selected["index"] = len(lessons) - 1
        else:
            lessons[selected["index"]] = item
        write_json("lessons.json", lessons)
        render()

    def remove():
        if selected["index"] is not None:
            lessons.pop(selected["index"])
            write_json("lessons.json", lessons)
            clear()
            render()

    def duplicate():
        if selected["index"] is None:
            return
        clone = copy.deepcopy(lessons[selected["index"]])
        clone["title"] = clone.get("title", "Les") + " (kopie)"
        lessons.insert(selected["index"] + 1, clone)
        write_json("lessons.json", lessons)
        load(selected["index"] + 1)
        render()

    def export_txt():
        from tkinter import filedialog
        item = {"title": title.get().strip() or "Naamloze les", "date": lesson_date.get().strip(),
                "goals": _field_text(goals, "goals"),
                "phases": _field_text(phases, "phases"),
                "notes": _field_text(notes, "notes")}
        path = filedialog.asksaveasfilename(parent=window, defaultextension=".txt",
                                            filetypes=[("Tekstbestand", "*.txt")],
                                            initialfile=(item["title"] or "lesplan") + ".txt")
        if not path:
            return
        lines = [item["title"], f"Datum: {item['date']}", "", "LESDOELEN", item["goals"], "",
                 "LESFASEN", item["phases"], "", "NOTITIES", item["notes"]]
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
        except OSError:
            pass

    actions = ctk.CTkFrame(main, fg_color="transparent")
    actions.pack(fill="x", pady=(4, 0))
    primary(actions, "LES OPSLAAN", save, kind="accent", height=36).pack(side="left", padx=(0, 8))
    primary(actions, "KOPIËREN", duplicate, height=36).pack(side="left", padx=8)
    primary(actions, "EXPORTEREN", export_txt, height=36).pack(side="left", padx=8)
    primary(actions, "VERWIJDEREN", remove, kind="danger", height=36).pack(side="right")
    render()
    if lesson_index is not None and 0 <= lesson_index < len(lessons):
        load(lesson_index)
    return window
