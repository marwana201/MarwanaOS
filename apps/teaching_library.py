"""Teaching Library: categorize, favorite and manage lesson materials."""
import os
import customtkinter as ctk
from tkinter import filedialog, messagebox

from core.data_store import read_json, write_json
from core.i18n import tr
from ui import a11y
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
    icon_button,
    primary,
    resolve,
    section_label,
    style_entry,
    style_scroll)

DEFAULT_CATEGORIES = ("Lesmateriaal", "Werkbladen", "Toetsen", "Presentaties", "Video's", "Overig")

# Language-independent sentinel for the "all categories" filter state
# (WP-U-5G): the previous literal "Alle" was compared against
# ``tr("tl.cat_all")``, which breaks whenever the active language's
# label differs — the filter then hid every record.
CAT_ALL = "__all__"


class LibraryConflict(Exception):
    """Raised when reload-before-write cannot find the intended record
    on disk (deleted or re-identified by another surface)."""


def _fingerprint(record):
    """Stable record identity: ``path`` when present (never edited),
    else a name+category fallback for legacy/pathless records."""
    path = str((record or {}).get("path") or "").strip()
    if path:
        return ("path", path)
    return ("namecat",
            str((record or {}).get("name") or ""),
            str((record or {}).get("category") or ""))


def _find_by_fp(disk, fp):
    for r in disk:
        if _fingerprint(r) == fp:
            return r
    return None


def _index_by_identity(disk, target):
    for i, r in enumerate(disk):
        if r is target:
            return i
    return -1


def _reconcile_toggle(disk, fp):
    """Flip ``favorite`` on the disk copy of the record."""
    target = _find_by_fp(disk, fp)
    if target is None:
        raise LibraryConflict("record_missing")
    target["favorite"] = not target.get("favorite", False)


def _reconcile_remove(disk, fp):
    """Remove the disk copy; a record already gone elsewhere is a
    no-op (idempotent delete), not a conflict."""
    target = _find_by_fp(disk, fp)
    if target is None:
        return
    idx = _index_by_identity(disk, target)
    if idx >= 0:
        disk.pop(idx)


def _reconcile_edit(disk, fp, updates):
    """Apply edited fields onto the disk copy, preserving fields this
    surface did not touch (e.g. notes edited in the window)."""
    target = _find_by_fp(disk, fp)
    if target is None:
        raise LibraryConflict("record_missing")
    target.update(updates)


def open_teaching_library(app, *, container=None, compact=None):
    """Build the Teaching Library.

    ``container`` (WP-U-5G): when a frame is passed, the full UI is
    built inside it — no toplevel, window registration or chrome —
    for the Focus Pane host. The standalone window path is unchanged.
    ``compact`` forces the two-row pane header; defaults to pane mode.
    Every write reloads ``library.json`` first and reconciles onto the
    fresh disk state keyed on the record fingerprint (``path``), so
    simultaneous pane/window use cannot silently drop records. The
    returned widget carries ``_surface_reload`` for rebuild-on-focus.
    """
    is_pane = container is not None
    compact = is_pane if compact is None else compact
    # Theme-resolved surfaces (WP-U-5G): dark values identical to the
    # legacy constants; light mode gets the shared light ramp.
    BG = resolve("background_secondary")
    BG_DEEPEST = resolve("background")
    PANEL = resolve("surface")
    PANEL_HOVER = resolve("surface_hover")
    PANEL_ACTIVE = resolve("surface_active")
    BORDER = resolve("border")
    TEXT = resolve("text_primary")
    MUTED = resolve("text_secondary")

    w = container if is_pane else ctk.CTkToplevel(app)
    top = w.winfo_toplevel()
    if not is_pane:
        w.title("MarwanaOS // " + tr("teaching_library.title"))
        w.geometry("1000x660")
        w.minsize(780, 560)
        w.configure(fg_color=BG)
        register_window(w, "LES MATERIAAL")

    records = read_json("library.json", [])
    if not isinstance(records, list):
        records = []
    state = {"category": CAT_ALL, "favorites_only": False}

    title_bar = ctk.CTkFrame(w, fg_color="transparent")
    title_bar.pack(fill="x", padx=22, pady=(18 if not is_pane else 8, 4))
    ctk.CTkLabel(title_bar, text="▦", font=font("heading", "bold"),
                 text_color=ACCENT).pack(side="left", padx=(0, 10))
    ctk.CTkLabel(title_bar, text=tr("teaching_library.title"), font=font("heading", "bold"),
                 text_color=TEXT).pack(side="left")

    def _open_in_pane():
        try:
            from core.app_navigation import activate_app
            activate_app(app, "Teaching Library", surface="pane")
        except Exception:
            pass

    # Window mode only: "show in Focus Pane" affordance when the desktop
    # shell provides a pane host (WP-U-5G) — same pattern as Notes/LP.
    if not is_pane:
        try:
            _desk = getattr(app, "desktop", None)
            if getattr(_desk, "focus_pane", None) is not None:
                _pb = icon_button(title_bar, "⧉", command=_open_in_pane,
                                  size=26, kind="ghost")
                a11y.label_icon_button(_pb, tr("focus_pane.open_pane"))
                _pb.pack(side="right", padx=(0, 10))
        except Exception:
            pass
    section_label(title_bar, "Bibliotheek", text_color=MUTED).pack(side="right", pady=8)

    header = ctk.CTkFrame(w, fg_color="transparent")
    header.pack(fill="x", padx=22, pady=(0, 8))
    if compact:
        row1 = ctk.CTkFrame(header, fg_color="transparent")
        row1.pack(fill="x")
        row2 = ctk.CTkFrame(header, fg_color="transparent")
        row2.pack(fill="x", pady=(6, 0))
    else:
        row1 = row2 = header
    search = ctk.CTkEntry(row1, placeholder_text=tr("teaching_library.search_placeholder"), height=38)
    style_entry(search, font=font("small"))
    search.pack(side="left", fill="x", expand=True, padx=(0, 8))
    from core import text_limits
    text_limits.guard_paste(search, "search")

    categories = sorted({str(r.get("category") or "Overig") for r in records} | set(DEFAULT_CATEGORIES))
    cat_values = [tr("tl.cat_all")] + categories

    def _cat_select(value):
        # Display label -> internal sentinel/category name.
        state["category"] = CAT_ALL if value == tr("tl.cat_all") else value
        render()

    cat_menu = ctk.CTkOptionMenu(row2, values=cat_values,
                                 width=110 if compact else 150, height=38,
                                 fg_color=PANEL, button_color=PANEL_HOVER,
                                 text_color=TEXT, font=font("small"),
                                 command=_cat_select)
    cat_menu.set(tr("tl.cat_all"))
    cat_menu.pack(side="left", padx=(0, 8))
    fav_parent = row2 if compact else row1
    fav_only = ctk.CTkCheckBox(fav_parent, text=tr("teaching_library.fav_only"), font=font("small"),
                               text_color=TEXT, fg_color=PANEL_ACTIVE, hover_color=PANEL_HOVER,
                               checkmark_color=ACCENT,
                               command=lambda: setattr(state, "favorites_only", fav_only.get()) or render())
    fav_only.pack(side="left", padx=(0, 8))
    if compact:
        primary(row1, "+  Materiaal", lambda: add_material(), kind="accent",
                height=38, font=font("small", "bold")).pack(side="right")
        primary(row2, "+  Categorie", lambda: add_category(), height=38,
                fg_color=PANEL, hover_color=PANEL_HOVER, border_width=1,
                border_color=BORDER, text_color=TEXT,
                font=font("small", "bold")).pack(side="left", padx=(6, 0))
    else:
        primary(row1, "+  Materiaal", lambda: add_material(), kind="accent",
                height=38, font=font("small", "bold")).pack(side="left")
        primary(row1, "+  Categorie", lambda: add_category(), height=38,
                fg_color=PANEL, hover_color=PANEL_HOVER, border_width=1,
                border_color=BORDER, text_color=TEXT,
                font=font("small", "bold")).pack(side="left", padx=(6, 0))

    frame = ctk.CTkScrollableFrame(w, fg_color="transparent")
    style_scroll(frame)
    frame.pack(fill="both", expand=True, padx=22, pady=(0, 12))

    def render(*_):
        for child in frame.winfo_children():
            child.destroy()
        items = visible_records()
        if not items:
            empty_state(frame, icon="▦", title=tr("teaching_library.empty_title"),
                        hint=tr("tl.empty_hint")).pack(pady=40)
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
            ctk.CTkLabel(info, text=f"{'★ ' if fav else ''}{record.get('name', tr('tl.fallback_name'))}",
                         anchor="w", font=font("body", "bold"), text_color=TEXT).pack(anchor="w")
            meta = record.get("category") or "Overig"
            if record.get("notes"):
                meta += f"  •  {record['notes'][:80]}"
            ctk.CTkLabel(info, text=meta, anchor="w", font=font("small"),
                         text_color=MUTED).pack(anchor="w")
            primary(row, tr("tl.open"), lambda r=record: open_file(r), width=84, height=32,
                    font=font("micro", "bold", mono=True)).pack(side="right", padx=4, pady=8)
            _fav = ctk.CTkButton(row, text="★" if fav else "☆", width=34, height=32, corner_radius=8,
                          fg_color="transparent", hover_color=PANEL_HOVER,
                          text_color=ACCENT, font=font("small"),
                          command=lambda r=record: toggle_favorite(r))
            a11y.label_icon_button(_fav, tr("a11y.favorite"), tr("a11y.favorite_tip"))
            _fav.pack(side="right", padx=2, pady=8)
            primary(row, tr("tl.edit"), lambda r=record: edit_record(r), width=80, height=32,
                    fg_color="transparent", hover_color=PANEL_HOVER, text_color=TEXT,
                    font=font("micro", "bold", mono=True)).pack(side="right", padx=2, pady=8)
            _del = ctk.CTkButton(row, text="×", width=34, height=32, corner_radius=8,
                          fg_color="transparent", hover_color=DANGER_SOFT,
                          text_color=DANGER, font=font("body", "bold"),
                          command=lambda r=record: remove_record(r))
            a11y.label_icon_button(_del, tr("a11y.remove_item"))
            _del.pack(side="right", padx=4, pady=8)

    def visible_records():
        query = search.get().casefold()
        out = []
        for record in records:
            if state["favorites_only"] and not record.get("favorite"):
                continue
            if (state["category"] != CAT_ALL
                    and (record.get("category") or "Overig") != state["category"]):
                continue
            if query and query not in (record.get("name", "") + record.get("category", "") + record.get("notes", "")).casefold():
                continue
            out.append(record)
        out.sort(key=lambda r: (not r.get("favorite", False), str(r.get("name", "")).casefold()))
        return out

    def _reload_records():
        fresh = read_json("library.json", [])
        records[:] = fresh if isinstance(fresh, list) else []

    def _on_conflict():
        # Another surface changed the store — resync and tell the user;
        # nothing is silently overwritten.
        _reload_records()
        render()
        try:
            messagebox.showwarning(tr("teaching_library.title"),
                                   tr("teaching_library.conflict_body"),
                                   parent=top)
        except Exception:
            pass

    def _commit(mutate):
        """Reload-before-write: apply ``mutate(disk)`` to a fresh disk
        read, persist the reconciled list, then resync memory + view."""
        disk = read_json("library.json", [])
        if not isinstance(disk, list):
            disk = []
        try:
            mutate(disk)
        except LibraryConflict:
            _on_conflict()
            return False
        write_json("library.json", disk)
        records[:] = disk
        render()
        return True

    def open_file(record):
        path = record.get("path", "")
        if path and os.path.exists(path):
            os.startfile(path)
        else:
            messagebox.showwarning(tr("teaching_library.title"), tr("teaching_library.file_not_found", path=path), parent=top)

    def toggle_favorite(record):
        fp = _fingerprint(record)
        _commit(lambda d: _reconcile_toggle(d, fp))

    def remove_record(record):
        if not messagebox.askyesno(tr("teaching_library.delete_title"), tr('tl.delete_confirm', name=record.get('name')), parent=top):
            return
        fp = _fingerprint(record)
        _commit(lambda d: _reconcile_remove(d, fp))

    def edit_record(record):
        fp = _fingerprint(record)
        dialog = ctk.CTkToplevel(top)
        dialog.title(tr("tl.edit_title"))
        dialog.geometry("460x380")
        dialog.configure(fg_color=BG)
        dialog.transient(top)
        from ui.motion import animate_popup; animate_popup(dialog)
        ctk.CTkLabel(dialog, text=tr("teaching_library.field_name"), font=font("micro", "bold", mono=True),
                     text_color=MUTED).pack(anchor="w", padx=16, pady=(14, 2))
        name_entry = ctk.CTkEntry(dialog, height=38); style_entry(name_entry, font=font("small"))
        name_entry.insert(0, record.get("name", "")); name_entry.pack(fill="x", padx=16)
        ctk.CTkLabel(dialog, text=tr("teaching_library.field_category"), font=font("micro", "bold", mono=True),
                     text_color=MUTED).pack(anchor="w", padx=16, pady=(10, 2))
        cat_entry = ctk.CTkOptionMenu(dialog, values=categories + ["Nieuw…"], width=150,
                                      fg_color=PANEL, button_color=PANEL_HOVER,
                                      text_color=TEXT, font=font("small"))
        cat_entry.set(record.get("category", "Overig")); cat_entry.pack(fill="x", padx=16)
        ctk.CTkLabel(dialog, text=tr("teaching_library.field_notes"), font=font("micro", "bold", mono=True),
                     text_color=MUTED).pack(anchor="w", padx=16, pady=(10, 2))
        notes_box = ctk.CTkTextbox(dialog, height=90, font=font("small"), corner_radius=10,
                                   border_width=1, border_color=BORDER, fg_color=BG_DEEPEST,
                                   text_color=TEXT)
        notes_box.insert("1.0", record.get("notes", "")); notes_box.pack(fill="x", padx=16)
        text_limits.guard_paste(name_entry, "title")
        text_limits.guard_paste(notes_box, "note_body")
        fav_var = ctk.BooleanVar(value=bool(record.get("favorite")))
        ctk.CTkCheckBox(dialog, text=tr("teaching_library.favorite"), variable=fav_var,
                        font=font("small"), text_color=TEXT,
                        fg_color=PANEL_ACTIVE,
                        hover_color=PANEL_HOVER, checkmark_color=ACCENT).pack(anchor="w", padx=16, pady=8)

        def save():
            category = cat_entry.get()
            if category == "Nieuw…":
                _cat_dialog = ctk.CTkInputDialog(text=tr("teaching_library.new_category_prompt"), title=tr("teaching_library.new_category_title"))
                category = _cat_dialog.get_input() or record.get("category", "Overig")
            updates = {
                "name": name_entry.get().strip() or record.get("name", "Materiaal"),
                "category": category,
                "notes": notes_box.get("1.0", "end-1c").strip(),
                "favorite": fav_var.get(),
            }
            # Fingerprint was captured before the dialog opened — it
            # identifies the disk record even if this edit renames it.
            _commit(lambda d: _reconcile_edit(d, fp, updates))
            dialog.destroy()

        primary(dialog, "OPSLAAN", save, kind="accent", height=38,
                font=font("small", "bold")).pack(fill="x", padx=16, pady=14)

    def add_material():
        paths = filedialog.askopenfilenames(parent=top, title=tr("teaching_library.add_files_title"))
        if not paths:
            return
        category = (state["category"] if state["category"] != CAT_ALL
                    else DEFAULT_CATEGORIES[0])
        new_records = [{"name": os.path.basename(path), "path": path,
                        "category": category, "favorite": False, "notes": ""}
                       for path in paths]
        # Appending is always conflict-free: it can never overwrite a
        # record another surface added or edited.
        _commit(lambda d: d.extend(new_records))

    def add_category():
        _cat_dialog2 = ctk.CTkInputDialog(text=tr("teaching_library.new_category_prompt"), title=tr("teaching_library.new_category_title"))
        name = _cat_dialog2.get_input()
        if name and name.strip():
            categories.append(name.strip())
            cat_menu.configure(values=[tr("tl.cat_all")] + sorted(set(categories)))
            state["category"] = name.strip()
            cat_menu.set(name.strip()); render()

    def _surface_reload():
        # Rebuild-on-focus (WP-U-5G): refresh records from disk without
        # touching view state (search text, category, favorites filter).
        _reload_records()
        render()

    search.bind("<KeyRelease>", render)
    render()
    w._surface_reload = _surface_reload
    return w
