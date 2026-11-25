"""Local, autosaving note workspace with MarwanaOS Event Bus integration."""
from datetime import datetime
import customtkinter as ctk
from tkinter import messagebox

from core.app_contract import AppContract
from core.data_store import read_json, write_json
from core.event_catalog import DocumentEvents, NoteEvents, SystemEvents
from core.window_manager import register_window

AUTOSAVE_MS = 1500


def open_notes(app, note_id=None):
    w = ctk.CTkToplevel(app)
    w.title("MarwanaOS // NOTES")
    w.geometry("960x650")
    w.configure(fg_color="#09111D")
    register_window(w, "NOTES")

    # Connect with MarwanaOS Application Contract
    contract = AppContract(app_id="notes", window=w)

    notes = read_json("notes.json", [])
    selected = {"id": None}
    state = {"dirty": False, "autosave_job": None}
    left = ctk.CTkScrollableFrame(w, width=240, fg_color="#101B2A")
    left.pack(side="left", fill="y", padx=(16, 8), pady=16)
    main = ctk.CTkFrame(w, fg_color="transparent")
    main.pack(side="left", fill="both", expand=True, padx=(8, 16), pady=16)

    search = ctk.CTkEntry(left, placeholder_text="Zoeken in notities")
    search.pack(fill="x", pady=(0, 8))
    title = ctk.CTkEntry(main, placeholder_text="Titel", font=("Segoe UI", 18))
    title.pack(fill="x", pady=(0, 8))
    body = ctk.CTkTextbox(main, font=("Segoe UI", 13))
    body.pack(fill="both", expand=True)

    def has_content():
        return bool(title.get().strip() or body.get("1.0", "end-1c").strip())

    def render(*_):
        for x in left.winfo_children()[1:]:
            x.destroy()
        query = search.get().casefold()
        for note in sorted(notes, key=lambda n: n.get("updated", ""), reverse=True):
            if query and query not in (note["title"] + note["body"]).casefold():
                continue
            row = ctk.CTkFrame(left, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkButton(
                row,
                text=f"{'★ ' if note.get('favorite') else ''}{note['title']}\n{note.get('updated','')[:16]}",
                anchor="w",
                height=50,
                command=lambda item=note: load(item),
            ).pack(side="left", fill="x", expand=True)
            ctk.CTkButton(
                row,
                text="★" if note.get("favorite") else "☆",
                width=30,
                fg_color="transparent",
                hover_color="#243D55",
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

    toolbar = ctk.CTkFrame(left, fg_color="transparent")
    toolbar.pack(fill="x", pady=(0, 8))
    ctk.CTkButton(toolbar, text="+ NIEUWE NOTITIE", command=clear).pack(side="left", fill="x", expand=True, padx=(0, 4))
    ctk.CTkButton(toolbar, text="WIS", width=52, fg_color="#5A2630", command=remove).pack(side="left", padx=(4, 0))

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
