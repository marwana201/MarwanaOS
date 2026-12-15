"""Desktop 3.0 — widget surface: renders layout instances on the desktop.

Coordinates are area fractions; pixel geometry is resolved against the
usable desktop area (frame minus the 58px taskbar) on every render.
"""
from __future__ import annotations

import customtkinter as ctk
import time
from datetime import datetime

from core.config import load_config
from core.desktop_layout import (
    add_widget, configure_widget, default_layout, load_saved_layout,
    move_widget, persist_layout, remove_widget, rename_widget,
    reset_widget_config,
    resize_widget, set_widget_visible, starter_layout, validate_layout,
    widget_def,
)
from ui import a11y, glass
from ui.dialogs import open_dialog
from core.i18n import tr
from ui.design import (
    ACCENT, BG, BG_DEEPEST, BORDER, DANGER, MUTED, PANEL, PANEL_ACTIVE,
    PANEL_HOVER, TEXT,
    font, icon_badge, primary, section_label, style_scroll,
)

def _perf_light() -> bool:
    try:
        from core.perf_profile import profile
        return profile() == "light"
    except Exception:
        return False


def _taskbar_footprint() -> int:
    """Live taskbar footprint (bar height + floating margin).

    Reads the shared taskbar style authority so widget clamping always
    matches the real bar — density presets change it without restart.
    """
    try:
        from core.taskbar_style import footprint
        return footprint()
    except Exception:
        return 68  # balanced fallback: 58 + 10 margin


def _glass(color=PANEL, border=BORDER):
    return {"fg_color": color, "corner_radius": 14,
            "border_width": 1, "border_color": border}


class DesktopSurface:
    """Owns the widget layer between wallpaper and taskbar."""

    def __init__(self, desktop):
        self.desktop = desktop
        self.frame = desktop.frame
        self.instances = load_saved_layout()
        self.widgets: dict[str, "WidgetFrame"] = {}
        self.editing = False
        self._tick_count = 0

        self._resize_job = None
        # No covering container: a full-size CTkFrame cannot be truly
        # transparent over the wallpaper sibling (Tk only shows the
        # parent's bg), so it painted an opaque slab and hid the
        # wallpaper. Widget frames are placed directly on the desktop
        # frame instead — ``self.layer`` remains as a logical alias.
        self.layer = self.frame
        self.frame.bind("<Configure>", self._on_resize, add="+")
        self.render_all()
        self._schedule_tick()

    # ------------------------------------------------------------ geometry

    def _place_layer(self):
        # Legacy hook: the widget layer is now the desktop frame itself.
        return

    def _on_resize(self, _e=None):
        self._place_layer()
        if self.editing or self._resize_job:
            return
        # Debounce: Configure fires continuously during window drags;
        # rebuilding every widget per event would stutter the UI.
        self._resize_job = self.frame.after(150, self._debounced_render)

    def _debounced_render(self):
        self._resize_job = None
        try:
            if not self.frame.winfo_exists():
                return
        except Exception:
            return
        if not self.editing:
            self.render_all()

    def area_size(self):
        w = max(200, self.frame.winfo_width())
        h = max(200, self.frame.winfo_height() - _taskbar_footprint())
        return w, h

    def _ctk_scale(self):
        """CTk pixel-scaling factor (e.g. 1.25 at 125% DPI).

        CustomTkinter multiplies constructor ``width``/``height`` and
        ``place(x=, y=)`` arguments by its widget scaling, while
        ``winfo_*`` reports physical pixels. ``_px`` works in physical
        pixels, so WidgetFrame must divide by this factor before handing
        values to CTk — otherwise widgets render oversized and drift
        right (rightmost widgets clip off-screen on HiDPI displays).
        """
        try:
            s = self.frame._get_widget_scaling()
            return float(s) if s and s > 0 else 1.0
        except Exception:
            return 1.0

    def _px(self, inst):
        aw, ah = self.area_size()
        w = int(inst["w"] * aw)
        h = int(inst["h"] * ah)
        defn = widget_def(inst["wid"])
        if defn and defn.min_size:
            w = max(w, defn.min_size[0])
            h = max(h, defn.min_size[1])
        if defn and defn.max_size:
            w = min(w, defn.max_size[0])
            h = min(h, defn.max_size[1])
        x = max(0, min(aw - w, int(inst["x"] * aw)))
        y = max(0, min(ah - h, int(inst["y"] * ah)))
        return x, y, w, h

    # ------------------------------------------------------------ render

    def render_all(self):
        for w in list(self.widgets.values()):
            try:
                w.destroy()
            except Exception:
                pass
        self.widgets.clear()
        for inst in self.instances:
            if not inst.get("visible", True):
                continue
            try:
                self.widgets[inst["iid"]] = WidgetFrame(self, inst)
            except Exception as error:
                # One broken widget must not take down the whole surface.
                print(f"[MarwanaOS] Widget '{inst.get('wid')}' "
                      f"({inst.get('iid')}) failed: {error}")

    def refresh_widget(self, iid):
        inst = next((i for i in self.instances if i["iid"] == iid), None)
        old = self.widgets.pop(iid, None)
        if old:
            try:
                old.destroy()
            except Exception:
                pass
        if inst and inst.get("visible", True):
            self.widgets[iid] = WidgetFrame(self, inst)

    # ------------------------------------------------------------ mutation

    def _persist(self):
        persist_layout(self.instances)

    def add(self, widget_id) -> dict | None:
        inst = add_widget(self.instances, widget_id)
        if inst:
            self.render_all()
            self._persist()
        return inst

    def remove(self, iid) -> bool:
        ok = remove_widget(self.instances, iid)
        if ok:
            self.refresh_widget(iid)
            self._persist()
        return ok

    def move(self, iid, x, y):
        if move_widget(self.instances, iid, x, y):
            self._persist()

    def resize(self, iid, w, h):
        if resize_widget(self.instances, iid, w, h):
            self._persist()
            self.refresh_widget(iid)

    def configure(self, iid, **cfg):
        if configure_widget(self.instances, iid, **cfg):
            self.refresh_widget(iid)
            self._persist()

    def restore_default(self):
        # Explicit user action: load the curated starter set.
        # Fresh installs still start EMPTY via default_layout().
        self.instances = starter_layout()
        self.render_all()
        self._persist()

    def apply_preset(self, name: str) -> bool:
        """Replace the layout with a named preset (Personalization 2.0).

        Unknown names are rejected — presets go through the same
        make_instance/validate path as manual edits.
        """
        from core.desktop_layout import preset_layout
        layout = preset_layout(name)
        if layout is None:
            return False
        self.instances = layout
        self.render_all()
        self._persist()
        return True

    def set_visible(self, iid, visible: bool) -> bool:
        ok = set_widget_visible(self.instances, iid, visible)
        if ok:
            self.refresh_widget(iid)
            self._persist()
        return ok

    def rename(self, iid, label) -> bool:
        ok = rename_widget(self.instances, iid, label)
        if ok:
            self.refresh_widget(iid)
            self._persist()
        return ok

    def reset_config(self, iid) -> bool:
        ok = reset_widget_config(self.instances, iid)
        if ok:
            self.refresh_widget(iid)
            self._persist()
        return ok

    # ------------------------------------------------------------ update loop

    def _schedule_tick(self):
        try:
            # LIGHT profile halves the dispatch rate: per-widget intervals
            # are expressed in ticks, so a 2s base tick makes e.g. the
            # 5s-system widget update every ~10s — fewer wakeups, same UI.
            interval = 2000 if _perf_light() else 1000
            self.frame.after(interval, self._tick)
        except Exception:
            pass

    def _tick(self):
        self._tick_count += 1
        for wf in list(self.widgets.values()):
            try:
                wf.tick(self._tick_count)
            except Exception:
                pass
        self._schedule_tick()

    # ------------------------------------------------------------ edit mode

    def enter_edit(self):
        if self.editing:
            return
        self._edit_snapshot = [dict(i, cfg=dict(i["cfg"])) for i in self.instances]
        self.editing = True
        for wf in self.widgets.values():
            wf.set_edit(True)
        editor = getattr(self.desktop, "editor", None)
        if editor is not None:
            editor.show()

    def exit_edit(self, commit=True):
        if not self.editing:
            return
        if not commit and hasattr(self, "_edit_snapshot"):
            self.instances = validate_layout(
                {"version": 1, "widgets": self._edit_snapshot}) or default_layout()
            self._persist()
        self.editing = False
        for wf in list(self.widgets.values()):
            try:
                wf.set_edit(False)
            except Exception:
                pass
        editor = getattr(self.desktop, "editor", None)
        if editor is not None:
            editor.hide()


# ---------------------------------------------------------------------------
# Widget frame + content
# ---------------------------------------------------------------------------

class WidgetFrame:
    def __init__(self, surface: DesktopSurface, inst: dict):
        self.surface = surface
        self.inst = inst
        self.defn = widget_def(inst["wid"])
        self.iid = inst["iid"]
        x, y, w, h = surface._px(inst)
        # _px returns physical pixels; CTk scales ctor dims and place
        # coords by the widget scaling — divide back out (see _ctk_scale).
        scale = surface._ctk_scale()
        cw, ch = max(1, round(w / scale)), max(1, round(h / scale))
        # CTk requires dimensions at construction/configure time —
        # .place(width=, height=) raises on CustomTkinter widgets.
        self.frame = ctk.CTkFrame(
            surface.layer, width=cw, height=ch,
            fg_color=glass.GLASS_BASE, corner_radius=18,
            border_width=1, border_color=glass.GLASS_EDGE)
        # CTk frames propagate by default: a small packed child shrinks
        # the frame below its layout size, silently defeating the w/h
        # fractions (favorites/recents rendered ~85px tall). The layout
        # engine owns the size — content must fit inside it.
        self.frame.pack_propagate(False)
        self.frame.place(x=x / scale, y=y / scale)
        # 7.1 two-tone rim: packed 1px rows claim the top/bottom parcels
        # before content packs — deterministic render, corners inset.
        try:
            ctk.CTkFrame(self.frame, height=2, corner_radius=0,
                         fg_color=glass.GLASS_HIGHLIGHT).pack(
                fill="x", padx=12)
            ctk.CTkFrame(self.frame, height=2, corner_radius=0,
                         fg_color=glass.GLASS_RIM).pack(
                side="bottom", fill="x", padx=12)
        except Exception:
            pass
        self._content_refs = {}
        self._build()
        self._bind_context()
        if surface.editing:
            self.set_edit(True)

    def destroy(self):
        # Builders may register a flush/cleanup hook (e.g. Quick Notes
        # persists pending edits here so removing a widget never loses
        # content — the note itself lives on in the shared store).
        hook = getattr(self, "_on_destroy", None)
        if hook is not None:
            try:
                hook()
            except Exception:
                pass
        try:
            self.frame.destroy()
        except Exception:
            pass

    # -- content ---------------------------------------------------------

    def _build(self):
        wid = self.inst["wid"]
        builder = _BUILDERS.get(wid)
        if builder:
            try:
                builder(self)
            except Exception:
                ctk.CTkLabel(self.frame, text="Widget-fout", text_color=MUTED,
                             font=font("micro")).place(relx=0.5, rely=0.5, anchor="center")

    def _pad(self):
        pad = ctk.CTkFrame(self.frame, fg_color="transparent")
        pad.pack(fill="both", expand=True, padx=14, pady=12)
        self._pad_widget = pad
        return pad

    def tick(self, count):
        fn = _TICKS.get(self.inst["wid"])
        if fn and count % fn[1] == 0:
            fn[0](self, count)

    # -- edit chrome -----------------------------------------------------

    def set_edit(self, on: bool):
        try:
            self.frame.configure(border_color=ACCENT if on else BORDER)
        except Exception:
            pass
        self._set_children_state(not on)
        header = getattr(self, "_edit_header", None)
        if on and header is None:
            pad = getattr(self, "_pad_widget", None)
            if pad is not None:
                try:
                    pad.pack_forget()
                except Exception:
                    pass
            hdr = ctk.CTkFrame(self.frame, fg_color=PANEL_ACTIVE, corner_radius=0,
                               height=24)
            hdr.pack(side="top", fill="x")
            ctk.CTkLabel(hdr, text=f"⠿  {self.display_name()}",
                         font=font("micro", "bold"), text_color=ACCENT).pack(
                side="left", padx=8)
            if self.defn and self.defn.removable:
                _rm = ctk.CTkButton(hdr, text="✕", width=22, height=18, corner_radius=5,
                              fg_color="transparent", hover_color="#5A2A33",
                              text_color=MUTED, font=font("micro"),
                              command=lambda: self.surface.remove(self.iid))
                a11y.label_icon_button(_rm, tr("a11y.remove_widget"))
                _rm.pack(side="right", padx=4, pady=3)
            self._edit_header = hdr
            self._bind_drag(hdr)
            if self.defn and self.defn.resizable:
                self._add_resize_handle()
            if pad is not None:
                try:
                    pad.pack(fill="both", expand=True)
                except Exception:
                    pass
        elif not on and header is not None:
            try:
                header.destroy()
            except Exception:
                pass
            self._edit_header = None
            handle = getattr(self, "_resize_handle", None)
            if handle is not None:
                try:
                    handle.destroy()
                except Exception:
                    pass
                self._resize_handle = None

    def _set_children_state(self, enabled: bool):
        """Disable interactive children while edit mode is active."""
        def walk(widget):
            if isinstance(widget, (ctk.CTkButton, ctk.CTkEntry)):
                try:
                    widget.configure(state="normal" if enabled else "disabled")
                except Exception:
                    pass
            for child in widget.winfo_children():
                walk(child)
        try:
            walk(self.frame)
        except Exception:
            pass

    def _bind_drag(self, widget):
        widget.bind("<Button-1>", self._drag_start)
        widget.bind("<B1-Motion>", self._drag_move)
        widget.bind("<ButtonRelease-1>", self._drag_end)
        widget.bind("<Button-3>", self._widget_menu)

    def _drag_start(self, event):
        aw, ah = self.surface.area_size()
        self._drag = (event.x_root, event.y_root,
                      self.inst["x"] * aw, self.inst["y"] * ah, aw, ah)

    def _drag_move(self, event):
        if not hasattr(self, "_drag"):
            return
        x0, y0, ox, oy, aw, ah = self._drag
        dx, dy = event.x_root - x0, event.y_root - y0
        w = int(self.frame.winfo_width())
        h = int(self.frame.winfo_height())
        nx = max(0, min(aw - w, ox + dx))
        ny = max(0, min(ah - h, oy + dy))
        try:
            scale = self.surface._ctk_scale()
            self.frame.place(x=nx / scale, y=ny / scale)
        except Exception:
            pass

    def _drag_end(self, event):
        if not hasattr(self, "_drag"):
            return
        _, _, _, _, aw, ah = self._drag
        try:
            x = self.frame.winfo_x() / max(1, aw)
            y = self.frame.winfo_y() / max(1, ah)
            self.surface.move(self.iid, x, y)
        except Exception:
            pass
        del self._drag

    def _add_resize_handle(self):
        handle = ctk.CTkFrame(self.frame, width=16, height=16, corner_radius=4,
                              fg_color=ACCENT)
        handle.place(relx=1.0, rely=1.0, x=-2, y=-2, anchor="se")
        handle.bind("<B1-Motion>", self._resize_drag)
        handle.bind("<ButtonRelease-1>", self._resize_end)
        self._resize_handle = handle
        self._resize_start = None

    def _resize_drag(self, event):
        if self._resize_start is None:
            aw, ah = self.surface.area_size()
            self._resize_start = (event.x_root, event.y_root,
                                  self.inst["w"] * aw, self.inst["h"] * ah, aw, ah)
            return
        x0, y0, ow, oh, aw, ah = self._resize_start
        dx, dy = event.x_root - x0, event.y_root - y0
        defn = self.defn
        minw, minh = defn.min_size if defn and defn.min_size else (80, 60)
        maxw = defn.max_size[0] if defn and defn.max_size else aw
        maxh = defn.max_size[1] if defn and defn.max_size else ah
        nw = max(minw, min(maxw, ow + dx))
        nh = max(minh, min(maxh, oh + dy))
        try:
            scale = self.surface._ctk_scale()
            self.frame.configure(width=nw / scale, height=nh / scale)
        except Exception:
            pass
        self._resize_pending = (nw / aw, nh / ah)

    def _resize_end(self, _event):
        pending = getattr(self, "_resize_pending", None)
        self._resize_start = None
        self._resize_pending = None
        if pending:
            self.surface.resize(self.iid, pending[0], pending[1])

    def _bind_context(self):
        """Right-click anywhere on the widget (incl. descendants).

        Normal mode routes to the desktop context menu; edit mode shows
        the widget menu. Re-run after content rebuilds (agenda/notifications
        recreate children on their tick).
        """
        def walk(widget):
            try:
                widget.bind("<Button-3>", self._on_widget_rc)
            except Exception:
                pass
            for child in widget.winfo_children():
                walk(child)
        walk(self.frame)

    def _on_widget_rc(self, event):
        # Widgets get their own menu in both modes — right-click on a
        # desktop "icon" offers rename/remove directly (the generic
        # desktop menu stays reachable via empty wallpaper).
        self._widget_menu(event)

    def _widget_menu(self, event):
        from tkinter import Menu
        old = getattr(self, "_wctx", None)
        if old is not None:
            try:
                old.destroy()
            except Exception:
                pass
        menu = Menu(self.frame, tearoff=False)
        defn = self.defn
        # Rename — display label stored in cfg, falls back to defn.name.
        menu.add_command(
            label="Hernoemen…",
            command=lambda: self._rename())
        if defn and defn.configurable:
            if self.inst["wid"] == "clock":
                hour24 = self.inst["cfg"].get("hour24", True)
                menu.add_command(
                    label="Notatie: 12-uurs" if hour24 else "Notatie: 24-uurs",
                    command=lambda: self.surface.configure(self.iid, hour24=not hour24))
                show_date = self.inst["cfg"].get("show_date", True)
                menu.add_command(
                    label=tr("dw.hide_date") if show_date else tr("dw.show_date"),
                    command=lambda: self.surface.configure(self.iid, show_date=not show_date))
        if defn and defn.removable:
            menu.add_separator()
            menu.add_command(label=tr("dw.remove_widget"),
                             command=lambda: self.surface.remove(self.iid))
        menu.add_command(label="Info",
                         command=lambda: self._show_info())
        # Enable/disable keeps the instance + its settings but stops
        # rendering and ticking — no background work while hidden.
        menu.add_command(
            label="Verbergen" if self.inst.get("visible", True)
            else "Tonen",
            command=lambda: self.surface.set_visible(
                self.iid, not self.inst.get("visible", True)))
        if defn and defn.configurable:
            menu.add_command(label="Standaardinstellingen",
                             command=lambda: self.surface.reset_config(self.iid))
        menu.tk_popup(event.x_root, event.y_root)
        self._wctx = menu
        try:
            menu.bind("<Deactivate>", lambda _e: self._destroy_wctx(menu))
        except Exception:
            pass

    def display_name(self) -> str:
        return (self.inst.get("label")
                or (self.defn.name if self.defn else self.inst["wid"]))

    def _rename(self):
        from tkinter import simpledialog
        try:
            name = simpledialog.askstring(
                tr("dw.rename_widget"), tr("dw.name_label"),
                initialvalue=self.display_name(), parent=self.frame)
        except Exception:
            return
        if name is not None:
            self.surface.rename(self.iid, name.strip() or None)

    def _destroy_wctx(self, menu) -> None:
        try:
            menu.destroy()
        except Exception:
            pass
        if getattr(self, "_wctx", None) is menu:
            self._wctx = None

    def _show_info(self):
        defn = self.defn
        text = (f"{defn.name}\n{defn.description}\nCategorie: {defn.category}"
                if defn else self.inst["wid"])
        win = open_dialog(self.frame, title="Widget-info",
                          geometry="340x160", modal=False,
                          escape_closes=True, resizable=True)
        win.configure(fg_color=BG)
        ctk.CTkLabel(win, text=text, font=font("body"), text_color=TEXT,
                     justify="left", wraplength=300).pack(padx=20, pady=20)


# ---------------------------------------------------------------------------
# Content builders — all backed by real data sources
# ---------------------------------------------------------------------------

def _build_clock(wf: WidgetFrame):
    pad = wf._pad()
    # Blueprint 5.0: the clock is the focal widget — 44px time, quiet
    # 11px date beneath (spec: 44–56px time / 11–13px date).
    wf._clock_time = ctk.CTkLabel(pad, text="", font=font(44, "bold"),
                                  text_color=TEXT, anchor="center")
    wf._clock_time.pack(anchor="center")
    wf._clock_date = ctk.CTkLabel(pad, text="", font=font("small"),
                                  text_color=MUTED, anchor="center")
    wf._clock_date.pack(anchor="center", pady=(4, 0))
    _TICKS["clock"] = (_tick_clock, 1)
    _tick_clock(wf, 0)


def _tick_clock(wf, _count):
    now = datetime.now()
    fmt = "%H:%M" if wf.inst["cfg"].get("hour24", True) else "%I:%M %p"
    wf._clock_time.configure(text=now.strftime(fmt))
    show_date = wf.inst["cfg"].get("show_date", True)
    if show_date:
        wf._clock_date.pack(anchor="center", pady=(2, 0))
        wf._clock_date.configure(
            text=now.strftime("%A %d %B %Y").capitalize())
    else:
        wf._clock_date.pack_forget()


def _build_agenda(wf: WidgetFrame):
    pad = wf._pad()
    section_label(pad, "Vandaag", text_color=MUTED).pack(anchor="w", pady=(0, 6))
    box = ctk.CTkFrame(pad, fg_color="transparent")
    box.pack(fill="both", expand=True)
    wf._agenda_box = box
    _TICKS["agenda"] = (_tick_agenda, 60)
    _tick_agenda(wf, 0)
    try:
        primary(pad, tr("dw.open_agenda"),
                lambda: wf.surface.desktop._open_calendar_app(),
                height=28).pack(fill="x", pady=(6, 0))
    except Exception:
        pass


def _tick_agenda(wf, _count):
    """Mini-agenda: the next 3 upcoming events (today + tomorrow) with
    a quiet Δ-time hint ("over 15 min" / "nu" / "gestart")."""
    from core.data_store import read_json
    box = wf._agenda_box
    for child in box.winfo_children():
        child.destroy()
    try:
        events = read_json("calendar.json", []) or []
    except Exception:
        events = []
    now = datetime.now()
    today = now.date()
    # Flatten today+tomorrow into (sort_key, day_label, event) tuples.
    upcoming = []
    for offset, label in ((0, "Vandaag"), (1, "Morgen")):
        day = today.fromordinal(today.toordinal() + offset)
        key = day.isoformat()
        for e in events:
            if not isinstance(e, dict) or e.get("date") != key:
                continue
            tstr = str(e.get("time", "") or "")
            try:
                hh, mm = (int(p) for p in tstr.split(":")[:2])
            except Exception:
                hh = mm = -1
            delta = None
            if offset == 0 and hh >= 0:
                delta = (hh * 60 + mm) - (now.hour * 60 + now.minute)
            sort = (day.toordinal(), hh if hh >= 0 else 24 * 60)
            upcoming.append((sort, label, e, tstr, delta))
    upcoming.sort(key=lambda t: t[0])
    if not upcoming:
        ctk.CTkLabel(box, text=tr("dw.no_appointments"),
                     font=font("small"), text_color=MUTED).pack(
            anchor="w", pady=6)
        wf._bind_context()
        return
    last_label = None
    shown = 0
    for _sort, label, e, tstr, delta in upcoming:
        if shown >= 3:
            break
        if label != last_label:
            section_label(box, label, text_color=MUTED).pack(
                anchor="w", pady=(4 if shown else 0, 2))
            last_label = label
        title = str(e.get("title", "(")).strip() or "(naamloos)"
        # Δ-hint: only meaningful for today's events.
        if delta is not None and delta > 0:
            hint = (f"over {delta // 60}u{delta % 60:02d}m"
                    if delta >= 60 else f"over {delta} min")
            hint_color = ACCENT if delta > 15 else WARNING
        elif delta == 0:
            hint, hint_color = "nu", ACCENT
        elif delta is not None and delta > -60:
            hint, hint_color = "gestart", MUTED
        else:
            hint, hint_color = "", MUTED
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", pady=2)
        ctk.CTkLabel(row, text=tstr or "—", width=40,
                     font=font("small", mono=True),
                     text_color=MUTED, anchor="w").pack(side="left")
        ctk.CTkLabel(row, text=title, font=font("small"),
                     text_color=TEXT, anchor="w",
                     wraplength=200, justify="left").pack(
            side="left", fill="x", expand=True, padx=(4, 0))
        if hint:
            ctk.CTkLabel(row, text=hint, font=font("micro"),
                         text_color=hint_color, anchor="e").pack(
                side="right")
        shown += 1
    wf._bind_context()


def _app_buttons(wf: WidgetFrame, names, empty_text):
    registry = wf.surface.desktop.registry
    pad = wf._pad()
    apps = registry.by_names(names) if names else []
    if not apps:
        ctk.CTkLabel(pad, text=empty_text, font=font("small"),
                     text_color=MUTED, wraplength=240, justify="left").pack(
            anchor="w", pady=8)
        return
    row = ctk.CTkFrame(pad, fg_color="transparent")
    row.pack(fill="both", expand=True)
    for index, app_def in enumerate(apps[:12]):
        r, c = divmod(index, 2)
        btn = ctk.CTkButton(
            row, text=f"{app_def.icon or '◈'}  {app_def.name}", height=34,
            corner_radius=9, fg_color=PANEL_HOVER, hover_color=PANEL_ACTIVE,
            border_width=1, border_color=BORDER, text_color=TEXT,
            font=font("small"), anchor="w",
            command=lambda d=app_def: self_launch(wf, d),
        )
        btn.grid(row=r, column=c, sticky="ew", padx=3, pady=3)
    row.grid_columnconfigure((0, 1), weight=1)


def self_launch(wf: WidgetFrame, app_def):
    try:
        wf.surface.desktop.registry.launch(app_def)
    except Exception:
        pass


def _build_favorites(wf: WidgetFrame):
    names = load_config().get("favorites", [])
    _app_buttons(wf, names, tr("dw.no_favorites"))


def _build_recents(wf: WidgetFrame):
    names = load_config().get("recent_apps", [])
    _app_buttons(wf, names, tr("dw.no_recents"))


def _build_notifications(wf: WidgetFrame):
    pad = wf._pad()
    from core.notification_service import notification_service
    unread = notification_service.get_unread_count()
    head = ctk.CTkFrame(pad, fg_color="transparent")
    head.pack(fill="x", pady=(0, 6))
    ctk.CTkLabel(head, text=str(unread), font=font("display", "bold"),
                 text_color=ACCENT if unread else MUTED).pack(side="left")
    ctk.CTkLabel(head, text=" ongelezen", font=font("small"),
                 text_color=MUTED).pack(side="left", padx=(4, 0), pady=(8, 0))
    primary(pad, "Meldingscentrum", wf.surface.desktop.toggle_notification_center,
            height=30).pack(fill="x", pady=(4, 8))
    box = ctk.CTkFrame(pad, fg_color="transparent")
    box.pack(fill="both", expand=True)
    wf._notif_box = box
    _TICKS["notifications"] = (_tick_notifications, 30)
    _tick_notifications(wf, 0)


def _tick_notifications(wf, _count):
    from core.notification_service import notification_service
    box = getattr(wf, "_notif_box", None)
    if box is None:
        return
    for child in box.winfo_children():
        child.destroy()
    notes = notification_service.get_notifications()[:4]
    if not notes:
        ctk.CTkLabel(box, text=tr("dw.no_notifications"), font=font("small"),
                     text_color=MUTED).pack(anchor="w", pady=4)
        wf._bind_context()
        return
    for n in notes:
        title = getattr(n, "title", "") or "Melding"
        ctk.CTkLabel(box, text=title, font=font("small"), text_color=TEXT,
                     anchor="w", wraplength=240).pack(anchor="w", pady=2)
    wf._bind_context()


def _build_system(wf: WidgetFrame):
    pad = wf._pad()
    ctk.CTkLabel(pad, text="SYSTEEM", font=font("micro", "bold", mono=True),
                 text_color=MUTED).pack(anchor="w")
    wf._sys_cpu = ctk.CTkLabel(pad, text="CPU —", font=font("body", "bold"),
                               text_color=TEXT, anchor="w")
    wf._sys_cpu.pack(anchor="w", pady=(6, 0))
    wf._sys_mem = ctk.CTkLabel(pad, text="RAM —", font=font("body", "bold"),
                               text_color=TEXT, anchor="w")
    wf._sys_mem.pack(anchor="w", pady=(2, 0))
    wf._sys_up = ctk.CTkLabel(pad, text="Up —", font=font("small"),
                              text_color=MUTED, anchor="w")
    wf._sys_up.pack(anchor="w", pady=(2, 0))
    wf._sys_bar = ctk.CTkProgressBar(pad, height=6, corner_radius=3,
                                     progress_color=ACCENT)
    wf._sys_bar.pack(fill="x", pady=(8, 0))
    _TICKS["system"] = (_tick_system, 5)
    _tick_system(wf, 0)


def _tick_system(wf, _count):
    try:
        import psutil
        cpu = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory().percent
        wf._sys_cpu.configure(text=f"CPU {cpu:.0f}%")
        wf._sys_mem.configure(text=f"RAM {mem:.0f}%")
        wf._sys_bar.set(max(0.0, min(1.0, mem / 100.0)))
        up = int(time.time() - psutil.boot_time())
        wf._sys_up.configure(
            text=f"Up {up // 3600}u {(up % 3600) // 60}m")
    except Exception:
        pass


def _build_app_launch(wf: WidgetFrame):
    """Generic quick-access widget: one button launching a registered app.

    Backed entirely by the app registry — respects auth gates because
    launch goes through ``registry.launch`` like any other entry point.
    """
    app_name = str(wf.inst["cfg"].get("app", "")).strip()
    pad = wf._pad()
    registry = wf.surface.desktop.registry
    app_def = registry.by_name(app_name) if app_name else None
    if app_def is None:
        ctk.CTkLabel(pad, text=tr("dw.app_unavailable"), font=font("small"),
                     text_color=MUTED, wraplength=220,
                     justify="left").pack(anchor="w", pady=8)
        return
    primary(pad, f"{app_def.icon or '◈'}  {app_def.name}",
            lambda d=app_def: self_launch(wf, d), height=34,
            ).pack(fill="both", expand=True)
    ctk.CTkLabel(pad, text=app_def.description, font=font("micro"),
                 text_color=MUTED, wraplength=220, justify="left").pack(
        anchor="w", pady=(4, 0))


# ---------------------------------------------------------------------------
# Quick Notes — one dedicated note inside the shared notes.json store.
# Removing the widget never deletes the note: it stays visible in the
# Notes app. The widget is just a view/editor onto that record.
# ---------------------------------------------------------------------------

QN_NOTE_ID = "widget:quick_notes"
QN_TITLE = tr("dw.quick_note")


def _qn_load_body():
    from core.data_store import read_json
    try:
        notes = read_json("notes.json", []) or []
    except Exception:
        return "", None
    note = next((n for n in notes
                 if isinstance(n, dict) and n.get("id") == QN_NOTE_ID),
                None)
    return (note.get("body", "") if note else ""), notes


def _qn_flush(wf):
    """Persist pending edits into the shared notes store (debounced)."""
    if not getattr(wf, "_qn_dirty", False):
        return
    box = getattr(wf, "_qn_box", None)
    if box is None:
        return
    try:
        from core.data_store import read_json, write_json
        notes = read_json("notes.json", []) or []
        if not isinstance(notes, list):
            notes = []
        body = box.get("1.0", "end-1c")
        note = next((n for n in notes
                     if isinstance(n, dict) and n.get("id") == QN_NOTE_ID),
                    None)
        now = datetime.now().isoformat(timespec="minutes")
        if note is None:
            if not body.strip():
                wf._qn_dirty = False
                return
            note = {"id": QN_NOTE_ID, "title": QN_TITLE, "body": body,
                    "updated": now, "favorite": False}
            notes.append(note)
        else:
            if not body.strip() and not note.get("body", "").strip():
                wf._qn_dirty = False
                return
            note["body"] = body
            note["updated"] = now
        write_json("notes.json", notes)
        wf._qn_dirty = False
    except Exception:
        # Keep dirty so the next tick/destroy retries — never lose text.
        pass


def _build_quick_notes(wf: WidgetFrame):
    pad = wf._pad()
    body, _ = _qn_load_body()
    box = ctk.CTkTextbox(pad, font=font("small"), corner_radius=8,
                         border_width=1, border_color=BORDER,
                         fg_color=BG_DEEPEST, text_color=TEXT,
                         wrap="word")
    box.pack(fill="both", expand=True)
    if body:
        box.insert("1.0", body)
    box._textbox.edit_modified(False)

    wf._qn_box = box
    wf._qn_dirty = False
    wf._qn_job = None

    def _edit(*_):
        wf._qn_dirty = True
        job = getattr(wf, "_qn_job", None)
        if job is not None:
            try:
                wf.frame.after_cancel(job)
            except Exception:
                pass
        wf._qn_job = wf.frame.after(1500, lambda: _qn_flush(wf))

    box.bind("<KeyRelease>", _edit)
    box.bind("<<Paste>>", _edit, add="+")
    box.bind("<FocusOut>", lambda _e: _qn_flush(wf))
    wf._on_destroy = lambda: _qn_flush(wf)
    _TICKS["quick_notes"] = (_tick_quick_notes, 15)
    _bind_context_safe(wf)


def _tick_quick_notes(wf, _count):
    _qn_flush(wf)


def _bind_context_safe(wf):
    try:
        wf._bind_context()
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Classroom Timer — compact countdown. State is in-memory only: closing
# the widget simply discards it (the full Classroom Timer app keeps its
# own independent state and is unaffected). Ticks ride the shared
# surface loop — no extra after() chain per widget.
# ---------------------------------------------------------------------------

_TIMER_PRESETS = (5, 10, 15, 30)


def _build_classroom_timer(wf: WidgetFrame):
    pad = wf._pad()
    wf._timer = {"seconds": 300, "total": 300, "running": False,
                 "finished": False}

    wf._timer_label = ctk.CTkLabel(
        pad, text="05:00", font=font("heading", "bold", mono=True),
        text_color=ACCENT, anchor="w")
    wf._timer_label.pack(anchor="w")
    wf._timer_bar = ctk.CTkProgressBar(pad, height=6, corner_radius=3,
                                       progress_color=ACCENT)
    wf._timer_bar.pack(fill="x", pady=(4, 8))
    wf._timer_bar.set(1.0)

    row = ctk.CTkFrame(pad, fg_color="transparent")
    row.pack(fill="x")
    wf._timer_start = primary(
        row, "START", lambda: _timer_toggle(wf), height=30,
        font=font("small", "bold"))
    wf._timer_start.pack(side="left", fill="x", expand=True, padx=(0, 4))
    primary(row, "RESET", lambda: _timer_reset(wf, wf._timer["total"] // 60),
           height=30, fg_color=PANEL, hover_color=PANEL_HOVER,
           text_color=TEXT, font=font("small", "bold")
           ).pack(side="left", fill="x", expand=True, padx=(4, 0))

    presets = ctk.CTkFrame(pad, fg_color="transparent")
    presets.pack(fill="x", pady=(6, 0))
    for m in _TIMER_PRESETS:
        primary(presets, f"{m}m", lambda mm=m: _timer_reset(wf, mm),
               height=24, width=40, fg_color=PANEL_HOVER,
               hover_color=PANEL_ACTIVE, text_color=MUTED,
               font=font("micro", "bold")).pack(side="left", padx=(0, 4))
    _paint_timer(wf)
    _TICKS["classroom_timer"] = (_tick_classroom_timer, 1)


def _paint_timer(wf):
    t = wf._timer
    wf._timer_label.configure(
        text=f"{t['seconds'] // 60:02d}:{t['seconds'] % 60:02d}",
        text_color=DANGER if t["finished"] else ACCENT)
    wf._timer_bar.set(max(0.0, min(1.0, t["seconds"] / max(1, t["total"]))))


def _timer_toggle(wf):
    t = wf._timer
    if t["finished"]:
        _timer_reset(wf, t["total"] // 60)
        return
    t["running"] = not t["running"]
    wf._timer_start.configure(
        text="PAUZE" if t["running"] else "HERVAT")


def _timer_reset(wf, minutes):
    t = wf._timer
    t["seconds"] = max(1, int(minutes)) * 60
    t["total"] = t["seconds"]
    t["running"] = False
    t["finished"] = False
    wf._timer_start.configure(text="START")
    _paint_timer(wf)


def _tick_classroom_timer(wf, _count):
    t = wf._timer
    if not t["running"]:
        return
    t["seconds"] -= 1
    if t["seconds"] <= 0:
        t["seconds"] = 0
        t["running"] = False
        t["finished"] = True
        wf._timer_start.configure(text="START")
    _paint_timer(wf)


# ---------------------------------------------------------------------------
# Math Quick Reference — compact static reference card. Content mirrors
# the formulas used across the Math Toolbox/Studio teaching material;
# it is reference text only, never a second calculation engine.
# ---------------------------------------------------------------------------

_MATH_REF_LINES = (
    tr("dw.pct_hint"),
    "Breuken         a/b + c/d = (ad + bc) / bd",
    "Machten         aᵐ · aⁿ = aᵐ⁺ⁿ",
    "Wortels         √(a·b) = √a · √b",
    "Lineair         ax + b = 0  →  x = −b/a",
    "Vierkanten      (a + b)² = a² + 2ab + b²",
    "Verschil        a² − b² = (a + b)(a − b)",
    "Pythagoras      a² + b² = c²",
    "Cirkel          O = 2πr      A = πr²",
    "Driehoek        A = ½ · b · h",
    "Gemiddelde      x̄ = (x₁ + … + xₙ) / n",
    "Toets           ax² + bx + c = 0  →  x = (−b ± √D) / 2a",
)


def _build_math_quickref(wf: WidgetFrame):
    pad = wf._pad()
    section_label(pad, "Referentie", text_color=MUTED).pack(
        anchor="w", pady=(0, 4))
    box = ctk.CTkScrollableFrame(pad, fg_color="transparent", height=10)
    style_scroll(box)
    box.pack(fill="both", expand=True)
    wf._math_box = box
    _fill_math_ref(wf)


def _fill_math_ref(wf):
    box = wf._math_box
    for child in box.winfo_children():
        child.destroy()
    for line in _MATH_REF_LINES:
        ctk.CTkLabel(box, text=line, font=font("micro", mono=True),
                     text_color=TEXT, anchor="w",
                     wraplength=260, justify="left").pack(
            anchor="w", pady=1)


# ---------------------------------------------------------------------------
# Lesson Status — Classroom Home core widget. Read-only view of the public
# lesson-context facade plus buttons that call real existing contracts:
# lesson pause/resume through the LessonController singleton, desktop
# Presentation/Focus modes through core.presentation_mode, and "prepare"
# through the normal app-launch path (MARWANA CHAT hosts the lesson workflow).
# Updates are event-driven via subscribe_lifecycle — no polling.
# ---------------------------------------------------------------------------

_LS_STATUS = {
    "idle":      ("Geen les actief", MUTED),
    "preparing": (tr("dw.ls_preparing"), ACCENT),
    "active":    ("Les actief", ACCENT),
    "paused":    ("Les gepauzeerd", DANGER),
    "ending":    (tr("dw.ls_ending"), MUTED),
}
_LS_ENV = {
    "laptop":             "Laptop",
    "presentation":       "Presentatie",
    "interactive_board":  tr("dw.ls_board"),
}


def _ls_snapshot_safe():
    try:
        from core import lesson_context as lc
        return lc.snapshot()
    except Exception:
        return None


def _ls_controller_safe():
    try:
        from core.lesson_controller import get_controller
        return get_controller()
    except Exception:
        return None


def _ls_mode_safe():
    try:
        from core.presentation_mode import get_controller
        return get_controller()
    except Exception:
        return None


def _ls_key(snap):
    if snap is None:
        return "unavailable"
    if snap.is_idle:
        return "idle"
    if snap.mode == "preparing":
        return "preparing"
    if snap.mode == "paused":
        return "paused"
    if snap.mode == "ending":
        return "ending"
    return "active"


def _ls_refresh(wf):
    body = getattr(wf, "_ls_body", None)
    if body is None:
        return
    for child in body.winfo_children():
        child.destroy()
    snap = _ls_snapshot_safe()
    key = _ls_key(snap)
    label, color = _LS_STATUS.get(key, (tr("dw.unavailable"), MUTED))
    ctk.CTkLabel(body, text=label, font=font("body", "bold"),
                 text_color=color, anchor="w").pack(anchor="w")
    env = getattr(snap, "environment", None) if snap else None
    env_label = _LS_ENV.get(env or "")
    if env_label and key not in ("idle", "unavailable"):
        ctk.CTkLabel(body, text=f"Omgeving: {env_label}",
                     font=font("micro"), text_color=MUTED,
                     anchor="w").pack(anchor="w", pady=(1, 0))

    row = ctk.CTkFrame(body, fg_color="transparent")
    row.pack(fill="x", pady=(6, 0))

    def _note(msg):
        getattr(wf, "_ls_note", None) and getattr(wf, "_ls_note").configure(
            text=msg)

    def _btn(text, cmd, primary_=False):
        return primary(row, text, cmd, height=26,
                        fg_color=ACCENT if primary_ else PANEL,
                        hover_color=PANEL_ACTIVE if not primary_ else None,
                        text_color=TEXT if not primary_ else BG_DEEPEST,
                        font=font("micro", "bold"))

    ctl = _ls_controller_safe()
    pm = _ls_mode_safe()

    if key == "idle":
        registry = wf.surface.desktop.registry
        app_def = registry.by_name("MarwanAI") if registry else None
        if app_def is not None:
            _btn("Les voorbereiden",
                 lambda d=app_def: self_launch(wf, d), primary_=True
                 ).pack(side="left", fill="x", expand=True, padx=(0, 3))
        else:
            ctk.CTkLabel(body, text=tr("dw.ls_via_chat"),
                         font=font("micro"), text_color=MUTED,
                         anchor="w").pack(anchor="w", pady=(4, 0))
    elif key == "active" and ctl is not None:
        _btn("Pauzeren", lambda: _ls_pause(wf, ctl)
             ).pack(side="left", fill="x", expand=True, padx=(0, 3))
    elif key == "paused" and ctl is not None:
        _btn("Hervatten", lambda: _ls_resume(wf, ctl), primary_=True
             ).pack(side="left", fill="x", expand=True, padx=(0, 3))

    if key in ("active", "paused") and pm is not None:
        mode_name = pm.mode.value if hasattr(pm.mode, "value") else str(pm.mode)
        if mode_name in ("normal", ""):
            _btn("Presentatie", lambda: _ls_enter(wf, pm, "presentation")
                 ).pack(side="left", fill="x", expand=True, padx=(3, 0))
            _btn("Focus", lambda: _ls_enter(wf, pm, "focus")
                 ).pack(side="left", fill="x", expand=True, padx=(3, 0))
        else:
            _btn("Desktop", lambda: _ls_exit(wf, pm), primary_=True
                 ).pack(side="left", fill="x", expand=True, padx=(3, 0))

    wf._ls_note = ctk.CTkLabel(body, text="", font=font("micro"),
                               text_color=DANGER, anchor="w")
    wf._ls_note.pack(anchor="w", pady=(2, 0))


def _ls_fail(wf, msg):
    note = getattr(wf, "_ls_note", None)
    if note is not None:
        note.configure(text=msg)


def _ls_pause(wf, ctl):
    try:
        res = ctl.pause_lesson()
        if not getattr(res, "success", True):
            _ls_fail(wf, tr("dw.ls_pause_noperm"))
    except Exception:
        _ls_fail(wf, tr("dw.ls_pause_fail"))


def _ls_resume(wf, ctl):
    try:
        res = ctl.resume_lesson()
        if not getattr(res, "success", True):
            _ls_fail(wf, tr("dw.ls_resume_noperm"))
    except Exception:
        _ls_fail(wf, tr("dw.ls_resume_fail"))


def _ls_enter(wf, pm, mode):
    try:
        res = pm.enter(mode)
        if not getattr(res, "ok", False):
            _ls_fail(wf, f"{mode.capitalize()} niet mogelijk")
    except Exception:
        _ls_fail(wf, f"{mode.capitalize()} mislukt")


def _ls_exit(wf, pm):
    try:
        pm.exit()
    except Exception:
        _ls_fail(wf, "Terug naar desktop mislukt")


def _build_lesson_status(wf: WidgetFrame):
    pad = wf._pad()
    body = ctk.CTkFrame(pad, fg_color="transparent")
    body.pack(fill="both", expand=True)
    wf._ls_body = body

    def _on_event(_ev):
        try:
            wf.frame.after_idle(lambda: _ls_refresh(wf))
        except Exception:
            pass

    try:
        from core import lesson_context as lc
        wf._ls_sub = lc.subscribe_lifecycle(_on_event)
    except Exception:
        wf._ls_sub = None

    wf._on_destroy = lambda: _ls_unsub(wf)
    _ls_refresh(wf)


def _ls_unsub(wf):
    sub = getattr(wf, "_ls_sub", None)
    if sub is None:
        return
    try:
        from core import lesson_context as lc
        lc.unsubscribe(sub)
    except Exception:
        pass
    wf._ls_sub = None


_BUILDERS = {
    "clock": _build_clock,
    "agenda": _build_agenda,
    "favorites": _build_favorites,
    "recents": _build_recents,
    "notifications": _build_notifications,
    "system": _build_system,
    "quick_notes": _build_quick_notes,
    "classroom_timer": _build_classroom_timer,
    "lesson_status": _build_lesson_status,
    "math_quickref": _build_math_quickref,
    "ai_access": _build_app_launch,
    "notes_access": _build_app_launch,
    "timer_access": _build_app_launch,
    "math_access": _build_app_launch,
}
_TICKS: dict[str, tuple] = {}
