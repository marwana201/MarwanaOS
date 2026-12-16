import copy
import os
import sys
import platform
import threading
import time
from pathlib import Path
import customtkinter as ctk
from tkinter import filedialog, messagebox
from PIL import Image

from core.window_manager import (clamp_geometry_to_work_area,
                                 register_window)
from core.version import get_version
from core.config import DEFAULT_CONFIG, CONFIG_FILE, last_config_error, load_config, save_config
from core.data_store import copy_wallpaper
from core.ai_runtime import AIRuntimeManager
from core.i18n import tr
from ui.design import ACCENT, BG, BG_DEEPEST, BORDER, DANGER, DANGER_HOVER, DANGER_HOVER_STRONG, DANGER_SOFT, FAINT, FAINT_TEXT, font, MUTED, PANEL, PANEL_ACTIVE, PANEL_ACTIVE_HOVER, PANEL_HOVER, primary, style_entry, style_scroll, SUCCESS, TEXT


def open_settings(app, page=None):
    """Open the central Settings window.

    ``page`` optionally selects a category key up-front (deep links via
    ``core.app_navigation`` pass ``kind="page"`` + ``target_id=<key>``).
    Unknown keys degrade to the Home page — never an error.
    """

    def T(key, **values):
        return tr("settings." + key, **values)

    window = ctk.CTkToplevel(app)

    window.title(
        "MarwanaOS // " + T("window_title")
    )

    window.geometry(
        "940x660"
    )

    window.configure(
        fg_color=BG
    )

    register_window(
        window,
        "SETTINGS"
    )

    # ========================================================
    # SHARED HELPERS
    # ========================================================

    def save_section(section_name, values):
        config = load_config()
        config[section_name] = values
        save_config(config)

    def switch_row(parent, text, variable, command):
        ctk.CTkSwitch(
            parent,
            text=text,
            variable=variable,
            command=command
        ).pack(
            anchor="w",
            padx=20,
            pady=3
        )

    def sublabel(parent, text):
        ctk.CTkLabel(
            parent,
            text=text,
            font=font("small", "bold"),
            text_color=MUTED
        ).pack(anchor="w", padx=20, pady=(10, 2))

    def segmented(parent, options, variable, command, **kwargs):
        """Segmented button whose labels are translated; `variable` keeps the raw config value."""
        labels = {value: label for value, label in options}
        display = ctk.StringVar(value=labels.get(variable.get(), variable.get()))

        def on_pick(label):
            for value, option_label in options:
                if option_label == label:
                    variable.set(value)
                    if command:
                        command(value)
                    return

        return ctk.CTkSegmentedButton(
            parent, values=[label for _, label in options],
            variable=display, command=on_pick, **kwargs
        )

    active_capture = {"fn": None}  # ensures only one shortcut capture is live

    def shortcut_editor(parent, label, current_getter, apply_fn, default_key, validate_fn=None):
        """One shortcut row: current value + change/reset buttons with capture."""
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(4, 6))

        value_label = ctk.CTkLabel(
            row, text=current_getter(),
            font=("Consolas", 14), text_color=SUCCESS
        )
        value_label.pack(side="left")

        ctk.CTkLabel(
            row, text=label, font=("Segoe UI", 12), text_color=MUTED
        ).pack(side="left", padx=(12, 0))

        state = {"changing": False}

        def finish_capture(cancelled=False):
            state["changing"] = False
            if active_capture["fn"] is finish_capture:
                active_capture["fn"] = None
            window.unbind("<Key>")
            window.unbind("<Escape>")
            if cancelled:
                value_label.configure(text=current_getter(), text_color=SUCCESS)

        def capture(event):
            if event.keysym in (
                "Alt_L", "Alt_R", "Control_L", "Control_R",
                "Shift_L", "Shift_R"
            ):
                return
            if event.keysym == "Escape":
                finish_capture(cancelled=True)
                return

            modifiers = []
            if event.state & 0x0004:
                modifiers.append("Control")
            if event.state & 0x0001:
                modifiers.append("Shift")
            if event.state & 0x0008:
                modifiers.append("Alt")

            key = event.keysym
            shortcut = "<" + ("-".join(modifiers) + "-" if modifiers else "") + key + ">"

            if validate_fn is not None:
                problem = validate_fn(shortcut)
                if problem:
                    value_label.configure(text=problem, text_color=DANGER)
                    return

            apply_fn(shortcut)
            finish_capture()
            value_label.configure(text=current_getter(), text_color=SUCCESS)

        def start_capture():
            if state["changing"]:
                return
            if active_capture["fn"]:
                active_capture["fn"](cancelled=True)
            state["changing"] = True
            active_capture["fn"] = finish_capture
            value_label.configure(
                text=T("press_combo"), text_color=MUTED
            )
            window.focus_force()
            window.bind("<Key>", capture)
            window.bind("<Escape>", lambda _e: finish_capture(cancelled=True))

        def reset_default():
            apply_fn(DEFAULT_CONFIG[default_key])
            value_label.configure(text=current_getter(), text_color=SUCCESS)

        btns = ctk.CTkFrame(row, fg_color="transparent")
        btns.pack(side="right")
        ctk.CTkButton(
            btns, text=T("change_shortcut"), width=140, height=32,
            fg_color=PANEL, hover_color=PANEL_HOVER,
            command=start_capture
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            btns, text=T("reset_default"), width=110, height=32,
            fg_color=PANEL_ACTIVE, hover_color=PANEL_ACTIVE_HOVER,
            command=reset_default
        ).pack(side="left")

    def validate_main_shortcut(shortcut):
        try:
            app.hotkey_manager.parse_shortcut(shortcut)
        except ValueError:
            return T("invalid_shortcut", shortcut=shortcut)
        if shortcut != app.hotkey_manager.get_shortcut() and not app.hotkey_manager.is_shortcut_available(shortcut):
            return T("unavailable_shortcut", shortcut=shortcut)
        return None

    def apply_main_shortcut(shortcut):
        app.hotkey_manager.set_shortcut(shortcut)

    def apply_palette_shortcut(shortcut):
        config = load_config()
        config["palette_hotkey"] = shortcut
        save_config(config)
        if hasattr(app, "rebind_palette_hotkey"):
            app.rebind_palette_hotkey()


    # ========================================================
    # LAYOUT: NAV + CONTENT
    # ========================================================

    root = ctk.CTkFrame(window, fg_color="transparent")
    root.pack(fill="both", expand=True, padx=10, pady=10)

    nav = ctk.CTkFrame(root, width=210, fg_color=BG_DEEPEST, corner_radius=14,
                      border_width=1, border_color=BORDER)
    nav.pack(side="left", fill="y")
    nav.pack_propagate(False)

    # Tutorial targets (Phase 7) — registration only, no behavior change.
    try:
        from ui.tutorials.widget_targets import tag as _ttag
        _ttag(nav, "settings.navigation", app_id="Settings",
              role="settings-nav")
        _ttag(window, "settings.window", app_id="Settings",
              role="settings-window")
    except Exception:
        pass

    search_var = ctk.StringVar()
    search_box = ctk.CTkEntry(
        nav,
        textvariable=search_var,
        placeholder_text=T("search_placeholder"),
        width=180,
        height=36
    )
    style_entry(search_box, font=font("small"))
    search_box.pack(anchor="w", padx=12, pady=(14, 6))
    try:
        from ui.tutorials.widget_targets import tag as _ttag2
        _ttag2(search_box, "settings.search", app_id="Settings",
               role="settings-search")
    except Exception:
        pass
    from core import text_limits
    text_limits.guard_paste(search_box, "search")

    nav_buttons = {}
    current_page = {"key": None}

    # De categorie-lijst is langer dan het venster (17 knoppen × ~39px
    # + zoekbalk > 660px) — zonder scrollbare zone vielen de onderste
    # categorieën (o.a. Gevaar/ Tutorials) buiten beeld. De zoekbalk
    # blijft vast bovenaan; alleen de knoppen scrollen.
    nav_scroll = ctk.CTkScrollableFrame(nav, fg_color="transparent")
    style_scroll(nav_scroll)
    nav_scroll.pack(fill="both", expand=True, padx=4, pady=(0, 10))

    content_area = ctk.CTkFrame(root, fg_color="transparent")
    content_area.pack(side="left", fill="both", expand=True, padx=(10, 0))

    scroll = ctk.CTkScrollableFrame(content_area, fg_color="transparent")
    style_scroll(scroll)
    scroll.pack(fill="both", expand=True)

    pages = {}

    def select_page(key):
        if current_page["key"] == key:
            return
        current_page["key"] = key
        _ensure_page(key)  # noqa: F821 — defined below, before first call
        for page_key, frame in pages.items():
            if page_key == key:
                frame.pack(fill="both", expand=True, padx=10, pady=(4, 16))
            else:
                frame.pack_forget()
        for nav_key, button in nav_buttons.items():
            if nav_key == key:
                button.configure(fg_color=PANEL_ACTIVE, text_color="#FFFFFF")
            else:
                button.configure(fg_color="transparent", text_color=MUTED)
        try:
            scroll._parent_canvas.yview_moveto(0)
        except Exception:
            pass


    # ========================================================
    # CATEGORY BUILDERS
    # ========================================================

    def build_home(p):
        ctk.CTkLabel(
            p, text=T("home_title"), font=font("title", "bold"), text_color=TEXT
        ).pack(anchor="w", padx=20, pady=(8, 4))
        ctk.CTkLabel(
            p, text=T("home_desc"), font=font("body"),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 12))

        info = ctk.CTkFrame(p, fg_color=PANEL, corner_radius=12)
        info.pack(fill="x", padx=20, pady=4)
        ctk.CTkLabel(
            info,
            text=(
                f"MarwanaOS v{get_version()}\n"
                f"Python: {sys.version.split()[0]}\n"
                f"Platform: {platform.platform()}"
            ),
            justify="left", font=("Consolas", 12), text_color=MUTED
        ).pack(anchor="w", padx=20, pady=14)

        config_error = last_config_error()
        if config_error:
            ctk.CTkLabel(
                info,
                text=f"{T('config_warning')}\n{T('error')}: {config_error}",
                justify="left", font=("Consolas", 12), text_color=DANGER
            ).pack(anchor="w", padx=20, pady=(0, 14))

        # ---- Quick stats card ----
        stats = ctk.CTkFrame(p, fg_color=PANEL, corner_radius=12)
        stats.pack(fill="x", padx=20, pady=4)
        try:
            from core.notification_service import notification_service
            unread = notification_service.get_unread_count()
        except Exception:
            unread = "—"
        try:
            cfg_now = load_config()
            fav_count = len(cfg_now.get("favorites", []))
            recent_count = len(cfg_now.get("recent_apps", []))
        except Exception:
            fav_count = recent_count = "—"
        try:
            from core.config import APP_DATA_DIR
            backups = sorted((APP_DATA_DIR / "backups").glob("*.mbak"),
                             key=lambda f: f.stat().st_mtime, reverse=True)
            last_backup = backups[0].stat().st_mtime if backups else None
            import datetime as _dt
            last_backup_txt = (_dt.datetime.fromtimestamp(last_backup).strftime("%Y-%m-%d %H:%M")
                               if last_backup else T("never"))
        except Exception:
            last_backup_txt = "—"
        _open_feedback(p)

        ctk.CTkLabel(
            stats,
            text=(
                f"{T('stat_unread')}: {unread}\n"
                f"{T('stat_favorites')}: {fav_count}   {T('stat_recent')}: {recent_count}\n"
                f"{T('stat_last_backup')}: {last_backup_txt}"
            ),
            justify="left", font=("Consolas", 12), text_color=MUTED
        ).pack(anchor="w", padx=20, pady=14)

    def _open_feedback(p):
        import webbrowser
        card = ctk.CTkFrame(p, fg_color=PANEL, corner_radius=12)
        card.pack(fill="x", padx=20, pady=4)
        ctk.CTkLabel(card, text=T("feedback_title"),
                     font=font("body", "bold"), text_color=TEXT,
                     anchor="w").pack(anchor="w", padx=20, pady=(14, 2))
        ctk.CTkLabel(card, text=T("feedback_desc"),
                     font=font("small"), text_color=MUTED,
                     justify="left", wraplength=560, anchor="w").pack(anchor="w", padx=20)
        ctk.CTkLabel(card, text=T("feedback_invite"),
                     font=font("small"), text_color=MUTED,
                     justify="left", wraplength=560, anchor="w").pack(anchor="w", padx=20, pady=(4, 8))
        cats = [T("fb_cat_" + k) for k in
                ("general", "tips", "feature", "bug", "technical",
                 "complaint", "question", "collab")]
        cat_var = ctk.StringVar(value=cats[0])
        ctk.CTkOptionMenu(card, values=cats, variable=cat_var,
                          font=font("small"), height=32,
                          fg_color=BG_DEEPEST, button_color=PANEL_ACTIVE,
                          button_hover_color=PANEL_ACTIVE_HOVER,
                          text_color=TEXT,
                          dropdown_fg_color=PANEL,
                          dropdown_text_color=TEXT,
                          dropdown_hover_color=PANEL_HOVER,
                          command=lambda *_: None).pack(anchor="w", padx=20, pady=4)
        email = "MarwanaOS@outlook.com"
        subjects = {
            cats[0]: "[MarwanaOS] Feedback", cats[1]: "[MarwanaOS] Tip / idea",
            cats[2]: "[MarwanaOS] Feature suggestion", cats[3]: "[MarwanaOS] Bug report",
            cats[4]: "[MarwanaOS] Technical problem", cats[5]: "[MarwanaOS] Complaint / criticism",
            cats[6]: "[MarwanaOS] Question / support", cats[7]: "[MarwanaOS] Collaboration proposal",
        }
        def open_draft():
            import urllib.parse
            subject = subjects.get(cat_var.get(), "[MarwanaOS] Feedback")
            body = T("fb_body_template")
            url = ("mailto:" + email + "?subject=" +
                   urllib.parse.quote(subject) + "&body=" +
                   urllib.parse.quote(body))
            try:
                webbrowser.open(url)
            except Exception:
                p.clipboard_clear(); p.clipboard_append(email)
        def copy_addr():
            try:
                p.clipboard_clear(); p.clipboard_append(email)
            except Exception:
                pass
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(4, 14))
        ctk.CTkButton(row, text=T("fb_open_email"), height=34,
                      corner_radius=10, fg_color=PANEL_ACTIVE,
                      hover_color=PANEL_ACTIVE_HOVER, text_color=TEXT,
                      font=font("small", "bold"),
                      command=open_draft).pack(side="left", padx=(0, 8))
        ctk.CTkButton(row, text=T("fb_copy"), height=34,
                      corner_radius=10, fg_color=PANEL,
                      hover_color=PANEL_HOVER, border_width=1,
                      border_color=BORDER, text_color=TEXT,
                      font=font("small"),
                      command=copy_addr).pack(side="left")
        ctk.CTkLabel(row, text=email, font=font("micro", mono=True),
                     text_color=FAINT).pack(side="left", padx=12)
        ctk.CTkLabel(card, text=T("fb_privacy_note"),
                     font=font("micro"), text_color=FAINT,
                     justify="left", wraplength=560, anchor="w").pack(anchor="w", padx=20, pady=(0, 12))

    def build_appearance(p):
        sublabel(p, T("language"))
        language = ctk.StringVar(value=load_config().get("language", "nl"))
        lang_notice = ctk.CTkLabel(p, text="", text_color="#8FA9BB", font=("Segoe UI", 12))

        def save_language(value):
            from core.i18n import normalize_language, reload_translations
            validated = normalize_language(value)
            config = load_config()
            config["language"] = validated
            save_config(config)
            reload_translations()
            lang_notice.configure(text=T("language_restart_notice", language=validated))

        segmented(
            p,
            [("nl", T("lang_nl")), ("en", T("lang_en"))],
            language, save_language
        ).pack(anchor="w", padx=20, pady=(0, 4))
        lang_notice.pack(anchor="w", padx=20, pady=(0, 8))

        sublabel(p, T("theme"))
        theme_var = ctk.StringVar(value=load_config().get("appearance", "dark"))

        def save_theme(_v=None):
            cfg = load_config()
            cfg["appearance"] = theme_var.get()
            save_config(cfg)
            # Live toepassen: CTk-standaardkleuren + theme-tokenlaag
            # lezen appearance direct; custom surfaces herbouwen bij de
            # eerstvolgende render — een herstart is niet vereist.
            try:
                ctk.set_appearance_mode(theme_var.get())
            except Exception:
                pass
            data_status_hint = T("theme_applied", theme=theme_var.get())
            lang_notice.configure(text=data_status_hint)

        segmented(
            p,
            [("dark", T("theme_dark")), ("light", T("theme_light"))],
            theme_var, save_theme
        ).pack(anchor="w", padx=20, pady=(0, 8))

        personalization = load_config().get("personalization", {})
        _wm = personalization.get("wallpaper_mode", "fill")
        wallpaper_mode = ctk.StringVar(
            value=_wm if _wm in ("fill", "fit", "stretch", "center")
            else "fill")

        # Previewkaart — toont de élke mode (vul/pas/uitrek/center)
        # correct uitgebeelde achtergrond, niet alleen de bronafbeelding.
        preview_card = ctk.CTkFrame(p, fg_color=PANEL, corner_radius=12)
        preview_card.pack(fill="x", padx=20, pady=(4, 6))
        preview_label = ctk.CTkLabel(preview_card, text="")
        preview_label.pack(padx=10, pady=10)

        wallpaper_status = ctk.CTkLabel(p, text="", text_color=MUTED)
        wallpaper_status.pack(anchor="w", padx=20, pady=2)
        wallpaper_notice = ctk.CTkLabel(p, text="", text_color=MUTED)
        wallpaper_notice.pack(anchor="w", padx=20, pady=2)

        def _wallpaper_source_path():
            chosen = load_config().get(
                "personalization", {}).get("wallpaper_path")
            if chosen:
                candidate = Path(chosen)
                if candidate.exists():
                    return candidate
            from core.config import WALLPAPER_PATH
            return WALLPAPER_PATH if WALLPAPER_PATH.exists() else None

        def _refresh_wallpaper_status():
            try:
                chosen = load_config().get(
                    "personalization", {}).get("wallpaper_path")
                if chosen:
                    wallpaper_status.configure(
                        text=f"{T('wallpaper_custom')} — {Path(chosen).name}",
                        text_color=TEXT)
                else:
                    wallpaper_status.configure(
                        text=T("wallpaper_default"), text_color=MUTED)
            except Exception:
                pass

        def _update_wallpaper_preview():
            try:
                src_path = _wallpaper_source_path()
                if src_path is None:
                    preview_label.configure(image=None, text="—")
                    return
                from ui.desktop import scale_wallpaper
                with Image.open(src_path) as probe:
                    src = probe.copy()
                scaling = preview_label._get_widget_scaling() or 1.0
                if scaling <= 0:
                    scaling = 1.0
                # CTkImage.size is logische px (wordt met de widget-schaal
                # vermenigvuldigd) — de PIL-bron moet fysiek zijn.
                phys_w = max(2, int(560 * scaling))
                phys_h = max(2, int(150 * scaling))
                img = scale_wallpaper(
                    src, phys_w, phys_h, wallpaper_mode.get())
                photo = ctk.CTkImage(
                    light_image=img, dark_image=img, size=(560, 150))
                preview_label.configure(image=photo, text="")
                preview_label.image = photo  # referentie vasthouden
            except Exception:
                try:
                    preview_label.configure(image=None)
                except Exception:
                    pass

        def _drop_old_wallpaper(previous: str, keep: str) -> None:
            """Verwijder de vorige custom-wallpaper uit de data-dir.

            ``copy_wallpaper`` maakt per "Kies achtergrond" een nieuw
            uuid-bestand — zonder opruiming groeide de map oneindig.
            Alleen bestanden ín de wallpapers-data-dir worden aangeraakt;
            een pad daarbuiten (handmatig gekopieerd) blijft staan.
            """
            try:
                if not previous:
                    return
                from core.data_store import data_dir
                prev = Path(previous)
                keep_path = Path(keep)
                if (previous and prev.exists()
                        and prev.resolve() != keep_path.resolve()
                        and prev.parent.resolve() == data_dir("wallpapers").resolve()):
                    prev.unlink(missing_ok=True)
            except Exception:
                pass

        def apply_wallpaper(path=None):
            config = load_config()
            personal = config.setdefault("personalization", {})
            if path:
                # Volledige decode i.p.v. verify(): verify() checkt alleen
                # headers én lekt de file-handle — een HALF-afbeelding
                # kon zo door de controle glippen en later crashen.
                try:
                    with Image.open(path) as probe:
                        probe.load()
                except Exception:
                    wallpaper_notice.configure(
                        text=T("wallpaper_broken"), text_color=DANGER)
                    return
                previous = personal.get("wallpaper_path") or ""
                try:
                    new_path = str(copy_wallpaper(path))
                except Exception:
                    wallpaper_notice.configure(
                        text=T("wallpaper_broken"), text_color=DANGER)
                    return
                personal["wallpaper_path"] = new_path
                _drop_old_wallpaper(previous, new_path)
                wallpaper_notice.configure(
                    text=T("wallpaper_applied"), text_color=SUCCESS)
            mode = wallpaper_mode.get()
            personal["wallpaper_mode"] = (
                mode if mode in ("fill", "fit", "stretch", "center")
                else "fill")
            save_config(config)
            _refresh_wallpaper_status()
            _update_wallpaper_preview()
            if getattr(app, "desktop", None):
                app.desktop.reload_wallpaper()

        def choose_wallpaper():
            path = filedialog.askopenfilename(
                parent=window,
                title=T("choose_background"),
                filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.webp "
                                     "*.gif *.tif *.tiff *.ico")]
            )
            if path:
                apply_wallpaper(path)

        def restore_wallpaper():
            config = load_config()
            personal = config.setdefault("personalization", {})
            previous = personal.get("wallpaper_path") or ""
            personal["wallpaper_path"] = ""
            mode = wallpaper_mode.get()
            personal["wallpaper_mode"] = (
                mode if mode in ("fill", "fit", "stretch", "center")
                else "fill")
            save_config(config)
            _drop_old_wallpaper(previous, "")
            wallpaper_notice.configure(
                text=T("wallpaper_restored"), text_color=MUTED)
            _refresh_wallpaper_status()
            _update_wallpaper_preview()
            if getattr(app, "desktop", None):
                app.desktop.reload_wallpaper()

        wallpaper_actions = ctk.CTkFrame(p, fg_color="transparent")
        wallpaper_actions.pack(anchor="w", padx=20, pady=4)
        ctk.CTkButton(
            wallpaper_actions, text=T("choose_background"), width=180, command=choose_wallpaper
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            wallpaper_actions, text=T("restore_default"), width=150,
            fg_color=PANEL_ACTIVE, command=restore_wallpaper
        ).pack(side="left")
        segmented(
            p,
            [(v, T("wallpaper_" + v)) for v in ("fill", "fit", "stretch", "center")],
            wallpaper_mode, lambda _value: apply_wallpaper()
        ).pack(anchor="w", padx=20, pady=(2, 6))
        _refresh_wallpaper_status()
        _update_wallpaper_preview()
        # Pages builden lazy VOORDAT ze gemapt zijn — de eerste preview
        # kan met scaling=1.0 rendered zijn. Na mapping opnieuw schalen
        # voor sharpness op >100%-DPI-laptops.
        try:
            window.after(400, _update_wallpaper_preview)
        except Exception:
            pass

        # Ambient Light 2.0 — separate overlay layer; live-applied via
        # desktop.apply_ambient() without rebuilding the wallpaper.
        from ui import ambient_light as _al
        sublabel(p, T("ambient_light"))
        _al_cfg = _al.settings()
        ambient_enabled = ctk.BooleanVar(value=_al_cfg["enabled"])
        ambient_style = ctk.StringVar(value=_al_cfg["style"])
        ambient_intensity = ctk.DoubleVar(
            value=round(_al_cfg["intensity"] * 100))

        def _save_ambient_light():
            config = load_config()
            pers = config.setdefault("personalization", {})
            try:
                inten = float(ambient_intensity.get()) / 100.0
            except (TypeError, ValueError):
                inten = _al.DEFAULT_INTENSITY
            pers["ambient_light"] = {
                "enabled": bool(ambient_enabled.get()),
                "style": ambient_style.get()
                if ambient_style.get() in _al.STYLES else _al.DEFAULT_STYLE,
                "intensity": max(0.0, min(1.0, inten)),
            }
            save_config(config)
            desktop = getattr(app, "desktop", None)
            if desktop is not None and hasattr(desktop, "apply_ambient"):
                desktop.apply_ambient()

        def save_ambient(*_args):
            _save_ambient_light()

        switch_row(p, T("ambient_enabled"), ambient_enabled, save_ambient)
        segmented(
            p,
            [("horizon", T("ambient_style_horizon")),
             ("architectural", T("ambient_style_architectural")),
             ("diffused", T("ambient_style_diffused"))],
            ambient_style, save_ambient
        ).pack(anchor="w", padx=20, pady=(4, 6))

        intensity_pct = ctk.StringVar(
            value=f"{int(round(ambient_intensity.get()))}%")

        def _upd_pct(*_a):
            try:
                intensity_pct.set(
                    f"{int(round(float(ambient_intensity.get())))}%")
            except (TypeError, ValueError):
                pass

        ambient_intensity.trace_add("write", _upd_pct)
        intensity_row = ctk.CTkFrame(p, fg_color="transparent")
        intensity_row.pack(anchor="w", padx=20, pady=(4, 2), fill="x")
        ctk.CTkLabel(
            intensity_row, text=T("ambient_intensity"),
            font=font("small"), text_color=MUTED
        ).pack(side="left")
        ctk.CTkLabel(
            intensity_row, textvariable=intensity_pct,
            font=font("small", "bold"), text_color=TEXT
        ).pack(side="right")
        slider = ctk.CTkSlider(
            p, from_=0, to=100, variable=ambient_intensity,
            command=lambda _v: None)
        slider.pack(anchor="w", padx=20, pady=(0, 6), fill="x")
        slider.bind("<ButtonRelease-1>", lambda _e: save_ambient())

        # Taskbar 8.2 — acrylic tint presets; same ``taskbar.acrylic_tint``
        # key the taskbar context menu writes. Live-applied on the desktop.
        sublabel(p, T("taskbar_transparency"))
        from core.taskbar_style import (
            ACRYLIC_TINT_PRESETS, ACRYLIC_TINT_DEFAULT,
            acrylic_tint_name as _tint_name)
        tint_var = ctk.StringVar(value=_tint_name())

        def save_tint(value):
            if value not in ACRYLIC_TINT_PRESETS:
                return
            config = load_config()
            config.setdefault("taskbar", {})["acrylic_tint"] = value
            save_config(config)
            desktop = getattr(app, "desktop", None)
            if desktop is not None and hasattr(desktop, "set_taskbar_tint"):
                desktop.set_taskbar_tint(value)

        segmented(
            p,
            [(k, T("taskbar_tint_" + k))
             for k in ("subtle", "standard", "bright")],
            tint_var, save_tint
        ).pack(anchor="w", padx=20, pady=(4, 6))

        # Taskbar 8.3 — glass effect (acrylic vs frosted blur).
        sublabel(p, T("taskbar_glass_effect"))
        from core.taskbar_style import glass_effect as _effect_name
        effect_var = ctk.StringVar(value=_effect_name())

        def save_effect(value):
            if value not in ("acrylic", "frosted"):
                return
            config = load_config()
            config.setdefault("taskbar", {})["glass_effect"] = value
            save_config(config)
            desktop = getattr(app, "desktop", None)
            if desktop is not None and hasattr(desktop, "set_taskbar_effect"):
                desktop.set_taskbar_effect(value)

        segmented(
            p,
            [("acrylic", T("taskbar_effect_acrylic")),
             ("frosted", T("taskbar_effect_frosted"))],
            effect_var, save_effect
        ).pack(anchor="w", padx=20, pady=(4, 6))

        sublabel(p, T("motion"))
        motion = load_config().get("motion", {})
        animations_enabled = ctk.BooleanVar(value=motion.get("enabled", True))
        speed = ctk.StringVar(value=motion.get("speed", "normal"))

        def save_motion(*_args):
            # VLOEIENDHEID F-01: motion.enabled is the single authority.
            # Clearing the legacy boot.reduced_motion flag on write
            # converges old configs onto the canonical preference so an
            # enabled toggle cannot be silently overridden at merge time.
            config = load_config()
            config["motion"] = {
                "enabled": animations_enabled.get(),
                "speed": speed.get()
            }
            config.setdefault("boot", {})["reduced_motion"] = False
            save_config(config)

        switch_row(p, T("animations_enabled"), animations_enabled, save_motion)
        segmented(
            p,
            [(v, T("speed_" + v)) for v in ("fast", "normal", "calm", "minimal")],
            speed, save_motion
        ).pack(anchor="w", padx=20, pady=(4, 6))

        sublabel(p, T("boot"))
        boot = load_config().get("boot", {})
        boot_enabled = ctk.BooleanVar(value=boot.get("enabled", True))
        def save_boot_options():
            # Preserve the legacy boot.reduced_motion value verbatim:
            # dropping it here would silently re-enable motion for users
            # who relied on the old flag (VLOEIENDHEID F-01 migration).
            config = load_config()
            config["boot"] = {
                "enabled": boot_enabled.get(),
                "reduced_motion": config.get("boot", {}).get(
                    "reduced_motion", False)
            }
            save_config(config)

        switch_row(p, T("boot_enabled"), boot_enabled, save_boot_options)

        sublabel(p, T("accessibility"))
        text_scale = ctk.StringVar(
            value=str(load_config().get("accessibility", {}).get("text_scale", 1.0))
        )

        def save_text_scale(value):
            config = load_config()
            config.setdefault("accessibility", {})["text_scale"] = float(value)
            save_config(config)
            ctk.set_widget_scaling(float(value))

        ctk.CTkLabel(
            p, text=T("interface_scale"), font=("Segoe UI", 12), text_color=MUTED
        ).pack(anchor="w", padx=20, pady=(2, 4))
        segmented(
            p,
            [("1.0", "100%"), ("1.15", "115%"), ("1.3", "130%")],
            text_scale, save_text_scale
        ).pack(anchor="w", padx=20, pady=(0, 10))

        sublabel(p, T("accent_color"))
        accent_status = ctk.CTkLabel(
            p, text=T("accent_restart_note"), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560
        )
        accent_status.pack(anchor="w", padx=20, pady=(0, 6))

        ACCENT_PRESETS = [
            ACCENT, "#4A90E2", SUCCESS,
            "#7C3AED", "#FF9800", "#EC407A",
        ]
        swatch_row = ctk.CTkFrame(p, fg_color="transparent")
        swatch_row.pack(anchor="w", padx=20, pady=(0, 6))

        def pick_accent(color):
            config = load_config()
            config.setdefault("personalization", {})["accent_color"] = color
            save_config(config)
            accent_status.configure(text=T("accent_saved", color=color))
            # Live partial propagation: the wallpaper ambient glow reads
            # accent_color() fresh on every composite, so re-baking the
            # wallpaper applies the new accent immediately. Widget/panel
            # chrome uses import-time ACCENT constants and still needs a
            # restart (per accent_restart_note).
            try:
                if getattr(app, "desktop", None):
                    app.desktop.reload_wallpaper()
            except Exception:
                pass

        for color in ACCENT_PRESETS:
            ctk.CTkButton(
                swatch_row, text="", width=36, height=36,
                fg_color=color, hover_color=color,
                border_width=1, border_color="#333333",
                command=lambda c=color: pick_accent(c)
            ).pack(side="left", padx=(0, 6))

    def build_ai(p):
        ai_options = load_config().get("ai", {})
        runtime_auto = ctk.BooleanVar(value=ai_options.get("auto_start_runtime", True))
        ollama_path = ctk.StringVar(value=ai_options.get("ollama_path", ""))
        ai_context = ctk.StringVar(value=str(ai_options.get("context_size", 2048)))
        ai_keep_alive = ctk.StringVar(value=ai_options.get("keep_alive", "5m"))
        ai_mode = ctk.StringVar(value=ai_options.get("last_mode", "Balanced+ Mode"))
        ai_preload = ctk.BooleanVar(value=ai_options.get("preload_model", False))
        ai_token_budget = ctk.StringVar(value=str(ai_options.get("history_token_budget", 1600)))
        live_progress = ctk.BooleanVar(value=ai_options.get("live_progress", True))

        def save_ai_options(*_args):
            config = load_config()
            ai = config.setdefault("ai", {})
            ai["auto_start_runtime"] = runtime_auto.get()
            ai["ollama_path"] = ollama_path.get().strip()
            try:
                ai["context_size"] = int(ai_context.get())
            except ValueError:
                ai["context_size"] = 2048
            ai["keep_alive"] = ai_keep_alive.get()
            ai["preload_model"] = ai_preload.get()
            ai["live_progress"] = live_progress.get()
            try:
                ai["history_token_budget"] = max(200, int(ai_token_budget.get()))
            except (TypeError, ValueError):
                ai["history_token_budget"] = 1600
            save_config(config)

        def save_ai_mode(mode):
            config = load_config()
            config.setdefault("ai", {})["last_mode"] = mode
            save_config(config)

        switch_row(p, T("ai_auto_start"), runtime_auto, save_ai_options)

        ollama_entry = ctk.CTkEntry(
            p, textvariable=ollama_path,
            placeholder_text=T("ollama_path_placeholder"), width=430
        )
        ollama_entry.pack(anchor="w", padx=20, pady=(3, 4))
        text_limits.guard_paste(ollama_entry, "search")
        ctk.CTkButton(
            p, text=T("save_ai_path"), width=150, command=save_ai_options
        ).pack(anchor="w", padx=20, pady=(0, 4))

        ai_row = ctk.CTkFrame(p, fg_color="transparent")
        ai_row.pack(anchor="w", padx=20, pady=(2, 4))
        ctk.CTkLabel(ai_row, text=T("context_size"), font=("Segoe UI", 12), text_color=MUTED).pack(side="left", padx=(0, 8))
        ctk.CTkOptionMenu(
            ai_row, values=["1024", "2048", "4096", "8192"],
            variable=ai_context, command=lambda _v: save_ai_options(), width=110
        ).pack(side="left", padx=(0, 16))
        ctk.CTkLabel(ai_row, text=T("keep_alive"), font=("Segoe UI", 12), text_color=MUTED).pack(side="left", padx=(0, 8))
        ctk.CTkOptionMenu(
            ai_row, values=["1m", "5m", "15m", "30m"],
            variable=ai_keep_alive, command=lambda _v: save_ai_options(), width=110
        ).pack(side="left")

        ai_row2 = ctk.CTkFrame(p, fg_color="transparent")
        ai_row2.pack(anchor="w", padx=20, pady=(2, 4))
        ctk.CTkLabel(ai_row2, text=T("history_budget"), font=("Segoe UI", 12), text_color=MUTED).pack(side="left", padx=(0, 8))
        ctk.CTkOptionMenu(
            ai_row2, values=["512", "900", "1400", "2000", "3000"],
            variable=ai_token_budget, command=lambda _v: save_ai_options(), width=100
        ).pack(side="left", padx=(0, 16))
        switch_row(p, T("preload_model"), ai_preload, save_ai_options)
        switch_row(p, T("live_progress"), live_progress, save_ai_options)

        ctk.CTkLabel(
            p, text=T("default_model_mode"), font=("Segoe UI", 12), text_color=MUTED
        ).pack(anchor="w", padx=20, pady=(4, 2))
        ctk.CTkOptionMenu(
            p, values=["Potato Mode", "Balanced Mode", "Balanced+ Mode", "Ultra Mode"],
            variable=ai_mode, command=save_ai_mode, width=220
        ).pack(anchor="w", padx=20, pady=(0, 6))

        # ── G2.4: vision model preference + vision thinking ──────────────
        from core.ai_lab import MODEL_MODES
        auto_label = T("choice_auto")
        vision_modes = [name for name, d in MODEL_MODES.items() if d.get("vision")]
        stored_vision = ai_options.get("vision_model") or ""
        vision_display = stored_vision or auto_label
        vision_values = [auto_label] + vision_modes
        if vision_display not in vision_values:
            vision_values.append(vision_display)
        vision_choice = ctk.StringVar(value=vision_display)

        def save_vision_model(choice):
            config = load_config()
            ai = config.setdefault("ai", {})
            ai["vision_model"] = "" if choice == auto_label else choice
            save_config(config)

        ctk.CTkLabel(
            p, text=T("vision_model"), font=("Segoe UI", 12), text_color=MUTED
        ).pack(anchor="w", padx=20, pady=(6, 2))
        ctk.CTkLabel(
            p, text=T("vision_model_hint"), font=font("micro"), text_color=MUTED
        ).pack(anchor="w", padx=20, pady=(0, 2))
        ctk.CTkOptionMenu(
            p, values=vision_values, variable=vision_choice,
            command=save_vision_model, width=220
        ).pack(anchor="w", padx=20, pady=(0, 6))

        think_options = [(None, T("choice_auto")), (True, T("choice_on")),
                         (False, T("choice_off"))]
        think_labels = {label: value for value, label in think_options}
        _raw_to_label = {v: l for v, l in think_options}
        think_choice = ctk.StringVar(value=_raw_to_label.get(
            ai_options.get("vision_think"), T("choice_auto")))

        def save_vision_think(choice):
            config = load_config()
            config.setdefault("ai", {})["vision_think"] = think_labels.get(choice)
            save_config(config)

        ctk.CTkLabel(
            p, text=T("vision_think"), font=("Segoe UI", 12), text_color=MUTED
        ).pack(anchor="w", padx=20, pady=(2, 2))
        ctk.CTkOptionMenu(
            p, values=[label for _v, label in think_options],
            variable=think_choice, command=save_vision_think, width=220
        ).pack(anchor="w", padx=20, pady=(0, 6))

        # ── G2.4: installed-model overview (read-only) ───────────────────
        sublabel(p, T("models_overview"))
        models_label = ctk.CTkLabel(
            p, text=T("models_loading"), text_color=MUTED, justify="left",
            wraplength=560, anchor="w", font=font("small")
        )
        models_label.pack(anchor="w", padx=20, pady=(0, 4))

        def refresh_models_view():
            models_label.configure(text=T("models_loading"), text_color=MUTED)

            def work():
                try:
                    from core.ai_lab import MODEL_MODES as _MM, ollama_models_detailed
                    cfg = load_config().get("ai", {})
                    detailed = ollama_models_detailed()
                    if detailed is None:
                        text, color = T("models_offline"), DANGER
                    elif not detailed:
                        text, color = T("models_empty"), MUTED
                    else:
                        lines = []
                        for m in detailed:
                            caps = set(m.get("capabilities") or [])
                            tags = []
                            if "vision" in caps:
                                tags.append(T("cap_vision"))
                            if "thinking" in caps:
                                tags.append("thinking")
                            size_mb = round((m.get("size") or 0) / 1024 / 1024)
                            marker = ""
                            for mode_name, d in _MM.items():
                                if d.get("model") == m.get("name"):
                                    if mode_name == cfg.get("last_mode"):
                                        marker += "● "
                                    if mode_name == cfg.get("vision_model"):
                                        marker += "◎ "
                            suffix = (" · " + ", ".join(tags)) if tags else ""
                            lines.append(
                                f"{marker}{m.get('name')} — {size_mb} MB{suffix}")
                        text, color = "\n".join(lines), TEXT
                except Exception:
                    text, color = T("models_error"), DANGER
                try:
                    if window.winfo_exists():
                        window.after(0, lambda: models_label.configure(
                            text=text, text_color=color))
                except Exception:
                    pass

            threading.Thread(target=work, daemon=True,
                             name="settings-models").start()

        ctk.CTkButton(
            p, text=T("models_refresh"), width=200,
            command=refresh_models_view
        ).pack(anchor="w", padx=20, pady=(0, 4))
        ctk.CTkButton(
            p, text=T("catalog_open"), width=200,
            fg_color=PANEL, hover_color=PANEL_HOVER,
            command=lambda: _open_model_catalog()
        ).pack(anchor="w", padx=20, pady=(0, 8))
        refresh_models_view()

        runtime_status = ctk.CTkLabel(
            p,
            text=T("runtime_unchecked"),
            text_color=MUTED, justify="left", wraplength=560
        )
        runtime_status.pack(anchor="w", padx=20, pady=(0, 5))

        def refresh_runtime():
            runtime_status.configure(text=T("runtime_checking"), text_color=MUTED)
            manager = getattr(app, "ai_runtime", None) or AIRuntimeManager()

            def done(ready, status):
                try:
                    if window.winfo_exists():
                        window.after(0, lambda: runtime_status.configure(
                            text=(T("runtime_ok") if ready else status.get("last_error") or status.get("message")),
                            text_color=SUCCESS if ready else DANGER
                        ))
                except Exception:
                    pass

            manager.ensure_running_background(done, force=True)

        ctk.CTkButton(
            p, text=T("check_runtime"), width=260, command=refresh_runtime
        ).pack(anchor="w", padx=20, pady=(0, 8))

        # ── G3.5: AI Providers (cloud) ─────────────────────────────────
        sublabel(p, T("ai_providers"))
        ctk.CTkLabel(
            p, text=T("ai_providers_desc"), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 6))

        from core.ai_providers import secrets as _secrets
        from core.ai_providers import budget as _budget
        from core.ai_providers.chat_bridge import usage_line as _usage_line

        cloud_enabled = ctk.BooleanVar(
            value=ai_options.get("cloud_enabled", False))
        provider_mode_var = ctk.StringVar(
            value=ai_options.get("provider_mode", "local_only"))
        ask_before = ctk.BooleanVar(
            value=ai_options.get("cloud_ask_before", True))
        include_identity = ctk.BooleanVar(
            value=ai_options.get("cloud_include_identity", False))
        cloud_vision = ctk.BooleanVar(
            value=ai_options.get("cloud_vision", False))
        consent_persistent = ctk.BooleanVar(
            value=ai_options.get("cloud_consent_persistent", False))
        free_tier_only = ctk.BooleanVar(
            value=ai_options.get("cloud_free_tier_only", False))

        def save_cloud_options(*_args):
            config = load_config()
            ai = config.setdefault("ai", {})
            ai["cloud_enabled"] = cloud_enabled.get()
            ai["provider_mode"] = provider_mode_var.get()
            ai["cloud_ask_before"] = ask_before.get()
            ai["cloud_include_identity"] = include_identity.get()
            ai["cloud_vision"] = cloud_vision.get()
            ai["cloud_consent_persistent"] = consent_persistent.get()
            ai["cloud_free_tier_only"] = free_tier_only.get()
            save_config(config)
            _refresh_provider_status()

        switch_row(p, T("cloud_enable"), cloud_enabled, save_cloud_options)

        mode_row = ctk.CTkFrame(p, fg_color="transparent")
        mode_row.pack(anchor="w", padx=20, pady=(2, 4))
        ctk.CTkLabel(mode_row, text=T("provider_mode"),
                     font=("Segoe UI", 12), text_color=MUTED
                     ).pack(side="left", padx=(0, 10))
        segmented(
            mode_row,
            [("local_only", T("mode_local_only")),
             ("hybrid_auto", T("mode_hybrid_auto")),
             ("cloud_only", T("mode_cloud_only"))],
            provider_mode_var, save_cloud_options,
        ).pack(side="left")

        # ── Provider status (G3.5.1): honest, mode-aware, timestamped ──
        provider_status = ctk.CTkLabel(
            p, text=T("provider_unchecked"), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560,
            anchor="w")
        provider_status.pack(anchor="w", padx=20, pady=(2, 4))
        provider_state = {"checked_at": None}

        def _refresh_provider_status():
            # Ollama status hits localhost — keep it off the UI thread.
            provider_state["checked_at"] = time.strftime("%H:%M")
            def work():
                local_txt = T("local_unknown")
                local_ok = None
                try:
                    from core.ai_lab import ollama_status
                    ok, _models, _reason = ollama_status()
                    local_ok = ok
                    local_txt = (T("local_connected") if ok
                                 else T("local_disconnected"))
                except Exception:
                    pass
                try:
                    from core.ai_providers import secrets as _sec
                    key_st = _sec.key_status()
                except Exception:
                    key_st = "missing"
                ai = load_config().get("ai", {})
                mode = ai.get("provider_mode", "local_only")
                cloud_on = bool(ai.get("cloud_enabled"))
                # Honest states: 'enabled' is NOT 'connected'. The key
                # status only proves a key exists — never claim the API
                # was reached unless a check actually ran.
                if not cloud_on:
                    cloud_txt = T("cloud_disabled")
                elif key_st != "connected":
                    cloud_txt = T("cloud_no_key")
                else:
                    cloud_txt = T("cloud_key_present")
                from core.ai_catalog import provider_status_snapshot
                snap = provider_status_snapshot(
                    ai, local_connected=local_ok, key_status=key_st,
                    last_check=provider_state["checked_at"])
                eff = {"ollama": T("local_ai"),
                       "gemini": "Gemini",
                       "gemini?": "Gemini"}.get(
                    snap["effective_provider"], "?")
                mode_lbl = {"local_only": T("mode_local_only"),
                            "hybrid_auto": T("mode_hybrid_auto"),
                            "cloud_only": T("mode_cloud_only")}.get(
                    mode, mode)
                text = (f"{T('status_mode')}: {mode_lbl} · "
                        f"{T('local_ai')}: {local_txt} · "
                        f"{T('cloud_ai')}: {cloud_txt} · "
                        f"{T('status_effective')}: {eff} · "
                        f"{T('status_checked')}: "
                        f"{provider_state['checked_at']}")
                # Colour: green ONLY for a verified local connection;
                # cloud 'ready' is config-state, shown neutral.
                color = SUCCESS if local_ok else (
                    DANGER if local_ok is False else MUTED)
                try:
                    if window.winfo_exists():
                        window.after(0, lambda: provider_status.configure(
                            text=text, text_color=color))
                except Exception:
                    pass
            threading.Thread(target=work, daemon=True,
                             name="settings-provider-status").start

        # ── API key ──
        key_status_label = ctk.CTkLabel(
            p, text="", font=("Segoe UI", 11), text_color=MUTED,
            justify="left", anchor="w")
        key_row = ctk.CTkFrame(p, fg_color="transparent")
        from ui.password_field import password_entry as _pw_field
        key_holder = _pw_field(
            key_row, mask="•", width=300,
            placeholder_text=T("cloud_key_placeholder"))
        key_entry = key_holder.password_entry

        def _key_status_text():
            status = _secrets.key_status()
            if status == "connected":
                hint = _secrets.masked_hint()
                return T("key_status_connected", hint=hint or "••••")
            if status == "unavailable":
                return T("key_status_unavailable")
            return T("key_status_missing")

        def _refresh_key_row():
            key_status_label.configure(
                text=_key_status_text(),
                text_color=SUCCESS if _secrets.key_status() == "connected"
                else MUTED)
            has_key = _secrets.key_status() == "connected"
            key_remove_btn.configure(state="normal" if has_key
                                     else "disabled")

        key_row.pack(anchor="w", padx=20, pady=(2, 4), fill="x")
        key_holder.pack(side="left", padx=(0, 8))
        text_limits.guard_paste(key_entry, "search")

        def save_key():
            key = key_entry.get().strip()
            if not key:
                key_status_label.configure(
                    text=T("key_empty"), text_color=DANGER)
                return
            if _secrets.save_api_key(key):
                key_entry.delete(0, "end")
                _refresh_key_row()
                _refresh_provider_status()
            else:
                key_status_label.configure(
                    text=T("key_save_failed"), text_color=DANGER)

        def remove_key():
            if not messagebox.askyesno(
                    T("key_remove_title"), T("key_remove_body"),
                    parent=window):
                return
            _secrets.clear_api_key()
            _refresh_key_row()
            _refresh_provider_status()

        ctk.CTkButton(key_row, text=T("key_save"), width=90,
                      command=save_key).pack(side="left", padx=(0, 6))
        key_remove_btn = ctk.CTkButton(
            key_row, text=T("key_remove"), width=90,
            fg_color=DANGER_SOFT, hover_color=DANGER,
            command=remove_key)
        key_remove_btn.pack(side="left")
        key_status_label.pack(anchor="w", padx=20, pady=(0, 4))
        _refresh_key_row()

        # ── Model + status ──
        cloud_model_names = {}   # display -> api name
        _stored_model = ai_options.get("cloud_model", "")
        _stored_display = ai_options.get("cloud_model_display", "")
        cloud_model_var = ctk.StringVar(
            value=_stored_display or _stored_model or T("model_none"))
        model_menu = ctk.CTkOptionMenu(
            p, values=[T("model_none")], variable=cloud_model_var,
            width=280, command=lambda v: (
                save_cloud_model(v)))

        def save_cloud_model(display):
            # Persist BOTH the API name (router uses this) and the
            # display label (menu restores it after restart).
            from core import ai_catalog
            api, stored_display = ai_catalog.cloud_model_choice(
                display, cloud_model_names,
                empty_labels=(T("model_none"), T("model_auto")))
            config = load_config()
            ai = config.setdefault("ai", {})
            ai["cloud_model"] = api
            ai["cloud_model_display"] = stored_display
            save_config(config)

        ctk.CTkLabel(
            p, text=T("cloud_model"), font=("Segoe UI", 12),
            text_color=MUTED).pack(anchor="w", padx=20, pady=(4, 2))
        model_row = ctk.CTkFrame(p, fg_color="transparent")
        model_row.pack(anchor="w", padx=20, pady=(0, 4))
        model_menu.pack(side="left", padx=(0, 8))

        def refresh_cloud_models():
            provider_status.configure(
                text=T("models_loading"), text_color=MUTED)

            def work():
                try:
                    from core.ai_providers.gemini import GeminiProvider
                    models = GeminiProvider().list_models()
                    items = [(m.display_name or m.name, m.name)
                             for m in models]
                except Exception as error:
                    cat = getattr(error, "category", "")
                    msg = (T("cloud_models_error")
                           if cat else T("cloud_models_error"))
                    try:
                        if window.winfo_exists():
                            window.after(0, lambda: provider_status.configure(
                                text=msg, text_color=DANGER))
                    except Exception:
                        pass
                    return
                def apply():
                    nonlocal cloud_model_names
                    cloud_model_names = dict(items)
                    # G3.6: persist discovered capabilities so the router
                    # can verify the selected model actually supports
                    # vision — never assume from the name alone.
                    try:
                        cfg = load_config()
                        cfg.setdefault("ai", {})["cloud_model_caps"] = {
                            m.name: {
                                "vision": bool(m.supports_vision),
                                "streaming": bool(m.supports_streaming)}
                            for m in models}
                        save_config(cfg)
                    except Exception:
                        pass
                    values = [T("model_none")] + [d for d, _n in items]
                    model_menu.configure(values=values)
                    # Restore the stored selection by API name — the
                    # display label alone is not a stable identifier.
                    stored_api = load_config().get("ai", {}).get(
                        "cloud_model", "")
                    display_for_api = {n: d for d, n in items}
                    if not stored_api:
                        cloud_model_var.set(T("model_none"))
                    elif stored_api in display_for_api:
                        cloud_model_var.set(display_for_api[stored_api])
                    elif cloud_model_var.get() not in values:
                        cloud_model_var.set(T("model_none"))
                    provider_status.configure(
                        text=T("cloud_models_found", count=len(items)),
                        text_color=SUCCESS)
                try:
                    if window.winfo_exists():
                        window.after(0, apply)
                except Exception:
                    pass

            threading.Thread(target=work, daemon=True,
                             name="settings-cloud-models").start()

        ctk.CTkButton(
            model_row, text=T("cloud_models_fetch"), width=150,
            command=refresh_cloud_models).pack(side="left")
        _refresh_provider_status()

        # ── Privacy toggles ──
        switch_row(p, T("cloud_ask_before"), ask_before,
                   save_cloud_options)
        switch_row(p, T("cloud_include_identity"), include_identity,
                   save_cloud_options)
        switch_row(p, T("cloud_vision"), cloud_vision,
                   save_cloud_options)
        switch_row(p, T("cloud_consent_persistent"),
                   consent_persistent, save_cloud_options)
        switch_row(p, T("cloud_free_tier_only"), free_tier_only,
                   save_cloud_options)

        # ── Advanced (collapsible) ──
        # G3.5.1 fix: adv_frame is packed IMMEDIATELY after its button so
        # the panel always opens directly below it — never at the bottom
        # of the scroll page. The toggle shows/hides the inner grid.
        adv_frame = ctk.CTkFrame(p, fg_color="transparent")
        adv_state = {"open": False}

        ai_adv = ai_options
        ctx_var = ctk.StringVar(
            value=str(ai_adv.get("cloud_max_context_messages", 12)))
        daily_var = ctk.StringVar(
            value=str(ai_adv.get("cloud_daily_request_limit", 50)))
        budget_var = ctk.StringVar(
            value=str(ai_adv.get("cloud_monthly_budget_usd", 0.0)))
        tokens_var = ctk.StringVar(
            value=str(ai_adv.get("cloud_max_tokens_per_request", 1024)))

        def _num(var, default, lo=None, hi=None):
            try:
                v = float(var.get())
            except (TypeError, ValueError):
                return default
            if lo is not None:
                v = max(lo, v)
            if hi is not None:
                v = min(hi, v)
            return v

        def save_adv():
            config = load_config()
            ai = config.setdefault("ai", {})
            ai["cloud_max_context_messages"] = int(
                _num(ctx_var, 12, 0, 100))
            ai["cloud_daily_request_limit"] = int(
                _num(daily_var, 50, 0, 100000))
            ai["cloud_monthly_budget_usd"] = _num(budget_var, 0.0, 0.0)
            ai["cloud_max_tokens_per_request"] = int(
                _num(tokens_var, 1024, 1, 100000))
            save_config(config)
            _refresh_provider_status()

        adv_grid = ctk.CTkFrame(adv_frame, fg_color="transparent")

        def toggle_adv():
            if adv_state["open"]:
                adv_grid.pack_forget()
                adv_state["open"] = False
                adv_btn.configure(text=T("adv_show"))
            else:
                adv_grid.pack(anchor="w", padx=0, pady=(0, 6), fill="x")
                adv_state["open"] = True
                adv_btn.configure(text=T("adv_hide"))

        adv_btn = ctk.CTkButton(
            p, text=T("adv_show"), width=140, height=26,
            fg_color="transparent", hover_color=PANEL_HOVER,
            text_color=MUTED, anchor="w",
            command=toggle_adv)
        adv_btn.pack(anchor="w", padx=20, pady=(4, 0))
        # Packed right after the button so the panel always opens
        # directly below it — never at the bottom of the scroll page.
        adv_frame.pack(anchor="w", padx=20, pady=(0, 2), fill="x")

        def adv_row(label_key, var, width=90):
            row = ctk.CTkFrame(adv_grid, fg_color="transparent")
            row.pack(anchor="w", pady=2)
            ctk.CTkLabel(row, text=T(label_key), font=("Segoe UI", 12),
                         text_color=MUTED, width=210,
                         anchor="w").pack(side="left")
            ctk.CTkEntry(row, textvariable=var, width=width
                         ).pack(side="left")

        adv_row("cloud_ctx_messages", ctx_var)
        adv_row("cloud_daily_limit", daily_var)
        adv_row("cloud_monthly_budget", budget_var)
        adv_row("cloud_max_tokens", tokens_var)
        ctk.CTkButton(adv_grid, text=T("adv_save"), width=120,
                      command=save_adv).pack(anchor="w", pady=(4, 0))

        # ── Usage + disclaimers ──
        usage_lbl = ctk.CTkLabel(
            p, text=_usage_line(), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560,
            anchor="w")
        usage_lbl.pack(anchor="w", padx=20, pady=(6, 0))
        ctk.CTkLabel(
            p, text=T("cloud_privacy_note"), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(2, 0))
        ctk.CTkLabel(
            p, text=T("cloud_cost_note"), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(2, 0))

        # ── G3.5.1: model catalog browser ──────────────────────────────
        def _open_model_catalog():
            """G3.5.2: shared catalog browser (apps/model_catalog.py)."""
            from apps.model_catalog import open_model_catalog
            open_model_catalog(window)


        sublabel(p, T("marwana_chat"))
        ctk.CTkLabel(
            p, text=T("chat_desc"), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 6))

        def open_chat():
            from apps.marwana_chat import open_marwana_chat
            open_marwana_chat(app)

        ctk.CTkButton(
            p, text=T("open_marwana_chat"), width=220, height=36,
            fg_color=PANEL, hover_color=PANEL_HOVER,
            command=open_chat
        ).pack(anchor="w", padx=20, pady=(0, 6))

        # ── R4f: interface preference (applies on next launch) ──
        sublabel(p, T("ui_engine"))
        ctk.CTkLabel(
            p, text=T("ui_engine_desc"), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 4))
        try:
            from apps.marwanai_web import launcher as _mw
            _cur = _mw.ui_engine_pref()
        except Exception:
            _cur = "web"
        ui_engine_var = ctk.StringVar(value=_cur)

        def save_ui_engine(value):
            try:
                from apps.marwanai_web import launcher as _mw
                _mw.set_ui_engine_pref(value)
                ui_engine_note.configure(
                    text=T("ui_engine_restart", engine=value))
            except Exception:
                pass

        segmented(
            p,
            [("web", T("ui_engine_web")), ("tk", T("ui_engine_tk"))],
            ui_engine_var, save_ui_engine
        ).pack(anchor="w", padx=20, pady=(0, 4))
        ui_engine_note = ctk.CTkLabel(
            p, text="", font=("Segoe UI", 11), text_color=MUTED)
        ui_engine_note.pack(anchor="w", padx=20, pady=(0, 8))

    def build_notifications(p):
        notif_cfg = load_config().get("notifications", {})
        notifs_enabled = ctk.BooleanVar(value=notif_cfg.get("enabled", True))
        notifs_sound = ctk.BooleanVar(value=notif_cfg.get("sound", False))
        notifs_duration = ctk.StringVar(value=str(int(notif_cfg.get("display_duration_seconds", 4.0))))
        notif_history = ctk.BooleanVar(value=notif_cfg.get("keep_history", True))
        notif_classroom_quiet = ctk.BooleanVar(
            value=notif_cfg.get("classroom_quiet", True))
        notif_max_history = ctk.StringVar(value=str(notif_cfg.get("max_history", 100)))
        notif_retention = ctk.StringVar(value=str(notif_cfg.get("retention_days", 7)))
        notif_max_visible = ctk.StringVar(value=str(notif_cfg.get("max_visible_toasts", 4)))
        notif_position = ctk.StringVar(value=notif_cfg.get("position", "top-right"))
        notif_toast_size = ctk.StringVar(value=notif_cfg.get("toast_size", "normal"))
        quiet = notif_cfg.get("quiet_hours", {}) or {}
        q_enabled = ctk.BooleanVar(value=quiet.get("enabled", False))
        q_start = ctk.StringVar(value=str(quiet.get("start", "08:00")))
        q_end = ctk.StringVar(value=str(quiet.get("end", "15:15")))
        q_weekdays = ctk.BooleanVar(value=quiet.get("weekdays_only", True))
        q_schedule = ctk.BooleanVar(value=quiet.get("follow_schedule", False))
        notif_min_priority = ctk.StringVar(value=notif_cfg.get("min_priority", "low"))
        notif_sound_type = ctk.StringVar(value=notif_cfg.get("sound_type", "SystemNotification"))

        def save_notif_settings(*_args):
            cfg = load_config()
            nc = cfg.setdefault("notifications", {})
            nc["enabled"] = notifs_enabled.get()
            nc["sound"] = notifs_sound.get()
            try:
                nc["display_duration_seconds"] = float(notifs_duration.get())
            except ValueError:
                nc["display_duration_seconds"] = 4.0
            nc["keep_history"] = notif_history.get()
            nc["classroom_quiet"] = notif_classroom_quiet.get()
            try:
                nc["max_history"] = max(1, int(notif_max_history.get()))
            except ValueError:
                nc["max_history"] = 100
            try:
                nc["retention_days"] = max(1, int(notif_retention.get()))
            except ValueError:
                nc["retention_days"] = 7
            try:
                nc["max_visible_toasts"] = max(1, min(10, int(notif_max_visible.get())))
            except (TypeError, ValueError):
                nc["max_visible_toasts"] = 4
            nc["position"] = notif_position.get()
            nc["toast_size"] = notif_toast_size.get()
            nc["quiet_hours"] = {
                "enabled": q_enabled.get(),
                "start": q_start.get().strip() or "08:00",
                "end": q_end.get().strip() or "15:15",
                "weekdays_only": q_weekdays.get(),
                "follow_schedule": q_schedule.get(),
            }
            nc["min_priority"] = notif_min_priority.get()
            nc["sound_type"] = notif_sound_type.get()
            save_config(cfg)

        switch_row(p, T("show_toasts"), notifs_enabled, save_notif_settings)
        switch_row(p, T("notif_sound"), notifs_sound, save_notif_settings)
        switch_row(p, T("keep_history"), notif_history, save_notif_settings)
        switch_row(p, T("classroom_quiet"), notif_classroom_quiet,
                   save_notif_settings)

        dur_frame = ctk.CTkFrame(p, fg_color="transparent")
        dur_frame.pack(anchor="w", padx=20, pady=(4, 6))
        ctk.CTkLabel(dur_frame, text=T("display_duration"), font=("Segoe UI", 12), text_color=MUTED).pack(side="left", padx=(0, 10))
        ctk.CTkSegmentedButton(
            dur_frame, values=["2", "4", "6", "8"],
            variable=notifs_duration, command=save_notif_settings
        ).pack(side="left")

        history_frame = ctk.CTkFrame(p, fg_color="transparent")
        history_frame.pack(anchor="w", padx=20, pady=(4, 6))
        ctk.CTkLabel(history_frame, text=T("max_history"), font=("Segoe UI", 12), text_color=MUTED).pack(side="left", padx=(0, 6))
        hist_entry = ctk.CTkEntry(
            history_frame, textvariable=notif_max_history, width=70
        )
        hist_entry.pack(side="left", padx=(0, 16))
        ctk.CTkLabel(history_frame, text=T("retention_days"), font=("Segoe UI", 12), text_color=MUTED).pack(side="left", padx=(0, 6))
        ret_entry = ctk.CTkEntry(
            history_frame, textvariable=notif_retention, width=70
        )
        ret_entry.pack(side="left", padx=(0, 6))
        text_limits.guard_paste(hist_entry, "title")
        text_limits.guard_paste(ret_entry, "title")
        ctk.CTkButton(
            history_frame, text=T("save"), width=70, command=save_notif_settings
        ).pack(side="left")

        toast_frame = ctk.CTkFrame(p, fg_color="transparent")
        toast_frame.pack(anchor="w", padx=20, pady=(4, 6))
        ctk.CTkLabel(toast_frame, text=T("max_visible_toasts"), font=("Segoe UI", 12), text_color=MUTED).pack(side="left", padx=(0, 6))
        toast_entry = ctk.CTkEntry(
            toast_frame, textvariable=notif_max_visible, width=50
        )
        toast_entry.pack(side="left", padx=(0, 16))
        text_limits.guard_paste(toast_entry, "title")
        ctk.CTkLabel(toast_frame, text=T("position"), font=("Segoe UI", 12), text_color=MUTED).pack(side="left", padx=(0, 8))
        segmented(
            toast_frame,
            [(v, T("pos_" + v.replace("-", "_"))) for v in ("top-right", "top-left", "bottom-right", "bottom-left")],
            notif_position, save_notif_settings
        ).pack(side="left")
        ctk.CTkButton(
            toast_frame, text=T("save"), width=70, command=save_notif_settings
        ).pack(side="left", padx=(10, 0))

        size_frame = ctk.CTkFrame(p, fg_color="transparent")
        size_frame.pack(anchor="w", padx=20, pady=(4, 6))
        ctk.CTkLabel(size_frame, text=T("toast_size"), font=("Segoe UI", 12), text_color=MUTED).pack(side="left", padx=(0, 8))
        segmented(
            size_frame,
            [(v, T("size_" + v)) for v in ("compact", "normal", "large")],
            notif_toast_size, save_notif_settings
        ).pack(side="left")

        # ---- Quiet hours (Focus mode during lessons) ----
        sublabel(p, T("quiet_hours"))
        ctk.CTkLabel(
            p, text=T("quiet_hours_desc"), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 6))
        switch_row(p, T("quiet_enabled"), q_enabled, save_notif_settings)

        q_frame = ctk.CTkFrame(p, fg_color="transparent")
        q_frame.pack(anchor="w", padx=20, pady=(4, 6))
        ctk.CTkLabel(q_frame, text=T("quiet_start"), font=("Segoe UI", 12), text_color=MUTED).pack(side="left", padx=(0, 6))
        q_start_entry = ctk.CTkEntry(q_frame, textvariable=q_start, width=70)
        q_start_entry.pack(side="left", padx=(0, 16))
        ctk.CTkLabel(q_frame, text=T("quiet_end"), font=("Segoe UI", 12), text_color=MUTED).pack(side="left", padx=(0, 6))
        q_end_entry = ctk.CTkEntry(q_frame, textvariable=q_end, width=70)
        q_end_entry.pack(side="left", padx=(0, 16))
        text_limits.guard_paste(q_start_entry, "title")
        text_limits.guard_paste(q_end_entry, "title")
        ctk.CTkButton(q_frame, text=T("save"), width=70, command=save_notif_settings).pack(side="left")
        switch_row(p, T("weekdays_only"), q_weekdays, save_notif_settings)
        switch_row(p, T("follow_schedule"), q_schedule, save_notif_settings)

        # ---- Minimum priority + sound type ----
        prio_frame = ctk.CTkFrame(p, fg_color="transparent")
        prio_frame.pack(anchor="w", padx=20, pady=(4, 6))
        ctk.CTkLabel(prio_frame, text=T("min_priority"), font=("Segoe UI", 12), text_color=MUTED).pack(side="left", padx=(0, 8))
        segmented(
            prio_frame,
            [(v, T("prio_" + v)) for v in ("low", "normal", "high", "critical")],
            notif_min_priority, save_notif_settings
        ).pack(side="left", padx=(0, 16))
        ctk.CTkLabel(prio_frame, text=T("sound_type"), font=("Segoe UI", 12), text_color=MUTED).pack(side="left", padx=(0, 8))
        ctk.CTkOptionMenu(
            prio_frame, width=180,
            values=["SystemNotification", "SystemExclamation", "SystemAsterisk", "SystemHand"],
            variable=notif_sound_type, command=lambda _v: save_notif_settings()
        ).pack(side="left")

        # ---- Custom notification sound file ----
        sound_row = ctk.CTkFrame(p, fg_color="transparent")
        sound_row.pack(anchor="w", padx=20, pady=(4, 6))
        sound_file = ctk.StringVar(value=notif_cfg.get("sound_file", ""))

        def save_sound_file():
            cfg = load_config()
            cfg.setdefault("notifications", {})["sound_file"] = sound_file.get().strip()
            save_config(cfg)

        ctk.CTkLabel(sound_row, text=T("sound_file"), font=("Segoe UI", 12), text_color=MUTED).pack(side="left", padx=(0, 8))
        sound_entry = ctk.CTkEntry(sound_row, textvariable=sound_file, width=220,
                     placeholder_text=T("sound_file_placeholder"))
        sound_entry.pack(side="left", padx=(0, 6))
        text_limits.guard_paste(sound_entry, "search")
        ctk.CTkButton(sound_row, text=T("browse"), width=70, command=lambda: sound_file.set(
            filedialog.askopenfilename(parent=window, title=T("sound_file"),
                                        filetypes=[("WAV", "*.wav")]) or sound_file.get()
        ) or save_sound_file()).pack(side="left", padx=(0, 6))
        ctk.CTkButton(sound_row, text=T("save"), width=70, command=lambda: (save_sound_file(),)).pack(side="left")

        # ---- Clear history ----
        history_status = ctk.CTkLabel(p, text="", font=("Segoe UI", 11), text_color=SUCCESS)
        history_status.pack(anchor="w", padx=20, pady=(6, 0))

        def clear_history():
            from core.notification_service import notification_service
            count = notification_service.clear_history()
            history_status.configure(text=T("history_cleared", count=count))

        ctk.CTkButton(
            p, text=T("clear_history"), width=220, height=32,
            fg_color=PANEL_ACTIVE, hover_color=PANEL_ACTIVE_HOVER, command=clear_history
        ).pack(anchor="w", padx=20, pady=(4, 6))

        # ---- Per-app notification filters ----
        sublabel(p, T("app_filters"))

        filters_box = ctk.CTkFrame(p, fg_color="transparent")
        filters_box.pack(anchor="w", padx=20, pady=(0, 4), fill="x")

        def render_app_filters():
            for child in filters_box.winfo_children():
                child.destroy()
            filters = load_config().get("notifications", {}).get("app_filters", {})
            if not filters:
                ctk.CTkLabel(
                    filters_box, text=T("no_filters"),
                    font=("Segoe UI", 11), text_color=FAINT_TEXT
                ).pack(anchor="w", pady=2)
            for app_name, allowed in list(filters.items()):
                row = ctk.CTkFrame(filters_box, fg_color="transparent")
                row.pack(fill="x", pady=1)
                var = ctk.BooleanVar(value=bool(allowed))

                def toggle(name=app_name, v=var):
                    cfg = load_config()
                    cfg.setdefault("notifications", {}).setdefault("app_filters", {})[name] = bool(v.get())
                    save_config(cfg)

                ctk.CTkSwitch(row, text=app_name, variable=var, command=toggle, width=50).pack(side="left")
                ctk.CTkButton(
                    row, text="✕", width=28, height=24, fg_color="transparent",
                    hover_color=DANGER_SOFT, text_color=DANGER,
                    command=lambda n=app_name: remove_filter(n)
                ).pack(side="right")

            add_row = ctk.CTkFrame(filters_box, fg_color="transparent")
            add_row.pack(fill="x", pady=(6, 2))
            new_app = ctk.StringVar()
            new_app_entry = ctk.CTkEntry(add_row, textvariable=new_app, placeholder_text=T("app_name_placeholder"), width=180)
            new_app_entry.pack(side="left", padx=(0, 6))
            text_limits.guard_paste(new_app_entry, "title")

            def add_filter():
                name = new_app.get().strip()
                if not name:
                    return
                cfg = load_config()
                cfg.setdefault("notifications", {}).setdefault("app_filters", {})[name] = True
                save_config(cfg)
                new_app.set("")
                render_app_filters()

            ctk.CTkButton(add_row, text=T("add_filter"), width=110, command=add_filter).pack(side="left")

        def remove_filter(name):
            cfg = load_config()
            cfg.get("notifications", {}).get("app_filters", {}).pop(name, None)
            save_config(cfg)
            render_app_filters()

        render_app_filters()

    def build_apps(p):
        fav_box = ctk.CTkFrame(p, fg_color="transparent")
        fav_box.pack(anchor="w", padx=20, pady=(0, 4), fill="x")

        registry = getattr(app, "registry", None)
        all_app_names = [item.name for item in getattr(registry, "apps", ())]

        def render_favorites():
            for child in fav_box.winfo_children():
                child.destroy()
            favorites = load_config().get("favorites", [])
            if not favorites:
                ctk.CTkLabel(
                    fav_box, text=T("no_favorites"),
                    font=("Segoe UI", 11), text_color=FAINT_TEXT
                ).pack(anchor="w", pady=2)
            for name in favorites:
                row = ctk.CTkFrame(fav_box, fg_color="transparent")
                row.pack(fill="x", pady=1)
                ctk.CTkLabel(row, text="★ " + name, font=("Segoe UI", 11), text_color=TEXT).pack(side="left")
                ctk.CTkButton(
                    row, text="✕", width=28, height=24, fg_color="transparent",
                    hover_color=DANGER_SOFT, text_color=DANGER,
                    command=lambda n=name: remove_favorite(n)
                ).pack(side="right")

            add_row = ctk.CTkFrame(fav_box, fg_color="transparent")
            add_row.pack(fill="x", pady=(6, 2))
            choices = [n for n in all_app_names if n not in favorites]
            pick = ctk.StringVar(value="")
            menu = ctk.CTkOptionMenu(add_row, values=choices or ["—"], variable=pick, width=200)
            menu.pack(side="left", padx=(0, 6))

            def add_favorite():
                name = pick.get()
                if not name or name == "—":
                    return
                cfg = load_config()
                items = cfg.get("favorites", [])
                if name not in items:
                    cfg["favorites"] = [*items, name]
                    save_config(cfg)
                render_favorites()

            ctk.CTkButton(add_row, text=T("add_favorite"), width=110, command=add_favorite).pack(side="left")

        def remove_favorite(name):
            cfg = load_config()
            cfg["favorites"] = [n for n in cfg.get("favorites", []) if n != name]
            save_config(cfg)
            render_favorites()

        render_favorites()

        recent = load_config().get("recent_apps", [])
        recent_frame = ctk.CTkFrame(p, fg_color="transparent")
        recent_frame.pack(anchor="w", padx=20, pady=(8, 4), fill="x")
        ctk.CTkLabel(
            recent_frame, text=T("recent_apps") + ":", font=("Segoe UI", 12), text_color=MUTED
        ).pack(side="left", padx=(0, 10))
        recent_label = ctk.CTkLabel(
            recent_frame,
            text=", ".join(recent) if recent else T("none"),
            font=("Segoe UI", 11), text_color=FAINT_TEXT
        )
        recent_label.pack(side="left", padx=(0, 10))

        def clear_recent():
            cfg = load_config()
            cfg["recent_apps"] = []
            save_config(cfg)
            recent_label.configure(text=T("none"))

        ctk.CTkButton(
            recent_frame, text=T("clear_recent"), width=110, height=28,
            fg_color=PANEL_ACTIVE, hover_color=PANEL_ACTIVE_HOVER, command=clear_recent
        ).pack(side="right")

        # ---- Release-status waarschuwingen (WP-02) ------------------
        # Overzicht van apps waarvoor de gebruiker de bèta-/dev-
        # waarschuwingsdialoog had onderdrukt; per app opnieuw in te
        # schakelen.
        def _render_release_warnings(host):
            for child in host.winfo_children():
                child.destroy()
            try:
                from ui.beta_gate import reset_status_ack, status_ack_entries
                from core.app_status import status_for
                from core.app_registry import registry as _reg
                _known = {item.name for item in getattr(_reg, "apps", ())}
                _acks = status_ack_entries()
                _ack_apps = [n for n in _acks if n in _known]
                ctk.CTkLabel(
                    host, text=T("release_warnings_title"),
                    font=("Segoe UI", 13, "bold"), text_color=TEXT
                ).pack(anchor="w", pady=(0, 2))
                ctk.CTkLabel(
                    host, text=T("release_warnings_desc"),
                    font=("Segoe UI", 11), text_color=FAINT_TEXT,
                    wraplength=560, justify="left"
                ).pack(anchor="w", pady=(0, 6))
                if not _ack_apps:
                    ctk.CTkLabel(
                        host, text=T("release_warnings_none"),
                        font=("Segoe UI", 11), text_color=FAINT_TEXT
                    ).pack(anchor="w", pady=2)
                    return
                for _app_name in _ack_apps:
                    _row = ctk.CTkFrame(host, fg_color="transparent")
                    _row.pack(fill="x", pady=1)
                    _st = status_for(_app_name)
                    _badge = (T("release_status_beta") if _st == "beta"
                              else T("release_status_dev"))
                    ctk.CTkLabel(
                        _row,
                        text=f"{_app_name}  ·  {_badge}",
                        font=("Segoe UI", 11), text_color=TEXT
                    ).pack(side="left")
                    ctk.CTkButton(
                        _row, text=T("release_warnings_reset_one"),
                        width=110, height=26, fg_color=PANEL,
                        hover_color=PANEL_HOVER, text_color=MUTED,
                        font=("Segoe UI", 10),
                        command=lambda n=_app_name, r=_row: (
                            reset_status_ack(n), r.destroy())
                    ).pack(side="right", padx=(8, 0))
                ctk.CTkButton(
                    host, text=T("release_warnings_reset_all"),
                    width=170, height=28, fg_color=PANEL,
                    hover_color=PANEL_HOVER, text_color=DANGER,
                    font=("Segoe UI", 10),
                    command=lambda: (
                        reset_status_ack(),
                        _render_release_warnings(host))
                ).pack(anchor="w", pady=(8, 0))
            except Exception:
                pass

        warn_frame = ctk.CTkFrame(p, fg_color="transparent")
        warn_frame.pack(anchor="w", padx=20, pady=(14, 4), fill="x")
        _render_release_warnings(warn_frame)

    def build_privacy(p):
        ctk.CTkLabel(
            p, text=T("display_guard_desc"), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 6))

        def open_display_guard():
            from apps.display_guard import open_display_guard as _open
            _open(app)

        ctk.CTkButton(
            p, text=T("open_display_guard"), width=220, height=36,
            fg_color=PANEL, hover_color=PANEL_HOVER,
            command=open_display_guard
        ).pack(anchor="w", padx=20, pady=(0, 6))

    def build_shortcuts(p):
        shortcut_editor(
            p, T("main_hotkey"),
            lambda: app.hotkey_manager.get_shortcut(),
            apply_main_shortcut,
            "hotkey",
            validate_main_shortcut
        )
        shortcut_editor(
            p, T("palette_hotkey"),
            lambda: load_config().get("palette_hotkey", "<Control-space>"),
            apply_palette_shortcut,
            "palette_hotkey"
        )

        def shortcut_row(keys, desc):
            row = ctk.CTkFrame(p, fg_color="transparent")
            row.pack(fill="x", padx=20, pady=1)
            ctk.CTkLabel(
                row, text=keys, font=("Consolas", 11),
                text_color=SUCCESS, width=170, anchor="w"
            ).pack(side="left")
            ctk.CTkLabel(
                row, text=desc, font=("Segoe UI", 11),
                text_color=MUTED, anchor="w"
            ).pack(side="left", fill="x", expand=True)

        sublabel(p, T("sc_global"))
        shortcut_row(app.hotkey_manager.get_shortcut(), T("sc_toggle"))
        shortcut_row(load_config().get("palette_hotkey", "<Control-space>"), T("sc_palette"))
        shortcut_row("Ctrl+N", T("sc_notifications"))
        shortcut_row("Ctrl+,", T("sc_open_settings"))
        shortcut_row("F11", T("sc_fullscreen"))
        shortcut_row("Ctrl+M (10s)", T("sc_craft_hold"))
        shortcut_row("↑ ↑ ↓ ↓ ← → ← → B A", T("sc_konami"))

        sublabel(p, T("sc_marwanai"))
        ctk.CTkLabel(
            p, text=T("sc_context_note"), font=("Segoe UI", 10),
            text_color=FAINT_TEXT, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 4))
        shortcut_row("Ctrl+N", T("sc_ai_new_chat"))
        shortcut_row("Ctrl+F", T("sc_ai_search"))
        shortcut_row("Ctrl+Shift+S", T("sc_ai_export"))
        shortcut_row("Ctrl+Shift+C", T("sc_ai_copy"))
        shortcut_row("Ctrl+R", T("sc_ai_regen"))
        shortcut_row("Escape", T("sc_ai_stop"))
        shortcut_row("Ctrl+,", T("sc_chat_settings"))
        shortcut_row("Ctrl+/", T("sc_chat_help"))

    def build_updates(p):
        updates_cfg = load_config().get("updates", {})
        auto_check_updates = ctk.BooleanVar(value=updates_cfg.get("auto_check_on_startup", True))
        update_channel = ctk.StringVar(value=updates_cfg.get("channel", "stable"))

        def save_update_options(*_args):
            config = load_config()
            upd = config.setdefault("updates", {})
            upd["auto_check_on_startup"] = auto_check_updates.get()
            upd["channel"] = update_channel.get()
            save_config(config)

        switch_row(p, T("auto_check_updates"), auto_check_updates, save_update_options)
        ctk.CTkLabel(
            p, text=T("release_channel"), font=("Segoe UI", 12), text_color=MUTED
        ).pack(anchor="w", padx=20, pady=(4, 2))
        ctk.CTkOptionMenu(
            p, values=["stable", "beta"], variable=update_channel,
            command=lambda _v: save_update_options(), width=160
        ).pack(anchor="w", padx=20, pady=(0, 8))

        update_status = ctk.CTkLabel(
            p,
            text=(
                f"{T('current_version')}: {get_version()}\n"
                f"{T('update_status')}: {T('not_checked')}"
            ),
            justify="left",
            font=("Consolas", 13),
            text_color=MUTED
        )
        update_status.pack(anchor="w", padx=20, pady=(0, 10))

        def check_updates():
            update_button.configure(text=T("checking"), state="disabled")
            update_status.configure(text=T("checking_background"), text_color=MUTED)

            from core.auto_update import auto_update_service

            def _on_check_done(status):
                def _apply():
                    update_button.configure(text=T("check_updates"), state="normal")
                    if status.error_message:
                        update_status.configure(
                            text=f"{T('check_failed')}\n{status.error_message}",
                            text_color=DANGER
                        )
                    elif status.is_available:
                        install_button.configure(state="normal")
                        update_status.configure(
                            text=(
                                f"{T('current_version')}: {status.current_version}\n"
                                f"{T('latest_version')}:  {status.latest_version}\n\n"
                                f"{(status.release_notes or T('update_available'))[:400]}\n\n"
                                f"{T('press_install')}"
                            ),
                            text_color=SUCCESS
                        )
                    else:
                        update_status.configure(
                            text=(
                                f"{T('current_version')}: {status.current_version}\n"
                                f"{T('latest_version')}:  {status.latest_version}\n\n"
                                f"{T('up_to_date')}"
                            ),
                            text_color=SUCCESS
                        )
                try:
                    if window.winfo_exists():
                        window.after(0, _apply)
                except Exception:
                    pass

            auto_update_service.check_for_updates_async(manual=True, on_complete=_on_check_done)

        update_button = ctk.CTkButton(
            p,
            text=T("check_updates"),
            width=250, height=40, corner_radius=8,
            fg_color=PANEL, hover_color=PANEL_HOVER,
            command=check_updates
        )
        update_button.pack(anchor="w", padx=20, pady=5)

        def install_update():
            from core.auto_update import auto_update_service

            status = auto_update_service.get_last_status()
            if status is None or not status.is_available:
                return

            notes = (status.release_notes or "").strip()
            prompt = (
                f"MarwanaOS {status.latest_version} {T('ready_to_install')}\n\n"
                f"{T('current_version')}: {status.current_version}\n"
            )
            if notes:
                prompt += f"\n{T('release_notes')}:\n{notes[:800]}\n"
            prompt += f"\n{T('updater_warning')}\n{T('continue')}"

            if not messagebox.askyesno(T("install_update"), prompt, parent=window):
                return

            install_button.configure(text=T("starting_updater"), state="disabled")
            if auto_update_service.install_update():
                # Give the updater a moment to start, then exit so it can swap files.
                app.after(800, app.destroy)
            else:
                install_button.configure(text=T("install_update"), state="normal")
                update_status.configure(text=T("updater_failed"), text_color=DANGER)

        install_button = primary(
            p,
            T("install_update"),
            install_update,
            kind="accent",
            width=250, height=40,
            state="disabled",
        )
        install_button.pack(anchor="w", padx=20, pady=(0, 5))

        def show_release_notes():
            from core.config import PROJECT_ROOT
            candidates = []
            if getattr(sys, "frozen", False):
                candidates.append(Path(sys.executable).resolve().parent / "RELEASE_NOTES.md")
            candidates.append(PROJECT_ROOT / "RELEASE_NOTES.md")
            path = next((p for p in candidates if p.is_file()), None)

            dlg = ctk.CTkToplevel(window)
            dlg.title("MarwanaOS // " + T("release_notes"))
            dlg.geometry(clamp_geometry_to_work_area(dlg, "680x560"))
            dlg.minsize(520, 420)
            dlg.configure(fg_color=BG)
            dlg.transient(window)
            from ui.motion import animate_popup
            animate_popup(dlg)

            if path is None:
                ctk.CTkLabel(
                    dlg, text=T("release_notes_missing"),
                    font=font("small"), text_color=MUTED,
                    justify="left", wraplength=560
                ).pack(anchor="w", padx=20, pady=20)
                return

            try:
                content = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                content = ""
            box = ctk.CTkTextbox(
                dlg, font=("Segoe UI", 11), wrap="word",
                fg_color=BG, text_color=TEXT
            )
            box.pack(fill="both", expand=True, padx=14, pady=(14, 10))
            box.insert("1.0", content or T("release_notes_missing"))
            box.configure(state="disabled")

        ctk.CTkButton(
            p,
            text=T("release_notes"),
            width=250, height=36, corner_radius=8,
            fg_color=PANEL, hover_color=PANEL_HOVER,
            command=show_release_notes
        ).pack(anchor="w", padx=20, pady=(4, 5))

    def _autostart_command():
        import sys as _sys
        if getattr(_sys, "frozen", False):
            return f'"{_sys.executable}"'
        from core.config import PROJECT_ROOT
        pythonw = Path(_sys.executable).with_name("pythonw.exe")
        exe = str(pythonw) if pythonw.exists() else _sys.executable
        return f'"{exe}" "{PROJECT_ROOT / "main.py"}"'

    def build_panels(p):
        ctk.CTkLabel(
            p, text=T("panels_desc"), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(8, 10))

        panels = [
            (T("panel_chat"), T("panel_chat_desc"),
             lambda: __import__("apps.marwana_chat", fromlist=["open_marwana_chat"]).open_marwana_chat(app)),
            (T("panel_guard"), T("panel_guard_desc"),
             lambda: __import__("apps.display_guard", fromlist=["open_display_guard"]).open_display_guard(app)),
        ]
        for title, desc, opener in panels:
            card = ctk.CTkFrame(p, fg_color=PANEL, corner_radius=12)
            card.pack(fill="x", padx=20, pady=4)
            ctk.CTkLabel(card, text=title, font=("Segoe UI", 13, "bold"),
                         text_color="#FFFFFF").pack(anchor="w", padx=16, pady=(10, 0))
            ctk.CTkLabel(card, text=desc, font=("Segoe UI", 11),
                         text_color=MUTED, justify="left", wraplength=560
                         ).pack(anchor="w", padx=16, pady=(0, 6))
            ctk.CTkButton(
                card, text=T("open"), width=120, height=30,
                fg_color=PANEL, hover_color=PANEL_HOVER, command=opener
            ).pack(anchor="w", padx=16, pady=(0, 12))

    def build_system(p):
        ctk.CTkLabel(
            p,
            text=(
                f"MarwanaOS v{get_version()}\n"
                f"Python: {sys.version.split()[0]}\n"
                f"Platform: {platform.platform()}\n"
                f"Config: {CONFIG_FILE}"
            ),
            justify="left",
            font=("Consolas", 12),
            text_color=MUTED
        ).pack(anchor="w", padx=20, pady=(8, 10))

        sublabel(p, T("startup"))
        autostart_status = ctk.CTkLabel(p, text="", font=("Segoe UI", 11), text_color=MUTED)
        autostart_status.pack(anchor="w", padx=20, pady=(0, 4))

        RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"

        def autostart_enabled():
            try:
                import winreg
                key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH)
                try:
                    winreg.QueryValueEx(key, "MarwanaOS")
                    return True
                except FileNotFoundError:
                    return False
                finally:
                    winreg.CloseKey(key)
            except Exception:
                return False

        autostart_var = ctk.BooleanVar(value=autostart_enabled())

        def toggle_autostart():
            try:
                import winreg
                key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH)
                if autostart_var.get():
                    winreg.SetValueEx(key, "MarwanaOS", 0, winreg.REG_SZ, _autostart_command())
                    autostart_status.configure(text=T("autostart_on"), text_color=SUCCESS)
                else:
                    try:
                        winreg.DeleteValue(key, "MarwanaOS")
                    except FileNotFoundError:
                        pass
                    autostart_status.configure(text=T("autostart_off"), text_color=MUTED)
                winreg.CloseKey(key)
            except Exception as err:
                autostart_status.configure(text=str(err), text_color=DANGER)

        switch_row(p, T("start_with_windows"), autostart_var, toggle_autostart)

        minimized_var = ctk.BooleanVar(
            value=bool(load_config().get("startup", {}).get("minimized")))

        def toggle_minimized():
            cfg = load_config()
            cfg.setdefault("startup", {})["minimized"] = minimized_var.get()
            save_config(cfg)

        switch_row(p, T("start_minimized"), minimized_var, toggle_minimized)
        ctk.CTkLabel(
            p, text=T("start_minimized_desc"), font=("Segoe UI", 10),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 6))

        shortcut_status = ctk.CTkLabel(
            p, text="", font=("Segoe UI", 11), text_color=MUTED)
        shortcut_status.pack(anchor="w", padx=20, pady=(0, 4))

        def _psq(s):
            # single-quotes in PS-string literals verdubbelen
            return str(s).replace("'", "''")

        def _shortcut_target():
            """(target, arguments, workdir) voor een .lnk, of None."""
            project_dir = str(Path(__file__).resolve().parent.parent)
            main_py = os.path.join(project_dir, "main.py")
            if not os.path.isfile(main_py):
                return None
            if getattr(sys, "frozen", False):
                return sys.executable, "", project_dir
            target = sys.executable.replace("python.exe", "pythonw.exe")
            if not os.path.isfile(target):
                target = sys.executable
            return target, f'"{main_py}"', project_dir

        def _run_shortcut_ps(lnk_line):
            """lnk_line: PowerShell-code die de variabele $lnk zet."""
            import subprocess as _sp
            spec = _shortcut_target()
            if not spec:
                shortcut_status.configure(
                    text="main.py niet gevonden", text_color=DANGER)
                return
            target, arguments, project_dir = spec
            ps = (
                "$ws=New-Object -ComObject WScript.Shell;"
                f"{lnk_line};"
                "$s=$ws.CreateShortcut($lnk);"
                f"$s.TargetPath='{_psq(target)}';"
                f"$s.Arguments='{_psq(arguments)}';"
                f"$s.WorkingDirectory='{_psq(project_dir)}';"
                "$s.Save()"
            )
            try:
                _sp.run(
                    ["powershell", "-NoProfile", "-Command", ps],
                    check=True, capture_output=True, timeout=15)
                shortcut_status.configure(
                    text=T("shortcut_created"), text_color=SUCCESS)
            except Exception as err:
                shortcut_status.configure(
                    text=str(err), text_color=DANGER)

        def create_start_menu_shortcut():
            lnk = os.path.join(
                os.environ.get("APPDATA", os.path.expanduser("~")),
                "Microsoft", "Windows", "Start Menu", "Programs",
                "MarwanaOS.lnk")
            _run_shortcut_ps(f"$lnk='{_psq(lnk)}'")

        def create_desktop_shortcut():
            # GetFolderPath('Desktop') lost een OneDrive-omleiding van de
            # bureaubladmap correct af — USERPROFILE\Desktop zou fout zijn
            _run_shortcut_ps(
                "$lnk=Join-Path "
                "([Environment]::GetFolderPath('Desktop')) 'MarwanaOS.lnk'")

        def _shortcut_row(parent, label_key, command):
            row = ctk.CTkFrame(parent, fg_color="transparent")
            row.pack(fill="x", padx=20, pady=4)
            ctk.CTkLabel(
                row, text=T(label_key), font=("Segoe UI", 12),
                text_color="#E6F1F8"
            ).pack(side="left")
            ctk.CTkButton(
                row, text=T("create"), width=90, height=30,
                font=("Segoe UI", 11), fg_color="#1B3A4B",
                hover_color="#2A4E63", command=command
            ).pack(side="right")
        _shortcut_row(p, "start_menu_shortcut", create_start_menu_shortcut)
        _shortcut_row(p, "desktop_shortcut", create_desktop_shortcut)

        # ---- User profiles ----
        sublabel(p, T("profiles"))
        ctk.CTkLabel(
            p, text=T("profiles_desc"), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 6))

        import json as _json
        from core.config import APP_DATA_DIR
        PROFILES_FILE = APP_DATA_DIR / "profiles.json"

        def load_profiles():
            try:
                data = _json.loads(PROFILES_FILE.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
            except Exception:
                return {}

        def save_profiles(data):
            try:
                from core.storage import write_json as _atomic_write_json
                _atomic_write_json(PROFILES_FILE, data, indent=2)
            except Exception:
                pass

        profile_status = ctk.CTkLabel(p, text="", font=("Segoe UI", 11), text_color=SUCCESS)
        profile_status.pack(anchor="w", padx=20, pady=(0, 4))
        profile_box = ctk.CTkFrame(p, fg_color="transparent")
        profile_box.pack(anchor="w", padx=20, pady=(0, 4), fill="x")

        def render_profiles():
            for child in profile_box.winfo_children():
                child.destroy()
            profiles = load_profiles()
            if not profiles:
                ctk.CTkLabel(profile_box, text=T("no_profiles"),
                             font=("Segoe UI", 11), text_color=FAINT_TEXT).pack(anchor="w", pady=2)
            for name in profiles:
                row = ctk.CTkFrame(profile_box, fg_color="transparent")
                row.pack(fill="x", pady=1)
                ctk.CTkLabel(row, text=name, font=("Segoe UI", 12),
                             text_color="#FFFFFF").pack(side="left")
                ctk.CTkButton(
                    row, text=T("use_profile"), width=90, height=26,
                    fg_color=PANEL, hover_color=PANEL_HOVER,
                    command=lambda n=name: use_profile(n)
                ).pack(side="right", padx=(4, 0))
                ctk.CTkButton(
                    row, text="✕", width=28, height=26, fg_color="transparent",
                    hover_color=DANGER_SOFT, text_color=DANGER,
                    command=lambda n=name: (profiles.pop(n, None), save_profiles(profiles), render_profiles())
                ).pack(side="right")

        def use_profile(name):
            profiles = load_profiles()
            if name in profiles:
                save_config(copy.deepcopy(profiles[name]))
                profile_status.configure(text=T("profile_loaded", name=name), text_color=SUCCESS)

        def save_current_profile():
            name = profile_name.get().strip()
            if not name:
                return
            profiles = load_profiles()
            profiles[name] = copy.deepcopy(load_config())
            save_profiles(profiles)
            profile_name.set("")
            profile_status.configure(text=T("profile_saved", name=name))
            render_profiles()

        profile_row = ctk.CTkFrame(profile_box, fg_color="transparent")
        profile_row.pack(fill="x", pady=(6, 2))
        profile_name = ctk.StringVar()
        profile_entry = ctk.CTkEntry(profile_row, textvariable=profile_name,
                     placeholder_text=T("profile_name_placeholder"), width=180)
        profile_entry.pack(side="left", padx=(0, 6))
        text_limits.guard_paste(profile_entry, "display_name")
        ctk.CTkButton(profile_row, text=T("save_profile"), width=120,
                      command=save_current_profile).pack(side="left")
        render_profiles()

        # ---- Log level ----
        sublabel(p, T("log_level"))
        log_level = ctk.StringVar(
            value=str(load_config().get("logging", {}).get("level", "info"))
        )

        def save_log_level(_v=None):
            config = load_config()
            config.setdefault("logging", {})["level"] = log_level.get()
            save_config(config)
            ctk.CTkLabel(
                p, text=T("log_level_restart"), font=("Segoe UI", 11),
                text_color=MUTED
            ).pack(anchor="w", padx=20, pady=(0, 8))

        segmented(
            p,
            [("debug", "DEBUG"), ("info", "INFO"), ("warning", "WARNING")],
            log_level, save_log_level
        ).pack(anchor="w", padx=20, pady=(0, 8))

    def build_data(p):
        ctk.CTkLabel(
            p, text=T("data_desc"), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(8, 10))

        data_status = ctk.CTkLabel(p, text="", font=("Segoe UI", 11), text_color=SUCCESS)
        data_status.pack(anchor="w", padx=20, pady=(0, 6))

        # ---- Scheduled backups ----
        backups_cfg = load_config().get("backups", {})
        auto_backup = ctk.StringVar(value=str(backups_cfg.get("auto", "off")))

        def save_auto_backup(_v=None):
            config = load_config()
            config.setdefault("backups", {})["auto"] = auto_backup.get()
            save_config(config)

        ctk.CTkLabel(
            p, text=T("auto_backup"), font=("Segoe UI", 12), text_color=MUTED
        ).pack(anchor="w", padx=20, pady=(4, 2))
        segmented(
            p,
            [("off", T("backup_off")), ("daily", T("backup_daily")), ("weekly", T("backup_weekly"))],
            auto_backup, save_auto_backup
        ).pack(anchor="w", padx=20, pady=(0, 8))

        # ---- Restore snapshots ----
        sublabel(p, T("restore_backups"))
        restore_box = ctk.CTkFrame(p, fg_color="transparent")
        restore_box.pack(anchor="w", padx=20, pady=(0, 4), fill="x")

        def render_backups():
            for child in restore_box.winfo_children():
                child.destroy()
            from core.config import APP_DATA_DIR
            files = sorted((APP_DATA_DIR / "backups").glob("*.mbak"),
                           key=lambda f: f.stat().st_mtime, reverse=True)[:10]
            if not files:
                ctk.CTkLabel(restore_box, text=T("no_backups"),
                             font=("Segoe UI", 11), text_color=FAINT_TEXT).pack(anchor="w", pady=2)
                return
            for path in files:
                row = ctk.CTkFrame(restore_box, fg_color="transparent")
                row.pack(fill="x", pady=1)
                ctk.CTkLabel(row, text=path.name, font=("Consolas", 11),
                             text_color=MUTED).pack(side="left")
                ctk.CTkButton(
                    row, text=T("restore"), width=90, height=26,
                    fg_color=PANEL, hover_color=PANEL_HOVER,
                    command=lambda f=path: do_restore(f)
                ).pack(side="right")

        def do_restore(path):
            if not messagebox.askyesno(
                T("restore"), T("restore_confirm", name=path.name), parent=window
            ):
                return
            try:
                from core.backup import BackupManager
                from core.config import APP_DATA_DIR
                ok, msg = BackupManager().restore_snapshot(path, APP_DATA_DIR)
                data_status.configure(
                    text=(T("restored_ok") if ok else T("restored_failed", error=msg)),
                    text_color=SUCCESS if ok else DANGER
                )
            except Exception as err:
                data_status.configure(text=str(err), text_color=DANGER)

        render_backups()

        def make_backup():
            try:
                from core.backup import BackupManager
                from core.ai_lab import CHAT_FILE
                from core.chat_sessions import SESSIONS_FILE
                from core.config import APP_DATA_DIR
                sources = [
                    path for path in [
                        CONFIG_FILE,
                        APP_DATA_DIR / "notifications.json",
                        SESSIONS_FILE,
                        CHAT_FILE,
                    ]
                    if path.exists()
                ]
                if not sources:
                    data_status.configure(text=T("backup_failed"), text_color=DANGER)
                    return
                result = BackupManager().create_snapshot(sources, label="manual", max_retention=10)
                if result:
                    data_status.configure(text=T("backup_done", name=result.name))
                    render_backups()  # nieuwe snapshot direct in de lijst
                else:
                    data_status.configure(text=T("backup_failed"), text_color=DANGER)
            except Exception as err:
                data_status.configure(text=str(err), text_color=DANGER)

        def export_config():
            path = filedialog.asksaveasfilename(
                parent=window, title=T("export_config"),
                defaultextension=".json",
                filetypes=[("JSON", "*.json")]
            )
            if not path:
                return
            try:
                import shutil
                shutil.copy2(CONFIG_FILE, path)
                data_status.configure(text=T("export_done", name=Path(path).name))
            except OSError as err:
                data_status.configure(text=str(err), text_color=DANGER)

        def import_config():
            path = filedialog.askopenfilename(
                parent=window, title=T("import_config"),
                filetypes=[("JSON", "*.json")]
            )
            if not path:
                return
            if not messagebox.askyesno(T("import_config"), T("import_confirm"), parent=window):
                return
            try:
                import shutil
                safety = CONFIG_FILE.parent / "marwanaos.pre-import.json"
                if CONFIG_FILE.exists():
                    shutil.copy2(CONFIG_FILE, safety)
                shutil.copy2(path, CONFIG_FILE)
                data_status.configure(text=T("import_done"), text_color=SUCCESS)
                messagebox.showinfo(T("import_config"), T("import_done"), parent=window)
            except OSError as err:
                data_status.configure(text=str(err), text_color=DANGER)

        def wipe_chats():
            if not messagebox.askyesno(
                T("wipe_chats"), T("wipe_chats_confirm"), parent=window
            ):
                return
            try:
                import core.chat_sessions as chat_sessions
                chat_sessions._write({"version": 1, "sessions": []})
                data_status.configure(text=T("chats_wiped"))
            except Exception as err:
                data_status.configure(text=str(err), text_color=DANGER)

        btns = ctk.CTkFrame(p, fg_color="transparent")
        btns.pack(anchor="w", padx=20, pady=(0, 6))
        ctk.CTkButton(
            btns, text=T("backup_now"), width=200, height=36,
            fg_color=PANEL, hover_color=PANEL_HOVER, command=make_backup
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            btns, text=T("export_config"), width=200, height=36,
            fg_color=PANEL, hover_color=PANEL_HOVER, command=export_config
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            btns, text=T("import_config"), width=200, height=36,
            fg_color=PANEL, hover_color=PANEL_HOVER, command=import_config
        ).pack(side="left")

        ctk.CTkButton(
            p, text=T("wipe_chats"), width=220, height=34,
            fg_color=DANGER_SOFT, hover_color=DANGER_HOVER,
            command=wipe_chats
        ).pack(anchor="w", padx=20, pady=(10, 20))

    def build_diagnostics(p):
        ctk.CTkLabel(
            p, text=T("diagnostics_desc"), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(8, 6))

        log_box = ctk.CTkTextbox(
            p, height=360,
            font=("Consolas", 11),
            fg_color=BG, text_color=MUTED,
            corner_radius=8
        )
        log_box.pack(fill="both", expand=True, padx=20, pady=(0, 8))
        log_box.configure(state="disabled")

        diag_status = ctk.CTkLabel(p, text="", font=("Segoe UI", 11), text_color=MUTED)
        diag_status.pack(anchor="w", padx=20, pady=(0, 4))

        def refresh_logs():
            from core.logger import MAIN_LOG_FILE
            log_box.configure(state="normal")
            log_box.delete("1.0", "end")
            try:
                lines = MAIN_LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
                tail = lines[-300:]
                log_box.insert("1.0", "\n".join(tail) if tail else T("logs_empty"))
                diag_status.configure(text=T("logs_loaded", count=len(tail)))
            except OSError:
                log_box.insert("1.0", T("logs_empty"))
                diag_status.configure(text=T("logs_missing"))
            log_box.configure(state="disabled")

        btns = ctk.CTkFrame(p, fg_color="transparent")
        btns.pack(anchor="w", padx=20, pady=(0, 16))
        ctk.CTkButton(
            btns, text=T("refresh_logs"), width=140, height=32,
            fg_color=PANEL, hover_color=PANEL_HOVER, command=refresh_logs
        ).pack(side="left", padx=(0, 6))

        def open_log_folder():
            import os
            from core.logger import LOG_DIR
            try:
                os.startfile(str(LOG_DIR))
            except OSError:
                pass

        ctk.CTkButton(
            btns, text=T("open_log_folder"), width=160, height=32,
            fg_color=PANEL, hover_color=PANEL_HOVER, command=open_log_folder
        ).pack(side="left")

        refresh_logs()

    def build_danger(p):
        ctk.CTkLabel(
            p, text=T("danger_desc"), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(8, 6))

        def reset_all_settings():
            if not messagebox.askyesno(
                T("reset_all"),
                T("reset_confirm"),
                parent=window
            ):
                return
            save_config(copy.deepcopy(DEFAULT_CONFIG))
            messagebox.showinfo(
                T("reset_all"),
                T("reset_done"),
                parent=window
            )
            window.destroy()

        ctk.CTkButton(
            p,
            text=T("reset_all_button"),
            width=280, height=38, corner_radius=8,
            fg_color=DANGER_HOVER, hover_color=DANGER_HOVER_STRONG,
            command=reset_all_settings
        ).pack(anchor="w", padx=20, pady=(0, 20))


    # ========================================================
    # CATEGORIES
    # ========================================================

    def build_tutorials(p):
        """Settings → Tutorials & Learning (Phase 6).

        Presentation only — all state lives in the tutorial core
        (catalog/capabilities/engine/progress/coordinator)."""
        from core.tutorials import (capabilities as tut_caps,
                                    coordinator, progress as tut_progress)
        from core.tutorials.engine import get_engine
        from core.version import get_version
        from ui.tutorials.guide_panel import GuidePanel

        def _engine():
            return get_engine(current_version=get_version())

        def _start_tour(kind):
            # Beta gate lives in coordinator.start_tour (covers every
            # tour entry point, incl. onboarding) — no double prompt.
            engine = _engine()
            result = coordinator.start_tour(kind, engine=engine)
            if result.get("started") and engine.get_session() is not None:
                GuidePanel(engine, parent=app)

        def _start_tutorial(tid):
            from ui.beta_gate import ensure_beta_ack
            if not ensure_beta_ack("tutorials", parent=app):
                return
            engine = _engine()
            if engine.start_tutorial(tid) is not None:
                GuidePanel(engine, parent=app)

        # ---- Getting Started -------------------------------------------
        ctk.CTkLabel(p, text=T("tutorials_getting_started"),
                     font=("Segoe UI", 13, "bold"), text_color=TEXT
                     ).pack(anchor="w", padx=20, pady=(14, 6))
        ctk.CTkLabel(p, text=T("tutorials_tours_desc"),
                     font=("Segoe UI", 11), text_color=FAINT_TEXT,
                     wraplength=560, justify="left"
                     ).pack(anchor="w", padx=20, pady=(0, 8))
        tours = ctk.CTkFrame(p, fg_color="transparent")
        tours.pack(anchor="w", padx=20, fill="x")
        ctk.CTkButton(tours, text=T("tutorials_full_tour"), height=34,
                      command=lambda: _start_tour("full")
                      ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(tours, text=T("tutorials_short_tour"), height=34,
                      fg_color="#2a3442",
                      command=lambda: _start_tour("short")
                      ).pack(side="left")

        # ---- Tutorial Library -------------------------------------------
        ctk.CTkLabel(p, text=T("tutorials_library"),
                     font=("Segoe UI", 13, "bold"), text_color=TEXT
                     ).pack(anchor="w", padx=20, pady=(18, 6))
        lib = ctk.CTkFrame(p, fg_color="transparent")
        lib.pack(anchor="w", padx=20, fill="both", expand=True)

        def _status_of(tid):
            rec = tut_progress.get_tutorial_progress(tid)
            return rec.get("status") or "not_started"

        def _render_library():
            for child in lib.winfo_children():
                child.destroy()
            cat = _catalog()
            caps = tut_caps.Capabilities(current_version=get_version())
            available = cat.available_tutorials(
                is_available=lambda t: caps.tutorial_available(t),
                current_version=get_version())
            if not available:
                ctk.CTkLabel(lib, text=T("tutorials_library_empty"),
                             font=("Segoe UI", 11), text_color=FAINT_TEXT
                             ).pack(anchor="w", pady=4)
                return
            for t in available:
                row = ctk.CTkFrame(lib, fg_color="transparent")
                row.pack(fill="x", pady=3)
                status = _status_of(t.tutorial_id)
                badge = tr(f"tutorials_status_{status}")
                ctk.CTkLabel(
                    row, text=f"{tr(t.title_key)}  ·  {t.app_id}",
                    font=("Segoe UI", 11), text_color=TEXT
                ).pack(side="left")
                ctk.CTkLabel(row, text=badge, font=("Segoe UI", 10),
                             text_color=FAINT_TEXT).pack(side="left", padx=10)
                label = (T("tutorials_restart")
                         if status in ("completed", "skipped")
                         else T("tutorials_start"))
                ctk.CTkButton(row, text=label, width=80, height=26,
                              fg_color="#2a3442",
                              command=lambda tid=t.tutorial_id:
                              _start_tutorial(tid)
                              ).pack(side="right")

        _render_library()

        # ---- Progress ----------------------------------------------------
        ctk.CTkLabel(p, text=T("tutorials_progress"),
                     font=("Segoe UI", 13, "bold"), text_color=TEXT
                     ).pack(anchor="w", padx=20, pady=(18, 6))
        prog_box = ctk.CTkFrame(p, fg_color="transparent")
        prog_box.pack(anchor="w", padx=20, fill="x")

        def _render_progress():
            for child in prog_box.winfo_children():
                child.destroy()
            state = tut_progress.get_progress()
            done = sum(1 for r in state["tutorials"].values()
                       if r.get("status") == "completed")
            active = sum(1 for r in state["tutorials"].values()
                         if r.get("status") == "in_progress")
            cat = _catalog()
            caps = tut_caps.Capabilities(current_version=get_version())
            total = len(cat.available_tutorials(
                is_available=lambda t: caps.tutorial_available(t),
                current_version=get_version()))
            active_tour = state.get("active_tour")
            tour_txt = (T("tutorials_tour_active", tour=active_tour)
                        if active_tour
                        else T("tutorials_no_active_tour"))
            ctk.CTkLabel(
                prog_box,
                text=T("tutorials_progress_summary",
                       done=done, active=active, total=total),
                font=("Segoe UI", 11), text_color=TEXT
            ).pack(anchor="w", pady=2)
            ctk.CTkLabel(prog_box, text=tour_txt,
                         font=("Segoe UI", 10), text_color=FAINT_TEXT
                         ).pack(anchor="w", pady=2)

        _render_progress()

        # ---- Reset --------------------------------------------------------
        ctk.CTkLabel(p, text=T("tutorials_reset_section"),
                     font=("Segoe UI", 13, "bold"), text_color=TEXT
                     ).pack(anchor="w", padx=20, pady=(18, 6))
        ctk.CTkLabel(p, text=T("tutorials_reset_desc"),
                     font=("Segoe UI", 11), text_color=FAINT_TEXT,
                     wraplength=560, justify="left"
                     ).pack(anchor="w", padx=20, pady=(0, 8))

        def _reset_progress():
            if not messagebox.askyesno(
                    T("tutorials_reset_title"),
                    T("tutorials_reset_confirm"), parent=app):
                return
            tut_progress.reset_tutorial_progress()
            _render_library()
            _render_progress()

        ctk.CTkButton(p, text=T("tutorials_reset"), height=32,
                      fg_color="#5a2f2f", hover_color="#7a3d3d",
                      command=_reset_progress
                      ).pack(anchor="w", padx=20, pady=(0, 16))

    # ========================================================
    # WP-U-3 — central categories: General, Account, Connected
    # ========================================================

    def build_general(p):
        ctk.CTkLabel(
            p, text=T("general_title"), font=("Segoe UI", 16, "bold"),
            text_color=TEXT
        ).pack(anchor="w", padx=20, pady=(8, 4))
        ctk.CTkLabel(
            p, text=T("general_desc"), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 12))

        sublabel(p, T("language"))
        language = ctk.StringVar(value=load_config().get("language", "nl"))
        gen_lang_notice = ctk.CTkLabel(
            p, text="", text_color="#8FA9BB", font=("Segoe UI", 12))

        def save_language(value):
            from core.i18n import normalize_language, reload_translations
            validated = normalize_language(value)
            config = load_config()
            config["language"] = validated
            save_config(config)
            reload_translations()
            gen_lang_notice.configure(
                text=T("language_restart_notice", language=validated))

        segmented(
            p,
            [("nl", T("lang_nl")), ("en", T("lang_en"))],
            language, save_language
        ).pack(anchor="w", padx=20, pady=(0, 4))
        gen_lang_notice.pack(anchor="w", padx=20, pady=(0, 8))

    def build_account(p):
        ctk.CTkLabel(
            p, text=T("account_title"), font=("Segoe UI", 16, "bold"),
            text_color=TEXT
        ).pack(anchor="w", padx=20, pady=(8, 4))
        ctk.CTkLabel(
            p, text=T("account_desc"), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 12))

        card = ctk.CTkFrame(p, fg_color=PANEL, corner_radius=12)
        card.pack(fill="x", padx=20, pady=4)
        status_label = ctk.CTkLabel(
            card, text="", justify="left", anchor="w",
            font=("Segoe UI", 12), text_color=TEXT)
        status_label.pack(anchor="w", padx=20, pady=14)

        def refresh_status():
            try:
                from core.connected.auth import account_auth
                signed_in = account_auth.is_signed_in()
            except Exception:
                signed_in = False
            if signed_in:
                try:
                    session = account_auth.current_session()
                    user = dict(getattr(session, "user", None) or {})
                except Exception:
                    user = {}
                name = (user.get("display_name") or user.get("username")
                        or user.get("email") or "—")
                lines = [T("account_signed_in", name=name)]
                email = user.get("email")
                if email:
                    lines.append(str(email))
                status_label.configure(text="\n".join(lines))
            else:
                status_label.configure(
                    text=T("account_signed_out"))

        refresh_status()
        try:
            from core.connected.auth import account_auth

            def _on_auth(_signed_in):
                try:
                    window.after(0, refresh_status)
                except Exception:
                    pass

            account_auth.add_listener(_on_auth)
            window.bind(
                "<Destroy>",
                lambda e: account_auth.remove_listener(_on_auth)
                if e.widget is window else None,
                add="+")
        except Exception:
            pass

        def open_account():
            try:
                from core.app_navigation import activate_app
                activate_app(app, "My Account")
                return
            except Exception:
                pass
            try:
                from ui.account_window import open_account_window
                open_account_window(app)
            except Exception:
                pass

        ctk.CTkButton(
            p, text=T("account_open"), width=220, height=36,
            fg_color=PANEL_ACTIVE, hover_color=PANEL_ACTIVE_HOVER,
            command=open_account
        ).pack(anchor="w", padx=20, pady=(10, 6))

    def build_connected(p):
        ctk.CTkLabel(
            p, text=T("connected_title"), font=("Segoe UI", 16, "bold"),
            text_color=TEXT
        ).pack(anchor="w", padx=20, pady=(8, 4))
        ctk.CTkLabel(
            p, text=T("connected_desc"), font=("Segoe UI", 11),
            text_color=MUTED, justify="left", wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 12))

        card = ctk.CTkFrame(p, fg_color=PANEL, corner_radius=12)
        card.pack(fill="x", padx=20, pady=4)
        status_label = ctk.CTkLabel(
            card, text="", justify="left", anchor="w",
            font=("Segoe UI", 12), text_color=TEXT)
        status_label.pack(anchor="w", padx=20, pady=14)

        def _signed_in():
            try:
                from core.connected.auth import account_auth
                return bool(account_auth.is_signed_in())
            except Exception:
                return False

        def refresh_status():
            lines = []
            try:
                from core.connected import backend_host
                state = backend_host.last_state() or "unknown"
            except Exception:
                state = "unknown"
            lines.append(T("connected_backend_state", state=state))
            lines.append(
                T("connected_signed_in" if _signed_in()
                  else "connected_signed_out"))
            status_label.configure(text="\n".join(lines))

        refresh_status()

        # ---- Presence preference (existing chat setting) -------------
        sublabel(p, T("connected_presence"))
        presence_var = ctk.BooleanVar(value=False)
        presence_switch = ctk.CTkSwitch(
            p, text=T("connected_show_presence"),
            variable=presence_var)
        presence_switch.configure(state="disabled")
        presence_switch.pack(anchor="w", padx=20, pady=3)
        presence_note = ctk.CTkLabel(
            p, text="", font=("Segoe UI", 11), text_color=MUTED)
        presence_note.pack(anchor="w", padx=20, pady=(0, 6))

        def _apply_presence(value):
            presence_var.set(bool(value))
            presence_switch.configure(state="normal")

        def _load_presence():
            """Runs on a worker thread — returns the raw setting value
            (or None); widget updates happen via ``window.after``."""
            if not _signed_in():
                return "__signed_out__"
            try:
                from core.connected.chat import chat_service
                result = chat_service.settings()
            except Exception:
                return None
            if not getattr(result, "ok", False):
                return None
            data = getattr(result, "data", None) or {}
            return (data.get("show_presence")
                    if isinstance(data, dict)
                    else getattr(data, "show_presence", None))

        def _presence_done(value):
            try:
                if value == "__signed_out__":
                    presence_note.configure(text=T("connected_signin_hint"))
                    return
                if value is not None:
                    _apply_presence(value)
            except Exception:
                pass

        def _save_presence():
            if not _signed_in():
                return
            wanted = bool(presence_var.get())

            def _bg():
                try:
                    from core.connected.chat import chat_service
                    result = chat_service.update_settings(wanted)
                    ok = bool(getattr(result, "ok", False))
                except Exception:
                    ok = False
                try:
                    window.after(0, lambda: presence_note.configure(
                        text=T("connected_presence_saved") if ok
                        else T("connected_presence_failed")))
                except Exception:
                    pass

            threading.Thread(target=_bg, daemon=True).start()

        presence_switch.configure(command=_save_presence)

        def open_connected():
            try:
                from core.app_navigation import activate_app
                if activate_app(app, "Connected") is not None:
                    return
            except Exception:
                pass
            try:
                from ui.connected_window import open_connected_window
                open_connected_window(app)
            except Exception:
                pass

        ctk.CTkButton(
            p, text=T("connected_open"), width=220, height=36,
            fg_color=PANEL_ACTIVE, hover_color=PANEL_ACTIVE_HOVER,
            command=open_connected
        ).pack(anchor="w", padx=20, pady=(10, 6))

        # Presence/settings fetch is a network call — never on the UI
        # thread (same pattern as the AI page's threaded refreshes).
        def _bg():
            try:
                value = _load_presence()
                window.after(0, lambda: _presence_done(value))
            except Exception:
                pass
            try:
                window.after(0, refresh_status)
            except Exception:
                pass

        threading.Thread(target=_bg, daemon=True).start()

    def _catalog():
        from core.tutorials.catalog import get_catalog
        cat = get_catalog()
        cat.load_builtin()
        return cat

    CATEGORIES = [
        ("home", T("nav_home"), T("home_desc"), "home overzicht status",
         build_home),
        ("general", T("nav_general"), T("general_desc"),
         "algemeen language taal generally", build_general),
        ("appearance", T("appearance"), T("appearance_desc"),
         "language wallpaper background motion boot animation", build_appearance),
        ("account", T("nav_account"), T("account_desc"),
         "account signed in login profile", build_account),
        ("connected", T("nav_connected"), T("connected_desc"),
         "connected collaboration presence backend teams", build_connected),
        ("ai", T("nav_ai"), T("ai_desc"), "ollama model runtime context chat",
         build_ai),
        ("notifications", T("notifications"), T("notifications_desc"),
         "toast alerts sound history filters", build_notifications),
        ("apps", T("nav_apps"), T("pinned_apps_desc"), "favorites pinned recent launch",
         build_apps),
        ("privacy", T("nav_privacy"), T("display_guard_desc"), "privacy power monitor security",
         build_privacy),
        ("panels", T("nav_panels"), T("panels_desc"), "app settings panels chat guard",
         build_panels),
        ("shortcuts", T("shortcuts"), T("shortcuts_desc"), "hotkey keyboard palette command",
         build_shortcuts),
        ("updates", T("updates"), T("updates_desc"), "version upgrade",
         build_updates),
        ("system", T("system"), T("system_desc"), "info diagnostics version",
         build_system),
        ("diagnostics", T("nav_diagnostics"), T("diagnostics_desc"),
         "logs errors troubleshooting crash", build_diagnostics),
        ("data", T("nav_data"), T("data_desc"), "backup export import chats storage",
         build_data),
        ("danger", T("danger"), T("danger_desc"), "reset factory defaults delete",
         build_danger),
        ("tutorials", T("nav_tutorials"), T("tutorials_desc"),
         "tutorials learning guide tour onboarding help",
         build_tutorials),
    ]

    CATEGORY_ICONS = {
        "home": "🏠", "general": "🌐", "appearance": "🎨", "account": "◉",
        "connected": "⬡", "ai": "◉", "notifications": "🔔",
        "apps": "▦", "privacy": "🛡", "panels": "🧩", "shortcuts": "⌨", "updates": "⟳",
        "system": "ℹ", "diagnostics": "📋", "data": "💾", "danger": "⚠",
        "tutorials": "🎓",
    }

    # Pages are built lazily inside select_page/_ensure_page — nothing
    # is constructed here at open time.
    _builders = {key: builder for key, _t, _d, _k, builder in CATEGORIES}
    _built = set()

    def _ensure_page(key):
        """Build a category page on first visit.

        CTk widgets cost ~5 ms each to create; building all 14 pages
        eagerly made opening Settings take seconds. Pages are now
        constructed lazily — the window opens instantly and only the
        visible page pays the widget cost."""
        if key in _built:
            return pages.get(key)
        _built.add(key)
        frame = ctk.CTkFrame(scroll, fg_color="transparent")
        pages[key] = frame
        _builders[key](frame)
        return frame

    # ========================================================
    # NAV BUTTONS + SEARCH
    # ========================================================

    category_info = {
        key: (title, (title + " " + desc + " " + keywords).casefold())
        for key, title, desc, keywords, _builder in CATEGORIES
    }

    for key, title, _desc, _keywords, _builder in CATEGORIES:
        icon = CATEGORY_ICONS.get(key, "")
        button = ctk.CTkButton(
            nav_scroll,
            text=f"{icon}  {title}" if icon else title,
            anchor="w",
            height=38,
            corner_radius=8,
            fg_color="transparent",
            hover_color=PANEL,
            text_color=MUTED,
            font=("Segoe UI", 12),
            command=lambda k=key: select_page(k)
        )
        button.pack(fill="x", padx=4, pady=1)
        nav_buttons[key] = button

    def apply_search(*_args):
        query = search_var.get().casefold().strip()
        visible = [
            key for key, (_title, haystack) in category_info.items()
            if not query or query in haystack
        ]
        # Re-pack nav buttons in category order so filtering keeps the layout.
        for key in category_info:
            nav_buttons[key].pack_forget()
            if key in visible:
                nav_buttons[key].pack(fill="x", padx=4, pady=1)
        if current_page["key"] not in visible:
            if visible:
                select_page(visible[0])
            else:
                for frame in pages.values():
                    frame.pack_forget()

    search_var.trace_add("write", apply_search)

    def _select_valid(key):
        """Select a category by key; unknown keys fall back to Home.

        Exposed on the window as ``_settings_select_page`` so
        ``core.app_navigation`` can deep-link into a Settings category
        on an already-open window (returns False for unknown keys so the
        caller knows the target did not resolve).
        """
        key = str(key or "")
        if key in _builders:
            select_page(key)
            return True
        select_page("home")
        return False

    try:
        window._settings_select_page = _select_valid
    except Exception:
        pass
    _select_valid(page)
    return window
