import os
import subprocess
from datetime import datetime
from pathlib import Path

import customtkinter as ctk

from core.i18n import tr
from core.window_manager import register_window
from ui.design import (BG as NAVY,
    BG_ALT,
    BG_DEEPEST,
    BORDER,
    MUTED,
    PANEL,
    PANEL_HOVER,
    TEXT,
    font,
    section_label,
    style_entry,
    style_scroll)


def _existing(candidates):
    seen = set()
    for candidate in candidates:
        path = Path(candidate).expanduser()
        try:
            resolved = path.resolve()
        except OSError:
            resolved = path.absolute()
        key = str(resolved).casefold()
        if key not in seen and path.exists():
            seen.add(key)
            yield resolved


def _quick_locations():
    home = Path.home()
    locations = [("Home", home)]
    candidates = {
        "Documents": [
            home / "Documents",
            home / "OneDrive" / "Documents",
            home / "OneDrive - HvA" / "Documents",
            home / "OneDrive" / "Documenten",
            home / "OneDrive - HvA" / "Documenten",
        ],
        "Desktop": [
            home / "Desktop",
            home / "OneDrive" / "Desktop",
            home / "OneDrive - HvA" / "Desktop",
            home / "OneDrive" / "Bureaublad",
            home / "OneDrive - HvA" / "Bureaublad",
        ],
        "Downloads": [
            home / "Downloads",
            home / "OneDrive" / "Downloads",
            home / "OneDrive - HvA" / "Downloads",
        ],
        "Pictures": [home / "Pictures"],
        "Music": [home / "Music"],
        "Videos": [home / "Videos"],
    }
    for label, paths in candidates.items():
        found = next(_existing(paths), None)
        if found is not None:
            locations.append((label, found))
    drives = []
    for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        drive = Path(f"{letter}:\\")
        if drive.exists():
            drives.append((f"{letter}:\\", drive))
    return locations, drives


def _format_size(size):
    if size < 1024:
        return f"{size} B"
    if size < 1024 ** 2:
        return f"{size / 1024:.1f} KB"
    if size < 1024 ** 3:
        return f"{size / 1024 ** 2:.1f} MB"
    return f"{size / 1024 ** 3:.2f} GB"


def open_in_explorer(path):
    """Use the native Windows handler; this is more capable than a file clone."""
    try:
        if os.name == "nt":
            os.startfile(path)  # noqa: S606 - intended native shell integration
        else:
            subprocess.Popen(["xdg-open", path])
        return True
    except OSError:
        return False


def open_files(app):
    window = ctk.CTkToplevel(app)
    window.title("MarwanaOS // " + tr("fm.title"))
    window.geometry("980x640")
    window.minsize(760, 480)
    window.configure(fg_color=NAVY)
    register_window(window, "FILE MANAGER")

    home = Path.home()
    state = {
        "path": home,
        "history": [home],
        "index": 0,
        "selected": None,
    }

    toolbar = ctk.CTkFrame(window, fg_color=BG_ALT, height=56, corner_radius=0)
    toolbar.pack(fill="x")
    ctk.CTkFrame(toolbar, height=1, fg_color=BORDER, corner_radius=0).pack(fill="x", side="bottom")

    def nav_button(text, command, width=64):
        return ctk.CTkButton(toolbar, text=text, width=width, height=34, corner_radius=9,
                             fg_color=PANEL, hover_color=PANEL_HOVER, border_width=1,
                             border_color=BORDER, text_color=TEXT, font=font("small", "bold"),
                             command=command)

    nav_button("◀", lambda: go(-1), 48).pack(side="left", padx=(14, 4), pady=10)
    nav_button("▶", lambda: go(1), 48).pack(side="left", padx=4)
    nav_button("↑", lambda: go_up(), 48).pack(side="left", padx=4)
    nav_button("⟳", lambda: render_list(), 48).pack(side="left", padx=4)

    path_entry = ctk.CTkEntry(toolbar, height=36, fg_color=BG_DEEPEST, border_color=BORDER,
                              text_color=TEXT, font=font("small", mono=True), corner_radius=9)
    style_entry(path_entry, height=36, font=font("small", mono=True))
    path_entry.pack(side="left", fill="x", expand=True, padx=10)

    def open_path_entry(_event=None):
        value = path_entry.get().strip()
        if value:
            navigate(value)
        return "break"

    path_entry.bind("<Return>", open_path_entry)
    nav_button("OPEN", open_path_entry, 64).pack(side="left", padx=(0, 4))
    nav_button("VERKENNER", lambda: open_in_explorer(str(state["path"])), 110).pack(side="left", padx=4)

    body = ctk.CTkFrame(window, fg_color="transparent")
    body.pack(fill="both", expand=True, padx=14, pady=12)

    # Scrollable side: veel schijven/locaties overstijgen de vensterhoogte.
    side = ctk.CTkScrollableFrame(body, width=190, fg_color=BG_ALT,
                                  corner_radius=12,
                                  border_width=1, border_color=BORDER)
    side.pack(side="left", fill="y", padx=(0, 10))
    style_scroll(side)
    section_label(side, "Locaties").pack(anchor="w", padx=14, pady=(14, 6))

    locations, drives = _quick_locations()
    for label, path in locations:
        ctk.CTkButton(side, text=label, anchor="w", height=32, corner_radius=8,
                      fg_color="transparent", hover_color=PANEL_HOVER, text_color=TEXT,
                      font=font("small"),
                      command=lambda p=path: navigate(p)).pack(fill="x", padx=8, pady=1)
    section_label(side, "Schijven").pack(anchor="w", padx=14, pady=(14, 6))
    for label, path in drives:
        ctk.CTkButton(side, text=label, anchor="w", height=32, corner_radius=8,
                      fg_color="transparent", hover_color=PANEL_HOVER, text_color=TEXT,
                      font=font("small", mono=True),
                      command=lambda p=path: navigate(p)).pack(fill="x", padx=8, pady=1)

    main = ctk.CTkFrame(body, fg_color=BG_DEEPEST, corner_radius=12,
                        border_width=1, border_color=BORDER)
    main.pack(side="left", fill="both", expand=True)

    content = ctk.CTkFrame(main, fg_color="transparent")
    content.pack(fill="both", expand=True)

    filter_bar = ctk.CTkFrame(content, fg_color="transparent")
    filter_bar.pack(fill="x", padx=14, pady=(12, 4))
    filter_entry = ctk.CTkEntry(filter_bar, placeholder_text=tr("fm.filter_hint"), height=34)
    style_entry(filter_entry, font=font("small"))
    filter_entry.pack(fill="x")
    from core import text_limits
    text_limits.guard_paste(path_entry, "search")
    text_limits.guard_paste(filter_entry, "search")
    filter_entry.bind("<KeyRelease>", lambda _e: render_list())

    list_row = ctk.CTkFrame(content, fg_color="transparent")
    list_row.pack(fill="both", expand=True)

    scroll = ctk.CTkScrollableFrame(list_row, fg_color="transparent")
    style_scroll(scroll)
    scroll.pack(side="left", fill="both", expand=True, padx=(10, 4), pady=(4, 10))

    preview = ctk.CTkFrame(list_row, width=250, fg_color=BG_DEEPEST, corner_radius=10,
                           border_width=1, border_color=BORDER)
    preview.pack(side="right", fill="y", padx=(0, 10), pady=(4, 10))
    preview.pack_propagate(False)
    preview_inner = ctk.CTkScrollableFrame(preview, fg_color="transparent")
    style_scroll(preview_inner)
    preview_inner.pack(fill="both", expand=True, padx=10, pady=10)

    status = ctk.CTkLabel(window, text="", anchor="w", text_color=MUTED, font=font("small", mono=True))
    status.pack(fill="x", padx=18, pady=(0, 10))

    def set_status(text):
        status.configure(text=text)

    def current_entries():
        try:
            entries = []
            with os.scandir(state["path"]) as iterator:
                for entry in iterator:
                    try:
                        is_dir = entry.is_dir(follow_symlinks=False)
                    except OSError:
                        is_dir = False
                    entries.append((entry.name, entry.path, is_dir))
        except OSError as error:
            set_status(f"{tr('fm.read_fail', path=state['path'], error=error)}")
            return []
        entries.sort(key=lambda item: (not item[2], item[0].casefold()))
        query = filter_entry.get().strip().casefold()
        if query:
            entries = [item for item in entries if query in item[0].casefold()]
        return entries

    def render_list():
        state["selected"] = None
        for child in scroll.winfo_children():
            child.destroy()
        entries = current_entries()
        if not entries:
            ctk.CTkLabel(scroll, text=tr("fm.empty"), text_color=MUTED).pack(pady=30)
        # Cap rendered rows: thousands of CTkButtons would freeze the UI.
        MAX_ROWS = 400
        shown = entries[:MAX_ROWS]
        for name, path, is_dir in shown:
            try:
                size = "" if is_dir else f"  •  {_format_size(os.path.getsize(path))}"
            except OSError:
                size = ""
            button = ctk.CTkButton(
                scroll,
                text=f"{'📁' if is_dir else '📄'}  {name}{size}",
                anchor="w",
                height=36,
                corner_radius=8,
                fg_color=PANEL,
                hover_color=PANEL_HOVER,
                border_width=1,
                border_color=BORDER,
                text_color=TEXT,
                font=font("small"),
                command=lambda item=(name, path, is_dir): select(item),
            )
            button.pack(fill="x", pady=2)
            button.bind("<Double-Button-1>", lambda _e, item=(name, path, is_dir): activate(item))
        if len(entries) > MAX_ROWS:
            ctk.CTkLabel(scroll, text=tr("fm.more_items", count=len(entries)-MAX_ROWS),
                         text_color=MUTED, font=font("small")).pack(pady=8)
        set_status(f"{state['path']}  •  {tr('fm.item_count', count=len(entries))}")
        path_entry.delete(0, "end")
        path_entry.insert(0, str(state["path"]))

    TEXT_EXTENSIONS = {".txt", ".md", ".py", ".json", ".csv", ".log", ".ini", ".cfg", ".xml", ".html", ".css", ".js", ".mwb"}
    IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}

    def clear_preview():
        for child in preview_inner.winfo_children():
            child.destroy()

    def render_preview(item):
        clear_preview()
        _name, path, is_dir = item
        target = Path(path)
        ctk.CTkLabel(preview_inner, text=("📁 " if is_dir else "📄 ") + target.name,
                     font=font("body", "bold"), text_color=TEXT, anchor="w",
                     wraplength=220, justify="left").pack(anchor="w", pady=(0, 6))
        try:
            stat = target.stat()
            meta = f"{_format_size(stat.st_size)}\nGewijzigd: {datetime.fromtimestamp(stat.st_mtime).strftime('%d-%m-%Y %H:%M')}"
        except OSError:
            stat = None
            meta = ""
        ctk.CTkLabel(preview_inner, text=meta, font=font("small", mono=True), text_color=MUTED,
                     anchor="w", justify="left").pack(anchor="w", pady=(0, 8))
        if is_dir:
            ctk.CTkLabel(preview_inner, text="Dubbelklik om te openen.", text_color=MUTED).pack(anchor="w")
            return
        suffix = target.suffix.lower()
        if suffix in IMAGE_EXTENSIONS and stat is not None:
            try:
                from PIL import Image
                img = Image.open(target)
                img.thumbnail((230, 220))
                photo = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
                ctk.CTkLabel(preview_inner, image=photo, text="").pack(anchor="center", pady=6)
                return
            except Exception:
                pass
        if (suffix in TEXT_EXTENSIONS or suffix == "") and stat is not None:
            try:
                if stat.st_size > 300_000:
                    ctk.CTkLabel(preview_inner, text=tr("fm.too_large"), text_color=MUTED).pack(anchor="w")
                    return
                content = target.read_text(encoding="utf-8", errors="replace")
                lines = content.splitlines()[:60]
                preview_text = "\n".join(lines)
                if len(content.splitlines()) > 60:
                    preview_text += "\n…"
                box = ctk.CTkTextbox(preview_inner, height=300, font=font("small", mono=True),
                                     fg_color=BG_DEEPEST, text_color=TEXT, wrap="none")
                box.pack(fill="both", expand=True)
                box.insert("1.0", preview_text)
                box.configure(state="disabled")
                return
            except (OSError, UnicodeDecodeError):
                pass
        ctk.CTkLabel(preview_inner, text=tr("fm.no_preview"),
                     text_color=MUTED, justify="left").pack(anchor="w")

    def select(item):
        state["selected"] = item
        name, path, is_dir = item
        set_status(f"{tr('fm.selected', path=path)}")
        render_preview(item)

    def activate(item=None):
        if item is None:
            item = state["selected"]
        if item is None:
            return
        _name, path, is_dir = item
        if is_dir:
            navigate(path)
        else:
            if open_in_explorer(path):
                set_status(f"{tr('fm.opened', path=path)}")
            else:
                set_status(f"{tr('fm.open_fail', path=path)}")

    def navigate(path, push=True):
        target = Path(path).expanduser()
        try:
            target = target.resolve()
        except OSError:
            target = target.absolute()
        if not target.exists():
            set_status(f"{tr('fm.not_found', path=target)}")
            return
        if not target.is_dir():
            set_status(f"{tr('fm.not_dir', path=target)}")
            return
        if push:
            state["history"] = state["history"][: state["index"] + 1]
            state["history"].append(target)
            state["index"] = len(state["history"]) - 1
        else:
            state["history"][state["index"]] = target
        state["path"] = target
        render_list()

    def go(delta):
        new_index = state["index"] + delta
        if 0 <= new_index < len(state["history"]):
            state["index"] = new_index
            state["path"] = state["history"][state["index"]]
            render_list()

    def go_up():
        parent = state["path"].parent
        if parent != state["path"]:
            navigate(parent)

    navigate(state["path"], push=False)

    # Tutorial targets (Phase 8) — registration only, no behavior change.
    try:
        from ui.tutorials.widget_targets import tag as _ttag
        _ttag(toolbar, "file_manager.toolbar", app_id="File Manager",
              role="toolbar")
        _ttag(path_entry, "file_manager.path", app_id="File Manager",
              role="path-entry")
        _ttag(side, "file_manager.sidebar", app_id="File Manager",
              role="sidebar")
        _ttag(scroll, "file_manager.file_list", app_id="File Manager",
              role="file-list")
        _ttag(preview, "file_manager.preview", app_id="File Manager",
              role="preview")
        _ttag(status, "file_manager.status", app_id="File Manager",
              role="status-bar")
    except Exception:
        pass
    return window
