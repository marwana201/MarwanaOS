"""Teaching Library: categorize, favorite and manage lesson materials."""
import os
import customtkinter as ctk
from tkinter import filedialog, messagebox

from core.data_store import read_json, write_json
from core.window_manager import register_window

DEFAULT_CATEGORIES = ("Lesmateriaal", "Werkbladen", "Toetsen", "Presentaties", "Video's", "Overig")


def open_teaching_library(app):
    window = ctk.CTkToplevel(app)
    window.title("MarwanaOS // LESMATERIAAL")
    window.geometry("980x640")
    window.configure(fg_color="#09111D")
    register_window(window, "LES MATERIAAL")

    records = read_json("library.json", [])
    state = {"category": "Alle", "favorites_only": False}

    header = ctk.CTkFrame(window, fg_color="transparent")
    header.pack(fill="x", padx=22, pady=(18, 6))
    search = ctk.CTkEntry(header, placeholder_text="Zoek op naam of categorie")
    search.pack(side="left", fill="x", expand=True, padx=(0, 8))

    categories = sorted({str(r.get("category") or "Overig") for r in records} | set(DEFAULT_CATEGORIES))
    cat_menu = ctk.CTkOptionMenu(header, values=["Alle"] + categories, width=150,
                                 command=lambda value: setattr(state, "category", value) or render())
    cat_menu.set("Alle")
    cat_menu.pack(side="left", padx=(0, 8))
    fav_only = ctk.CTkCheckBox(header, text="Alleen favorieten", command=lambda: setattr(state, "favorites_only", fav_only.get()) or render())
    fav_only.pack(side="left", padx=(0, 8))
    ctk.CTkButton(header, text="+ MATERIAAL", width=120, command=lambda: add_material()).pack(side="left")
    ctk.CTkButton(header, text="+ CATEGORIE", width=110, fg_color="#16263A", command=lambda: add_category()).pack(side="left", padx=(6, 0))

    frame = ctk.CTkScrollableFrame(window, fg_color="#101B2A")
    frame.pack(fill="both", expand=True, padx=22, pady=8)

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
        dialog.configure(fg_color="#09111D")
        dialog.transient(window)
        from ui.motion import animate_popup; animate_popup(dialog)
        ctk.CTkLabel(dialog, text="NAAM", font=("Consolas", 10, "bold")).pack(anchor="w", padx=16, pady=(14, 2))
        name_entry = ctk.CTkEntry(dialog); name_entry.insert(0, record.get("name", "")); name_entry.pack(fill="x", padx=16)
        ctk.CTkLabel(dialog, text="CATEGORIE", font=("Consolas", 10, "bold")).pack(anchor="w", padx=16, pady=(10, 2))
        cat_entry = ctk.CTkOptionMenu(dialog, values=categories + ["Nieuw…"]); cat_entry.set(record.get("category", "Overig")); cat_entry.pack(fill="x", padx=16)
        ctk.CTkLabel(dialog, text="NOTITIES", font=("Consolas", 10, "bold")).pack(anchor="w", padx=16, pady=(10, 2))
        notes_box = ctk.CTkTextbox(dialog, height=90); notes_box.insert("1.0", record.get("notes", "")); notes_box.pack(fill="x", padx=16)
        fav_var = ctk.BooleanVar(value=bool(record.get("favorite")))
        ctk.CTkCheckBox(dialog, text="Favoriet", variable=fav_var).pack(anchor="w", padx=16, pady=8)

        def save():
            category = cat_entry.get()
            if category == "Nieuw…":
                category = ctk.CTkInputDialog(text="Naam van nieuwe categorie", title="Categorie").get_input() or record.get("category", "Overig")
            record["name"] = name_entry.get().strip() or record.get("name", "Materiaal")
            record["category"] = category
            record["notes"] = notes_box.get("1.0", "end-1c").strip()
            record["favorite"] = fav_var.get()
            persist(); render(); dialog.destroy()

        ctk.CTkButton(dialog, text="OPSLAAN", command=save).pack(fill="x", padx=16, pady=14)

    def render(*_):
        for child in frame.winfo_children():
            child.destroy()
        items = visible_records()
        if not items:
            ctk.CTkLabel(frame, text="Geen materiaal gevonden.\nVoeg bestanden toe met '+ MATERIAAL'.", text_color="#91AABD", justify="center").pack(pady=40)
            return
        for record in items:
            row = ctk.CTkFrame(frame, fg_color="#16263A" if record.get("favorite") else "#101B2A", corner_radius=8)
            row.pack(fill="x", pady=3)
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, padx=10, pady=8)
            ctk.CTkLabel(info, text=f"{'★ ' if record.get('favorite') else ''}{record.get('name', 'Materiaal')}",
                         anchor="w", font=("Segoe UI", 13, "bold")).pack(anchor="w")
            meta = record.get("category", "Overig")
            if record.get("notes"):
                meta += f"  •  {record['notes'][:80]}"
            ctk.CTkLabel(info, text=meta, anchor="w", text_color="#91AABD", font=("Segoe UI", 11)).pack(anchor="w")
            ctk.CTkButton(row, text="OPENEN", width=80, command=lambda r=record: open_file(r)).pack(side="right", padx=4, pady=8)
            ctk.CTkButton(row, text="★" if record.get("favorite") else "☆", width=32, fg_color="transparent",
                          command=lambda r=record: toggle_favorite(r)).pack(side="right", padx=2, pady=8)
            ctk.CTkButton(row, text="WIJZIG", width=76, fg_color="transparent", command=lambda r=record: edit_record(r)).pack(side="right", padx=2, pady=8)
            ctk.CTkButton(row, text="×", width=32, fg_color="transparent", hover_color="#53303A",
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
        name = ctk.CTkInputDialog(text="Naam van nieuwe categorie", title="Categorie").get_input()
        if name and name.strip():
            categories.append(name.strip())
            cat_menu.configure(values=["Alle"] + sorted(set(categories)))
            state["category"] = name.strip()
            cat_menu.set(name.strip()); render()

    search.bind("<KeyRelease>", render)
    render()
    return window
