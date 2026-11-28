"""Local, autosaving note workspace with MarwanaOS Event Bus integration."""
from datetime import datetime
import customtkinter as ctk
from tkinter import messagebox

from core.app_contract import AppContract
from core.data_store import read_json, write_json
from core.event_catalog import DocumentEvents, NoteEvents, SystemEvents
from core.window_manager import register_window
from ui.design import (
    ACCENT, BG, BG_ALT, BORDER, PANEL, PANEL_HOVER, TEXT, animated_hover,
    font, primary, style_entry, style_scroll,
)

AUTOSAVE_MS = 1500


def open_notes(app, note_id=None):
    w = ctk.CTkToplevel(app)
    w.title("MarwanaOS // NOTES")
    w.geometry("980x660")
    w.configure(fg_color=BG)
    register_window(w, "NOTES")

    # Connect with MarwanaOS Application Contract
    contract = AppContract(app_id="notes", window=w)

    notes = read_json("notes.json", [])
    selected = {"id": None}
    state = {"dirty": False, "autosave_job": None}
    sidebar = ctk.CTkFrame(w, width=260, fg_color=BG_ALT, corner_radius=0)
    sidebar.pack(side="left", fill="y")
    sidebar.pack_propagate(False)
    search = ctk.CTkEntry(sidebar, placeholder_text="Zoeken in notities", height=36)
    style_entry(search, font=font("small"))
    search.pack(fill="x", padx=12, pady=(14, 8))
    left = ctk.CTkScrollableFrame(sidebar, fg_color="transparent")
    left.pack(fill="both", expand=True, padx=4)
    style_scroll(left)
    main = ctk.CTkFrame(w, fg_color="transparent")
    main.pack(side="left", fill="both", expand=True, padx=18, pady=18)

    header = ctk.CTkFrame(main, fg_color="transparent")
    header.pack(fill="x", pady=(0, 10))
    ctk.CTkLabel(header, text="▤", font=font("heading", "bold"), text_color=ACCENT).pack(side="left", padx=(0, 8))
    ctk.CTkLabel(header, text="Notities", font=font("heading", "bold"), text_color=TEXT).pack(side="left")

    title = ctk.CTkEntry(main, placeholder_text="Titel", height=44, font=font("title"))
    style_entry(title)
    title.pack(fill="x", pady=(0, 8))
    body = ctk.CTkTextbox(main, font=font("body"), corner_radius=10, border_width=1,
                          border_color=BORDER, fg_color="#070B12", text_color=TEXT)
    body.pack(fill="both", expand=True)

    def has_content():
        return bool(title.get().strip() or body.get("1.0", "end-1c").strip())

    def render(*_):
        for x in left.winfo_children():
            x.destroy()
        query = search.get().casefold()
        for note in sorted(notes, key=lambda n: n.get("updated", ""), reverse=True):
            if query and query not in (note["title"] + note["body"]).casefold():
                continue
            row = ctk.CTkFrame(left, fg_color="transparent")
            row.pack(fill="x", pady=2)
            note_btn = primary(
                row,
                text=f"{'★ ' if note.get('favorite') else ''}{note['title']}\n{note.get('updated','')[:16]}",
                command=lambda item=note: load(item),
                height=52, anchor="w",
                fg_color="#1D3145" if note.get("id") == selected["id"] else PANEL,
                hover_color="#1D3145" if note.get("id") == selected["id"] else PANEL,
                border_width=1,
                border_color=ACCENT if note.get("id") == selected["id"] else BORDER,
                text_color=TEXT, font=font("small"),
            )
            animated_hover(
                note_btn,
                "#1D3145" if note.get("id") == selected["id"] else PANEL,
                "#28536F" if note.get("id") == selected["id"] else PANEL_HOVER,
            )
            note_btn.pack(side="left", fill="x", expand=True)
            ctk.CTkButton(
                row,
                text="★" if note.get("favorite") else "☆",
                width=30, height=30, corner_radius=8,
                fg_color="transparent", hover_color=PANEL_HOVER,
                text_color=ACCENT, font=font("small"),
                command=lambda item=note: toggle_favorite(item),
            ).pack(side="right", padx=(2, 0))

    def clear():
        selected["id"] = None
        state["dirty"] = False
        title.delete(0, "end")
        body.delete("1.0", "end")

    def load(note):
        selected["id"] = note["id"]
        state["dirty"] = False
        title.delete(0, "end")
        title.insert(0, note["title"])
        body.delete("1.0", "end")
        body.insert("1.0", note["body"])

    def mark_dirty(*_):
        if selected["id"] is not None or has_content():
            state["dirty"] = True
            schedule_autosave()

    def schedule_autosave():
        if state["autosave_job"] is not None:
            try:
                w.after_cancel(state["autosave_job"])
            except Exception:
                pass
        state["autosave_job"] = w.after(AUTOSAVE_MS, autosave)

    def autosave():
        state["autosave_job"] = None
        if state["dirty"]:
            save(notify=False)

    def toggle_favorite(note):
        note["favorite"] = not note.get("favorite", False)
        write_json("notes.json", notes)
        render()

    def save(notify=True):
        if not has_content() and selected["id"] is None:
            state["dirty"] = False
            return
        now = datetime.now().isoformat(timespec="minutes")
        note_id = selected["id"] or str(datetime.now().timestamp())
        existing = next((n for n in notes if n["id"] == note_id), None)
        item = {
            "id": note_id,
            "title": title.get().strip() or "Naamloze notitie",
            "body": body.get("1.0", "end-1c"),
            "updated": now,
            "favorite": bool(existing.get("favorite")) if existing else False,
        }
        is_new = existing is None
        if is_new:
            notes.append(item)
        else:
            notes[notes.index(existing)] = item

        selected["id"] = item["id"]
        state["dirty"] = False
        write_json("notes.json", notes)
        render()

        # Publish standard event through AppContract
        event_topic = NoteEvents.CREATED if is_new else NoteEvents.UPDATED
        contract.publish(
            event_topic,
            data={
                "note_id": item["id"],
                "title": item["title"],
                "updated": item["updated"],
                "content_preview": item["body"][:100],
            },
        )
        contract.publish(
            DocumentEvents.SAVED,
            data={
                "doc_type": "note",
                "doc_id": item["id"],
                "title": item["title"],
            },
        )
        if notify:
            contract.publish(
                SystemEvents.NOTIFICATION_DISPATCH,
                data={
                    "title": "Notitie opgeslagen",
                    "message": f"'{item['title']}' opgeslagen",
                    "source_app": "Notes",
                    "priority": "low",
                    "category": "note",
                },
            )

    def remove():
        note = next((n for n in notes if n["id"] == selected["id"]), None)
        if note is None:
            return
        if not messagebox.askyesno("Notitie verwijderen", f"'{note['title']}' definitief verwijderen?", parent=w):
            return
        notes.remove(note)
        write_json("notes.json", notes)
        clear()
        render()

    toolbar = ctk.CTkFrame(sidebar, fg_color="transparent")
    toolbar.pack(fill="x", padx=12, pady=(0, 14))
    primary(toolbar, "+  Nieuwe notitie", clear, kind="accent", height=36,
            font=font("small", "bold")).pack(side="left", fill="x", expand=True, padx=(0, 4))
    primary(toolbar, "WIS", remove, kind="danger", width=52, height=36,
            font=font("small", "bold")).pack(side="left", padx=(4, 0))

    search.bind("<KeyRelease>", render)
    title.bind("<KeyRelease>", mark_dirty)
    body.bind("<KeyRelease>", mark_dirty)
    w.bind("<Control-s>", lambda e: (save(), "break"))
    w.protocol("WM_DELETE_WINDOW", lambda: (save(notify=False), w.destroy()))
    render()
    if note_id:
        target = next((note for note in notes if note.get("id") == note_id), None)
        if target:
            load(target)
    return w
