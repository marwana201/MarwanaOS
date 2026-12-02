"""Local, autosaving note workspace with MarwanaOS Event Bus integration."""
from datetime import datetime
import threading
import customtkinter as ctk
from tkinter import messagebox

from core.app_contract import AppContract
from core.data_store import read_json, write_json
from core.event_catalog import DocumentEvents, NoteEvents, SystemEvents
from core.window_manager import register_window
from ui.design import (ACCENT,
    BG,
    BG_ALT,
    BG_DEEPEST,
    BORDER,
    MUTED,
    PANEL,
    PANEL_ACTIVE,
    PANEL_HOVER,
    SUCCESS,
    TEXT,
    WARNING,
    animated_hover,
    font,
    primary,
    style_entry,
    style_scroll)

AUTOSAVE_MS = 1500


def open_notes(app, note_id=None):
    w = ctk.CTkToplevel(app)
    w.title("MarwanaOS // NOTES")
    w.geometry("980x660")
    w.minsize(760, 560)
    w.configure(fg_color=BG)
    register_window(w, "NOTES")

    # Connect with MarwanaOS Application Contract
    contract = AppContract(app_id="notes", window=w)

    notes = read_json("notes.json", [])
    selected = {"id": None}
    state = {"dirty": False, "autosave_job": None,
             "persist_thread": None, "persist_pending": False,
             "persisting": False}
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
    save_state = ctk.CTkLabel(header, text="", font=font("micro"), text_color=MUTED)
    save_state.pack(side="right", pady=6)

    title = ctk.CTkEntry(main, placeholder_text="Titel", height=44, font=font("title"))
    style_entry(title)
    title.pack(fill="x", pady=(0, 8))
    body = ctk.CTkTextbox(main, font=font("body"), corner_radius=10, border_width=1,
                          border_color=BORDER, fg_color=BG_DEEPEST, text_color=TEXT)
    body.pack(fill="both", expand=True)

    # Generous input protection: oversized pastes are rejected before
    # insertion; the counter appears only near the 500k limit.
    from core import text_limits
    text_limits.guard_paste(title, "title")
    text_limits.guard_paste(body, "note_body")
    counter = ctk.CTkLabel(main, text="", font=font("micro"),
                           text_color=MUTED, anchor="e")
    counter.pack(fill="x", pady=(2, 0))
    text_limits.attach_counter(body, counter, "note_body")

    def has_content():
        # Cheap check: index() returns "line.col" without copying the text,
        # unlike body.get() which duplicates the whole document per keystroke.
        if title.get().strip():
            return True
        try:
            return body.index("end-1c") != "1.0"
        except Exception:
            return bool(body.get("1.0", "end-1c").strip())

    def _persist_now():
        """Serialize + write notes.json off the GUI thread.

        Single-flight: while a write is running, further saves only mark
        ``persist_pending``; the worker re-snapshots the latest list when
        it finishes, so the last write always contains the newest content.
        On failure the note is marked dirty again — unsaved changes are
        never silently dropped.
        """
        thread = state["persist_thread"]
        if thread is not None and thread.is_alive():
            state["persist_pending"] = True
            return
        snapshot = [dict(n) for n in notes]
        state["persist_pending"] = False
        state["persisting"] = True
        _paint_save_state()

        def work():
            ok = bool(write_json("notes.json", snapshot))

            def done():
                state["persist_thread"] = None
                state["persisting"] = False
                if not ok:
                    state["dirty"] = True
                elif state["persist_pending"]:
                    _persist_now()
                    return
                _paint_save_state()
            try:
                w.after(0, done)
            except Exception:
                pass

        t = threading.Thread(target=work, daemon=True)
        state["persist_thread"] = t
        t.start()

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
                fg_color=PANEL_ACTIVE if note.get("id") == selected["id"] else PANEL,
                hover_color=PANEL_ACTIVE if note.get("id") == selected["id"] else PANEL,
                border_width=1,
                border_color=ACCENT if note.get("id") == selected["id"] else BORDER,
                text_color=TEXT, font=font("small"),
            )
            animated_hover(
                note_btn,
                PANEL_ACTIVE if note.get("id") == selected["id"] else PANEL,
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

    def _paint_save_state():
        if not save_state.winfo_exists():
            return
        if state["persist_thread"] is not None and state["persist_thread"].is_alive():
            save_state.configure(text="Opslaan…", text_color=MUTED)
        elif state["autosave_job"] is not None:
            save_state.configure(text="Opslaan…", text_color=MUTED)
        elif state["dirty"]:
            save_state.configure(text="Niet opgeslagen", text_color=WARNING)
        else:
            save_state.configure(text="Opgeslagen", text_color=SUCCESS)

    def mark_dirty(*_):
        if selected["id"] is not None or has_content():
            state["dirty"] = True
            schedule_autosave()
            _paint_save_state()

    def schedule_autosave():
        if state["autosave_job"] is not None:
            try:
                w.after_cancel(state["autosave_job"])
            except Exception:
                pass
        state["autosave_job"] = w.after(AUTOSAVE_MS, autosave)
        _paint_save_state()

    def autosave():
        state["autosave_job"] = None
        if state["dirty"]:
            save(notify=False, refresh=False)
        _paint_save_state()

    def toggle_favorite(note):
        note["favorite"] = not note.get("favorite", False)
        _persist_now()
        render()

    def save(notify=True, refresh=None):
        if not has_content() and selected["id"] is None:
            state["dirty"] = False
            return
        # Never silently truncate or save oversized content.
        body_text = body.get("1.0", "end-1c")
        bad = text_limits.validate_text(title.get(), "title")
        if bad.ok:
            bad = text_limits.validate_text(body_text, "note_body")
        if not bad.ok:
            messagebox.showwarning(
                "MarwanaOS",
                bad.message + " " + text_limits._tr("text.paste_kept"))
            return
        now = datetime.now().isoformat(timespec="minutes")
        note_id = selected["id"] or str(datetime.now().timestamp())
        existing = next((n for n in notes if n["id"] == note_id), None)
        item = {
            "id": note_id,
            "title": title.get().strip() or "Naamloze notitie",
            "body": body_text,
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
        _persist_now()
        # Rebuilding the whole sidebar on every autosave is wasted work;
        # only refresh when membership changed or the user saved manually.
        if refresh is None:
            refresh = notify or is_new
        if refresh:
            render()
        _paint_save_state()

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
        _persist_now()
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
    # Paste/cut don't emit KeyRelease — without these a paste-only edit
    # would never be marked dirty and would be lost on close.
    for seq in ("<<Paste>>", "<<Cut>>"):
        title.bind(seq, mark_dirty, add="+")
        body.bind(seq, mark_dirty, add="+")
    w.bind("<Control-s>", lambda e: (save(), "break"))
    def _on_close():
        save(notify=False, refresh=False)
        # Give the in-flight atomic write a moment to finish so the last
        # autosave is not lost when the window closes.
        t = state["persist_thread"]
        if t is not None and t.is_alive():
            t.join(timeout=3)
        w.destroy()

    w.protocol("WM_DELETE_WINDOW", _on_close)
    render()
    if note_id:
        target = next((note for note in notes if note.get("id") == note_id), None)
        if target:
            load(target)
    # Claim keyboard focus for the editor on open — same convention as
    # Calculator (display), Terminal (entry) and Chat (composer). Without
    # this, Tk focus stays on the toplevel/previous widget after a
    # palette or Start Menu launch and keystrokes never reach the text.
    from ui.focus import schedule_focus
    schedule_focus(body, 60)
    return w
