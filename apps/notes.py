"""Local, autosaving note workspace with MarwanaOS Event Bus integration."""
from datetime import datetime
from itertools import count
import threading
import customtkinter as ctk
from core.i18n import tr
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
    icon_button,
    primary,
    style_entry,
    style_scroll,
    resolve,
    PANEL_ACTIVE_HOVER,)

AUTOSAVE_MS = 1500
_CONFLICT_SEQ = count()


def _content_key(note):
    """Content fingerprint used for cross-surface conflict detection."""
    return (note.get("title"), note.get("body"))


def _merge_touched(disk_note, our_note, base_content):
    """Resolve one touched id where the disk version also changed.

    Returns a list of records (normally one). Cases:

    * no baseline / disk unchanged / convergent edit -> ours wins;
    * we only touched metadata (e.g. favorite) -> disk content kept,
      our non-content flags carried over;
    * genuine both-edited conflict -> our version keeps the id (the
      persisting surface's user expects their edit in place) and the
      disk version is preserved as a marked conflict copy — no work is
      silently lost in either direction.
    """
    disk_c = _content_key(disk_note)
    our_c = _content_key(our_note)
    if base_content is None or disk_c == base_content or disk_c == our_c:
        return [our_note]
    if our_c == base_content:
        merged = dict(disk_note)
        for key in ("favorite",):
            if key in our_note:
                merged[key] = our_note[key]
        return [merged]
    copy = dict(disk_note)
    stamp = (f"{int(datetime.now().timestamp() * 1000)}_"
             f"{next(_CONFLICT_SEQ)}")
    copy["id"] = f"{disk_note.get('id')}__conflict_{stamp}"
    suffix = tr("notes.conflict_suffix")
    title = str(disk_note.get("title") or "").strip()
    copy["title"] = f"{title} {suffix}".strip()
    return [our_note, copy]


def _merge_notes(disk, ours, touched, deleted, base=None):
    """Merge a persist snapshot with the on-disk notes list (WP-U-5A/5B).

    Notes may be open in two surfaces at once (standalone window and
    Focus Pane) plus the Quick Notes desktop widget — all share
    ``notes.json``. Only ids this surface actually changed (``touched``)
    or removed (``deleted``) override the disk version; every other
    record keeps the disk state so one surface never clobbers edits it
    did not make. ``base`` maps id -> content fingerprint as this
    surface last knew it, enabling same-id conflict detection.
    Returns a new list; inputs are not mutated.
    """
    base = base or {}
    ours_by_id = {n.get("id"): n for n in ours
                  if isinstance(n, dict) and n.get("id") is not None}
    merged, seen = [], set()
    for note in disk:
        if not isinstance(note, dict):
            continue
        nid = note.get("id")
        if nid in deleted:
            continue
        if nid in touched and nid in ours_by_id:
            merged.extend(
                _merge_touched(note, ours_by_id[nid], base.get(nid)))
        else:
            merged.append(note)
        seen.add(nid)
    for note in ours:
        if not isinstance(note, dict):
            continue
        nid = note.get("id")
        if nid is None or nid in seen or nid in deleted or nid not in touched:
            continue
        merged.append(note)
        seen.add(nid)
    return merged


def open_notes(app, note_id=None, *, container=None):
    """Build the Notes workspace.

    ``container`` (WP-U-5A): when a frame is passed, the full Notes UI is
    built inside it as a Focus Pane surface — no toplevel, no window
    registration, no window-chrome protocols. The standalone window path
    is unchanged. The returned widget carries ``_pane_flush`` (pane) and
    ``_surface_reload`` (both) hooks used by the shell.
    """
    is_pane = container is not None
    # Theme-resolved surfaces (WP-U-5B audit): the dark values are
    # identical to the legacy constants; light mode gets the shared
    # light ramp. Local names shadow the module constants for the whole
    # builder, so pane and window surfaces resolve identically.
    BG = resolve("background_secondary")
    BG_ALT = resolve("surface_secondary")
    BG_DEEPEST = resolve("background")
    PANEL = resolve("surface")
    PANEL_HOVER = resolve("surface_hover")
    PANEL_ACTIVE = resolve("surface_active")
    PANEL_ACTIVE_HOVER = resolve("surface_active_hover")
    BORDER = resolve("border")
    TEXT = resolve("text_primary")
    MUTED = resolve("text_secondary")
    w = container if is_pane else ctk.CTkToplevel(app)
    if not is_pane:
        w.title("MarwanaOS // " + tr("notes.title"))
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
             "persisting": False,
             "touched": set(), "deleted": set(), "base": {}}
    # Content fingerprints as last synced with disk — the baseline for
    # same-id conflict detection in _merge_notes (WP-U-5B).
    state["base"] = {n.get("id"): _content_key(n) for n in notes
                     if isinstance(n, dict) and n.get("id") is not None}
    sidebar = ctk.CTkFrame(w, width=150 if is_pane else 260,
                           fg_color=BG_ALT, corner_radius=0)
    sidebar.pack(side="left", fill="y")
    sidebar.pack_propagate(False)
    search = ctk.CTkEntry(sidebar, placeholder_text=tr("notes.search"), height=36)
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

    # Tutorial targets (Phase 4 pilot) — registration only, no behavior change.
    try:
        from ui.tutorials.widget_targets import tag as _ttag
        _ttag(search, "notes.sidebar.search", app_id="Notes",
              role="search-notes")
        _ttag(title, "notes.editor.title", app_id="Notes",
              role="note-title")
        _ttag(body, "notes.editor.body", app_id="Notes",
              role="note-body")
        _ttag(sidebar, "notes.sidebar.panel", app_id="Notes",
              role="notes-sidebar")
    except Exception:
        pass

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
        touched_snap = set(state["touched"])
        deleted_snap = set(state["deleted"])
        base_snap = dict(state["base"])
        state["persist_pending"] = False
        state["persisting"] = True
        _paint_save_state()

        def work():
            # Re-read + merge at write time: a second surface (Focus
            # Pane, Quick Notes widget) may have written since our last
            # read — only our touched/deleted ids may override disk.
            # If the store is unreadable we fall back to the plain
            # snapshot so a transient read failure can never drop notes.
            from core.data_store import data_dir
            payload = snapshot
            store = data_dir("data") / "notes.json"
            try:
                if store.is_file():
                    disk = read_json("notes.json", [])
                    if isinstance(disk, list):
                        payload = _merge_notes(disk, snapshot,
                                               touched_snap, deleted_snap,
                                               base_snap)
            except Exception:
                payload = snapshot
            ok = bool(write_json("notes.json", payload))

            def done():
                state["persist_thread"] = None
                state["persisting"] = False
                if not ok:
                    state["dirty"] = True
                else:
                    # Resync content baselines to the merged disk state
                    # so the next persist compares against what actually
                    # landed — not against pre-edit content.
                    try:
                        state["base"] = {
                            n.get("id"): _content_key(n)
                            for n in payload
                            if isinstance(n, dict)
                            and n.get("id") is not None}
                    except Exception:
                        pass
                    # Only clear the ids this write actually persisted —
                    # edits made while the thread was in flight stay
                    # tracked for the pending re-persist.
                    state["touched"].difference_update(touched_snap)
                    state["deleted"].difference_update(deleted_snap)
                    if state["persist_pending"]:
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
                PANEL_ACTIVE_HOVER if note.get("id") == selected["id"] else PANEL_HOVER,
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
        state["base"][note["id"]] = _content_key(note)
        title.delete(0, "end")
        title.insert(0, note["title"])
        body.delete("1.0", "end")
        body.insert("1.0", note["body"])

    def _reload_from_disk():
        """Rebuild-on-focus (WP-U-5A): refresh from notes.json when clean.

        Invoked by ``activate_app`` when this surface is reused/lifted
        and by the Focus Pane host before showing. Skipped while edits
        or a persist are in flight so typing is never clobbered; the
        merge-on-write in ``_persist_now`` covers cross-surface writes
        that land between reloads.
        """
        thread = state["persist_thread"]
        busy = (state["dirty"] or state["autosave_job"] is not None
                or state["persist_pending"]
                or (thread is not None and thread.is_alive()))
        if busy:
            return False
        try:
            fresh = read_json("notes.json", [])
        except Exception:
            return False
        if not isinstance(fresh, list) or fresh == notes:
            return False
        notes[:] = fresh
        state["base"] = {n.get("id"): _content_key(n) for n in fresh
                         if isinstance(n, dict)
                         and n.get("id") is not None}
        render()
        current = next((n for n in notes
                        if n.get("id") == selected["id"]), None)
        if current is not None:
            load(current)
        elif selected["id"] is not None:
            clear()
        return True

    def _paint_save_state():
        if not save_state.winfo_exists():
            return
        if state["persist_thread"] is not None and state["persist_thread"].is_alive():
            save_state.configure(text="Opslaan…", text_color=MUTED)
        elif state["autosave_job"] is not None:
            save_state.configure(text="Opslaan…", text_color=MUTED)
        elif state["dirty"]:
            save_state.configure(text=tr("notes.unsaved"), text_color=WARNING)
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
        state["touched"].add(note.get("id"))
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
                bad.message + " " + text_limits._tr("text.paste_kept"),
                parent=w.winfo_toplevel())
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
        state["touched"].add(item["id"])
        state["deleted"].discard(item["id"])
        # NOTE: state["base"] is NOT updated here — it tracks the last
        # disk-synced content, not our latest edit. It resyncs to the
        # merged payload when the persist worker reports success.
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
        if not messagebox.askyesno("Notitie verwijderen", f"'{note['title']}' definitief verwijderen?", parent=w.winfo_toplevel()):
            return
        notes.remove(note)
        state["deleted"].add(note.get("id"))
        state["touched"].discard(note.get("id"))
        state["base"].pop(note.get("id"), None)
        _persist_now()
        clear()
        render()

    toolbar = ctk.CTkFrame(sidebar, fg_color="transparent")
    toolbar.pack(fill="x", padx=12, pady=(0, 14))
    primary(toolbar, "+  Nieuwe notitie", clear, kind="accent", height=36,
            font=font("small", "bold")).pack(side="left", fill="x", expand=True, padx=(0, 4))
    primary(toolbar, "WIS", remove, kind="danger", width=52, height=36,
            font=font("small", "bold")).pack(side="left", padx=(4, 0))

    def _open_in_pane():
        try:
            from core.app_navigation import activate_app
            activate_app(app, "Notes", surface="pane")
        except Exception:
            pass

    # Window mode only: a "show in Focus Pane" affordance when the
    # desktop shell provides a pane host (WP-U-5A).
    if not is_pane:
        try:
            _desk = getattr(app, "desktop", None)
            if getattr(_desk, "focus_pane", None) is not None:
                from ui import a11y
                _pb = icon_button(header, "⧉",
                                  command=_open_in_pane,
                                  size=26, kind="ghost")
                a11y.label_icon_button(_pb, tr("focus_pane.open_pane"))
                _pb.pack(side="right", padx=(0, 6), pady=6)
        except Exception:
            pass

    search.bind("<KeyRelease>", render)
    title.bind("<KeyRelease>", mark_dirty)
    body.bind("<KeyRelease>", mark_dirty)
    # Paste/cut don't emit KeyRelease — without these a paste-only edit
    # would never be marked dirty and would be lost on close.
    for seq in ("<<Paste>>", "<<Cut>>"):
        title.bind(seq, mark_dirty, add="+")
        body.bind(seq, mark_dirty, add="+")
    if is_pane:
        # A plain frame cannot own a toplevel-scoped binding — binding
        # <Control-s> on it would never see editor keys anyway, and
        # binding on the root would fire shell-wide. Bind the editors.
        title.bind("<Control-s>", lambda e: (save(), "break"))
        body.bind("<Control-s>", lambda e: (save(), "break"))
    else:
        w.bind("<Control-s>", lambda e: (save(), "break"))

    def _flush():
        save(notify=False, refresh=False)
        # Give the in-flight atomic write a moment to finish so the last
        # autosave is not lost when the surface closes.
        t = state["persist_thread"]
        if t is not None and t.is_alive():
            t.join(timeout=3)

    def _on_close():
        _flush()
        w.destroy()

    if is_pane:
        # The Focus Pane host owns destruction: it calls _pane_flush
        # first, then destroys the container itself.
        w._pane_flush = _flush
    else:
        w.protocol("WM_DELETE_WINDOW", _on_close)
    # Rebuild-on-focus hook (WP-U-5A): activate_app calls this when the
    # window is reused/lifted so a second surface's writes are picked up.
    w._surface_reload = _reload_from_disk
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
