"""Teaching Library: categorize, favorite and manage lesson materials."""
import os
import customtkinter as ctk
from tkinter import filedialog, messagebox

from core.data_store import read_json, write_json
from core.window_manager import register_window
from ui.design import (ACCENT,
    BG,
    BG_DEEPEST,
    BORDER,
    DANGER,
    DANGER_SOFT,
    MUTED,
    PANEL,
    PANEL_ACTIVE,
    PANEL_HOVER,
    TEXT,
    animated_hover,
    empty_state,
    font,
    primary,
    section_label,
    style_entry,
    style_scroll)

DEFAULT_CATEGORIES = ("Lesmateriaal", "Werkbladen", "Toetsen", "Presentaties", "Video's", "Overig")


def open_teaching_library(app):
    window = ctk.CTkToplevel(app)
    window.title("MarwanaOS // LESMATERIAAL")
    window.geometry("1000x660")
    window.minsize(780, 560)
    window.configure(fg_color=BG)
    register_window(window, "LES MATERIAAL")

    records = read_json("library.json", [])
    state = {"category": "Alle", "favorites_only": False}

    title_bar = ctk.CTkFrame(window, fg_color="transparent")
    title_bar.pack(fill="x", padx=22, pady=(18, 4))
    ctk.CTkLabel(title_bar, text="▦", font=font("heading", "bold"),
                 text_color=ACCENT).pack(side="left", padx=(0, 10))
    ctk.CTkLabel(title_bar, text="Lesmateriaal", font=font("heading", "bold"),
                 text_color=TEXT).pack(side="left")
    section_label(title_bar, "Bibliotheek", text_color=MUTED).pack(side="right", pady=8)

    header = ctk.CTkFrame(window, fg_color="transparent")
    header.pack(fill="x", padx=22, pady=(0, 8))
    search = ctk.CTkEntry(header, placeholder_text="Zoek op naam of categorie", height=38)
    style_entry(search, font=font("small"))
    search.pack(side="left", fill="x", expand=True, padx=(0, 8))
    from core import text_limits
    text_limits.guard_paste(search, "search")

    categories = sorted({str(r.get("category") or "Overig") for r in records} | set(DEFAULT_CATEGORIES))
    cat_menu = ctk.CTkOptionMenu(header, values=["Alle"] + categories, width=150, height=38,
                                 fg_color=PANEL, button_color=PANEL_HOVER,
                                 text_color=TEXT, font=font("small"),
                                 command=lambda value: setattr(state, "category", value) or render())
    cat_menu.set("Alle")
    cat_menu.pack(side="left", padx=(0, 8))
    fav_only = ctk.CTkCheckBox(header, text="Alleen favorieten", font=font("small"),
                               text_color=TEXT, fg_color=PANEL_ACTIVE, hover_color=PANEL_HOVER,
                               checkmark_color=ACCENT,
                               command=lambda: setattr(state, "favorites_only", fav_only.get()) or render())
    fav_only.pack(side="left", padx=(0, 8))
    primary(header, "+  Materiaal", lambda: add_material(), kind="accent",
            height=38, font=font("small", "bold")).pack(side="left")
    primary(header, "+  Categorie", lambda: add_category(), height=38,
            fg_color=PANEL, hover_color=PANEL_HOVER, border_width=1,
            border_color=BORDER, text_color=TEXT,
            font=font("small", "bold")).pack(side="left", padx=(6, 0))

    frame = ctk.CTkScrollableFrame(window, fg_color="transparent")
    style_scroll(frame)
    frame.pack(fill="both", expand=True, padx=22, pady=(0, 12))

    def persist():
        write_json("library.json", records)

    def visible_records():
        query = search.get().casefold()
        out = []
        for record in records:
            if state["favorites_only"] and not record.get("favorite"):
                continue
            if state["category"] != "Alle" and record.get("category", "Overig") != state["category"]:
                continue
            if query and query not in (record.get("name", "") + record.get("category", "") + record.get("notes", "")).casefold():
                continue
            out.append(record)
        out.sort(key=lambda r: (not r.get("favorite", False), str(r.get("name", "")).casefold()))
        return out

    def open_file(record):
        path = record.get("path", "")
        if path and os.path.exists(path):
            os.startfile(path)
        else:
            messagebox.showwarning("Lesmateriaal", "Bestand niet gevonden:\n" + path, parent=window)

    def toggle_favorite(record):
        record["favorite"] = not record.get("favorite", False)
        persist(); render()

    def remove_record(record):
        if not messagebox.askyesno("Verwijderen", f"'{record.get('name')}' uit de bibliotheek verwijderen?\n(bestand op schijf blijft behouden)", parent=window):
            return
        records.remove(record); persist(); render()

    def edit_record(record):
        dialog = ctk.CTkToplevel(window)
        dialog.title("Materiaal bewerken")
        dialog.geometry("460x380")
        dialog.configure(fg_color=BG)
        dialog.transient(window)
        from ui.motion import animate_popup; animate_popup(dialog)
        ctk.CTkLabel(dialog, text="NAAM", font=font("micro", "bold", mono=True),
                     text_color=MUTED).pack(anchor="w", padx=16, pady=(14, 2))
        name_entry = ctk.CTkEntry(dialog, height=38); style_entry(name_entry, font=font("small"))
        name_entry.insert(0, record.get("name", "")); name_entry.pack(fill="x", padx=16)
        ctk.CTkLabel(dialog, text="CATEGORIE", font=font("micro", "bold", mono=True),
                     text_color=MUTED).pack(anchor="w", padx=16, pady=(10, 2))
        cat_entry = ctk.CTkOptionMenu(dialog, values=categories + ["Nieuw…"], width=150,
                                      fg_color=PANEL, button_color=PANEL_HOVER,
                                      text_color=TEXT, font=font("small"))
        cat_entry.set(record.get("category", "Overig")); cat_entry.pack(fill="x", padx=16)
        ctk.CTkLabel(dialog, text="NOTITIES", font=font("micro", "bold", mono=True),
                     text_color=MUTED).pack(anchor="w", padx=16, pady=(10, 2))
        notes_box = ctk.CTkTextbox(dialog, height=90, font=font("small"), corner_radius=10,
                                   border_width=1, border_color=BORDER, fg_color=BG_DEEPEST,
                                   text_color=TEXT)
        notes_box.insert("1.0", record.get("notes", "")); notes_box.pack(fill="x", padx=16)
        text_limits.guard_paste(name_entry, "title")
        text_limits.guard_paste(notes_box, "note_body")
        fav_var = ctk.BooleanVar(value=bool(record.get("favorite")))
        ctk.CTkCheckBox(dialog, text="Favoriet", variable=fav_var,
                        font=font("small"), text_color=TEXT,
                        fg_color=PANEL_ACTIVE,
                        hover_color=PANEL_HOVER, checkmark_color=ACCENT).pack(anchor="w", padx=16, pady=8)

        def save():
            category = cat_entry.get()
            if category == "Nieuw…":
                _cat_dialog = ctk.CTkInputDialog(text="Naam van nieuwe categorie", title="Categorie")
                from core import text_limits
                text_limits.guard_paste(_cat_dialog.entry, "title")
                category = _cat_dialog.get_input() or record.get("category", "Overig")
            record["name"] = name_entry.get().strip() or record.get("name", "Materiaal")
            record["category"] = category
            record["notes"] = notes_box.get("1.0", "end-1c").strip()
            record["favorite"] = fav_var.get()
            persist(); render(); dialog.destroy()

        primary(dialog, "OPSLAAN", save, kind="accent", height=38,
                font=font("small", "bold")).pack(fill="x", padx=16, pady=14)

    def render(*_):
        for child in frame.winfo_children():
            child.destroy()
        items = visible_records()
        if not items:
            empty_state(frame, icon="▦", title="Geen materiaal gevonden",
                        hint="Voeg bestanden toe met '+ Materiaal'.").pack(pady=40)
            return
        for record in items:
            fav = bool(record.get("favorite"))
            row = ctk.CTkFrame(frame, fg_color=PANEL_ACTIVE if fav else PANEL,
                               corner_radius=12, border_width=1,
                               border_color=ACCENT if fav else BORDER)
            row.pack(fill="x", pady=4)
            animated_hover(row, row.cget("fg_color"), PANEL_HOVER, recursive=True)
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, padx=12, pady=10)
            ctk.CTkLabel(info, text=f"{'★ ' if fav else ''}{record.get('name', 'Materiaal')}",
                         anchor="w", font=font("body", "bold"), text_color=TEXT).pack(anchor="w")
            meta = record.get("category", "Overig")
            if record.get("notes"):
                meta += f"  •  {record['notes'][:80]}"
            ctk.CTkLabel(info, text=meta, anchor="w", font=font("small"),
                         text_color=MUTED).pack(anchor="w")
            primary(row, "OPENEN", lambda r=record: open_file(r), width=84, height=32,
                    font=font("micro", "bold", mono=True)).pack(side="right", padx=4, pady=8)
            ctk.CTkButton(row, text="★" if fav else "☆", width=34, height=32, corner_radius=8,
                          fg_color="transparent", hover_color=PANEL_HOVER,
                          text_color=ACCENT, font=font("small"),
                          command=lambda r=record: toggle_favorite(r)).pack(side="right", padx=2, pady=8)
            primary(row, "WIJZIG", lambda r=record: edit_record(r), width=80, height=32,
                    fg_color="transparent", hover_color=PANEL_HOVER, text_color=TEXT,
                    font=font("micro", "bold", mono=True)).pack(side="right", padx=2, pady=8)
            ctk.CTkButton(row, text="×", width=34, height=32, corner_radius=8,
                          fg_color="transparent", hover_color=DANGER_SOFT,
                          text_color=DANGER, font=font("body", "bold"),
                          command=lambda r=record: remove_record(r)).pack(side="right", padx=4, pady=8)

    def add_material():
        paths = filedialog.askopenfilenames(parent=window, title="Lesmateriaal toevoegen")
        if not paths:
            return
        category = state["category"] if state["category"] != "Alle" else "Lesmateriaal"
        for path in paths:
            records.append({"name": os.path.basename(path), "path": path,
                            "category": category, "favorite": False, "notes": ""})
        persist(); render()

    def add_category():
        _cat_dialog2 = ctk.CTkInputDialog(text="Naam van nieuwe categorie", title="Categorie")
        from core import text_limits
        text_limits.guard_paste(_cat_dialog2.entry, "title")
        name = _cat_dialog2.get_input()
        if name and name.strip():
            categories.append(name.strip())
            cat_menu.configure(values=["Alle"] + sorted(set(categories)))
            state["category"] = name.strip()
            cat_menu.set(name.strip()); render()

    search.bind("<KeyRelease>", render)
    render()
    return window
