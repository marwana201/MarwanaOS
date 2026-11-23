"""Local, autosaving note workspace with MarwanaOS Event Bus integration."""
from datetime import datetime
import customtkinter as ctk
from core.app_contract import AppContract
from core.data_store import read_json, write_json
from core.event_catalog import DocumentEvents, NoteEvents
from core.window_manager import register_window


def open_notes(app):
    w = ctk.CTkToplevel(app)
    w.title("MarwanaOS // NOTES")
    w.geometry("960x650")
    w.configure(fg_color="#09111D")
    register_window(w, "NOTES")

    # Connect with MarwanaOS Application Contract
    contract = AppContract(app_id="notes", window=w)

    notes = read_json("notes.json", [])
    selected = {"id": None}
    left = ctk.CTkScrollableFrame(w, width=240, fg_color="#101B2A")
    left.pack(side="left", fill="y", padx=(16, 8), pady=16)
    main = ctk.CTkFrame(w, fg_color="transparent")
    main.pack(side="left", fill="both", expand=True, padx=(8, 16), pady=16)

    search = ctk.CTkEntry(left, placeholder_text="Search notes")
    search.pack(fill="x", pady=(0, 8))
    title = ctk.CTkEntry(main, placeholder_text="Title", font=("Segoe UI", 18))
    title.pack(fill="x", pady=(0, 8))
    body = ctk.CTkTextbox(main, font=("Segoe UI", 13))
    body.pack(fill="both", expand=True)

    def render(*_):
        for x in left.winfo_children()[1:]:
            x.destroy()
        query = search.get().casefold()
        for note in sorted(notes, key=lambda n: n.get("updated", ""), reverse=True):
            if query and query not in (note["title"] + note["body"]).casefold():
                continue
            ctk.CTkButton(
                left,
                text=f"{'★ ' if note.get('favorite') else ''}{note['title']}\n{note.get('updated','')[:16]}",
                anchor="w",
                height=50,
                command=lambda item=note: load(item),
            ).pack(fill="x", pady=2)

    def clear():
        selected["id"] = None
        title.delete(0, "end")
        body.delete("1.0", "end")

    def load(note):
        selected["id"] = note["id"]
        title.delete(0, "end")
        title.insert(0, note["title"])
        body.delete("1.0", "end")
        body.insert("1.0", note["body"])

    def save():
        now = datetime.now().isoformat(timespec="minutes")
        note_id = selected["id"] or str(datetime.now().timestamp())
        item = {
            "id": note_id,
            "title": title.get().strip() or "Untitled note",
            "body": body.get("1.0", "end-1c"),
            "updated": now,
            "favorite": False,
        }
        is_new = True
        for i, n in enumerate(notes):
            if n["id"] == item["id"]:
                item["favorite"] = n.get("favorite", False)
                notes[i] = item
                is_new = False
                break
        else:
            notes.append(item)

        selected["id"] = item["id"]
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
        contract.publish(
            SystemEvents.NOTIFICATION_DISPATCH,
            data={
                "title": "Note Saved",
                "message": f"Saved '{item['title']}'",
                "source_app": "Notes",
                "priority": "low",
                "category": "note",
            },
        )

    ctk.CTkButton(left, text="+ NEW NOTE", command=clear).pack(fill="x", pady=(0, 8))
    search.bind("<KeyRelease>", render)
    w.bind("<Control-s>", lambda e: (save(), "break"))
    w.after(30000, lambda: (save() if title.get() or body.get("1.0", "end-1c") else None))
    render()
    return w
