from core.i18n import tr
import copy
from datetime import date

import customtkinter as ctk
from tkinter import messagebox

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
    icon_button,
    primary,
    resolve,
    section_label,
    style_entry,
    style_scroll,
    PANEL_ACTIVE_HOVER,)


class LessonConflict(Exception):
    """Raised when reload-before-write cannot safely identify the
    intended lesson (index drifted or content changed on disk)."""


def _lesson_key(item):
    """Content fingerprint of the five editable lesson fields."""
    return (item.get("title"), item.get("date"), item.get("goals"),
            item.get("phases"), item.get("notes"))


def _verify_index(disk, index, baseline_key):
    """Guard: the disk lesson at ``index`` must still be the lesson the
    form was loaded from. Returns nothing; raises LessonConflict."""
    if index is None or not isinstance(disk, list):
        raise LessonConflict
    if not (0 <= index < len(disk)):
        raise LessonConflict
    target = disk[index]
    if not isinstance(target, dict) or _lesson_key(target) != baseline_key:
        raise LessonConflict


def _reconcile_save(disk, index, baseline_key, item):
    """Apply a form save onto the fresh disk list.

    Returns ``(new_list, selected_index)``. New lessons (index None)
    always append safely; existing lessons require the index+content
    guard so a shifted or edited-elsewhere record is never overwritten.
    """
    if not isinstance(disk, list):
        raise LessonConflict
    if index is None:
        return list(disk) + [item], len(disk)
    _verify_index(disk, index, baseline_key)
    new = list(disk)
    new[index] = item
    return new, index


def _reconcile_remove(disk, index, baseline_key):
    """Apply a delete onto the fresh disk list -> ``(new_list, None)``."""
    _verify_index(disk, index, baseline_key)
    return list(disk[:index]) + list(disk[index + 1:]), None


def _reconcile_duplicate(disk, index, baseline_key):
    """Clone the disk lesson after ``index`` -> ``(new_list, index+1)``.

    The clone comes from disk (the last persisted state — identical to
    what the form loaded, verified by the guard), never from a stale
    in-memory list.
    """
    _verify_index(disk, index, baseline_key)
    clone = copy.deepcopy(disk[index])
    clone["title"] = (str(clone.get("title", ""))
                      + tr("lesson_planner.copy_suffix"))
    new = list(disk)
    new.insert(index + 1, clone)
    return new, index + 1


def open_lesson_planner(app, lesson_index=None, *, container=None,
                        sidebar_width=None):
    """Build the Lesson Planner workspace.

    ``container`` (WP-U-5D foundation): when a frame is passed, the full
    UI is built inside it — no toplevel, window registration or chrome.
    The standalone window path is unchanged. ``sidebar_width`` narrows
    the lesson list for compact hosts (pane ~460 px); window default
    stays 250 px. The returned widget carries ``_pane_flush`` and
    ``_surface_reload`` hooks for the shell.
    """
    is_pane = container is not None
    # Theme-resolved surfaces (WP-U-5B/5D): dark values identical to the
    # legacy constants; light mode gets the shared light ramp. Local
    # names shadow module constants for the whole builder.
    BG = resolve("background_secondary")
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
        w.title("MarwanaOS // " + tr("lesson_planner.title"))
        w.geometry("960x660")
        w.minsize(760, 560)
        w.configure(fg_color=BG)
        register_window(w, "LESPLANNER")

    lessons = read_json("lessons.json", [])
    if not isinstance(lessons, list):
        lessons = []
    selected = {"index": None}
    state = {"dirty": False, "baseline": None}

    list_w = sidebar_width or (140 if is_pane else 250)
    left = ctk.CTkScrollableFrame(w, width=list_w, fg_color=BG_DEEPEST,
                                 corner_radius=0)
    left.pack(side="left", fill="y")
    style_scroll(left)
    # Rechter pane scrollt: op minsize (760x560) overstijgt de vaste
    # formuliervolgorde (titel + datum + 3 tekstvakken + secties) de
    # vensterhoogte — zonder scroll was de onderkant onbereikbaar.
    main = ctk.CTkScrollableFrame(w, fg_color="transparent")
    main.pack(side="left", fill="both", expand=True, padx=18, pady=18)
    style_scroll(main)

    head = ctk.CTkFrame(main, fg_color="transparent")
    head.pack(fill="x", pady=(0, 2))
    ctk.CTkLabel(head, text=tr("lesson_planner.title"),
                 font=font("title", "bold"), text_color=TEXT).pack(side="left")

    def _open_in_pane():
        try:
            from core.app_navigation import activate_app
            activate_app(app, "Lesson Planner", surface="pane")
        except Exception:
            pass

    # Window mode only: "show in Focus Pane" affordance when the desktop
    # shell provides a pane host (WP-U-5E) — same pattern as Notes.
    if not is_pane:
        try:
            _desk = getattr(app, "desktop", None)
            if getattr(_desk, "focus_pane", None) is not None:
                from ui import a11y
                _pb = icon_button(head, "⧉", command=_open_in_pane,
                                  size=26, kind="ghost")
                a11y.label_icon_button(_pb, tr("focus_pane.open_pane"))
                _pb.pack(side="right")
        except Exception:
            pass
    section_label(main, tr("lesson_planner.overview"), text_color=MUTED).pack(anchor="w", pady=(2, 10))

    section_label(main, tr("lesson_planner.what"), text_color=MUTED).pack(anchor="w", pady=(10, 0))
    title = ctk.CTkEntry(main, placeholder_text=tr("lesson_planner.lesson_title_placeholder"), height=40)
    style_entry(title)
    title.pack(fill="x", pady=(0, 8))
    lesson_date = ctk.CTkEntry(main, placeholder_text=tr("lesson_planner.date_placeholder"), height=40)
    style_entry(lesson_date)
    lesson_date.insert(0, str(date.today()))
    lesson_date.pack(fill="x", pady=6)

    section_label(main, tr("lesson_planner.goals_label"), text_color=MUTED).pack(anchor="w", pady=(8, 0))
    goals = ctk.CTkTextbox(main, height=75, font=font("small"), corner_radius=10,
                           border_width=1, border_color=BORDER, fg_color=BG_DEEPEST, text_color=TEXT)
    goals.pack(fill="x", pady=6)
    goals.insert("1.0", tr("lesson_planner.goals_hint"))
    section_label(main, tr("lesson_planner.phases_label"), text_color=MUTED).pack(anchor="w")
    phases = ctk.CTkTextbox(main, height=115, font=font("small"), corner_radius=10,
                            border_width=1, border_color=BORDER, fg_color=BG_DEEPEST, text_color=TEXT)
    phases.pack(fill="x", pady=6)
    phases.insert("1.0", tr("lesson_planner.phases_hint"))
    section_label(main, tr("lesson_planner.notes_label"), text_color=MUTED).pack(anchor="w")
    notes = ctk.CTkTextbox(main, height=130, font=font("small"), corner_radius=10,
                           border_width=1, border_color=BORDER, fg_color=BG_DEEPEST, text_color=TEXT)
    notes.pack(fill="both", expand=True, pady=6)
    notes.insert("1.0", tr("lesson_planner.notes_hint"))

    from core import text_limits
    text_limits.guard_paste(title, "title")
    text_limits.guard_paste(goals, "lesson_text")
    text_limits.guard_paste(phases, "lesson_text")
    text_limits.guard_paste(notes, "lesson_text")

    def _mark_dirty(*_):
        state["dirty"] = True

    def clear():
        selected["index"] = None
        state["baseline"] = None
        state["dirty"] = False
        for field in (title, lesson_date):
            field.delete(0, "end")
        lesson_date.insert(0, str(date.today()))
        for field, hint in ((goals, tr("lesson_planner.goals_hint")),
                            (phases, tr("lesson_planner.phases_hint")),
                            (notes, tr("lesson_planner.notes_hint"))):
            field.delete("1.0", "end")
            field.insert("1.0", hint)

    def load(index):
        selected["index"] = index
        state["dirty"] = False
        item = lessons[index]
        state["baseline"] = copy.deepcopy(item)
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
        primary(pad, tr("lesson_planner.new_lesson"), clear, kind="primary", height=36,
                fg_color=PANEL_ACTIVE, hover_color=PANEL_ACTIVE_HOVER).pack(fill="x")
        section_label(pad, tr("lesson_planner.saved_lessons"), text_color=MUTED).pack(anchor="w", pady=(12, 6))
        if not lessons:
            empty_state(left, icon="▤", title=tr("lesson_planner.empty_title"),
                        hint=tr("lesson_planner.empty_hint")).pack(fill="x", padx=8)
        for index, item in enumerate(lessons):
            btn = primary(left, f"{item['date']}\n{item['title']}",
                          lambda i=index: load(i), height=54, anchor="w")
            btn.configure(fg_color=PANEL_ACTIVE if selected["index"] == index else PANEL,
                          hover_color=PANEL_HOVER,
                          border_width=1,
                          border_color=ACCENT if selected["index"] == index else BORDER,
                          text_color=TEXT)
            btn.pack(fill="x", padx=14, pady=3)

    _HINTS = {"goals": tr("lesson_planner.goals_hint"),
              "phases": tr("lesson_planner.phases_hint"),
              "notes": tr("lesson_planner.notes_hint")}

    def _field_text(field, key):
        """Textbox content with the placeholder hint treated as empty."""
        text = field.get("1.0", "end-1c").strip()
        return "" if text == _HINTS[key] else text

    def _form_item():
        return {"title": title.get().strip() or tr("lesson_planner.untitled"),
                "date": lesson_date.get().strip(),
                "goals": _field_text(goals, "goals"),
                "phases": _field_text(phases, "phases"),
                "notes": _field_text(notes, "notes")}

    def _fresh_disk():
        """Reload-before-write: never trust the in-memory list."""
        disk = read_json("lessons.json", [])
        return disk if isinstance(disk, list) else None

    def _write_or_warn(new_lessons):
        """Persist; on failure warn and report False — local state is
        left untouched so the user's edit is never silently dropped."""
        if not write_json("lessons.json", new_lessons):
            messagebox.showwarning(
                "MarwanaOS", tr("lesson_planner.write_failed"),
                parent=w.winfo_toplevel())
            return False
        return True

    def _on_conflict():
        """Controlled abort: the disk list moved under us. Resync the
        local list + sidebar, drop the stale selection so the next save
        appends safely instead of hitting the wrong lesson — the form
        content itself is preserved for the user."""
        disk = _fresh_disk()
        if disk is not None:
            lessons[:] = disk
        selected["index"] = None
        state["baseline"] = None
        # dirty is intentionally left untouched: the form still holds
        # the user's unsaved text, so close-flush can persist it as a
        # new lesson instead of losing it silently.
        render()
        messagebox.showwarning(
            "MarwanaOS", tr("lesson_planner.conflict_body"),
            parent=w.winfo_toplevel())

    def save():
        item = _form_item()
        index = selected["index"]
        baseline = state["baseline"]
        try:
            new_lessons, new_index = _reconcile_save(
                _fresh_disk(), index,
                _lesson_key(baseline) if baseline else None, item)
        except LessonConflict:
            _on_conflict()
            return
        if not _write_or_warn(new_lessons):
            return
        lessons[:] = new_lessons
        selected["index"] = new_index
        state["baseline"] = copy.deepcopy(item)
        state["dirty"] = False
        render()

    def remove():
        index = selected["index"]
        if index is None:
            return
        baseline = state["baseline"]
        try:
            new_lessons, _ = _reconcile_remove(
                _fresh_disk(), index,
                _lesson_key(baseline) if baseline else None)
        except LessonConflict:
            _on_conflict()
            return
        if not _write_or_warn(new_lessons):
            return
        lessons[:] = new_lessons
        clear()
        render()

    def duplicate():
        index = selected["index"]
        if index is None:
            return
        baseline = state["baseline"]
        try:
            new_lessons, new_index = _reconcile_duplicate(
                _fresh_disk(), index,
                _lesson_key(baseline) if baseline else None)
        except LessonConflict:
            _on_conflict()
            return
        if not _write_or_warn(new_lessons):
            return
        lessons[:] = new_lessons
        load(new_index)
        render()

    def export_txt():
        from tkinter import filedialog
        item = _form_item()
        path = filedialog.asksaveasfilename(
            parent=w.winfo_toplevel(), defaultextension=".txt",
            filetypes=[(tr("lesson_planner.text_filetype"), "*.txt")],
            initialfile=(item["title"] or tr("lesson_planner.export_basename")) + ".txt")
        if not path:
            return
        lines = [item["title"], f"{tr('lesson_planner.date_label')}: {item['date']}", "", tr("lesson_planner.goals_label").upper(), item["goals"], "",
                 tr("lesson_planner.phases_label").upper(), item["phases"], "", tr("lesson_planner.notes_label").upper(), item["notes"]]
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
        except OSError:
            pass

    actions = ctk.CTkFrame(main, fg_color="transparent")
    actions.pack(fill="x", pady=(4, 0))
    primary(actions, tr("lesson_planner.save"), save, kind="accent", height=36).pack(side="left", padx=(0, 8))
    primary(actions, tr("lesson_planner.duplicate"), duplicate, height=36).pack(side="left", padx=8)
    primary(actions, tr("lesson_planner.export"), export_txt, height=36).pack(side="left", padx=8)
    primary(actions, tr("lesson_planner.delete"), remove, kind="danger", height=36).pack(side="right")

    # Dirty tracking: user edits only (programmatic load/clear inserts
    # don't fire these events). KeyRelease covers typing; paste/cut
    # don't emit it, so they get explicit bindings like Notes.
    for field in (title, lesson_date, goals, phases, notes):
        field.bind("<KeyRelease>", _mark_dirty)
        for seq in ("<<Paste>>", "<<Cut>>"):
            field.bind(seq, _mark_dirty, add="+")

    def _flush():
        """Lifecycle hook (WP-U-5D): persist unsaved form edits on
        close — the pane may not silently drop form content. Manual
        Save semantics are unchanged; this only fires when dirty."""
        if state["dirty"]:
            save()

    def _reload_from_disk():
        """Rebuild-on-focus hook: refresh the lesson list when clean.

        Skipped while the form holds unsaved edits so typing is never
        clobbered; conflicts are handled by the reconcile guards on the
        next write action.
        """
        if state["dirty"]:
            return False
        fresh = _fresh_disk()
        if fresh is None or fresh == lessons:
            return False
        lessons[:] = fresh
        render()
        index = selected["index"]
        if index is not None and 0 <= index < len(lessons):
            load(index)
        elif index is not None:
            clear()
        return True

    if is_pane:
        # The Focus Pane host owns destruction; it calls _pane_flush
        # first, then destroys the container itself.
        w._pane_flush = _flush
    else:
        def _on_close():
            _flush()
            w.destroy()
        w.protocol("WM_DELETE_WINDOW", _on_close)
    w._surface_reload = _reload_from_disk

    render()
    if lesson_index is not None and 0 <= lesson_index < len(lessons):
        load(lesson_index)
    return w
